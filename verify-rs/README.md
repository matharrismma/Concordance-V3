# concordance-verify (Rust)

An independent re-checker for `concordance-receipt/3.x` receipts, the compiled sibling of
`docs/verify_receipt.py`: a second implementation in a second language, so a receipt has an independent
witness, not just a faster one. It imports nothing from the engine and needs no network.

```
cargo build --release
target/release/concordance-verify receipt.json [--json] [--public-key <b64url>] [--pq-public-key <b64url>]
```

Exit 0 VERIFIED, 1 BROKEN, 3 INCOMPLETE (or bad usage).

## What it checks

| check | what must hold | same rule in `docs/verify_receipt.py` |
|---|---|---|
| `hash` | canonical(record minus `content_hash`, `attest`) re-hashes (SHA-256) to `content_hash` | `check_hash` |
| `signature` | COSE_Sign1 (CBOR tag 18), protected header alg EdDSA (-8), Ed25519 over `["Signature1", protected, b"", payload]`; sha256(payload) equals the header claim set's `content_hash` (label -70001), the CWT `sub` (label 15) when present, and the record's `content_hash` | `check_signature` |
| `in_toto` | the DSSE statement verifies (Ed25519 over the PAE) | not checked there |
| `pq` | ML-DSA-65 (FIPS 204, empty context) over the same canonical record bytes; `attest.pq.content_hash` and the record's hash agree | `check_pq_signature` |
| `log` | noted when a Rekor claim is present, never checked (needs the network) | `check_log`, `check_inclusion` |
| `certificate:*` | concordance-2 style exact certificates (Lucas/Pratt, Horner, matvec), when present; V3 receipts carry none | none |

Verdict: any failed check → BROKEN; else VERIFIED when `hash` and `signature` both pass; else INCOMPLETE.
A receipt with no envelope is INCOMPLETE, never VERIFIED.

**Pin the keys.** Without `--public-key` / `--pq-public-key` the keys are read from the receipt itself, which
proves the receipt is internally consistent but not who signed it: anyone can re-sign a record with their own
key and put that key in the envelope (`tests/golden.rs::resigned_by_another_key_verifies_only_without_a_pin`).
With the issuer's published keys pinned, that receipt is BROKEN.

## Tests

- `tests/golden.rs` (24): the repo's golden receipt (`../tests/fixtures/receipt_golden.json`, minted by
  `tools/mint_golden_receipt.py`, the same file `tests/test_receipt_conformance.py` pins) verifies on every
  check; tampered records, flipped signature bytes, wrong and pinned-but-wrong keys (Ed25519 and ML-DSA), wrong
  alg, a header claim set or CWT subject naming another hash, a statement about another record, an untagged
  COSE, and a missing envelope each give the expected verdict. Forged statements are signed with fixed test keys
  so each case isolates one rule.
- `tests/certificate_tests.rs` (7): the certificate re-check, no external data.
- `crosscheck.py`: runs this binary and `docs/verify_receipt.py --offline` on the golden and 8 tampers and
  fails unless both agree on pass/fail. CI's `verify-rs` job runs fmt, clippy, the tests and the cross-check.

The release binary is about 600 KB and links only libc and libgcc (it is not fully static).

## Parity targets (vs the measured Python baseline, 2026-10-30)

| | Python (measured) | Rust (target) |
|---|---|---|
| cold start | 6.70 s (mostly scipy/sympy) | ≤ 5 ms |
| peak RSS | 138 MB | ≤ 10 MB |
| per-verify warm | 0.41 ms | ≤ 1 ms (parity — not the point) |
| deps | interpreter + scipy/sympy | one binary, no runtime deps beyond libc |

The win is cold start, footprint, no-GIL concurrency, a single auditable binary, and the independent witness —
not raw per-verify speed, which is already negligible.
