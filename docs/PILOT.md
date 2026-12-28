# Local pilot runbook

This documents the portfolio snapshot. The signed path describes operator
controls. No approved edition or hosted pilot is provided.

Use a trusted single-user machine. Keep the browser and
Waitress on that machine. No keys, accounts or network hosting are required.
Every local process can potentially reach loopback. Never forward the port.

## Portable reader on macOS or Linux

From the checkout use a clean dedicated environment. Use Python 3.12+
with SQLite 3.38+ and JSON. Set PYTHON to the interpreter path if needed.

```sh
sh reader.sh setup
sh reader.sh test
sh reader.sh
```

Setup installs only the pinned Waitress wheel. Later runs work offline.
Setup checks python3, then python3.14, python3.13, python3.12 and python3.15
on PATH. An explicit PYTHON disables discovery. If setup fails, check that
override or run `unset PYTHON`. On macOS install a compatible Python from
python.org yourself or use an existing Homebrew installation with
`PYTHON="$(brew --prefix python@3.12)/bin/python3.12" sh reader.sh setup`.

The last command starts fictional data on loopback port 8080 by default.
If busy, leave other services running. Use `sh reader.sh rehearse --port 0`
for a free port or specify a decimal port in 1–65535. Open the exact
http://127.0.0.1 URL printed after startup each time. Stop with Ctrl-C.

The disposable rehearsal opens Today. Choose Yesterday explicitly to see
a different fictional card with its own source and labeled illustration.
Both dates use UTC. Changing days preserves language and theme. If a day
is unavailable, the other is never substituted. Both temporary selections
expire at UTC midnight. Restart the rehearsal to generate a fresh pair.
The optional Chromium check `python3 -m tools.mobile_days` uses the launcher
after setup. No signed pilot or production archive participates.

For an already signed local release use
`sh reader.sh pilot "$HOME/.local/share/lazy-news/pilot.sqlite3"`.
The default port is 8080. To let the OS choose a free loopback port, run
`sh reader.sh pilot "$HOME/.local/share/lazy-news/pilot.sqlite3" --port 0`.
A specific decimal port from 1 to 65535 also works. If busy, leave other
services running and retry with `--port 0`. Open only the exact address
printed after successful startup.
Startup rechecks permissions, sign-off UID, freshness and integrity.
Use the authoritative local database only. Never change a UID, move an
old snapshot into service or copy the Linux database to bypass sign-off.
The reader handles approved PNGs including images previously converted
on Linux. It does not import native JPEG packages. Linux x86-64 tested.
macOS and ARM are intended targets, still unverified. If host or UID
differs, stop and arrange a reviewed handoff on the authoritative host.

## Try the handoff without writing JSON

After setup, run these commands from the checkout. This uses a fresh
fictional record and a temporary owner-only database. No real material
or credentials are needed. The check opens the database read-only.

```sh
umask 077
demo=$(mktemp -d)
.reader/bin/python -m lazy_news.intake "$demo/demo.sqlite3" init
.reader/bin/python -m lazy_news.handoff --example > "$demo/example.json"
.reader/bin/python -m lazy_news.handoff "$demo/demo.sqlite3" check "$demo/example.json"
```

Expect UNAPPROVED and no database changes. To see a separately approved
fictional PNG, run `sh reader.sh`. This uses only built-in fiction in a
different disposable database. The image expires after five minutes.
Stop with Ctrl+C. Never use the example as a real review.

## Source integrity launch gate

Apply before staging and again to the selected edition before sign-off.
The responsible editor must be able to justify each decision from the
originals. If any check fails, hold the card and rebuild the selection.
If already selected, withdraw the affected revision immediately. Correct
through a new review and sign-off. Never restore a superseded edition.

1. **Scope and attribution.** Only low-risk items qualify. Identify who
   benefits from the claim. A government, military, party, company or other
   interested source can establish its own documented action or statement.
   Name it in the sentence. An announcement proves neither implementation
   nor impact. Hold contested, politically sensitive and other high-risk
   claims even with several links. Do not repeat unverified allegations
   for balance. Expanding scope requires implemented, independently reviewed
   safeguards.
2. **Trace each claim.** Follow the evidence locator to the underlying
   record. Check issuer, dates, corrections, status and direct knowledge.
   Count origins, not domains. A shared wire, syndicated copy, one release,
   one witness or circular citations give at most one origin. Two parties'
   documents can establish procedural steps without independent reporting.
   Hold anything requiring independent corroboration under current scope.
   Missing, stale, conflicting or unevaluable evidence always blocks use.
3. **Compare both languages.** Read each sentence against the original
   and against its translation. Preserve the speaker, attribution, tense,
   uncertainty, negation, quantities and material limits. If the short
   format loses a qualification, omit the item.
4. **Check the visual separately.** Verify original item page, creator,
   capture date, depicted event and location, credit, license and allowed
   processing. Keep provenance in private review materials. Unknown capture
   date, archive material or unrelated imagery rules out an event photo.
   Omit the asset and verify the labeled illustration in both languages.

The software checks supported fields, dates, some bilingual anchors and
asset bindings. It cannot establish truth, independence, translation
fidelity, image context or actual human review. A passing preflight or
recorded UID cannot settle these questions.

### Fictional review exercises

Before launch, have the editor apply the gate to these cases. A different
decision requires resolving the discrepancy before signing. These are
manual regression cases, separate from automated fixture tests.

| Input | Required decision |
| --- | --- |
| Two sites repeat one Liro Transit release claiming shorter trips. | Hold the impact claim. Both point to one interested origin. |
| EN says Liro Transit expects a bridge to open. RU says the bridge opened. | Hold both versions until attribution and uncertainty agree with the evidence. |
| A licensed photograph of another bridge from last year accompanies the announcement. | Remove the photograph. Check the labeled fallback. |
| Liro Transit published a routine timetable. Both versions explicitly credit the agency and describe only publication. | Eligible for remaining checks if the dated original confirms publication. No inference about service. |

Reference principles come from [Reuters Standards and Values](https://reutersagency.com/about/standards-values/)
and [BBC Accuracy, section 3](https://downloads.bbc.co.uk/guidelines/editorialguidelines/pdfs/Section_03_Accuracy.pdf).
The low-risk scope and hold decisions are Lazy News policy.

## Review an operator-prepared file on this machine

For an agreed session the preparer supplies one private unsigned intake
file per event. Slava need not edit JSON. Use the existing daily intake
schema, omit `reviewed`, set `rights`, `exceptions`, story `review` and
each document `decision` to `pending` where applicable. Preserve the
original capture instant, publication date, evidence and actual AI
disclosure. The input, finalized declarations and stored JSON must each fit 4096
UTF-8 bytes including whitespace. Run check before review. If the finalized
or stored form is too large, ask the preparer to shorten nonessential wording.
Removing input whitespace alone cannot shrink the stored form.
The text packet below is only a reading aid. Neither it nor a signed
database is an import file.

Use one trusted host and account throughout. Initialize only for the
first session. Never replace history to resolve a conflict.

```sh
umask 077
dir="$HOME/.local/share/lazy-news"
mkdir -p "$dir"
db="$dir/pilot.sqlite3"
draft="$dir/event.json"
.reader/bin/python -m lazy_news.intake "$db" init
.reader/bin/python -m lazy_news.handoff "$db" check "$draft"
```

Use an owner-only directory (0700) and a regular owner-only draft (0600).
Before individual review, check the complete set of 1–8 unsigned drafts
in reading order against a single read-only history snapshot.

```sh
.reader/bin/python -m lazy_news.handoff "$db" check-edition "$draft" "$dir/second.json"
```

The first failing position identifies the draft to check against earlier
cards. Fix the input and repeat the whole command. It checks current UTC
eligibility, payload limits, revision history, evidence reuse, duplicate
claims and bilingual structure. A photo reference still needs separate
file, credit and rights review. Otherwise plan for a labeled fallback.
No media bytes are inspected here. Success applies only to this snapshot.
It confers no approval or readiness and cannot replace per-item checks.

Review every field against the originals, including EN/RU equivalence,
uncertainty, rights, publication and capture chronology, risk and conflicts.
Return any problem to the preparer. Run the following command to stage a reviewed record.

```sh
.reader/bin/python -m lazy_news.handoff "$db" stage "$draft"
```

Read the displayed record again. Type the requested confirmation only
after genuine review. No piped acceptance. The command stamps local review
time, validates again and stages the displayed bytes with local declarations.
A correction hides the previous edition. It cannot approve or select.
Record the returned revision number. Repeat per event.

Only after a separate editorial decision use these commands with the actual
revision and current edition numbers. This example assumes revision 1 and
no prior selection. For a real PNG, an editor must separately review and
approve the matching local asset using the [image protocol](ENGINEERING.md#optional-local-images)
before selection. Otherwise leave the fallback. Never import a signed
database. Native JPEG approval still requires the Linux editor.

```sh
.reader/bin/python -m lazy_news.intake "$db" approve 1
.reader/bin/python -m lazy_news.intake "$db" select 0 1
```

Continue with **Real edition** below, replacing `.venv/bin/python` with
`.reader/bin/python` for the portable path. Preview, fingerprint, explicit
local human sign-off and preflight remain mandatory. Before sign-off
`sh reader.sh pilot "$db"` should refuse startup. Run it again after
preflight to open the reader. This workflow does not authenticate the
person at the terminal. A Mac operator must have a valid local edition.

## Full Linux editor build and rehearsal

From the reviewed checkout on CPython 3.12.16, SQLite 3.38+ with JSON,
glibc and libseccomp.so.2, use a fresh environment.

```sh
umask 077
python3.12 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements.txt -r requirements-jpeg.txt
.venv/bin/python -m pip check
.venv/bin/python -m lazy_news.prerequisites --jpeg
.venv/bin/python -m unittest -v
.venv/bin/python -m tools.rehearse
```

Open http://127.0.0.1:8080/ and stop with Ctrl+C. This disposable
walkthrough uses a single fictional card. The server alone requires only
requirements.txt. Keep optional Playwright and Chromium in a separate
test environment with both requirement files and run `python -m tools.mobile_pilot`.
The default smoke uses PNG. Set TEST_JPEG=1 on the Linux editor for JPEG.
It exercises the CLI in rehearsal mode, touches both languages at 375 × 812,
checks links and image association, injects hostile values and tests expiry
and revocation. Its screenshot contains only fiction.

The supported wheel hashes target CPython 3.12 Linux x86-64. Native macOS
and ARM conversion are unsupported. An amd64 Linux VM with its own browser
is a possible alternative. Container emulation, nested seccomp and Docker
Desktop are untested. A container's loopback is isolated. Do not publish
ports, relax sandbox rules or change the bind address to work around this.

## Private draft review before any staging

Use a private directory outside the checkout. The formatter accepts a
UTF-8 JSON list (1–8 notes, 32 KiB total) and writes a new owner-only
text file. Keep notes outside Git. Run this in the checkout.

```sh
umask 077
review="$HOME/.local/share/lazy-news-review"
mkdir -p "$review"
.reader/bin/python -m lazy_news.packet "$review/draft.txt" < "$review/notes.json"
```

See the fictional note in [the packet tests](../tests/test_packet.py). Every note has provider, item,
published (ISO date), locator and qualifier. Statistics add period and
value. Stories add author, shared fact, en, ru and visual (proposed credit,
capture date or fallback). Trade adds references with kind, url, date and
locator for each document. Only today and yesterday UTC qualify.
The last line hashes the preceding UTF-8 bytes including the final newline.
This checksum is for comparing drafts only. Discard by the stated cutoff.
No approval, live records, secrets or image bytes belong in a draft.

Check both languages against originals, all material qualifiers, chronology,
distinct evidence, rights and actual visual credit. If corrections are needed,
regenerate under a new filename and repeat review. A supporting statistical
release must exist by capture day. Review the actual time within that day.
Only after genuine human checks prepare separate [intake records](ENGINEERING.md#daily-editorial-stories)
on the editor host. Never pass the packet hash to sign-off. Compare the
selected preview and approved visual with the reviewed packet before signing.

## Real edition

Keep the owner-only directory (0700) and database (0600) outside Git.
Use [manual intake](ENGINEERING.md#daily-editorial-stories) to check, stage,
approve, attach licensed media if applicable and select a current edition.
Use the existing database. Never create a replacement to bypass history.

```sh
db="$HOME/.local/share/lazy-news/pilot.sqlite3"
.venv/bin/python -m lazy_news.intake "$db" preview
.venv/bin/python -m lazy_news.operations "$db" candidate
```

Repeat the [source integrity launch gate](#source-integrity-launch-gate) on every selected card.
Stop edits during review. A named responsible editor must actually check
the selected revision IDs, evidence and original dates, caveats, both
languages, duplication, source and image rights, credits, pending
takedowns and expiry. Review locally, without screen sharing or capturing
private notes. Compare the candidate fingerprint before and after review.
Only after completing review enter that exact fingerprint below.

```sh
read -r fingerprint
.venv/bin/python -m lazy_news.operations "$db" sign-off "$fingerprint" --human-reviewed
.venv/bin/python -m lazy_news.operations "$db" preflight
.venv/bin/python -m lazy_news.app --pilot-db "$db"
```

Stop on any failure. The CLI records a local UID, timestamp and content
fingerprint. This is an operator attestation. It cannot authenticate a
person, prove truth or detect a dishonest owner. Never sign a simulation.
Reselection or new media requires new sign-off. The current edition must
pass all checks at startup. GET /healthz reports liveness. GET /readyz
rechecks availability. Both return empty bodies (200 or 503). Full SQLite
integrity and PNG checks run at preflight. Reads recheck selection,
approvals, current UTC day, digest and sign-off. An expired or revoked
photo falls back to an illustration. Withdraw the story too if required.
Browser refresh can lag by seconds or longer on suspended devices.

Four workers, 32 connections, backlog 32, 15-second idle timeout, 8 KiB
headers and 1 KiB request bodies limit local load. CLI server logging is
suppressed apart from startup address and generic errors. Use status codes
and local preflight for diagnosis. Keep identifiers, URLs, content, secrets
and visitor details out of incident notes.

## Recovery and incidents

Stop the server before maintenance. Use fresh destinations on protected,
encrypted storage. Keep a trusted checksum separately.

```sh
.venv/bin/python -m lazy_news.operations "$db" backup "$db.archive"
sha256sum "$db.archive"
# Compare with the separately recorded checksum before recovery.
.venv/bin/python -m lazy_news.operations "$db.archive" restore "$db.restore"
```

SQLite copies a consistent snapshot. Both outputs have separate quarantine
identities and no release sign-offs. Neither can start a pilot, even renamed.
Restore is for isolated inspection only. No promotion command exists.
Do not reset database identities. Reconcile every revision, original date,
revocation, rights expiry and correction against the latest trusted operator
history. Re-enter cleared material through normal intake on the authoritative
database and obtain fresh approval. If that history is lost, stay offline
pending a separately reviewed reconstruction. Remove expired copies per
the owner's retention policy.

On a bad story withdraw it immediately. For rights loss revoke the relevant
record or asset. Stop serving, close tabs and verify refusal. Previously
delivered copies cannot be recalled. Preserve minimal audit evidence.
Roll back code only to a reviewed compatible build with these gates,
reinstall pinned dependencies, rerun tests and preflight. Never revert
live data or substitute a demo. If compromise is suspected isolate the
machine and require independent security review before restart.

Before each session review [Waitress advisories](https://github.com/Pylons/waitress/security/advisories),
[decoder dependencies](ENGINEERING.md#offline-jpeg-approval), runtime and OS
patches, staged files and secrets. Hash checks and pip check do not audit
vulnerabilities. Further hosting requires separate approval, host and
jurisdiction decisions, authentication, TLS, secret storage, retention,
monitoring and incident ownership. No public or remote runtime was tested.

## Observer checklist

- Ask for preferred language. Do not collect names, contact details,
  identifiers, recordings or analytics.
- Offer one minute to catch up. Note completion and friction in aggregate.
- Without prompting, ask for the gist and one material qualification.
- Ask the reader to find the original, distinguish imagery from illustration
  and explain what they trust or doubt.
- Offer a second fresh edition and observe voluntary return in aggregate.
  First-party coverage is limited. Broaden the mix before drawing conclusions
  about a daily habit. A fictional walkthrough cannot test that habit.


## Invitation-only service (unimplemented design)

After separate approval, put a TLS gateway on a dedicated private host.
Use an invite allowlist with an OIDC provider, MFA, short revocable sessions
and Secure HttpOnly SameSite cookies. Authenticate every request, including
images. Deny by default, strip forwarded headers, enforce origin, exact
paths, rate and size limits and no caching. Forward only reader GET routes
to a loopback service with a fixed upstream Host. Keep probes internal.
Run under a dedicated account with read-only access and no egress.
Keep editing, backups and keys on a separate operator machine. Before
hosting, design and audit signed snapshot transfer, clock checks, rollback
protection and fast revocation. The local UID check alone cannot secure
cross-host publishing. Block release until those controls, privacy policy,
incident ownership, domain and identity provider are approved and tested.
