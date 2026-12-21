import json
import tempfile
import unittest
from datetime import timedelta
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from lazy_news import intake
from lazy_news import reader
from lazy_news.app import server
from tests.test_intake import SAMPLE


def fixture(path, age=0):
    stamp = (intake.now() - timedelta(seconds=age)).strftime("%Y-%m-%dT%H:%M:%SZ")
    row = dict(SAMPLE, published=stamp[:10], captured=stamp, reviewed=stamp,
               ai="AI-assisted summary and translation", author="Example Writer")
    with intake.database(path, init=True) as db:
        rid = intake.stage(db, json.dumps(row).encode())
        intake.decide(db, rid, "approve")
        intake.select(db, 0, [rid])
    return row


def serve(pipe, path):
    httpd = server(0, pilot=path, rehearsal=True)
    pipe.send(httpd.effective_port)
    httpd.run()


class ReaderTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "pilot.sqlite3"
        ctx = get_context("spawn")
        rx, tx = ctx.Pipe(duplex=False)
        process = ctx.Process(target=serve, args=(tx, self.path))
        process.start()
        self.addCleanup(process.join, 5)
        self.addCleanup(process.terminate)
        self.addCleanup(rx.close)
        tx.close()
        self.assertTrue(rx.poll(10))
        self.base = f"http://127.0.0.1:{rx.recv()}"

    def denied(self, status=503, path="/api/pilot", method="GET"):
        with self.assertRaises(HTTPError) as err:
            urlopen(Request(self.base + path, method=method), timeout=4)
        self.assertEqual(err.exception.code, status)
        self.assertEqual(err.exception.read(), b"")

    def test_projection_and_revocation(self):
        self.denied()
        self.assertFalse(self.path.exists())
        with intake.database(self.path, init=True):
            pass
        self.denied()
        for path in ("/source/rail", "/api/day?lang=en", "/api/selected", "/feed.js", "/pilot.sqlite3"):
            self.denied(404, path)
        self.denied(405, method="POST")
        row = fixture(self.path)
        with urlopen(self.base + "/api/pilot", timeout=4) as response:
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertIn("connect-src 'self'", response.headers["Content-Security-Policy"])
            data = json.load(response)
        self.assertEqual(set(data), {"synthetic", "cards", "date", "ttl_ms"})
        self.assertTrue(data["synthetic"])
        card, = data["cards"]
        self.assertEqual(card, dict(ru=row["ru"], en=row["en"], credit=row["credit"],
                                    author=row["author"], published=row["published"],
                                    verified=row["reviewed"][:10], status="reported", updated=False,
                                    source=row["url"], license=row["license"], assisted=True))
        with intake.database(self.path) as db:
            intake.decide(db, 1, "revoke")
        self.denied()

    def test_expiry_and_origin(self):
        row = fixture(self.path)
        with patch("lazy_news.intake.now", return_value=intake.now() + timedelta(days=1)):
            with self.assertRaises(ValueError):
                reader.edition(self.path)
        with intake.database(self.path) as db:
            db.execute("UPDATE edition SET at_utc='2000-01-01 00:00:00'")
        self.denied()
        with intake.database(self.path) as db:
            db.execute("UPDATE edition SET at_utc=CURRENT_TIMESTAMP")
            row["url"] += "?redirect=https://example.invalid"
            db.execute("UPDATE record SET url=?,payload=?,digest=?",
                       (row["url"], json.dumps(row), intake.fingerprint(row)))
        self.denied()

    def test_image_access(self):
        from tests.test_assets import metadata, png
        from lazy_news import assets
        row = fixture(self.path)
        with intake.database(self.path) as db:
            digest = assets.approve(db, 1, metadata(row), png())
        url = "/media/" + digest
        for path in (url + "?url=x", "/media/../app.py", "/media/" + "0"*64):
            self.denied(404, path)
        with urlopen(self.base + url, timeout=5) as response:
            self.assertEqual(response.headers["Content-Type"], "image/png")
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.read(), png())
        with intake.database(self.path) as db:
            other = dict(row, item="demo0002", url="https://fixture.invalid/releases/demo0002/")
            rid = intake.stage(db, json.dumps(other).encode())
            intake.decide(db, rid, "approve")
            intake.select(db, 1, [rid])
        self.denied(404, url)
        with intake.database(self.path) as db:
            intake.select(db, 2, [1])
            assets.revoke(db, digest)
        self.denied(404, url)
        self.assertNotIn("image", reader.edition(self.path)["cards"][0])
