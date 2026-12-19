"""Inspect one pending daily intake record or explicitly stage it on this host."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import stat
import sys

import intake
import operations
import stories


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
    from test_stories import example as fictional_story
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


def review(database, raw, *, stage=False):
    row = intake.inspect_pending(raw)
    # Captured has exactly the same UTC width as the post-confirmation timestamp.
    finalized(row, row["captured"])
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
    parser.add_argument("action", choices=("check", "stage"))
    parser.add_argument("draft", type=Path)
    args = parser.parse_args()
    try:
        review(args.database, read_draft(args.draft), stage=args.action == "stage")
    except intake.PayloadTooLarge as exc:
        sys.exit(f"No handoff. The {exc} exceeds {intake.LIMIT} UTF-8 bytes. "
                 "Shorten nonessential wording without dropping evidence and rerun check.")
    except (operations.ERRORS + (EOFError,)):
        sys.exit("No handoff. Check private file permissions, draft, history and review decision.")
