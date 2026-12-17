import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from threading import Thread
from app import EVENTS, application, edition
from wsgiref.simple_server import make_server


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

    def test_http(self):
        with make_server("127.0.0.1", 0, application) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
            base = f'http://127.0.0.1:{server.server_port}'
            with urlopen(base) as page:
                self.assertIn("default-src 'none'", page.headers['Content-Security-Policy'])
            for path in ('/.git/config', '/../app.py', '/api/day?lang=fr',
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
