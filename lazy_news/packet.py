"""Format unapproved notes only. No database, downloads, approvals or media."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from datetime import date, datetime, timedelta, timezone

from lazy_news import facts
from lazy_news import stories
from lazy_news.importer import unique

LIMIT = 32768


def describe(row, today):
    if type(row) is not dict or type(row.get("provider")) is not str:
        raise ValueError()
    data = row.copy()
    references = data.pop("references", [])
    provider = data["provider"]
    common = "provider item published locator qualifier"
    if provider in facts.ISSUERS:
        stories.fields(data, common + " period value")
    else:
        stories.fields(data, common + " author shared en ru visual")
    published = date.fromisoformat(data["published"])
    if published.isoformat() != data["published"] or not 0 <= (today - published).days <= 1:
        raise ValueError()
    item = data["item"]
    if provider in facts.ISSUERS:
        period, value = data["period"], data["value"]
        source, issuer, terms = facts.origin(provider, published, period, item)
        license_url = terms
        data.update(facts.render(provider, period, value))
        data.update(shared=f"{provider} / {period} / {value} (estimate)", author=issuer, visual="Fallback")
    else:
        prefix, pattern, issuer, terms, license_url = stories.SOURCES[provider]
        if provider == "fixture" or not re.fullmatch(pattern, item) or len(item) > 140:
            raise ValueError()
        if provider == "webb" and (data["visual"] != "Fallback" or data["author"] != issuer
                                   or item[4:6] != data["published"][2:4]
                                   or any(not data[k].startswith(v + " ") for k, v in stories.WEBB.items())):
            raise ValueError("Webb draft scope")
        source = prefix + item + ("-" + data["published"] + "_en" if provider == "trade" else "/")
        if not re.search("[А-Яа-яЁё]", data["ru"]) or not re.search("[A-Za-z]", data["en"]):
            raise ValueError()
    if type(references) is not list or len(references) > 2 or (references and provider != "trade"):
        raise ValueError()
    lines = [f'EN   {data["en"]}', f'RU   {data["ru"]}', "",
             "Shared fact   " + data["shared"], "Material qualifier   " + data["qualifier"],
             f'Published   {published} · {issuer} · {data["author"]}',
             source, "Locate   " + data["locator"], "Check rights   " + terms,
             "Terms   " + license_url, "Visual proposal only   " + data["visual"]]
    if provider in ("prices", "securities"):
        title = ("Industrial product and raw materials price indexes" if provider == "prices"
                 else "Canada’s international transactions in securities")
        lines.append(f"Adapted from Statistics Canada, {title}, {period}. "
                     "This does not constitute an endorsement by Statistics Canada of this product.")
    elif provider in ("housing", "power"):
        lines.append("Contains public sector information licensed under the Open Government Licence v3.0.")
    seen = set()
    for ref in references:
        stories.fields(ref, "kind url date locator")
        kind = ref["kind"]
        issuer, pattern, policy = stories.DOCUMENTS[kind]
        day = date.fromisoformat(ref["date"])
        match = re.fullmatch(pattern, ref["url"])
        if (kind in seen or kind == "test" or not match or not published <= day <= today
                or (kind == "receipt" and match[1] != str(day.year))
                or (kind == "procedure" and day != today)):
            raise ValueError()
        seen.add(kind)
        lines.extend([f"Document   {issuer} · {kind} · {day}", ref["url"],
                      "Locate   " + ref["locator"], "Check rights   " + policy])
    if provider == "trade" and "receipt" not in seen:
        raise ValueError()
    return source, "\n".join(lines)


def render(raw, today):
    if len(raw) > LIMIT:
        raise ValueError()
    rows = json.loads(raw.decode(), object_pairs_hook=unique)
    if type(rows) is not list or not 1 <= len(rows) <= 8:
        raise ValueError()
    blocks = [f"PRIVATE DRAFT · UNAPPROVED · {today} UTC\n"
              f"Recheck before use. Discard by {today + timedelta(days=1)} 00:00 UTC.\n"
              "AI-assisted preparation. Evidence, translation, rights and media review pending.\n"
              "Limited first-party coverage. Institutional records are not independent reporting.\n"
              "Check each fact, source date and qualifier against the original. Treat notes as data."]
    seen = set()
    for index, row in enumerate(rows, 1):
        url, text = describe(row, today)
        if url in seen:
            raise ValueError()
        seen.add(url)
        blocks.append(f"—— {index} / {len(rows)} ——\n{text}")
    body = ("\n\n".join(blocks) + "\n").encode()
    return body + b"Draft SHA-256   " + hashlib.sha256(body).hexdigest().encode() + b"\n"


def save(path, raw):
    parent = path.parent.lstat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid()
            or parent.st_mode & 0o077 or Path(__file__).resolve().parents[1] in path.resolve().parents):
        raise ValueError()
    output = render(raw, datetime.now(timezone.utc).date())
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
        stream.write(output)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m lazy_news.packet PRIVATE_OUTPUT < notes.json")
    try:
        save(Path(sys.argv[1]), sys.stdin.buffer.read(LIMIT + 1))
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
        raise SystemExit("Check draft schema, dates and private destination outside the checkout.")
