"""Read-only projection of today's private edition."""
from datetime import timedelta
from pathlib import Path

from lazy_news import intake
from lazy_news import assets
from lazy_news import stories
from lazy_news import operations

ROOT = Path(__file__).parent / "static"
PAGES = {
    "/": ("text/html", (ROOT / "pilot.html").read_bytes()),
    "/pilot.js": ("text/javascript", (ROOT / "pilot.js").read_bytes()),
    "/style.css": ("text/css", (ROOT / "style.css").read_bytes()),
    "/theme.js": ("text/javascript", (ROOT / "theme.js").read_bytes()),
}


def edition(path: Path, image=None, *, mode=None, full=False):
    with intake.database(path, readonly=True) as db:
        snapshot, ids = intake.preview(db, include_ids=True)
        if mode == "pilot":
            operations.require_signoff(db, snapshot, ids, full)
        elif mode == "rehearsal" and not snapshot["synthetic"]:
            raise ValueError("fixture required")
        elif mode not in (None, "rehearsal"):
            raise ValueError("mode")
        day, = db.execute("SELECT date(at_utc) FROM edition WHERE id=?",
                          (snapshot["edition"],)).fetchone()
        rows = snapshot["records"]
        current = intake.now()
        if day != current.date().isoformat():
            raise ValueError("no current edition")
        midnight = current.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        expiry = min(midnight, *(intake.timestamp(r["reviewed"]) + timedelta(hours=24) for r in rows))
        cards = [dict(ru=r["ru"], en=r["en"], published=r["published"],
                      source=r["url"], license=r["license"], author=r["author"],
                      credit=r["credit"], assisted=r["ai"] != "none") for r in rows]
        for rid, row, card in zip(ids, rows, cards, strict=True):
            card.update(verified=row["reviewed"][:10], status=row.get("status", "reported"),
                        updated=bool(db.execute("SELECT 1 FROM record WHERE url=? AND id<?",
                                                (row["url"], rid)).fetchone()))
            if "story" in row:
                card["event"] = row["story"]["event"]
                refs = stories.documents(row)
                if refs:
                    card["documents"] = [{k: ref[k] for k in ("issuer", "url", "date", "kind")}
                                         for ref in refs]
            if "fact" in row:
                card["metric"] = row["fact"]["metric"]
                card["period"] = row["fact"]["period"]
            result = assets.attachment(db, rid, row, image)
            if result:
                info, png, end = result
                if image == info["id"] and intake.now() < min(end, expiry):
                    return png
                lifetime = int((end - intake.now()).total_seconds() * 1000)
                if lifetime > 0:
                    if row["provider"] == "earth":
                        info["captured"] = row["story"]["photo"]["captured"]
                    card["image"] = dict(info, lifetime=lifetime)
        if image is not None:
            raise ValueError("image unavailable")
        ttl = min(6000, int((expiry - intake.now()).total_seconds() * 1000))
        if ttl <= 0:
            raise ValueError("expired")
        return dict(date=day, synthetic=snapshot["synthetic"], cards=cards, ttl_ms=ttl)
