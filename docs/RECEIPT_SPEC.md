# Receipt specification — `concordance-receipt/3.0`

This is the versioned, open format of a Concordance receipt. The version id travels in the receipt itself,
in the attestation's `spec` field, so a consumer knows which rules apply; it is bumped on any change to the
envelope or attestation shape, and the record's own `content_hash` is unaffected (SEAL_SPEC.md). A committed
golden receipt (`tests/fixtures/receipt_golden.json`) and its conformance test
(`tests/test_receipt_conformance.py`) pin this format — the reference verifier validates the golden and
rejects tampered copies; regenerate the golden with `tools/mint_golden_receipt.py`.

A receipt is what `seal_fetch` (MCP) and `GET /s/<hash>` (HTTP) return. It has two parts: the **record**,
whose SHA-256 is its address, and the **attestation** beside it, which says who vouches for the record and
where that vouching is publicly logged. The attestation is never inside the hashed bytes, so a record's hash
is the same whether or not anyone has signed it, and a reader with no key material can still re-hash.

```
{
  ...record fields...,                 # see SEAL_SPEC.md; kind = seal | document
  "content_hash": "<64 hex>",          # sha256(canonical(record minus content_hash))
  "attest": {                          # absent → self-attested (content-addressed only)
    "envelope": { "format": "COSE_Sign1", "spec": "concordance-receipt/3.1",
                  "cose_sign1_b64": "...", "content_hash": "...",
                  "kid": "ed25519:<16 hex>", "public_key": "<b64url raw Ed25519>" },
    "pq":       { "format": "pq-detached", "alg": "ML-DSA-65",     # the durable signature (§2d)
                  "signature": "<b64url ML-DSA over the same canonical record bytes>",
                  "content_hash": "...", "kid": "ml-dsa-65:<16 hex>",
                  "public_key": "<b64url raw ML-DSA-65 public key>" },
    "in_toto":  { "payloadType": "application/vnd.in-toto+json",   # the same verdict, DSSE-wrapped (§2b)
                  "payload": "<b64 of an in-toto Statement v1>",
                  "signatures": [ { "keyid": "ed25519:<16 hex>", "sig": "<b64 Ed25519 over PAE>" } ],
                  "public_key": "<b64url raw Ed25519>" },
    "log":      { "service": "rekor", "kind": "rekord", "url": "https://rekor.sigstore.dev",
                  "uuid": "...", "index": 3428399704, "integrated_time": 1792795463, "log_id": "...",
                  "digest": "<sha256 of the statement bytes>",
                  "inclusion_proof": { "logIndex": ..., "treeSize": ..., "rootHash": "...", "hashes": [...] },
                  "signed_entry_timestamp": "..." }
                # or { "service": "rekor", "pending": true, "error": "<why>" }
  }
}
```

## 1. Canonical form and hash

`canonical(obj)` = JSON with sorted keys, separators `,` and `:`, `ensure_ascii=False`, encoded UTF-8 with
`surrogatepass`. `content_hash = sha256(canonical(record − {content_hash, attest}))`. This is the whole claim
of a seal (SEAL_SPEC.md); everything below is about who stands behind it.

## 2. The statement — COSE_Sign1 (RFC 9052)

`cose_sign1_b64` is standard base64 of a CBOR tag-18 array `[protected, unprotected, payload, signature]`.

| part | content |
|---|---|
| protected (bstr-wrapped CBOR map) | `1: -8` (EdDSA) · `3: "application/concordance-record+json"` · `4: <kid bytes>` · `15: {1: iss (kid), 2: sub (content_hash), 6: iat}` — the CWT Claims header (RFC 9597), the SCITT claims · `-70001: {content_hash, kind, verdict}` — the richer claim set, under a private-use label |
| unprotected | `{}` |
| payload | `canonical(record − {content_hash})` — so `sha256(payload) == content_hash` |
| signature | Ed25519 over `Sig_structure = CBOR(["Signature1", protected, b"", payload])` |

Verification needs only the issuer public key: check the signature over the Sig_structure, then check
`sha256(payload)` equals both the header's `content_hash` and the receipt's. `kid` is
`"ed25519:" + sha256(raw public key)[:16]` — a label for key rotation, not a trust anchor; the public key
itself travels in the envelope and in the log entry. Pin the public key of an issuer you trust; `kid` tells
you which one to pin.

## 2a. Standards alignment

The envelope is a COSE_Sign1 (RFC 9052) Signed Statement in the SCITT shape
(`draft-ietf-scitt-architecture`, `draft-noa-scitt-ai-agent-receipt`), and it carries the registered CWT
Claims header (RFC 9597, COSE header label 15) with CWT claims (RFC 8392): `iss` (1) = the issuer `kid`,
`sub` (2) = the `content_hash` (the subject), `iat` (6) = issuance time. They live in the protected header
only, so they cannot be swapped, and `verify_receipt.py` rejects a statement whose `sub` is not the payload
hash. A SCITT-aware consumer reads these directly; the richer Concordance claim set (`content_hash`, `kind`,
`verdict`) rides beside them under the private-use label `-70001`. Mapping the Concordance detail to
namespaced CWT claims is the remaining interchange work (the AgentLedger mapping below is done). The
`spec` field names the version a given receipt was minted under.

## 2b. The in-toto form — Statement v1 in a DSSE envelope

The same verdict is also emitted as an in-toto Statement v1 (`https://in-toto.io/Statement/v1`) wrapped in a
DSSE envelope, carried at `attest.in_toto`, for in-toto / SLSA consumers. The Statement's `subject` is the
record (`digest.sha256 = content_hash`); its `predicateType` is this engine's
(`…/attestations/verdict/v1`); its `predicate` is `{verdict, kind, content_hash, spec}`. The DSSE signature
is Ed25519 over `PAE(payloadType, body)` with `payloadType = application/vnd.in-toto+json` — the type is
bound into the signed bytes (the CVE-2022-35929 lesson). Today it is signed with the issuer key; the
production path is keyless (Fulcio / OIDC) and logged to Rekor, with the same structure.

## 2c. The AgentLedger form — proof-of-behavior fields

For an [AgentLedger proof-of-behavior](https://datatracker.ietf.org/doc/html/draft-dembowski-agentledger-proof-of-behavior-00)
consumer, `seal_fetch` also carries `attest.agentledger` (`transparency.agentledger_pob`): the signed,
hash-chained, per-tool_call shape. It is a **view** of the same receipt, not a second attestation —
`payload_hash` is the verified input's `spec_hash`, `result_hash` is the record's `content_hash`,
`prev_hash` is the prior node in this engine's hash-chained ledger (`GENESIS` at the root), `verdict` and
`iat` come from the record and its ledger node, and the `signature` is the record's own COSE_Sign1 (Ed25519)
over `result_hash`, which verifies with `verify_receipt.py`/`verify_envelope` under the issuer key. Like
PoB itself, it records behaviour, not correctness: the verdict says only what was checked. A sealed record
that was never chained (a non-PASS verdict is sealed but not ledgered) reports `chained: false` and a null
`prev_hash`.

## 2d. The durable form — ML-DSA (FIPS 204, lattice / LWE)

A receipt is meant to prove something *permanently*, but Ed25519 rests on the elliptic-curve discrete
log — a problem a quantum computer breaks (the frontier of that attack is Regev's own 2023 factoring
result). An adversary can archive today's receipts and public keys and, once quantum arrives, recover
the private key and forge any of them, backdated. So the receipt carries a second, independent
signature whose hardness survives that: **ML-DSA-65** (FIPS 204), the NIST module-lattice standard,
descended from Regev's Learning-With-Errors. It is at `attest.pq`, signed over the **same** canonical
record bytes the Ed25519 statement covers (`canonical(record − {content_hash, attest})`), so it binds
the same `content_hash`; verification needs only the ML-DSA public key. We do not roll it — it is the
`cryptography` library's vetted FIPS 204 implementation.

Both signatures ride together on purpose (crypto-agility): Ed25519 for today's compact tooling and the
SCITT/Rekor path, ML-DSA for permanence. `verify_receipt.py` reports each on its own line; a receipt is
**durable** when the ML-DSA line passes. A receipt with only the Ed25519 statement is valid today but
says so plainly — not durable past a quantum adversary. The standards path is the RFC 9964 COSE encoding
of ML-DSA once its algorithm ids are pinned; until then the block is self-describing.

Why a lattice is the right floor to stand on: a lattice is a perfect, periodic symmetry. LWE hides a
secret by adding a small error that breaks that symmetry just enough to look like random noise — and
recovering the symmetry from the distorted samples is the worst-case-hard problem the signature rests
on. A forged receipt is exactly an attempt to recover that symmetry without the key; it cannot be done.
The receipt is the concrete, checkable form of that hardness.

## 3. The log entry — Rekor `rekord`

The statement bytes are registered on a Sigstore Rekor instance as a `rekord` (apiVersion 0.0.1):
`spec.data.content` = the statement bytes, `spec.signature` = `{format: "x509", content: <Ed25519 over the
statement bytes>, publicKey: {content: <PKIX PEM>}}`. Rekor verifies that signature before admitting the
entry, so an entry that exists is itself a check. `hashedrekord` is not used because Rekor admits Ed25519
there only in its pre-hashed (SHA-512) form.

A reader fetches `GET {url}/api/v1/log/entries/{uuid}` and checks: the body is a `rekord`; its data hash
equals `sha256(statement bytes)` (Rekor returns the hash, not the bytes, on read-back); its public key is the
issuer key; and the inclusion proof reproduces `rootHash` with RFC 6962 hashing (`leaf = sha256(0x00‖body)`,
`node = sha256(0x01‖left‖right)`). `integrated_time` is the earliest moment the record provably existed.

Duplicate publication returns the existing entry (HTTP 409 → same uuid). A failed publication is a
`pending` claim with the error; `tools/publish_seals.py` retries. Pending is a fact about the log, not about
the record.

## 4. Refutation semantics — what a verdict is not

The engine attempts refutations; it does not establish truth. Each `verifier_results[].data.refutations` is

```
{ "attempted": [check, ...], "survived": [check, ...],
  "counterexamples": [{check, what, claimed, recomputed, band: [low, high], off_by}, ...],
  "errored": [...], "not_applicable": [...],
  "bands": [{check, what, low, high, actual, claimed, tolerance, inside, off_by, unit}, ...] }
```

and `gate_results[0].details` carries `read` (one sentence) and the totals. A **band** is the interval every
true claim must lie in, `[actual − tol, actual + tol]`; `inside` is a survived refutation, `outside` a
counterexample. `not_applicable` names the checks this verifier owns that could not fire on this packet — the
honest edge of what was tested. A reader treats HOLDS as "no counterexample among the attempted checks" and
never as "true"; a counterexample is re-runnable from the sealed packet (`spec_hash`) and outranks any number
of survivals. Verifiers that have not yet adopted `band()` report status only; their `refutations` lists are
still correct, their `bands` empty.

A derivation whose every step held, one of them over less than it was given (a worked chain that left a line or
a step ungraded, or a text beside its steps unread), reads PARTIAL. Its record is held and not passed: `overall` is `QUARANTINE`, it is never
ledgered, and `gate_results[0].details` carries `verdict: PARTIAL` and `partial_at`, the first such step in
listed order. That step's `status` is `CONFIRMED` and its `detail` counts what was left. The packet a record's
`spec_hash` commits to holds the lines nobody read, so a pass would be a pass on them. `partial_at` is present
only in a record that has such a step, whatever its verdict, so every other record hashes as it did.

### 4a. Margin and the trace — the OTDR view

Every band carries `used = |off_by| / tolerance` (0 = dead centre, 1 = the edge, >1 = outside; a bound
reports headroom as value/limit folded onto its constrained side). A step's `refutations.margin` is its
tightest band. The derivation's `trace` is the chain shot like a fiber span: one event per step with
`distance` (depth in the `uses` graph), `event` (`pass` | `reflection` = counterexample | `dark` = could not
run), `used`, and for a reflection `off_by`. `trace.budget` is the worst event — the link budget — and its
`read` is sealed into `gate_results[0].details.budget`. Each event also carries its `stratum` — `pure`
(commits to a rulebook: mathematics, number theory, logic, …) or `applied` (commits to data and a band) — and
`stands_on`, every step beneath it transitively; the floor under each is its `spec_hash`, the commitment to
exactly these bytes. A reflection whose `stands_on` all passed gets a `fault_locus`: `data` for an applied step
(the math beneath it held; the input did not), `rule` for a pure one. A HOLDS at 98% of its allowance is a pass you would
redo before building on it; the trace is where you see that.

### 4a′. Energy

`trace.budget.energy = Σ min(used, 1)²` over scored events, plus one unit per unscored reflection: the chain's
total prediction error, in the predictive-coding sense — a pass at the edge of its allowance costs nearly as
much as a miss, which is why it gets redone. The scribe reports energy per claim and per pass, and its staged
loop is a valve: a pass whose energy rose for a claim is backflow — its bracket is not carried, the earlier
stage stands, `backflow_rejected` is recorded. Energy can only fall from stage to stage.

### 4b. The smallest bucket

A hash table is the floor's data structure, and the memo is built on it: a step is keyed by
`sha256({spec_hash, domain, engine version, verifier source fingerprint})`. A hit serves the verdict, detail,
data and refutations stored the first time — never a recompute — and the reply says so: the trail entry carries
`memo {hit, key, verified_at, engine, verifier}`, the trace event `bucket: hit | miss`, and the trace budget
`bucket_hits`. The sealed record does not say it. A verdict served from the bucket is the verdict that was worked
out, so it has the one record and the one hash, with the memo on or off. (Until 2026-12-04 the record of a hit
held `data.bucket {hit, verified_at, engine}`, every record's budget held `bucket_hits`, and the page showed a
"served from the bucket" line. A record sealed then keeps its hash and its page.) The key carries the
verifier's own source hash, so changed code can never serve a stale verdict; ERRORs (timeouts, malformed
input) are never memoised. `CONCORDANCE_MEMO=0` disables it. Everything above is buckets composed: a band is a
neighborhood of buckets, a chain is buckets linked by `uses`, a document is a bucket of chains.

### 4c. The shared law

Where a check computes its value through a law that several verifiers share, the sealed record says which:
`verifier_results[].data.shared_law` is `{form, law, base, k, reference}`. The logarithmic scale is the first,
`verifiers/log_scale.py`: `level = k * log_b(value / reference)`, the one law behind decibels, return loss,
exposure value, password strength in bits, half-lives, radiometric ages, the Nernst and Goldman potentials,
the Weber-Fechner law, the Clausius-Clapeyron step, Boltzmann entropy and the Magnus dew-point term, each with
its own `k`, `base` (10, 2 or "e") and `reference`. The product of powers is the second,
`verifiers/product_law.py`: `value = k * x1**p1 * x2**p2 * ...`, the one law behind a circle's area and
circumference, a sphere's volume and surface, a cylinder's and a cube's volume, a rectangle's area, kinetic
energy, the rule of 72, an hourly wage from a salary and a unit conversion by factors. There `shared_law` is
`{form, law, of}`, and `of` names each value the check computes by the law with its constant and the power of
each input: `{"area": {"k": "pi", "powers": {"circle_radius": 2}}, "circumference": {"k": "2*pi", "powers":
{"circle_radius": 1}}}`. Two seals that name the same `form` are the same law with
different constants. The field is absent when a check applies no shared law, so such a record is byte-for-byte
what it was before the field existed; a current verifier ignores it (a minor change under VERSIONING.md).

The law is read in both directions, and both are the one form. `law` is `level = k * log_b(value / reference)`
where the check reads a level off a quantity, and `value = reference * b^(level / k)` where it turns a level back
into the quantity: a distance from its distance modulus, a Richter amplitude ratio, an Elo odds ratio, a note's
frequency from its semitones above A4, the addresses in a subnet, what remains after half-lives or e-folds
(radioactive decay, Beer-Lambert absorption, an RC charge, logistic growth), the Boltzmann factor and the Magnus
saturation vapour pressure. So a radiocarbon age and the amount a half-life leaves name the same `form`, one each way.

Summed, `law` is `level = k * sum(p * log_b(p))`: the p-weighted sum of the levels of the p themselves, with `k` = -1
and `reference` 1. Each term is the information in an outcome of probability p, and the sum is its expectation:
Shannon entropy and the binary entropy in a channel's capacity (base 2), the Shannon diversity index (base e) and
the von Neumann entropy of a density matrix's eigenvalues (base 2).

### 4d. Certificates

Where a check can hand over a proof of its verdict that is cheap to re-check, the sealed record carries it:
`verifier_results[].data.certificate` is `{kind, claim, proof, schema: 1}` (`verifiers/certificate.py`). Three kinds:
`primality` (number_theory.primality, 2 <= n <= 10^12: a composite carries a factor; a prime carries a Pratt/Lucas
proof, a base and the prime factors of n - 1, each itself certified prime), `polynomial_root` (polynomial.root, when the
value is 0: integer coefficients and the rational root) and `linear_system` (linear_algebra.solve_check, when x solves
A x = b exactly in rationals). Inside a certificate an integer is a JSON integer and a rational is the text `p` or
`p/q`; nothing else reads, and a checker refuses what is past its bounds (n of 64 bits, 65 coefficients, 32 x 32,
600 digits) rather than working on it. `docs/verify_receipt.py` re-checks every certificate by arithmetic alone
(`CERT`), and with `--spec` the packet a step checked, re-hashed to the step's `spec_hash`, it requires the
certificate to state exactly those inputs (`BIND`), so a proof about one number cannot stand for a claim about
another; and a step whose status is `CONFIRMED` must claim what its certificate proves, the claim read as the verifier
reads a true/false (a JSON true or false, or the text true, false, yes or no), so a valid proof that 97 is prime cannot
stand under a claim that it is not. The field is absent where a check makes no certificate (a minor change under VERSIONING.md).

### 4e. The times, and whose clock

A reply that gives a judgement carries `judged_at {utc, epoch, clock}`: the instant the reply was given, as text
to the second in UTC, as that whole second, and whose clock it is (`"host"`). It is in the reply only. It is
added after the record is sealed, the record's hash covers no such field, and `seal_fetch` returns the record
without it. A reply that judges nothing (`discern`, `find_verifier`, `capabilities`) carries none.

The times that are in or beside a record, and who set each:

| time | where | set by |
|---|---|---|
| `judged_at` | the reply | the host's clock |
| `sealed_at` | the ledger link, beside the record | the host's clock |
| `iat` | the signed statement's protected header, beside the record | the host's clock |
| `memo.verified_at` | the reply's trail, on a memo hit (4b) | the host's clock, when the memo was filled |
| `integrated_time` | the log entry | the transparency log |

Every one the host sets is read in one place (`concordance_core/clock.py`). Only `integrated_time` is set by a party
outside the host. None of them is inside a record. A record holds no reading of the clock, so the same packet has
one hash whenever it is sealed, worked out or served from the memo. (A record sealed on a memo hit before
2026-12-04 holds `data.bucket.verified_at`; see 4b.)

## 5. Documents

A `kind: document` record is a root over steps (`spec_hash`, status, `uses`), a `derivation_seal` and
`parents`. Its attestation covers the root only; each `spec_hash`, the derivation seal and each parent is a
record of its own with its own attestation. Walk the tree by fetching each one and running the same checks.

A document's verdict is its steps' verdict, with one exception: steps that all hold under prose that says something
of its own (a sentence with a number or two content words once its `{step}` references are taken out) give PARTIAL.
The prose is kept beside the root (`text_hash`) and is never checked, so such a document contains verified
calculations and says nothing of its other claims; the reply names those sentences in `unchecked_text`.

## 6. Reference verifier

`docs/verify_receipt.py` (≈200 lines; imports nothing from this repo) runs the four checks and prints one
line per check plus the document tree. The hash check is pure Python standard library — a reader with no
dependencies installed can re-hash a record and confirm its `content_hash`; the signature and log checks
import `cbor2` and `cryptography` lazily, only when they run. Exit 0 iff every check that could run passed.
`--offline` skips the live log fetch and uses the entry held in the receipt (if any); `--public-key` pins a
key instead of trusting the one in the envelope. `tests/test_receipt_conformance.py` runs these same
functions against the golden receipt and against tampered copies, so the independent check is known to pass
a real receipt and reject a forged one.

## 7. What this does and does not establish

It establishes that a specific issuer key signed exactly these record bytes, and that a public, append-only
log witnessed that statement no later than `integrated_time`. It does not establish that the issuer key
belongs to who you think it does (pin it), nor anything about the claim beyond what the verdict already says
(arithmetic and formula application — never suitability). A record with no attestation is still a record:
its hash still binds it; it simply has no one vouching that it was produced by a particular engine at a
particular time.
