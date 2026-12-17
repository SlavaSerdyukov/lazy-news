import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from multiprocessing import get_context
from app import EVENTS, edition, server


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
                     '/api/day?lang=en&url=http://localhost'):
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
        from editorial import migrate, stage, decide, select, change_rights

        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "demo.sqlite3"
            migrate(db)
            stage(db, Path(__file__).with_name("sample.json").read_bytes())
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
