# Concordance

**Receipts for numbers.** Send a number with its inputs; code the model didn't write recomputes it; you
get a verdict, the worked trail, and a content-addressed seal anyone can re-derive.

For AI agents (MCP server, HTTP API, Python package) and for the people who have to sign under what
those agents produce.

```bash
pip install "concordance[math,scribe,time]" # stdlib core; sympy/numpy/tzdata are optional extras
python -m concordance serve                 # http://127.0.0.1:8000  (MCP at /mcp)
```

## One call

```bash
curl -s localhost:8000/verify -d '{"steps":[{"id":"m","domain":"real_estate","spec":{"RE_VERIFY":{
  "loan_principal":12000000,"annual_rate":0.045,"loan_term_months":240,"claimed_monthly_payment":75917.93}}}]}'
```

```json
{"verdict": "HOLDS",
 "trail": [{"id": "m", "domain": "real_estate", "status": "CONFIRMED",
            "detail": "real_estate.monthly_mortgage: M = $75917.93/mo (matches claim)"}],
 "seal": {"content_hash": "1decac18e01c…", "cite_url": "/s/1decac18e01c…", "ledgered": true}}
```

`GET /s/<hash>` returns the sealed record; SHA-256 of its canonical JSON reproduces the hash.
`GET /s/<hash>?html=1` is the same record as a page a board member can read.

## MCP

```json
{"mcpServers": {"concordance": {"command": "python", "args": ["-m", "concordance", "mcp"]}}}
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

A HOLDS also carries `trust`: the Bayesian discount on a survival, from the recorded benchmark counts —
Beta(1+FP, 1+n−FP) on the false-pass rate (today: 1,796 cases, 0 FP → mean 0.06%, 95% upper 0.17%). A
survival updates belief; a counterexample sets it to zero; `trust` is the prior on survival itself, from
counts rather than confidence.

A reply that gives a judgement (`verify`, `audit`, `scribe`, `ledger_verify`) says when it was given:
`judged_at: {"utc": "2026-12-04T19:07:31Z", "epoch": 1796411251, "clock": "host"}`. The instant is read from the
one clock the whole core reads (`concordance/clock.py`), which is the host's own; nothing outside the host
checks it, and `clock` says so. It is put on after the verdict and any seal are finished, so it is in the reply
and in no sealed record, and no check reads the clock. The engine asks no network for the time.

HOLDS is not binary either. Every band carries `used` — the share of its tolerance the claim spent — and the
derivation returns a `trace`: the chain shot like an OTDR, one event per step with its depth, its loss, and
whether it reflected (a counterexample) or went dark. `trace.budget` names the tightest step; a chain that
clears at 98% of its allowance is one you redo before you build on it.

No band is narrower than the arithmetic that draws it. A value stated in words earns half a unit in its last
stated place, and every check recomputes in doubles (about 16 figures), so a true value written to 15 or more
figures, or one sitting exactly at the edge of its window, could fall outside by the engine's own rounding. Such a
claim is held, and the band says by what: `band.rounding` is the allowance (eight parts in 2^52 of the value,
unless the check declares its own) and the detail says the claim was not checked more closely. A check whose own
value is looser than a double judges its verdict once more against a more exact one, whichever way the first went,
and records which (`recomputed_as`, `unrounded_sum`). Mathematics asks its exact forms at sixty digits
(`settled_exactly`), and their answer stands in place of the doubles' both ways: a true value the doubles lost is
confirmed, and a false one they confirmed is refuted. "0.1 + 0.2 = 0.30000000000000004" is BROKEN: the result
gives `exact_value` and `figures_right`, and no band, since nothing was measured in doubles. A verdict the two
agree on is recorded as it always was. A check whose value is a constant times a product of powers does the same:
a circle's area and circumference, a sphere's volume and surface, a cylinder's and a cube's volume, a rectangle's
area, kinetic energy, the rule of 72, an hourly wage from a salary and a conversion by factors are one law,
written once (`verifiers/product_law.py`). Each records it with its own constant and powers (`shared_law`), and
where a claim is stated in figures the exact forms are asked the question the doubles answered. A check that
works in doubles and nothing else cannot do this: there a false value inside the engine's own rounding still
holds, and says it was not checked more closely.

| verdict | meaning |
|---|---|
| `HOLDS` | survived every attempted refutation — shown **not false** by these checks, silent on anything they did not test |
| `BROKEN` | a counterexample: the recomputed value, the band, and how far outside it the claim fell — the only verdict that is a finding about the claim |
| `PARTIAL` | what was checked held, and something was **not** checked. For a plain claim `coverage.unchecked_text` names the text left. For a worked chain `partial_at` names the step and its `coverage` the lines or steps left; that verdict is sealed as held (`QUARANTINE`), not passed, and is not ledgered |
| `INCOMPLETE` | no verifier applied; says nothing about truth |
| `SCHEMA_ERROR` | the packet does not match the domain's schema; `problems[].field` says what to fix |
| `SYSTEM_ERROR` | our verifier failed; never relay this as a refutation |

Plain-language claims (`verify {claim: "…"}`) are checked only where an extractor recognises a tight span;
compound sentences report the unchecked clause. Prefer packets.

## What it checks, and what it does not

`capabilities` reports the live counts (today: 78 verifier modules, ~410 named checks — finance, public
finance, physics, chemistry, statistics, units, medicine arithmetic, number theory, …). The benchmark
(`python tools/benchmark.py`) is 216 labelled cases across every domain, **0 false positives**, re-run on
every push; `tools/mutate.py` measures whether the gate is load-bearing (current score is in `MEASURED.md`
— it is not 100%, and the number is published rather than hidden).

A plain claim (`{"claim": "12 * 300 * 7 = 420 * 60"}`) is read by a small grammar: an arithmetic
expression on each side of the verb, each side read whole and both sent to the one equality check. Where a side
goes on with something the grammar does not read (a power, a percent, a letter, a product written without a
sign), nothing is taken and the claim gets no verdict; it is never judged on the piece that was read. Send
those as a packet (`"mode": "equality"`, with `expr_a` and `expr_b`).

Bold marks do not hide a claim. A pair of `**` that wraps something on one line (`15% of 200 is **30**`,
`**Total:** 2 + 2 = 4`) is set aside before any claim of any kind is read, and the quote in the reply is the
text as you wrote it. A power sign is never taken for a mark (`2**3`, `2 ** 3`). Other marks are not set aside:
a value in `__`, `*`, `_`, backticks, `~~` or `<b>` gets no verdict.

It checks arithmetic and formula application. It does **not** judge whether a correct dose is safe, a
correct abatement is lawful, or a correct payment is affordable; those caveats ride in the receipt headline.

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

A step that reads its claim but lacks one fact gets no verdict: its trail entry names the fact (`need`) and the
limit the facts given still prove (`limit`). A step bound to that output is then checked against the limit, where
its check declares it takes one (`<input>_limit`; today the gain in `electrical.miller_input_capacitance`). It can
be refuted, it is never confirmed, and its entry names the step where the fact is missing (`guidance.awaits`), so
one answer there settles every step below it. The reply itself lists each such question once, at the step where
the fact is missing (`asks`: the step, the `need`, the question, an example to send), so a caller need not read
the trail. A document's reply and a plain claim's reply carry the same list.

A bound number keeps its unit. A check records the unit of the value it recomputed, and a field's name ends in the
unit it reads (`battery_wh`, `area_m2`; for `<x>_value`, the unit written beside it in `<x>_unit`). Where both are
units the engine knows and they differ, the number is not put in: kWh wired into a field that reads Wh is correct
arithmetic about the wrong quantity, and every step of it would confirm. The step gets no verdict; its entry names
both units (`unit_mismatch`), the reply asks which was meant, and where the factor table can check the conversion
it names the step that would (`route`). Nothing is converted for the caller and nothing is refuted. Where either
unit is not one the engine knows, nothing is said and the bind resolves as it always did.

A bound expression is the text that was confirmed. A confirmed equality hands on `expr_a` and `expr_b`, a derivative
`function` and `claimed_derivative`, an antiderivative `integrand` and `claimed_antiderivative`, each as the text
the step was given. The next step binds it (`"bind":{"MATH_VERIFY.function":"d1.claimed_derivative"}`) and need not
type it again, and what a caller typed in a bound field is not read. Nothing printed back from a value crosses a
bind. The step that takes the text reads each name in it by its own `variables`. An equality held only to a stated
precision hands on the numbers it compared and no expression.

## Context is stripped, checked, and put back

Every entry point runs the same loop. **In:** personal details in free text (claim text, step labels, document title
and prose, a scribe spec) become stable placeholders — one map per request, so the same email is the same token
everywhere; numbers are never touched, they are what gets checked. **Check:** the verifier and the seal see only
the stripped form; the record in the CAS and the public log never hold the original. **Out:** the response is
walked and the originals put back by lookup — never regenerated — everywhere except the sealed parts, and
`context` says exactly what travelled, how many placeholders were held, and where they were reapplied.
The scribe's writers only ever see the skeleton; `drafts_revealed` is the user's copy.

## Receipts anyone can check — signed and publicly logged

With an issuer key configured (`python -m concordance keygen`), every record served at `/s/<hash>` carries,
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
from concordance import scribe
report = scribe.score_pass(drafts, packets)      # drafts: [{writer, claims:[{id, value}]}]
report["spectrum"]["top_axis"]                   # which claims the writers disagree on
report["broken"]                                 # which claims the ENGINE broke, per writer
report["status"]                                 # CONVERGED | OPEN | UNDERDETERMINED (never averaged)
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

## Gates (CI runs all of them)

```
PYTHONPATH=src pytest -q                      # suite
PYTHONPATH=src python tools/benchmark.py      # 0 false positives, every domain
PYTHONPATH=src python tools/benchmark.py --check
PYTHONPATH=src python tools/schema_gen.py --check
PYTHONPATH=src python tools/vocab_gate.py
PYTHONPATH=src python tools/closure.py <entrypoints> --lazy   # must be ⊆ CORE_MODULES.txt
```

MIT. Receipts are self-signed in this release; publishing seals to a transparency log
(Sigstore/Rekor, SCITT) is the next milestone.
