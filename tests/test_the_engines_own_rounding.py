"""NO STATED WINDOW REFUTES BELOW THE ARITHMETIC THAT CHECKS IT (verifiers.base, 2026-12-03).

A claim stated in words earns half a unit in its last stated place. Every check recomputes in doubles, so the value
the claim is compared with is itself a few parts in 2**52 from the true one, and two kinds of TRUE claim were refuted
by that: a value written to 15 or more figures, and a value at the very edge of its window at any number of figures
("1.1 x 1.05 is 1.15": the product is 1.155, exactly half a unit away). Three things answer it, each where it fits:

  - a claim the window would refute by less than the engine's own rounding is held, and the result says so
    (base.held_to_rounding: `rounding_allowance`, `band.rounding`, the confirmation's own words);
  - a check whose own value is looser than a double judges a refuted claim once more against the more exact value
    (base.judged_again: compound interest against P*exp(n*t*log1p(r/n)), molar mass against the unrounded sum);
  - mathematics asks its exact forms, at sixty digits, before it refutes (mathematics._within_exactly), so there a
    false claim is still refuted at any number of figures.

This rule changes only a refutation. The control in these tests switches it off on the same tree, together with the
rules that came after it (2026-12-04: a verdict the doubles gave is opened again both ways, in mathematics and then
in every check whose value is a product of powers; their files are test_the_doubles_are_asked_again.py and
test_product_law.py). Where that later rule can ask the exact forms the allowance no longer has the last word, so
the tests below that pin the allowance through a circle or a rectangle ask for it by the doubles alone. Every result here that differs is one that was MISMATCH and is not now.

The truth in the generated family comes from 50-digit decimals, never from the checks.
"""
from __future__ import annotations

import json
import math
import random
import sys
from decimal import ROUND_HALF_EVEN, Decimal, getcontext

import pytest

from concordance_core.config import EngineConfig
from concordance_core.mcp import server
from concordance_core.verifiers import base as B
from concordance_core.verifiers import (finance, geometry, mathematics, periodic_table, physical_constants, physics,
                                   product_law, scale_base, units)
from concordance_core.verifiers.base import (ROUNDING_EPS, band, confirm, held_to_rounding, judged_again, mismatch, na,
                                        rounding_allowance, stated_place, stated_precision, stated_threshold,
                                        stated_window, window_for)

EPS = sys.float_info.epsilon
PI = Decimal("3.14159265358979323846264338327950288419716939937510")
HELD = "allowed for the engine's own rounding"


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def switch_off(monkeypatch):
    """THE CONTROL: the same tree with the rule off. Nothing is held by rounding, nothing is judged again, and the
    doubles' refutation in mathematics stands, as it did before the rule."""
    def untouched(threshold, info, *a, **k):
        return threshold, info
    monkeypatch.setattr(B, "held_to_rounding", untouched)
    monkeypatch.setattr(mathematics, "held_to_rounding", untouched)
    monkeypatch.setattr(B, "judged_again", lambda first, again: first)
    monkeypatch.setattr(mathematics, "_within_exactly", lambda *a, **k: False)
    for asked in ("_opened_again", "_differ_exactly", "_decided_exactly"):     # the rule of 2026-12-04, off as well
        monkeypatch.setattr(mathematics, asked, lambda *a, **k: None)
    monkeypatch.setattr(product_law, "opened_again", lambda first, *a, **k: first)     # and the product law's look


def by_the_doubles_alone(call):
    """The same call where the exact forms cannot be asked, as without the math extra or in a check outside the
    product law (verifiers/product_law.py, 2026-12-04): there the allowance has the last word."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(product_law, "opened_again", lambda first, *a, **k: first)
        return call()


def whole(r):
    return json.dumps([r.status, r.detail, r.data], sort_keys=True, default=str)


def on_and_off(call):
    """The same call with the rule on, then off."""
    on = call()
    with pytest.MonkeyPatch.context() as mp:
        switch_off(mp)
        off = call()
    return on, off


def circle(lit, radius=48.825):
    return geometry.verify_circle_properties({"circle_radius": radius, "claimed_circle_area": float(lit),
                                              "claimed_circle_area_as_written": lit})


def rect(a, b, lit):
    return geometry.verify_rectangle_properties({"rect_length": a, "rect_width": b, "claimed_rect_area": float(lit),
                                                 "claimed_rect_area_as_written": lit})


def numeric(expr, lit, **more):
    return mathematics.verify_numeric({"numeric_expr": expr, "claimed_value": float(lit), "claimed_literal": lit, **more})


def equality(expr, lit, **more):
    return mathematics.verify_equality({"expr_a": expr, "expr_b": lit, "claimed_literal": lit, **more})


def daily(lit, **more):
    return finance.verify_compound_interest({"principal": 60294, "rate": 0.079, "compounding_per_year": 365, "years": 37,
                                             "claimed_future_value": float(lit), "claimed_future_value_as_written": lit,
                                             **more})


def molar(formula, lit):
    return periodic_table.verify_molar_mass({"formula": formula, "claimed_molar_mass": float(lit), "claimed_literal": lit})


THIN = {"quad_a": 11.115, "quad_b": 10.139, "quad_c": 39.83, "quad_d": 19.34}     # largest area 83.5268683200646760606...


def quad(lit, **more):
    return geometry.verify_quadrilateral_area(dict(THIN, claimed_quad_area=float(lit), claimed_quad_area_as_written=lit,
                                                   **more))


# ── the allowance ────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_allowance_is_eight_parts_in_two_to_the_52_of_the_value():
    assert ROUNDING_EPS == 8.0
    assert rounding_allowance(1.0) == 8 * EPS
    assert rounding_allowance(-7489.181858535046) == 8 * EPS * 7489.181858535046
    assert rounding_allowance(3.0, 2.5) == 2.5 * EPS * 3.0
    assert rounding_allowance(3.0, -2.5) == 2.5 * EPS * 3.0


@pytest.mark.parametrize("bad", [0.0, float("inf"), float("nan"), None, "seven", [1.0]])
def test_no_allowance_for_zero_or_for_what_is_not_a_finite_number(bad):
    assert rounding_allowance(bad) == 0.0
    assert rounding_allowance(1.0, float("inf")) == 0.0


# ── held_to_rounding: only a claim the window would refute by less than the allowance ────────────────────────────
INFO = {"stated_literal": "x", "rule": "half a unit"}


def test_a_claim_inside_its_window_comes_back_untouched():
    for claimed in (100.0, 100.5, 99.5):
        threshold, info = held_to_rounding(0.5, INFO, 100.0, claimed)
        assert threshold == 0.5 and info is INFO


def test_a_claim_outside_by_more_than_the_allowance_comes_back_untouched():
    allow = rounding_allowance(100.0)
    for claimed in (100.5 + 3 * allow, 99.5 - 3 * allow, 101.0, 0.0, -100.5):
        threshold, info = held_to_rounding(0.5, INFO, 100.0, claimed)
        assert threshold == 0.5 and info is INFO


def test_a_claim_outside_by_less_than_the_allowance_is_held_and_the_record_says_so():
    allow = rounding_allowance(100.0)
    for claimed in (math.nextafter(100.5, 200.0), math.nextafter(99.5, 0.0), 100.5 + allow / 2, 99.5 - allow / 2):
        threshold, info = held_to_rounding(0.5, INFO, 100.0, claimed)
        assert threshold == 0.5 + allow
        assert info == {"stated_literal": "x", "rounding_allowance": allow, "rule": B.ROUNDING_RULE}
        assert 100.0 - threshold <= claimed <= 100.0 + threshold        # the band's own test, on the same doubles
    assert INFO == {"stated_literal": "x", "rule": "half a unit"}      # the record handed in is never written on


def test_the_edge_of_the_allowance_is_inside_and_the_next_double_is_not():
    actual, t = 1.0, 0.25
    allow = rounding_allowance(actual)
    edge = actual + (t + allow)
    assert held_to_rounding(t, {}, actual, edge)[0] == t + allow
    assert held_to_rounding(t, {}, actual, math.nextafter(edge, 2.0)) == (t, {})


def test_a_rule_is_rewritten_only_where_one_is_recorded():
    assert held_to_rounding(0.5, {}, 100.0, math.nextafter(100.5, 200.0))[1] == {"rounding_allowance": rounding_allowance(100.0)}


def test_the_checks_own_allowance_replaces_the_shared_one():
    claimed = 100.5 + 1e-9
    assert held_to_rounding(0.5, INFO, 100.0, claimed) == (0.5, INFO)                    # far past eight parts
    threshold, info = held_to_rounding(0.5, INFO, 100.0, claimed, rounding=2e-9)
    assert threshold == 0.5 + 2e-9 and info["rounding_allowance"] == 2e-9
    assert held_to_rounding(0.5, INFO, 100.0, math.nextafter(100.5, 200.0), rounding=0.0) == (0.5, INFO)


@pytest.mark.parametrize("actual, judged", [(100.0, None), (None, 100.5), (100.0, True), (True, 1.0), (100.0, "x"),
                                            (float("inf"), 1.0), (float("nan"), 1.0), (100.0, float("inf")),
                                            (100.0, float("nan")), (0.0, 1e-300)])
def test_what_is_not_a_finite_number_or_is_a_yes_or_a_no_is_left_alone(actual, judged):
    threshold, info = held_to_rounding(0.5, INFO, actual, judged)
    assert threshold == 0.5 and info is INFO


def test_a_yes_or_a_no_is_never_read_as_the_number_one():
    edge = math.nextafter(1.5, 2.0)                      # 1.0 is outside [edge - 0.5, edge + 0.5] by one double
    assert held_to_rounding(0.5, {}, edge, 1.0)[0] > 0.5 and held_to_rounding(0.5, {}, 1.0, edge)[0] > 0.5
    assert held_to_rounding(0.5, INFO, edge, True) == (0.5, INFO)
    assert held_to_rounding(0.5, INFO, True, edge) == (0.5, INFO)


# ── the rule's two readers hand it the recomputed value ──────────────────────────────────────────────────────────
def test_stated_threshold_holds_only_when_it_is_given_the_recomputed_value():
    low = math.nextafter(100.5, 0.0)                     # 101 is outside [low - 0.5, low + 0.5] by one double
    assert not low - 0.5 <= 101.0 <= low + 0.5
    assert stated_threshold("101", 1e-3, 1e-7, claimed=101.0)[0] == 0.5                 # no value: the window alone
    threshold, info = stated_threshold("101", 1e-3, 1e-7, claimed=101.0, actual=low)
    assert threshold == 0.5 + rounding_allowance(low) and info["rounding_allowance"] == rounding_allowance(low)
    assert info["stated_window"] == 0.5 and info["rule"] == B.ROUNDING_RULE
    for actual in (100.6, 101.0, 100.4, 102.0):                                         # inside, or plainly outside
        same, plain = stated_threshold("101", 1e-3, 1e-7, claimed=101.0, actual=actual)
        assert same == 0.5 and "rounding_allowance" not in plain and plain["rule"].endswith("nothing else widens it")
    # the number compared is `judged` where one is given: 101 as written, 100 as it is judged
    assert stated_threshold("101", 1e-3, 1e-7, claimed=101.0, judged=100.0, actual=low)[0] == 0.5
    assert stated_threshold("101", 1e-3, 1e-7, claimed=101.0, actual=low, rounding=0.0)[0] == 0.5


def test_window_for_judges_the_claim_as_it_will_be_compared():
    """A claim converted after it is read: "1.5" (thousands) is compared as 1500, and that is the number to test."""
    spec = {"lit": "1.5"}
    actual = math.nextafter(1550.0, 2000.0)             # 1500 is outside [actual - 50, actual + 50] by one double
    assert window_for(spec, "lit", 1.0, 1000.0, actual, claimed=1.5)[0] == 50.0
    threshold, info = window_for(spec, "lit", 1.0, 1000.0, actual, claimed=1.5, judged=1500.0)
    assert threshold == 50.0 + rounding_allowance(actual) and "rounding_allowance" in info
    assert window_for(spec, "lit", 1.0, 1000.0, actual, claimed=1.5, judged=1500.0, rounding=0.0)[0] == 50.0
    assert window_for({}, "lit", 1.0, 1000.0, actual, claimed=1.5, judged=1500.0) == (1.0, {})   # no literal: flat


def test_a_literal_that_is_not_the_claims_own_is_held_the_same_way():
    """Beside another claim a literal can only narrow, and the window it narrows to is under the same rule."""
    threshold, info = stated_threshold("7.0", 0.5, 1e-7, claimed=100.5, actual=100.0)  # 7.0 is not the number claimed
    assert info["literal_not_the_claim"] is True
    assert threshold == 0.05 and "rounding_allowance" not in info                      # far outside: refuted as before
    edge = math.nextafter(100.0 + 0.05, 200.0)                                         # one double past the window
    threshold, info = stated_threshold("7.0", 0.5, 1e-7, claimed=edge, actual=100.0)
    assert info["literal_not_the_claim"] is True
    assert threshold == 0.05 + rounding_allowance(100.0) and info["rounding_allowance"] == rounding_allowance(100.0)


# ── band(): it records and names an allowance it is handed, and nothing else changes ─────────────────────────────
LEGACY_KEYS = ["what", "low", "high", "actual", "claimed", "tolerance", "inside", "off_by", "used", "unit"]


def test_a_band_with_no_allowance_is_the_band_it_always_was():
    r = band("t.x", 10.0, 10.2, 0.5, "value", {"k": 1})
    assert list(r.data["band"]) == LEGACY_KEYS
    assert r.detail == "value = 10; claim inside [9.5, 10.5]"
    assert band("t.x", 10.0, 10.2, 0.5, "value", {"k": 1}, rounding=0.0).data == r.data
    assert band("t.x", 10.0, 10.2, 0.5, "value", {"k": 1, "rounding_allowance": None}).detail == r.detail


def test_a_band_handed_an_allowance_carries_it_and_says_what_holds_the_claim():
    r = band("t.x", 10.0, 10.2, 0.5, "value", None, rounding=1.5e-13)
    assert r.status == "CONFIRMED" and r.data["band"]["rounding"] == 1.5e-13
    assert r.detail == ("value = 10; claim inside [9.5, 10.5]; held by ±1.5e-13 allowed for the engine's own rounding, "
                        "and not checked more closely")
    by_data = band("t.x", 10.0, 10.2, 0.5, "value", {"rounding_allowance": 1.5e-13})
    assert by_data.data["band"]["rounding"] == 1.5e-13 and by_data.detail == r.detail
    assert band("t.x", 10.0, 10.2, 0.5, "value", {"rounding_allowance": 9.0}, rounding=1.5e-13).data["band"]["rounding"] == 1.5e-13
    assert "rounding" not in band("t.x", 10.0, 10.2, 0.5, "value", {"rounding_allowance": 9.0}, rounding=0.0).data["band"]


def test_a_band_adds_nothing_of_its_own():
    """An exact comparison stays exact: the band holds a claim by rounding only where a stated window's rule said so."""
    assert band("t.count", 1e15, 1e15 + 1, 0.0).status == "MISMATCH"
    assert band("t.x", 1.0, math.nextafter(1.5, 2.0), 0.5).status == "MISMATCH"


# ── a value written to many figures ──────────────────────────────────────────────────────────────────────────────
def test_a_true_value_written_to_15_figures_is_held_and_the_result_says_by_what():
    """pi * 48.825**2 = 7489.18185853504479... The check's double is 7489.181858535046, a little over one unit in
    its last place high, and half a unit in the 15th figure is 5e-12: the claim was refuted by -5.46e-12."""
    on, off = on_and_off(lambda: circle("7489.18185853504"))
    assert off.status == "MISMATCH" and "outside" in off.detail
    held = by_the_doubles_alone(lambda: circle("7489.18185853504"))
    assert held.status == "CONFIRMED" and HELD in held.detail
    b = held.data["bands"][0]
    assert b["rounding"] == rounding_allowance(b["actual"]) == 8 * EPS * b["actual"]
    assert b["tolerance"] == 5e-12 + b["rounding"] and b["inside"] is True
    assert b["low"] <= b["claimed"] <= b["high"]
    # the area is a product the exact forms can be asked for: there the claim is settled, and nothing is allowed for
    assert on.status == "CONFIRMED" and on.data["settled_exactly"] is True and HELD not in on.detail
    assert "rounding" not in on.data["bands"][0] and on.data["bands"][0]["inside"] is True


@pytest.mark.parametrize("lit", ["7489.1818585350448", "7489.18185853504480", "7489.1818585350447989"])
def test_a_true_value_written_to_17_and_20_figures_is_held(lit):
    on, off = on_and_off(lambda: circle(lit))
    assert off.status == "MISMATCH"
    held = by_the_doubles_alone(lambda: circle(lit))
    assert held.status == "CONFIRMED" and HELD in held.detail
    assert on.status == "CONFIRMED" and on.data["settled_exactly"] is True and HELD not in on.detail


def test_a_claim_already_inside_its_window_is_recorded_exactly_as_before():
    for lit in ("7489.18", "7489.2", "7489.181858535"):
        on, off = on_and_off(lambda: circle(lit))
        assert on.status == "CONFIRMED" and whole(on) == whole(off)
        assert "rounding" not in on.data["bands"][0] and HELD not in on.detail
    # 7489.18185853505 is inside its window only in doubles: the area is ...5350448 and the check's double is a little
    # high, so the claim is false in its last figure. By the doubles alone it stands as it always did; the exact
    # forms, asked by the product law, refute it.
    lit = "7489.18185853505"
    on, off = on_and_off(lambda: circle(lit))
    alone = by_the_doubles_alone(lambda: circle(lit))
    assert off.status == "CONFIRMED" and whole(alone) == whole(off) and HELD not in alone.detail
    assert on.status == "MISMATCH" and on.data["settled_exactly"] is True and on.data["doubles_agree"] is True


@pytest.mark.parametrize("lit", ["7489.19", "7489.1818585352", "7489.18185853", "7600", "7489.181858536"])
def test_a_false_claim_is_refuted_exactly_as_before(lit):
    on, off = on_and_off(lambda: circle(lit))
    assert on.status == "MISMATCH" and whole(on) == whole(off)


def test_what_the_rule_cannot_tell_is_pinned():
    """THE LIMIT, STATED. 7489.1818585351 is false in its last figure (the true value rounds to ...350), but it is
    outside its window by 5e-12 and the allowance at this size is 1.33e-11: the doubles cannot tell it from a true
    claim, so where they have the last word it is held, and the result says it was not checked more closely. A claim
    farther out is refuted. A circle's area is a product the exact forms can be asked for (2026-12-04), and there the
    limit is gone: the claim is refuted, and the result says the doubles could not tell."""
    held = by_the_doubles_alone(lambda: circle("7489.1818585351"))
    assert held.status == "CONFIRMED" and HELD in held.detail and held.data["bands"][0]["rounding"] > 0
    on = circle("7489.1818585351")
    assert on.status == "MISMATCH" and on.data["settled_exactly"] is True and on.data["doubles_agree"] is False
    assert "too near the edge of that window to tell" in on.detail
    assert circle("7489.1818585352").status == "MISMATCH"


def test_only_the_claim_that_was_held_carries_the_allowance():
    spec = {
        "circle_radius": 48.825, "claimed_circle_area": 7489.18185853504, "claimed_circle_area_as_written": "7489.18185853504",
        "claimed_circle_circumference": 2 * math.pi * 48.825}
    r = by_the_doubles_alone(lambda: geometry.verify_circle_properties(spec))
    area, around = r.data["bands"]
    assert r.status == "CONFIRMED" and area["what"] == "area" and "rounding" in area
    assert around["what"] == "circumference" and "rounding" not in around
    assert r.detail.count(HELD) == 1
    r = geometry.verify_circle_properties(spec)                 # the exact forms asked: nothing is allowed for
    assert r.status == "CONFIRMED" and r.data["settled_exactly"] is True and HELD not in r.detail
    assert all("rounding" not in b for b in r.data["bands"])


def test_a_packet_with_no_literal_is_not_touched():
    for claimed in (7489.18185853504, 7489.2, 7500.0):
        spec = {"circle_radius": 48.825, "claimed_circle_area": claimed}
        on, off = on_and_off(lambda: geometry.verify_circle_properties(spec))
        assert whole(on) == whole(off) and HELD not in on.detail


# ── a claim at the very edge of its window ───────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("a, b, up, down", [(1.1, 1.05, "1.16", "1.15"), (1.1, 1.15, "1.27", "1.26"),
                                            (1.1, 1.35, "1.49", "1.48"), (1.1, 1.45, "1.60", "1.59")])
def test_a_product_ending_in_5_holds_rounded_up_and_rounded_down(a, b, up, down):
    """1.1 * 1.05 is 1.155 exactly: 1.15 and 1.16 are both half a unit away, the edge of the window, and which side
    the doubles put each on was chance. One of the two was refuted in each of these four."""
    was = []
    for lit in (up, down):
        on, off = on_and_off(lambda: rect(a, b, lit))
        assert on.status == "CONFIRMED"
        was.append(off.status)
        # the area is a product the exact forms can be asked for: the side the doubles refuted is settled there
        assert (on.data.get("settled_exactly") is True) is (off.status == "MISMATCH") and HELD not in on.detail
        held = by_the_doubles_alone(lambda: rect(a, b, lit))
        assert (HELD in held.detail and held.data["bands"][0]["rounding"] > 0) is (off.status == "MISMATCH")
        for check in (numeric, equality):
            m_on, m_off = on_and_off(lambda: check(f"{a}*{b}", lit))
            assert m_on.status == "CONFIRMED" and m_off.status == off.status
    assert sorted(was) == ["CONFIRMED", "MISMATCH"]


def test_a_whole_unit_from_the_edge_is_still_refuted():
    for lit in ("1.14", "1.17", "1.3", "1.1"):
        on, off = on_and_off(lambda: rect(1.1, 1.05, lit))
        assert on.status == "MISMATCH" and whole(on) == whole(off)
        assert numeric("1.1*1.05", lit).status == "MISMATCH" and equality("1.1*1.05", lit).status == "MISMATCH"


# ── the place a literal states, read from its text ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("lit, sig, place", [
    ("9.81", 3, -2), ("5730", 3, 1), ("3.0e8", 2, 7), ("3e8", 1, 8), ("0.0025", 2, -4), ("300000000", 1, 8),
    ("1.20", 3, -2), ("12", 2, 0), ("120", 2, 1), ("0", 1, 0), ("0.0", 1, -1), ("7489.18185853504", 15, -11),
    ("1.1550000000000000", 17, -16), ("0.30000000000000000", 17, -17), ("1.41421356237309504880168872", 27, -26),
])
def test_the_place_is_an_exact_integer_and_the_half_unit_is_the_same_reading(lit, sig, place):
    """An exact comparison takes the place from the text. Recovering it from the float half-unit means rounding a
    float to an integer, which the integer walk refuses anywhere in the verifiers."""
    assert stated_place(lit) == (sig, place) and all(type(x) is int for x in stated_place(lit))
    assert stated_precision(lit) == (sig, 0.5 * 10.0 ** place)


@pytest.mark.parametrize("bad", ["", "one", "1.2.3", "e5", None])
def test_what_is_not_a_number_states_no_place(bad):
    assert stated_place(bad) is None and stated_precision(bad) is None


def test_a_place_no_double_can_hold_is_not_raised_to_a_power():
    """1.5e-400 states the place -401, and half a unit there is 0.0 as a double: no window, so nothing is settled,
    and ten is never raised to a power that deep."""
    assert stated_place("1.5e-400") == (2, -401) and stated_precision("1.5e-400") == (2, 0.0)
    assert mathematics._within_exactly("10**-400", [], "1.5e-400", False) is None


# ── mathematics settles it exactly ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("expr, lit, hedged, want", [
    ("1.1*1.05", "1.15", False, True), ("1.1*1.05", "1.16", False, True),          # exactly at the edge: inside
    ("1.1*1.05", "1.14", False, False), ("1.1*1.05", "1.17", False, False),
    ("0.15*8.3", "1.25", False, True), ("0.15*8.3", "1.26", False, False), ("0.15*8.3", "1.26", True, False),
    ("sqrt(2)", "1.42", False, False), ("sqrt(2)", "1.42", True, True),            # a hedge doubles the window
    ("1.1*1.05", "1.1550000000000000", False, True), ("1.1*1.05", "1.1550000000000001", False, False),
    ("sqrt(2)", "1.4142135623730950488", False, True), ("sqrt(2)", "1.4142135623730950489", False, False),
    ("sqrt(2)", "1.41421356237309504880168872", False, True), ("sqrt(2)", "1.41421356237309504880168873", False, False),
    ("1/3", "0.33333333333333333333333333333", False, True), ("1/3", "0.33333333333333333333333333334", False, False),
    ("pi", "3.141592653589793", False, True), ("pi", "3.141592653589795", False, False),
    ("exp(4.37)", "79.043631699564451", False, True), ("exp(4.37)", "79.043631699564450", False, False),
    ("sqrt(2)", "1", True, True), ("sqrt(2)", "1", False, None), ("sqrt(2)", "one point four", False, None),
    ("sqrt(2)", "1,414.2", False, None), ("2**(3**9)", "1.5", False, None),
])
def test_the_exact_forms_say_whether_a_claim_is_within_its_own_figures(expr, lit, hedged, want):
    assert mathematics._within_exactly(expr, [], lit, hedged) is want


def test_a_false_value_written_out_in_full_is_still_refuted_in_mathematics():
    """pi is 3.14159265358979323...: the claim's 16th figure is wrong by two, four doubles from pi's own. The
    doubles' rounding would hold that; the exact forms refute it, and the result is the one it always was."""
    for check in (numeric, equality):
        on, off = on_and_off(lambda: check("pi", "3.141592653589795"))
        assert on.status == "MISMATCH" and whole(on) == whole(off)
    on, off = on_and_off(lambda: numeric("exp(4.37)", "79.043631699564450"))
    assert on.status == "MISMATCH" and whole(on) == whole(off)


def test_a_true_value_written_out_in_full_is_settled_exactly_and_says_so():
    """1.1 * 1.05 is 1.155 exactly, and in doubles it is 1.1550000000000002. exp(4.37) is 79.04363169956445064...,
    and the check's double is 79.04363169956446, one double high."""
    for expr, lit, sig in (("1.1*1.05", "1.1550000000000000", 17), ("exp(4.37)", "79.04363169956445", 16),
                           ("0.1+0.2", "0.30000000000000000", 17), ("3.3/1.1", "3.0000000000000000000", 20)):
        on, off = on_and_off(lambda: numeric(expr, lit))
        assert off.status == "MISMATCH", lit
        assert on.status == "CONFIRMED" and on.data["settled_exactly"] is True and "rounding_allowance" not in on.data
        assert f"the claim {lit} is right to the {sig} significant figure(s) it states" in on.detail
        assert "settled on the exact forms, at 60 digits" in on.detail
        assert on.data["band"]["inside"] is True and "rounding" not in on.data["band"]
    one_more = numeric("1.1*1.05", "1.1550000000000001")                    # false in its 17th figure
    assert one_more.status == "MISMATCH"


def test_equality_settles_a_claim_at_the_edge_and_says_so():
    """1.1 * 1.05 = 1.155, so 1.15 is exactly half a unit away. In doubles the product is 1.1550000000000002."""
    on, off = on_and_off(lambda: equality("1.1*1.05", "1.15"))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED"
    assert on.data["settled_exactly"] is True and on.data["stated_tolerance_abs"] == 0.005
    assert on.detail.endswith("; the doubles could not tell at the window's edge, so it was settled on the exact "
                              "forms, at 60 digits")
    inside = equality("1.1*1.05", "1.16")
    assert inside.status == "CONFIRMED" and "settled_exactly" not in inside.data and "settled" not in inside.detail


def test_a_claim_at_the_edge_settled_exactly_is_still_called_an_approximation():
    on, off = on_and_off(lambda: numeric("1.1*1.05", "1.15"))
    assert off.status == "MISMATCH"
    assert on.status == "CONFIRMED" and on.data["settled_exactly"] is True
    assert on.data["approximation"] is True and on.data["exact"] is False and "APPROXIMATION" in on.detail


def test_a_hedges_doubled_window_is_settled_at_its_own_edge():
    """1.1 * 1.1 = 1.21, so "about 1.20" is exactly one unit away, the edge of a hedged window; unhedged it is out."""
    for check in (numeric, equality):
        on, off = on_and_off(lambda: check("1.1*1.1", "1.20", hedged=True))
        assert off.status == "MISMATCH" and on.status == "CONFIRMED" and on.data["settled_exactly"] is True
        assert check("1.1*1.1", "1.20").status == "MISMATCH"
        assert check("1.1*1.1", "1.19", hedged=True).status == "MISMATCH"


def test_a_claim_the_doubles_hold_is_asked_once_and_a_true_one_is_recorded_as_it_was(monkeypatch):
    """CHANGED 2026-12-04: a confirmation is opened again as well (test_the_doubles_are_asked_again.py). A true claim
    is asked once and is recorded exactly as the doubles recorded it; nothing says it was asked."""
    asked, real = [], mathematics._within_exactly
    monkeypatch.setattr(mathematics, "_within_exactly", lambda *a, **k: asked.append(a) or real(*a, **k))
    held = numeric("sqrt(2)", "1.41421")
    assert held.status == "CONFIRMED" and len(asked) == 1 and "settled_exactly" not in held.data
    assert equality("sqrt(2)", "1.41421").status == "CONFIRMED" and len(asked) == 2
    for check in (numeric, equality):
        on, off = on_and_off(lambda: check("sqrt(2)", "1.41421"))
        assert whole(on) == whole(off)
    assert mathematics.verify_numeric({"numeric_expr": "sqrt(2)", "claimed_value": 1.5}).status == "MISMATCH"   # no literal


def test_where_the_exact_forms_cannot_be_asked_the_claim_is_held_by_rounding_and_not_called_exact(monkeypatch):
    monkeypatch.setattr(mathematics, "_within_exactly", lambda *a, **k: None)
    r = numeric("1.1*1.05", "1.1550000000000000")
    assert r.status == "CONFIRMED" and r.data["within_rounding"] is True and r.data["exact"] is False
    assert r.data["rounding_allowance"] == rounding_allowance(r.data["computed"]) and "settled_exactly" not in r.data
    assert "by less than the engine's own rounding" in r.detail and "is exact" not in r.detail
    assert "right to the" not in r.detail                                   # the doubles cannot say that
    e = equality("1.1*1.05", "1.15")
    assert e.status == "CONFIRMED" and HELD in e.detail and e.data["band"]["rounding"] == e.data["rounding_allowance"]
    assert "settled_exactly" not in e.data
    assert numeric("pi", "3.1415926535899").status == "MISMATCH"            # 2e-13 out: far past the allowance


def test_a_one_figure_claim_has_no_figures_to_settle(monkeypatch):
    monkeypatch.setattr(mathematics, "_within_exactly", lambda *a, **k: True)
    assert numeric("sqrt(2)", "1").status == "MISMATCH"                     # judged exactly, as it was
    assert numeric("sqrt(150)", "12").status == "CONFIRMED"                 # two figures, inside: asked, and it holds


# ── a verdict is opened again, and only the other verdict overturns it ───────────────────────────────────────────
def test_a_verdict_is_judged_again_and_only_the_other_verdict_overturns_it():
    def never():
        raise AssertionError("judged again what was neither confirmed nor refuted")
    for first in (na("t.x"), B.error("t.x", "bad")):
        assert judged_again(first, never) is first
    refuted, held = mismatch("t.x", "outside"), confirm("t.x", "inside")
    assert judged_again(refuted, lambda: held) is held               # 2026-12-03: the more exact value closes a refutation
    assert judged_again(held, lambda: refuted) is refuted            # 2026-12-04: and overturns a confirmation
    for first, same in ((refuted, mismatch("t.x", "outside the more exact value too")),
                        (held, confirm("t.x", "inside the more exact value too"))):
        for second in (None, same, na("t.x"), B.error("t.x", "bad")):
            assert judged_again(first, lambda: second) is first      # agreeing or undecided, the first record stands


def test_daily_compounding_is_judged_against_the_steadier_value_before_it_is_refuted():
    """60,294 at 7.9%, daily, 37 years: 1,120,932.62342416594. The power (1 + r/n)**(n*t) multiplies the rounding of
    its base by 13,505 and lands 1.3e-6 high, so the value true to 12 figures was refuted."""
    on, off = on_and_off(lambda: daily("1120932.62342"))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED"
    d = on.data
    assert d["recomputed_as"] == "P·exp(n·t·log1p(r/n))" and d["formula"] == "A = P·(1 + r/n)^(n·t)"
    assert d["power_form_value"] == off.data["actual_future_value"]          # the first value, kept beside the second
    assert abs(d["actual_future_value"] - 1120932.62342416594) < 1e-8 < abs(d["power_form_value"] - 1120932.62342416594)
    assert d["band"]["actual"] == d["actual_future_value"] and d["band"]["tolerance"] == 5e-06
    assert "rounding" not in d["band"] and d["stated_literal"] == "1120932.62342"


def test_the_steadier_value_is_a_double_too_and_says_what_it_allows():
    """To 14 figures the steadier value settles it alone. To 17, half a unit is 5e-11 and the steadier value's own
    doubles are 2.3e-10 apart: the claim is held by what that value declares, 8 + 4*n*t*log1p(r/n) parts."""
    on, off = on_and_off(lambda: daily("1120932.6234242"))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED"
    assert "rounding" not in on.data["band"] and HELD not in on.detail
    on, off = on_and_off(lambda: daily("1120932.6234241659"))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED" and HELD in on.detail
    growth = 365 * 37 * math.log1p(0.079 / 365)
    assert on.data["band"]["rounding"] == rounding_allowance(on.data["actual_future_value"], ROUNDING_EPS + 4.0 * growth)
    assert on.data["rule"] == B.ROUNDING_RULE
    for lit in ("1120932.6234244", "1120932.6234247", "1120932.62342420"):     # false in the 14th and 15th figure
        on, off = on_and_off(lambda: daily(lit))
        assert on.status == "MISMATCH" and whole(on) == whole(off)


def test_a_false_value_is_still_refuted_and_the_refutation_is_the_powers_own():
    for lit in ("1120932.62341", "1120932.6230", "1120934", "1.13e6"):
        on, off = on_and_off(lambda: daily(lit))
        assert on.status == "MISMATCH" and whole(on) == whole(off) and "recomputed_as" not in on.data


def test_what_the_power_confirmed_is_opened_again_and_refuted():
    """CHANGED 2026-12-04, by its own decision: 1120932.62343 is false (the true value rounds to ...342), and the
    power's own error confirmed it. The steadier value refutes it, and the refutation carries the value it used."""
    on, off = on_and_off(lambda: daily("1120932.62343"))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH"
    assert on.data["recomputed_as"] == "P·exp(n·t·log1p(r/n))" and on.data["power_form_value"] == off.data["actual_future_value"]
    assert abs(on.data["actual_future_value"] - 1120932.62342416594) < 1e-8 and on.data["band"]["inside"] is False


def test_an_ordinary_money_claim_is_recorded_exactly_as_before():
    spec = {"principal": 1000, "rate": 0.05, "compounding_per_year": 12, "years": 10}
    for lit, want in (("1647.01", "CONFIRMED"), ("$1,647.01", "CONFIRMED"), ("1647.02", "MISMATCH"), ("1650", "CONFIRMED")):
        call = lambda: finance.verify_compound_interest(dict(spec, claimed_future_value=1647.01 if "7.01" in lit else float(lit),  # noqa: E731
                                                             claimed_future_value_as_written=lit))
        on, off = on_and_off(call)
        assert on.status == want and whole(on) == whole(off) and "recomputed_as" not in on.data
    flat = lambda: finance.verify_compound_interest(dict(spec, claimed_future_value=1647.0))   # noqa: E731
    on, off = on_and_off(flat)
    assert whole(on) == whole(off)


@pytest.mark.parametrize("rate, n", [(-2.0, 1), (-365.0, 365), (-1.0, 1)])
def test_a_base_at_or_below_zero_has_no_steadier_value(rate, n):
    spec = {"principal": 100, "rate": rate, "compounding_per_year": n, "years": 2,
            "claimed_future_value": 123.456, "claimed_future_value_as_written": "123.456"}
    on, off = on_and_off(lambda: finance.verify_compound_interest(spec))
    assert whole(on) == whole(off)


def test_a_table_sum_written_out_in_full_is_judged_against_the_sum_itself():
    """Na 22.98976928 + Cl 35.45 = 58.43976928; molar_mass rounds it to 58.439769 for display."""
    on, off = on_and_off(lambda: molar("NaCl", "58.43976928"))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED"
    assert abs(on.data["unrounded_sum"] - 58.43976928) < 1e-12 and on.data["band"]["actual"] == on.data["unrounded_sum"]
    assert on.data["band"]["tolerance"] == 5e-09 and on.data["composition"] == {"Na": 1, "Cl": 1}


@pytest.mark.parametrize("formula, lit, want", [
    ("NaCl", "58.44", "CONFIRMED"), ("NaCl", "58.4398", "CONFIRMED"), ("NaCl", "58.439769", "CONFIRMED"),
    ("NaCl", "58.43976828", "MISMATCH"), ("NaCl", "58.43977028", "MISMATCH"), ("NaCl", "58.45", "MISMATCH"),
    ("C6H12O6", "180.156", "CONFIRMED"), ("C6H12O6", "180.156001", "MISMATCH"), ("H2O", "18.016", "MISMATCH"),
])
def test_every_other_molar_claim_is_recorded_exactly_as_before(formula, lit, want):
    on, off = on_and_off(lambda: molar(formula, lit))
    assert on.status == want and whole(on) == whole(off) and "unrounded_sum" not in on.data


# ── a thin four-sided figure says what its own formula loses ─────────────────────────────────────────────────────
def test_the_largest_area_of_a_thin_figure_written_in_full_is_not_refuted():
    """s - 39.83 is 0.382 of a half-sum of 40.212, so the half-sum's rounding is multiplied by 105 there: the check's
    double is 83.52686832006444 against a true 83.5268683200646760..., 17 units in its last place low."""
    lit = "83.526868320064676"
    on, off = on_and_off(lambda: quad(lit))
    assert off.status == "MISMATCH" and "above" in off.detail
    assert on.status == "NOT_APPLICABLE"                                      # four sides: left open, never confirmed
    on, off = on_and_off(lambda: quad(lit, quad_cyclic=True))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED" and HELD in on.detail
    s = sum(THIN.values()) / 2.0
    own = rounding_allowance(on.data["largest_area"], ROUNDING_EPS + sum(s / (s - x) for x in THIN.values()))
    assert on.data["band"]["rounding"] == own > 100 * EPS * on.data["largest_area"]


def test_a_larger_area_is_still_refuted_whatever_the_shape():
    for lit in ("83.5268683202", "83.54", "83.6", "85"):
        on, off = on_and_off(lambda: quad(lit))
        assert on.status == "MISMATCH" and whole(on) == whole(off)
        on, off = on_and_off(lambda: quad(lit, quad_cyclic=True))
        assert on.status == "MISMATCH" and whole(on) == whole(off)


# ── the other readers of a stated value ──────────────────────────────────────────────────────────────────────────
def test_a_scale_comparison_holds_and_records_the_allowance():
    """A library that computed 0.1 + 0.2 holds 0.30000000000000004, and 0.3 written to 17 figures is 5.6e-17 away."""
    call = lambda: scale_base.compare("t.scale", 0.1 + 0.2, 0.3, 1e-9, {}, as_written="0.30000000000000000")  # noqa: E731
    on, off = on_and_off(call)
    assert off.status == "MISMATCH" and on.status == "CONFIRMED" and HELD in on.detail
    assert on.data["rounding_allowance"] == on.data["band"]["rounding"] == rounding_allowance(0.1 + 0.2)
    assert on.data["stated_tolerance"] == 5e-18                              # the stated window alone, as before
    for claimed, lit, want in ((0.3, "0.300", "CONFIRMED"), (0.31, "0.31", "MISMATCH")):
        on, off = on_and_off(lambda: scale_base.compare("t.scale", 0.1 + 0.2, claimed, 1e-9, {}, as_written=lit))
        assert on.status == want and whole(on) == whole(off)
        assert "rounding_allowance" not in on.data and HELD not in on.detail


def test_a_constant_claimed_in_another_unit_is_judged_as_it_is_compared():
    """The Bohr radius in centimetres, to 17 figures. Converted to metres the claim lands one double from the table's
    value: it is the converted number that is held, and a claim held this way is not said to be right to its figures."""
    spec = {"constant": "bohr_radius", "claimed_value": 0.0000000052917721054400000, "claimed_unit": "cm",
            "claimed_literal": "0.0000000052917721054400000"}                 # CODATA 2022
    on, off = on_and_off(lambda: physical_constants.verify_physical_constant(spec))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED" and HELD in on.detail
    assert on.data["band"]["rounding"] == on.data["rounding_allowance"] == rounding_allowance(on.data["band"]["actual"])
    assert "significant figure(s) stated" not in on.detail
    for value, lit, want in ((5.29177e-9, "0.00000000529177", "CONFIRMED"), (5.29178e-9, "0.00000000529178", "MISMATCH")):
        plain = dict(spec, claimed_value=value, claimed_literal=lit)
        on, off = on_and_off(lambda: physical_constants.verify_physical_constant(plain))
        assert on.status == want and whole(on) == whole(off) and HELD not in on.detail
        assert on.detail.endswith("to the 6 significant figure(s) stated") is (want == "CONFIRMED")


def _formula_alone(first, *args, **kwargs):
    """THE FORMULA'S RANGE set aside (2026-12-06, verifiers.base.held_in_range): the kinetic energy check now holds a
    verdict only where the relativistic energy gives the same one, and that parts from ½ m v² within the figures these
    tests write. What they pin is the arithmetic of ½ m v², so they ask it alone; the range is pinned in
    test_product_law.py and test_formula_range.py, and below for the same claims."""
    return first


def test_kinetic_energy_and_a_conversion_hold_their_true_values_in_full(monkeypatch):
    ke = Decimal("2.37") * Decimal("31.4") ** 2 / 2                           # 1168.3626, exactly
    assert ke == Decimal("1168.3626")

    def energy(lit):
        return physics.verify_kinetic_energy_basic({"mass_kg": 2.37, "velocity_m_per_s": 31.4,
                                                    "claimed_kinetic_energy_J": float(lit),
                                                    "claimed_kinetic_energy_as_written": lit})
    with monkeypatch.context() as mp:
        mp.setattr(physics, "held_in_range", _formula_alone)
        for lit in ("1168.3626", "1168.36260000000", "1168.3626000000000"):
            assert energy(lit).status == "CONFIRMED", lit
    # with the range in force: the relativistic energy is larger by 9.6e-12 J, inside the half unit eight figures state
    # and outside the one fifteen state, so those get no verdict, and the reason
    assert energy("1168.3626").status == "CONFIRMED"
    for lit in ("1168.36260000000", "1168.3626000000000"):
        r = energy(lit)
        assert r.status == "NOT_APPLICABLE" and r.data["outside_range"]["formula"] == "KE = ½ m v²", lit
    wrong = physics.verify_kinetic_energy_basic({"mass_kg": 2.37, "velocity_m_per_s": 31.4, "claimed_kinetic_energy_J": 1168.3627,
                                                 "claimed_kinetic_energy_as_written": "1168.3627"})
    assert wrong.status == "MISMATCH"
    miles = units.verify_conversion({"from_unit": "mile", "to_unit": "km", "from_value": 26.2, "to_value": 42.1648128,
                                     "claimed_literal": "42.164812800000000"})
    assert miles.status == "CONFIRMED"
    assert units.verify_conversion({"from_unit": "mile", "to_unit": "km", "from_value": 26.2, "to_value": 42.1648129,
                                    "claimed_literal": "42.1648129"}).status == "MISMATCH"


# ── a plain sentence ─────────────────────────────────────────────────────────────────────────────────────────────
def ask(text):
    return server._call_tool("verify", {"claim": text, "seal": False}, EngineConfig())


def test_a_sentence_giving_a_true_value_in_full_holds():
    for value in ("7489.18185853504", "7489.1818585350448", "7489.18"):
        assert ask(f"A circle of radius 48.825 has area {value}.")["verdict"] == "HOLDS", value
    with pytest.MonkeyPatch.context() as mp:
        switch_off(mp)
        assert ask("A circle of radius 48.825 has area 7489.18185853504.")["verdict"] == "BROKEN"
    assert ask("A circle of radius 48.825 has area 7489.19.")["verdict"] == "BROKEN"


def test_a_sentence_giving_the_largest_area_in_full_is_asked_about_and_not_refuted():
    text = "A quadrilateral with sides 11.115, 10.139, 39.83 and 19.34 has area 83.526868320064676."
    out = ask(text)
    assert out["verdict"] == "INCOMPLETE" and len(out["asks"]) == 1 and out["asks"][0]["domain"] == "geometry"
    with pytest.MonkeyPatch.context() as mp:
        switch_off(mp)
        assert ask(text)["verdict"] == "BROKEN"
    assert ask("A quadrilateral with sides 11.115, 10.139, 39.83 and 19.34 has area 83.6.")["verdict"] == "BROKEN"


# ── the census, in small ─────────────────────────────────────────────────────────────────────────────────────────
DOUBLES = ("perimeter",)                       # a sum, outside the product law: checked in doubles and nothing else
EXACT = ("circle area", "circumference", "sphere volume", "sphere surface", "cylinder volume", "cube volume",
         "cube surface", "rectangle area", "kinetic energy",      # a product of powers: settled on the exact forms
         "product", "root")                                       # mathematics: settled exactly


def figures(x, n):
    q = Decimal(1).scaleb(x.adjusted() - n + 1)
    return format(x.quantize(q, rounding=ROUND_HALF_EVEN), "f")


def _stated(check, key, **given):
    return lambda c, lit: check({**given, f"claimed_{key}": c, f"claimed_{key}_as_written": lit})


def _family():
    getcontext().prec = 50
    rng, f, g = random.Random(20261203), float, geometry
    for _ in range(40):
        r = Decimal(str(round(rng.uniform(0.5, 50), 3)))
        a, b = Decimal(str(round(rng.uniform(0.5, 50), 3))), Decimal(str(round(rng.uniform(0.5, 50), 3)))
        m, v = Decimal(str(round(rng.uniform(0.5, 500), 2))), Decimal(str(round(rng.uniform(0.5, 300), 2)))
        yield "circle area", PI * r * r, _stated(g.verify_circle_properties, "circle_area", circle_radius=f(r))
        yield "circumference", 2 * PI * r, _stated(g.verify_circle_properties, "circle_circumference", circle_radius=f(r))
        yield "sphere volume", Decimal(4) / 3 * PI * r ** 3, _stated(g.verify_sphere_properties, "sphere_volume", sphere_radius=f(r))
        yield "sphere surface", 4 * PI * r * r, _stated(g.verify_sphere_properties, "sphere_surface_area", sphere_radius=f(r))
        yield "cylinder volume", PI * r * r * a, _stated(g.verify_cylinder_properties, "cyl_volume", cyl_radius=f(r), cyl_height=f(a))
        yield "cube volume", a ** 3, _stated(g.verify_cube_properties, "cube_volume", cube_side=f(a))
        yield "cube surface", 6 * a * a, _stated(g.verify_cube_properties, "cube_surface_area", cube_side=f(a))
        yield "rectangle area", a * b, _stated(g.verify_rectangle_properties, "rect_area", rect_length=f(a), rect_width=f(b))
        yield "perimeter", 2 * (a + b), _stated(g.verify_rectangle_properties, "rect_perimeter", rect_length=f(a), rect_width=f(b))
        yield "kinetic energy", m * v * v / 2, (lambda c, lit, m=m, v=v: physics.verify_kinetic_energy_basic(
            {"mass_kg": f(m), "velocity_m_per_s": f(v), "claimed_kinetic_energy_J": c, "claimed_kinetic_energy_as_written": lit}))
        yield "product", a * b, (lambda c, lit, a=a, b=b: mathematics.verify_numeric(
            {"numeric_expr": f"{a}*{b}", "claimed_value": c, "claimed_literal": lit}))
        yield "root", a.sqrt(), (lambda c, lit, a=a: mathematics.verify_numeric(
            {"numeric_expr": f"sqrt({a})", "claimed_value": c, "claimed_literal": lit}))


@pytest.mark.slow
def test_no_true_value_is_refuted_no_false_one_is_newly_confirmed_and_nothing_else_moves(monkeypatch):
    """480 generated cases over twelve checks, truth from 50-digit decimals. Each gives six TRUE claims (the truth to
    6, 12, 15, 16, 17 and 20 figures) and up to four FALSE ones (the truth to 3, 6, 9 and 12 figures, moved a whole
    unit in its last stated place, away from the truth). Every true claim holds; every false one is refuted, and
    is recorded as it was with the rule off; and a result differs from the rule off only where that refuted a
    true claim, which then says what held it, on the one band that was held. The kinetic energy is ½ m v² alone
    here (_formula_alone): the truth these cases are written from is that formula's."""
    monkeypatch.setattr(physics, "held_in_range", _formula_alone)
    true_n = false_n = 0
    moved = dict.fromkeys(DOUBLES + EXACT, 0)
    refuted_before = dict(moved)
    for name, truth, call in _family():
        for n in (6, 12, 15, 16, 17, 20):
            lit = figures(truth, n)
            on, off = on_and_off(lambda: call(float(lit), lit))
            true_n += 1
            refuted_before[name] += off.status == "MISMATCH"
            assert on.status == "CONFIRMED", (name, lit, on.detail)
            if whole(on) == whole(off):
                continue
            moved[name] += 1
            assert off.status == "MISMATCH", (name, lit)
            if name in EXACT:
                assert on.data["settled_exactly"] is True and "rounding_allowance" not in on.data, (name, lit)
                continue
            held = [b for b in on.data.get("bands") or [on.data["band"]] if "rounding" in b]
            assert len(held) == 1 and on.detail.count(HELD) == 1, (name, lit, on.detail)
            assert held[0]["rounding"] == rounding_allowance(held[0]["actual"]) and held[0]["inside"] is True, (name, lit)
        for n in (3, 6, 9, 12):
            lit = figures(truth, n)
            if stated_window(lit) is None:
                continue
            unit = Decimal(repr(2 * stated_window(lit)))
            place = Decimal(1).scaleb(Decimal(lit).as_tuple().exponent)
            wrong = format((Decimal(lit) + (unit if Decimal(lit) >= truth else -unit)).quantize(place), "f")
            if stated_window(wrong) != stated_window(lit):
                continue
            on, off = on_and_off(lambda: call(float(wrong), wrong))
            false_n += 1
            assert on.status == "MISMATCH" and whole(on) == whole(off), (name, wrong, on.detail)
    assert true_n == 2880 and false_n > 1600, (true_n, false_n)
    assert moved == refuted_before, (moved, refuted_before)       # the rule did only that
    assert all(moved.values()), moved                             # and had work to do at every one of the twelve
