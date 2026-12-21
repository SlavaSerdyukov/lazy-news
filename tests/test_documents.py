"""Synthetic claim and issuer-bound document regressions."""
import tempfile
import unittest
from pathlib import Path

from lazy_news import intake
from lazy_news import reader
from lazy_news import stories
from tests.test_stories import example, raw


def documented():
    row = example("trade", "fictional-garden")
    day = row["published"]
    row["url"] = row["url"][:-1] + "-" + day + "_en"
    issuer, _, terms = stories.DOCUMENTS["receipt"]
    receipt = dict(kind="receipt", issuer=issuer, date=day, terms=terms,
                   url=f"https://data.consilium.europa.eu/doc/document/ST-99999-{day[:4]}-INIT/en/pdf",
                   decision="rights-cleared-consistent-link-only", locator="Private table reference")
    row["story"]["claims"][0].update(evidence="institutional-document", document=receipt)
    return row


class Documents(unittest.TestCase):
    def test_denials(self):
        row = documented()
        claim = row["story"]["claims"][0]
        ref = claim["document"]
        intake.validate(raw(row))
        for bad in (None, {}, ref | {"issuer": row["credit"]}, ref | {"kind": "independent"},
                    ref | {"decision": "conflict"}, ref | {"terms": "unknown"},
                    ref | {"locator": ""}, ref | {"date": "2001-01-01"},
                    ref | {"url": ref["url"] + "?redirect"},
                    ref | {"url": ref["url"].replace(".eu/", ".eu.evil/")},
                    ref | {"url": ref["url"].replace("https:", "http:")}):
            claim["document"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                intake.validate(raw(row))
        claim.pop("document")
        claim["evidence"] = "primary-only-sufficient"
        with self.assertRaises(ValueError):
            intake.validate(raw(row))
        claim.update(document=ref, evidence="institutional-document")
        for bad in (row | {"url": row["url"] + "#x"}, row | {"policy": "unknown"},
                    row | {"story": row["story"] | {"risk": "high"}}):
            with self.assertRaises(ValueError):
                intake.validate(raw(bad))

    def test_simulation_and_procedure_alone_rejected(self):
        row = documented()
        story = row["story"]
        with self.assertRaises(ValueError):
            intake.validate(raw(row | {"story": story | {"review": "simulation-no-human-review"}}))
        ref = story["claims"][0]["document"]
        ref.update(kind="procedure", date=row["reviewed"][:10],
                   url="https://www.dfat.gov.au/trade/agreements/not-yet-in-force/demo/next-steps")
        ref["issuer"], _, ref["terms"] = stories.DOCUMENTS["procedure"]
        with self.assertRaisesRegex(ValueError, "procedure alone"):
            intake.validate(raw(row))

    def test_projection_and_revocation(self):
        row = documented()
        claims = row["story"]["claims"]
        procedure = dict(claims[0]["document"], kind="procedure",
                         url="https://www.dfat.gov.au/trade/agreements/not-yet-in-force/demo/next-steps")
        procedure["issuer"], _, procedure["terms"] = stories.DOCUMENTS["procedure"]
        second = dict(claims[0], en="Liro plans its first bridges.", ru="Лиро планирует первые мосты.")
        claims.append(second)
        for lang in ("en", "ru"):
            row[lang] += " " + second[lang]
        with self.assertRaisesRegex(ValueError, "document conflict"):
            intake.validate(raw(row))
        second["document"] = procedure
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "db"
            with intake.database(path, init=True) as db:
                rid = intake.stage(db, raw(row))
                intake.decide(db, rid, "approve")
                intake.select(db, 0, [rid])
            card = reader.edition(path)["cards"][0]
            self.assertEqual(len(card["documents"]), 2)
            for ref in card["documents"]:
                self.assertEqual(set(ref), {"url", "issuer", "date", "kind"})
            self.assertNotIn("Private table reference", str(card))
            with intake.database(path) as db:
                intake.decide(db, rid, "revoke")
            with self.assertRaises(ValueError):
                reader.edition(path)
