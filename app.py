"""Offline demo. No general file serving or remote data."""
import argparse
import re
import sqlite3
from functools import partial
import json
import re
from http import HTTPStatus
from waitress import create_server
from pathlib import Path
from typing import Literal, TypedDict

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


class Card(TypedDict):
    id: str
    published: str
    summary: str
    source: str


class Edition(TypedDict):
    demo: Literal[True]
    date: str
    language: Literal["ru", "en"]
    events: list[Card]


def edition(lang: Literal["ru", "en"], rows=EVENTS) -> Edition:
    result = []
    seen = set()
    for key, clock, count, ru, en in rows:
        if key in seen or not re.fullmatch('[a-z]+', key):
            raise ValueError("Invalid or duplicate ID")
        seen.add(key)
        for template in (ru, en):
            if template.count('{}') != 1 or re.search('[0-9<>]', template):
                raise ValueError("Review bilingual templates")
        result.append(Card(id=key, published=f"{DAY}T{clock}:00Z",
                           summary={"ru": ru, "en": en}[lang].format(count),
                           source=f"/source/{key}"))
    return Edition(demo=True, date=DAY, language=lang, events=result)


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


PAGES = routes()
HEADERS = [
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"),
    ("X-DNS-Prefetch-Control", "off"),
    ("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
     "style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'"),
]


def application(env, start_response, database=None, pilot=None):
    pages = PAGES
    if pilot is not None:
        import reader
        pages = reader.PAGES
    path = env["PATH_INFO"]
    if env["QUERY_STRING"]:
        path += "?" + env["QUERY_STRING"]
    status, mime, body = 200, "text/plain", b""
    if env.get("HTTP_HOST") != "127.0.0.1:" + env["SERVER_PORT"]:
        status = 400
    elif env["REQUEST_METHOD"] != "GET":
        status = 405
    elif env.get("CONTENT_LENGTH") not in (None, "", "0"):
        status = 400
    elif pilot is not None and re.fullmatch(r"/media/[0-9a-f]{64}", path):
        try:
            body = reader.edition(pilot, image=path[7:])
            mime = "image/png"
        except (ValueError, OSError, sqlite3.Error, OverflowError, RecursionError):
            status = 404
    elif pilot is not None and path == "/api/pilot":
        try:
            body = json.dumps(reader.edition(pilot), allow_nan=False).encode()
            mime = "application/json"
        except (ValueError, OSError, sqlite3.Error, OverflowError, RecursionError):
            status = 503
    elif pilot is None and path == "/api/selected" and database is not None:
        from editorial import selected
        try:
            body = json.dumps(selected(database), allow_nan=False).encode()
            mime = "application/json"
        except (ValueError, OSError, sqlite3.Error, OverflowError, RecursionError):
            status = 503
    elif path not in pages:
        status = 404
    else:
        mime, body = pages[path]
    content_type = mime if mime == "image/png" else mime + "; charset=utf-8"
    headers = HEADERS + [("Content-Type", content_type),
                         ("Content-Length", str(len(body)))]
    if status == 405:
        headers.append(("Allow", "GET"))
    start_response(f"{status} {HTTPStatus(status).phrase}", headers)
    return [body]


def server(port: int = 8080, database: Path | None = None, *, pilot: Path | None = None):
    return create_server(
        partial(application, database=database, pilot=pilot), host="127.0.0.1", port=port, threads=4,
        connection_limit=64, channel_timeout=15, max_request_header_size=8192,
        max_request_body_size=1024, expose_tracebacks=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--synthetic-db", type=Path)
    mode.add_argument("--pilot-db", type=Path)
    args = parser.parse_args()
    server(database=args.synthetic_db, pilot=args.pilot_db).run()
