import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from multiprocessing import get_context
from app import EVENTS, edition, server


def serve_test(pipe):
    httpd = server(0)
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

    def test_http(self):
        ctx = get_context("spawn")
        reader, writer = ctx.Pipe(duplex=False)
        process = ctx.Process(target=serve_test, args=(writer,))
        process.start()
        self.addCleanup(process.join, 5)
        self.addCleanup(process.terminate)
        self.addCleanup(reader.close)
        writer.close()
        self.assertTrue(reader.poll(10))
        base = f"http://127.0.0.1:{reader.recv()}"
        with self.assertRaises(HTTPError) as err:
            urlopen(base, data=b"x" * 2048, timeout=5)
        self.assertEqual(err.exception.code, 413)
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
