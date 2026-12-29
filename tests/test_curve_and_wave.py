"""A curve's point counts against its wave's coefficients (2026-12-29): two computations that share no code, compared as
whole numbers. The five products are the classical weight-2 newforms that are eta products (Martin and Ono, 1997)."""
from __future__ import annotations

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import elliptic_curves as EC

C11 = [0, -1, 1, -10, -20]
PAIRS = {  # conductor: (a curve of it, its eta product)
    11: (C11, [[1, 2], [11, 2]]),
    14: ([1, 0, 1, 4, -6], [[1, 1], [2, 1], [7, 1], [14, 1]]),
    15: ([1, 1, 1, -10, -10], [[1, 1], [3, 1], [5, 1], [15, 1]]),
    27: ([0, 0, 1, 0, -7], [[3, 2], [9, 2]]),
    36: ([0, 0, 0, 0, 1], [[6, 4]]),
}


def _run(**spec):
    return EC.verify_curve_and_wave(spec)


def _verdict(**spec):
    return verify_derivation([{"id": "a", "domain": "elliptic_curves", "spec": {"ELLIPTIC_VERIFY": spec}}])["verdict"]


def _brute(ainv, p):
    a1, a2, a3, a4, a6 = ainv
    return 1 + sum((y * y + a1 * x * y + a3 * y - (x ** 3 + a2 * x * x + a4 * x + a6)) % p == 0
                   for x in range(p) for y in range(p))


@pytest.mark.parametrize("n", sorted(PAIRS))
def test_every_good_prime_below_500_matches(n):
    ainv, eta = PAIRS[n]
    seen = 0
    for p in EC._primes(500):
        if EC._c4_c6(*ainv)[2] % p == 0:
            continue
        ap = EC._ap_good(p, *ainv)
        assert EC._eta_coefficient(dict(map(tuple, eta)), p) == ap, (n, p)
        seen += 1
    assert seen >= 93


def test_the_302_primes_below_2000_match_on_the_first_curve():
    primes = [p for p in EC._primes(1999) if p != 11]
    assert len(primes) == 302
    # the wave again, multiplied out factor by factor here instead of by the pentagonal series
    f = [1] + [0] * 1999
    for step in (1, 1, 11, 11):
        for n in range(step, 2000, step):
            for i in range(1999, n - 1, -1):
                f[i] -= f[i - n]
    assert all(EC._ap_good(p, *C11) == f[p - 1] for p in primes)
    assert EC._eta_coefficient({1: 2, 11: 2}, 1999) == f[1998] == -20


def test_the_count_is_the_plain_count():
    for ainv, _ in PAIRS.values():
        for p in (2, 3, 5, 7, 13, 31):
            if EC._c4_c6(*ainv)[2] % p:
                r = _run(a_invariants=ainv, at_prime=p, claimed_point_count=_brute(ainv, p))
                assert r.status == "CONFIRMED", (ainv, p, r.detail)


def test_verdicts_are_exact_even_one_off():
    ok = dict(a_invariants=C11, at_prime=1999)
    assert _verdict(**ok, claimed_wave_coefficient=-20) == "HOLDS"
    assert _verdict(**ok, claimed_wave_coefficient=-19) == "BROKEN"
    assert _verdict(**ok, claimed_point_count=2020, claimed_wave_coefficient=-20, eta_quotient=[[1, 2], [11, 2]]) == "HOLDS"
    assert _verdict(**ok, claimed_point_count=2021) == "BROKEN"
    assert _verdict(**ok, claimed_wave_coefficient=-20.5) == "BROKEN"


def test_a_wave_that_is_not_the_curves_is_broken():
    r = _run(a_invariants=C11, at_prime=7, claimed_wave_coefficient=-2, eta_quotient=[[3, 2], [9, 2]])
    assert r.status == "MISMATCH" and "not this curve's" in r.detail


def test_what_it_rests_on_is_said():
    base = dict(a_invariants=C11, at_prime=7)
    assert "modularity theorem" in _run(**base, claimed_wave_coefficient=-2).detail
    assert "no theorem" in _run(**base, claimed_point_count=10).detail
    assert "no theorem" in _run(**base, claimed_wave_coefficient=-2, eta_quotient=[[1, 2], [11, 2]]).detail


def test_a_product_with_a_divided_factor():
    # conductor 64: eta(8z)^8 / (eta(4z)^2 eta(16z)^2), y^2 = x^3 - 4x
    for p in (5, 13, 17, 29, 37):
        ap = EC._ap_good(p, 0, 0, 0, -4, 0)
        assert EC._eta_coefficient({8: 8, 4: -2, 16: -2}, p) == ap, p


@pytest.mark.parametrize("spec, status", [
    (dict(at_prime=11, claimed_point_count=11), "NOT_APPLICABLE"),             # bad reduction: declined
    (dict(at_prime=9, claimed_point_count=10), "ERROR"),
    (dict(at_prime=7.5, claimed_point_count=10), "ERROR"),
    (dict(at_prime=100003, claimed_point_count=1), "NOT_APPLICABLE"),
    (dict(at_prime=5003, claimed_point_count=1, eta_quotient=[[1, 2], [11, 2]]), "NOT_APPLICABLE"),
    (dict(at_prime=7), "NOT_APPLICABLE"),
    (dict(at_prime=7, claimed_point_count=10, eta_quotient=[[1, 24]]), "ERROR"),        # weight 12, not 2
    (dict(at_prime=7, claimed_point_count=10, eta_quotient="eta"), "ERROR"),
])
def test_what_it_declines_or_refuses(spec, status):
    assert _run(a_invariants=C11, **spec).status == status


def test_a_singular_equation_is_refused():
    assert _run(a_invariants=[0, 0, 0, 0, 0], at_prime=7, claimed_point_count=8).status == "ERROR"
