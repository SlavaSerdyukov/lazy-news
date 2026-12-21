"""Offline JSON -> private drafts. No fetch, persistence or publish operation."""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone

LIMIT = 32768
FIELDS = {"source", "id", "url", "credit", "license", "published", "captured", "fact"}
ACCESS = {"voa": "unknown", "guardian": "blocked", "eso": "unknown",
          "ec": "unknown", "fixture": "offline"}
# Allowlisted synthetic records only. Change via code review.
REVIEWED = {
    "liro": ("https://demo.invalid/rail", "2032-05-17T16:30:00Z",
             "Вымысел. На острове Лиро открыли ветку трамвая с 12 остановками."),
    "tavi": ("https://demo.invalid/sky", "2032-05-17T11:20:00Z",
             "Вымысел. Обсерватория Тави опубликовала 24 снимка туманности Неро."),
}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate field")
    return obj


def timestamp(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        raise ValueError("expected UTC seconds")
    return datetime.fromisoformat(value)


def drafts(raw):
    if len(raw) > LIMIT:
        raise ValueError("oversize")
    rows = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if type(rows) is not list or not 1 <= len(rows) <= 32:
        raise ValueError("batch size")
    ids, urls = set(), set()
    for row in rows:
        if (type(row) is not dict or row.keys() != FIELDS or
                any(type(v) is not str or not 1 <= len(v) <= 300 for v in row.values())):
            raise ValueError("schema")
        if (ACCESS.get(row["source"]) != "offline" or row["source"] != "fixture"
                or row["license"] != "synthetic-only" or row["credit"] != "Lazy News Demo"):
            raise ValueError("rights")
        if timestamp(row["published"]) > timestamp(row["captured"]):
            raise ValueError("chronology")
        if row["id"] in ids or row["url"] in urls:
            raise ValueError("collision")
        if REVIEWED.get(row["id"]) != (row["url"], row["published"], row["fact"]):
            raise ValueError("unreviewed record")
        ids.add(row["id"])
        urls.add(row["url"])
    return dict(status="synthetic-draft", publishable=False, records=rows,
                imported=datetime.now(timezone.utc).isoformat(),
                input_sha256=hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    try:
        if len(sys.argv) != 1:
            raise ValueError("stdin only")
        result = drafts(sys.stdin.buffer.read(LIMIT + 1))
    except (ValueError, RecursionError):
        sys.exit("Rejected offline batch")
    print(json.dumps(result, ensure_ascii=False))
