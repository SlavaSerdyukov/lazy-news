"""Private manual intake. No HTTP, asset fetching, model calls or publication."""
import argparse
import hashlib
import json
import os
import unicodedata
import re
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lazy_news import facts
from lazy_news import stories
from lazy_news.editorial import connect
from lazy_news.importer import timestamp, unique

LIMIT = 4096
PUBLIC_FACTS = {
    "fed": ("https://www.federalreserve.gov/newsevents/pressreleases/monetary",
            "%Y%m%da.htm", "Federal Reserve Board", "https://www.federalreserve.gov/disclaimer.htm"),
    "bls": ("https://www.bls.gov/news.release/archives/empsit_",
            "%m%d%Y.htm", "U.S. Bureau of Labor Statistics", "https://www.bls.gov/opub/copyright-information.htm"),
}
PROVIDERS = {
    "eso": ("https://www.eso.org/public/news/", r"eso[0-9]{4}", "ESO",
            "https://www.eso.org/public/outreach/copyright/",
            "https://creativecommons.org/licenses/by/4.0/"),
    "fixture": ("https://fixture.invalid/releases/", r"demo[0-9]{4}", "Fictional Desk",
                "https://fixture.invalid/policy", "https://fixture.invalid/license"),
}
FIELDS = set("provider item url published captured author credit policy license reviewed "
             "rights exceptions locator ru en changes ai images".split())


def now():
    return datetime.now(timezone.utc)


class PayloadTooLarge(ValueError):
    pass


def validate(raw: bytes):
    return _validate(raw, pending=False)


def inspect_pending(raw: bytes):
    return _validate(raw, pending=True)


def _validate(raw, *, pending):
    if len(raw) > LIMIT:
        raise PayloadTooLarge("input file")
    row = json.loads(raw.decode(), object_pairs_hook=unique)
    if pending:
        if type(row) is not dict or "reviewed" in row or not ({"story", "fact"} & row.keys()):
            raise ValueError("unsigned daily draft required")
        # Temporary clock for date checks only. Never persist a preview.
        row["reviewed"] = now().strftime("%Y-%m-%dT%H:%M:%SZ")
    narrative = type(row) is dict and "story" in row
    story = row.pop("story") if narrative else None
    structured = type(row) is dict and "fact" in row
    fact = row.pop("fact") if structured else None
    if (not isinstance(row, dict) or row.keys() not in (FIELDS, FIELDS | {"status"})
            or any(type(v) is not str or not 1 <= len(v) <= 280 or v != v.strip()
                   or not v.isprintable() or '<' in v or '>' in v for v in row.values())):
        raise ValueError("schema")
    provider = row["provider"]
    if row.get("status", "reported") not in ("reported", "estimate", "preliminary"):
        raise ValueError("uncertainty")
    if narrative:
        if structured or row["changes"] != "original-bilingual-summary":
            raise ValueError("story format")
        expected, credit, policy, license_url = stories.check(row, story, now().date(), pending=pending)
        row["story"] = story
    elif structured:
        expected, credit, policy, license_url = facts.check(row, fact, now().date())
        row["fact"] = fact
    elif provider in PUBLIC_FACTS:
        prefix, fmt, credit, policy = PUBLIC_FACTS[provider]
        expected = prefix + datetime.strptime(row["published"], "%Y-%m-%d").strftime(fmt)
        license_url = policy
        if (row["item"] != row["published"] or row["author"] != credit
                or row.get("status") != ("estimate" if provider == "bls" else "reported")):
            raise ValueError("release")
    elif provider not in PROVIDERS:
        raise ValueError("provider")
    else:
        prefix, pattern, credit, policy, license_url = PROVIDERS[provider]
        if not re.fullmatch(pattern, row["item"]):
            raise ValueError("item")
        expected = prefix + row["item"] + "/"
    if (row["url"] != expected
            or row["credit"] != credit or row["policy"] != policy or row["license"] != license_url
            or row["rights"] != ("pending" if pending else "private-storage-summary-translation")
            or row["exceptions"] != ("pending" if pending else "checked-first-party-text-only")
            or row["images"] != "denied" or (not narrative and row["changes"] != "abridged-and-translated")
            or row["ai"] not in ("none", "AI-assisted summary and translation")):
        raise ValueError("scope")
    captured, reviewed = timestamp(row["captured"]), timestamp(row["reviewed"])
    published = datetime.strptime(row["published"], "%Y-%m-%d").date()
    current = now()
    if (published.isoformat() != row["published"] or published > captured.date()
            or not captured <= reviewed <= current < reviewed + timedelta(hours=24)):
        raise ValueError("dates")
    if not any("CYRILLIC" in unicodedata.name(c, "") and c.isalpha() for c in row["ru"]) or not re.search("[A-Za-z]", row["en"]):
        raise ValueError("languages")
    if pending:
        del row["reviewed"]
    return row


SCHEMA = (
    """CREATE TABLE record(id INTEGER PRIMARY KEY, url TEXT NOT NULL,
       captured TEXT NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL UNIQUE,
       UNIQUE(url,captured)) STRICT""",
    """CREATE TABLE decision(id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES record,
       action TEXT NOT NULL CHECK(action IN ('stage','approve','withdraw','revoke')),
       uid INTEGER NOT NULL, at_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
       UNIQUE(revision, action)) STRICT""",
    """CREATE TABLE edition(id INTEGER PRIMARY KEY, revisions TEXT NOT NULL,
       uid INTEGER NOT NULL, at_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP) STRICT""",
    "PRAGMA application_id=13001", "PRAGMA user_version=301",
)


@contextmanager
def database(path: Path, init=False, readonly=False):
    db = connect(path, create=init, readonly=readonly)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
        identity = (db.execute("PRAGMA application_id").fetchone()[0],
                    db.execute("PRAGMA user_version").fetchone()[0])
        if init and identity == (0, 0) and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
            for statement in SCHEMA:
                db.execute(statement)
        elif identity != (13001, 301):
            raise ValueError("foreign database")
        yield db
        db.commit()
    finally:
        db.close()


def log(db, rid, action):
    db.execute("INSERT INTO decision(revision,action,uid) VALUES(?,?,?)",
               (rid, action, os.getuid()))


def latest(db, url):
    return db.execute("""SELECT r.id,r.captured,d.action FROM record r
        JOIN decision d ON r.id=d.revision WHERE r.url=?
        ORDER BY r.id DESC,d.id DESC LIMIT 1""", (url,)).fetchone()


def fingerprint(row):
    # Reading the same reviewed version again is not a correction.
    version = {k: v for k, v in row.items() if k != "captured"}
    return hashlib.sha256(json.dumps(version, sort_keys=True).encode()).hexdigest()


def check_original_date(db, row):
    if "story" in row:
        event = row["story"]["event"]
        for url, in db.execute("SELECT DISTINCT url FROM record WHERE json_extract(payload, '$.story.event')=?",
                               (event,)):
            if url != row["url"]:
                raise ValueError("event already bound")
    if row["provider"] == "fixture" and "story" not in row:
        return
    first = db.execute("SELECT payload FROM record WHERE url=? ORDER BY id LIMIT 1",
                       (row["url"],)).fetchone()
    # The original can be expired. Read its date without requiring current eligibility.
    if first:
        original = json.loads(first[0], object_pairs_hook=unique)
        if not isinstance(original, dict) or original.get("published") != row["published"]:
            raise ValueError("original publication date changed")
        if original.get("story", {}).get("event") != row.get("story", {}).get("event"):
            raise ValueError("event identity changed")


def stored_payload(row):
    payload = json.dumps(row, sort_keys=True, ensure_ascii=False)
    if len(payload.encode()) > LIMIT:
        raise PayloadTooLarge("stored record")
    return payload


def check_revision(db, row, reviewed):
    last = latest(db, row["url"])
    if last and (last[2] == "revoke" or row["captured"] <= last[1]):
        raise ValueError("revoked or stale")
    if last:
        old = db.execute("SELECT payload FROM record WHERE id=?", (last[0],)).fetchone()[0]
        if reviewed <= json.loads(old)["reviewed"]:
            raise ValueError("fresh review required")


def stage(db, raw):
    row = validate(raw)
    check_original_date(db, row)
    payload = stored_payload(row)
    digest = fingerprint(row)
    prior = db.execute("SELECT id FROM record WHERE digest=?", (digest,)).fetchone()
    if prior:
        return prior[0]
    check_revision(db, row, row["reviewed"])
    rid = db.execute("INSERT INTO record(url,captured,payload,digest) VALUES(?,?,?,?)",
                     (row["url"], row["captured"], payload, digest)).lastrowid
    log(db, rid, "stage")
    return rid


def check(db, rid, action):
    record = db.execute("SELECT url,captured,payload,digest FROM record WHERE id=?", (rid,)).fetchone()
    if not record:
        raise ValueError("unknown revision")
    url, stamp, payload, digest = record
    if latest(db, url) != (rid, stamp, action):
        raise ValueError("stale decision")
    row = validate(payload.encode())
    check_original_date(db, row)
    if (row["url"] != url or row["captured"] != stamp
            or fingerprint(row) != digest):
        raise ValueError("provenance")
    return row


def decide(db, rid, action):
    if action == "approve":
        check(db, rid, "stage")
    else:
        # Allow takedown even after evidence expires.
        row = db.execute("SELECT url FROM record WHERE id=?", (rid,)).fetchone()
        current = latest(db, row[0]) if row else None
        if (not current or current[0] != rid or current[2] == "revoke"
                or action not in ("withdraw", "revoke")
                or (action == "withdraw" and current[2] == "withdraw")):
            raise ValueError("invalid takedown")
    log(db, rid, action)


def assemble(db, ids):
    if (type(ids) is not list or not 1 <= len(ids) <= 8
            or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError("edition")
    rows = [check(db, rid, "approve") for rid in ids]
    check_group(db, rows)
    return dict(private=True, publishable=False, synthetic=rows[0]["provider"] == "fixture",
                records=rows)


def check_group(db, rows):
    """Shared constraints for proposed drafts and approved selections."""
    primary = {row["url"] for row in rows}
    if len(primary) != len(rows):
        raise ValueError("duplicate primary")
    keys = [(r["fact"]["metric"], r["fact"]["period"]) for r in rows if "fact" in r]
    for lang in ("en", "ru"):
        copies = [" ".join(r[lang].casefold().split()) for r in rows if "story" in r]
        if len(copies) != len(set(copies)):
            raise ValueError("duplicate story copy")
    keys.extend(("story", r["story"]["event"]) for r in rows if "story" in r)
    references = [ref["url"] for row in rows if "fact" in row for ref in row["fact"]["support"]]
    references.extend(ref["url"] for row in rows for ref in stories.documents(row))
    if len(set(references)) != len(references) or any(url in primary or latest(db, url) for url in references):
        raise ValueError("reused evidence")
    if keys and (len(keys) != len(rows) or len(set(keys)) != len(keys)):
        raise ValueError("duplicate claim or mixed context")
    if len({r["provider"] == "fixture" for r in rows}) != 1:
        raise ValueError("mixed fixture and real data")


def select(db, expected, ids):
    if db.execute("SELECT coalesce(max(id),0) FROM edition").fetchone()[0] != expected:
        raise ValueError("stale edition")
    assemble(db, ids)
    return db.execute("INSERT INTO edition(revisions,uid) VALUES(?,?)",
                      (json.dumps(ids), os.getuid())).lastrowid


def preview(db, *, include_ids=False):
    row = db.execute("SELECT id,revisions FROM edition ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        raise ValueError("no edition")
    ids = json.loads(row[1])
    snapshot = dict(edition=row[0], **assemble(db, ids))
    return (snapshot, ids) if include_ids else snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check")
    for action in ("init", "stage", "preview"):
        commands.add_parser(action)
    for action in ("approve", "withdraw", "revoke"):
        commands.add_parser(action).add_argument("revision", type=int)
    cmd = commands.add_parser("select")
    cmd.add_argument("expected", type=int)
    cmd.add_argument("ids", nargs="+", type=int)
    args = parser.parse_args()
    if args.action == "check":
        row = validate(sys.stdin.buffer.read(LIMIT + 1))
        if "fact" not in row and "story" not in row:
            raise ValueError("context only")
        with database(args.path, readonly=True) as db:
            check_original_date(db, row)
        print("Mechanical checks passed. Human evidence and translation review required.")
        return
    result = None
    with database(args.path, init=args.action == "init", readonly=args.action == "preview") as db:
        if args.action == "stage":
            result = stage(db, sys.stdin.buffer.read(LIMIT + 1))
        elif args.action == "preview":
            result = preview(db)
        elif args.action == "select":
            result = select(db, args.expected, args.ids)
        elif args.action != "init":
            decide(db, args.revision, args.action)
    if result is not None:
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error, OverflowError, RecursionError):
        sys.exit("Manual intake rejected")
