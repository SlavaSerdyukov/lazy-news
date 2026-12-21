"""Temporary fictional records exercise both success and refusal paths."""
import hashlib
import json
import os
import selectors
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from lazy_news import assets
from lazy_news import intake
from lazy_news import operations
from lazy_news.editorial import connect
from tests.test_assets import metadata, png
from tests.test_reader import fixture
from tests.test_stories import example, raw


@contextmanager
def running(path, mode="--pilot-db"):
    with subprocess.Popen([sys.executable, "-m", "lazy_news.app", mode, path, "--port", "0"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                if not selector.select(8):
                    raise TimeoutError("startup")
                base = proc.stdout.readline().strip()
            if not base.startswith("http://127.0.0.1:"):
                raise AssertionError("startup failed")
            yield base
        finally:
            proc.terminate()
            out, err = proc.communicate(timeout=5)
            if out or err:
                raise AssertionError("unexpected output")


def prepare(path):
    row = example("earth", "fictional-test")
    credit = row["credit"] + " / Example Artist"
    row["story"]["photo"] = dict(sha256=hashlib.sha256(png()).hexdigest(),
                                  credit=credit, captured=row["published"])
    with intake.database(path, init=True) as db:
        rid = intake.stage(db, raw(row))
        intake.decide(db, rid, "approve")
        digest = assets.approve(db, rid, metadata(row, page=row["url"], credit=credit,
                                                  creator=credit), png())
        intake.select(db, 0, [rid])
    return row, digest


class Operations(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "private.sqlite3"

    def command(self, *args, ok=True, path=None):
        result = subprocess.run([sys.executable, "-m", "lazy_news.operations", path or self.path, *args],
                                capture_output=True, timeout=8)
        self.assertEqual(result.returncode == 0, ok)
        return result.stdout.decode().strip()

    def denied(self, path):
        result = subprocess.run([sys.executable, "-m", "lazy_news.app", "--pilot-db", path, "--port", "0"],
                                capture_output=True, timeout=8)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stderr, b"Pilot unavailable\n")
        self.assertFalse(result.stdout)

    def get(self, url, status=200, **headers):
        try:
            response = urlopen(Request(url, headers=headers), timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            self.assertEqual(response.status, status)
            body = response.read()
            if status != 200:
                self.assertFalse(body)
            return body

    def test_modes(self):
        self.denied(self.path)
        with intake.database(self.path, init=True):
            pass
        self.denied(self.path)
        fixture(self.path)
        self.denied(self.path)
        self.command("candidate", ok=False)
        with running(self.path, "--rehearsal-db") as base:
            self.assertTrue(json.loads(self.get(base+"api/pilot"))["synthetic"])

    def test_entrypoint(self):
        row, digest = prepare(self.path)
        self.denied(self.path)
        token = self.command("candidate")
        self.command("sign-off", token, ok=False)
        self.command("sign-off", "wrong", "--human-reviewed", ok=False)
        self.command("sign-off", token, "--human-reviewed")
        self.command("preflight")
        with running(self.path, "--rehearsal-db") as base:
            self.get(base+"api/pilot", 503)
            self.get(base+"media/"+digest, 404)
        with running(self.path) as base:
            for route in ("healthz", "readyz"):
                self.assertEqual(self.get(base+route), b"")
            self.get(base+"readyz", 400, Host="evil.invalid")
            self.assertNotIn(b"data-fiction-days", self.get(base))
            for route in ("api/yesterday", "api/pilot?url=http://example.invalid", "../private.sqlite3", "api/selected"):
                self.get(base+route, 404)
            card, = json.loads(self.get(base+"api/pilot"))["cards"]
            for lang in ("ru", "en"):
                self.assertEqual(card[lang], row[lang])
            self.assertEqual(card["source"], row["url"])
            self.assertEqual(self.get(base+"media/"+digest), assets.sanitize(png()))
            with intake.database(self.path) as db:
                intake.decide(db, 1, "withdraw")
            self.get(base+"readyz", 503)
            self.get(base+"api/pilot", 503)
            self.get(base+"media/"+digest, 404)
            self.assertEqual(self.get(base+"healthz"), b"")
        self.denied(self.path)

    def test_change_and_corruption(self):
        prepare(self.path)
        operations.signoff(self.path, self.command("candidate"))
        with intake.database(self.path) as db:
            intake.select(db, 1, [1])
        self.denied(self.path)
        operations.signoff(self.path, self.command("candidate"))
        with intake.database(self.path) as db:
            db.execute("UPDATE asset SET png=x'00'")
        self.denied(self.path)
        self.command("preflight", ok=False)

    def test_expired_approval_and_large_header(self):
        from datetime import timedelta
        from unittest.mock import patch
        from lazy_news import reader

        prepare(self.path)
        operations.signoff(self.path, self.command("candidate"))
        with patch("lazy_news.intake.now", return_value=intake.now() + timedelta(hours=25)):
            with self.assertRaises(ValueError):
                reader.edition(self.path, mode="pilot", full=True)
        with running(self.path) as base:
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(base+"readyz", headers={"X-Size": "x"*9000}), timeout=5)
            self.assertEqual(error.exception.code, 431)
            error.exception.close()
        with intake.database(self.path) as db:
            db.execute("UPDATE record SET digest='corrupted'")
        self.denied(self.path)

    def test_quarantine(self):
        row, digest = prepare(self.path)
        operations.signoff(self.path, self.command("candidate"))
        archive = self.path.with_suffix(".archive")
        restored = self.path.with_suffix(".restore")
        self.command("backup", archive)
        self.command("backup", archive, ok=False)
        with intake.database(self.path) as db:
            intake.decide(db, 1, "revoke")
        self.command("restore", restored, path=archive)
        for path in (archive, restored):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.denied(path)
            self.command("candidate", path=path, ok=False)
            with closing(connect(path, readonly=True)) as db:
                operations.integrity(db)
                self.assertEqual(db.execute("SELECT id FROM asset").fetchone(), (digest,))
                self.assertEqual(db.execute("SELECT url FROM record").fetchone(), (row["url"],))
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute("SELECT * FROM pilot_signoff")
        os.chmod(archive, 0o644)
        self.command("restore", self.path.with_suffix(".other"), path=archive, ok=False)
