import hashlib
import json
import sqlite3
import struct
import tempfile
import unittest
import zlib
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from lazy_news import assets
from lazy_news import intake
from lazy_news import reader
from tests.test_reader import fixture


def png(width=120, height=60, data=None, extra=b""):
    header = struct.pack(">II5B", width, height, 8, 2, 0, 0, 0)
    if data is None:
        data = b"".join(b"\0" + bytes((30, 70 + y, 120)) * width for y in range(height))
    return (assets.MAGIC + assets.chunk(b"IHDR", header) + extra
            + assets.chunk(b"IDAT", zlib.compress(data)) + assets.chunk(b"IEND", b""))


def metadata(row, **changes):
    end = intake.timestamp(row["reviewed"]) + timedelta(minutes=5)
    fields = dict(original_sha256=hashlib.sha256(png()).hexdigest(),
                  article=row["url"], page="https://fixture.invalid/images/demo0001a/",
                  creator="Example Artist", credit="Fictional Desk / Example Artist",
                  license=row["license"], policy=row["policy"], reviewed=row["reviewed"],
                  expires=end.strftime("%Y-%m-%dT%H:%M:%SZ"), people="none", exceptions="none",
                  rights="verified-private-display-lossless-recompression-strip-text",
                  endorsement="none", credit_links="none", alt_en="Synthetic blue gradient",
                  alt_ru="Тестовый синий градиент")
    return json.dumps(fields | changes).encode()


class Assets(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "pilot.sqlite3"
        self.row = fixture(self.path)

    def test_raster(self):
        self.assertEqual(assets.sanitize(png(extra=assets.chunk(b"tEXt", b"key\0private"))), png())
        for invalid in (b"<svg/>", png()[:-4], png()+b"more", png(2049, 1),
                        png(1200, 1000, b"x"), png(1, 1, b"x"*3000000),
                        png(1, 1, b"\5xxx"), png(1, 1, b"\0xx"),
                        png(extra=assets.chunk(b"acTL", b"invalid")), b"x"*(assets.LIMIT+1)):
            with self.assertRaises((ValueError, struct.error, zlib.error)):
                assets.sanitize(invalid)

    def test_image_must_match_release(self):
        for provider, item, other, images in (
            ("fixture", "demo0001", "demo0002", "https://fixture.invalid/images/"),
            ("eso", "eso0000", "eso0001", "https://www.eso.org/public/images/"),
        ):
            prefix, _, credit, policy, license_url = intake.PROVIDERS[provider]
            row = dict(self.row, provider=provider, item=item, url=prefix + item + "/",
                       credit=credit, policy=policy, license=license_url)
            with self.subTest(provider=provider):
                for suffix in ("a", "b"):
                    page = images + item + suffix + "/"
                    self.assertEqual(assets.review(metadata(row, page=page), row)["page"], page)
                with self.assertRaises(ValueError):
                    assets.review(metadata(row, page=images + other + "a/"), row)

    def test_denials(self):
        for change in (dict(page="https://fixture.invalid/../demo0001a/"),
                       dict(page="https://www.eso.org/public/images/eso0001a/"),
                       dict(credit=" "), dict(people="yes"), dict(exceptions="unknown"),
                       dict(credit_links="required"), dict(endorsement="yes"), dict(article="other"),
                       dict(rights="text-only"), dict(license="other"), dict(expires=self.row["reviewed"])):
            with self.assertRaises(ValueError):
                assets.review(metadata(self.row, **change), self.row)

    def test_expiry_and_integrity(self):
        with intake.database(self.path) as db:
            with self.assertRaises(ValueError):
                assets.approve(db, 1, metadata(self.row), png(1, 1))
            digest = assets.approve(db, 1, metadata(self.row), png())
            with self.assertRaises(sqlite3.IntegrityError):
                assets.approve(db, 1, metadata(self.row), png())
        self.assertEqual(digest, hashlib.sha256(png()).hexdigest())
        self.assertEqual(reader.edition(self.path, digest), png())
        with patch("lazy_news.intake.now", return_value=intake.now()+timedelta(minutes=6)):
            if intake.now().date().isoformat() == self.row["published"]:
                self.assertNotIn("image", reader.edition(self.path)["cards"][0])
            with self.assertRaises(ValueError):
                reader.edition(self.path, digest)
        with intake.database(self.path) as db:
            db.execute("UPDATE asset SET png=?", (b"corrupt",))
        self.assertNotIn("image", reader.edition(self.path)["cards"][0])

    def test_cli_and_text_revocation(self):
        import subprocess
        import sys
        command = [sys.executable, "-m", "lazy_news.assets", self.path, "approve", "1"]
        wire = metadata(self.row) + b"\n" + png()
        result = subprocess.run(command, input=wire, capture_output=True, check=True, timeout=5)
        digest = result.stdout.decode().strip()
        self.assertEqual(reader.edition(self.path, digest), png())
        with intake.database(self.path) as db:
            intake.decide(db, 1, "withdraw")
        with self.assertRaises(ValueError):
            reader.edition(self.path, digest)
        subprocess.run([sys.executable, "-m", "lazy_news.assets", self.path, "revoke", digest],
                       check=True, timeout=5)
