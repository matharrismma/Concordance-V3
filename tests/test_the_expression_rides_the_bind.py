"""THE EXPRESSION RIDES THE BIND (verifiers/mathematics.py, 2026-12-04).

A step of a derivation binds an input to another step's confirmed output. An equality, a derivative and an
antiderivative handed none, so a chain typed the confirmed expression again in its next step and nothing held the two
texts to be one: of 9 true chains bound by an expression, 0 read HOLDS, each stopping at an unresolved binding.

Now each of the three hands on what it read, under the field it read it by, once it is confirmed: `expr_a` and
`expr_b`; `function` and `claimed_derivative`; `integrand` and `claimed_antiderivative`. It is the text as given and
never an expression printed back from a value. The step that takes it reads each name in it by its own variables. An
equality held only to a stated precision hands on the numbers it compared, as before, and no expression. Nothing
here enters a trail or a seal: a step's data is read by a bind and travels no further.
"""
from __future__ import annotations

import json

import pytest
import sympy

from concordance_core import receipts
from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import mathematics as M

KEY = "MATH_VERIFY"
HANDED = {"expr_a", "expr_b", "function", "claimed_derivative", "integrand", "claimed_antiderivative"}


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")
    M._ensure_sympy()


def step(sid, spec, bind=None):
    made = {"id": sid, "domain": "mathematics", "spec": {KEY: spec}}
    if bind:
        made["bind"] = {f"{KEY}.{field}": ref for field, ref in bind.items()}
    return made


def derivative(sid="d1", claimed="3*x**2"):
    return step(sid, {"function": "x**3", "variable": "x", "claimed_derivative": claimed})


def equality(sid="e1", right="x**2 + 2*x + 1"):
    return step(sid, {"expr_a": "(x + 1)**2", "expr_b": right, "variables": ["x"]})


def antiderivative(sid="i1", claimed="sin(x)"):
    return step(sid, {"integrand": "cos(x)", "variable": "x", "claimed_antiderivative": claimed})


SURFACE = step("form", {"expr_a": "(R*cos(t))**2*(R*sin(t))**2 + (R*sin(t))**4", "expr_b": "R**4*sin(t)**2",
                        "variables": ["R", "t"]})
STATED = step("p1", {"expr_a": "pi", "expr_b": "3.14", "claimed_literal": "3.14"})

# Each second step is true of what the first confirmed.
HOLDS = {
    "derivative to derivative": [derivative(), step("d2", {"variable": "x", "claimed_derivative": "6*x"},
                                                    {"function": "d1.claimed_derivative"})],
    "derivative to antiderivative": [derivative(), step("i2", {"variable": "x", "claimed_antiderivative": "x**3"},
                                                        {"integrand": "d1.claimed_derivative"})],
    "derivative to equality": [derivative(), step("e2", {"expr_b": "3*x*x", "variables": ["x"]},
                                                  {"expr_a": "d1.claimed_derivative"})],
    "the function of a derivative": [derivative(), step("e2", {"expr_b": "x*x*x", "variables": ["x"]},
                                                        {"expr_a": "d1.function"})],
    "equality to derivative": [equality(), step("d2", {"variable": "x", "claimed_derivative": "2*x + 2"},
                                                {"function": "e1.expr_b"})],
    "the other side of an equality": [equality(), step("d2", {"variable": "x", "claimed_derivative": "2*(x + 1)"},
                                                       {"function": "e1.expr_a"})],
    "antiderivative to equality": [antiderivative(), step("e2", {"expr_b": "sin(x)", "variables": ["x"]},
                                                          {"expr_a": "i1.claimed_antiderivative"})],
    "antiderivative and back": [antiderivative(), step("d2", {"variable": "x"},
                                                       {"function": "i1.claimed_antiderivative",
                                                        "claimed_derivative": "i1.integrand"})],
    "a surface's area element": [SURFACE, step("d2", {"variable": "t", "claimed_derivative": "2*R**4*sin(t)*cos(t)"},
                                               {"function": "form.expr_b"})],
    "three in a row": [derivative(), step("d2", {"variable": "x", "claimed_derivative": "6*x"},
                                          {"function": "d1.claimed_derivative"}),
                       step("d3", {"variable": "x", "claimed_derivative": "6"}, {"function": "d2.claimed_derivative"})],
    "listed after the step that reads it": [step("d2", {"variable": "x", "claimed_derivative": "6*x"},
                                                 {"function": "d1.claimed_derivative"}), derivative()],
    "by exact decimals": [step("e1", {"expr_a": "0.1 + 0.2", "expr_b": "0.3"}),
                          step("e2", {"expr_b": "3/10"}, {"expr_a": "e1.expr_b"})],
}
# The second step is false of what the first confirmed.
BROKEN = {
    "derivative to derivative": [derivative(), step("d2", {"variable": "x", "claimed_derivative": "5*x"},
                                                    {"function": "d1.claimed_derivative"})],
    "equality to derivative": [equality(), step("d2", {"variable": "x", "claimed_derivative": "2*x"},
                                                {"function": "e1.expr_b"})],
    "antiderivative to equality": [antiderivative(), step("e2", {"expr_b": "cos(x)", "variables": ["x"]},
                                                          {"expr_a": "i1.claimed_antiderivative"})],
    # what the caller typed in a bound field is true alone, and it is not what is read
    "a bound field typed as well": [derivative(), step("d2", {"function": "x**2", "variable": "x",
                                                              "claimed_derivative": "2*x"},
                                                       {"function": "d1.claimed_derivative"})],
}
# The first step is false: it hands nothing on, and the step that would read it is never run.
FORGED = {
    "a derivative": [derivative(claimed="3*x"), step("d2", {"variable": "x", "claimed_derivative": "3"},
                                                     {"function": "d1.claimed_derivative"})],
    "an equality": [equality(right="x**2 + 1"), step("d2", {"variable": "x", "claimed_derivative": "2*x"},
                                                     {"function": "e1.expr_b"})],
    "an antiderivative": [antiderivative(claimed="-sin(x)"), step("e2", {"expr_b": "-sin(x)", "variables": ["x"]},
                                                                  {"expr_a": "i1.claimed_antiderivative"})],
}
# A key the step does not hand on.
UNRESOLVED = {
    "the default key": [derivative(), step("d2", {"variable": "x", "claimed_derivative": "6*x"}, {"function": "d1.actual"})],
    "a derivative's sides": [derivative(), step("d2", {"variable": "x", "claimed_derivative": "6*x"}, {"function": "d1.expr_b"})],
    "an equality's integrand": [equality(), step("d2", {"variable": "x", "claimed_derivative": "2"}, {"function": "e1.integrand"})],
    "held to a stated precision": [STATED, step("d2", {"variable": "x", "claimed_derivative": "0"}, {"function": "p1.expr_b"})],
    "its other side": [STATED, step("d2", {"variable": "x", "claimed_derivative": "0"}, {"function": "p1.expr_a"})],
}


def by_id(out):
    return {entry["id"]: entry for entry in out["trail"]}


@pytest.mark.parametrize("name", HOLDS)
def test_a_true_chain_bound_by_an_expression_holds(name):
    out = verify_derivation(HOLDS[name])
    assert out["verdict"] == "HOLDS" and {entry["status"] for entry in out["trail"]} == {"CONFIRMED"}


@pytest.mark.parametrize("name", BROKEN)
def test_a_step_false_of_what_it_was_handed_is_broken(name):
    out = verify_derivation(BROKEN[name])
    assert out["verdict"] == "BROKEN"
    assert [entry["status"] for entry in out["trail"]] == ["CONFIRMED", "MISMATCH"]


@pytest.mark.parametrize("name", FORGED)
def test_a_false_step_hands_nothing_on(name):
    out = verify_derivation(FORGED[name])
    assert out["verdict"] == "BROKEN"
    first, second = out["trail"]
    assert first["status"] == "MISMATCH" and second["status"] == "NOT_APPLICABLE"
    assert second["unresolved_binding"] and "unresolved binding" in second["detail"]


@pytest.mark.parametrize("name", UNRESOLVED)
def test_a_key_the_step_does_not_hand_on_stays_unresolved(name):
    out = verify_derivation(UNRESOLVED[name])
    assert out["verdict"] == "INCOMPLETE"
    first, second = out["trail"]
    assert first["status"] == "CONFIRMED" and second["status"] == "NOT_APPLICABLE" and second["unresolved_binding"]


def test_an_equality_held_to_a_stated_precision_still_hands_on_its_numbers():
    r = M.verify_equality(STATED["spec"][KEY])
    assert r.status == "CONFIRMED" and not HANDED & set(r.data) and r.data["claimed"] == 3.14


# -- what each check hands on, and when --------------------------------------------------------------------------------

def test_a_confirmed_derivative_hands_on_the_two_texts_as_given():
    r = M.verify_derivative({"function": " x^3", "variable": "x", "claimed_derivative": "x**2*3"})
    assert r.status == "CONFIRMED" and r.data == {"function": " x^3", "claimed_derivative": "x**2*3"}


def test_a_confirmed_antiderivative_hands_on_the_two_texts_as_given():
    r = M.verify_integral({"integrand": "cos(x) ", "variable": "x", "claimed_antiderivative": "1*sin(x)"})
    assert r.status == "CONFIRMED" and r.data == {"integrand": "cos(x) ", "claimed_antiderivative": "1*sin(x)"}


def test_a_confirmed_equality_hands_on_its_two_sides_as_given():
    r = M.verify_equality({"expr_a": " (x + 1)^2", "expr_b": "1 + x*2 + x^2 ", "variables": ["x"]})
    assert r.status == "CONFIRMED" and r.data == {"expr_a": " (x + 1)^2", "expr_b": "1 + x*2 + x^2 "}


def test_an_equality_confirmed_by_expanding_hands_them_on_too(monkeypatch):
    monkeypatch.setattr(M, "simplify", lambda _value: sympy.Symbol("unsettled"))
    r = M.verify_equality({"expr_a": "(x + 1)**2", "expr_b": "x**2 + 2*x + 1", "variables": ["x"]})
    assert r.status == "CONFIRMED" and r.data == {"expr_a": "(x + 1)**2", "expr_b": "x**2 + 2*x + 1"}


def test_an_equality_confirmed_by_exact_decimals_hands_them_on_beside_its_value():
    r = M.verify_equality({"expr_a": "0.1 + 0.2", "expr_b": "0.3"})
    assert r.status == "CONFIRMED" and r.data == {"exact_rational": "3/10", "expr_a": "0.1 + 0.2", "expr_b": "0.3"}


@pytest.mark.parametrize("check,spec,data", (
    (M.verify_derivative, {"function": "x**3", "variable": "x", "claimed_derivative": "3*x"},
     {"computed": "3*x**2", "claimed": "3*x"}),
    (M.verify_integral, {"integrand": "cos(x)", "variable": "x", "claimed_antiderivative": "-sin(x)"},
     {"derivative_of_claim": "-cos(x)", "integrand": "cos(x)"}),
    (M.verify_equality, {"expr_a": "x + 1", "expr_b": "x + 2", "variables": ["x"]}, None),
    (M.verify_equality, {"expr_a": "x/x", "expr_b": "1", "variables": ["x"]}, None),          # a pole on one side
))
def test_a_refuted_claim_says_what_it_said_before(check, spec, data):
    r = check(spec)
    assert r.status == "MISMATCH" and r.data == data


@pytest.mark.parametrize("check,spec", (
    (M.verify_derivative, {"function": "x**", "variable": "x", "claimed_derivative": "3*x"}),
    (M.verify_integral, {"integrand": "cos(x", "variable": "x", "claimed_antiderivative": "sin(x)"}),
    (M.verify_equality, {"expr_a": "x +", "expr_b": "x"}),
    (M.verify_derivative, {"function": "x**3"}),
    (M.verify_integral, {"integrand": "cos(x)"}),
    (M.verify_equality, {"expr_a": "x"}),
))
def test_a_claim_with_no_verdict_hands_on_no_expression(check, spec):
    r = check(spec)
    assert r.status not in ("CONFIRMED", "MISMATCH") and not HANDED & set(r.data or {})


# -- what crosses is the text ------------------------------------------------------------------------------------------

def test_the_text_crosses_and_no_printed_value_does():
    """sympy prints a float to 15 digits, and 0.1 + 0.2 is 0.30000000000000004: a printed side would not be the side."""
    first = step("e1", {"expr_a": "(0.1 + 0.2)*x", "expr_b": "x*(0.2 + 0.1)", "variables": ["x"]})
    assert str(M._parse("(0.1 + 0.2)*x", ["x"])) != "(0.1 + 0.2)*x"
    out = verify_derivation([first, step("e2", {"expr_b": "(0.1 + 0.2)*x", "variables": ["x"]}, {"expr_a": "e1.expr_b"})])
    assert out["verdict"] == "HOLDS"
    assert M.verify_equality(first["spec"][KEY]).data["expr_b"] == "x*(0.2 + 0.1)"


def test_the_step_that_takes_a_text_reads_its_names_by_its_own_variables():
    """E is a symbol where a step lists it and the number e where one does not. The text is handed on, and each step
    reads it for itself: here the second step, which lists only x, reads x*E as x times e."""
    first = step("e1", {"expr_a": "E*x", "expr_b": "x*E", "variables": ["E", "x"]})
    as_e = step("d2", {"variable": "x", "claimed_derivative": "exp(1)"}, {"function": "e1.expr_b"})
    assert verify_derivation([first, as_e])["verdict"] == "HOLDS"


# -- nothing here reaches a trail or a seal -----------------------------------------------------------------------------

def _keys(value):
    if isinstance(value, dict):
        return set(value) | {key for inner in value.values() for key in _keys(inner)}
    if isinstance(value, (list, tuple)):
        return {key for inner in value for key in _keys(inner)}
    return set()


@pytest.mark.parametrize("name", HOLDS)
def test_what_is_handed_on_enters_no_trail_and_no_seal(name):
    out = verify_derivation(HOLDS[name])
    record = receipts.record_from_derivation(out, domain="mathematics").to_dict()
    for entry in out["trail"]:
        assert "data" not in entry and not HANDED & (set(entry) - {"spec"})
    sealed = json.loads(json.dumps(record, default=str))
    assert not HANDED & _keys(sealed)


def test_the_list_of_what_is_handed_on_is_the_fields_the_three_checks_read():
    confirmed = (M.verify_equality({"expr_a": "x", "expr_b": "x", "variables": ["x"]}),
                 M.verify_derivative({"function": "x", "claimed_derivative": "1"}),
                 M.verify_integral({"integrand": "1", "claimed_antiderivative": "x"}))
    assert set().union(*(set(r.data) for r in confirmed)) == HANDED
