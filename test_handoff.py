"""Unsigned local intake never selects an imported file."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import handoff
import intake


class Handoff(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.db = Path(folder) / "test.sqlite3"
        with intake.database(self.db, init=True):
            pass
        self.draft = self.db.with_suffix(".json")
        self.raw = subprocess.check_output([sys.executable, handoff.__file__, "--example"])
        self.draft.write_bytes(self.raw)
        self.draft.chmod(0o600)

    def test_read_only_check(self):
        for action in ("check", "stage"):
            proc = subprocess.run([sys.executable, handoff.__file__, self.db, action, self.draft],
                                  input=b"REVIEWED AND STAGE\n", capture_output=True, timeout=6)
            self.assertEqual(proc.returncode == 0, action == "check")
            self.assertIn(b"UNAPPROVED", proc.stdout)
        with intake.database(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM record").fetchone(), (0,))
            with self.assertRaises(ValueError):
                intake.stage(db, self.raw)

    def test_fixture_confirmation_stages_only(self):
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout") as output:
            output.isatty.return_value = True
            with patch("builtins.input", return_value="no"), self.assertRaises(ValueError):
                handoff.review(self.db, self.raw, stage=True)
            with patch("builtins.input", return_value="REVIEWED AND STAGE"):
                handoff.review(self.db, self.raw, stage=True)
        with intake.database(self.db, readonly=True) as db:
            self.assertEqual(db.execute("SELECT action FROM decision").fetchall(), [("stage",)])
            self.assertEqual(db.execute("SELECT count(*) FROM edition").fetchone(), (0,))
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='pilot_signoff'").fetchone())

    def test_reject_untrusted(self):
        row = json.loads(self.raw)
        for change in (dict(reviewed=row["captured"]), dict(rights="granted"),
                       dict(story=row["story"] | {"review": "human-checked-evidence-rights-en-ru"}),
                       dict(published="2001-01-01"), dict(url="https://example.invalid/")):
            with self.assertRaises(ValueError):
                intake.inspect_pending(json.dumps(row | change).encode())
        with self.assertRaises(ValueError):
            intake.inspect_pending(self.raw + b" " * intake.LIMIT)
        self.draft.chmod(0o644)
        with self.assertRaises(ValueError):
            handoff.read_draft(self.draft)
