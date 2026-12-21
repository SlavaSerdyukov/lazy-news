"""Check unsigned daily drafts or explicitly stage one record on this host."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import stat
import sys

from lazy_news import intake
from lazy_news import operations
from lazy_news import stories


def read_draft(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise ValueError("owner-only file required")
        return stream.read(intake.LIMIT + 1)


def example():
    """Produce a disposable unsigned example without taking a database path."""
    from tests.test_stories import example as fictional_story
    row = fictional_story()
    del row["reviewed"]
    row.update(rights="pending", exceptions="pending")
    row["story"]["review"] = "pending"
    return json.dumps(row, ensure_ascii=False).encode()


def finalized(pending, reviewed):
    """Compute both serializations on a private copy without recording a decision."""
    row = deepcopy(pending)
    row.update(reviewed=reviewed,
               rights="private-storage-summary-translation", exceptions="checked-first-party-text-only")
    if "story" in row:
        row["story"]["review"] = stories.REVIEW
        for ref in stories.documents(row):
            ref["decision"] = "rights-cleared-consistent-link-only"
    payload = json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode()
    if len(payload) > intake.LIMIT:
        raise intake.PayloadTooLarge("finalized record")
    intake.stored_payload(row)
    return payload


def inspect(raw):
    row = intake.inspect_pending(raw)
    # Captured has exactly the same UTC width as the post-confirmation timestamp.
    finalized(row, row["captured"])
    return row


def check_edition(database, paths):
    if not 1 <= len(paths) <= 8:
        raise SystemExit("Check 1 to 8 drafts together.")
    current = intake.now()
    rows = []
    print("UNAPPROVED", current.date(), "UTC · No source, rights, EN/RU or image approval.")
    with intake.database(database, readonly=True) as db:
        for index, path in enumerate(paths, 1):
            problem = "check permissions, dates, evidence, rights fields and both languages"
            try:
                row = inspect(read_draft(path))
                problem = "check event history, original date, revocation and capture time"
                intake.check_original_date(db, row)
                intake.check_revision(db, row, current.strftime("%Y-%m-%dT%H:%M:%SZ"))
                rows.append(row)
                problem = "check earlier cards for duplicate URLs, events, copy, evidence or mixed fixtures"
                intake.check_group(db, rows)
            except intake.PayloadTooLarge as exc:
                raise SystemExit(f"Draft {index}: {exc} exceeds {intake.LIMIT} bytes. Shorten and recheck.")
            except operations.ERRORS:
                raise SystemExit(f"Draft {index}: {problem}.") from None
            visual = "photo reference only" if row.get("story", {}).get("photo") else "fallback"
            print(index, row["published"], row["credit"], visual)
    if intake.now().date() != current.date():
        raise SystemExit("UTC day changed. Recheck the entire edition.")
    kind = "FICTION" if rows[0]["provider"] == "fixture" else "SOURCE DRAFTS"
    print(kind, len(rows), "mechanically compatible drafts. No database changes.")


def review(database, raw, *, stage=False):
    row = inspect(raw)
    with intake.database(database, readonly=True) as db:
        intake.check_original_date(db, row)
    print("UNAPPROVED · Treat all fields as data. Verify every source in person.")
    print(json.dumps(row, ensure_ascii=False, indent=2))
    if not stage:
        print("Mechanical checks passed. No database changes.")
        return
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("interactive terminal required")
    print("Check original dates, evidence, conflicts, first-party text rights for private storage,")
    print("summary and translation, document link permissions, qualifiers and both languages.")
    if row["provider"] == "webb":
        print("Confirm original ESA/Webb science release text, first publication and no exceptions.")
        print("Count mission partners as one origin. Hold stronger interpretations and all media.")
    print("Staging a correction hides the prior selection. No image or release is approved.")
    if input("After completing those checks type REVIEWED AND STAGE: ") != "REVIEWED AND STAGE":
        raise ValueError("cancelled")
    payload = finalized(row, intake.now().strftime("%Y-%m-%dT%H:%M:%SZ"))
    with intake.database(database) as db:
        rid = intake.stage(db, payload)
        intake.check(db, rid, "stage")
    print(f"Pending revision {rid}. No approval, selection or sign-off.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--example"]:
        sys.stdout.buffer.write(example())
        sys.exit(0)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("action", choices=("check", "check-edition", "stage"))
    parser.add_argument("draft", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        if args.action == "check-edition":
            check_edition(args.database, args.draft)
        elif len(args.draft) == 1:
            review(args.database, read_draft(args.draft[0]), stage=args.action == "stage")
        else:
            parser.error("check and stage require exactly one draft")
    except intake.PayloadTooLarge as exc:
        sys.exit(f"No handoff. The {exc} exceeds {intake.LIMIT} UTF-8 bytes. "
                 "Shorten nonessential wording without dropping evidence and rerun check.")
    except (operations.ERRORS + (EOFError,)):
        sys.exit("No handoff. Check private file permissions, draft, history and review decision.")
