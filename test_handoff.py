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

    def test_two_document_size_gate(self):
        before = self.db.read_bytes()
        for size, reason in ((4097, "stored record"), (4240, "finalized record")):
            raw = boundary(size)
            self.assertLess(len(raw), intake.LIMIT)
            self.draft.write_bytes(raw)
            for action in ("check", "stage"):
                result = subprocess.run([sys.executable, handoff.__file__, self.db, action,
                                         self.draft], capture_output=True, timeout=6)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(reason.encode(), result.stderr)
                self.assertIn(b"4096", result.stderr)
                self.assertFalse(result.stdout)
            with patch("builtins.input") as prompt, self.assertRaises(intake.PayloadTooLarge):
                handoff.review(self.db, raw, stage=True)
            prompt.assert_not_called()
            self.assertEqual(self.db.read_bytes(), before)

        raw = boundary(4096)
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout") as output:
            output.isatty.return_value = True
            handoff.review(self.db, raw)
            self.assertEqual(self.db.read_bytes(), before)
            with patch("builtins.input", return_value="REVIEWED AND STAGE") as prompt:
                handoff.review(self.db, raw, stage=True)
            prompt.assert_called_once()
        with intake.database(self.db, readonly=True) as db:
            intake.check(db, 1, "stage")
            self.assertEqual(len(db.execute("SELECT payload FROM record").fetchone()[0].encode()), 4096)


def boundary(size):
    """Build two fictional documents sized by finalized UTF-8 bytes."""
    from test_documents import documented
    import stories

    row = documented()
    row["author"] = "Example " + "x"*180
    claims = row["story"]["claims"]
    ref = dict(claims[0]["document"], kind="procedure", date=row["reviewed"][:10],
               url="https://www.dfat.gov.au/trade/agreements/not-yet-in-force/demo/next-steps")
    ref["issuer"], _, ref["terms"] = stories.DOCUMENTS["procedure"]
    claims.append(dict(claims[0], en="Liro plans its first bridges.",
                       ru="Лиро планирует первые мосты.", document=ref))
    for lang in ("en", "ru"):
        row[lang] += " " + claims[1][lang]
    for part in [row, *claims, *stories.documents(row)]:
        gap = size - len(json.dumps(row, ensure_ascii=False).encode())
        count = min(gap, 2 * (200 - len(part["locator"])))
        part["locator"] += "é" * (count // 2) + "x" * (count % 2)
    assert len(json.dumps(row, ensure_ascii=False).encode()) == size
    del row["reviewed"]
    row.update(rights="pending", exceptions="pending")
    row["story"]["review"] = "pending"
    for document in stories.documents(row):
        document["decision"] = "pending"
    return json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode()
