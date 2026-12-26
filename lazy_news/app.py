"""Offline demo. No general file serving or remote data."""
import argparse
import errno
import logging
import re
import sqlite3
from functools import partial
import json
from http import HTTPStatus
from pathlib import Path
from typing import Literal, TypedDict

if __name__ == "__main__":
    from lazy_news import prerequisites
    prerequisites.reader()

from waitress import create_server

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
    root = Path(__file__).parent / "static"
    pages = {"/": ("text/html", (root / "index.html").read_bytes()),
             "/style.css": ("text/css", (root / "style.css").read_bytes()),
             "/theme.js": ("text/javascript", (root / "theme.js").read_bytes()),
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


def application(env, start_response, database=None, pilot=None, rehearsal=False, yesterday=None):
    pages = PAGES
    if pilot is not None:
        from lazy_news import reader
        from lazy_news import operations
        mode = "rehearsal" if rehearsal else "pilot"
        pages = reader.PAGES
    two_days = pilot is not None and rehearsal and yesterday is not None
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
    elif pilot is not None and path == "/healthz":
        pass
    elif pilot is not None and path == "/readyz":
        try:
            reader.edition(pilot, mode=mode)
        except operations.ERRORS:
            status = 503
    elif pilot is not None and re.fullmatch(r"/media/[0-9a-f]{64}", path):
        try:
            body = reader.edition(pilot, image=path[7:], mode=mode)
            mime = "image/png"
        except operations.ERRORS:
            status = 404
    elif two_days and path == "/api/yesterday":
        try:
            body = json.dumps(yesterday(), allow_nan=False).encode()
            mime = "application/json"
        except operations.ERRORS:
            status = 503
    elif pilot is not None and path == "/api/pilot":
        try:
            body = json.dumps(reader.edition(pilot, mode=mode), allow_nan=False).encode()
            mime = "application/json"
        except operations.ERRORS:
            status = 503
    elif pilot is None and path == "/api/selected" and database is not None:
        from lazy_news.editorial import selected
        try:
            body = json.dumps(selected(database), allow_nan=False).encode()
            mime = "application/json"
        except (ValueError, OSError, sqlite3.Error, OverflowError, RecursionError):
            status = 503
    elif path not in pages:
        status = 404
    else:
        mime, body = pages[path]
        if two_days and path == "/":
            body = body.replace(b'<html lang="ru">', b'<html lang="ru" data-fiction-days>')
    content_type = mime if mime == "image/png" else mime + "; charset=utf-8"
    headers = HEADERS + [("Content-Type", content_type),
                         ("Content-Length", str(len(body)))]
    if status == 405:
        headers.append(("Allow", "GET"))
    start_response(f"{status} {HTTPStatus(status).phrase}", headers)
    return [body]


def server(port: int = 8080, database: Path | None = None, *, pilot: Path | None = None, rehearsal=False, yesterday=None):
    return create_server(
        partial(application, database=database, pilot=pilot, rehearsal=rehearsal,
                yesterday=yesterday), host="127.0.0.1", port=port, threads=4,
        backlog=32, connection_limit=32, channel_timeout=15, cleanup_interval=5, max_request_header_size=8192,
        max_request_body_size=1024, expose_tracebacks=False,
    )


def run(port, database=None, *, pilot=None, rehearsal=False, yesterday=None):
    logging.disable(logging.CRITICAL)
    try:
        httpd = server(port, database, pilot=pilot, rehearsal=rehearsal, yesterday=yesterday)
        print(f"http://127.0.0.1:{httpd.effective_port}/", flush=True)
        httpd.run()
    except OSError as exc:
        if rehearsal and exc.errno == errno.EADDRINUSE:
            raise SystemExit(f"Port {port} is busy. Try sh reader.sh rehearse --port 0")
        if pilot is not None and exc.errno == errno.EADDRINUSE:
            raise SystemExit(f"Port {port} is busy. Retry the same pilot command with --port 0 "
                             "instead of a fixed port. Open only the printed address.")
        raise SystemExit("Loopback unavailable")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--synthetic-db", type=Path)
    mode.add_argument("--pilot-db", type=Path)
    mode.add_argument("--rehearsal-db", type=Path)
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("invalid port")
    logging.disable(logging.CRITICAL)
    if args.pilot_db:
        from lazy_news import operations
        from lazy_news import reader
        try:
            reader.edition(args.pilot_db, mode="pilot", full=True)
        except operations.ERRORS:
            raise SystemExit("Pilot unavailable")
    run(args.port, args.synthetic_db, pilot=args.pilot_db or args.rehearsal_db,
        rehearsal=args.rehearsal_db is not None)
