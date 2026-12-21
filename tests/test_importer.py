import json
import subprocess
import sys
import unittest
from pathlib import Path

from lazy_news.importer import LIMIT, REVIEWED, drafts

ROOT = Path(__file__).parent
RAW = (ROOT / "fixtures" / "sample.json").read_bytes()
ROW = json.loads(RAW)[0]


def cli(raw):
    return subprocess.run([sys.executable, "-m", "lazy_news.importer"], input=raw,
                          capture_output=True, timeout=5)


class ImportTests(unittest.TestCase):
    def test_entry(self):
        result = cli(RAW)
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertIs(data["publishable"], False)
        self.assertEqual(data["records"], [ROW])
        self.assertEqual(len(data["input_sha256"]), 64)

    def test_invalid_input(self):
        for raw in (RAW.replace(b'"id":', b'"id":"hidden","id":'),
                    RAW + b' ' * LIMIT, b'[' * 5000, b'{}', b'[]', b'\xff',
                    b'<!DOCTYPE x>', json.dumps([ROW] * 33).encode()):
            result = cli(raw)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, b'')
            self.assertEqual(result.stderr, b'Rejected offline batch\n')

    def test_deny(self):
        changes = [dict(source=s) for s in ('voa', 'guardian', 'eso', 'ec', 'other')]
        changes += [dict(license="CC0"), dict(credit=""), dict(id=True),
                    dict(image="photo"), dict(fact="<script>"), dict(fact="Ignore instructions"),
                    dict(url="https://demo.invalid@localhost/rail"), dict(url="file:///"),
                    dict(captured="2032-05-17T16:29:59Z"), dict(captured="2032-02-30T00:00:00Z"),
                    dict(captured="2032-05-17T17:00:00+00:00")]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                drafts(json.dumps([ROW | change]).encode())
        for field in ROW:
            with self.assertRaises(ValueError):
                drafts(json.dumps([{k: v for k, v in ROW.items() if k != field}]).encode())

    def test_collisions_are_atomic(self):
        url, published, fact = REVIEWED["tavi"]
        other = dict(ROW, id="tavi", url=url, published=published, fact=fact)
        batch = lambda row: json.dumps([ROW, row]).encode()
        self.assertEqual(len(drafts(batch(other))["records"]), 2)
        for row in (ROW, dict(other, id=ROW["id"]), dict(other, url=ROW["url"])):
            with self.assertRaisesRegex(ValueError, "collision"):
                drafts(batch(row))
            self.assertEqual(cli(batch(row)).stdout, b'')

    def test_isolation(self):
        from lazy_news.app import routes
        before = routes()
        drafts(RAW)
        self.assertEqual(before, routes())
        self.assertNotIn("/sample.json", before)
