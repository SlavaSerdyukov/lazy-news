# Lazy News

**A finite world-news briefing in English and Russian** · Slava Serdyukov

Lazy News explores a simple reading habit. Catch up in a minute, check the
original source when you want more detail, and reach the end of the edition.

**Status — completed engineering portfolio project.** Development has stopped.
There was no production launch. The local demo runs on demand with fictional data.

## The reading experience

Each card covers one event in one or two sentences. The publication date,
attribution and original link stay close to the summary. A separately cleared
event image can accompany the text. Otherwise the reader shows a labeled,
code-drawn illustration.

Switch between English and Russian without changing the events or their order.
Choose System, Light or Dark. Only the theme preference is stored locally.
After the last card, the briefing ends.

## Why the project stopped

The hard part was finding enough material that met the editorial rules every
day. Across three pre-holiday sample editions on December 21–23, 2026,
**0 of 12 target cards** cleared the strict criteria for inclusion. The target
was four per day. An illustration could fill a photo gap, but it could not
resolve missing evidence, uncertain rights or a lack of independent reporting.

That short sample says little about other weeks or other source pools.
The decision was to keep the working reader and editorial tools as a portfolio
snapshot and leave the standards intact.

## Try the fictional briefing

Use Python 3.12+ with venv and SQLite 3.38+ with JSON support.
From the repository root, install the pinned reader dependency and run the rehearsal.

```sh
sh reader.sh setup
sh reader.sh test
sh reader.sh rehearse --port 0
```

Open **only the address printed by the launcher**. Port zero lets the OS
choose a free loopback port. Press Ctrl+C to stop the reader.

1. Open **Today** to see Liro’s two moons and a synthetic PNG.
2. Switch languages and choose **Yesterday** to see the floating gardens
   and the illustration fallback. The fictional source links are placeholders.
3. Return to **Today**. Yesterday is available only by explicit selection.
   Restart the rehearsal after midnight UTC to refresh the temporary dates.

[macOS and Linux setup](docs/PILOT.md#portable-reader-on-macos-or-linux) ·
[Technical walkthrough](docs/ENGINEERING.md)

## How the system works

| Layer | Boundary |
| --- | --- |
| Local editing | Python CLI tools validate bounded records, shared facts, evidence, dates and bilingual drafts. No automated ingestion or live model calls. |
| Editorial review | A first-party statement establishes what its issuer said. Multiple outlets repeating one release count as one origin. Conflicting or high-risk claims are held. |
| Edition | SQLite transactions keep language pairs together. The signed path checks local operator sign-off against the selected content and rechecks freshness, rights and withdrawal. |
| Media | Image approval is separate from text rights. The reader serves eligible local PNGs. Isolated JPEG conversion requires Linux x86-64. |
| Reader | Waitress binds to loopback. The browser uses plain JavaScript, text rendering and a restrictive content security policy. There are no HTTP editing routes. |

The signed pilot is an implemented local workflow. Its operator record and
content fingerprint cannot prove identity, translation accuracy or legal
permission. Human review is essential. Fixture approvals exercise those checks
without authorizing any real edition. Loopback assumes a trusted machine.

## Verification and repository map

On Linux with Python 3.12, **32 portable tests** passed and the **full suite
of 76 tests** passed, including the portable coverage. A launcher smoke check
confirmed both dated fictional editions, both language fields, PNG delivery
and shutdown. These checks cover software behavior, not editorial approval
or macOS certification.

| Start here | Contents |
| --- | --- |
| [reader.sh](reader.sh) · [application](lazy_news/) | Launcher, Python services and operator commands |
| [Browser assets](lazy_news/static/) | HTML, styles, illustrations and reader scripts |
| [Tests](tests/) · [fixtures](tests/fixtures/) · [tools](tools/) | Fictional inputs, regression suites and optional browser checks |
| [Engineering guide](docs/ENGINEERING.md) | Architecture, local commands, media isolation and validation limits |
| [Operator runbook](docs/PILOT.md) · [source registry](docs/SOURCES.md) | Review gates, recovery procedures and dated rights assessments |
| [Linux CI](.github/workflows/ci.yml) | Automated checks and build environment |
