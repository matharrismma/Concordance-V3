"""A VERDICT THE DOUBLES GAVE IS OPENED AGAIN, BOTH WAYS (verifiers.mathematics, verifiers.base, 2026-12-04).

Every check recomputes in doubles. The rule of 2026-12-03 (test_the_engines_own_rounding.py) opened a REFUTATION again
wherever something more exact could be asked, so that no true claim is refuted by the engine's own rounding. Its mirror
was left: a FALSE claim that is the doubles' own rounding was confirmed. "0.1 + 0.2 = 0.30000000000000004" held, and
was called exact to 17 figures. "10000000000000000 + 5.455 - 10000000000000000 = 6.00000" held, and the true 5.455 was
refuted when it was sent with no literal.

Now a verdict the doubles gave is asked again wherever something more exact can be asked, and the more exact answer
stands either way:

  - mathematics.numeric, at the window the doubles used (mathematics._opened_again): the claim's stated figures, the
    float-noise window of a one-figure claim, or the flat relative window of a claim sent with no literal;
  - mathematics.equality, where both sides are plain numbers and a double took part (mathematics._differ_exactly);
  - mathematics.inequality, the same (mathematics._decided_exactly);
  - compound interest and molar mass, against the steadier value and the unrounded sum (base.judged_again).

Where a check has doubles and nothing else (geometry, kinetic energy, a conversion) nothing is changed, and that part
of the mirror remains. A true claim the doubles confirm is recorded exactly as it was.

The control in these tests switches this rule off on the same tree and leaves the rule of 2026-12-03 on. The truth in
the generated family comes from 60-digit decimals, never from the checks.
"""
from __future__ import annotations

import json
import random
from decimal import ROUND_HALF_EVEN, Decimal, getcontext

import pytest
import sympy as sp

from concordance_core.config import EngineConfig
from concordance_core.mcp import server
from concordance_core.verifiers import base as B
from concordance_core.verifiers import finance, mathematics, periodic_table
from concordance_core.verifiers.base import stated_window

BIG = "10000000000000000 + 5.455 - 10000000000000000"       # 5.455; the doubles give 6.0
ROUNDED = "only through their own rounding"


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def one_way(first, again):
    """base.judged_again as it was on 2026-12-03: only a refutation was opened again."""
    if first.status != "MISMATCH":
        return first
    second = again()
    return second if second is not None and second.status == "CONFIRMED" else first


def switch_off(monkeypatch):
    """THE CONTROL: the same tree with this rule off. The exact forms are not asked about a verdict the doubles gave,
    and a confirmation on a looser value is not opened again."""
    for asked in ("_opened_again", "_differ_exactly", "_decided_exactly"):
        monkeypatch.setattr(mathematics, asked, lambda *a, **k: None)
    monkeypatch.setattr(B, "judged_again", one_way)


def never(*a, **k):
    raise AssertionError("the exact forms were asked where they must not be")


def whole(r):
    return json.dumps([r.status, r.detail, r.data], sort_keys=True, default=str)


def on_and_off(call):
    """The same call with the rule on, then off."""
    on = call()
    with pytest.MonkeyPatch.context() as mp:
        switch_off(mp)
        off = call()
    return on, off


def numeric(expr, lit, **more):
    return mathematics.verify_numeric({"numeric_expr": expr, "claimed_value": float(lit), "claimed_literal": lit, **more})


def bare(expr, claimed, **more):
    return mathematics.verify_numeric({"numeric_expr": expr, "claimed_value": claimed, **more})


def equality(expr, lit, **more):
    return mathematics.verify_equality({"expr_a": expr, "expr_b": lit, "claimed_literal": lit, **more})


def equal(a, b, **more):
    return mathematics.verify_equality({"expr_a": a, "expr_b": b, **more})


def compare(lhs, op, rhs):
    return mathematics.verify_inequality({"lhs": lhs, "op": op, "rhs": rhs})


def daily(lit):
    return finance.verify_compound_interest({"principal": 60294, "rate": 0.079, "compounding_per_year": 365, "years": 37,
                                             "claimed_future_value": float(lit), "claimed_future_value_as_written": lit})


def molar(formula, lit):
    return periodic_table.verify_molar_mass({"formula": formula, "claimed_molar_mass": float(lit), "claimed_literal": lit})


def ask(text):
    return server._call_tool("verify", {"claim": text, "seal": False}, EngineConfig())


# ── numeric: a claim that states its figures ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("expr, lit, exact, right", [
    ("0.1+0.2", "0.30000000000000004", "0.3", 16),                          # the doubles' own sum, written out
    ("sqrt(2)", "1.4142135623730951", "1.4142135623730950488", 16),         # the double nearest the root: 5.1e-17 off
    ("pi*84.524", "265.53997745202366", "265.53997745202368369", 16),
    ("29.5*1.59 + 1e-25", "46.90", "46.905", 3),                            # a hair past the edge of its window
])
def test_a_false_claim_the_doubles_confirm_is_refuted_and_the_refutation_says_why(expr, lit, exact, right):
    on, off = on_and_off(lambda: numeric(expr, lit))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH"
    d = on.data
    assert d["settled_exactly"] is True and d["doubles_agree"] is True
    assert d["exact_value"] == exact and d["figures_right"] == right
    assert d["stated_literal"] == lit and d["claimed"] == float(lit) and d["computed"] == off.data["computed"]
    assert "band" not in d and "counterexample" not in d and "exact" not in d     # no band of doubles refuted it
    assert on.detail == (f"{expr} = {exact} on the exact forms, at 60 digits; the claim {lit} is outside the half unit its "
                         f"{d['stated_sigfigs']} stated figure(s) earn (it is right to {right}). The doubles give "
                         f"{d['computed']!r} and agree with the claim {ROUNDED}.")


def test_a_sum_that_cancels_is_judged_on_its_exact_value_at_any_number_of_figures():
    on, off = on_and_off(lambda: numeric(BIG, "6.00000"))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH" and on.data["exact_value"] == "5.455"
    assert "figures_right" not in on.data and "(it is right to" not in on.detail      # not one figure of it is right
    held = numeric(BIG, "5.455")
    assert held.status == "CONFIRMED" and held.data["settled_exactly"] is True and held.data["exact"] is True
    assert held.detail.startswith(f"{BIG} = 5.455; the claim 5.455 is right to the 4 significant figure(s) it states.")
    near = numeric(BIG, "5.46")                                                       # half a unit away: the edge
    assert near.status == "CONFIRMED" and near.data["approximation"] is True and near.data["exact_value"] == "5.455"
    assert near.detail.endswith("the exact value is 5.455, not 5.46.")                # never the doubles' 6
    assert numeric(BIG, "5.47").status == "MISMATCH" and numeric(BIG, "16.0").status == "MISMATCH"


@pytest.mark.parametrize("expr, lit", [
    ("0.1+0.2", "0.3"), ("0.1+0.2", "0.30"), ("sqrt(2)", "1.41421"), ("29.5*1.59", "46.90"), ("29.5*1.59", "46.91"),
    ("pi", "3.14159"), ("exp(4.37)", "79.04"), ("2 + 1e-12", "2"), ("1e16 + 3 - 1e16", "3"), ("sqrt(150)", "12"),
])
def test_a_true_claim_the_doubles_confirm_is_recorded_exactly_as_it_was(expr, lit):
    on, off = on_and_off(lambda: numeric(expr, lit))
    assert on.status == "CONFIRMED" and whole(on) == whole(off)
    assert "settled_exactly" not in on.data and "exact_value" not in on.data


def test_a_false_claim_the_doubles_refute_is_recorded_exactly_as_it_was():
    for expr, lit in (("sqrt(2)", "1.42"), ("0.1+0.2", "0.31"), (BIG, "16.0"), ("pi", "3.141592653589795")):
        on, off = on_and_off(lambda: numeric(expr, lit))
        assert on.status == "MISMATCH" and whole(on) == whole(off), (expr, lit)


# ── numeric: one stated figure ───────────────────────────────────────────────────────────────────────────────────
def test_a_one_figure_claim_is_asked_at_its_own_window_and_earns_no_more():
    expr = "10000000000000000 + 2.4 - 10000000000000000"                              # 2.4; the doubles give 2.0
    on, off = on_and_off(lambda: numeric(expr, "2"))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH" and "figures_right" not in on.data
    assert on.detail == (f"{expr} = 2.4 on the exact forms, at 60 digits; the claim 2 is not that value, and one stated "
                         f"figure earns no window. The doubles give 2.0 and agree with the claim {ROUNDED}.")
    lost = "10000000000000000 + 3.0 - 10000000000000000"                              # 3; the doubles give 4.0
    on, off = on_and_off(lambda: numeric(lost, "3"))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED"
    assert on.data["settled_exactly"] is True and on.data["exact"] is True and on.data["exact_value"] == "3"
    assert numeric(lost, "4").status == "MISMATCH"                                    # the doubles' own value, refuted


# ── numeric: a claim sent with no literal ────────────────────────────────────────────────────────────────────────
def test_a_claim_with_no_literal_is_judged_on_the_exact_value_both_ways():
    on, off = on_and_off(lambda: bare(BIG, 5.455))
    assert off.status == "MISMATCH" and on.status == "CONFIRMED"                      # the true value had been refuted
    assert on.detail == (f"{BIG} = 5.455 on the exact forms, at 60 digits, and the claim 5.455 is within 1e-06 of that. "
                         f"The doubles give 6.0, which loses the value to their own rounding.")
    assert on.data["settled_exactly"] is True and on.data["exact"] is True and on.data["exact_value"] == "5.455"
    assert on.data["band"]["inside"] is True and on.data["computed"] == 6.0
    on, off = on_and_off(lambda: bare(BIG, 6.0))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH"                      # and the doubles' own confirmed
    assert on.detail == (f"{BIG} = 5.455 on the exact forms, at 60 digits; the claim 6.0 is not within 1e-06 of that. "
                         f"The doubles give 6.0 and agree with the claim {ROUNDED}.")
    assert on.data["doubles_agree"] is True and "band" not in on.data and "stated_literal" not in on.data
    assert "the claim 6 is not within 1e-06" in bare(BIG, 6).detail                   # an integer is shown as it was sent
    assert bare(BIG, "5.455").status == "CONFIRMED" and bare(BIG, "6").status == "MISMATCH"
    assert "within 1e-09 of that" in bare(BIG, 5.455, rel_tol=1e-9).detail            # the window is the caller's own


def test_a_claim_with_no_literal_that_the_flat_window_allows_is_recorded_as_it_was():
    for expr, claimed in (("0.1+0.2", 0.30000000000000004), ("0.1+0.2", 0.3), ("sqrt(2)", 1.4142135623730951),
                          ("sqrt(2)", 1.414214), ("sqrt(2)", 1.5), ("29.5*1.59", 46.905)):
        on, off = on_and_off(lambda: bare(expr, claimed))
        assert whole(on) == whole(off), (expr, claimed)


def test_a_claim_of_zero_is_never_asked(monkeypatch):
    """No value is small relative to zero, so no relative window can judge one: a claim of zero is settled where it
    always was, on a proof of zero, and ten minted seals rest on that result reading as it does."""
    monkeypatch.setattr(mathematics, "_opened_again", never)
    r = bare("0.1+0.2-0.3", 0)
    assert r.status == "CONFIRMED" and r.data["exact"] is True and r.detail.endswith("is exact.")
    assert "settled_exactly" not in r.data and "exact_value" not in r.data
    assert numeric("1 - 1", "0").status == "CONFIRMED"
    numeric("0.1+0.2-0.3", "0")                              # with the literal "0" too, whatever it is then judged
    assert bare("1e16 + 1 - 1e16", 0).status == "MISMATCH"


def test_a_literal_that_is_not_the_claims_own_is_never_asked(monkeypatch):
    monkeypatch.setattr(mathematics, "_opened_again", never)
    r = mathematics.verify_numeric({"numeric_expr": "0.1+0.2", "claimed_value": 0.30000000000000004, "claimed_literal": "9.0"})
    assert r.status == "CONFIRMED" and r.data["literal_not_the_claim"] is True


# ── a hedge ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_hedged_claim_is_asked_at_the_window_its_hedge_earns():
    for check in (numeric, equality):
        on, off = on_and_off(lambda: check(BIG, "6.00", hedged=True))
        assert off.status == "CONFIRMED" and on.status == "MISMATCH"
        assert "6.00 is outside the whole unit its 3 stated figure(s) earn with a hedge" in on.detail
        assert check(BIG, "5.46", hedged=True).status == "CONFIRMED"                  # 0.005 away, and it earns 0.01
        assert check(BIG, "5.47", hedged=True).status == "MISMATCH"                   # 0.015 away


@pytest.mark.parametrize("value, lit, half, want", [
    ("5.4", "5", 0.5, "CONFIRMED"), ("5.5", "5", 0.5, "CONFIRMED"), ("5.51", "5", 0.5, "MISMATCH"),
    ("5.9", "5", 0.5, "MISMATCH"), ("6.4", "6", 0.5, "CONFIRMED"), ("6.6", "6", 0.5, "MISMATCH"),
    ("54", "50", 5.0, "CONFIRMED"), ("56", "50", 5.0, "MISMATCH"), ("59", "50", 5.0, "MISMATCH"),
])
def test_one_hedged_figure_is_granted_the_half_unit_and_no_more(value, lit, half, want):
    """"About 5" earns ±0.5 (base.stated_window: a hedge doubles the half unit of two or more figures and only
    GRANTS it to one). The exact forms had been asked with a whole unit, and "about 5" held for 5.9."""
    expr = f"10000000000000000 + {value} - 10000000000000000"
    assert stated_window(lit, True) == half and stated_window(lit, False) is None
    for check in (numeric, equality):
        assert check(expr, lit, hedged=True).status == want, check.__name__
        assert check(expr, lit).status == "MISMATCH", check.__name__                  # unhedged, one figure is exact
    assert mathematics._within_exactly(expr, [], lit, True) is (want == "CONFIRMED")
    assert mathematics._within_exactly(expr, [], lit, False) is None


def test_the_refutation_of_one_hedged_figure_names_the_half_unit_it_was_granted():
    expr = "10000000000000000 + 6.6 - 10000000000000000"                              # 6.6; the doubles give 6.0
    assert "the claim 6 is outside the half unit a hedge grants its 1 stated figure." in numeric(expr, "6", hedged=True).detail
    assert "and 6 is outside the half unit a hedge grants its 1 stated figure (±0.5)" in equality(expr, "6", hedged=True).detail


@pytest.mark.parametrize("sig, hedged, want", [
    (3, False, "the half unit its 3 stated figure(s) earn"), (3, None, "the half unit its 3 stated figure(s) earn"),
    (3, True, "the whole unit its 3 stated figure(s) earn with a hedge"),
    (1, True, "the half unit a hedge grants its 1 stated figure"), (1, False, "the half unit its 1 stated figure(s) earn"),
])
def test_the_window_in_words(sig, hedged, want):
    assert mathematics._earned(sig, hedged) == want


# ── where the exact forms cannot tell ────────────────────────────────────────────────────────────────────────────
def test_where_the_exact_forms_cannot_tell_the_doubles_verdict_stands(monkeypatch):
    calls = (lambda: numeric("0.1+0.2", "0.30000000000000004"), lambda: numeric(BIG, "6.00000"), lambda: bare(BIG, 6.0),
             lambda: bare(BIG, 5.4550001), lambda: equality("0.1 + 0.2", "0.30000000000000004"),
             lambda: equal("10000000000000000 + 1.5 - 10000000000000000", "2"), lambda: compare("0.1 + 0.2", ">", "0.3"),
             lambda: numeric("10000000000000000 + 2.4 - 10000000000000000", "2"))
    with pytest.MonkeyPatch.context() as mp:
        switch_off(mp)
        off = [whole(call()) for call in calls]
    assert [whole(call()) for call in calls] != off
    monkeypatch.setattr(mathematics, "_sign_exactly", lambda gap: None)               # sixty digits show no sign
    assert [whole(call()) for call in calls] == off


def test_what_sixty_digits_cannot_show_never_holds_a_claim_the_doubles_refute(monkeypatch):
    edge = "(sin(1)**2 + cos(1)**2) * 1.55"                                           # 1.55, and sympy cannot prove it
    assert mathematics._within_exactly(edge, [], "1.5", False) is None                # half a unit away, unprovably
    assert numeric("1/3", "0.34").status == "MISMATCH"
    monkeypatch.setattr(mathematics, "_sign_exactly", lambda gap: None)
    assert mathematics._within_exactly("0.15*8.3", [], "1.25", False) is None         # no sign is no answer, never a yes
    assert numeric("1/3", "0.34").status == "MISMATCH"
    assert equality("1/3", "0.34").status == "MISMATCH"


# ── equality ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_two_numbers_the_doubles_call_equal_are_asked_exactly():
    a = "10000000000000000 + 1.5 - 10000000000000000"                                 # 1.5; the doubles give 2.0
    on, off = on_and_off(lambda: equal(a, "2"))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH"
    assert on.detail == (f"{a} = 1.5 on the exact forms, at 60 digits, and that is not 2; the doubles call the two equal "
                         f"{ROUNDED}")
    assert on.data == {"settled_exactly": True, "doubles_agree": True, "exact_value": "1.5"}
    assert equal(a, "1.5").status == "CONFIRMED"


@pytest.mark.parametrize("a, lit, exact, right, tol", [
    ("0.1 + 0.2", "0.30000000000000004", "0.3", 16, 5e-18),
    ("sqrt(2)", "1.4142135623730951", "1.4142135623730950488", 16, 5e-17),
    ("29.5*1.59 + 1e-25", "46.90", "46.905", 3, 0.005),
    (BIG, "6.00000", "5.455", None, 5e-06),
])
def test_equality_refutes_a_stated_claim_the_doubles_put_inside_its_window(a, lit, exact, right, tol):
    on, off = on_and_off(lambda: equality(a, lit))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH"
    sig = on.data["stated_sigfigs"]
    want = {"settled_exactly": True, "doubles_agree": True, "exact_value": exact, "stated_sigfigs": sig, "stated_tolerance_abs": tol}
    if right is not None:
        want["figures_right"] = right
    assert on.data == want
    assert on.detail == (f"{a} = {exact} on the exact forms, at 60 digits, and {lit} is outside the half unit its {sig} "
                         f"stated figure(s) earn (±{tol:g})" + (f": it is right to {right}" if right is not None else "")
                         + f"; the doubles agree with it {ROUNDED}")


@pytest.mark.parametrize("spec", [
    {"expr_a": "1.1*1.05", "expr_b": "1.16", "claimed_literal": "1.16"}, {"expr_a": "sqrt(2)", "expr_b": "1.41421", "claimed_literal": "1.41421"},
    {"expr_a": "1/3", "expr_b": "0.3333333333333333", "claimed_literal": "0.3333333333333333"},
    {"expr_a": "0.5 + 0.25", "expr_b": "0.75"}, {"expr_a": "0.1 + 0.2", "expr_b": "0.3"}, {"expr_a": "2.5", "expr_b": "5/2"},
    {"expr_a": "1e16 + 2 - 1e16", "expr_b": "2.0"}, {"expr_a": "0.1*3", "expr_b": "0.3"},
    {"expr_a": BIG, "expr_b": "5.455", "claimed_literal": "5.455"},
])
def test_a_true_equality_is_recorded_exactly_as_it_was(spec):
    on, off = on_and_off(lambda: mathematics.verify_equality(spec))
    assert on.status == "CONFIRMED" and whole(on) == whole(off)


def test_equality_asks_only_where_both_sides_are_numbers_and_a_double_took_part(monkeypatch):
    monkeypatch.setattr(mathematics, "_differ_exactly", never)
    assert equal("x + x", "2*x", variables=["x"]).status == "CONFIRMED"
    assert equal("0.5*x + 0.5*x", "x", variables=["x"]).status == "CONFIRMED"         # a symbol: judged as it was
    assert equal("1/3 + 1/3", "2/3").status == "CONFIRMED"                            # no double anywhere
    assert equal("sqrt(2)*sqrt(3)", "sqrt(6)").status == "CONFIRMED"
    assert equal("1/3", "0.3333333333333333").status == "MISMATCH"                    # the doubles already refute it


def test_a_claim_held_at_its_edge_by_the_exact_forms_is_not_asked_twice(monkeypatch):
    monkeypatch.setattr(mathematics, "_differ_exactly", never)
    r = equality("1.1*1.05", "1.15")                                                  # 1.155: settled exactly, 2026-12-03
    assert r.status == "CONFIRMED" and r.data["settled_exactly"] is True


def test_a_literal_that_is_not_the_claimed_side_earns_the_claim_no_window():
    a = "10000000000000000 + 1.5 - 10000000000000000"                                 # 1.5; the doubles give 2.0
    r = equal(a, "2", claimed_literal="1.5")                                          # 1.5 is not the number claimed
    assert r.status == "MISMATCH" and "that is not 2" in r.detail and "stated_sigfigs" not in r.data


def test_a_hedge_that_cannot_be_read_leaves_the_confirmation_as_it_was():
    spec = {"expr_a": "0.5 + 0.25", "expr_b": "0.75", "hedged": ["not", "a", "flag"]}
    on, off = on_and_off(lambda: mathematics.verify_equality(spec))
    assert on.status == "CONFIRMED" and whole(on) == whole(off)
    assert mathematics._differ_exactly("0.1 + 0.2", "0.30000000000000004", [], "0.30000000000000004", ["bad"]) is None


# ── inequality ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("lhs, op, rhs, want, was", [
    ("0.1 + 0.2", ">", "0.3", "MISMATCH", "CONFIRMED"),                               # in doubles the sum is 0.30000000000000004
    ("0.1 + 0.2", "<=", "0.3", "CONFIRMED", "MISMATCH"),
    ("7.452 + 5.8", ">", "13.25199999999999999999", "CONFIRMED", "MISMATCH"),
])
def test_an_inequality_of_two_numbers_is_decided_on_the_exact_forms(lhs, op, rhs, want, was):
    on, off = on_and_off(lambda: compare(lhs, op, rhs))
    assert on.status == want and off.status == was
    said = "holds" if want == "CONFIRMED" else "is false"
    assert on.detail == (f"{lhs} {op} {rhs} {said}, settled on the exact forms at 60 digits; the doubles round the two "
                         f"sides and say otherwise")


@pytest.mark.parametrize("lhs, op, rhs, want", [
    ("0.1 + 0.2", "<", "0.4", "CONFIRMED"), ("0.1 + 0.2", ">=", "0.3", "CONFIRMED"), ("0.1 + 0.2", "<", "0.3", "MISMATCH"),
    ("1/3 + 1/3", "<", "1", "CONFIRMED"), ("x**2 + 0.1", ">=", "0.1", "CONFIRMED"), ("2.5", ">", "3", "MISMATCH"),
])
def test_an_inequality_the_doubles_get_right_is_recorded_exactly_as_it_was(lhs, op, rhs, want):
    on, off = on_and_off(lambda: compare(lhs, op, rhs))
    assert on.status == want and whole(on) == whole(off) and "exact forms" not in on.detail


def test_an_inequality_is_asked_only_of_two_numbers_where_a_double_took_part(monkeypatch):
    asked = []
    monkeypatch.setattr(mathematics, "_decided_exactly", lambda *a, **k: asked.append(a))   # answers None: cannot tell
    assert compare("1/3 + 1/3", "<", "1").status == "CONFIRMED"                       # no double anywhere
    assert compare("sqrt(2)", "<", "3/2").status == "CONFIRMED"
    assert compare("x**2 + 0.1", ">=", "0.1").status == "CONFIRMED"                   # a symbol
    assert asked == []
    assert compare("0.1 + 0.2", ">=", "0.3").status == "CONFIRMED" and len(asked) == 1


# ── the looser values: a power, a rounded sum ────────────────────────────────────────────────────────────────────
def test_compound_interest_refutes_a_claim_that_is_the_powers_own_rounding():
    """60,294 at 7.9%, daily, 37 years: 1,120,932.62342416594. The power lands 1.3e-6 high, at ...6234255, and
    "1120932.62343" is inside half a unit of that. It is false: the true value rounds to ...342."""
    on, off = on_and_off(lambda: daily("1120932.62343"))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH"
    d = on.data
    assert d["recomputed_as"] == "P·exp(n·t·log1p(r/n))" and d["power_form_value"] == off.data["actual_future_value"]
    assert d["counterexample"]["recomputed"] == d["actual_future_value"] and d["band"]["inside"] is False
    assert abs(d["actual_future_value"] - 1120932.62342416594) < 1e-8
    for lit in ("1120932.62342", "1120932.6234", "1120932.62", "1120932.62341", "1120934"):
        on, off = on_and_off(lambda: daily(lit))
        assert whole(on) == whole(off), lit


def test_molar_mass_refutes_the_rounded_sum_padded_with_a_zero():
    """Na 22.98976928 + Cl 35.45 = 58.43976928, shown as 58.439769. "58.4397690" states a ninth figure, and the ninth
    figure of the sum is 3."""
    on, off = on_and_off(lambda: molar("NaCl", "58.4397690"))
    assert off.status == "CONFIRMED" and on.status == "MISMATCH"
    assert on.data["unrounded_sum"] == on.data["actual_molar_mass"] and on.data["band"]["inside"] is False
    for lit in ("58.4397693", "58.44", "58.439769", "58.43976928", "58.45"):
        on, off = on_and_off(lambda: molar("NaCl", lit))
        assert whole(on) == whole(off), lit


# ── a plain sentence ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text", [
    "0.1 + 0.2 = 0.30000000000000004", "0.1 + 0.2 is 0.30000000000000004", "sqrt(2) is 1.4142135623730951",
    "(1.0000001 - 1) * 10000000 = 1.0000000005838672", "10000000000000000 + 1.5 - 10000000000000000 = 2",
    "1.1 * 1.1 = 1.2100000000000002", "The molar mass of NaCl is 58.4397690 g/mol.",
])
def test_a_false_sentence_that_held_is_broken(text):
    assert ask(text)["verdict"] == "BROKEN"
    with pytest.MonkeyPatch.context() as mp:
        switch_off(mp)
        assert ask(text)["verdict"] == "HOLDS"


@pytest.mark.parametrize("text", [
    "0.1 + 0.2 = 0.3", "sqrt(2) is 1.41421", "sqrt(2) = 1.4142135623730950", "1.1 * 1.1 = 1.21", "1/3 = 0.3333333333333333",
    "10000000000000000 + 1.5 - 10000000000000000 = 1.5", "The molar mass of NaCl is 58.44 g/mol.",
])
def test_a_true_sentence_holds_with_the_rule_and_without_it(text):
    assert ask(text)["verdict"] == "HOLDS"
    with pytest.MonkeyPatch.context() as mp:
        switch_off(mp)
        assert ask(text)["verdict"] == "HOLDS"


def test_a_root_right_to_its_figures_is_not_refuted_by_a_residual_that_cancels():
    """sqrt(2) is 1.41421356237309505: "1.41421356237310" is 4.95e-15 away, and half a unit of its last place is
    5e-15. The doubles lose the second figure of x*x - 2 where it cancels, and that had pushed the root out."""
    text = "x^2 = 2 has solution x = 1.41421356237310"
    assert ask(text)["verdict"] == "HOLDS"
    with pytest.MonkeyPatch.context() as mp:
        switch_off(mp)
        assert ask(text)["verdict"] == "BROKEN"
    assert ask("x^2 = 2 has solution x = 1.41421356237311")["verdict"] == "BROKEN"    # a whole unit farther
    assert ask("x^2 = 2 has solution x = 1.4142135623730951")["verdict"] == "BROKEN"  # 5.1e-17 away; half a unit is 5e-17


# ── the helpers ──────────────────────────────────────────────────────────────────────────────────────────────────
R = sp.Rational


@pytest.mark.parametrize("gap, want", [
    (R(1, 3) - R(1, 3), 0), (R(1, 10 ** 30), 1), (-R(1, 10 ** 30), -1),
    (sp.sqrt(2) - R("1.4142135623730951"), -1), (sp.sqrt(2) - R("1.4142135623730950"), 1), (sp.pi - 3, 1),
    (sp.sqrt(2) * sp.sqrt(3) - sp.sqrt(6), 0),                                       # sympy proves it zero
    (sp.sin(1) ** 2 + sp.cos(1) ** 2 - 1, None),                                     # zero, and sixty digits cannot show it
    (sp.oo, None), (sp.I, None), (sp.nan, None),
])
def test_the_sign_of_an_exact_difference_or_none(gap, want):
    assert mathematics._sign_exactly(gap) == want and (want is None) is (mathematics._sign_exactly(gap) is None)


@pytest.mark.parametrize("text, want", [("0.1 + 1/3", True), ("1e16", True), ("1.0", True), ("1/3 + sqrt(2)", False),
                                        ("2", False), ("pi", False)])
def test_whether_a_double_took_part(text, want):
    assert mathematics._has_float(mathematics._parse(text, [])) is want
    assert mathematics._has_float(mathematics._parse("2", []), mathematics._parse(text, [])) is want
    assert mathematics._has_float("not a sympy value") is False


@pytest.mark.parametrize("expr, names, text, rel, want, of_actual", [
    ("0.1+0.2", [], "0.3", 1e-6, True, True), (BIG, [], "6", 1e-6, False, False), (BIG, [], "5.455", 1e-6, True, True),
    ("1000000", [], "1000001", 1e-6, True, True),                                    # the edge counts as inside
    ("1000000", [], "1000002", 1e-6, False, False),
    ("100", [], "102", 0.0197, True, False),                                         # 2 is within 1.97% of 102, not of 100
    ("100", [], "99.005", 0.01, True, True),                                         # 0.995 is within 1% of 100, not of 99.005
    ("2 + 1e-12", [], "2", 1e-9, True, True),
    ("0.1+0.2-0.3", [], "0", 1e-6, True, True),                                      # equal: nothing to weigh
    ("0.1+0.2", [], "0", 1e-6, None, None),                                          # a claim of zero is not judged this way
    ("0.1+0.2", [], "abc", 1e-6, None, None), ("1/0", [], "1", 1e-6, None, None), ("x + 1", ["x"], "2", 1e-6, None, None),
])
def test_whether_a_claim_is_close_on_the_exact_forms(expr, names, text, rel, want, of_actual):
    assert mathematics._close_exactly(expr, names, text, rel) is want
    assert mathematics._close_exactly(expr, names, text, rel, of_actual=True) is of_actual


def test_the_three_windows_a_verdict_is_opened_again_at():
    assert mathematics._opened_again(BIG, [], "stated", "5.455", False, 1e-6) is True
    assert mathematics._opened_again(BIG, [], "stated", "5.46", False, 1e-6) is True          # half a unit away
    assert mathematics._opened_again(BIG, [], "stated", "5.47", False, 1e-6) is False
    assert mathematics._opened_again(BIG, [], "stated", "5.47", True, 1e-6) is False          # 0.015 away, 0.01 earned
    assert mathematics._opened_again(BIG, [], "stated", "5.456", True, 1e-6) is True           # a whole unit away, hedged
    assert mathematics._opened_again(BIG, [], "stated", "5.456", False, 1e-6) is False
    assert mathematics._opened_again(BIG, [], "one figure", "5", False, 1e-6) is False
    assert mathematics._opened_again("5 + 1e-12", [], "one figure", "5", False, 1e-6) is True
    assert mathematics._opened_again("5 + 1e-6", [], "one figure", "5", False, 1e-3) is False  # 1e-9, never the caller's
    assert mathematics._opened_again("5 + 1e-6", [], "relative", "5", False, 1e-3) is True
    assert mathematics._opened_again("5 + 1e-6", [], "relative", "5", False, 1e-9) is False
    # one figure is weighed against the value itself, a claim with no literal against the larger of the two
    assert mathematics._opened_again("2 - 0.000000002", [], "one figure", "2", False, 1e-6) is False
    assert mathematics._close_exactly("2 - 0.000000002", [], "2", 1e-9) is True
    assert numeric("2 - 0.000000002", "2").status == "MISMATCH"
    assert mathematics._opened_again("1", [], "relative", "1.0000010000005", False, 1e-6) is True
    assert mathematics._close_exactly("1", [], "1.0000010000005", 1e-6, of_actual=True) is False
    for mode in (None, "other", ""):
        assert mathematics._opened_again(BIG, [], mode, "5.455", False, 1e-6) is None


@pytest.mark.parametrize("expr, want", [
    ("0.1+0.2", "0.3"), ("sqrt(2)", "1.4142135623730950488"), ("2**0.5", "1.4142135623730950488"), (BIG, "5.455"),
    ("10**-30", "1e-30"), ("100000000000000000000*3", "3e+20"), ("7", "7"), ("-2.50", "-2.5"),
    ("1/0", None), ("x + 1", None), ("sqrt(-1)", None),
])
def test_the_exact_value_as_it_is_shown(expr, want):
    assert mathematics._exact_text(expr, []) == want


@pytest.mark.parametrize("expr, lit, want", [
    ("sqrt(2)", "1.4142135623730951", 16), ("0.1+0.2", "0.30000000000000004", 16), ("pi", "3.141592653589795", 15),
    ("pi", "3.15", 2), ("29.5*1.59 + 1e-25", "46.90", 3),
    (BIG, "6.00000", None), (BIG, "16.0", None),                                     # not its first figure
    ("1/3", "0.333", 2),                                                             # never every figure it states
    ("1.5", "2.00", 1),                                                              # the edge of a figure counts as right
    ("pi", "abc", None), ("x + 1", "2.5", None),
])
def test_how_many_stated_figures_of_a_refuted_claim_are_right(expr, lit, want):
    assert mathematics._figures_right(expr, [], lit) == want


@pytest.mark.parametrize("lhs, op, rhs, want", [
    ("0.1 + 0.2", ">", "0.3", False), ("0.1 + 0.2", ">=", "0.3", True), ("0.1 + 0.2", "<", "0.3", False),
    ("0.1 + 0.2", "<=", "0.3", True), ("0.1", "<", "0.2", True), ("0.2", "<=", "0.1", False), ("0.2", ">", "0.1", True),
    ("sin(1)**2 + cos(1)**2", "<=", "1", None), ("1/0", "<", "1", None),
])
def test_an_inequality_of_two_numbers_on_the_exact_forms(lhs, op, rhs, want):
    assert mathematics._decided_exactly(lhs, op, rhs, "x") is want


# ── the census, in small ─────────────────────────────────────────────────────────────────────────────────────────
def figures(x, n):
    q = Decimal(1).scaleb(x.adjusted() - n + 1)
    return format(x.quantize(q, rounding=ROUND_HALF_EVEN), "f")


def _cases():
    """Sums that cancel, where the doubles lose the value, and plain products, where they keep it."""
    getcontext().prec = 60
    rng = random.Random(20261204)
    for i in range(36):
        x = Decimal(str(round(rng.uniform(0.5, 50), rng.randrange(1, 4))))
        if i % 3 == 0:
            yield f"10000000000000000 + {x} - 10000000000000000", x
        elif i % 3 == 1:
            yield f"1e16 + {x} - 1e16", x
        else:
            y = Decimal(str(round(rng.uniform(0.5, 50), 2)))
            yield f"{x}*{y}", x * y


ROUTES = (
    ("numeric, literal", lambda e, lit: numeric(e, lit), "stated"),
    ("numeric, no literal", lambda e, lit: bare(e, float(lit)), "relative"),
    ("equality, literal", lambda e, lit: equality(e, lit), "stated"),
    ("equality, no literal", lambda e, lit: equal(e, lit), "equal"),
)


def _is_true(rule, lit, truth):
    claim = Decimal(lit)
    if rule == "stated":
        return abs(claim - truth) <= Decimal(repr(stated_window(lit)))
    if rule == "equal":
        return claim == truth
    claim = Decimal(repr(float(lit)))                         # the number as the check receives it
    return abs(claim - truth) <= Decimal("1e-6") * max(abs(claim), abs(truth))


def test_in_mathematics_no_false_value_holds_no_true_one_is_refuted_and_nothing_else_moves():
    """36 generated expressions, truth from 60-digit decimals, each claimed three ways (the doubles' own value to 6
    figures, the truth to 6, the truth to 12) on four routes. Every true claim holds and every false one is refuted.
    A result differs from the rule off only where that verdict was wrong, and both kinds of wrong were there."""
    confirmed_false = dict.fromkeys((r[0] for r in ROUTES), 0)
    refuted_true = dict(confirmed_false)
    n = 0
    for expr, truth in _cases():
        seen = bare(expr, float(truth)).data["computed"]
        for lit in (figures(Decimal(repr(seen)), 6), figures(truth, 6), figures(truth, 12)):
            for route, call, rule in ROUTES:
                true = _is_true(rule, lit, truth)
                on, off = on_and_off(lambda: call(expr, lit))
                n += 1
                assert on.status == ("CONFIRMED" if true else "MISMATCH"), (route, expr, lit, on.detail)
                if whole(on) == whole(off):
                    continue
                assert off.status == ("MISMATCH" if true else "CONFIRMED"), (route, expr, lit, off.detail)
                (refuted_true if true else confirmed_false)[route] += 1
    assert n == 36 * 3 * 4
    assert all(confirmed_false.values()), confirmed_false                 # the mirror, on every route
    assert refuted_true["numeric, no literal"] > 0 and sum(refuted_true.values()) == refuted_true["numeric, no literal"]
