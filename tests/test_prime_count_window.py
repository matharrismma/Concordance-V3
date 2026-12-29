"""Prime counts past the sieve (2026-12-29): a claimed pi(x) is held to the window a true count must lie in.

Outside the window is BROKEN. Inside is PARTIAL, never HOLDS: a count one off the true one is inside too. The true
counts are published ones (OEIS A006880, the number of primes up to 10^n), typed here, not computed by the check."""
from __future__ import annotations

import pytest

pytest.importorskip("mpmath")

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import number_theory as N

PI = {8: 5761455, 9: 50847534, 10: 455052511, 11: 4118054813, 12: 37607912018, 13: 346065536839, 14: 3204941750802,
      15: 29844570422669, 16: 279238341033925, 17: 2623557157654233, 18: 24739954287740860, 19: 234057667276344607,
      20: 2220819602560918840, 21: 21127269486018731928, 22: 201467286689315906290, 23: 1925320391606803968923,
      24: 18435599767349200867866, 25: 176846309399143769411680, 26: 1699246750872437141327603,
      27: 16352460426841680446427399, 28: 157589269275973410412739598, 29: 1520698109714272166094258063}


def _check(x, claimed):
    return N.verify_prime_counting({"limit": x, "claimed_prime_count": claimed})


def _verdict(x, claimed):
    return verify_derivation([{"id": "a", "domain": "number_theory",
                               "spec": {"NUM_VERIFY": {"limit": x, "claimed_prime_count": claimed}}}])


@pytest.mark.parametrize("n", sorted(PI))
def test_every_published_count_is_inside_and_the_edges_are_exact(n):
    r = _check(10 ** n, PI[n])
    b = r.data["band"]
    assert r.status == "CONFIRMED" and b["low"] <= PI[n] <= b["high"]
    assert _check(10 ** n, b["low"]).status == _check(10 ** n, b["high"]).status == "CONFIRMED"
    assert _check(10 ** n, b["low"] - 1).status == _check(10 ** n, b["high"] + 1).status == "MISMATCH"


def test_a_wrong_count_reads_broken_and_carries_the_window():
    v = _verdict(10 ** 12, 37600000000)
    assert v["verdict"] == "BROKEN"
    c = _check(10 ** 12, 37600000000).data["counterexample"]
    assert c["band"][0] <= PI[12] <= c["band"][1] and c["claimed"] == 37600000000


def test_inside_the_window_is_partial_and_never_holds():
    assert _verdict(10 ** 12, PI[12])["verdict"] == "PARTIAL"
    one_off = _verdict(10 ** 12, PI[12] + 1)                 # false, and the window cannot tell
    assert one_off["verdict"] == "PARTIAL" and "not shown true" in one_off["read"]
    assert "not counted" in _check(10 ** 12, PI[12] + 1).detail


def test_the_window_agrees_with_the_sieve_below_the_cap():
    for x in (2657, 10 ** 4, 10 ** 6, 19_999_999):
        exact = N.verify_prime_counting({"limit": x, "claimed_prime_count": 0}).data["pi"]
        assert N._prime_count_window("w", x, exact, False).status == "CONFIRMED"


def test_what_the_window_rests_on_is_named_on_each_side_of_the_checked_range():
    at, past = 1101 * 10 ** 23, 1101 * 10 ** 23 + 1
    assert "no proof of the Riemann hypothesis is used" in _check(at, 1).data["rests_on"]
    assert "Lean proof of 2026" in _check(past, 1).data["rests_on"]
    assert _check(at, 1).detail.startswith("by the zeros of zeta checked to height 3e12")
    assert _check(past, 1).detail.startswith("by the cited 2026 proof of the Riemann hypothesis")


def test_floats_fractions_and_the_far_end():
    assert _check(1e24, PI[24]).status == "ERROR"            # 1e24 as a float is not 10^24
    assert _check(10 ** 24, float(PI[24])).status == "ERROR"
    assert _check(str(10 ** 24), str(PI[24])).status == "CONFIRMED"
    assert _check(10 ** 12, "37607912018.5").status == "MISMATCH"
    assert _check(10 ** 300, 1).status == "MISMATCH"
    assert _check(10 ** 300 + 1, 1).status == "NOT_APPLICABLE"
