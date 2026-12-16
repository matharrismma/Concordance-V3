"""Combinatorics verifier — counting structures (pure stdlib).

  * combinatorics.permutations  — P(n,k) = n!/(n-k)!
  * combinatorics.combinations  — C(n,k) = n!/(k!(n-k)!)
  * combinatorics.derangements  — !n via recurrence
  * combinatorics.multinomial   — n! / (n1!·n2!·...·nk!), Σnᵢ = n

COMB_VERIFY shape (any subset):
    {"perm_n":5,"perm_k":2,"claimed_permutations":20,
     "comb_n":5,"comb_k":2,"claimed_combinations":10,
     "derangement_n":4,"claimed_derangements":9,
     "multinomial_groups":[2,2,1],"claimed_multinomial":30}

Ported as-is from 1.0 — the first complication mounted on the 2.0 going train.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

from .base import VerifierResult, confirm, error, mismatch, na
from .base import dispatch  # declarative run() driver
from ._integer import _claimed_integer, _exact_integer  # THE RULE (verifiers/_integer.py)


def _derangements(n: int) -> int:
    """!n via recurrence: !0=1, !1=0, !n = (n-1)·(!(n-1) + !(n-2))."""
    if n < 0:
        raise ValueError("n must be non-negative")
    if n == 0:
        return 1
    if n == 1:
        return 0
    a, b = 1, 0
    for k in range(2, n + 1):
        a, b = b, (k - 1) * (a + b)
    return b


def verify_permutations(spec: Dict[str, Any]) -> VerifierResult:
    name = "combinatorics.permutations"
    n, k, claimed = spec.get("perm_n"), spec.get("perm_k"), spec.get("claimed_permutations")
    if n is None or k is None or claimed is None:
        return na(name)
    try:                                   # n and k are inputs; the count is a claimed result (THE RULE)
        nf, kf = _exact_integer(n, "perm_n"), _exact_integer(k, "perm_k")
        c = _claimed_integer(claimed, "claimed_permutations")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if nf < 0 or kf < 0:
        return error(name, "n and k must be non-negative")
    if kf > nf:
        return error(name, f"k ({kf}) cannot exceed n ({nf})")
    actual = math.perm(nf, kf)
    data = {"n": nf, "k": kf, "actual": actual, "claimed": c, "rule": "P(n,k) = n!/(n-k)!"}
    if actual == c:
        return confirm(name, f"P({nf},{kf}) = {actual} (matches claim)", data)
    return mismatch(name, f"P({nf},{kf}) = {actual}, claimed {c}", data)


def verify_combinations(spec: Dict[str, Any]) -> VerifierResult:
    name = "combinatorics.combinations"
    n, k, claimed = spec.get("comb_n"), spec.get("comb_k"), spec.get("claimed_combinations")
    if n is None or k is None or claimed is None:
        return na(name)
    try:                                   # n and k are inputs; the count is a claimed result (THE RULE)
        nf, kf = _exact_integer(n, "comb_n"), _exact_integer(k, "comb_k")
        c = _claimed_integer(claimed, "claimed_combinations")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if nf < 0 or kf < 0:
        return error(name, "n and k must be non-negative")
    if kf > nf:
        return error(name, f"k ({kf}) cannot exceed n ({nf})")
    actual = math.comb(nf, kf)
    data = {"n": nf, "k": kf, "actual": actual, "claimed": c, "rule": "C(n,k) = n!/(k!(n-k)!)"}
    if actual == c:
        return confirm(name, f"C({nf},{kf}) = {actual} (matches claim)", data)
    return mismatch(name, f"C({nf},{kf}) = {actual}, claimed {c}", data)


def verify_derangements(spec: Dict[str, Any]) -> VerifierResult:
    name = "combinatorics.derangements"
    n, claimed = spec.get("derangement_n"), spec.get("claimed_derangements")
    if n is None or claimed is None:
        return na(name)
    try:                                   # n is an input; the count is a claimed result (THE RULE)
        nf, c = _exact_integer(n, "derangement_n"), _claimed_integer(claimed, "claimed_derangements")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if nf < 0:
        return error(name, f"n must be non-negative, got {nf}")
    if nf > 1000:
        return error(name, f"n ({nf}) too large for this verifier")
    actual = _derangements(nf)
    data = {"n": nf, "actual": actual, "claimed": c, "rule": "!n = (n-1)(!(n-1)+!(n-2)); !0=1,!1=0"}
    if actual == c:
        return confirm(name, f"!{nf} = {actual} (matches claim)", data)
    return mismatch(name, f"!{nf} = {actual}, claimed {c}", data)


def verify_multinomial(spec: Dict[str, Any]) -> VerifierResult:
    name = "combinatorics.multinomial"
    groups, claimed = spec.get("multinomial_groups"), spec.get("claimed_multinomial")
    if groups is None or claimed is None:
        return na(name)
    if not isinstance(groups, list) or len(groups) == 0:
        return error(name, "multinomial_groups must be a non-empty list")
    try:                                   # the group sizes are inputs; the count is a claimed result (THE RULE)
        gs = [_exact_integer(g, "multinomial_groups") for g in groups]
        c = _claimed_integer(claimed, "claimed_multinomial")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if any(g < 0 for g in gs):
        return error(name, "group sizes must be non-negative")
    n = sum(gs)
    if n > 1000:
        return error(name, f"total n ({n}) too large for this verifier")
    denom = 1
    for g in gs:
        denom *= math.factorial(g)
    actual = math.factorial(n) // denom
    data = {"groups": gs, "n": n, "actual": actual, "claimed": c,
            "rule": "n! / (n1!·n2!·...·nk!), Σnᵢ = n"}
    if actual == c:
        return confirm(name, f"multinomial({gs}) = {actual} (matches claim)", data)
    return mismatch(name, f"multinomial({gs}) = {actual}, claimed {c}", data)


_RULES = [
    (lambda cv: (all(k in cv for k in ("perm_n", "perm_k", "claimed_permutations"))), verify_permutations),
    (lambda cv: (all(k in cv for k in ("comb_n", "comb_k", "claimed_combinations"))), verify_combinations),
    (lambda cv: ("derangement_n" in cv and "claimed_derangements" in cv), verify_derangements),
    (lambda cv: ("multinomial_groups" in cv and "claimed_multinomial" in cv), verify_multinomial),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'COMB_VERIFY', _RULES, domain='combinatorics', none_reason='no COMB_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "choose", "combination", "combinations", "permutation", "permutations", "arrange", "arrangement",
    "arrangements", "ways to arrange", "ways to choose", "derangement", "derangements", "binomial coefficient",
)
