# Lazy News · M2a service foundation

A mobile daily world briefing for readers who want the essentials and a
way to check the source. Each event has one ID and one card with one or two
sentences free of clickbait, an illustration, a UTC publication time and a
source link. Switching between RU and EN preserves the events and their
order. The edition ends after the last card.

All three events dated May 17, 2032 are fictional. Local source records use
the same templates as the cards. They exercise navigation and provide no
independent corroboration. CSS supplies the illustrations.

## Run locally

Use CPython 3.12 with SQLite 3.37+ on Linux. From the repository root run

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python3 -m pip check
python3 app.py
```

Open http://127.0.0.1:8080/ on the
same machine. Stop with Ctrl+C. The server strictly checks the Host header.
Keep this demo local and never expose it to the network.

- Run `python3 -m unittest -v` for standalone tests.
- The optional browser smoke test requires Python Playwright and Chromium
  in a separate browser test environment.
  With the server running, run `python3 mobile.py` in a second terminal.
  Set `CHROME` to an absolute browser executable path if needed. The screenshot
  stays local in `mobile.png`.

## Architecture and trust boundaries

At startup, `app.py` validates built-in records and builds a fixed table of
GET routes. `/api/day?lang=ru` and `/api/day?lang=en` return JSON with
`demo`, `date`, `language` and `events[]`. Each event has `id`, `published`,
`summary` and `source`. Both languages share the ID, quantity and time.
`/source/{id}` returns plain text. Other paths return 404.

The app has no database, keys, URL fetcher, model or external requests.
`feed.js` renders text through `textContent`, checks the source path against
the ID and ignores stale responses. CSP restricts resources. Template
validation can miss changes in meaning and duplicate events under other IDs.

## M2a private editorial pilot

Waitress serves the fixed WSGI read routes with four threads, a connection
limit of 64, a 15-second idle timeout, 8 KiB header and 1 KiB request body
limits. There is no access logger in the application. Never send secrets.
CI verifies the pinned wheel hash and dependency consistency. These checks
do not scan for vulnerabilities. The browser still receives only the built-in
demo, even when an editorial database exists.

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
python3 editorial.py "$db" init
python3 editorial.py "$db" stage < sample.json
python3 editorial.py "$db" approve liro 1
python3 editorial.py "$db" preview
python3 editorial.py "$db" correct liro 1
python3 editorial.py "$db" approve liro 2
python3 editorial.py "$db" withdraw liro 2
python3 editorial.py "$db" preview
```

The first preview contains one synthetic pair. The last is empty. Use the
revision IDs returned by stage and correct. Init installs schema version 1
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

### M2b work remaining for issue #5

Define general typed article and response schemas, independently reviewed
evidence, source rights revocation, editor identity and authorization,
arbitrary corrections, cross-source deduplication, edition selection and
atomic live feed publication. Add backup and recovery tests, dependency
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
`mobile.py` with Chromium from `@sparticuz/chromium` 149 at 375×812 with
touch emulation. The Russian screen was visually inspected. Automated checks
covered switching to EN, three cards, no horizontal overflow in EN, opening
a source, returning to RU and rendering injected HTML as text. Physical
devices, Safari, a real editorial pipeline and load resistance remain untested.

## M1 · Private offline import

See the [source registry and rights assessment](SOURCES.md). From the
repository root, run `python3 importer.py < sample.json`. Success writes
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
regression check used `mobile.py`.
