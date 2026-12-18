"""Only synthetic pixels enter this suite."""
import hashlib
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy
import simplejpeg

import assets
import intake
import reader
from test_assets import metadata, png
from test_reader import fixture


def jpeg(w=120, h=60):
    pixels = numpy.zeros((h, w, 3), dtype=numpy.uint8)
    pixels[:, :, 2] = numpy.arange(w) % 256
    return simplejpeg.encode_jpeg(pixels)


def declaration(row, data, scale="half"):
    rights = next(k for k, v in assets.JPEG_RIGHTS.items() if v == scale)
    return metadata(row, rights=rights, original_sha256=hashlib.sha256(data).hexdigest())


def segment(raw, marker, payload):
    return raw[:2] + marker + struct.pack(">H", len(payload)+2) + payload + raw[2:]


class JpegTests(unittest.TestCase):
    def test_conversion(self):
        data = segment(jpeg(), b"\xff\xfe", b"discard this comment")
        for scale, size in (("full", (120, 60)), ("half", (60, 30))):
            clean = assets.convert(data, scale)
            self.assertEqual(assets.sanitize(clean), clean)
            self.assertEqual(struct.unpack_from(">II", clean, 16), size)
            self.assertNotIn(b"discard this comment", clean)
        large = jpeg(1280, 1280)
        with self.assertRaises(ValueError):
            assets.convert(large, "full")
        self.assertEqual(struct.unpack_from(">II", assets.convert(large, "half"), 16), (640, 640))

    def test_invalid(self):
        data = jpeg()
        frame = data.index(b"\xff\xc0")
        rotated = b"Exif\0\0II" + struct.pack("<HIHHHIHIH", 42, 8, 1, 274, 3, 1, 6, 0, 0)
        for bad in (data[:-1], data[:-50]+data[-2:], data+data, data+b"x", png(),
                    data[:frame+1]+b"\xc2"+data[frame+2:],
                    data[:frame+9]+b"\1"+data[frame+10:],
                    data[:frame+5]+b"\xff\xff"+data[frame+7:],
                    segment(data, b"\xff\xe2", b"MPF\0"),
                    segment(data, b"\xff\xe1", rotated), b"x"*(assets.LIMIT+1)):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                assets.convert(bad, "full")
        with self.assertRaises(ValueError):
            assets.convert(jpeg(121), "half")

    def test_worker_failure(self):
        with patch("assets.subprocess.run", side_effect=subprocess.TimeoutExpired("worker", 5)):
            with self.assertRaises(ValueError):
                assets.convert(jpeg(), "full")
        with patch("assets.subprocess.run"):
            with self.assertRaises(ValueError):
                assets.convert(jpeg(), "full")

    def test_cli_permissions_and_revoke(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        path = Path(folder) / "private.sqlite3"
        row = fixture(path)
        data = jpeg()
        original = hashlib.sha256(data).hexdigest()
        with intake.database(path) as db:
            with self.assertRaises(ValueError):
                assets.approve(db, 1, metadata(row, original_sha256=original), data)
        command = [sys.executable, assets.__file__, path, "approve", "1"]
        result = subprocess.run(command, input=declaration(row, data)+b"\n"+data,
                                check=True, capture_output=True, timeout=8)
        digest = result.stdout.decode().strip()
        self.assertNotEqual(original, digest)
        self.assertEqual(hashlib.sha256(reader.edition(path, digest)).hexdigest(), digest)
        self.assertEqual(reader.edition(path)["cards"][0]["image"]["jpeg"], "half")
        with intake.database(path) as db:
            self.assertIn(original.encode(), db.execute("SELECT metadata FROM asset").fetchone()[0])
            assets.revoke(db, digest)
        self.assertNotIn("image", reader.edition(path)["cards"][0])
