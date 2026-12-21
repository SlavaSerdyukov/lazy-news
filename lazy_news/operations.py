"""Offline sign-off and quarantine. The reader performs no writes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import struct
import zlib
import tempfile

from lazy_news import assets
from lazy_news import intake
from lazy_news.editorial import connect

ARCHIVE = 13002
RESTORED = 13003
ERRORS = (ValueError, OSError, sqlite3.Error, OverflowError, RecursionError, TypeError, KeyError, struct.error, zlib.error)


def integrity(db):
    if (db.execute("PRAGMA integrity_check(1)").fetchone() != ("ok",)
            or db.execute("PRAGMA foreign_key_check").fetchone()):
        raise ValueError("invalid snapshot")


def candidate(db, snapshot, ids, *, full=False):
    if snapshot["synthetic"]:
        raise ValueError("fixture")
    if full:
        integrity(db)
    edition = snapshot["edition"]
    when, = db.execute("SELECT at_utc FROM edition WHERE id=?", (edition,)).fetchone()
    if when[:10] != intake.now().date().isoformat():
        raise ValueError("selection expired")
    has_media = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='asset'").fetchone()
    parts = [edition, when, ids, snapshot["records"]]
    for rid, row in zip(ids, snapshot["records"], strict=True):
        if not ("story" in row or "fact" in row):
            raise ValueError("context only")
        if has_media:
            media = db.execute("SELECT id,binding,metadata,png FROM asset WHERE revision=?", (rid,)).fetchone()
            if media:
                digest, binding, metadata, png = media
                if (hashlib.sha256(png).hexdigest() != digest
                        or assets.binding(rid, digest, metadata) != binding
                        or (full and assets.sanitize(png) != png)):
                    raise ValueError("media integrity")
                parts.append([rid, digest, binding])
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def require_signoff(db, snapshot, ids, full=False):
    token = candidate(db, snapshot, ids, full=full)
    if not db.execute("SELECT 1 FROM pilot_signoff WHERE fingerprint=? AND operator=?",
                      (token, os.getuid())).fetchone():
        raise ValueError("unsigned selection")


def signoff(path, expected):
    with intake.database(path) as db:
        token = candidate(db, *intake.preview(db, include_ids=True), full=True)
        if token != expected:
            raise ValueError("selection changed")
        db.execute("""CREATE TABLE IF NOT EXISTS pilot_signoff(
            fingerprint TEXT PRIMARY KEY, operator INTEGER NOT NULL,
            signed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP) STRICT""")
        db.execute("INSERT INTO pilot_signoff(fingerprint,operator) VALUES (?,?)",
                   (token, os.getuid()))


def quarantine(path, destination, restore=False):
    """No overwrite or promotion. A restored file is for isolated inspection only."""
    parent = destination.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        raise ValueError("private directory required")
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        tmp = Path(folder) / "snapshot"
        source = connect(path, readonly=True)
        try:
            source.execute("BEGIN")
            expected = ARCHIVE if restore else 13001
            if (source.execute("PRAGMA application_id").fetchone() != (expected,)
                    or source.execute("PRAGMA user_version").fetchone() != (301,)):
                raise ValueError("wrong database")
            integrity(source)
            target = connect(tmp, create=True)
            try:
                source.backup(target)
                target.execute(f"PRAGMA application_id={RESTORED if restore else ARCHIVE}")
                target.execute("DROP TABLE IF EXISTS pilot_signoff")
                integrity(target)
            finally:
                target.close()
        finally:
            source.close()
        os.link(tmp, destination)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("candidate")
    commands.add_parser("preflight")
    sign = commands.add_parser("sign-off")
    sign.add_argument("fingerprint")
    sign.add_argument("--human-reviewed", action="store_true", required=True)
    for cmd in ("backup", "restore"):
        commands.add_parser(cmd).add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.action == "candidate":
        with intake.database(args.database, readonly=True) as db:
            print(candidate(db, *intake.preview(db, include_ids=True), full=True))
        return
    if args.action == "preflight":
        from lazy_news import reader
        reader.edition(args.database, mode="pilot", full=True)
    elif args.action == "sign-off":
        signoff(args.database, args.fingerprint)
    else:
        quarantine(args.database, args.destination, restore=args.action == "restore")
    print("OK")


if __name__ == "__main__":
    try:
        main()
    except ERRORS:
        raise SystemExit("Operation rejected")
