"""Start the disposable, explicitly fictional reader for a local walkthrough."""
import argparse
from datetime import date, timedelta
import json
import tempfile
from pathlib import Path

if __name__ == "__main__":
    from lazy_news import prerequisites
    prerequisites.reader()

from tests.test_reader import fixture
from tests.test_stories import example
from lazy_news import assets
from lazy_news import intake
from lazy_news import reader
from lazy_news.app import run


def make_yesterday(path):
    # Only the fictional publication date is in the past. All guards use real time.
    row = example(slug="demo0002")
    row["published"] = (intake.now().date() - timedelta(days=1)).isoformat()
    with intake.database(path, init=True) as db:
        rid = intake.stage(db, json.dumps(row).encode())
        intake.decide(db, rid, "approve")
        intake.select(db, 0, [rid])


def yesterday_edition(path):
    data = reader.edition(path, mode="rehearsal")
    card, = data["cards"]
    prior = (date.fromisoformat(data["date"]) - timedelta(days=1)).isoformat()
    if card["published"] != prior or "image" in card:
        raise ValueError("expected yesterday's illustration-only fixture")
    return dict(data, date=prior)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--port", default="8080", help="Loopback port (0 chooses a free port)")
    port = parser.parse_args().port
    if not (port.isascii() and port.isdecimal() and len(port) <= 5 and int(port) <= 65535):
        parser.error("use a decimal port from 0 to 65535")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "fiction.sqlite3"
        # Only the built-in fiction can enter this disposable rehearsal.
        prior = Path(folder) / "prior.sqlite3"
        make_yesterday(prior)
        from tests.test_assets import metadata, png
        row = fixture(path)
        with intake.database(path) as db:
            assets.approve(db, 1, metadata(row), png())
        print("Fictional rehearsal only", flush=True)
        try:
            run(int(port), pilot=path, rehearsal=True, yesterday=lambda: yesterday_edition(prior))
        except KeyboardInterrupt:
            pass
