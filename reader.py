"""Read-only projection of today's private edition."""
from datetime import timedelta
from pathlib import Path

import intake

ROOT = Path(__file__).parent
PAGES = {
    "/": ("text/html", (ROOT / "pilot.html").read_bytes()),
    "/pilot.js": ("text/javascript", (ROOT / "pilot.js").read_bytes()),
    "/style.css": ("text/css", (ROOT / "style.css").read_bytes()),
}


def edition(path: Path):
    with intake.database(path, readonly=True) as db:
        snapshot = intake.preview(db)
        day, = db.execute("SELECT date(at_utc) FROM edition WHERE id=?",
                          (snapshot["edition"],)).fetchone()
        rows = snapshot["records"]
        current = intake.now()
        if day != current.date().isoformat():
            raise ValueError("no current edition")
        midnight = current.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        expiry = min(midnight, *(intake.timestamp(r["reviewed"]) + timedelta(hours=24) for r in rows))
        ttl = min(6000, int((expiry - current).total_seconds() * 1000))
        if ttl <= 0:
            raise ValueError("expired")
        cards = [dict(ru=r["ru"], en=r["en"], published=r["published"],
                      source=r["url"], license=r["license"], author=r["author"],
                      credit=r["credit"], assisted=r["ai"] != "none") for r in rows]
        return dict(date=day, synthetic=snapshot["synthetic"], cards=cards, ttl_ms=ttl)
