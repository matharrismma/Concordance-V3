"""Information theory verifier (information/encoding grid axis — quartet
with genetics, cryptography, computer_science).

Shannon entropy, binary channel capacity, Hamming distance.
Public-domain: Shannon's foundational papers, generic IT textbooks.

Checks:
  * info_theory.shannon_entropy   — H(X) = -Σ p·log₂(p)
  * info_theory.bsc_capacity      — C = 1 - H₂(p) for a Binary Symmetric Channel
  * info_theory.hamming_distance  — count of differing positions in two equal-length strings

INFO_VERIFY shape (any subset):
    {
      "probabilities": [0.5, 0.5],
      "claimed_entropy_bits": 1.0,

      "bsc_error_rate": 0.1,
      "claimed_capacity_bits": 0.531,

      "string_a": "10101010",
      "string_b": "10100100",
      "claimed_hamming": 2,
    }
"""
from __future__ import annotations
from typing import Any, Dict, List

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band
from .base import dispatch  # declarative run() driver
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference), and back
from ._integer import _claimed_integer  # THE RULE (verifiers/_integer.py)


def _h2(p: float) -> float:
    """Binary entropy function H₂(p) in bits. H₂(0) = H₂(1) = 0."""
    if p in (0, 1):
        return 0.0
    return LS.entropy([p, 1 - p], base=2)


def verify_shannon_entropy(spec: Dict[str, Any]) -> VerifierResult:
    name = "info_theory.shannon_entropy"
    probs = spec.get("probabilities")
    claimed = spec.get("claimed_entropy_bits")
    if probs is None or claimed is None:
        return na(name)
    if not isinstance(probs, (list, tuple)) or not probs:
        return error(name, "probabilities must be a non-empty list")
    try:
        ps = [float(p) for p in probs]
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "probabilities and claimed_entropy_bits must be numeric")
    if any(p < 0 for p in ps):
        return error(name, "probabilities cannot be negative")
    s = sum(ps)
    if abs(s - 1.0) > 1e-6:
        return error(name, f"probabilities must sum to 1, got {s}")
    actual = LS.entropy(ps, base=2)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-6)
    threshold = max(abs_tol, rel_tol * abs(actual))
    data = {"probabilities": ps, "formula": "H(X) = −Σ p·log₂(p)", "shared_law": LS.law(k=-1.0, base=2, entropy=True)}
    return band(name, actual, c, threshold, "entropy_bits", data, fmt="{:.6f}", unit="bits")


def verify_bsc_capacity(spec: Dict[str, Any]) -> VerifierResult:
    """Binary Symmetric Channel: C = 1 − H₂(p) where p is the bit-flip rate."""
    name = "info_theory.bsc_capacity"
    p = spec.get("bsc_error_rate")
    claimed = spec.get("claimed_capacity_bits")
    if p is None or claimed is None:
        return na(name)
    try:
        pf = float(p)
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "bsc_error_rate and claimed_capacity_bits must be numeric")
    if not (0 <= pf <= 1):
        return error(name, f"bit-flip rate must be in [0, 1], got {pf}")
    actual = 1.0 - _h2(pf)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-3)
    threshold = max(abs_tol, rel_tol * abs(actual))
    data = {"bsc_error_rate": pf, "formula": "C = 1 − H₂(p)", "shared_law": LS.law(k=-1.0, base=2, entropy=True)}
    return band(name, actual, c, threshold, "capacity_bits", data, fmt="{:.4f}", unit="bits/use")


def verify_hamming_distance(spec: Dict[str, Any]) -> VerifierResult:
    """Hamming distance: count of positions at which two equal-length strings differ."""
    name = "info_theory.hamming_distance"
    a = spec.get("string_a")
    b = spec.get("string_b")
    claimed = spec.get("claimed_hamming")
    if a is None or b is None or claimed is None:
        return na(name)
    try:                                   # a claimed result (THE RULE): a fraction stands as written
        c = _claimed_integer(claimed, "claimed_hamming")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if not isinstance(a, str) or not isinstance(b, str):
        return error(name, "string_a and string_b must be strings")
    if len(a) != len(b):
        return error(name, f"string lengths differ: {len(a)} vs {len(b)}")
    actual = sum(1 for xa, xb in zip(a, b) if xa != xb)
    data = {"string_a": a, "string_b": b, "length": len(a),
            "actual_hamming": actual, "claimed_hamming": c,
            "rule": "count of differing positions"}
    if actual == c:
        return confirm(name,
                       f"Hamming({a!r}, {b!r}) = {actual} (matches claim)",
                       data)
    return mismatch(name,
                    f"Hamming({a!r}, {b!r}) = {actual}, claimed {c}",
                    data)


_RULES = [
    (lambda iv: ("probabilities" in iv and "claimed_entropy_bits" in iv), verify_shannon_entropy),
    (lambda iv: ("bsc_error_rate" in iv and "claimed_capacity_bits" in iv), verify_bsc_capacity),
    (lambda iv: (all(k in iv for k in ("string_a", "string_b", "claimed_hamming"))), verify_hamming_distance),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'INFO_VERIFY', _RULES, domain='information_theory', none_reason='no INFO_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "shannon entropy", "bits entropy", "channel capacity", "hamming distance", "binary symmetric channel",
    "bits per symbol", "mutual information", "huffman", "compression ratio", "information content", "surprisal",
)
