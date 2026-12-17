import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import editorial
import intake

CLOCK = datetime(2031, 1, 2, 12, tzinfo=timezone.utc)
SAMPLE = dict(provider="fixture", item="demo0001", url="https://fixture.invalid/releases/demo0001/",
              published="2031-01-01", captured="2031-01-02T10:00:00Z", reviewed="2031-01-02T11:00:00Z",
              author="Fictional Desk", credit="Fictional Desk", policy="https://fixture.invalid/policy",
              license="https://fixture.invalid/license", rights="private-storage-summary-translation",
              exceptions="checked-first-party-text-only", images="denied", locator="Paragraph 1",
              changes="abridged-and-translated", ai="none", en="Fiction. Two moons rose over Liro.",
              ru="Вымысел. Над Лиро взошли две луны.")


def raw(**changes):
    return json.dumps(SAMPLE | changes).encode()


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("intake.now", return_value=CLOCK))
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "test.sqlite3"
        with intake.database(self.path, init=True):
            pass

    def test_rights_schema(self):
        for key in SAMPLE:
            with self.subTest(key=key), self.assertRaises(ValueError):
                intake.validate(json.dumps({k: v for k, v in SAMPLE.items() if k != key}).encode())
        for changes in (dict(provider="gv"), dict(credit="ESO"), dict(license="unknown"),
                        dict(ai=""), dict(ai="yes"), dict(exceptions="unknown"), dict(images="allow"),
                        dict(author=" "), dict(ru="English"), dict(locator="<img>"),
                        dict(en="x"*281), dict(published="2031-02-30"), dict(rights="pending"),
                        dict(reviewed="2031-01-02T09:00:00Z"), dict(reviewed="2032-01-01T00:00:00Z"),
                        dict(image_url="https://fixture.invalid/")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                intake.validate(raw(**changes))
        for data in (raw().replace(b'{', b'{"ai":"none",'), b" "*4097, b'[]'):
            with self.assertRaises(ValueError):
                intake.validate(data)

    def test_eso_path_with_fictional_text(self):
        prefix, _, credit, policy, license_url = intake.PROVIDERS["eso"]
        fields = dict(provider="eso", item="eso0000", credit=credit, policy=policy,
                      license=license_url, ai="AI-assisted summary and translation")
        valid = prefix + "eso0000/"
        self.assertEqual(intake.validate(raw(url=valid, **fields))["url"], valid)
        for url in (valid.replace("https:", "http:"), valid.replace(".org", ".org@127.0.0.1"),
                    valid.replace(".org", ".org.invalid"), valid+"?query", valid+"#photo",
                    prefix+"../eso0000/", prefix+"%65so0000/", prefix+"eso0001/"):
            with self.assertRaises(ValueError):
                intake.validate(raw(url=url, **fields))

    def test_correction_no_fallback(self):
        with intake.database(self.path) as db:
            rid = intake.stage(db, raw())
            self.assertEqual(intake.stage(db, raw()), rid)
            with self.assertRaises(ValueError):
                intake.stage(db, raw(en="Conflicting capture"))
            with self.assertRaises(ValueError):
                intake.select(db, 0, [rid])
            intake.decide(db, rid, "approve")
            first = intake.select(db, 0, [rid])
            self.assertFalse(intake.preview(db)["publishable"])
            self.assertEqual(intake.stage(db, raw(captured="2031-01-02T10:20:00Z")), rid)
            with self.assertRaises(ValueError):
                intake.stage(db, raw(captured="2031-01-02T10:20:00Z", en="Changed without review"))
            new = intake.stage(db, raw(captured="2031-01-02T10:30:00Z",
                                       reviewed="2031-01-02T11:30:00Z",
                                       en="Fiction. Liro saw two moons."))
            with self.assertRaises(ValueError):
                intake.decide(db, rid, "approve")
            intake.decide(db, new, "approve")
            with self.assertRaises(ValueError):
                intake.preview(db)
            with self.assertRaises(ValueError):
                intake.select(db, 0, [new])
            intake.select(db, first, [new])
            intake.decide(db, new, "withdraw")
            self.assertEqual(intake.stage(db, raw()), rid)
            with self.assertRaises(ValueError):
                intake.preview(db)
            intake.decide(db, new, "revoke")
            with self.assertRaises(ValueError):
                intake.stage(db, raw(captured="2031-01-02T10:45:00Z", reviewed="2031-01-02T11:45:00Z"))

    def test_expiry_and_tamper(self):
        with intake.database(self.path) as db:
            rid = intake.stage(db, raw())
            intake.decide(db, rid, "approve")
            intake.select(db, 0, [rid])
            self.clock.return_value = CLOCK + timedelta(hours=23)
            with self.assertRaises(ValueError):
                intake.preview(db)
            self.clock.return_value = CLOCK
            db.execute("UPDATE record SET digest='broken'")
            with self.assertRaises(ValueError):
                intake.preview(db)
            intake.decide(db, rid, "revoke")

    def test_isolated_schema(self):
        with intake.database(self.path, init=True) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (301,))
        with self.assertRaises(ValueError):
            editorial.selected(self.path)
        foreign = self.path.with_name("synthetic.sqlite3")
        editorial.migrate(foreign)
        with self.assertRaises(ValueError), intake.database(foreign, init=True):
            pass
        self.assertEqual(editorial.preview(foreign), [])
        empty = self.path.with_name("rollback.sqlite3")
        with patch.object(intake, "SCHEMA", intake.SCHEMA + ("INVALID SQL",)):
            with self.assertRaises(sqlite3.Error), intake.database(empty, init=True):
                pass
        with intake.database(empty, init=True) as db:
            self.assertFalse(db.execute("SELECT * FROM record").fetchall())

    def test_cli_rejection(self):
        result = subprocess.run([sys.executable, Path(intake.__file__), self.path, "stage"],
                                input=b"x"*4097, capture_output=True, timeout=5)
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (1, b"", b"Manual intake rejected\n"))
