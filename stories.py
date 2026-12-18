"""Finite editorial records, without remote retrieval or automatic approval."""
import re
from datetime import date

NASA = "https://science.nasa.gov/earth/earth-observatory/"
MEDIA = "https://www.nasa.gov/nasa-brand-center/images-and-media/"
SOURCES = {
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


def check(row, story, today):
    if type(story) is not dict or row["provider"] not in SOURCES:
        raise ValueError("story source")
    header = story.copy()
    claims = header.pop("claims", None)
    photo = header.pop("photo", None)
    fields(header, "event risk review")
    if (not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)+", header["event"])
            or header["risk"] != "low-first-party"
            or header["review"] != "human-checked-evidence-rights-en-ru"
            or row.get("status") not in ("reported", "preliminary")
            or not 0 <= (today - date.fromisoformat(row["published"])).days <= 1):
        raise ValueError("defer story")
    prefix, pattern, issuer, policy, license_url = SOURCES[row["provider"]]
    if not re.fullmatch(pattern, row["item"]) or len(row["item"]) > 140:
        raise ValueError("story item")
    if type(claims) is not list or not 1 <= len(claims) <= 2:
        raise ValueError("claim count")
    for claim in claims:
        fields(claim, "subject_en subject_ru en ru qualifier_en qualifier_ru locator evidence")
        if claim["evidence"] != "primary-only-sufficient":
            raise ValueError("independent evidence required")
        for lang, alphabet in (("en", "[A-Za-z]"), ("ru", "[А-Яа-яЁё]")):
            sentence = claim[lang]
            if (not re.fullmatch(r"[^.!?。！？…]+[.]", sentence) or not re.search(alphabet, sentence)
                    or claim["subject_" + lang] not in sentence
                    or claim["qualifier_" + lang] not in sentence):
                raise ValueError("sentence or anchor")
        if re.findall(r"\d+", claim["en"]) != re.findall(r"\d+", claim["ru"]):
            raise ValueError("number disagreement")
        if bool(re.search(r"\b(not|never|no)\b", claim["en"], re.I)) != bool(
                re.search(r"\b(не|никогда|нет)\b", claim["ru"], re.I)):
            raise ValueError("check negation")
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
    return prefix + row["item"] + "/", issuer, policy, license_url
