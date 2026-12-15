"""A STAGE WITH A FACT MISSING (verifiers.electrical.verify_loaded_gain, verify_miller_input_capacitance, 2026-12-03).

An amplifying stage is a source of open-circuit gain mu behind the resistance inside it, working into a load: its
gain is A = mu * R / (r + R). The capacitance from its input to its output is seen 1 + A times over at the input:
C_in = C_i + C_f * (1 + A). Each claim is fixed only when every fact in its formula is given. With one missing the
checks answer as geometry.quadrilateral_area does: a claim outside the limit the given facts prove is false whatever
the missing fact is, and any other gets no verdict, with the missing fact and the proved limit named.

The truth in the generated families does not come from the formulas the checks use: the gain is found by solving the
output node's current balance by bisection, and the capacitance by adding the charge on each capacitor at the node
voltages. Worked case: mu 20, 10 kilohm inside, 30 kilohm load, gain 15; 3 pF and 8 pF at a gain of 14, 123 pF.
"""
from __future__ import annotations

import math
import random

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.schema import validate_steps
from concordance_core.verifiers import electrical as E

GAIN, MILLER = "electrical.loaded_gain", "electrical.miller_input_capacitance"
STAGE = {"open_circuit_gain": 20, "output_resistance_ohm": 10000, "load_ohm": 30000}
CAPS = {"miller_input_F": 3e-12, "miller_feedback_F": 8e-12}
OHM = {"voltage_V": 12, "current_A": 0.5, "resistance_ohm": 24}
OHM_FALSE = {"voltage_V": 13, "current_A": 0.5, "resistance_ohm": 24}


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def gain(**spec):
    return E.verify_loaded_gain(spec)


def miller(**spec):
    return E.verify_miller_input_capacitance(spec)


def derive(ev):
    r = verify_derivation([{"id": "a", "domain": "electrical", "spec": {"ELEC_VERIFY": ev}}])
    return r, r["trail"][0]


def without(spec, *keys):
    return {k: v for k, v in spec.items() if k not in keys}


# ── the generated families: truth by the circuit, not by the formula ─────────────────────────────────────────────
def _solved_gain(mu, inside, load):
    """The output voltage for one volt in: where the current through the resistance inside equals the current into
    the load, found by bisection."""
    lo, hi = 0.0, mu
    for _ in range(200):
        mid = (lo + hi) / 2
        if (mu - mid) / inside > mid / load:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _charge_per_volt(c_in, c_fb, gain_size):
    """One volt on the input, minus gain_size volts on the output: the charge the input must supply."""
    return c_in * (1.0 - 0.0) + c_fb * (1.0 - (-gain_size))


def _stages(n, seed):
    rng = random.Random(seed)
    return [(rng.uniform(1, 200), 10 ** rng.uniform(1, 6), 10 ** rng.uniform(1, 7)) for _ in range(n)]


def _inputs(n, seed):
    rng = random.Random(seed)
    return [(10 ** rng.uniform(-13, -10), 10 ** rng.uniform(-14, -10), rng.uniform(0, 200)) for _ in range(n)]


STAGES, INPUTS = _stages(200, 20261203), _inputs(200, 20261204)


# ── the gain into a load ─────────────────────────────────────────────────────────────────────────────────────────
def test_three_facts_fix_the_gain():
    assert gain(**STAGE, claimed_loaded_gain=15).status == "CONFIRMED"
    r = gain(**STAGE, claimed_loaded_gain=18)
    assert r.status == "MISMATCH" and r.name == GAIN and r.data["counterexample"]["recomputed"] == pytest.approx(15.0)
    for mu, inside, load in STAGES:
        facts = {"open_circuit_gain": mu, "output_resistance_ohm": inside, "load_ohm": load}
        true = _solved_gain(mu, inside, load)
        assert gain(**facts, claimed_loaded_gain=true).status == "CONFIRMED"
        for off in (0.9, 0.99, 1.01, 1.1):
            assert gain(**facts, claimed_loaded_gain=true * off).status == "MISMATCH"


def test_a_source_with_no_resistance_inside_gives_its_whole_gain_to_any_load():
    assert gain(open_circuit_gain=20, output_resistance_ohm=0, load_ohm=30000, claimed_loaded_gain=20).status == "CONFIRMED"
    assert gain(open_circuit_gain=20, output_resistance_ohm=0, claimed_loaded_gain=20).status == "CONFIRMED"   # no load needed
    assert gain(open_circuit_gain=20, output_resistance_ohm=0, claimed_loaded_gain=15).status == "MISMATCH"


@pytest.mark.parametrize("missing", [("load_ohm",), ("output_resistance_ohm",), ("load_ohm", "output_resistance_ohm")],
                         ids=["no load", "no resistance inside", "neither"])
def test_with_a_fact_missing_no_claim_within_the_limit_is_confirmed(missing):
    for mu, inside, load in STAGES:
        facts = without({"open_circuit_gain": mu, "output_resistance_ohm": inside, "load_ohm": load}, *missing)
        for claim in (_solved_gain(mu, inside, load), mu, mu * 0.999, mu * 0.5, mu * 1e-6):
            r = gain(**facts, claimed_loaded_gain=claim)
            assert r.status == "NOT_APPLICABLE", (facts, claim, r.detail)
            assert r.data["limit"]["above"] == 0.0 and "band" not in r.data
            assert r.data["limit"].get("below", r.data["limit"].get("at_most")) == mu
            assert r.data["need"] == " with ".join(k for k in ("output_resistance_ohm", "load_ohm") if k in missing)


@pytest.mark.parametrize("over", [1.002, 1.02, 3.0])
def test_a_claim_above_the_open_circuit_gain_is_false_whatever_is_missing(over):
    for mu, inside, load in STAGES:
        full = {"open_circuit_gain": mu, "output_resistance_ohm": inside, "load_ohm": load}
        for missing in (("load_ohm",), ("output_resistance_ohm",), ("load_ohm", "output_resistance_ohm")):
            r = gain(**without(full, *missing), claimed_loaded_gain=mu * over)
            assert r.status == "MISMATCH" and "false whatever" in r.detail
            assert r.data["band"]["high"] == mu and r.data["band"]["kind"] == "max" and not r.data["band"]["inside"]
    assert _solved_gain(20, 10000, 1e12) < 20                               # and no load, however large, reaches it


def test_the_worked_case_with_the_load_missing():
    r = gain(open_circuit_gain=20, output_resistance_ohm=10000, claimed_loaded_gain=15)
    assert r.status == "NOT_APPLICABLE" and r.name == GAIN
    assert r.data["limit"] == {"what": "gain", "above": 0.0, "below": 20.0,
                               "reached": "by no load: the gain nears it as the load grows",
                               "holds_for": "every value of load_ohm"}
    assert r.detail == ("the gain into a load needs three facts and two were given. Missing: load_ohm. The gain is "
                        "above 0 and never above 20; claimed 15 is within that: neither confirmed nor refuted")
    over = gain(open_circuit_gain=20, output_resistance_ohm=10000, claimed_loaded_gain=25)
    assert over.detail == ("claimed gain 25 is above 20, the open-circuit gain, which the gain into a load never passes: "
                           "false whatever the load is")
    both = gain(open_circuit_gain=20, claimed_loaded_gain=25)
    assert both.detail.endswith("false whatever the resistance inside the source and the load are")
    r = gain(open_circuit_gain=20, load_ohm=30000, claimed_loaded_gain=15)
    assert r.data["limit"] == {"what": "gain", "above": 0.0, "at_most": 20.0,
                               "reached": "only with no resistance inside the source",
                               "holds_for": "every value of output_resistance_ohm"}


def test_without_the_open_circuit_gain_nothing_limits_it_from_above():
    for facts in ({}, {"load_ohm": 30000}, {"output_resistance_ohm": 10000},
                  {"output_resistance_ohm": 10000, "load_ohm": 30000}):
        for claim in (15, 1e-9, 1e12):
            r = gain(**facts, claimed_loaded_gain=claim)
            assert r.status == "NOT_APPLICABLE" and set(r.data["limit"]) == {"what", "above", "holds_for"}
            assert r.data["need"].startswith("open_circuit_gain") and "nothing given limits it from above" in r.detail


def test_the_missing_facts_named_are_the_ones_not_sent():
    asked = {}
    for keys in ((), ("load_ohm",), ("output_resistance_ohm",), ("open_circuit_gain",), ("open_circuit_gain", "load_ohm"),
                 ("open_circuit_gain", "output_resistance_ohm"), ("output_resistance_ohm", "load_ohm")):
        r = gain(**{k: STAGE[k] for k in keys}, claimed_loaded_gain=15)
        assert r.status == "NOT_APPLICABLE"
        assert r.data["need"] == " with ".join(k for k in STAGE if k not in keys)
        asked[keys] = r.data["framing_question"]
        assert E.verify_loaded_gain(r.data["example"]).status == "CONFIRMED"           # the example is a true packet
        assert all(k in r.data["example"] for k in r.data["need"].split(" with "))
    assert asked[("open_circuit_gain", "output_resistance_ohm")] == "What is the load?"
    assert asked[("open_circuit_gain", "load_ohm")] == "What is the resistance inside the source?"
    assert asked[("open_circuit_gain",)] == "What are the resistance inside the source and the load?"
    assert asked[()] == "What are the open-circuit gain and the resistance inside the source and the load?"
    assert len(set(asked.values())) == 7
    said = [gain(**{k: STAGE[k] for k in keys}, claimed_loaded_gain=15).detail.split(" given.")[0][-9:]
            for keys in ((), ("load_ohm",), ("open_circuit_gain", "load_ohm"))]
    assert said == [" none was", "d one was", " two were"]


@pytest.mark.parametrize("claim", [0, float("inf"), float("nan")])
def test_a_gain_that_is_not_above_zero_and_finite_is_false_on_any_facts(claim):
    assert gain(**STAGE, claimed_loaded_gain=claim).status == "MISMATCH"
    assert gain(open_circuit_gain=20, claimed_loaded_gain=claim).status == "MISMATCH"
    assert gain(load_ohm=30000, claimed_loaded_gain=claim).status == "MISMATCH"
    assert gain(claimed_loaded_gain=claim).status == "MISMATCH"


@pytest.mark.parametrize("more", [
    {"claimed_loaded_gain": "big"}, {"claimed_loaded_gain": None}, {"claimed_loaded_gain": [15]},
    {"claimed_loaded_gain": -15}, {"claimed_loaded_gain": float("-inf")}, {"claimed_loaded_gain": 10 ** 400},
    {"open_circuit_gain": "high"}, {"open_circuit_gain": 0}, {"open_circuit_gain": -20},
    {"open_circuit_gain": float("inf")}, {"open_circuit_gain": float("nan")}, {"open_circuit_gain": 10 ** 400},
    {"output_resistance_ohm": "some"}, {"output_resistance_ohm": -1}, {"output_resistance_ohm": float("inf")},
    {"output_resistance_ohm": float("nan")},
    {"load_ohm": "open"}, {"load_ohm": 0}, {"load_ohm": -30000}, {"load_ohm": float("inf")}, {"load_ohm": float("nan")},
], ids=repr)
def test_a_bad_fact_is_an_error_whatever_else_is_sent(more):
    for base in (STAGE, without(STAGE, "load_ohm"), without(STAGE, "output_resistance_ohm"), {"open_circuit_gain": 20}, {}):
        spec = dict(base, claimed_loaded_gain=15)
        spec.update(more)
        assert E.verify_loaded_gain(spec).status == "ERROR", spec


def test_each_refusal_of_the_gain_says_which_fact_cannot_be():
    assert "reads no sign" in gain(**STAGE, claimed_loaded_gain=-15).detail
    assert "must be numeric" in gain(**dict(STAGE, load_ohm="open"), claimed_loaded_gain=15).detail
    assert "open_circuit_gain must be positive" in gain(open_circuit_gain=0, claimed_loaded_gain=15).detail
    assert "output_resistance_ohm must be zero or more" in gain(output_resistance_ohm=-1, claimed_loaded_gain=15).detail
    assert "load_ohm must be positive" in gain(load_ohm=0, claimed_loaded_gain=15).detail


@pytest.mark.parametrize("wide", [0.5, 1e9, -0.5, "1"])
def test_a_tolerance_sent_with_a_gain_never_loosens_it(wide):
    assert gain(**STAGE, claimed_loaded_gain=15.1, tolerance_relative=wide).status == "MISMATCH"
    assert gain(open_circuit_gain=20, claimed_loaded_gain=20.1, tolerance_relative=wide).status == "MISMATCH"


def test_a_tolerance_sent_with_a_gain_may_tighten():
    assert gain(**STAGE, claimed_loaded_gain=15.01).status == "CONFIRMED"
    assert gain(**STAGE, claimed_loaded_gain=15.01, tolerance_relative=1e-6).status == "MISMATCH"
    assert gain(open_circuit_gain=20, claimed_loaded_gain=20.01).status == "NOT_APPLICABLE"      # the limit's own rounding
    assert gain(open_circuit_gain=20, claimed_loaded_gain=20.01, tolerance_relative=1e-6).status == "MISMATCH"


@pytest.mark.parametrize("scale", [1e-9, 1e-3, 1.0, 1e6, 1e12])
def test_the_gain_is_the_same_at_any_size_of_resistance(scale):
    facts = {"open_circuit_gain": 20, "output_resistance_ohm": 10000 * scale, "load_ohm": 30000 * scale}
    assert gain(**facts, claimed_loaded_gain=15).status == "CONFIRMED"
    assert gain(**facts, claimed_loaded_gain=15.1).status == "MISMATCH"
    assert gain(**without(facts, "load_ohm"), claimed_loaded_gain=15).status == "NOT_APPLICABLE"
    assert gain(**without(facts, "load_ohm"), claimed_loaded_gain=21).status == "MISMATCH"


# ── the capacitance seen at the input ────────────────────────────────────────────────────────────────────────────
def test_the_gain_fixes_the_input_capacitance():
    assert miller(**CAPS, miller_gain=14, claimed_miller_input_F=123e-12).status == "CONFIRMED"
    r = miller(**CAPS, miller_gain=14, claimed_miller_input_F=11e-12)
    assert r.status == "MISMATCH" and r.name == MILLER and r.data["counterexample"]["recomputed"] == pytest.approx(123e-12)
    # 8 pF from input to output at a gain of 14 is seen as 120 pF; a screen that cuts it to 0.025 pF leaves 0.375 pF
    assert miller(miller_input_F=0, miller_feedback_F=8e-12, miller_gain=14, claimed_miller_input_F=120e-12).status == "CONFIRMED"
    assert miller(miller_input_F=0, miller_feedback_F=0.025e-12, miller_gain=14, claimed_miller_input_F=0.375e-12).status == "CONFIRMED"
    assert miller(**CAPS, miller_gain=0, claimed_miller_input_F=11e-12).status == "CONFIRMED"    # no gain: the two added
    for c_in, c_fb, size in INPUTS:
        facts = {"miller_input_F": c_in, "miller_feedback_F": c_fb, "miller_gain": size}
        true = _charge_per_volt(c_in, c_fb, size)
        assert miller(**facts, claimed_miller_input_F=true).status == "CONFIRMED"
        for off in (0.9, 0.99, 1.01, 1.1):
            assert miller(**facts, claimed_miller_input_F=true * off).status == "MISMATCH"
        assert miller(**facts, open_circuit_gain=size + 1, claimed_miller_input_F=true).status == "CONFIRMED"


def test_without_the_gain_the_claim_is_held_to_the_floor_and_left_open():
    for c_in, c_fb, size in INPUTS:
        facts = {"miller_input_F": c_in, "miller_feedback_F": c_fb}
        floor = c_in + c_fb
        for claim in (_charge_per_volt(c_in, c_fb, size), floor, floor * 2, floor * 1e6):
            r = miller(**facts, claimed_miller_input_F=claim)
            assert r.status == "NOT_APPLICABLE" and r.data["need"] == "miller_gain" and "band" not in r.data
            assert r.data["limit"]["at_least"] == floor and "at_most" not in r.data["limit"]
        for under in (0.998, 0.9, 0.0, -1.0):
            r = miller(**facts, claimed_miller_input_F=floor * under)
            assert r.status == "MISMATCH" and "false whatever the gain is" in r.detail
            assert r.data["band"]["low"] == floor and r.data["band"]["kind"] == "min"


def test_the_open_circuit_gain_adds_a_ceiling():
    for c_in, c_fb, size in INPUTS:
        mu = size + 5.0
        facts = {"miller_input_F": c_in, "miller_feedback_F": c_fb, "open_circuit_gain": mu}
        floor, ceiling = c_in + c_fb, _charge_per_volt(c_in, c_fb, mu)
        for claim in (_charge_per_volt(c_in, c_fb, size), floor, ceiling):
            r = miller(**facts, claimed_miller_input_F=claim)
            assert r.status == "NOT_APPLICABLE", r.detail
            assert r.data["limit"]["at_least"] == floor and r.data["limit"]["at_most"] == pytest.approx(ceiling, rel=1e-12)
        assert miller(**facts, claimed_miller_input_F=ceiling * 1.002).status == "MISMATCH"
        assert miller(**facts, claimed_miller_input_F=floor * 0.998).status == "MISMATCH"


def test_the_worked_case_with_the_gain_missing():
    r = miller(**CAPS, claimed_miller_input_F=123e-12)
    assert r.status == "NOT_APPLICABLE" and r.name == MILLER
    assert r.data["limit"] == {"what": "input_capacitance", "unit": "F", "at_least": 11e-12,
                               "reached": "with no gain at all", "holds_for": "every gain"}
    assert r.detail == ("the gain multiplies this capacitance and no gain was given. Missing: miller_gain. The input "
                        "capacitance is at least 1.1e-11 F; claimed 1.23e-10 F is within that: neither confirmed nor refuted")
    assert r.data["framing_question"] == "What is the size of the stage's gain?"
    assert E.verify_miller_input_capacitance(r.data["example"]).status == "CONFIRMED"
    low = miller(**CAPS, claimed_miller_input_F=5e-12)
    assert low.detail == ("claimed capacitance 5e-12 F is below 1.1e-11 F, what the two capacitances come to with no gain "
                          "at all: false whatever the gain is")
    capped = miller(**CAPS, open_circuit_gain=20, claimed_miller_input_F=150e-12)
    assert capped.status == "NOT_APPLICABLE" and capped.data["limit"]["at_most"] == pytest.approx(171e-12)
    assert capped.data["limit"]["holds_for"] == "every gain up to the open-circuit gain"
    assert "at least 1.1e-11 F and at most 1.71e-10 F" in capped.detail
    high = miller(**CAPS, open_circuit_gain=20, claimed_miller_input_F=200e-12)
    assert high.status == "MISMATCH" and "is above 1.71e-10 F" in high.detail and high.detail.endswith("false whatever the gain is")


@pytest.mark.parametrize("scale", [1e-15, 1e-12, 1e-6, 1.0, 1e6])
def test_the_window_is_the_scale_of_the_capacitance_never_a_flat_floor(scale):
    """A capacitance is a millionth of a millionth of a farad. A window with a flat floor a millionth wide would
    hold every claim about one."""
    facts = {"miller_input_F": 3 * scale, "miller_feedback_F": 8 * scale}
    assert miller(**facts, miller_gain=14, claimed_miller_input_F=123 * scale).status == "CONFIRMED"
    for wrong in (124, 122, 11, 0, 246):
        assert miller(**facts, miller_gain=14, claimed_miller_input_F=wrong * scale).status == "MISMATCH", wrong
    assert miller(**facts, claimed_miller_input_F=123 * scale).status == "NOT_APPLICABLE"
    assert miller(**facts, claimed_miller_input_F=10.9 * scale).status == "MISMATCH"
    assert miller(**facts, open_circuit_gain=20, claimed_miller_input_F=172 * scale).status == "MISMATCH"


@pytest.mark.parametrize("claim", [float("inf"), float("-inf"), float("nan")])
def test_a_capacitance_that_is_not_finite_is_false_on_any_facts(claim):
    assert miller(**CAPS, miller_gain=14, claimed_miller_input_F=claim).status == "MISMATCH"
    assert miller(**CAPS, claimed_miller_input_F=claim).status == "MISMATCH"
    assert miller(**CAPS, open_circuit_gain=20, claimed_miller_input_F=claim).status == "MISMATCH"


@pytest.mark.parametrize("more", [
    {"claimed_miller_input_F": "big"}, {"claimed_miller_input_F": None}, {"claimed_miller_input_F": 10 ** 400},
    {"miller_input_F": "small"}, {"miller_input_F": -1e-12}, {"miller_input_F": float("inf")}, {"miller_input_F": float("nan")},
    {"miller_feedback_F": "some"}, {"miller_feedback_F": 0}, {"miller_feedback_F": -8e-12},
    {"miller_feedback_F": float("inf")}, {"miller_feedback_F": float("nan")},
    {"miller_gain": "high"}, {"miller_gain": -14}, {"miller_gain": float("inf")}, {"miller_gain": float("nan")},
    {"open_circuit_gain": "high"}, {"open_circuit_gain": 0}, {"open_circuit_gain": -20}, {"open_circuit_gain": float("nan")},
    {"miller_gain": 14, "open_circuit_gain": 10},                         # more gain than the stage has open-circuit
    {"miller_gain": 20.1, "open_circuit_gain": 20},
], ids=repr)
def test_a_bad_or_contradicting_fact_about_the_capacitance_is_an_error(more):
    for claim in (123e-12, 11e-12, 5e-12, 1.0):
        spec = dict(CAPS, claimed_miller_input_F=claim)
        spec.update(more)
        assert E.verify_miller_input_capacitance(spec).status == "ERROR", spec


def test_a_gain_at_the_open_circuit_gain_is_not_a_contradiction():
    assert miller(**CAPS, miller_gain=20, open_circuit_gain=20, claimed_miller_input_F=171e-12).status == "CONFIRMED"
    assert miller(**CAPS, miller_gain=20.01, open_circuit_gain=20, claimed_miller_input_F=171.08e-12).status == "CONFIRMED"
    r = miller(**CAPS, miller_gain=14, open_circuit_gain=10, claimed_miller_input_F=123e-12)
    assert "contradict each other" in r.detail and "10, and 14 does" in r.detail


@pytest.mark.parametrize("wide", [0.5, 1e9, -0.5, "1"])
def test_a_tolerance_sent_with_a_capacitance_never_loosens_it(wide):
    assert miller(**CAPS, miller_gain=14, claimed_miller_input_F=124e-12, tolerance_relative=wide).status == "MISMATCH"
    assert miller(**CAPS, claimed_miller_input_F=10.9e-12, tolerance_relative=wide).status == "MISMATCH"
    assert miller(**CAPS, open_circuit_gain=20, claimed_miller_input_F=172e-12, tolerance_relative=wide).status == "MISMATCH"


def test_a_tolerance_sent_with_a_capacitance_may_tighten():
    assert miller(**CAPS, miller_gain=14, claimed_miller_input_F=123.1e-12).status == "CONFIRMED"
    assert miller(**CAPS, miller_gain=14, claimed_miller_input_F=123.1e-12, tolerance_relative=1e-6).status == "MISMATCH"
    assert miller(**CAPS, claimed_miller_input_F=10.995e-12).status == "NOT_APPLICABLE"
    assert miller(**CAPS, claimed_miller_input_F=10.995e-12, tolerance_relative=1e-6).status == "MISMATCH"


# ── through the derivation: the verdict, the trail and the guidance ──────────────────────────────────────────────
def test_the_verdicts():
    assert derive(dict(STAGE, claimed_loaded_gain=15))[0]["verdict"] == "HOLDS"
    assert derive(dict(STAGE, claimed_loaded_gain=18))[0]["verdict"] == "BROKEN"
    assert derive({"open_circuit_gain": 20, "claimed_loaded_gain": 25})[0]["verdict"] == "BROKEN"
    assert derive(dict(CAPS, miller_gain=14, claimed_miller_input_F=123e-12))[0]["verdict"] == "HOLDS"
    assert derive(dict(CAPS, claimed_miller_input_F=5e-12))[0]["verdict"] == "BROKEN"
    for ev in ({"open_circuit_gain": 20, "claimed_loaded_gain": 15}, {"claimed_loaded_gain": 15},
               dict(CAPS, claimed_miller_input_F=123e-12), dict(CAPS, open_circuit_gain=20, claimed_miller_input_F=150e-12)):
        r, t = derive(ev)
        assert r["verdict"] == "INCOMPLETE" and t["status"] == "NOT_APPLICABLE" and not r.get("seal")


def test_the_missing_fact_and_the_limit_reach_the_trail():
    _, t = derive({"open_circuit_gain": 20, "output_resistance_ohm": 10000, "claimed_loaded_gain": 15})
    g = t["guidance"]
    assert g["need"] == "load_ohm" and g["limit"]["below"] == 20.0 and g["framing_question"] == "What is the load?"
    assert g["example"]["load_ohm"] == 30000
    assert t["detail"].startswith(GAIN + ": the gain into a load needs three facts")
    _, t = derive(dict(CAPS, claimed_miller_input_F=123e-12))
    assert t["guidance"]["need"] == "miller_gain" and t["guidance"]["limit"]["at_least"] == 11e-12


def test_each_reason_is_whole_inside_the_trail_s_300_characters():
    for ev in ({"claimed_loaded_gain": 1234567.8},
               {"open_circuit_gain": 123456.7, "claimed_loaded_gain": 12345.67},
               {"open_circuit_gain": 123456.7, "load_ohm": 30000, "claimed_loaded_gain": 12345.67},
               {"miller_input_F": 1.234567e-12, "miller_feedback_F": 2.345678e-12, "claimed_miller_input_F": 1.234567e-10},
               {"miller_input_F": 1.234567e-12, "miller_feedback_F": 2.345678e-12, "open_circuit_gain": 123.4567,
                "claimed_miller_input_F": 1.234567e-10}):
        _, t = derive(ev)
        assert t["status"] == "NOT_APPLICABLE" and len(t["detail"]) < 300
        assert t["detail"].endswith("neither confirmed nor refuted") and "Missing: " in t["detail"]


def test_an_open_claim_keeps_the_step_from_confirmed_beside_a_true_ohm_s_law():
    assert derive(OHM)[0]["verdict"] == "HOLDS"                               # the control: alone it holds
    r, t = derive(dict(OHM, open_circuit_gain=20, claimed_loaded_gain=15))
    assert r["verdict"] == "INCOMPLETE" and t["status"] == "NOT_APPLICABLE" and t["guidance"]["need"]
    r, t = derive(dict(OHM, **CAPS, claimed_miller_input_F=123e-12))
    assert r["verdict"] == "INCOMPLETE" and t["guidance"]["need"] == "miller_gain"
    assert derive(dict(OHM, **STAGE, claimed_loaded_gain=15))[0]["verdict"] == "HOLDS"
    assert derive(dict(OHM, **CAPS, miller_gain=14, claimed_miller_input_F=123e-12))[0]["verdict"] == "HOLDS"


def test_a_refutation_beside_an_open_claim_still_refutes():
    assert derive(dict(OHM, open_circuit_gain=20, claimed_loaded_gain=25))[0]["verdict"] == "BROKEN"
    assert derive(dict(OHM_FALSE, open_circuit_gain=20, claimed_loaded_gain=15))[0]["verdict"] == "BROKEN"
    assert derive(dict(OHM, **CAPS, claimed_miller_input_F=5e-12))[0]["verdict"] == "BROKEN"
    # an open gain beside a false capacitance in one packet
    assert derive(dict(CAPS, miller_gain=14, claimed_miller_input_F=11e-12, open_circuit_gain=20,
                       claimed_loaded_gain=15))[0]["verdict"] == "BROKEN"


# ── a later step builds on these ─────────────────────────────────────────────────────────────────────────────────
def test_a_later_step_builds_on_the_gain_once_it_is_fixed():
    """The stage's gain feeds the Miller capacitance by a bind, which reads the gain's value once the stage is
    confirmed. The names a bind reads carry no space, as every other check's do. What the bind hands on while the
    gain is still open (its proved limit, never a value) is pinned in tests/test_limit_down_a_bind.py."""
    def chain(stage, claim):
        return verify_derivation([
            {"id": "s1", "domain": "electrical", "spec": {"ELEC_VERIFY": stage}},
            {"id": "s2", "domain": "electrical", "spec": {"ELEC_VERIFY": dict(CAPS, claimed_miller_input_F=claim)},
             "bind": {"ELEC_VERIFY.miller_gain": "s1.actual_gain"}}])

    out = chain(dict(STAGE, claimed_loaded_gain=15), 131e-12)                                  # 3 + 8 * (1 + 15) pF
    assert out["verdict"] == "HOLDS" and "limit_carried" not in out["trail"][1]
    assert chain(dict(STAGE, claimed_loaded_gain=15), 200e-12)["verdict"] == "BROKEN"
    fixed = (gain(**STAGE, claimed_loaded_gain=15), miller(**CAPS, miller_gain=14, claimed_miller_input_F=123e-12))
    for r in fixed:
        assert r.status == "CONFIRMED" and not [k for k in r.data if " " in k], sorted(r.data)
    assert fixed[0].data["actual_gain"] == pytest.approx(15)
    assert fixed[1].data["actual_input_capacitance"] == pytest.approx(123e-12)


# ── the rules fire on their own fields, and the schema knows them ────────────────────────────────────────────────
def test_each_check_fires_only_on_its_own_claim():
    assert [r.name for r in E.run({"ELEC_VERIFY": dict(STAGE)})] == ["electrical"]
    assert [r.name for r in E.run({"ELEC_VERIFY": dict(STAGE, claimed_loaded_gain=15)})] == [GAIN]
    full = dict(CAPS, miller_gain=14, claimed_miller_input_F=123e-12)
    assert [r.name for r in E.run({"ELEC_VERIFY": full})] == [MILLER]
    for missing in ("miller_input_F", "miller_feedback_F", "claimed_miller_input_F"):
        out = E.run({"ELEC_VERIFY": without(full, missing)})
        assert [r.name for r in out] == ["electrical"] and out[0].status == "NOT_APPLICABLE"
    assert sorted(r.name for r in E.run({"ELEC_VERIFY": dict(full, **STAGE, claimed_loaded_gain=15)})) == [GAIN, MILLER]
    assert [r.name for r in E.run({"ELEC_VERIFY": dict(OHM)})] == ["electrical.ohms_law"]       # the old checks are not woken


def test_the_schema_takes_the_fields_and_names_a_misspelling():
    full = dict(STAGE, claimed_loaded_gain=15, **CAPS, miller_gain=14, claimed_miller_input_F=123e-12)
    assert validate_steps([{"id": "s", "domain": "electrical", "spec": {"ELEC_VERIFY": full}}]) == []
    for wrong, right in (("load_ohms", "load_ohm"), ("miller_gian", "miller_gain"), ("open_circuit_gian", "open_circuit_gain")):
        found = validate_steps([{"id": "s", "domain": "electrical", "spec": {"ELEC_VERIFY": dict(full, **{wrong: 1})}}])
        assert found and found[0]["field"] == wrong and right in found[0]["nearest"][wrong]


def test_the_two_formulas_agree_with_the_circuit():
    assert _solved_gain(20, 10000, 30000) == pytest.approx(15.0, rel=1e-12)
    assert _charge_per_volt(3e-12, 8e-12, 14) == pytest.approx(123e-12, rel=1e-12)
    assert math.isclose(_solved_gain(9, 9250, 1e15), 9.0, rel_tol=1e-9)        # a huge load: all but the whole gain


def test_the_window_is_the_scale_of_the_gain_never_a_flat_floor():
    small = {"open_circuit_gain": 0.001, "output_resistance_ohm": 1000, "load_ohm": 1000}      # a stage that loses
    assert gain(**small, claimed_loaded_gain=0.0005).status == "CONFIRMED"
    assert gain(**small, claimed_loaded_gain=0.0006).status == "MISMATCH"
    assert gain(open_circuit_gain=0.001, claimed_loaded_gain=0.0011).status == "MISMATCH"
    assert gain(open_circuit_gain=0.001, claimed_loaded_gain=0.0009).status == "NOT_APPLICABLE"
