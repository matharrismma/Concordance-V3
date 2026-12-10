"""WHAT A TEST RESULT MEANS (verifiers.probability.verify_predictive_value, 2026-12-05).

A test is published by its sensitivity and its specificity. Neither says what a result means for the person tested:
that takes the prevalence among the people being tested. The check works the value of a positive (or a negative)
result from the three, judges a claim against it, and answers with the count of people behind it. A claim carried
from one group to another is refuted; a claim sent without one of the three stays open and the missing fact is asked
for; the three sent without a claim are answered and nothing is judged.

The truth here never comes from the formula the check uses. It comes from COUNTING PEOPLE: a crowd large enough
that every group in it is a whole number, split by whole-number arithmetic alone. Worked cases: the textbook one
(sensitivity 0.99, specificity 0.95, prevalence 0.01: one in six), the mammography one of the teaching literature
(0.8, a false-alarm rate of 0.096, prevalence 0.01: 25 in 322), and a published aid whose figures are 0.71 and 0.807.
"""
from __future__ import annotations

import math
import random
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction

import pytest

from concordance_core import domain_resolver, schema
from concordance_core.config import EngineConfig
from concordance_core.derivation import _reduce_domain_results, verify_derivation
from concordance_core.mcp.server import _call_tool
from concordance_core.verifiers import probability as P

NAME = "probability.predictive_value"
TEXTBOOK = {"sensitivity": 0.99, "specificity": 0.95, "prevalence": 0.01}
AID = {"sensitivity": 0.71, "specificity": 0.807}
CLINIC, EVERYONE = 0.465, 0.0322            # the share with the condition where the aid was studied, and among all


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def check(**pv):
    return P.verify_predictive_value(pv)


def derive(pv):
    r = verify_derivation([{"id": "a", "domain": "probability", "spec": {"PROB_VERIFY": pv}}])
    return r, r["trail"][0]


# ── the truth, by counting people ────────────────────────────────────────────────────────────────────
def counted(sens, spec, prev, result="positive"):
    """The value of a result, by counting. Each figure is (whole number, decimal places): 0.807 is (807, 3). In a crowd
    of 10**(all the places) people every group is a whole number of people. None where nobody gets that result."""
    (s, ds), (c, dc), (p, dp) = sens, spec, prev
    have = p * 10 ** (ds + dc)
    clear = (10 ** dp - p) * 10 ** (ds + dc)
    found, cleared = have * s // 10 ** ds, clear * c // 10 ** dc
    assert found * 10 ** ds == have * s and cleared * 10 ** dc == clear * c          # whole people, nothing dropped
    missed, alarms = have - found, clear - cleared
    assert found + missed + cleared + alarms == 10 ** (ds + dc + dp)
    if result == "positive":
        return Fraction(found, found + alarms) if found + alarms else None
    return Fraction(cleared, cleared + missed) if cleared + missed else None


def number(figure):
    """The figure as a caller sends it: a JSON number."""
    whole, places = figure
    return whole / 10 ** places


def _figure(rng):
    places = rng.randint(1, 6)
    roll = rng.random()
    whole = 0 if roll < 0.04 else 10 ** places if roll < 0.08 else rng.randint(0, 10 ** places)
    return whole, places


def family(seed, n):
    rng = random.Random(seed)
    return [(_figure(rng), _figure(rng), _figure(rng)) for _ in range(n)]


FAMILY = family(20261205, 400)


def test_the_counting_agrees_with_the_cases_worked_by_hand():
    assert counted((99, 2), (95, 2), (1, 2)) == Fraction(1, 6)
    assert counted((8, 1), (904, 3), (1, 2)) == Fraction(25, 322)
    assert counted((99, 2), (95, 2), (1, 2), "negative") == Fraction(9405, 9406)
    assert counted((0, 1), (1, 0), (3, 1)) is None and counted((1, 0), (0, 1), (3, 1), "negative") is None


@pytest.mark.parametrize("result", ["positive", "negative"])
def test_the_value_is_the_counted_one_to_the_last_bit(result):
    """Over the generated family the value handed back is the counted share rounded once, and nothing looser."""
    judged = 0
    for sens, spec, prev in FAMILY:
        truth = counted(sens, spec, prev, result)
        pv = {"sensitivity": number(sens), "specificity": number(spec), "prevalence": number(prev), "test_result": result}
        if truth is None:
            assert check(**pv).status == "ERROR" and check(claimed_predictive_value=0.5, **pv).status == "ERROR"
            continue
        judged += 1
        r = check(claimed_predictive_value=float(truth), **pv)
        assert r.status == "CONFIRMED", (pv, r.detail)
        assert r.data["actual_predictive_value"] == float(truth)
        assert r.data[result + "_predictive_value"] == float(truth)
        other = counted(sens, spec, prev, "negative" if result == "positive" else "positive")
        assert r.data[("negative" if result == "positive" else "positive") + "_predictive_value"] == \
            (None if other is None else float(other))
        assert check(**pv).data["actual_predictive_value"] == float(truth)           # the same with no claim sent
    assert judged >= 380


@pytest.mark.parametrize("result", ["positive", "negative"])
def test_a_claim_is_inside_one_part_in_a_thousand_and_outside_past_it(result):
    """The window is a share of the value itself. Truth by counting: 0 false claims confirmed, 0 true ones refuted."""
    inside = outside = 0
    for sens, spec, prev in FAMILY:
        truth = counted(sens, spec, prev, result)
        if truth is None:
            continue
        pv = {"sensitivity": number(sens), "specificity": number(spec), "prevalence": number(prev), "test_result": result}
        for parts, want in ((0, "CONFIRMED"), (9, "CONFIRMED"), (-9, "CONFIRMED"), (11, "MISMATCH"), (-11, "MISMATCH")):
            claim = truth * (1 + Fraction(parts, 10000))
            if claim > 1 or (truth == 0 and parts):
                continue
            r = check(claimed_predictive_value=float(claim), **pv)
            assert r.status == want, (pv, float(truth), float(claim), r.detail)
            inside, outside = inside + (want == "CONFIRMED"), outside + (want == "MISMATCH")
            if want == "MISMATCH":
                assert r.data["counterexample"]["recomputed"] == float(truth)
    assert inside >= 1000 and outside >= 600


def _written(value, figures, shift=0):
    """The value written to that many figures (rounded half to even on the exact value), moved by `shift` units in
    the last place written."""
    with localcontext() as ctx:
        ctx.prec = 80
        d = Decimal(value.numerator) / Decimal(value.denominator)
        unit = Decimal(1).scaleb(d.adjusted() - figures + 1)
        return format(d.quantize(unit, rounding=ROUND_HALF_EVEN) + shift * unit, "f")


@pytest.mark.parametrize("figures", [2, 3, 4, 6])
def test_a_claim_sent_as_written_is_judged_to_the_figures_it_states(figures):
    """The value rounded to the figures written is right; two units away in the last place written it is wrong."""
    right = wrong = 0
    for sens, spec, prev in FAMILY[:200]:
        truth = counted(sens, spec, prev)
        if not truth:
            continue
        pv = {"sensitivity": number(sens), "specificity": number(spec), "prevalence": number(prev)}
        text = _written(truth, figures)
        if float(text) <= 1:
            r = check(claimed_predictive_value=float(text), claimed_literal=text, **pv)
            assert r.status == "CONFIRMED", (pv, float(truth), text, r.detail)
            right += 1
        for shift in (2, -2):
            off = _written(truth, figures, shift)
            if 0 < float(off) <= 1:
                r = check(claimed_predictive_value=float(off), claimed_literal=off, **pv)
                assert r.status == "MISMATCH", (pv, float(truth), off, r.detail)
                wrong += 1
    assert right >= 150 and wrong >= 250


# ── the worked cases ─────────────────────────────────────────────────────────────────────────────────
def test_the_textbook_case_is_one_in_six():
    r = check(claimed_predictive_value=0.1667, **TEXTBOOK)
    assert r.status == "CONFIRMED" and r.name == NAME
    assert r.data["positive_predictive_value"] == float(Fraction(1, 6))
    assert r.data["negative_predictive_value"] == float(Fraction(9405, 9406))
    assert r.data["share_testing_positive"] == pytest.approx(0.0594)
    assert check(claimed_predictive_value=0.99, **TEXTBOOK).status == "MISMATCH"       # the sensitivity is not it
    assert check(claimed_predictive_value=0.95, **TEXTBOOK).status == "MISMATCH"       # nor the specificity


def test_the_mammography_case_is_25_in_322():
    case = {"sensitivity": 0.8, "specificity": 0.904, "prevalence": 0.01}
    assert check(claimed_predictive_value=0.0776, **case).data["actual_predictive_value"] == float(Fraction(25, 322))
    assert check(claimed_predictive_value=0.0776, **case).status == "CONFIRMED"
    assert check(claimed_predictive_value=0.8, **case).status == "MISMATCH"            # the answer most often given


def test_a_value_carried_from_one_group_to_another_is_refuted():
    """Right where it was measured, wrong for everyone: the same test, the same result, another prevalence."""
    assert check(claimed_predictive_value=0.762, prevalence=CLINIC, **AID).status == "CONFIRMED"
    assert check(claimed_predictive_value=0.109, prevalence=EVERYONE, **AID).status == "CONFIRMED"
    r = check(claimed_predictive_value=0.762, prevalence=EVERYONE, **AID)
    assert r.status == "MISMATCH"
    assert r.data["counterexample"]["recomputed"] == float(counted((71, 2), (807, 3), (322, 4)))
    assert check(claimed_predictive_value=0.109, prevalence=CLINIC, **AID).status == "MISMATCH"


def test_a_negative_result_is_read_when_it_is_asked_for():
    truth = counted((71, 2), (807, 3), (322, 4), "negative")
    r = check(claimed_predictive_value=0.988, prevalence=EVERYONE, test_result="negative", **AID)
    assert r.status == "CONFIRMED" and r.data["test_result"] == "negative"
    assert r.data["actual_predictive_value"] == float(truth) == r.data["negative_predictive_value"]
    assert check(claimed_predictive_value=0.109, prevalence=EVERYONE, test_result="negative", **AID).status == "MISMATCH"
    assert check(claimed_predictive_value=0.988, prevalence=EVERYONE, **AID).status == "MISMATCH"   # positive is the default


@pytest.mark.parametrize("said", ["negative", "Negative", " NEGATIVE ", "negative\n"])
def test_the_result_is_read_whatever_its_case_or_the_blanks_round_it(said):
    assert check(claimed_predictive_value=0.988, prevalence=EVERYONE, test_result=said, **AID).status == "CONFIRMED"


@pytest.mark.parametrize("said", ["positive", " Positive", None])
def test_a_positive_result_is_the_default(said):
    r = check(claimed_predictive_value=0.109, prevalence=EVERYONE, test_result=said, **AID)
    assert r.status == "CONFIRMED" and r.data["test_result"] == "positive"


@pytest.mark.parametrize("said", ["pos", "", "both", "positive or negative", 1, 0, True, False, ["positive"], {"positive": 1}])
def test_any_other_result_is_refused(said):
    r = check(claimed_predictive_value=0.109, prevalence=EVERYONE, test_result=said, **AID)
    assert r.status == "ERROR" and r.detail == 'test_result must be "positive" or "negative"'
    assert check(prevalence=EVERYONE, test_result=said, **AID).status == "ERROR"                  # with no claim too
    assert check(claimed_predictive_value=0.109, test_result=said, **AID).status == "ERROR"       # and a figure missing


# ── the window ───────────────────────────────────────────────────────────────────────────────────────
RARE = {"sensitivity": 0.99, "specificity": 0.999, "prevalence": 0.0000001}       # the value is about one in 10,000


def test_no_flat_floor_stands_under_a_small_value():
    """A window that does not shrink with the value confirms nought, and ten times the value, for a rare condition."""
    truth = counted((99, 2), (999, 3), (1, 7))
    assert 0.00009 < truth < 0.0001
    assert check(claimed_predictive_value=float(truth), **RARE).status == "CONFIRMED"
    for claim in (0, 0.0, float(truth) / 2, float(truth) * 2, float(truth) * 10, 0.0001, 0.00009, float(truth) * 1.002):
        r = check(claimed_predictive_value=claim, **RARE)
        assert r.status == "MISMATCH", (claim, r.detail)
    assert check(claimed_predictive_value=float(truth) * 1.0005, **RARE).status == "CONFIRMED"


def test_at_a_value_of_nought_only_nought_is_inside():
    never = {"sensitivity": 0, "specificity": 0.8, "prevalence": 0.3}          # the test finds no one who has it
    assert check(claimed_predictive_value=0, **never).status == "CONFIRMED"
    assert check(claimed_predictive_value=0, **never).data["actual_predictive_value"] == 0.0
    for claim in (1e-300, 1e-12, 0.0001, 0.3, 1):
        assert check(claimed_predictive_value=claim, **never).status == "MISMATCH"
    nobody = {"sensitivity": 0.9, "specificity": 0.8, "prevalence": 0}        # no one tested has it
    assert check(claimed_predictive_value=0, **nobody).status == "CONFIRMED"
    assert check(claimed_predictive_value=1e-9, **nobody).status == "MISMATCH"
    assert check(claimed_predictive_value=1, test_result="negative", **nobody).status == "CONFIRMED"


def test_a_test_that_clears_everyone_without_the_condition_is_never_wrong_when_positive():
    sure = {"sensitivity": 0.5, "specificity": 1, "prevalence": 0.001}
    assert check(claimed_predictive_value=1, **sure).status == "CONFIRMED"
    assert check(claimed_predictive_value=1, **sure).data["actual_predictive_value"] == 1.0
    assert check(claimed_predictive_value=0.9995, **sure).status == "CONFIRMED"
    assert check(claimed_predictive_value=0.998, **sure).status == "MISMATCH"


def test_a_caller_may_tighten_the_window_and_never_loosen_it():
    truth = float(Fraction(1, 6))
    near = truth * 1.0005
    assert check(claimed_predictive_value=near, **TEXTBOOK).status == "CONFIRMED"
    assert check(claimed_predictive_value=near, tolerance_relative=1e-4, **TEXTBOOK).status == "MISMATCH"
    assert check(claimed_predictive_value=near, tolerance_relative=1e-3, **TEXTBOOK).status == "CONFIRMED"
    far = truth * 1.01
    for loose in (0.5, 1, 100, "0.5", -0.5):
        assert check(claimed_predictive_value=far, tolerance_relative=loose, **TEXTBOOK).status == "MISMATCH"
    assert check(claimed_predictive_value=truth, tolerance_relative=0, **TEXTBOOK).status == "CONFIRMED"
    assert check(claimed_predictive_value=math.nextafter(truth, 1), tolerance_relative=0, **TEXTBOOK).status == "MISMATCH"
    r = check(claimed_predictive_value=truth, tolerance_relative=float("nan"), **TEXTBOOK)
    assert r.status != "CONFIRMED"                                                 # no window is no confirmation


def test_the_band_is_a_thousandth_of_the_value_each_side():
    band = check(claimed_predictive_value=0.1667, **TEXTBOOK).data["band"]
    truth = float(Fraction(1, 6))
    assert band["actual"] == truth and band["what"] == "predictive_value"
    assert band["tolerance"] == pytest.approx(truth / 1000, rel=1e-12)
    assert band["low"] == pytest.approx(truth * 0.999, rel=1e-12) and band["high"] == pytest.approx(truth * 1.001, rel=1e-12)


def test_a_claim_as_written_sets_its_own_window():
    case = {"sensitivity": 0.8, "specificity": 0.904, "prevalence": 0.01}            # 25 in 322 is 0.07764
    assert check(claimed_predictive_value=0.078, **case).status == "MISMATCH"         # a number alone: a thousandth
    assert check(claimed_predictive_value=0.078, claimed_literal="0.078", **case).status == "CONFIRMED"   # two figures
    assert check(claimed_predictive_value=0.08, claimed_literal="0.08", **case).status == "MISMATCH"      # one: exact
    assert check(claimed_predictive_value=0.08, claimed_literal="0.08", hedged=True, **case).status == "CONFIRMED"
    assert check(claimed_predictive_value=0.07, claimed_literal="0.07", hedged=True, **case).status == "MISMATCH"
    assert check(claimed_predictive_value=0.079, claimed_literal="0.079", **case).status == "MISMATCH"
    # a literal that is not the claim's own can only narrow
    assert check(claimed_predictive_value=0.078, claimed_literal="0.5", **case).status == "MISMATCH"
    assert check(claimed_predictive_value=0.0776, claimed_literal="0.5", **case).status == "MISMATCH"
    r = check(claimed_predictive_value=0.078, claimed_literal="0.078", **case)
    assert r.data["stated_literal"] == "0.078" and r.data["stated_sigfigs"] == 2


@pytest.mark.parametrize("hedged", ["perhaps", 1, 0, [], "about"])
def test_a_hedge_that_is_no_yes_or_no_is_refused(hedged):
    r = check(claimed_predictive_value=0.078, claimed_literal="0.078", hedged=hedged,
              sensitivity=0.8, specificity=0.904, prevalence=0.01)
    assert r.status == "ERROR" and "hedged must be true or false" in r.detail


def test_a_specificity_close_to_one_loses_nothing():
    """In doubles 1 - 0.999999999999 is off in its fifth figure, and the value with it. The check works in whole
    numbers, so the counted value is confirmed with no window at all, and one a billionth away is refuted."""
    sens, spec, prev = (1, 0), (999999999999, 12), (1, 9)
    truth = counted(sens, spec, prev)
    doubles = (1.0 * 1e-9) / (1.0 * 1e-9 + (1 - 0.999999999999) * (1 - 1e-9))
    assert abs(doubles - float(truth)) > 1e-9 * float(truth)                   # what plain doubles would have said
    pv = {"sensitivity": 1, "specificity": 0.999999999999, "prevalence": 1e-9}
    r = check(claimed_predictive_value=float(truth), tolerance_relative=0, **pv)
    assert r.status == "CONFIRMED" and r.data["actual_predictive_value"] == float(truth)
    assert check(claimed_predictive_value=doubles, tolerance_relative=1e-9, **pv).status == "MISMATCH"


# ── what is sent ─────────────────────────────────────────────────────────────────────────────────────
FIELDS = ("sensitivity", "specificity", "prevalence", "claimed_predictive_value")
FULL = dict(TEXTBOOK, claimed_predictive_value=0.1667)


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("bad", [True, False, "abc", "", "71%", [0.5], {"v": 0.5}, float("nan"), float("inf"),
                                 float("-inf"), "nan", "inf", 10 ** 400, b"0.5", (0.5,)])
def test_a_figure_that_is_no_number_is_refused_by_name(field, bad):
    r = check(**dict(FULL, **{field: bad}))
    assert r.status == "ERROR" and r.detail == f"{field} must be a number from 0 to 1 (0.71 for 71%)"


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("bad,tail", [
    (71, ": send 0.71 for 71%"), (80.7, ": send 0.807 for 80.7%"), (100, ": send 1 for 100%"), ("71", ": send 0.71 for 71%"),
    (1.5, ": send 0.015 for 1.5%"), (1.0000001, ": send 0.010000001 for 1.0000001%"), (101, ""), (1e9, ""),
    (-0.1, ""), (-71, ""), (-1e-300, "")])
def test_a_figure_that_is_no_share_is_refused_with_what_to_send(field, bad, tail):
    r = check(**dict(FULL, **{field: bad}))
    assert r.status == "ERROR"
    assert r.detail == f"{field} must be a share from 0 to 1, and {float(bad):.12g} is outside that{tail}"


def test_a_percentage_above_one_is_never_read_as_a_share():
    as_percent = dict(sensitivity=99, specificity=95, prevalence=3.2, claimed_predictive_value=16.67)
    assert check(**as_percent).status == "ERROR"
    for field in FIELDS:                                   # one figure in percent beside three shares
        assert check(**dict(FULL, **{field: as_percent[field]})).status == "ERROR"


def test_a_figure_of_one_or_less_is_a_share_and_the_reply_shows_how_it_was_read():
    """THE LIMIT: 1 sent for "1%" cannot be told from a share of 1, so it is read as written, and the count of people
    in the reply shows the reading (everyone tested has the condition)."""
    r = check(sensitivity=0.99, specificity=0.95, prevalence=1, claimed_predictive_value=0.1667)
    assert r.status == "MISMATCH" and r.data["actual_predictive_value"] == 1.0 and r.data["prevalence"] == 1.0
    assert r.data["in_words"].startswith("Of 1,000 people tested, 1,000 have the condition and ")
    r = check(sensitivity=0.99, specificity=0.95, prevalence=0.5)
    assert r.data["in_words"].startswith("Of 1,000 people tested, 500 have the condition and ")


@pytest.mark.parametrize("field", FIELDS[:3])
def test_a_number_sent_as_text_is_the_number(field):
    assert check(**dict(FULL, **{field: str(FULL[field])})).data == check(**FULL).data
    assert check(**dict(FULL, **{field: f" {FULL[field]} "})).status == "CONFIRMED"


def test_a_whole_number_nought_or_one_is_a_share():
    assert check(sensitivity=1, specificity=1, prevalence=0.5, claimed_predictive_value=1).status == "CONFIRMED"
    assert check(sensitivity=1.0, specificity=0, prevalence=0.25, claimed_predictive_value=0.25).status == "CONFIRMED"
    assert check(sensitivity="1", specificity="0", prevalence="0.25", claimed_predictive_value="0.25").status == "CONFIRMED"


# ── where there is no value to give ──────────────────────────────────────────────────────────────────
NOBODY_POSITIVE = [dict(sensitivity=0, specificity=1, prevalence=0.3), dict(sensitivity=0.9, specificity=1, prevalence=0),
                   dict(sensitivity=0, specificity=0.5, prevalence=1), dict(sensitivity=0, specificity=1, prevalence=0),
                   dict(sensitivity=0, specificity=1, prevalence=1)]
NOBODY_NEGATIVE = [dict(sensitivity=1, specificity=0, prevalence=0.3), dict(sensitivity=0.9, specificity=0, prevalence=0),
                   dict(sensitivity=1, specificity=0.5, prevalence=1), dict(sensitivity=1, specificity=0, prevalence=0),
                   dict(sensitivity=1, specificity=0, prevalence=1)]


@pytest.mark.parametrize("result,cases", [("positive", NOBODY_POSITIVE), ("negative", NOBODY_NEGATIVE)])
def test_a_result_nobody_gets_has_no_value_and_that_is_no_verdict(result, cases):
    for case in cases:
        for claim in (0, 0.5, 1, None):
            r = check(test_result=result, claimed_predictive_value=claim, **case)
            assert r.status == "ERROR", (case, claim, r.detail)
            assert r.detail == f"with these figures nobody tests {result}, so a {result} result has no meaning to give"


def test_the_other_result_of_such_a_test_is_still_read():
    silent = dict(sensitivity=0, specificity=1, prevalence=0.3)                # nobody tests positive
    r = check(test_result="negative", claimed_predictive_value=0.7, **silent)
    assert r.status == "CONFIRMED" and r.data["positive_predictive_value"] is None
    loud = dict(sensitivity=1, specificity=0, prevalence=0.3)                  # everybody tests positive
    r = check(claimed_predictive_value=0.3, **loud)
    assert r.status == "CONFIRMED" and r.data["negative_predictive_value"] is None


# ── a claim the facts sent do not settle ─────────────────────────────────────────────────────────────
def test_a_claim_sent_without_the_prevalence_stays_open_and_the_prevalence_is_asked_for():
    r = check(claimed_predictive_value=0.762, **AID)
    assert r.status == "NOT_APPLICABLE"
    assert r.detail == ("a predictive value is not settled without the prevalence: claimed 0.762 is neither confirmed "
                        "nor refuted. Missing: prevalence")
    assert r.data["need"] == "prevalence"
    assert r.data["framing_question"] == "What share of the people being tested have the condition?"
    assert r.data["limit"] == {"what": "predictive_value", "at_least": 0.0, "at_most": 1.0,
                               "holds_for": "every test and every prevalence"}
    assert r.data["claimed_predictive_value"] == 0.762 and r.data["test_result"] == "positive"
    assert "actual_predictive_value" not in r.data


@pytest.mark.parametrize("sent,need,ask", [
    (dict(sensitivity=0.7, prevalence=0.1), "specificity", "What share of those without the condition does the test clear?"),
    (dict(specificity=0.7, prevalence=0.1), "sensitivity", "What share of those with the condition does the test find?"),
    (dict(prevalence=0.1), "sensitivity with specificity",
     "What share of those with the condition does the test find; what share of those without the condition does the "
     "test clear?"),
    (dict(), "sensitivity with specificity with prevalence",
     "What share of those with the condition does the test find; what share of those without the condition does the "
     "test clear; what share of the people being tested have the condition?"),
])
def test_each_missing_figure_is_asked_for_by_name(sent, need, ask):
    r = check(claimed_predictive_value=0.3, **sent)
    assert r.status == "NOT_APPLICABLE" and r.data["need"] == need and r.data["framing_question"] == ask
    assert set(need.replace(" with ", " ").split()) == {f for f in FIELDS[:3] if f not in sent}
    assert isinstance(r.data["limit"], dict)


def test_what_was_sent_is_still_held_to_being_a_share_when_a_figure_is_missing():
    assert check(claimed_predictive_value=76.2, **AID).status == "ERROR"
    assert check(claimed_predictive_value=0.762, sensitivity=71, specificity=0.807).status == "ERROR"
    assert check(claimed_predictive_value=0.762, sensitivity=0.71, specificity="high").status == "ERROR"


def test_the_example_sent_back_is_a_true_packet_that_shows_what_was_asked_for():
    for r in (check(claimed_predictive_value=0.762, **AID), check(prevalence=EVERYONE, **AID), check(claimed_predictive_value=0.3)):
        example = r.data["example"]
        assert set(example) >= set(r.data["need"].replace(" with ", " ").split())
        assert check(**example).status == "CONFIRMED"
    for ask in (dict(prevalence=EVERYONE, **AID), dict(claimed_predictive_value=0.762, **AID)):
        one = check(**ask).data["example"]
        one["prevalence"] = 0.5
        assert check(**ask).data["example"]["prevalence"] == 0.01               # a copy each time, of either ask


def test_an_open_claim_keeps_its_step_from_confirmed_beside_another_checks_confirmation():
    bayes = {"p_a": 0.01, "p_b_given_a": 0.99, "p_b_given_not_a": 0.05, "claimed_p_a_given_b": 0.1667}
    assert derive(bayes)[0]["verdict"] == "HOLDS"                              # the control: alone it holds
    r, t = derive(dict(bayes, claimed_predictive_value=0.762, **AID))
    assert r["verdict"] == "INCOMPLETE" and t["status"] == "NOT_APPLICABLE" and not r.get("seal")
    assert t["guidance"]["need"] == "prevalence"
    reduced = _reduce_domain_results(P.run({"PROB_VERIFY": dict(bayes, claimed_predictive_value=0.762, **AID)}))
    assert reduced["status"] == "NOT_APPLICABLE"
    # a refutation beside it outranks it, and so does a figure that is no share
    assert derive(dict(bayes, claimed_p_a_given_b=0.5, claimed_predictive_value=0.762, **AID))[0]["verdict"] == "BROKEN"
    assert derive(dict(bayes, claimed_predictive_value=76.2, **AID))[0]["verdict"] not in ("HOLDS", "BROKEN", "INCOMPLETE")


# ── the three figures and no claim ───────────────────────────────────────────────────────────────────
def test_with_no_claim_the_result_is_read_and_nothing_is_judged():
    r = check(prevalence=EVERYONE, **AID)
    assert r.status == "NOT_APPLICABLE"
    assert r.detail == ("no claimed_predictive_value was sent, so nothing was judged. Of those who test positive, 10.9% "
                        "have the condition")
    assert r.data["actual_predictive_value"] == float(counted((71, 2), (807, 3), (322, 4)))
    assert r.data["need"] == "claimed_predictive_value" and "limit" not in r.data and "band" not in r.data
    assert r.data["framing_question"] == ("What is a positive result claimed to mean: what share of those who test "
                                          "positive have the condition?")
    r = check(prevalence=EVERYONE, test_result="negative", **AID)
    assert r.detail == ("no claimed_predictive_value was sent, so nothing was judged. Of those who test negative, 98.8% "
                        "do not have the condition")
    assert r.data["framing_question"] == ("What is a negative result claimed to mean: what share of those who test "
                                          "negative do not have the condition?")


def test_nothing_claimed_is_nothing_open():
    """The three figures beside another check's true claim leave that claim's verdict as it was."""
    bayes = {"p_a": 0.01, "p_b_given_a": 0.99, "p_b_given_not_a": 0.05, "claimed_p_a_given_b": 0.1667}
    assert derive(dict(bayes, prevalence=EVERYONE, **AID))[0]["verdict"] == "HOLDS"
    assert derive(dict(bayes, claimed_p_a_given_b=0.5, prevalence=EVERYONE, **AID))[0]["verdict"] == "BROKEN"


def test_the_question_reaches_the_top_of_the_reply():
    r, t = derive(dict(prevalence=EVERYONE, **AID))
    assert r["verdict"] == "INCOMPLETE" and t["status"] == "NOT_APPLICABLE" and not r.get("seal")
    assert r["asks"] == [{"step": "a", "need": "claimed_predictive_value",
                          "framing_question": t["guidance"]["framing_question"],
                          "example": {"sensitivity": 0.99, "specificity": 0.95, "prevalence": 0.01,
                                      "claimed_predictive_value": 0.1667}}]
    r, t = derive(dict(claimed_predictive_value=0.762, **AID))
    assert r["verdict"] == "INCOMPLETE" and [a["need"] for a in r["asks"]] == ["prevalence"]


# ── the count of people behind the value ─────────────────────────────────────────────────────────────
def test_the_reply_says_the_value_in_people():
    r = check(claimed_predictive_value=0.109, prevalence=EVERYONE, **AID)
    assert r.data["in_words"] == (
        "Of 1,000 people tested, 32.2 have the condition and 22.9 of them test positive; 968 do not have it and 187 of "
        "them test positive as well. So 22.9 of the 210 who test positive have the condition: 10.9%")
    r = check(claimed_predictive_value=0.988, prevalence=EVERYONE, test_result="negative", **AID)
    assert r.data["in_words"] == (
        "Of 1,000 people tested, 968 do not have the condition and 781 of them test negative; 32.2 have it and 9.34 of "
        "them test negative as well. So 781 of the 790 who test negative do not have the condition: 98.8%")
    assert check(claimed_predictive_value=0.1667, **TEXTBOOK).data["in_words"] == (
        "Of 1,000 people tested, 10 have the condition and 9.9 of them test positive; 990 do not have it and 49.5 of "
        "them test positive as well. So 9.9 of the 59.4 who test positive have the condition: 16.7%")


def test_the_words_are_the_same_whatever_is_claimed():
    told = {check(claimed_predictive_value=claim, prevalence=EVERYONE, **AID).data["in_words"] for claim in (0.109, 0.762, 0, 1)}
    assert told == {check(prevalence=EVERYONE, **AID).data["in_words"]}


def test_a_rare_condition_is_counted_in_a_crowd_large_enough_to_hold_ten_who_have_it():
    r = check(sensitivity=0.99, specificity=0.999, prevalence=0.0001)
    assert r.data["of_people"]["tested"] == 100_000 and r.data["of_people"]["with_condition"] == 10
    assert r.data["in_words"] == (
        "Of 100,000 people tested, 10 have the condition and 9.9 of them test positive; 99,990 do not have it and 100 "
        "of them test positive as well. So 9.9 of the 110 who test positive have the condition: 9.01%")
    common = check(sensitivity=0.99, specificity=0.999, prevalence=0.9999).data["of_people"]
    assert common["tested"] == 100_000 and common["without_condition"] == 10          # the rarer group, either way
    assert check(sensitivity=0.5, specificity=0.5, prevalence=0.01).data["of_people"]["tested"] == 1000
    assert check(sensitivity=0.5, specificity=0.5, prevalence=0.009).data["of_people"]["tested"] == 10_000
    assert check(sensitivity=0.5, specificity=0.5, prevalence=1e-12).data["of_people"]["tested"] == 10 ** 9   # and no larger
    none = check(sensitivity=0.9, specificity=0.8, prevalence=0)
    assert none.data["of_people"]["tested"] == 1000
    assert none.data["in_words"] == (
        "Of 1,000 people tested, 0 have the condition and 0 of them test positive; 1,000 do not have it and 200 of them "
        "test positive as well. So 0 of the 200 who test positive have the condition: 0%")


def test_the_groups_counted_are_the_crowd_and_the_value_is_their_ratio():
    for sens, spec, prev in FAMILY[:150]:
        if counted(sens, spec, prev) is None:
            continue
        r = check(sensitivity=number(sens), specificity=number(spec), prevalence=number(prev))
        of = r.data["of_people"]
        crowd = of["tested"]
        assert crowd in [10 ** k for k in range(3, 10)]
        rarer = min(of["with_condition"], of["without_condition"])
        assert rarer == 0 or rarer >= 10 * (1 - 1e-12) or crowd == 10 ** 9
        assert rarer == 0 or crowd == 1000 or rarer < 100 * (1 + 1e-12)               # and the smallest such crowd
        assert of["with_condition"] + of["without_condition"] == pytest.approx(crowd, rel=1e-12)
        assert of["true_positives"] + of["false_negatives"] == pytest.approx(of["with_condition"], rel=1e-9, abs=1e-9)
        assert of["true_negatives"] + of["false_positives"] == pytest.approx(of["without_condition"], rel=1e-9, abs=1e-9)
        positives = of["true_positives"] + of["false_positives"]
        assert r.data["share_testing_positive"] == pytest.approx(positives / crowd, rel=1e-9, abs=1e-15)
        assert r.data["positive_predictive_value"] == pytest.approx(of["true_positives"] / positives, rel=1e-9)
        assert of["with_condition"] == pytest.approx(number(prev) * crowd, rel=1e-12)
        assert of["true_positives"] == pytest.approx(number(sens) * number(prev) * crowd, rel=1e-9, abs=1e-12)
        assert of["true_negatives"] == pytest.approx(number(spec) * (1 - number(prev)) * crowd, rel=1e-9, abs=1e-12)


@pytest.mark.parametrize("count,said", [
    (Fraction(0), "0"), (Fraction(10), "10"), (Fraction(99990), "99,990"), (Fraction(1000000), "1,000,000"),
    (Fraction(322, 10), "32.2"), (Fraction(22862, 1000), "22.9"), (Fraction(9338, 1000), "9.34"), (Fraction(9999, 100), "100"),
    (Fraction(1867854, 10000), "187"), (Fraction(2096474, 10000), "210"), (Fraction(1001, 10), "100"),
    (Fraction(12345678, 10), "1,234,568"), (Fraction(1, 100), "0.01"), (Fraction(1, 3), "0.333"),
    (Fraction(9997, 10), "1,000"), (Fraction(9994, 10), "999"), (Fraction(9996, 100), "100")])
def test_a_number_of_people_is_written_whole_from_a_hundred_up_and_to_three_figures_below(count, said):
    assert P._people(count) == said


def test_the_reply_carries_the_figures_it_was_sent_and_the_rule():
    r = check(claimed_predictive_value=0.109, prevalence=EVERYONE, **AID)
    assert (r.data["sensitivity"], r.data["specificity"], r.data["prevalence"]) == (0.71, 0.807, EVERYONE)
    assert r.data["claimed_predictive_value"] == 0.109 and r.data["test_result"] == "positive"
    assert "sensitivity * prevalence" in r.data["formula"] and "(1 - specificity)" in r.data["formula"]
    assert r.detail.startswith("predictive_value = 0.10905; claim inside [")


# ── beside the plain Bayes check ─────────────────────────────────────────────────────────────────────
def test_it_agrees_with_bayes_rule_where_bayes_rule_has_no_floor_to_stand_on():
    """The same question put to probability.bayes: the same verdict for a claim well inside or well outside."""
    agreed = 0
    for sens, spec, prev in FAMILY[:200]:
        truth = counted(sens, spec, prev)
        if truth is None or truth < Fraction(1, 5):
            continue
        for claim in (float(truth), float(truth * Fraction(1002, 1000)), float(truth * Fraction(998, 1000)),
                      float(truth) * 0.5):
            if claim > 1:
                continue
            mine = check(sensitivity=number(sens), specificity=number(spec), prevalence=number(prev),
                         claimed_predictive_value=claim)
            bayes = P.verify_bayes({"p_a": number(prev), "p_b_given_a": number(sens),
                                    "p_b_given_not_a": 1 - number(spec), "claimed_p_a_given_b": claim})
            assert mine.status == bayes.status, (sens, spec, prev, claim)
            agreed += 1
    assert agreed >= 200


# ── how it is reached ────────────────────────────────────────────────────────────────────────────────
def test_the_dispatcher_runs_it_on_a_claim_or_on_the_three_figures():
    ran = lambda pv: [r.name for r in P.run({"PROB_VERIFY": pv})]  # noqa: E731
    assert ran(FULL) == [NAME]
    assert ran(TEXTBOOK) == [NAME]                                              # no claim: answered, nothing judged
    assert ran({"claimed_predictive_value": 0.3}) == [NAME]                     # a claim alone: open
    assert ran(dict(AID, claimed_predictive_value=0.3)) == [NAME]
    for part in (AID, {"prevalence": 0.1}, {"sensitivity": 0.7}, {"test_result": "negative"}, {}):
        assert ran(part) == ["probability"]                                     # neither: not this check's
    both = dict(FULL, p_a=0.01, p_b_given_a=0.99, p_b_given_not_a=0.05, claimed_p_a_given_b=0.1667)
    assert ran(both) == ["probability.bayes", NAME]
    assert [r.status for r in P.run({"PROB_VERIFY": both})] == ["CONFIRMED", "CONFIRMED"]


def test_the_function_alone_declines_what_is_not_its_own():
    for part in ({}, AID, {"prevalence": 0.1}, {"test_result": "negative"}, {"p_a": 0.5}):
        r = P.verify_predictive_value(part)
        assert r.status == "NOT_APPLICABLE" and r.data is None


def test_a_step_holds_breaks_or_is_left_open():
    assert derive(FULL)[0]["verdict"] == "HOLDS"
    assert derive(dict(AID, prevalence=CLINIC, claimed_predictive_value=0.762))[0]["verdict"] == "HOLDS"
    r, t = derive(dict(AID, prevalence=EVERYONE, claimed_predictive_value=0.762))
    assert r["verdict"] == "BROKEN" and t["status"] == "MISMATCH"
    r, t = derive(dict(AID, prevalence=EVERYONE, claimed_predictive_value=76.2))
    assert r["verdict"] not in ("HOLDS", "BROKEN") and t["status"] == "ERROR"
    assert "send 0.762 for 76.2%" in t["detail"]


def test_a_misspelt_field_is_named_with_the_one_it_is_near():
    C = EngineConfig()
    packet = {"sensitivity": 0.99, "specificity": 0.95, "prevalance": 0.01, "claimed_predictive_value": 0.1667}
    r = _call_tool("verify", {"steps": [{"id": "s", "domain": "probability", "spec": {"PROB_VERIFY": packet}}],
                              "seal": False}, C)
    assert r["verdict"] == "SCHEMA_ERROR" and r["problems"][0]["nearest"]["prevalance"] == ["prevalence"]
    r = _call_tool("verify", {"steps": [{"id": "s", "domain": "probability", "spec": {"PROB_VERIFY": dict(
        FULL, test_result="positive", tolerance_relative=1e-4, claimed_literal="0.1667", hedged=False)}}],
        "seal": False}, C)
    assert r["verdict"] == "HOLDS" and not r.get("seal")


def test_the_schema_lists_the_check_and_the_fields_a_claim_fills():
    s = schema.schema_for("probability")
    assert NAME in s["named_checks"] and "predictive_value" in s["checks"]
    fields = s["packet"]["properties"]
    fields = fields.get("PROB_VERIFY", {}).get("properties", fields)
    assert {"sensitivity", "specificity", "prevalence", "claimed_predictive_value", "test_result"} <= set(fields)
    assert not {"in_words", "of_people", "have", "tested", "need", "limit"} & set(fields)      # what it hands back


@pytest.mark.parametrize("text", [
    "positive predictive value of a screening test",
    "the predictive value of a positive result",
    "sensitivity and specificity of a screening test",
    "a test with sensitivity 0.99 and specificity 0.95 for a disease with prevalence 0.01",
])
def test_a_question_in_the_checks_own_words_is_routed_to_it(text):
    assert domain_resolver.resolve_domain(text)["decision"] == "probability"


@pytest.mark.parametrize("text", [
    "sensitivity analysis of the net present value",
    "positive charge on a capacitor plate",
    "receiver sensitivity in dBm",
    "prevalence of a word in a text",
    "predictive maintenance schedule for a pump",
    "screening a resume for keywords",
    "drug dosage for a 20 kg child at 15 mg per kg",
    "the value of x in 2x + 3 = 11",
])
def test_a_question_that_only_shares_a_word_with_it_is_not_routed_to_it(text):
    assert domain_resolver.resolve_domain(text)["decision"] != "probability"
