"""Offline demo. No general file serving or remote data."""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DAY = "2032-05-17"
# ID, UTC, shared quantity, Russian and English templates
EVENTS = (
    ("rail", "16:30", 12,
     "На острове Лиро открыли ветку трамвая с {} остановками.",
     "A tram line with {} stops opened on Liro Island."),
    ("sky", "11:20", 24,
     "Обсерватория Тави опубликовала {} снимка туманности Неро.",
     "Tavi Observatory released {} images of the Nero Nebula."),
    ("sea", "07:05", 10,
     "В заливе Мира установили {} буёв для измерения температуры воды.",
     "{} buoys were installed in Mira Bay to measure water temperature."),
)


def edition(lang, rows=EVENTS):
    result = []
    seen = set()
    for key, clock, count, ru, en in rows:
        if key in seen or not re.fullmatch('[a-z]+', key):
            raise ValueError("Invalid or duplicate ID")
        seen.add(key)
        for template in (ru, en):
            if template.count('{}') != 1 or re.search('[0-9<>]', template):
                raise ValueError("Review bilingual templates")
        result.append(dict(id=key, published=f"{DAY}T{clock}:00Z",
                           summary={"ru": ru, "en": en}[lang].format(count),
                           source=f"/source/{key}"))
    return dict(demo=True, date=DAY, language=lang, events=result)


def routes():
    root = Path(__file__).parent
    pages = {"/": ("text/html", (root / "index.html").read_bytes()),
             "/style.css": ("text/css", (root / "style.css").read_bytes()),
             "/feed.js": ("text/javascript", (root / "feed.js").read_bytes())}
    for lang in ("ru", "en"):
        data = edition(lang)
        pages["/api/day?lang=" + lang] = (
            "application/json", json.dumps(data, ensure_ascii=False).encode())
    for key, clock, count, ru, en in EVENTS:
        note = (f"ВЫМЫСЕЛ / FICTION · Lazy News Demo · {key}\n"
                f"{DAY} {clock} UTC\n\n{ru.format(count)}\n{en.format(count)}")
        pages["/source/" + key] = ("text/plain", note.encode())
    return pages


class Handler(BaseHTTPRequestHandler):
    pages = routes()

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_error(400)
            return
        mime, body = self.pages.get(self.path, ("text/plain", b"Unknown route"))
        self.send_response(200 if self.path in self.pages else 404)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8080), Handler) as server:
        server.serve_forever()
