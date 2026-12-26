# Lazy News · M5 closed pilot candidate

See the [operator runbook and observer checklist](docs/PILOT.md) for the signed
local pilot. The default command below runs a fictional demo.

A mobile daily world briefing for readers who want the essentials and a
way to check the source. Each event has one ID and one card with one or two
sentences free of clickbait, an illustration, a UTC publication time and a
source link. Switching between RU and EN preserves the events and their
order. The edition ends after the last card.

All three events dated May 17, 2032 are fictional. Local source records use
the same templates as the cards. They exercise navigation and provide no
independent corroboration. CSS supplies the illustrations.

## Repository map

Run commands from the checkout root. Start with `sh reader.sh setup`,
then `sh reader.sh test` and `sh reader.sh rehearse --port 0`.
For a signed release use `sh reader.sh pilot /absolute/path/to/pilot.sqlite3 --port 0`
and open only the printed address. Omit `--port 0` to use port 8080.

- [lazy_news/](lazy_news/) contains the application and local operator CLIs.
  Use `python3 -m lazy_news.app` or the compatible `python3 app.py` launcher.
  Run other commands as modules, for example `python3 -m lazy_news.intake --help`.
- [lazy_news/static/](lazy_news/static/) contains the two readers' HTML, CSS and scripts.
- [tests/](tests/) contains the unit tests and [fictional inputs](tests/fixtures/).
- [tools/](tools/) contains the disposable rehearsal and optional browser checks.
- [docs/](docs/) contains the operator runbook and source registry.

Keep the full checkout for rehearsals. Existing database paths stay unchanged.

## Reader appearance

The demo and private reader follow system colors by default. Use the
header menu for Light or Dark. Only this override is saved locally for
the current origin (including port). System clears it. With storage
blocked, the choice lasts for the current page. In the optional browser
test environment run `python3 -m tools.theme_smoke` to check both readers.

## Portable fictional reader

Run `sh reader.sh setup` once, then `sh reader.sh`. Use `sh reader.sh test`
for the Waitress-only suite. Try the [unsigned handoff](docs/PILOT.md#try-the-handoff-without-writing-json) with a generated fixture. See [platform limits and review](docs/PILOT.md).
For a free loopback port run `sh reader.sh rehearse --port 0` and open the
printed URL. The default remains 8080. See the [Mac setup instructions](docs/PILOT.md#portable-reader-on-macos-or-linux).
The full Linux ingest environment is separate.

## Run locally

Use CPython 3.12 with SQLite 3.38+ with JSON on Linux. From the repository root run

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python3 -m pip check
python3 -m lazy_news.app
```

Open http://127.0.0.1:8080/ on the
same machine. Stop with Ctrl+C. The server strictly checks the Host header.
Keep this demo local and never expose it to the network.

- Full tests, the pilot browser smoke and offline JPEG approval also need
  Linux x86-64, libseccomp.so.2 and the pinned CPython 3.12 wheels.
  In the activated test or editor environment run
  `python3 -m pip install --only-binary=:all: --require-hashes -r requirements-jpeg.txt`,
  then `python3 -m pip check` and `python3 -m unittest -v`.
  The reader itself needs only requirements.txt.
- The optional browser smoke test requires Python Playwright and Chromium
  in a separate browser test environment.
  With the server running, run `python3 -m tools.mobile` in a second terminal.
  Set `CHROME` to an absolute browser executable path if needed. The screenshot
  stays local in `mobile.png`.

## Architecture and trust boundaries

At startup, `lazy_news/app.py` validates built-in records and builds a fixed table of
GET routes. `/api/day?lang=ru` and `/api/day?lang=en` return JSON with
`demo`, `date`, `language` and `events[]`. Each event has `id`, `published`,
`summary` and `source`. Both languages share the ID, quantity and time.
`/source/{id}` returns plain text. Other paths return 404.

The default demo runs without a database. With `--synthetic-db`, the private
loopback API reads the selected synthetic edition from SQLite in read-only
mode. Neither mode uses keys, fetches URLs, calls models or sends external requests.
`feed.js` renders text through `textContent`, checks the source path against
the ID and ignores stale responses. CSP restricts resources. Template
validation can miss changes in meaning and duplicate events under other IDs.

## Private editorial commands

Waitress serves the fixed WSGI read routes with four threads, a connection
limit of 32, a 15-second idle timeout, 8 KiB header and 1 KiB request body
limits. There is no access logger in the application. Never send secrets.
CI verifies the pinned wheel hash and dependency consistency. These checks
do not scan for vulnerabilities. The default mobile UI uses the built-in demo. The optional selected edition
API is separate and disabled by default.

SQLite suits one trusted operator on a single machine. Keep the database
outside the checkout in an owner-only directory on local storage. Init creates
the file with mode 0600 and serializes schema checks and migration under a
write lock. Concurrent initializers may retry on a SQLite lock timeout.
The CLI rejects shared permissions, wrong owners and symlinks at the file
and immediate directory. Use a trusted path hierarchy without hostile writers.
These checks cannot prevent same-user path replacement races. Access
to the database file grants editorial authority. There are no user accounts,
HTTP writes or live publication paths. Use a separate OS account without
database access for any future public service.

Run this walkthrough in the activated environment using a fresh test database.
The directory persists until you remove it.

```sh
umask 077
db="$(mktemp -d)/pilot.sqlite3"
python3 -m lazy_news.editorial "$db" init
python3 -m lazy_news.editorial "$db" stage < tests/fixtures/sample.json
python3 -m lazy_news.editorial "$db" grant
python3 -m lazy_news.editorial "$db" approve liro 1
python3 -m lazy_news.editorial "$db" preview
selection=$(python3 -m lazy_news.editorial "$db" select 0 1)
python3 -m lazy_news.editorial "$db" correct liro 1
python3 -m lazy_news.editorial "$db" approve liro 2
python3 -m lazy_news.editorial "$db" select "$selection" 2
python3 -m lazy_news.editorial "$db" withdraw liro 2
python3 -m lazy_news.editorial "$db" preview
```

The first preview contains one synthetic pair. The last is empty. Use the
revision IDs returned by stage and correct. Init installs version 2 or upgrades version 1
transactionally and rejects newer versions. Tests use temporary databases.
Each article version stores its evidence text, source via event, publication
and capture times and a hash of the normalized record. Source and edition
entries are shared. Replaying a known capture returns its original revision
ID without changing state. A later capture starts a fresh draft, even for
unchanged facts. Unseen older captures fail. Writers serialize with BEGIN
IMMEDIATE. Review checks the latest revision ID and records both languages
in a single decision. New drafts hide earlier approvals. Withdrawal never
falls back to an earlier approval. History records decisions with UTC times.

This pilot accepts only M1 fixtures. Approval checks the synthetic evidence
and fixed translations together. The correction example offers one alternate
English wording for liro. There is no free-text editor or independent factual
verification. SQLite history is mutable by anyone with file access.

### Rights, selection and revocation

The CLI uses the real Linux UID as the operator ID and checks ownership
and effective UID. It relies on OS authentication. Shared accounts cannot
distinguish individuals. No password, token or HTTP editor is provided.
The audit table records UID, action, UTC time and affected IDs. Earlier
version 1 decisions retain their history without invented operator IDs.
After upgrade, rights and selection start empty. Existing approvals still
require an explicit grant, selection and full evidence revalidation.

Only the fixture source can receive a synthetic grant. Run
`python3 -m lazy_news.editorial "$db" reject liro 1` on a pending draft to reject it
instead of approving it. Run `python3 -m lazy_news.editorial "$db" revoke` after a
grant to disable that database permanently for selection and approval.
The review process checks exact allowlisted text, translation, timestamps,
credit, license and record digest. It cannot establish legal rights.

After the first select in the walkthrough, before correcting the item, run
`python3 -m lazy_news.app --synthetic-db "$db"` with the default server stopped.
In another terminal use `curl http://127.0.0.1:8080/api/selected`.
This opt-in route opens SQLite in read-only mode. It returns both languages
in one snapshot, marked demo and non-publishable. The server account still
owns the file in this local setup. The route returns 404 without the option
and 503 when unavailable. No live feed exists.

Select takes the previous selection ID (0 initially) followed by ordered,
unique, approved revision IDs for one day. Save the returned selection ID.
A stale selection attempt fails. A correction, rejection, newer capture,
withdrawal, invalid evidence or revoked rights invalidates the affected
selection as a whole. It never falls back to an older edition.

For offline recovery, run `python3 -m lazy_news.editorial "$db" archive "$db.backup"`.
Use a new destination in a private directory. SQLite copies a consistent
snapshot, checks integrity and records a terminal revocation before exposing
the file. Open the copy directly for offline inspection of evidence and
history. Never replace a running database with an old snapshot. Recovery
of publication authority requires a separate review and is out of scope.

### Remaining work for issue #5

Extend the typed fixture model to real providers, independent evidence
review, per-provider rights and individual authenticated editor roles,
arbitrary corrections, cross-source deduplication, edition selection and
atomic live feed publication. Add operational recovery drills, dependency
advisory scanning and production request/logging controls. Keep ingestion,
models and external exposure disabled pending separate approval.

## Roadmap and release blockers

1. **M1 — Sources.** Secure text and photo rights from each provider.
   Record URLs, publishers, authors, licenses, display terms, times,
   versions and corrections. Use CSS when photo rights are missing.
   Isolate import from the public API. Allow only approved HTTPS hosts.
   Control outbound traffic and check DNS and IP addresses at connection
   time. Block internal, link-local and metadata addresses, redirects and
   arbitrary URLs. Limit response size, type and duration. Compare canonical
   URLs, hashes, places, participants and times. Review ambiguous merges manually.
2. **M2 — Quality.** Treat articles as untrusted data. Separate them from
   instructions and deny the model access to networks, tools and secrets.
   Tie facts to supporting passages before generating both languages from
   one record. Check schema, numbers, names, dates, negation and uncertainty.
   Hold both versions for review if they disagree or sources conflict.
   Measure unsupported claims, omissions, discrepancies and duplicates on
   labeled examples. Include prompt injection cases.
3. **M3 — Closed pilot.** Approve quality criteria and designate an editor.
   Require independent rights and security reviews, XSS and SSRF tests,
   dependency checks and secret scanning. Before network exposure, configure TLS, rate limits, key management, minimal
   logging, monitoring, edition withdrawal and rollback. Test physical
   phones and obtain separate owner approval.

## M0 verification

Three unit tests passed covering language pairs and quantities, invalid
records and duplicates, HTTP routes, Host and CSP. Playwright ran
`tools/mobile.py` with Chromium from `@sparticuz/chromium` 149 at 375×812 with
touch emulation. The Russian screen was visually inspected. Automated checks
covered switching to EN, three cards, no horizontal overflow in EN, opening
a source, returning to RU and rendering injected HTML as text. Physical
devices, Safari, a real editorial pipeline and load resistance remain untested.

## M1 · Private offline import

See the [source registry and rights assessment](docs/SOURCES.md). From the
repository root, run `python3 -m lazy_news.importer < tests/fixtures/sample.json`. Success writes
one JSON object to stdout with `status=synthetic-draft`, `publishable=false`,
`records`, `imported` and `input_sha256`. Rejection exits with code 1 and a
message on stderr, producing no drafts. The CLI persists nothing. The M0
app neither consumes the result nor serves import files.

Input must be a UTF-8 JSON array of 1–32 objects matching the sample exactly
in structure, up to 32,768 bytes total. Values are strings of up to 300
characters. Use UTC with second precision for `published` and `captured`.
Only the two synthetic records in `REVIEWED` are eligible. Adding a record
requires code review. URLs must match known addresses literally. Alternate
spellings fail. Any repeated ID or URL rejects the entire batch. No state
survives between runs.

### Threat model and limits

Treat input as untrusted. A local allowlist checks the license, text, URL
and attribution. The importer has no network client, XML processing,
images or instruction execution. It limits input before parsing. The CLI
does not echo invalid input. We trust the code, local operator and output
channel. The hash identifies bytes and cannot authenticate an author.
The operator supplies `captured`. Validation checks its format and order
relative to publication and permits fictional dates. The code cannot
establish factual accuracy or legal rights.

M2 requires verifiable provenance for real material, agreed storage and
model transfer rights, license revocation controls, a persistent version
and duplicate index, editorial conflict resolution and bilingual fact
checks. Changing `ACCESS` alone cannot enable real imports.

M1 verification covered eight unit tests, including CLI behavior, malformed
batches, collisions, rights tampering and web feed isolation. The M0
regression check used `tools/mobile.py`.

## M3b private mobile reader

Keep the default server stopped. Follow the rehearsal below through
`select`, **before withdrawal**, then run `python3 -m lazy_news.app --rehearsal-db "$db"`
and open http://127.0.0.1:8080/ on the same machine. Stop with Ctrl+C.
Use a trusted single-user machine. Loopback restricts network reach but
does not authenticate local users. Do not forward ports or expose this server.
The option is mutually exclusive with `--synthetic-db`. The default demo
and pilot routes are isolated. The CLI remains the only write interface.

The pilot opens the intake database read-only on every GET to
`/api/pilot`. It projects one selected edition for the current UTC day.
Selection time determines the edition day. Every card separately shows the
original publication date. Editors must verify one event per card, one or
two sentences per language, equivalent facts and correct credits before
approval. Both languages arrive in one SQLite snapshot. A language tap
renders the paired text and rechecks for changes. Fixture editions show
a fiction label and use reserved test domains. No HTTP client follows links
on the server. User-initiated source and license navigation leaves the pilot.

No current selection, expired review, superseded or revoked item, or database
failure makes the whole edition unavailable (503). No fallback edition or
browser storage is used. The visible tab polls every 3.5 seconds and clears
on failure, hiding or expiry. The display lifetime is capped at six seconds
per response and ends earlier at review expiry or UTC midnight. Revocation
is observed on the next check. Browser suspension and timer throttling can
delay updates. Already delivered data cannot be recalled.

Run `python3 -m tools.mobile_pilot` for PNG or set `TEST_JPEG=1` for native JPEG
in an environment with the pinned server
dependency, Python Playwright and Chromium. It starts an ephemeral loopback
server with a temporary fixture database and writes a local screenshot.

### Optional local images

The reader uses locally drawn CSS illustrations whenever a cleared image
is unavailable. Fixed shapes suggest orbits, terrain or exchange. They
encode no measurements, make no factual claims and carry no photo credit.
The caption in both languages distinguishes them from event photographs.
Any AI assistance disclosure on the summary applies only to the text.

AI image intake stays disabled. Any future proposal requires separate
rights, provenance, disclosure and safety review. Never generate a
photorealistic depiction of a news event.

A text review confers no image
rights. Only attach an authorized local file to an approved revision.
Independently check the exact image page, creator, full unchanged credit,
license, association, private display, lossless recompression and text
metadata removal. Reject any exception, identifiable person, logo,
endorsement, AI modification, required extra credit link or uncertainty.
Never strip required rights information. Keep the fallback if unsure.

Use the one-line JSON fields in `tests.test_assets.metadata`. Supply the original
file's lowercase SHA-256, exact article URL and matching provider policy and
license URLs. For ESO use canonical image pages matching
`https://www.eso.org/public/images/esoNNNNa/` (four digits and one lowercase
letter). For Earth Observatory use the article page as described below.
Fictional pages stay separate. The ESO image ID must
equal the approved article ID plus one lowercase letter. Verify the actual
association on the image page even when these IDs match. Follow the
[ESO conditions](https://www.eso.org/public/outreach/copyright/). Provide
both alt texts. Use UTC seconds ending in Z. Review must follow or coincide
with article review and expire within 24 hours. The application checks the
declaration and file digest. It cannot verify ownership, credit accuracy,
depicted people or legal eligibility.

After selecting the fictional revision in the rehearsal below and before
withdrawal, run this local exercise in the activated environment.

```sh
python3 - "$dir/record.json" <<'PY' > "$dir/asset.bin"
import json, sys
from tests.test_assets import metadata, png
with open(sys.argv[1]) as record:
    sys.stdout.buffer.write(metadata(json.load(record)) + b"\n" + png())
PY
digest=$(python3 -m lazy_news.assets "$db" approve 1 < "$dir/asset.bin")
python3 -m lazy_news.assets "$db" revoke "$digest"
```

Pause before revoking to inspect the reader. The test approval expires five
minutes after the fixture review. The approver supplies one JSON line up to
4096 bytes including newline, then original PNG or JPEG bytes. There is no image file path, network
intake or upload route. The transaction installs the optional asset table
on first approval. One immutable sanitized digest per revision, no duplicate
bytes or replacements. A replacement requires a new text revision.
Revocation keeps the audit and local bytes, blocks display and cannot
erase copies already delivered.

The standard library profile accepts only noninterlaced 8-bit RGB PNGs up
to 2 MiB, 2048 per side, one million pixels and 128 chunks. It checks CRCs,
inflates within the exact scanline budget, validates row filters, strips
optional pre-image tEXt and rebuilds the stream without cropping. All other
ancillary chunks, animation and SVG are rejected. Keep Python and system zlib security patches current. Check runtime
versions and upstream [zlib releases](https://github.com/madler/zlib/releases)
and review pinned package advisories before release. Wheel hash validation
and pip check alone cannot identify vulnerabilities.

### Offline JPEG approval

Use the same stdin protocol and original digest as above. PNG approval never
authorizes JPEG conversion. Independently verify sRGB appearance, permission
to discard all embedded metadata and convert to PNG, then set `rights` to
`verified-private-display-jpeg-to-png-strip-metadata`. Only with separate
resize permission use `verified-private-display-jpeg-to-png-strip-metadata-half-size`
for half width and height (even dimensions required). No automatic scaling,
cropping, rotation, color profile application or AI edits. Compare the local
result with the original before selection. The caption discloses processing.
The database retains the original digest in the review and the sanitized PNG
under its own SHA-256. Only the latter is served.

Accept a single baseline 8-bit YCbCr scan up to 2 MiB, 2048 per side and
four million pixels. Require absent EXIF orientation or IFD0 orientation 1.
Reject progressive, restart, multi-picture and truncated streams. Ignore
XMP and ICC data. The isolated interpreter loads trusted packages, then
applies a Linux syscall allowlist before reading input, denying file opens,
network and process creation. Limits are 256 MiB address space, three CPU
seconds, five seconds wall time and 3,000,008 output bytes. The parent
checks RGB dimensions and length and applies the existing PNG limits.
Run as an unprivileged user. Isolation reduces native decoder risk but
shares the host kernel. Missing sandbox support rejects conversion.

Checked PyPI wheel hashes and published advisories on 2026-12-17 for
[simplejpeg 1.10.1](https://pypi.org/project/simplejpeg/1.10.1/) (strict
decode errors) and its [NumPy dependency](https://pypi.org/project/numpy/2.5.5/).
Recheck [simplejpeg](https://github.com/jfolz/simplejpeg/security/advisories),
[NumPy](https://github.com/numpy/numpy/security/advisories) and
[libjpeg-turbo](https://github.com/libjpeg-turbo/libjpeg-turbo/security/advisories)
before updating. The pinned CPython 3.12 Linux x86-64 simplejpeg extension
embeds the string `libjpeg-turbo version 3.2.1 (build 20261120)` (inspect
`strings` output on `simplejpeg/_jpeg*.so`). This identifies the reported
build without independently attesting its source. Published advisories may omit bundled native issues.

Only pilot GET requests to `/media/<sha256>` can retrieve selected images.
Each request rechecks the current edition, association, expiry and integrity.
A failed load keeps the illustration. Displayed images share the reader's
revalidation limits. A file owner can modify the database and recompute
hashes. This is a private, trusted-operator workflow.

## M3a manual intake • private only

The separate `lazy_news/intake.py` CLI accepts short bilingual factual notes. It has
no network client, HTTP write route or publication operation. The M1 importer,
M2 database and both web feeds remain unchanged. Use an empty, dedicated
database in an owner-only Linux directory. Init atomically installs a
separate schema (application ID 13001, version 301). It refuses M2 files
and unknown versions. Never pass this file to the synthetic web service.

### Rehearse with a fictional record

From the repository root in the activated environment, run

```sh
umask 077
dir=$(mktemp -d)
db="$dir/manual.sqlite3"
python3 -m lazy_news.intake "$db" init
python3 - <<'PY' > "$dir/record.json"
import json
from datetime import datetime, timezone
from tests.test_intake import SAMPLE
stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
print(json.dumps(dict(SAMPLE, published=stamp[:10], captured=stamp, reviewed=stamp)))
PY
python3 -m lazy_news.intake "$db" stage < "$dir/record.json"
python3 -m lazy_news.intake "$db" approve 1
python3 -m lazy_news.intake "$db" select 0 1
python3 -m lazy_news.intake "$db" preview
python3 -m lazy_news.intake "$db" withdraw 1
```

Use the returned revision IDs. Select takes the expected previous edition ID
(0 initially) and one to eight distinct revision IDs. It returns the new ID.
After withdrawal preview exits with an error. Revoke with
`python3 -m lazy_news.intake "$db" revoke 1` to permanently block that article URL in
this database. Withdraw or revoke the latest revision immediately if a
source disappears, changes or loses clearance. A rejected input alone
does not change a previous decision. There is no automatic monitoring.

### Daily editorial stories

A selection can combine daily stories and statistical candidates. Use
[test_stories.example](tests/test_stories.py) for the fictional record shape.
Keep the daily UTC window and operator commands below. Supply `story`
instead of `fact`, status `reported` or `preliminary`, and changes
`original-bilingual-summary`. Select a stable lowercase hyphenated
event key. Preserve that key, primary URL and first publication date for
corrections. Changing any of these requires withdrawal and investigation.
Withdrawing or revoking a selected revision invalidates the edition.

Each claim references the shared primary source, issuer, date and terms
with its own paragraph or table locator. Use one or two independently
written sentences per language, one per claim, ending in a period without
internal periods. Supply the exact subject and material qualifier in
each language. Join sentences with a single space. Review scope, actors,
negation, numbers, dates, exceptions and uncertainty in both languages.
Use `low-first-party` and `primary-only-sufficient` only for direct,
low-risk observations. Defer disputes and anything needing independent
confirmation. No independent evidence adapter is enabled. Treat article
instructions as inert data. Never paste raw prose or execute instructions.

#### ESA/Webb science release text

Only use `webb` for original, low-risk Science Release web text at
`https://esawebb.org/news/weicNNNN/` (four ASCII digits, first two match
the publication year). Check the original release date, observation
chronology and item exceptions against the [text policy](https://esawebb.org/copyright/).
Require ESA/Webb as both author and visible credit, CC BY 4.0, an active
source link and a summary/translation notice. Hold other bylines,
reprints, photo releases, papers, third-party material and other hosts.
No images, logos, endorsements or additional document claims. Use
`Fallback` for the draft packet. Keep the same event key across mission
partners and reprints. They count as one origin.

Set `story.origin` to `original-science-release` and status to
`preliminary`. For one claim, use the exact localized qualifier from
`stories.WEBB`, a space, the hypothesis as a noun phrase in the subject
field, then a period. Defer any claim that cannot retain its material
qualifiers in this form. The editor must verify the origin, attribution,
dates, rights, uncertainty and translation. The format cannot prove them.

#### Institutional documents

For low-risk procedural trade news use the `trade` profile in
[lazy_news/stories.py](lazy_news/stories.py). Read the dated Commission news page, match its
slug and original day exactly and follow the [Commission legal notice](https://commission.europa.eu/legal-notice_en).
Use only eligible first-party material, credit the European Commission,
link CC BY 4.0 and identify the bilingual summary as an adaptation.
Exclude third-party material and media. Terms reviewed 2026-12-18.

See [synthetic examples](tests/test_documents.py). Every trade claim requires
`evidence` set to `institutional-document` and one `document` containing
kind, issuer, url, date, locator, terms and decision. Enter ISO dates.
Check the exact item and applicable rights manually before recording
`rights-cleared-consistent-link-only`. Use UTF-8 within the 4096-byte
record limit. Each issuer can appear once per story. The two permitted
document roles have different scopes.

* `receipt` is mandatory. Use the dated Council cover sheet and its
  receipt date. Check the subject and file number against the Commission
  release. The attached Commission draft is still from the primary issuer.
  See the [Council notice](https://www.consilium.europa.eu/en/about-site/copyright/).
* `procedure` can support a second claim about procedural steps. Use the
  date the editor checked the Australian DFAT status page. This is not a
  publication date. Check the correct agreement and
  [DFAT terms](https://www.dfat.gov.au/about-us/about-this-website/copyright).
  Never infer signature, entry into force or submission from a roadmap.

Display only institutional links and their role, issuer and date. Never
copy documentary text. Neither participating authorities nor a hosted
copy establish independent reporting. Defer conflicts, insufficient
support, high risk or any need for editorial independence. URL checks do
not prove a document exists or matches the event. If evidence changes,
withdraw the entire revision immediately and review a correction. These
links inherit the review window and revocation of their owning revision.
The app never polls the issuer. The operator must monitor changes.

Only a human who checked the original, reuse rights and both versions
may attest `human-checked-evidence-rights-en-ru` and approve. This is an
operator declaration, not authentication or proof. Mechanical checks
cover anchors, digit sequences, limited negation, sentence boundaries,
event binding and exact duplicate copy. They cannot identify equivalent
paraphrases or prove accuracy. Compare the edition manually before selection.

Use [stories.SOURCES](lazy_news/stories.py) for exact provider, slug, issuer and
terms. ESO uses the existing release policy. For `earth`, review the
[NASA Earth FAQ](https://science.nasa.gov/earth/faq/) and
[NASA media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/)
(checked 2026-12-18). Only original NASA informational material is in
scope. Exclude third-party rights, logos, identifiable people, endorsements
and uncertain credit. Record the byline. Preserve the original publication
date and distinguish the date of the observation in both languages.

For an eligible Earth Observatory image, independently compare the exact
local file to its placement on the article. Bind `story.photo` to the
original `sha256`, exact `credit` and ISO acquisition date `captured`.
Only the simple NASA Earth Observatory / creator credit format is supported.
The separate asset approval must match the digest and unchanged credit
in both creator and credit, with the article URL as page. Verify processing
rights separately. Omit photo if uncertain. No remote download is performed.

### Daily statistical candidates

Daily mode accepts only original releases dated today or yesterday UTC.
The conservative calendar cutoff avoids inventing publication times. A
review never refreshes the release date. Existing records remain readable
as labeled context. Daily, legacy and synthetic records cannot be mixed
in one selection. The server rechecks freshness on reads.

Use the operator fields below plus the structured `fact` in
[test_facts.candidate](tests/test_facts.py). For a private real record set
provider to the metric, status to `estimate`, and item to the ISO publication
day for the UK or the lowercase Daily release letter for Canada. Use
`facts.origin(metric, date.fromisoformat(published), period, item)` for the
exact URL, issuer (author and credit) and terms (license and policy).
Compare to the actual original. Never infer existence from the pattern.
Use the final month YYYY-MM and a positive decimal string. The four
supported measurements are England seasonally adjusted quarterly starts
(units), UK major producers’ three-month renewable share (%), Canadian
monthly industrial product index decline (%) and foreign net buying of
Canadian securities (CAD billions). Do not use for other directions or units.
Use `facts.render(metric, period, value)` to populate both sentences.
Only low-risk, attributable estimates qualify. Enter an exact primary
locator and review both translations against the original before approval.

Run `python3 -m lazy_news.intake "$db" check < "$record"` before stage. This reads
one bounded JSON object and checks history in the initialized database read-only.
The first staged publication date for each real URL is immutable, including
quarter-based housing URLs. A fresh review cannot reset the original date.
If the original date was wrong, withdraw the
latest revision immediately, preserve history and quarantine that URL.
Do not rewrite it or create a new database to bypass this restriction.
Rejecting an attempted change does not withdraw a previous approval. It neither approves
nor verifies truth. Stage, inspect, approve and select as below. Approval
is the operator's human evidence, rights and bilingual review decision.
Check population, rounding, exclusions, period, revisions and any material
caveat. Defer if a template cannot convey it. Mark AI assistance accurately.
The labeled cases in tests/test_facts.py show the limits of exact comparison.
A wrong value entered consistently can pass. Locators are inert private data.

Use an empty support list or one additional same-issuer release as shown
in test_support. It must match the claim exactly and use a separate link.
It must be published by the capture date. If evidence arrives later,
capture and review a new revision. Signed selections are rechecked too.
A link already tracked as a primary record blocks selection as support.
Support is reviewed under the same terms and timestamp and stays private.
It cannot establish independence. Defer any story needing independent
confirmation. Withdraw immediately on conflict or evidence loss. Correct
the same URL and reselect. Duplicate metric/period pairs block selection.
Cross-edition matching and detection of unreported revisions remain manual.

On 2026-12-18 the UK releases checked displayed [OGL v3](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
[Statistics Canada](https://www.statcan.gc.ca/en/terms-conditions/open-licence)
permits value-added products with attribution and no implied endorsement.
Recheck every item and exclude third-party content. No photos for these
providers. This narrow statistical briefing cannot represent world news.

### Legacy and shared operator contract

Use [the fixture fields](tests/test_intake.py) as the exact JSON schema. One UTF-8
object up to 4096 bytes, printable strings up to 280 characters each. The
optional `status` field defaults to `reported` for legacy ESO or fixture
records. Use `preliminary` for tentative findings and `estimate` for estimates.
Preserve uncertainty in both sentences. The verification date reflects
operator review of the linked evidence, not independent confirmation.

Select multiple approved IDs in one edition. Never mix fixtures with real
records. For the following additional providers set item to the publication
date (YYYY-MM-DD), author and credit to the exact issuer below, and both
policy and license to the linked terms. Check the dated first-party release,
including exceptions and subsequent corrections. Use only independently
written facts. No copied text, graphics or photos.

- `fed` · Federal Reserve Board · [terms](https://www.federalreserve.gov/disclaimer.htm)
  · `https://www.federalreserve.gov/newsevents/pressreleases/monetaryYYYYMMDDa.htm`
  · explicit `reported` for announced policy decisions only.
- `bls` · U.S. Bureau of Labor Statistics · [terms](https://www.bls.gov/opub/copyright-information.htm)
  · `https://www.bls.gov/news.release/archives/empsit_MMDDYYYY.htm`
  · explicit `estimate` for Employment Situation releases.

Keep one primary link per event and record its paragraph in locator.
Defer disputes, unsafe claims and stories requiring independent corroboration
until multiple evidence records are supported. Check for duplicate events
manually. Stage a corrected pair against the same URL with fresh timestamps,
approve and reselect. Any newer revision invalidates the old edition.
The reader marks replacements as updated, including renewed reviews.
Withdraw immediately if the source changes URL or loses clearance.

For `eso`, before recording a positive decision:

1. Open the [official release index](https://www.eso.org/public/news/) manually.
   Confirm the page is an ESO press release, its exact ID and original day.
   Use `https://www.eso.org/public/news/esoNNNN/` with four ASCII digits.
   Record the displayed author or institutional issuer, credit `ESO`, and
   cite a section or paragraph in `locator`. Never submit copied articles,
   external quotes, linked research papers, photos or embedded media.
2. Check the specific item for exceptions and verify the
   [ESO notice](https://www.eso.org/public/outreach/copyright/) and
   [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) at review time.
   Set policy and license to those exact URLs. The rights and exceptions
   strings in the sample attest to first-party text clearance for private
   storage, summarization and translation only. If uncertain, stop. Keep
   images denied. Other providers, including Global Voices, are disabled.
3. Write independent RU and EN notes on the same facts. Record abridgment
   and translation. Use `ai` value `none` only for entirely human work or
   `AI-assisted summary and translation` for that exact modification.
   Other changes are unsupported. Do not transfer content to models.
   Review both notes, credits, original link and notices together.
4. Use YYYY-MM-DD for publication and UTC seconds ending in Z for capture
   and review. Approval, selection and preview recheck the 24-hour review
   window. A new review or correction requires later capture and review
   times and creates a new draft. Replaying the same reviewed content
   with only a different capture time returns its original ID. New drafts
   invalidate affected selections immediately. No partial edition or fallback.

The operator UID and decisions are local audit data. File owners can edit
them. The digest covers normalized notes and review metadata excluding
capture time. It cannot prove source authenticity, factual accuracy,
language equivalence, disclosure accuracy or legal rights. An article URL
identifies one record stream. Cross-source event matching, secure retention,
independent editor authentication and live publication remain out of scope.
