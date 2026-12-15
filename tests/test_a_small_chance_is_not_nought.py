"""A small chance is not nought: probability.bayes has no flat floor under its window (2026-12-05).

The check judged a claim within max(0.0001, a thousandth of the larger of the value and the claim). Under a value of
0.1 the 0.0001 was the window, and under 0.0001 it was wider than the value itself: a P(A|B) of two in a hundred
thousand was confirmed as nought, as twice itself and with its sign turned. The window is now a thousandth of the
larger of the value and the claim, and nothing else.

THE TRUTH HERE IS COUNTED, never worked by the formula under test. Each figure is a whole number and its decimal
places; in a crowd of ten to the power of all the places, those with A, those of them with B and those without A who
have B all the same are whole numbers of people, and P(A|B) is one count over another.

Pinned beside it, the second road to the same false confirmation. Figures so small that the doubles lose the value
give nought, and a claim of nought matches nought. This check and probability.predictive_value both refuse to judge
there: an error, never a verdict. And where the old floor never reached, the reply is the one the check always gave.
"""
from __future__ import annotations

import math
import random
from fractions import Fraction

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import probability as P

NAME = "probability.bayes"
FLOOR = 1e-4                                 # the floor that was there: no test below may need it


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def number(figure):
    """The figure as a caller sends it: a JSON number."""
    whole, places = figure
    return whole / 10 ** places


def packet(prior, hit, alarm):
    return {"p_a": number(prior), "p_b_given_a": number(hit), "p_b_given_not_a": number(alarm)}


def bayes(prior, hit, alarm, claim):
    return P.verify_bayes(dict(packet(prior, hit, alarm), claimed_p_a_given_b=claim))


def derive(pv):
    r = verify_derivation([{"id": "a", "domain": "probability", "spec": {"PROB_VERIFY": pv}}])
    return r["verdict"]


# ── the truth, by counting people ──────────────────────────────────────────────────────
def counted(prior, hit, alarm):
    """P(A|B) by counting. Each figure is (whole number, decimal places): 0.05 is (5, 2). None where nobody has B."""
    (a, da), (h, dh), (f, df) = prior, hit, alarm
    have, rest = a * 10 ** (dh + df), (10 ** da - a) * 10 ** (dh + df)
    found, alarms = have * h // 10 ** dh, rest * f // 10 ** df
    assert found * 10 ** dh == have * h and alarms * 10 ** df == rest * f            # whole people, nothing dropped
    return Fraction(found, found + alarms) if found + alarms else None


def _figure(rng, small):
    places = rng.randint(1, 7)
    roll = rng.random()
    if roll < 0.04:
        return 0, places
    if roll < 0.08:
        return 10 ** places, places
    if small and roll < 0.8:                 # a prior and a false-alarm rate are often small: the size, then the figures
        return rng.randint(1, 10 ** rng.randint(1, places) - 1), places
    return rng.randint(0, 10 ** places), places


def family(seed, n):
    rng = random.Random(seed)
    return [(_figure(rng, True), _figure(rng, False), _figure(rng, rng.random() < 0.5)) for _ in range(n)]


FAMILY = family(51220261, 500)
VALUED = [(case, counted(*case)) for case in FAMILY if counted(*case)]
SMALL = (1, 5), (99, 2), (5, 1)              # a prior of one in a hundred thousand: P(A|B) is about two in that many
AT_THE_FLOOR = "p_a_given_b = 0.000020; claimed 0.100000 is outside [-0.000080, 0.000120] (off by +0.0999802)"


def test_the_counting_agrees_with_cases_worked_by_hand():
    assert counted((1, 2), (99, 2), (5, 2)) == Fraction(1, 6)
    assert counted(*SMALL) == Fraction(99, 5000049)
    assert counted((0, 1), (5, 1), (0, 1)) is None and counted((3, 1), (0, 1), (0, 2)) is None


def test_the_family_reaches_under_the_old_floor():
    """A guard nothing runs is no guard: enough of the generated values lie where the floor used to decide."""
    assert len(VALUED) >= 400
    assert sum(1 for _, truth in VALUED if truth < Fraction(1, 10000)) >= 30
    assert sum(1 for _, truth in VALUED if Fraction(1, 10000) <= truth < Fraction(1, 10)) >= 100
    assert sum(1 for _, truth in VALUED if truth >= Fraction(1, 10)) >= 200


# ── the value ───────────────────────────────────────────────────────────────────────────
def test_the_value_is_the_counted_one():
    """The value handed back is the counted share to a millionth of itself (it is worked in doubles, and "1 - p_a" is
    read from the double), and exactly nought where the count is nought."""
    for case in FAMILY:
        truth, r = counted(*case), bayes(*case, 0.5)
        if truth is None:
            assert r.status == "ERROR" and "P(B) = 0" in r.detail, case
            continue
        actual = r.data["actual_p_a_given_b"]
        assert abs(Fraction(actual) - truth) * 10 ** 6 <= truth, (case, actual, float(truth))
        assert (actual == 0.0) == (truth == 0), case


# ── the window ──────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("inside, outside", [(Fraction(10009, 10000), Fraction(10011, 10000)),
                                             (Fraction(9991, 10000), Fraction(9989, 10000))], ids=["above", "below"])
def test_a_claim_inside_the_window_holds_and_one_outside_is_refused(inside, outside):
    """Nine tenths of the window from the counted value is inside it and eleven tenths is outside, at every size of
    value: the window is a share of the value, so it does not grow as the value shrinks."""
    for case, truth in VALUED:
        assert bayes(*case, float(truth * inside)).status == "CONFIRMED", (case, float(truth))
        assert bayes(*case, float(truth * outside)).status == "MISMATCH", (case, float(truth))


@pytest.mark.parametrize("kind, of", [("nought", lambda v: 0.0), ("twice the value", lambda v: 2 * v),
                                      ("a tenth of the value", lambda v: v / 10),
                                      ("the value with its sign turned", lambda v: -v),
                                      ("half the old floor away", lambda v: v + FLOOR / 2)])
def test_no_value_is_confirmed_as_something_else(kind, of):
    """The floor confirmed each of these for every value under it. None is confirmed for any value now."""
    for case, truth in VALUED:
        claim = of(float(truth))
        if abs(Fraction(claim) - truth) * 999 <= max(truth, abs(Fraction(claim))):     # a claim that is in fact true
            continue
        assert bayes(*case, claim).status == "MISMATCH", (kind, case, float(truth), claim)


def test_the_value_itself_is_confirmed_at_every_size():
    for case, truth in VALUED:
        assert bayes(*case, float(truth)).status == "CONFIRMED", (case, float(truth))


def test_the_small_case_by_hand():
    """A prior of one in a hundred thousand, a hit rate of 0.99, a false-alarm rate of a half: 99 of 5,000,049."""
    value = 99 / 5000049
    assert bayes(*SMALL, value).status == "CONFIRMED" and bayes(*SMALL, 1.98e-05).status == "CONFIRMED"
    for wrong in (0.0, 2 * value, value / 10, -value, 1.9e-05, 2.1e-05, FLOOR, 0.99):
        assert bayes(*SMALL, wrong).status == "MISMATCH", wrong


def test_a_value_of_nought_takes_only_a_claim_of_nought():
    for case in (((0, 1), (99, 2), (5, 2)), ((3, 1), (0, 1), (5, 2))):
        assert counted(*case) == 0
        assert bayes(*case, 0.0).status == "CONFIRMED" and bayes(*case, -0.0).status == "CONFIRMED"
        for wrong in (1e-12, -1e-12, 5e-05, 5e-324, FLOOR / 2):
            assert bayes(*case, wrong).status == "MISMATCH", (case, wrong)


def test_a_value_of_one_keeps_a_thousandth_either_side():
    case = ((3, 1), (99, 2), (0, 1))
    assert counted(*case) == 1
    for inside in (1.0, 0.9995, 1.0005):
        assert bayes(*case, inside).status == "CONFIRMED", inside
    for outside in (0.9985, 1.0015, 0.0):
        assert bayes(*case, outside).status == "MISMATCH", outside


def test_the_window_is_a_thousandth_of_the_larger_of_value_and_claim():
    rng = random.Random(8)
    for case, truth in VALUED:
        for claim in (float(truth), rng.random(), rng.random() / 10 ** 4, 0.0, -float(truth)):
            r = bayes(*case, claim)
            actual, band = r.data["actual_p_a_given_b"], r.data["band"]
            assert band["tolerance"] == 1e-3 * max(abs(actual), abs(claim)), (case, claim)
            assert band["low"] == actual - band["tolerance"] and band["high"] == actual + band["tolerance"]


def test_a_claim_that_is_no_finite_number_is_refused_and_one_sent_as_text_is_read():
    case = ((1, 2), (99, 2), (5, 2))
    for claim in (math.nan, math.inf, -math.inf):
        assert bayes(*case, claim).status == "MISMATCH", claim
    assert bayes(*case, "0.166667").status == "CONFIRMED"
    assert bayes(*case, "a sixth").status == "ERROR"


# ── where the floor never reached, nothing moved ─────────────────────────────────────────
def test_the_benchmark_cases_read_as_they_always_did():
    case = ((1, 2), (99, 2), (5, 2))
    held, broken = bayes(*case, 0.166667), bayes(*case, 0.99)
    assert (held.status, held.detail) == ("CONFIRMED", "p_a_given_b = 0.166667; claim inside [0.166500, 0.166833]")
    assert (broken.status, broken.detail) == ("MISMATCH", "p_a_given_b = 0.166667; claimed 0.990000 is outside "
                                                          "[0.165677, 0.167657] (off by +0.823333)")


def test_where_the_floor_did_not_bind_the_window_and_the_sentence_are_the_old_ones():
    """The old window was max(0.0001, a thousandth of the larger). Where that thousandth is 0.0001 or more the two
    are one number, and the sentence still shows six decimal places."""
    rng, judged, bound = random.Random(9), 0, 0
    for case, truth in VALUED:
        for claim in (float(truth), rng.random(), 0.5, 1.0, 0.1, rng.random() / 20):
            r = bayes(*case, claim)
            actual, tol = r.data["actual_p_a_given_b"], r.data["band"]["tolerance"]
            if 1e-3 * max(abs(actual), abs(claim)) < FLOOR:               # the floor bound: the value's own figures
                bound += 1
                assert r.detail.startswith(f"p_a_given_b = {actual:.6g}; "), (case, claim, r.detail)
                continue
            judged += 1
            assert tol == max(FLOOR, 1e-3 * max(abs(actual), abs(claim))), (case, claim)
            assert r.detail.startswith(f"p_a_given_b = {actual:.6f}; "), (case, claim, r.detail)
    assert judged >= 1500 and bound >= 300


def test_at_the_floor_exactly_the_reply_is_the_old_one_and_a_hair_under_it_is_not():
    """A claim of 0.1 against a small value: a thousandth of it IS the old floor, so nothing about the reply moved."""
    at, under = bayes(*SMALL, 0.1), bayes(*SMALL, math.nextafter(0.1, 0))
    assert at.data["band"]["tolerance"] == FLOOR
    assert at.detail == AT_THE_FLOOR
    assert under.data["band"]["tolerance"] < FLOOR and under.detail.startswith("p_a_given_b = 1.97998e-05; ")
    assert at.status == under.status == "MISMATCH"


def test_a_small_value_is_shown_in_its_own_figures():
    """Six decimal places printed two in a hundred thousand as 0.000020 and its window as [-0.000080, 0.000120]."""
    r = bayes(*SMALL, 0.0)
    assert r.detail == ("p_a_given_b = 1.97998e-05; claimed 0 is outside [1.978e-05, 1.98196e-05] "
                        "(off by -1.97998e-05)")
    assert r.data["band"]["low"] > 0
    for case, truth in VALUED:
        if 0 < truth < Fraction(1, 10000):
            assert "0.000000" not in bayes(*case, 0.0).detail, case


# ── the second road: figures the doubles lose ───────────────────────────────────────────
LOST = [(1e-160, 1e-160, 0.5), (1e-170, 1e-150, 1e-3), (5e-324, 0.5, 0.5)]    # P(A|B) itself is under any double
# Lost on the way only: a product of the figures is under 1e-308, and P(A|B) is a number a double holds. These were an
# error as well until 2026-12-06; the value is now worked in ratios of the figures as written. The last column is
# whether a double holds P(B).
ON_THE_WAY = [(1e-200, 1e-200, 1e-320, False), (1e-200, 1e-200, 1e-300, True), (1e-200, 1e-200, 0.0, False),
              (1e-300, 1e-30, 1e-200, True), (1e-160, 1e-160, 1e-300, True), (1e-300, 1e-300, 1e-300, True)]
KEPT = [(1e-150, 1e-150, 0.5, 2e-300), (1e-100, 1e-100, 1e-100, 1e-100), (1e-300, 1.0, 1.0, 1e-300),
        (1e-170, 1e-140, 1e-3, 1e-307)]      # the last: a product under 1e-308 that a double still holds to 13 figures


@pytest.mark.parametrize("prior, hit, alarm", LOST)
def test_figures_the_working_loses_get_an_error_and_never_a_verdict(prior, hit, alarm):
    """In doubles the product of the first two is nought or a figure or two of itself, so the value came out as
    nought and a claim of nought was confirmed. P(A|B) is not nought for any of these, and no double holds it."""
    exact = Fraction(hit) * Fraction(prior) / (Fraction(hit) * Fraction(prior) + Fraction(alarm) * (1 - Fraction(prior)))
    assert 0 < exact < Fraction(1, 10 ** 307)
    for claim in (0.0, 1e-300, 0.5, 1.0, -0.0):
        r = P.verify_bayes({"p_a": prior, "p_b_given_a": hit, "p_b_given_not_a": alarm, "claimed_p_a_given_b": claim})
        assert r.status == "ERROR" and r.detail == (
            "the P(A|B) is past what this check can hold (above nought and under about 1e-308, or over about 1e308), "
            "so a claim about it cannot be compared"), (claim, r.status, r.detail)
        assert r.data is None
    assert derive({"p_a": prior, "p_b_given_a": hit, "p_b_given_not_a": alarm,
                   "claimed_p_a_given_b": 0.0}) not in ("HOLDS", "BROKEN")


def as_written(x):
    """A figure as the caller wrote it: the number its shortest decimal writes."""
    return Fraction(repr(x))


@pytest.mark.parametrize("prior, hit, alarm, evidence_held", ON_THE_WAY)
def test_a_value_the_doubles_lose_on_the_way_is_worked_in_ratios_and_judged(prior, hit, alarm, evidence_held):
    """The product of the first two is nought in doubles, so the doubles' P(A|B) is nought or undefined. The value
    itself is a number a double holds, and the check now gives it: the truth here is the ratio of the figures as
    written, worked apart."""
    a, ba, bna = as_written(prior), as_written(hit), as_written(alarm)
    evidence = ba * a + bna * (1 - a)
    truth = ba * a / evidence
    value = float(truth)
    p_b = hit * prior + alarm * (1 - prior)
    doubles = hit * prior / p_b if p_b else None
    assert doubles is None or abs(Fraction(doubles) - truth) * 10 ** 9 > truth      # the doubles do lose it
    assert abs(Fraction(value) - truth) * 10 ** 15 < truth                          # and a double holds it
    figures = {"p_a": prior, "p_b_given_a": hit, "p_b_given_not_a": alarm}
    r = P.verify_bayes(dict(figures, claimed_p_a_given_b=value))
    assert r.status == "CONFIRMED", r.detail
    assert r.data["actual_p_a_given_b"] == value
    assert (r.data["p_b"] is not None) == evidence_held             # None where no double holds P(B), never a nought
    if evidence_held:
        assert abs(Fraction(r.data["p_b"]) - evidence) * 10 ** 9 <= evidence
    for wrong in (0.0, -0.0, 2 * value, value / 10, -value, 0.5 if value != 0.5 else 0.25):
        if wrong != value:
            assert P.verify_bayes(dict(figures, claimed_p_a_given_b=wrong)).status == "MISMATCH", wrong
    assert derive(dict(figures, claimed_p_a_given_b=value)) == "HOLDS"
    assert derive(dict(figures, claimed_p_a_given_b=0.0)) == "BROKEN"
    # and a claim stated in figures is judged to them, against the same value
    assert P.verify_bayes(dict(figures, claimed_p_a_given_b=value, claimed_literal=repr(value))).status == "CONFIRMED"
    assert P.verify_bayes(dict(figures, claimed_p_a_given_b=value * 1.01,
                               claimed_literal=repr(value * 1.01))).status == "MISMATCH"


def test_where_the_doubles_hold_the_value_the_reply_is_the_one_they_always_gave():
    """The value worked in ratios stands in only where the doubles lost theirs. Everywhere else the reply carries the
    doubles' own value and their own P(B), to the last bit, so a seal made before is the seal made now. The rows tell
    the two apart: in over a third of them the doubles' value is a last bit off the nearest double to the true one."""
    chances = [0.01, 0.1, 0.3, 0.5, 0.7, 0.95, 0.99]
    apart = rows = 0
    for prior in chances:
        for hit in chances:
            for alarm in chances:
                evidence = hit * prior + alarm * (1 - prior)                 # as the check has always worked it
                value = hit * prior / evidence
                a, h, f = as_written(prior), as_written(hit), as_written(alarm)
                rows += 1
                apart += value != float(h * a / (h * a + f * (1 - a))) or evidence != float(h * a + f * (1 - a))
                r = P.verify_bayes({"p_a": prior, "p_b_given_a": hit, "p_b_given_not_a": alarm,
                                    "claimed_p_a_given_b": value})
                assert r.status == "CONFIRMED"
                assert (r.data["actual_p_a_given_b"], r.data["p_b"]) == (value, evidence), (prior, hit, alarm)
    assert rows == len(chances) ** 3 and 3 * apart > rows


def test_p_of_b_is_nought_only_where_the_figures_make_it_so():
    """The doubles' P(B) is nought for both of these. In the first it is nought; in the second it is 1e-400, everyone
    with B has A, and P(A|B) is one."""
    r = P.verify_bayes({"p_a": 1e-200, "p_b_given_a": 0.0, "p_b_given_not_a": 0.0, "claimed_p_a_given_b": 1.0})
    assert (r.status, r.detail) == ("ERROR", "P(B) = 0, conditional undefined")
    r = P.verify_bayes({"p_a": 1e-200, "p_b_given_a": 1e-200, "p_b_given_not_a": 0.0, "claimed_p_a_given_b": 1.0})
    assert r.status == "CONFIRMED" and r.data["actual_p_a_given_b"] == 1.0 and r.data["p_b"] is None
    for prior, hit, alarm in ((0.0, 0.5, 0.0), (1.0, 0.0, 0.5), (0.5, 0.0, 0.0)):
        r = P.verify_bayes({"p_a": prior, "p_b_given_a": hit, "p_b_given_not_a": alarm, "claimed_p_a_given_b": 0.0})
        assert (r.status, r.detail) == ("ERROR", "P(B) = 0, conditional undefined")


@pytest.mark.parametrize("prior, hit, alarm, value", KEPT)
def test_figures_that_are_small_and_kept_are_judged(prior, hit, alarm, value):
    """Small is not lost: where the doubles hold the value it is judged, and nought is refused for it."""
    figures = {"p_a": prior, "p_b_given_a": hit, "p_b_given_not_a": alarm}
    assert P.verify_bayes(dict(figures, claimed_p_a_given_b=value)).status == "CONFIRMED"
    for wrong in (0.0, 2 * value, value / 10, -value):
        assert P.verify_bayes(dict(figures, claimed_p_a_given_b=wrong)).status == "MISMATCH", wrong


def test_nobody_with_b_is_the_error_it_was():
    r = P.verify_bayes({"p_a": 0.0, "p_b_given_a": 0.5, "p_b_given_not_a": 0.0, "claimed_p_a_given_b": 0.0})
    assert (r.status, r.detail) == ("ERROR", "P(B) = 0, conditional undefined")


def test_lost_means_off_by_more_than_a_billionth_of_the_value():
    third = Fraction(1, 3)
    assert not P._lost(0.0, Fraction(0)) and not P._lost(0.5, Fraction(1, 2)) and not P._lost(float(third), third)
    assert P._lost(0.0, Fraction(1, 10 ** 400)) and P._lost(5e-324, Fraction(1, 10 ** 400))
    assert P._lost(0.5 * (1 + 2e-9), Fraction(1, 2)) and not P._lost(0.5 * (1 + 5e-10), Fraction(1, 2))
    assert P._lost(-0.5, Fraction(1, 2)) and not P._lost(-0.5, Fraction(-1, 2))


def test_a_test_result_too_small_to_hold_gets_an_error_and_never_a_verdict():
    """probability.predictive_value works in whole-number ratios, so it loses nothing on the way; the value itself can
    still be under what a double holds. It came out as nought: confirmed as nought, and reported as 0%."""
    tiny = {"sensitivity": 1e-200, "specificity": 0.5, "prevalence": 1e-200}
    for claim in (0.0, 1e-300, 0.5):
        r = P.verify_predictive_value(dict(tiny, claimed_predictive_value=claim))
        assert r.status == "ERROR" and "smaller than this check can hold" in r.detail, (claim, r.status)
    assert P.verify_predictive_value(tiny).status == "ERROR"                    # no claim: no "0%" either
    part = {"sensitivity": 1e-160, "specificity": 0.5, "prevalence": 1e-160}    # a double holds a figure or two of it
    assert P.verify_predictive_value(dict(part, claimed_predictive_value=2e-320)).status == "ERROR"
    assert derive(dict(tiny, claimed_predictive_value=0.0)) not in ("HOLDS", "BROKEN", "INCOMPLETE")


def test_a_test_result_that_is_small_and_kept_is_judged():
    kept = {"sensitivity": 1e-150, "specificity": 0.5, "prevalence": 1e-150}
    assert P.verify_predictive_value(dict(kept, claimed_predictive_value=2e-300)).status == "CONFIRMED"
    assert P.verify_predictive_value(dict(kept, claimed_predictive_value=0.0)).status == "MISMATCH"
    assert P.verify_predictive_value(dict(kept, test_result="negative", claimed_predictive_value=1.0)).status == "CONFIRMED"
    assert P.verify_predictive_value(dict(tiny_negative(), claimed_predictive_value=1.0)).status == "CONFIRMED"


def tiny_negative():
    """Where a positive result's value is lost, a negative result's is one less a hair: held, and judged."""
    return {"sensitivity": 1e-200, "specificity": 0.5, "prevalence": 1e-200, "test_result": "negative"}


# ── through the engine, and beside the other check ──────────────────────────────────────
def test_the_step_is_broken_for_nought_and_holds_for_the_value():
    small = packet(*SMALL)
    assert derive(dict(small, claimed_p_a_given_b=0)) == "BROKEN"
    assert derive(dict(small, claimed_p_a_given_b=-1.98e-05)) == "BROKEN"
    assert derive(dict(small, claimed_p_a_given_b=1.98e-05)) == "HOLDS"
    results = P.run({"PROB_VERIFY": dict(small, claimed_p_a_given_b=0)})
    assert [(r.name, r.status) for r in results] == [(NAME, "MISMATCH")]


def test_the_two_checks_give_one_answer_about_a_test():
    """A screening test put to both checks: the prior is the prevalence, the hit rate the sensitivity, and the
    false-alarm rate one less the specificity. The same verdict at every size of value, nought included."""
    judged = 0
    for (prior, hit, alarm), truth in VALUED:
        clears = (10 ** alarm[1] - alarm[0], alarm[1])
        test = {"sensitivity": number(hit), "specificity": number(clears), "prevalence": number(prior)}
        for claim in (float(truth), float(truth * Fraction(10009, 10000)), float(truth * Fraction(9989, 10000)), 0.0,
                      float(truth / 10)):
            if claim > 1:
                continue
            judged += 1
            mine = P.verify_predictive_value(dict(test, claimed_predictive_value=claim))
            assert mine.status == bayes(prior, hit, alarm, claim).status, (prior, hit, alarm, claim, mine.status)
    assert judged >= 1500
