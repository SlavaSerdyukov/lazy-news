"""Finite editorial records, without remote retrieval or automatic approval."""
import re
from datetime import date

NASA = "https://science.nasa.gov/earth/earth-observatory/"
MEDIA = "https://www.nasa.gov/nasa-brand-center/images-and-media/"
REVIEW = "human-checked-evidence-rights-en-ru"
TRADE = "https://policy.trade.ec.europa.eu/news/"
WEBB = {"en": "ESA/Webb reports evidence consistent with",
        "ru": "По данным ESA/Webb, наблюдения согласуются с гипотезой о"}
SOURCES = {
    "webb": ("https://esawebb.org/news/", r"weic[0-9]{4}", "ESA/Webb",
             "https://esawebb.org/copyright/", "https://creativecommons.org/licenses/by/4.0/"),
    "trade": (TRADE, r"[a-z0-9]+(?:-[a-z0-9]+)*", "European Commission",
              "https://commission.europa.eu/legal-notice_en",
              "https://creativecommons.org/licenses/by/4.0/"),
    "earth": (NASA, r"[a-z0-9]+(?:-[a-z0-9]+)+", "NASA Earth Observatory",
              "https://science.nasa.gov/earth/faq/", MEDIA),
    "eso": ("https://www.eso.org/public/news/", r"eso[0-9]{4}", "ESO",
            "https://www.eso.org/public/outreach/copyright/",
            "https://creativecommons.org/licenses/by/4.0/"),
    "fixture": ("https://fixture.invalid/releases/", r"demo[0-9]{4}", "Fictional Desk",
                "https://fixture.invalid/policy", "https://fixture.invalid/license"),
}


def fields(value, names):
    if type(value) is not dict or value.keys() != set(names.split()):
        raise ValueError("story schema")
    for v in value.values():
        if (type(v) is not str or not 1 <= len(v) <= 200 or v.strip() != v
                or not v.isprintable() or "<" in v or ">" in v):
            raise ValueError("story field")


# Only link to the Council receipt, never relabel the enclosed proposal.
DOCUMENTS = {
    "receipt": ("Council of the European Union",
                r"https://data[.]consilium[.]europa[.]eu/doc/document/ST-[1-9][0-9]{3,4}-([0-9]{4})-INIT/en/pdf",
                "https://www.consilium.europa.eu/en/about-site/copyright/"),
    "procedure": ("Australian Department of Foreign Affairs and Trade",
                  r"https://www[.]dfat[.]gov[.]au/trade/agreements/not-yet-in-force/[a-z0-9-]+/next-steps",
                  "https://www.dfat.gov.au/about-us/about-this-website/copyright"),
    "test": ("Example Registry", r"https://registry[.]invalid/records/[0-9]{4}",
             "https://registry.invalid/terms"),
}


def document(row, ref, seen, pending=False):
    fields(ref, "kind issuer url date locator terms decision")
    kind = ref["kind"]
    if (kind not in DOCUMENTS or row["provider"] not in ("trade", "fixture")
            or (kind == "test") != (row["provider"] == "fixture")):
        raise ValueError("unreviewed document")
    issuer, pattern, terms = DOCUMENTS[kind]
    match = re.fullmatch(pattern, ref["url"])
    day = date.fromisoformat(ref["date"])
    if (not match or day.isoformat() != ref["date"] or issuer != ref["issuer"]
            or issuer == row["credit"] or issuer in seen or ref["terms"] != terms
            or ref["decision"] != ("pending" if pending else "rights-cleared-consistent-link-only")
            or not row["published"] <= ref["date"] <= row["reviewed"][:10]
            or (kind == "receipt" and match[1] != ref["date"][:4])
            or (kind == "procedure" and ref["date"] != row["reviewed"][:10])):
        raise ValueError("document conflict")
    seen.add(issuer)


def documents(row):
    return [claim["document"] for claim in row.get("story", {}).get("claims", [])
            if "document" in claim]


def check(row, story, today, *, pending=False):
    if type(story) is not dict or row["provider"] not in SOURCES:
        raise ValueError("story source")
    header = story.copy()
    claims = header.pop("claims", None)
    photo = header.pop("photo", None)
    if row["provider"] == "webb":
        if (header.pop("origin", None) != "original-science-release"
                or row["author"] != "ESA/Webb" or row.get("status") != "preliminary"
                or row["item"][4:6] != row["published"][2:4]
                or type(claims) is not list or len(claims) != 1):
            raise ValueError("defer Webb release")
    fields(header, "event risk review")
    if (not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)+", header["event"])
            or header["risk"] != "low-first-party"
            or header["review"] != ("pending" if pending else REVIEW)
            or row.get("status") not in ("reported", "preliminary")
            or not 0 <= (today - date.fromisoformat(row["published"])).days <= 1):
        raise ValueError("defer story")
    prefix, pattern, issuer, policy, license_url = SOURCES[row["provider"]]
    if not re.fullmatch(pattern, row["item"]) or len(row["item"]) > 140:
        raise ValueError("story item")
    if type(claims) is not list or not 1 <= len(claims) <= 2:
        raise ValueError("claim count")
    seen = set()
    for original in claims:
        if type(original) is not dict:
            raise ValueError("claim")
        claim = original.copy()
        if claim.get("evidence") == "institutional-document":
            document(row, claim.pop("document", None), seen, pending)
        elif row["provider"] == "trade" or claim.get("evidence") != "primary-only-sufficient":
            raise ValueError("defer unsupported claim")
        fields(claim, "subject_en subject_ru en ru qualifier_en qualifier_ru locator evidence")
        for lang, alphabet in (("en", "[A-Za-z]"), ("ru", "[А-Яа-яЁё]")):
            sentence = claim[lang]
            if row["provider"] == "webb" and (
                    not re.search(alphabet, claim["subject_" + lang])
                    or claim["qualifier_" + lang] != WEBB[lang]
                    or sentence != WEBB[lang] + " " + claim["subject_" + lang] + "."):
                raise ValueError("preserve attribution and uncertainty")
            if (not re.fullmatch(r"[^.!?。！？…]+[.]", sentence) or not re.search(alphabet, sentence)
                    or claim["subject_" + lang] not in sentence
                    or claim["qualifier_" + lang] not in sentence):
                raise ValueError("sentence or anchor")
        if re.findall(r"\d+", claim["en"]) != re.findall(r"\d+", claim["ru"]):
            raise ValueError("number disagreement")
        if bool(re.search(r"\b(not|never|no)\b", claim["en"], re.I)) != bool(
                re.search(r"\b(не|никогда|нет)\b", claim["ru"], re.I)):
            raise ValueError("check negation")
    if row["provider"] == "trade" and DOCUMENTS["receipt"][0] not in seen:
        raise ValueError("procedure alone cannot establish receipt")
    for lang in ("en", "ru"):
        if len({c[lang].casefold() for c in claims}) != len(claims):
            raise ValueError("repeated sentence")
        if row[lang] != " ".join(c[lang] for c in claims):
            raise ValueError("unsupported copy")
    if "photo" in story:
        fields(photo, "sha256 credit captured")
        if (row["provider"] != "earth" or not re.fullmatch("[a-f0-9]{64}", photo["sha256"])
                or not photo["credit"].startswith(issuer + " / ")
                or date.fromisoformat(photo["captured"]).isoformat() != photo["captured"]
                or photo["captured"] > row["published"]):
            raise ValueError("photo evidence")
    suffix = "-" + row["published"] + "_en" if row["provider"] == "trade" else "/"
    return prefix + row["item"] + suffix, issuer, policy, license_url
