"""Private synthetic editorial store. The HTTP process never imports this module."""
import argparse
import hashlib
import json
import os
import stat
import sqlite3
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from importer import LIMIT, drafts, REVIEWED

# A closed set of reviewed translations for the synthetic pilot.
PAIRS = {
    "liro": ("A tram line with 12 stops opened on Liro Island.",
             "A 12-stop tram line opened on Liro Island."),
    "tavi": ("Tavi Observatory released 24 images of the Nero Nebula.",),
}

SCHEMA = """
CREATE TABLE source(id TEXT PRIMARY KEY CHECK(id='fixture'), credit TEXT NOT NULL,
                    license TEXT NOT NULL CHECK(license='synthetic-only')) STRICT;
CREATE TABLE event(id TEXT PRIMARY KEY, source TEXT NOT NULL REFERENCES source,
                   url TEXT NOT NULL UNIQUE) STRICT;
CREATE TABLE edition(day TEXT PRIMARY KEY) STRICT;
CREATE TABLE article(id INTEGER PRIMARY KEY, event TEXT NOT NULL REFERENCES event,
                     published TEXT NOT NULL, captured TEXT NOT NULL, digest TEXT NOT NULL,
                     fact TEXT NOT NULL, UNIQUE(event,captured)) STRICT;
CREATE TABLE revision(id INTEGER PRIMARY KEY, article INTEGER NOT NULL REFERENCES article,
                      day TEXT NOT NULL REFERENCES edition, ru TEXT NOT NULL, en TEXT NOT NULL,
                      UNIQUE(article,en), CHECK(length(ru)>0 AND length(en)>0)) STRICT;
CREATE TABLE history(id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revision,
                     state TEXT NOT NULL CHECK(state IN ('draft','approved','withdrawn')),
                     changed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                     UNIQUE(revision,state)) STRICT;
PRAGMA user_version=1;
"""


@dataclass(frozen=True)
class Pair:
    event: str
    revision: int
    ru: str
    en: str


def connect(path: Path, create=False):
    directory = path.parent.lstat()
    if (not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.getuid()
            or directory.st_mode & 0o077):
        raise ValueError("private directory required")
    if create:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except FileExistsError:
            pass
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or info.st_mode & 0o077):
        raise ValueError("private database required")
    return sqlite3.connect(path.absolute().as_uri() + "?mode=rw", uri=True, isolation_level=None)


@contextmanager
def transaction(path: Path):
    db = connect(path)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone() != (1,):
            raise ValueError("unexpected schema")
        yield db
        db.commit()
    finally:
        db.close()  # Rolls back incomplete writes.


def migrate(path: Path):
    db = connect(path, create=True)
    try:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
            db.commit()
        elif version != 1:
            raise ValueError("unsupported schema")
    finally:
        db.close()


LATEST = """
SELECT r.id,h.state,a.captured,r.ru,r.en,a.id,a.fact
FROM article a JOIN revision r ON r.article=a.id
JOIN history h ON h.revision=r.id
WHERE a.event=? ORDER BY r.id DESC,h.id DESC LIMIT 1
"""


def stage(path: Path, raw: bytes) -> list[int]:
    batch = drafts(raw)
    result = []
    with transaction(path) as db:
        for row in batch["records"]:
            digest = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
            key, stamp = row["id"], row["captured"]
            db.execute("INSERT INTO source VALUES(:source,:credit,:license) ON CONFLICT DO NOTHING", row)
            db.execute("INSERT INTO event VALUES(:id,:source,:url) ON CONFLICT(id) DO NOTHING", row)
            if db.execute("SELECT source,url FROM event WHERE id=?", (key,)).fetchone() != (
                    row["source"], row["url"]):
                raise ValueError("event conflict")
            prior = db.execute("SELECT id,digest FROM article WHERE event=? AND captured=?",
                               (key, stamp)).fetchone()
            if prior:
                if prior[1] != digest:
                    raise ValueError("version conflict")
                result.append(db.execute("SELECT min(id) FROM revision WHERE article=?",
                                         (prior[0],)).fetchone()[0])
                continue
            last = db.execute(LATEST, (key,)).fetchone()
            if last and stamp <= last[2]:
                raise ValueError("stale version")
            article = db.execute("INSERT INTO article(event,published,captured,digest,fact) "
                                 "VALUES(:id,:published,:captured,:digest,:fact)",
                                 dict(row, digest=digest)).lastrowid
            day = row["published"][:10]
            db.execute("INSERT OR IGNORE INTO edition VALUES(?)", (day,))
            result.append(add_pair(db, article, day, row["fact"], PAIRS[key][0]))
    return result


def add_pair(db, article, day, ru, en):
    rid = db.execute("INSERT INTO revision(article,day,ru,en) VALUES(?,?,?,?)",
                     (article, day, ru, en)).lastrowid
    db.execute("INSERT INTO history(revision,state) VALUES(?,'draft')", (rid,))
    return rid


def validate_pair(db, event, current):
    rid, _, _, ru, en, article, fact = current
    evidence = db.execute("""
        SELECT e.url,a.published,a.fact,s.credit,s.license,r.day
        FROM article a JOIN event e ON e.id=a.event JOIN source s ON s.id=e.source
        JOIN revision r ON r.article=a.id WHERE a.id=? AND r.id=?
    """, (article, rid)).fetchone()
    if (event not in PAIRS or ru != fact or en not in PAIRS[event]
            or not evidence or evidence[:3] != REVIEWED[event]
            or evidence[3:] != ("Lazy News Demo", "synthetic-only", evidence[1][:10])):
        raise ValueError("unreviewed evidence or pair")


def decide(path: Path, event: str, expected: int, action: str):
    with transaction(path) as db:
        current = db.execute(LATEST, (event,)).fetchone()
        if not current or current[0] != expected:
            raise ValueError("stale review")
        rid, state, _, ru, en, article, fact = current
        if action == "correct" and state == "approved" and len(PAIRS[event]) == 2:
            day = db.execute("SELECT day FROM revision WHERE id=?", (rid,)).fetchone()[0]
            return add_pair(db, article, day, fact, PAIRS[event][1])
        if (state, action) not in {("draft", "approve"), ("approved", "withdraw")}:
            raise ValueError("invalid transition")
        if action == "approve":
            validate_pair(db, event, current)
        target = "approved" if action == "approve" else "withdrawn"
        db.execute("INSERT INTO history(revision,state) VALUES(?,?)", (rid, target))
        return rid


def preview(path: Path) -> list[Pair]:
    with transaction(path) as db:
        pairs = []
        for key in PAIRS:
            latest = db.execute(LATEST, (key,)).fetchone()
            if latest and latest[1] == "approved":
                validate_pair(db, key, latest)
                pairs.append(Pair(key, latest[0], latest[3], latest[4]))
        return pairs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "stage", "preview"):
        commands.add_parser(name)
    for name in ("approve", "withdraw", "correct"):
        cmd = commands.add_parser(name)
        cmd.add_argument("event", choices=PAIRS)
        cmd.add_argument("revision", type=int)
    args = parser.parse_args()
    try:
        if args.action == "init":
            migrate(args.database)
        elif args.action == "stage":
            print(stage(args.database, sys.stdin.buffer.read(LIMIT + 1)))
        elif args.action == "preview":
            print(json.dumps(dict(demo=True, publishable=False,
                                  pairs=[vars(p) for p in preview(args.database)]), ensure_ascii=False))
        else:
            print(decide(args.database, args.event, args.revision, args.action))
    except (ValueError, OSError, sqlite3.Error, RecursionError):
        sys.exit("Editorial operation rejected")
