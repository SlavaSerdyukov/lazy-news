"""Fiction only. No request to a publisher and no pilot sign-off."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lazy_news import assets
from lazy_news import intake
from lazy_news import packet
from lazy_news import reader
from lazy_news import stories
from tests.test_assets import metadata, png
from tests.test_stories import example, raw

CLOCK = datetime(2031, 5, 12, 12, tzinfo=timezone.utc)


def fiction():
    row = example("webb", "weic3199")
    row.update(author="ESA/Webb", status="preliminary", published="2031-05-11")
    row["story"].update(origin="original-science-release", event="fictional-liro-rings")
    claim = row["story"]["claims"][0]
    for lang, subject in (("en", "2 rings around fictional Liro"), ("ru", "наличии 2 колец у вымышленной Лиро")):
        claim["subject_" + lang] = subject
        claim["qualifier_" + lang] = stories.WEBB[lang]
        row[lang] = claim[lang] = stories.WEBB[lang] + " " + subject + "."
    return row


class Webb(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("lazy_news.intake.now", return_value=CLOCK))
        self.row = fiction()

    def test_scope(self):
        row = self.row
        url = "https://esawebb.org/news/weic3199/"
        self.assertEqual(intake.validate(raw(row))["url"], url)
        for change in (dict(author="Other"), dict(credit="ESA"), dict(policy="https://www.esa.int/"),
                       dict(license="https://creativecommons.org/licenses/by-sa/4.0/"),
                       dict(rights="unknown"), dict(exceptions="pending"), dict(images="allowed"),
                       dict(status="reported"), dict(published="2031-05-10"),
                       dict(captured="2031-05-10T00:00:00Z"), dict(captured="2031-05-12T12:01:00Z"),
                       dict(item="weic3099", url=url.replace("3199", "3099"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                intake.validate(raw(row | change))
        for bad in (url[:-1], url+"?x", url+"#a", url.replace("https:", "http:"),
                    url.replace("esawebb.org", "www.esa.int"), url.replace(".org", ".org.invalid"),
                    url.replace("/news/", "/images/"), url.replace("3199", "31999")):
            with self.assertRaises(ValueError):
                intake.validate(raw(dict(row, url=bad)))
        story = row["story"]
        claim, = story["claims"]
        for change in (dict(origin="reprint"), dict(photo={}), dict(claims=[claim, claim]),
                       dict(claims=[dict(claim, evidence="institutional-document")])):
            with self.assertRaises(ValueError):
                intake.validate(raw(dict(row, story=story | change)))
        for lang, stronger in (("en", "ESA/Webb confirms"), ("ru", "ESA/Webb подтверждает")):
            bad = claim | {"qualifier_"+lang: stronger, lang: stronger+" "+claim["subject_"+lang]+"."}
            with self.assertRaises(ValueError):
                intake.validate(raw(row | {lang: bad[lang], "story": dict(story, claims=[bad])}))

    def test_unsigned(self):
        row = self.row
        note = {k: row[k] for k in ("provider", "item", "published", "locator", "author", "en", "ru")}
        note.update(shared="Example rings", qualifier="Uncertain", visual="Fallback")
        self.assertEqual(packet.describe(note, CLOCK.date())[0], row["url"])
        with self.assertRaises(ValueError):
            packet.describe(dict(note, visual="Photograph"), CLOCK.date())
        del row["reviewed"]
        row.update(rights="pending", exceptions="pending")
        row["story"]["review"] = "pending"
        intake.inspect_pending(raw(row))
        with self.assertRaises(ValueError):
            intake.validate(raw(row))

    def test_projection(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "fiction.sqlite3"
        row = self.row
        with intake.database(path, init=True) as db:
            db.create_function("current_timestamp", 0, lambda: CLOCK.strftime("%Y-%m-%d %H:%M:%S"))
            rid = intake.stage(db, raw(row))
            with self.assertRaises(ValueError):
                intake.check_original_date(db, dict(row, published="2031-05-12"))
            intake.decide(db, rid, "approve")
            with self.assertRaises(ValueError):
                assets.approve(db, rid, metadata(row), png())
            intake.select(db, 0, [rid])
        card, = reader.edition(path)["cards"]
        self.assertEqual(card["credit"], "ESA/Webb")
        self.assertEqual(card["status"], "preliminary")
        self.assertNotIn("image", card)
        with self.assertRaisesRegex(sqlite3.OperationalError, "pilot_signoff"):
            reader.edition(path, mode="pilot")
        with self.assertRaises(ValueError):
            reader.edition(path, mode="rehearsal")
        with self.assertRaises(ValueError):
            intake.validate(raw(dict(row, captured="2031-05-11T12:00:00Z", reviewed="2031-05-11T12:00:00Z")))
        self.clock.return_value = CLOCK + timedelta(days=1)
        with self.assertRaises(ValueError):
            reader.edition(path)
