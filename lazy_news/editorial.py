"""Private synthetic editorial store. HTTP may only read the selected synthetic edition."""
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

from lazy_news.importer import LIMIT, drafts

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


@dataclass(frozen=True)
class Source:
    id: str
    credit: str
    license: str


@dataclass(frozen=True)
class Article:
    event: str
    url: str
    published: str
    captured: str
    source: Source


@dataclass(frozen=True)
class Evidence:
    article: Article
    fact: str
    digest: str

    def verify(self):
        article = self.article
        row = dict(id=article.event, url=article.url, published=article.published,
                   captured=article.captured, source=article.source.id,
                   credit=article.source.credit, license=article.source.license, fact=self.fact)
        encoded = json.dumps(row, sort_keys=True).encode()
        if hashlib.sha256(encoded).hexdigest() != self.digest:
            raise ValueError("evidence mismatch")
        drafts(b"[" + encoded + b"]")


V2 = """
ALTER TABLE history RENAME TO old_history;
CREATE TABLE history(id INTEGER PRIMARY KEY, revision INTEGER NOT NULL REFERENCES revision,
    state TEXT NOT NULL CHECK(state IN ('draft','approved','withdrawn','rejected')),
    changed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(revision,state)) STRICT;
INSERT INTO history SELECT * FROM old_history;
DROP TABLE old_history;
CREATE TABLE audit(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, action TEXT NOT NULL,
    detail TEXT NOT NULL, changed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP) STRICT;
PRAGMA user_version=2;
"""


def audit(db, action, detail):
    db.execute("INSERT INTO audit(uid,action,detail) VALUES(?,?,?)",
               (os.getuid(), action, json.dumps(detail)))


def connect(path: Path, create=False, readonly=False):
    if os.getuid() != os.geteuid():
        raise ValueError("unexpected effective user")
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
    mode = "ro" if readonly else "rw"
    return sqlite3.connect(path.absolute().as_uri() + "?mode=" + mode, uri=True,
                           timeout=1, isolation_level=None)


@contextmanager
def transaction(path: Path, readonly=False):
    db = connect(path, readonly=readonly)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone() != (2,):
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
            version = 1
        if version == 1:
            for statement in V2.split(";"):
                if statement.strip():
                    db.execute(statement)
            audit(db, "migrate", 2)
            db.commit()
        elif version != 2:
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
    audit(db, "draft", rid)
    return rid


def validate_pair(db, event, current):
    rid, _, _, ru, en, article, fact = current
    evidence = db.execute("""
        SELECT e.url,a.published,a.captured,s.id,s.credit,s.license,a.digest,r.day
        FROM article a JOIN event e ON e.id=a.event JOIN source s ON s.id=e.source
        JOIN revision r ON r.article=a.id WHERE a.id=? AND r.id=?
    """, (article, rid)).fetchone()
    if (not evidence or event not in PAIRS or ru != fact or en not in PAIRS[event]
            or evidence[7] != evidence[1][:10]):
        raise ValueError("unreviewed evidence or pair")
    article = Article(event, *evidence[:3], Source(*evidence[3:6]))
    Evidence(article, fact, evidence[6]).verify()
    return article


def rights(db):
    row = db.execute("SELECT action FROM audit WHERE action IN ('grant','revoke') "
                     "ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else None


def change_rights(path: Path, action: str):
    with transaction(path) as db:
        if (rights(db), action) not in {(None, "grant"), ("grant", "revoke")}:
            raise ValueError("invalid synthetic rights decision")
        audit(db, action, "fixture")


def decide(path: Path, event: str, expected: int, action: str):
    with transaction(path) as db:
        current = db.execute(LATEST, (event,)).fetchone()
        if not current or current[0] != expected:
            raise ValueError("stale review")
        rid, state, _, ru, en, article, fact = current
        if action == "correct" and state == "approved" and len(PAIRS[event]) == 2:
            day = db.execute("SELECT day FROM revision WHERE id=?", (rid,)).fetchone()[0]
            corrected = add_pair(db, article, day, fact, PAIRS[event][1])
            audit(db, "correct", [rid, corrected])
            return corrected
        if (state, action) not in {("draft", "approve"), ("draft", "reject"), ("approved", "withdraw")}:
            raise ValueError("invalid transition")
        if action == "approve":
            if rights(db) != "grant":
                raise ValueError("rights unavailable")
            validate_pair(db, event, current)
        target = {"approve": "approved", "reject": "rejected", "withdraw": "withdrawn"}[action]
        db.execute("INSERT INTO history(revision,state) VALUES(?,?)", (rid, target))
        audit(db, action, rid)
        return rid


def preview(path: Path) -> list[Pair]:
    with transaction(path, readonly=True) as db:
        if rights(db) != "grant":
            return []
        pairs = []
        for key in PAIRS:
            latest = db.execute(LATEST, (key,)).fetchone()
            if latest and latest[1] == "approved":
                validate_pair(db, key, latest)
                pairs.append(Pair(key, latest[0], latest[3], latest[4]))
        return pairs


def assemble(db, ids: list[int]):
    if (rights(db) != "grant" or type(ids) is not list or not 1 <= len(ids) <= len(PAIRS)
            or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError("invalid selection")
    events = []
    days = set()
    for rid in ids:
        row = db.execute("SELECT a.event FROM revision r JOIN article a ON a.id=r.article "
                         "WHERE r.id=?", (rid,)).fetchone()
        if not row:
            raise ValueError("unknown revision")
        key = row[0]
        current = db.execute(LATEST, (key,)).fetchone()
        if not current or current[:2] != (rid, "approved"):
            raise ValueError("inactive revision")
        article = validate_pair(db, key, current)
        days.add(article.published[:10])
        pair = Pair(key, rid, current[3], current[4])
        events.append(dict(**vars(pair), published=article.published, credit=article.source.credit,
                           url=article.url))
    if len(days) != 1:
        raise ValueError("mixed dates")
    return dict(demo=True, publishable=False, date=days.pop(), events=events)


def select(path: Path, ids: list[int], expected: int):
    with transaction(path) as db:
        previous = db.execute("SELECT coalesce(max(id),0) FROM audit WHERE action='select'").fetchone()[0]
        if previous != expected:
            raise ValueError("stale selection")
        assemble(db, ids)
        audit(db, "select", ids)
        return db.execute("SELECT last_insert_rowid()").fetchone()[0]


def selected(path: Path):
    with transaction(path, readonly=True) as db:
        row = db.execute("SELECT id,detail FROM audit WHERE action='select' ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            raise ValueError("no selection")
        return dict(selection=row[0], **assemble(db, json.loads(row[1])))


def archive(path: Path, destination: Path):
    """Make an offline recovery copy with publication permanently disabled."""
    from tempfile import TemporaryDirectory

    parent = destination.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        raise ValueError("private backup directory required")
    with TemporaryDirectory(dir=destination.parent) as folder:
        tmp = Path(folder) / "snapshot"
        with transaction(path, readonly=True) as source:
            target = connect(tmp, create=True)
            try:
                source.backup(target)
                if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("invalid backup")
                audit(target, "revoke", "archive")
            finally:
                target.close()
        os.link(tmp, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "stage", "preview", "grant", "revoke"):
        commands.add_parser(name)
    commands.add_parser("archive").add_argument("destination", type=Path)
    selection = commands.add_parser("select")
    selection.add_argument("expected", type=int)
    selection.add_argument("ids", type=int, nargs="+")
    for name in ("approve", "reject", "withdraw", "correct"):
        cmd = commands.add_parser(name)
        cmd.add_argument("event", choices=PAIRS)
        cmd.add_argument("revision", type=int)
    args = parser.parse_args()
    try:
        if args.action == "init":
            migrate(args.database)
        elif args.action in ("grant", "revoke"):
            change_rights(args.database, args.action)
        elif args.action == "archive":
            archive(args.database, args.destination)
        elif args.action == "select":
            print(select(args.database, args.ids, args.expected))
        elif args.action == "stage":
            print(stage(args.database, sys.stdin.buffer.read(LIMIT + 1)))
        elif args.action == "preview":
            print(json.dumps(dict(demo=True, publishable=False,
                                  pairs=[vars(p) for p in preview(args.database)]), ensure_ascii=False))
        else:
            print(decide(args.database, args.event, args.revision, args.action))
    except (ValueError, OSError, sqlite3.Error, RecursionError):
        sys.exit("Editorial operation rejected")
