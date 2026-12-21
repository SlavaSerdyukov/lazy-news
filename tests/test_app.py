import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from multiprocessing import get_context
from lazy_news.app import EVENTS, edition, server


def serve_test(pipe, path=None):
    httpd = server(0, path)
    pipe.send(httpd.effective_port)
    httpd.run()


class Tests(unittest.TestCase):
    def test_pairs(self):
        ru, en = [edition(lang)["events"] for lang in ("ru", "en")]
        self.assertEqual(len(ru), 3)
        for i, (a, b) in enumerate(zip(ru, en, strict=True)):
            for item in (a, b):
                summary = item.pop("summary")
                self.assertIn(str(EVENTS[i][2]), summary.split())
            self.assertEqual(a, b)

    def test_bad_rows(self):
        for rows in (EVENTS * 2, [('https://evil', '12:00', 1, '{}', '{}')],
                     [('x', '12:00', 1, '<img>{}', '{}')],
                     [('x', '12:00', 1, '{}', '2')]):
            with self.assertRaises(ValueError):
                edition('ru', rows)

    def start_http(self, path=None):
        ctx = get_context("spawn")
        reader, writer = ctx.Pipe(duplex=False)
        process = ctx.Process(target=serve_test, args=(writer, path))
        process.start()
        self.addCleanup(process.join, 5)
        self.addCleanup(process.terminate)
        self.addCleanup(reader.close)
        writer.close()
        self.assertTrue(reader.poll(10))
        return f"http://127.0.0.1:{reader.recv()}"

    def test_http(self):
        base = self.start_http()
        with self.assertRaises(HTTPError) as err:
            urlopen(base, data=b"x" * 2048, timeout=5)
        self.assertEqual(err.exception.code, 413)
        with urlopen(base) as page:
            self.assertIn("default-src 'none'", page.headers['Content-Security-Policy'])
        for path in ("/api/selected", "/.git/config", '/../app.py', '/api/day?lang=fr',
                     '/lazy_news/app.py', '/tests/fixtures/sample.json', '/docs/PILOT.md',
                     '/lazy_news/static/pilot.js', '/api/day?lang=en&url=http://localhost'):
            with self.assertRaises(HTTPError) as err:
                urlopen(base + path)
            self.assertEqual(err.exception.code, 404)
        with self.assertRaises(HTTPError) as err:
            urlopen(Request(base, headers={'Host': 'example.invalid'}))
        self.assertEqual(err.exception.code, 400)
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            with self.assertRaises(HTTPError) as err:
                urlopen(Request(base + "/approve", method=method))
            self.assertEqual(err.exception.code, 405)

    def test_selected_api(self):
        import json
        import tempfile
        from pathlib import Path
        from lazy_news.editorial import migrate, stage, decide, select, change_rights

        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "demo.sqlite3"
            migrate(db)
            stage(db, (Path(__file__).parent / "fixtures" / "sample.json").read_bytes())
            url = self.start_http(db) + "/api/selected"
            change_rights(db, "grant")
            decide(db, "liro", 1, "approve")
            with self.assertRaises(HTTPError) as err:
                urlopen(url, timeout=5)
            self.assertEqual(err.exception.code, 503)
            select(db, [1], 0)
            with urlopen(url, timeout=5) as response:
                data = json.load(response)
                self.assertTrue(data["demo"])
                self.assertFalse(data["publishable"])
                event, = data["events"]
                self.assertEqual(event["revision"], 1)
                for lang in ("ru", "en"):
                    self.assertIn("12", event[lang])
            change_rights(db, "revoke")
            with self.assertRaises(HTTPError) as err:
                urlopen(url, timeout=5)
            self.assertEqual(err.exception.code, 503)

    def test_historical_v1_selection(self):
        import json
        import os
        import tempfile
        from pathlib import Path
        from lazy_news.editorial import connect, migrate, transaction, change_rights, select, decide

        def snapshot(db):
            return {table: db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
                    for table in ("article", "revision", "history")}

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.sqlite3"
            legacy = connect(path, create=True)
            try:
                legacy.executescript((Path(__file__).parent / "fixtures" / "fixture_v1.sql").read_text())
                self.assertEqual(legacy.execute("PRAGMA user_version").fetchone(), (1,))
                before = snapshot(legacy)
            finally:
                legacy.close()

            migrate(path)
            with transaction(path, readonly=True) as db:
                self.assertEqual(snapshot(db), before)
                self.assertEqual(db.execute("SELECT uid,action FROM audit").fetchall(),
                                 [(os.getuid(), "migrate")])

            url = self.start_http(path) + "/api/selected"

            def unavailable():
                with self.assertRaises(HTTPError) as error:
                    urlopen(url, timeout=5)
                self.assertEqual(error.exception.code, 503)

            unavailable()
            with self.assertRaises(ValueError):
                select(path, [2], 0)
            change_rights(path, "grant")
            unavailable()
            # Liro's original approval was superseded and its correction withdrawn.
            for revision in (1, 3):
                with self.assertRaises(ValueError):
                    select(path, [revision], 0)
                with self.assertRaises(ValueError):
                    decide(path, "liro", revision, "approve")
            unavailable()
            select(path, [2], 0)
            with urlopen(url, timeout=5) as response:
                event, = json.load(response)["events"]
                self.assertEqual((event["event"], event["revision"]), ("tavi", 2))
            with transaction(path, readonly=True) as db:
                self.assertEqual(snapshot(db), before)
