import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from lazy_news import intake
from lazy_news import packet
from lazy_news import prerequisites


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.today = datetime.now(timezone.utc).date()
        self.note = dict(provider="earth", item="example-only", published=self.today.isoformat(),
                         author="Example", shared="Fictional gardens", locator="Paragraph 1",
                         qualifier="Fictional", en="Liro opened gardens.", ru="Лиро открыл сады.",
                         visual="Fallback")

    def test_private_packet(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "draft.txt"
            raw = json.dumps([self.note]).encode()
            packet.save(path, raw)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            body, digest = path.read_bytes().rsplit(b"Draft SHA-256   ", 1)
            self.assertEqual(hashlib.sha256(body).hexdigest(), digest.decode().strip())
            for value in ("UNAPPROVED", "NASA", self.note["en"], self.note["ru"], self.note["qualifier"]):
                self.assertIn(value, body.decode())
            with self.assertRaises(ValueError):
                intake.validate(body)
            with self.assertRaises(FileExistsError):
                packet.save(path, raw)
            path.parent.chmod(0o755)
            with self.assertRaises(ValueError):
                packet.save(path.with_suffix(".other"), raw)

    def test_private_output_cannot_be_beside_package(self):
        with tempfile.TemporaryDirectory() as checkout:
            root = Path(checkout)
            output = root / "private.txt"
            with patch.object(packet, "__file__", str(root / "lazy_news" / "packet.py")):
                with self.assertRaises(ValueError):
                    packet.save(output, json.dumps([self.note]).encode())
            self.assertFalse(output.exists())

    def test_invalid(self):
        row = self.note
        for rows in ([row]*2, [row]*9, [dict(row, item="../bad")], [dict(row, review="human")],
                     [dict(row, references=[{}])], [dict(row, published="2000-01-01")]):
            with self.assertRaises(ValueError):
                packet.render(json.dumps(rows).encode(), self.today)
        with self.assertRaises(ValueError):
            packet.render(b" "*(packet.LIMIT+1), self.today)

    def test_platform_split(self):
        with patch("sys.platform", "darwin"):
            prerequisites.reader()
            with self.assertRaisesRegex(SystemExit, "Linux x86-64"):
                prerequisites.jpeg()
