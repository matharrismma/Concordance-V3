# Concordance

**Receipts for numbers.** Send a number with its inputs; code the model didn't write recomputes it; you
get a verdict, the worked trail, and a content-addressed seal anyone can re-derive.

For AI agents (MCP server, HTTP API, Python package) and for the people who have to sign under what
those agents produce.

```bash
pip install "concordance-core[math,scribe,time] @ git+https://github.com/matharrismma/Concordance-V3"
python -m concordance_core serve                 # http://127.0.0.1:8000  (MCP at /mcp)
```

Install it from here: it is not on PyPI yet, and the package named `concordance` there is someone else's. The core is the standard
library alone; the extras bring sympy, numpy and tzdata. Python 3.10 or later.

## One call

```bash
curl -s localhost:8000/verify -d '{"steps":[{"id":"m","domain":"real_estate","spec":{"RE_VERIFY":{
  "loan_principal":12000000,"annual_rate":0.045,"loan_term_months":240,"claimed_monthly_payment":75917.93}}}]}'
```

```json
{"verdict": "HOLDS",
 "trail": [{"id": "m", "domain": "real_estate", "status": "CONFIRMED",
            "detail": "real_estate.monthly_mortgage: monthly_payment = 75,917.93 $/mo; claim inside [75,842.01, 75,993.84]"}],
 "seal": {"content_hash": "aa60b71f0845…", "cite_url": "/s/aa60b71f0845…", "ledgered": true}}
```

`GET /s/<hash>` returns the sealed record; SHA-256 of its canonical JSON reproduces the hash.
`GET /s/<hash>?html=1` is the same record as a page a board member can read.

## MCP

```json
{"mcpServers": {"concordance": {"command": "python", "args": ["-m", "concordance_core", "mcp"]}}}
```

Eight tools: `verify` · `discern` · `find_verifier` · `seal_fetch` · `audit` · `scribe` · `capabilities` ·
`ledger_verify`. Start with `find_verifier("monthly mortgage payment")` — it returns the domain and the
**JSON schema of its packet** — then `verify(steps=[…])`. A misnamed field returns `SCHEMA_ERROR` naming
the field and its nearest valid name, never a silent "not applicable". The reply also names the shared law
each check computes by, the unit each field reads and each output hands on, and under `by_law` every check
in any domain that computes by the same law: `find_verifier("log scale")` lists them across domains.

## Read the verdict exactly

This is not a truth engine. Where a value can be computed it is computed, and the claim must fall inside a
**band** around it — `[actual − tol, actual + tol]`, with the tolerance the verifier sets and a caller may only
tighten. Everything that cannot be computed is **narrowed**, not proven: the engine attempts refutations and
reports which the claim survived, which produced a counterexample, and which could not be attempted. A
counterexample is the strongest thing a receipt can hold; a survival is only the absence of one. Every
response carries `read` (one sentence saying what the verdict is *not*) and `refutations`
(`attempted / survived / counterexamples / not_applicable`, with every band); both are sealed into the record.

A HOLDS is not binary: every band carries `used`, the share of its tolerance the claim spent, and
`trace.budget` names the tightest step of a chain. It also carries `trust`, the discount the benchmark's counts put
on a survival (95% upper bound on a false pass: 0.16%). `docs/READING_A_VERDICT.md` covers both, with rounding at
the edge of a band, the time a reply is stamped with, and how plain text is read.

| verdict | meaning |
|---|---|
| `HOLDS` | survived every attempted refutation — shown **not false** by these checks, silent on anything they did not test |
| `BROKEN` | a counterexample: the recomputed value, the band, and how far outside it the claim fell — the only verdict that is a finding about the claim |
| `PARTIAL` | what was checked held, and something was **not** checked. For a plain claim `coverage.unchecked_text` names the text left. For a worked chain `partial_at` names the step and its `coverage` the lines or steps left; that verdict is sealed as held (`QUARANTINE`), not passed, and is not ledgered |
| `INCOMPLETE` | no verifier applied, or the packet makes a claim no check read (the reason names it); says nothing about truth |
| `SCHEMA_ERROR` | the packet does not match the domain's schema; `problems[].field` says what to fix |
| `SYSTEM_ERROR` | our verifier failed; never relay this as a refutation |

Plain-language claims (`verify {claim: "…"}`) are checked only where an extractor recognises a tight span;
compound sentences report the unchecked clause. Prefer packets.

Pasted prose (`audit`) gets a coverage report: every sentence and clause is checked, declined, flagged or listed as
not read, verbatim. A flag names what arithmetic cannot settle and why, and never calls it wrong: a superlative, an
unnamed or a named source, a citation, a date or a count no source here records, a time or acronym the text never
fixes (CANNOT_CHECK), a hedge or an opinion (UNCHECKABLE). Measured on 120 labelled paragraphs with 0 false BROKEN
(`tools/language_eval.py`, `MEASURED.md` measurement 17).

## What it checks, and what it does not

`capabilities` reports the live counts (today: 79 verifier modules, 433 named checks — finance, public
finance, physics, chemistry, statistics, units, medicine arithmetic, number theory, …). The benchmark
(`python tools/benchmark.py`) is 1,916 labelled cases across every domain, **0 false positives and 0 false
negatives**, re-run on every push (`docs/BENCHMARK.md`); `tools/mutate.py` measures whether the gate is
load-bearing (current score is in `MEASURED.md` — it is not 100%, and the number is published rather than hidden).

A plain claim (`{"claim": "12 * 300 * 7 = 420 * 60"}`) is read by a small grammar: an arithmetic
expression on each side of the verb, each side read whole and both sent to the one equality check. Where a side
goes on with something the grammar does not read (a power, a percent, a letter, a product written without a
sign), nothing is taken and the claim gets no verdict; it is never judged on the piece that was read. Send
those as a packet (`"mode": "equality"`, with `expr_a` and `expr_b`).

## Documents — receipts that stand on receipts

A document is a derivation whose steps may **bind** their inputs to other steps' outputs, wherever those steps
are listed, sealed as one root over every step's packet hash, status and dependencies (plus any parent seals — an
earlier version, a scribe pass):

```bash
curl -s localhost:8000/verify -d '{"document":{"title":"memo","steps":[
  {"id":"par","domain":"public_finance","spec":{"PUBFIN_VERIFY":{"net_proceeds":12000000,"issuance_cost_pct":0.02,"round_up_to":5000,"claimed_par":12245000}}},
  {"id":"debt","domain":"public_finance","spec":{"PUBFIN_VERIFY":{"par":0,"annual_rate":0.045,"term_months":240,"interest_only_months":24,"claimed_monthly_pi":82815.95}},
   "bind":{"PUBFIN_VERIFY.par":"par.actual_par"}}]}}'
```

Change the gross-up and the par step breaks; the steps that rested on it refuse to run rather than report a
stale HOLDS; the root changes. `GET /s/<root>?html=1` shows the tree and re-checks the whole chain from
edited inputs. One hash covers the memo — the chain, not the number.

A bound number keeps its unit: wire kWh into a field that reads Wh and the step gets no verdict, the reply asks
which was meant. A step that lacks a fact gets no verdict either; the reply's `asks` names the fact, the step and an
example to send. `docs/READING_A_VERDICT.md` has the rules for both, and for binding an expression.

## Context is stripped, checked, and put back

Every entry point runs the same loop. **In:** personal details in free text (claim text, step labels, document title
and prose, a scribe spec) become stable placeholders — one map per request, so the same email is the same token
everywhere; numbers are never touched, they are what gets checked. **Check:** the verifier and the seal see only
the stripped form; the record in the CAS and the public log never hold the original. **Out:** the response is
walked and the originals put back by lookup — never regenerated — everywhere except the sealed parts, and
`context` says exactly what travelled, how many placeholders were held, and where they were reapplied.
The scribe's writers only ever see the skeleton; `drafts_revealed` is the user's copy.

## Receipts anyone can check, and an operator can sign

With an issuer key configured (`python -m concordance_core keygen`), every record served at `/s/<hash>` carries,
beside it and never inside the hashed bytes, a **COSE_Sign1 statement** (Ed25519) over the record and — with
`CONCORDANCE_PUBLISH=1` — a **Rekor transparency-log entry** holding that statement, the signature and the
public key, with its Merkle inclusion proof. A stranger checks all of it with one file and two pip packages:

```bash
curl -s https://narrowhighway.org/s/<hash> > receipt.json
python3 docs/verify_receipt.py receipt.json
# HASH ok · SIGNATURE ok · LOG ok (rekor index …) · INCLUSION ok (root reproduced)
```

`verify_receipt.py` imports nothing from this repo: it re-hashes the record, verifies the signature itself,
fetches the log entry, and recomputes the log's root hash from the inclusion proof (RFC 6962). Tamper with
one digit and HASH fails; swap the key and SIGNATURE fails. Without an issuer key the receipt says
"self-attested" and still re-hashes. Format: `docs/RECEIPT_SPEC.md`.

## scribe — many writers, one datum

```python
from concordance_core import scribe
report = scribe.score_pass(drafts, packets)      # drafts: [{writer, claims:[{id, value}]}]
report["spectrum"]["top_axis"]                   # which claims the writers disagree on
report["broken"]                                 # which claims the ENGINE broke, per writer
report["status"]                                 # CONVERGED | OPEN | UNDERDETERMINED (never averaged)
report["no_packet"]                              # claims with no recompute: they keep the pass OPEN
```

Measured 2026-10-20: five LLM writers agreed to 5–6 significant figures on a bond memo; the recompute still
caught 3 wrong claims consensus could not see. Disagreement locates where to look; the verifier decides.

The pass report is **elimination**: for each claim, `narrow_way` gives the band the recompute names, the stated
values it eliminated and by how far, the survivors, and their `[min, max]` bracket cut to the band. Minimum and
maximum make the optimum easy to find; the engine never averages. Where no packet exists the claim is reported
`un-narrowed` with the bracket of what was stated, labelled unverified. Each writer's feedback names its
counterexample — the band and the distance — never another writer's value.

## Extend

Register a verifier pack without forking: `pyproject.toml` → `[project.entry-points."concordance.verifiers"]
mydomain = "mypkg.mydomain"` exposing `run(packet) -> list[VerifierResult]`. Schemas are generated from
your code (`tools/schema_gen.py --check`); the benchmark requires a labelled true/false pair per domain
(`data/domain_goldens.json`, `tools/benchmark.py --check`).

Hand over a library. How a word sounds, where it came from and what Strong's lexicon says of a number are looked up, not
computed, and the core ships no such text: those checks decline until a host gives them one.

```python
from concordance_core import library
library.use(mine)      # an object with pronunciations(word), etymologies(word) and strongs(number)
```

`src/concordance_core/library.py` says what each returns. With one in use those claims get verdicts, each naming the
source, and nothing is memoised, since the library is in neither the packet nor the code.

## Gates (CI runs all of them)

```
pip install -e ".[math,scribe,signing,time,dev]"
python tools/check.py      # every gate, in CI's order: suite, benchmark, schemas, vocabulary, unreached checks, closure, lint
```

MIT.
