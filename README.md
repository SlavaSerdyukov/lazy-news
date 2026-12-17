# Lazy News · M0

A mobile daily world briefing for readers who want the essentials and a
way to check the source. Each event has one ID and one card with one or two
sentences free of clickbait, an illustration, a UTC publication time and a
source link. Switching between RU and EN preserves the events and their
order. The edition ends after the last card.

All three events dated May 17, 2032 are fictional. Local source records use
the same templates as the cards. They exercise navigation and provide no
independent corroboration. CSS supplies the illustrations.

## Run locally

Use Python 3.11 or later. The app uses only the standard library. From the
repository root, run `python3 app.py` and open http://127.0.0.1:8080/ on the
same machine. Stop with Ctrl+C. The server strictly checks the Host header.
Keep this demo local and never expose it to the network.

- Run `python3 -m unittest -v` for standalone tests.
- The optional browser smoke test requires Python Playwright and Chromium.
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
   dependency checks and secret scanning. Before network exposure, replace
   `http.server` and configure TLS, rate limits, key management, minimal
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
