# The Seal, Specified — canonical form, replay, standing (2026-08-04)

Task #127 (assessment F-12). This is the NORMATIVE description of how a Narrow Highway seal is
minted and how anyone re-checks one without trusting us. The reference implementation is
`src/concordance_core/validate.py` (`canonical_json_bytes`, `content_hash`); the independent verifier
is `tools/verify_seal.py` (~60 lines, stdlib only, no concordance imports).

## Canonical form
1. Take the record as a JSON object.
2. **Exclude** the self-referential fields `content_hash` and `permanent_ref` (a hash cannot
   contain itself).
3. Serialize: JSON, **sorted keys**, separators `(",", ":")` (no whitespace),
   `ensure_ascii=False` — Greek and Hebrew stay human-readable in stored seals AND hash
   identically everywhere. Encode UTF-8.
4. **SHA-256** over those bytes; lowercase hex. That is the `content_hash`.

Two things a checker in another language must match. **Numbers** are written as Python writes them: the shortest decimal
that reads back to the same double, so `1.0` keeps its `.0`, and an exponent is used at 1e16 and up and below 1e-4
(`1e-05`, `1e+16`). JavaScript's `JSON.stringify` writes `1`, `0.00001` and `10000000000000000` for those and gets another
hash. This is not RFC 8785 (JCS), which writes numbers JavaScript's way and orders keys by UTF-16 unit; here keys are
ordered by code point. **Strings** escape `"`, `\` and the controls below U+0020 (`\b \f \n \r \t`, the rest `\u00xx`), and
nothing else; a lone surrogate is encoded as its own three bytes.

One canonical form for the whole floor: CAS records, the ledger, badges, and receipts all pass
through `cas.store()`, the one place a seal is born.

## What a seal binds
The record of a check holds the verdict (`overall`, `gate_results`) and, for each step, its name, status, the sentence the
check wrote (`detail`), its domain, what it rests on (`uses`) and the caller's own words for it when there were any
(`claim`). The hash binds ALL of it: alter one character and the hash moves, and `verify_seal.py` reports
TAMPERED-OR-WRONG with both hashes shown.

The numbers that were checked are not in the record: `data.spec_hash` is the SHA-256 of the packet's canonical JSON, and the
packet itself is filed beside the seal (`cas/specs/<spec_hash>.json`), where the receipt page reads it.

**Nothing personal.** The claim text is redacted on its way into a record. A packet whose step id, `uses` entry or field
name holds anything the redactor knows (an email address, a US SSN, a card number, an IP address, a URL), or whose string
values hold an email address or a US SSN, is checked and not sealed: the reply carries the verdict, `seal: null` and a
`seal_error` naming where (never the value), and neither the packet nor a record is stored (`receipts.personal_data`).

Two more things the record does not hold. **No time:** when it was sealed is in the ledger entry that points to it, so the
same check gives the same hash on any day. **No engine version:** a later release that words a `detail` differently gives
the same claim another hash, and both records stand.

**Which checker gave it is filed beside the seal**, not in it (since 2026-12-13): `cas/traces/<seal hash>/<trace hash>.json`
names the engine version, the checker's commit (read from the install's address or the checkout's HEAD, or "not known")
and, for each domain on the trail, the verifier fingerprint and the sha256 of every file it hashes. The seal's hash does
not cover it, so the same record under a changed checker keeps its address and gains a second trace beside the first.
`tools/trace.py seal HASH` reads each trace against today's bytes. A verdict given while a host's library was in use says
it is not traced to bytes; the printed source behind a table is named by label, not by hash, and no trace reaches it.

## Replay
`GET https://narrowhighway.org/seal?hash=<content_hash>` returns the record as JSON; re-run the four steps above
and compare, or `python tools/verify_seal.py record.json`. (`/s/<content_hash>` is the address to cite: the same JSON,
and a page a person can read with `?html=1`.) Beside the record there may be an `attestation`: who signed it, never part of the hash. Three outcomes, never two:
MATCHES / TAMPERED-OR-WRONG / NO_CLAIM (nothing to verify against is not a pass).

## Standing
Seals are append-only (CAS is idempotent; the ledger chains records, so an entry altered or taken from the middle
shows). What a chain alone cannot show is that its newest entries were removed: `ledger/verify` reports `head` and `total`
for anyone to note and compare later. A superseded or retracted
finding is recorded by a LATER record — the old seal still verifies over its own bytes; standing
is a ledger question, not a hash question. Ask `witnesses`/`attest_record` for who has borne
signature over a record since.

## Algorithm agility
Current and only algorithm: SHA-256. A future algorithm change adds a version field to new
records; existing seals keep verifying under the rules above — a seal's rules are frozen at mint.
