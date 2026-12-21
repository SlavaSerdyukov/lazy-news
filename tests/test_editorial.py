import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lazy_news.editorial import change_rights, PAIRS, decide, migrate, preview, stage, transaction
from lazy_news.importer import REVIEWED

RAW = (Path(__file__).parent / "fixtures" / "sample.json").read_bytes()
ROW = json.loads(RAW)[0]


class EditorialTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        migrate(self.path)
        change_rights(self.path, "grant")

    def test_schema(self):
        migrate(self.path)
        with self.assertRaises(sqlite3.IntegrityError), transaction(self.path) as db:
            db.execute("INSERT INTO history(revision,state) VALUES(99,'approved')")
        with transaction(self.path) as db:
            db.execute("PRAGMA user_version=3")
        with self.assertRaises(ValueError):
            migrate(self.path)
        with self.assertRaises(ValueError):
            preview(self.path)

    def test_atomic_migration(self):
        path = self.path.with_name("partial.sqlite3")
        path.touch(mode=0o600)
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE article(id INTEGER)")
        with self.assertRaises(sqlite3.Error):
            migrate(path)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (0,))
        self.assertFalse(db.execute("SELECT name FROM sqlite_master WHERE name='source'").fetchall())
        db.close()

    def test_retry_and_rollback(self):
        self.assertEqual(stage(self.path, RAW), [1])
        self.assertEqual(stage(self.path, json.dumps([ROW]).encode()), [1])
        url, published, fact = REVIEWED["tavi"]
        other = dict(ROW, id="tavi", url=url, published=published, fact=fact)
        stale = dict(ROW, captured="2032-05-17T16:50:00Z")
        with self.assertRaises(ValueError):
            stage(self.path, json.dumps([other, stale]).encode())
        with transaction(self.path) as db:
            self.assertEqual(db.execute("SELECT id FROM event").fetchall(), [("liro",)])

    def test_concurrent_import_and_review(self):
        def approve(_):
            try:
                return decide(self.path, "liro", 1, "approve")
            except ValueError:
                return 0

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(lambda raw: stage(self.path, raw), [RAW]*2)), [[1], [1]])
            self.assertEqual(sorted(pool.map(approve, range(2))), [0, 1])
        newer = dict(ROW, captured="2032-05-17T17:01:00Z")
        self.assertEqual(stage(self.path, json.dumps([newer]).encode()), [2])
        self.assertEqual(preview(self.path), [])
        with self.assertRaises(ValueError):
            decide(self.path, "liro", 1, "withdraw")

    def test_history(self):
        stage(self.path, RAW)
        self.assertEqual(preview(self.path), [])
        decide(self.path, "liro", 1, "approve")
        first, = preview(self.path)
        self.assertEqual(decide(self.path, "liro", 1, "correct"), 2)
        self.assertEqual(preview(self.path), [])
        decide(self.path, "liro", 2, "approve")
        revised, = preview(self.path)
        self.assertEqual(first.ru, revised.ru)
        self.assertNotEqual(first.en, revised.en)
        decide(self.path, "liro", 2, "withdraw")
        stage(self.path, RAW)
        self.assertEqual(preview(self.path), [])
        with self.assertRaises(ValueError):
            decide(self.path, "liro", 2, "approve")
        with transaction(self.path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM history").fetchone(), (5,))

    def test_invalid_pair_or_evidence(self):
        stage(self.path, RAW)
        with transaction(self.path) as db:
            db.execute("UPDATE revision SET en='13 stops'")
        with self.assertRaises(ValueError):
            decide(self.path, "liro", 1, "approve")
        with transaction(self.path) as db:
            db.execute("UPDATE revision SET en=?", (PAIRS['liro'][0],))
            db.execute("UPDATE source SET credit='unknown'")
        with self.assertRaises(ValueError):
            decide(self.path, "liro", 1, "approve")

    def test_private_database(self):
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        link = self.path.with_name("link")
        link.symlink_to(self.path)
        with self.assertRaises(ValueError):
            migrate(link)
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            preview(self.path)
        with self.assertRaises(ValueError):
            migrate(self.path)
        shared = self.path.parent / "shared"
        shared.mkdir()
        shared.chmod(0o755)
        with self.assertRaises(ValueError):
            migrate(shared / "db")
        self.assertFalse((shared / "db").exists())

    def test_concurrent_init(self):
        path = self.path.with_name("new.sqlite3")
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(migrate, [path] * 4))
        self.assertEqual(stage(path, RAW), [1])

    def test_upgrade(self):
        from lazy_news.editorial import SCHEMA, connect, selected
        old = self.path.with_name("old.sqlite3")
        db = connect(old, create=True)
        db.executescript(SCHEMA)
        db.execute("INSERT INTO source VALUES('fixture','Lazy News Demo','synthetic-only')")
        db.close()
        migrate(old)
        with transaction(old) as db:
            self.assertEqual(db.execute("SELECT id FROM source").fetchone(), ("fixture",))
        stage(old, RAW)
        with self.assertRaises(ValueError):
            decide(old, "liro", 1, "approve")
        with self.assertRaises(ValueError):
            selected(old)

    def test_selection_and_rejection(self):
        from lazy_news.editorial import select, selected
        url, published, fact = REVIEWED["tavi"]
        other = dict(ROW, id="tavi", url=url, published=published, fact=fact)
        stage(self.path, json.dumps([ROW, other]).encode())
        decide(self.path, "liro", 1, "approve")
        first = select(self.path, [1], 0)
        for ids in ([1, 2], [1, 1], [], [True]):
            with self.assertRaises(ValueError):
                select(self.path, ids, first)
        self.assertEqual(selected(self.path)["selection"], first)
        decide(self.path, "tavi", 2, "approve")
        with self.assertRaises(ValueError):
            select(self.path, [2], 0)
        select(self.path, [2, 1], first)
        self.assertEqual([e["event"] for e in selected(self.path)["events"]], ["tavi", "liro"])
        decide(self.path, "liro", 1, "correct")
        decide(self.path, "liro", 3, "reject")
        with self.assertRaises(ValueError):
            decide(self.path, "liro", 3, "approve")
        with self.assertRaises(ValueError):
            selected(self.path)

    def test_evidence_and_archival_restore(self):
        from lazy_news.editorial import archive, select, selected
        import os
        stage(self.path, RAW)
        decide(self.path, "liro", 1, "approve")
        select(self.path, [1], 0)
        restored = self.path.with_name("restored.sqlite3")
        archive(self.path, restored)
        with self.assertRaises(FileExistsError):
            archive(self.path, restored)
        with transaction(restored, readonly=True) as db:
            self.assertEqual(db.execute("SELECT fact FROM article").fetchone(), (ROW["fact"],))
            self.assertEqual(db.execute("SELECT DISTINCT uid FROM audit").fetchall(), [(os.getuid(),)])
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM article")
        with self.assertRaises(ValueError):
            selected(restored)
        with self.assertRaises(ValueError):
            change_rights(restored, "grant")
        with transaction(self.path) as db:
            db.execute("UPDATE article SET captured='invalid'")
        with self.assertRaises(ValueError):
            selected(self.path)
        decide(self.path, "liro", 1, "withdraw")
        with self.assertRaises(ValueError):
            selected(self.path)
