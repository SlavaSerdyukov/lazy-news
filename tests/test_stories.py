"""Fictional editorial records only."""
import hashlib
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from lazy_news import assets
from lazy_news import facts
from lazy_news import intake
from lazy_news import reader
from lazy_news import stories
from tests.test_assets import metadata, png
from tests.test_intake import SAMPLE


def example(provider="fixture", slug="demo0001"):
    prefix, _, issuer, policy, terms = stories.SOURCES[provider]
    stamp = (intake.now() - timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    claim = dict(subject_en="Liro", subject_ru="Лиро", qualifier_en="first", qualifier_ru="первые",
                 en="Liro opened its first 2 floating gardens.", ru="В Лиро открылись первые 2 плавучих сада.",
                 evidence="primary-only-sufficient", locator="Paragraph 1")
    story = dict(event="liro-floating-gardens", claims=[claim], risk="low-first-party",
                 review="human-checked-evidence-rights-en-ru")
    return dict(SAMPLE, provider=provider, item=slug, url=prefix + slug + "/", credit=issuer,
                policy=policy, license=terms, status="reported", published=stamp[:10],
                captured=stamp, reviewed=stamp, en=claim["en"], ru=claim["ru"],
                changes="original-bilingual-summary", story=story)


def raw(row):
    return json.dumps(row).encode()


class Stories(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "pilot.sqlite3"

    def test_review(self):
        row = example()
        story = row["story"]
        claim = story["claims"][0]
        for change in (dict(review="pending"), dict(risk="disputed"), dict(claims=[]),
                       dict(claims=[claim]*3), dict(photo=None)):
            with self.assertRaises(ValueError):
                intake.validate(raw(row | {"story": story | change}))
        for change in (dict(locator=""), dict(evidence="needs-corroboration"),
                       dict(qualifier_ru="вторые"), dict(subject_en="Other"),
                       dict(en="Liro opened its first 3 floating gardens."),
                       dict(en="Liro did not open its first 2 gardens.")):
            bad = claim | change
            with self.assertRaises(ValueError):
                intake.validate(raw(dict(row, story=dict(story, claims=[bad]), en=bad["en"])))
        with self.assertRaises(ValueError):
            intake.validate(raw(dict(row, url=row["url"] + "?other")))
        second = dict(claim, en="Liro announced a third garden.", ru="Лиро анонсировал третий сад.",
                      qualifier_en="third", qualifier_ru="третий", locator="Paragraph 2")
        story["claims"].append(second)
        with self.assertRaises(ValueError):
            intake.validate(raw(row))
        for lang in ("en", "ru"):
            row[lang] += " " + second[lang]
        intake.validate(raw(row))

    def test_revision(self):
        row = example()
        with intake.database(self.path, init=True) as db:
            rid = intake.stage(db, raw(row))
            intake.decide(db, rid, "approve")
            intake.select(db, 0, [rid])
            with self.assertRaisesRegex(ValueError, "already bound"):
                intake.stage(db, raw(example(slug="demo0002")))
            stamp = intake.now().strftime("%Y-%m-%dT%H:%M:%SZ")
            row.update(captured=stamp, reviewed=stamp, locator="Corrected release")
            with self.assertRaisesRegex(ValueError, "identity"):
                intake.stage(db, raw(dict(row, story=dict(row["story"], event="new-id"))))
            new = intake.stage(db, raw(row))
            with self.assertRaises(ValueError):
                intake.preview(db)
            intake.decide(db, new, "approve")
            intake.select(db, 1, [new])
            intake.decide(db, new, "revoke")
            with self.assertRaises(ValueError):
                intake.preview(db)

    def test_mixed_daily(self):
        from tests.test_facts import candidate

        row = example()
        period = "2020-01"
        stamp = row["captured"]
        stat = candidate(item="demo0002")
        stat["fact"]["period"] = period
        stat.update(facts.render("prices", period, "1.2"))
        stat.update(published=row["published"], captured=stamp, reviewed=stamp)
        legacy = dict(SAMPLE, item="demo0003", url="https://fixture.invalid/releases/demo0003/",
                      published=row["published"], captured=stamp, reviewed=stamp)
        with intake.database(self.path, init=True) as db:
            for record in (row, stat, legacy):
                intake.decide(db, intake.stage(db, raw(record)), "approve")
            with self.assertRaises(ValueError):
                intake.select(db, 0, [1, 3])
            intake.select(db, 0, [1, 2])
        self.assertEqual(len(reader.edition(self.path)["cards"]), 2)

    def test_daily_media(self):
        row = example("earth", "fictional-test")
        credit = row["credit"] + " / Example Artist"
        row["story"]["photo"] = dict(sha256=hashlib.sha256(png()).hexdigest(),
                                      credit=credit, captured=row["published"])
        fields = dict(page=row["url"], creator=credit, credit=credit)
        with intake.database(self.path, init=True) as db:
            rid = intake.stage(db, raw(row))
            intake.decide(db, rid, "approve")
            for change in (dict(page=stories.NASA + "other-test/"), dict(credit="Other"),
                           dict(original_sha256="0"*64)):
                with self.assertRaises(ValueError):
                    assets.review(metadata(row, **(fields | change)), row)
            digest = assets.approve(db, rid, metadata(row, **fields), png())
            intake.select(db, 0, [rid])
        card = reader.edition(self.path)["cards"][0]
        self.assertNotIn("story", card)
        self.assertEqual(card["image"]["credit"], credit)
        self.assertEqual(reader.edition(self.path, digest), assets.sanitize(png()))
        with intake.database(self.path) as db:
            assets.revoke(db, digest)
        self.assertNotIn("image", reader.edition(self.path)["cards"][0])
