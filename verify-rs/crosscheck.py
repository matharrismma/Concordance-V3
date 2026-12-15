#!/usr/bin/env python3
"""Cross-check: the Rust checker and docs/verify_receipt.py must agree on the golden receipt and on every
tamper below. Python exits 1 on any failed check, else 0; Rust exits 1 (BROKEN), 0 (VERIFIED) or 3
(INCOMPLETE). Agreement = Python 1 <-> Rust 1.

    cargo build --release --manifest-path verify-rs/Cargo.toml
    python verify-rs/crosscheck.py verify-rs/target/release/concordance-verify

Needs cbor2 and cryptography (ML-DSA: cryptography >= 46). Imports nothing from concordance.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / "tests" / "fixtures" / "receipt_golden.json").read_text(encoding="utf-8"))
PY = [sys.executable, str(ROOT / "docs" / "verify_receipt.py")]


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def canonical_hash(rec: dict) -> str:
    body = {k: v for k, v in rec.items() if k not in ("content_hash", "attest")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def flip_last(b64: str) -> str:
    raw = bytearray(base64.b64decode(b64))
    raw[-1] ^= 1
    return base64.b64encode(bytes(raw)).decode()


def flip_first_u(s: str) -> str:
    raw = bytearray(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)))
    raw[0] ^= 1
    return b64u(bytes(raw))


def other_ed_key() -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as s
    k = Ed25519PrivateKey.from_private_bytes(bytes([3] * 32)).public_key()
    return b64u(k.public_bytes(s.Encoding.Raw, s.PublicFormat.Raw))


def other_pq_key() -> str:
    from cryptography.hazmat.primitives.asymmetric import mldsa
    from cryptography.hazmat.primitives import serialization as s
    k = mldsa.MLDSA65PrivateKey.from_seed_bytes(bytes([5] * 32)).public_key()
    return b64u(k.public_bytes(s.Encoding.Raw, s.PublicFormat.Raw))


def case(name, fn):
    r = copy.deepcopy(GOLDEN)
    fn(r)
    return name, r


def _rehash(r):
    r["overall"] = "FAIL"
    r["content_hash"] = canonical_hash(r)


def _no_attest(r):
    r["attest"] = {}


CASES = [
    case("golden", lambda r: None),
    case("record field changed", lambda r: r.__setitem__("overall", "FAIL")),
    case("record changed, content_hash recomputed", _rehash),
    case("COSE signature byte flipped", lambda r: r["attest"]["envelope"].__setitem__(
        "cose_sign1_b64", flip_last(r["attest"]["envelope"]["cose_sign1_b64"]))),
    case("another Ed25519 key", lambda r: r["attest"]["envelope"].__setitem__("public_key", other_ed_key())),
    case("ML-DSA signature byte flipped", lambda r: r["attest"]["pq"].__setitem__(
        "signature", flip_first_u(r["attest"]["pq"]["signature"]))),
    case("another ML-DSA key", lambda r: r["attest"]["pq"].__setitem__("public_key", other_pq_key())),
    case("pq block names another hash", lambda r: r["attest"]["pq"].__setitem__("content_hash", "0" * 64)),
    case("no attestation", _no_attest),
]


def main() -> int:
    rust = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "verify-rs" / "target" / "release" / "concordance-verify")
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for name, receipt in CASES:
            p = pathlib.Path(d) / "r.json"
            p.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
            py = subprocess.run([*PY, str(p), "--offline"], capture_output=True, text=True)
            rs = subprocess.run([rust, str(p)], capture_output=True, text=True)
            py_fail, rs_fail = py.returncode == 1, rs.returncode == 1
            if py.returncode not in (0, 1) or rs.returncode not in (0, 1, 3):
                print(f"ERROR  {name}: python exit {py.returncode}, rust exit {rs.returncode}\n{py.stderr}{rs.stderr}")
                bad += 1
                continue
            agree = py_fail == rs_fail
            bad += not agree
            verdict = rs.stdout.splitlines()[0] if rs.stdout else "?"
            print(f"{'agree' if agree else 'DIFFER':<7} {name:<42} python {'FAIL' if py_fail else 'ok':<5} rust {verdict}")
    print(f"{len(CASES) - bad}/{len(CASES)} agree")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
