"""A PROVED LIMIT TRAVELS DOWN A BIND (derivation.verify_derivation, verifiers.base.limit_in, 2026-12-03).

A check that reads a claim it cannot settle answers with the missing fact and the limit it could prove. Until now
that answer stopped at the step: a later step that built on the open one was never run, so a claim the given facts
already refuted, two steps down, read INCOMPLETE. Now the open step's limit is handed to the step that binds from it,
as a limit and never as a value, into an input whose module declares it takes one (LIMIT_INPUTS). That step can be
refuted, is never confirmed, and names the step where the fact is really missing, so one answer settles the branch.

Worked chain: a stage of open-circuit gain 20 behind 10 kilohm, its load missing, so its gain is above 0 and below 20.
Its gain multiplies 8 pF beside 3 pF: the input capacitance is above 11 pF and below 171 pF. A claim of 200 pF is
false whatever the load is. With the load (30 kilohm) the gain is 15 and the capacitance 131 pF.
"""
from __future__ import annotations

import math
import random
import sys
import types

import pytest

from concordance_core import derivation as D
from concordance_core import verifiers as V
from concordance_core.derivation import verify_derivation
from concordance_core.schema import _analyse, _module_for, validate_steps
from concordance_core.verifiers import electrical as E
from concordance_core.verifiers.base import band, bound, confirm, limit_in, mismatch, na

MILLER = "electrical.miller_input_capacitance"
OPEN_STAGE = {"open_circuit_gain": 20, "output_resistance_ohm": 10000, "claimed_loaded_gain": 15}
CAPS = {"miller_input_F": 3e-12, "miller_feedback_F": 8e-12}
CARRIED = "ELEC_VERIFY.miller_gain_limit<-s1.actual_gain"


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def chain(claim, stage=OPEN_STAGE, caps=CAPS, ref="s1.actual_gain", into="ELEC_VERIFY.miller_gain", reverse=False, **more):
    steps = [{"id": "s1", "domain": "electrical", "spec": {"ELEC_VERIFY": dict(stage)}},
             {"id": "s2", "domain": "electrical", "spec": {"ELEC_VERIFY": dict(caps, claimed_miller_input_F=claim, **more)},
              "bind": {into: ref}}]
    out = verify_derivation(steps[::-1] if reverse else steps)
    return out, {t["id"]: t for t in out["trail"]}


def miller(**spec):
    return E.verify_miller_input_capacitance(spec)


# ── the worked chain ─────────────────────────────────────────────────────────────────────────────────────────────
def test_a_claim_the_open_step_s_limit_refutes_is_broken_at_the_step_that_makes_it():
    out, t = chain(200e-12)
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "s2"
    assert t["s1"]["status"] == "NOT_APPLICABLE" and t["s2"]["status"] == "MISMATCH"
    assert t["s2"]["detail"] == (MILLER + ": claimed capacitance 2e-10 F is above 1.71e-10 F, what it comes to at a gain of "
                                 "20, the most the limit given for the gain allows: false whatever the gain is within it")
    assert t["s2"]["limit_carried"] == [CARRIED] and t["s2"]["builds_on_unconfirmed"] == ["s1"]
    assert "guidance" not in t["s2"]                                      # refuted whatever the load is: it awaits nothing
    out, t = chain(5e-12)
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "s2"
    assert "is below 1.1e-11 F" in t["s2"]["detail"] and "the least the limit given for the gain allows" in t["s2"]["detail"]


def test_a_claim_inside_the_limit_stays_open_and_names_where_the_fact_is_missing():
    out, t = chain(131e-12)
    assert out["verdict"] == "INCOMPLETE" and out["broken_at"] is None and not out.get("seal")
    s2 = t["s2"]
    assert s2["status"] == "NOT_APPLICABLE" and s2["link_ok"] is False and s2["builds_on_unconfirmed"] == ["s1"]
    assert s2["limit_carried"] == [CARRIED] and "unresolved_binding" not in s2
    g = s2["guidance"]
    assert sorted(g) == ["awaits", "limit", "need"]                       # no question of its own, and no example
    assert g["awaits"] == [{"step": "s1", "need": "load_ohm"}] and g["need"] == "miller_gain"
    assert g["limit"] == {"what": "input_capacitance", "unit": "F", "above": pytest.approx(11e-12),
                          "below": pytest.approx(171e-12), "holds_for": "every gain within the limit given"}
    assert s2["detail"] == (MILLER + ": the gain was given as a limit, which fixes no value. Missing: miller_gain. The "
                            "input capacitance is above 1.1e-11 F and below 1.71e-10 F; claimed 1.31e-10 F is within that: "
                            "neither confirmed nor refuted")
    # the branch asks one question, where the fact is missing
    asked = [(x["id"], x["guidance"]["framing_question"]) for x in out["trail"] if "framing_question" in x.get("guidance", {})]
    assert asked == [("s1", "What is the load?")]


def test_the_step_ran_on_the_limit_and_on_nothing_the_caller_left_at_that_path():
    """A value written at the bound path is the caller's, not the source's. While the source is open it is removed,
    never read: left in, the check would be handed a value and a limit together."""
    out, t = chain(35e-12, miller_gain=3)                                 # 3 + 8 * (1 + 3) pF: true only of the stale 3
    ran_on = t["s2"]["_spec"]["ELEC_VERIFY"]
    assert "miller_gain" not in ran_on and ran_on["miller_gain_limit"] == {"what": "gain", "above": 0.0, "below": 20.0}
    assert out["verdict"] == "INCOMPLETE" and t["s2"]["status"] == "NOT_APPLICABLE"
    out, t = chain(200e-12, miller_gain=24)                               # the stale 24 would make 200 pF true
    assert out["verdict"] == "BROKEN" and t["s2"]["status"] == "MISMATCH"


def test_the_one_answer_settles_the_whole_branch():
    full = dict(OPEN_STAGE, load_ohm=30000)
    out, t = chain(131e-12, stage=full)
    assert out["verdict"] == "HOLDS" and "limit_carried" not in t["s2"] and t["s2"]["status"] == "CONFIRMED"
    assert t["s2"]["_spec"]["ELEC_VERIFY"]["miller_gain"] == pytest.approx(15)
    assert "miller_gain_limit" not in t["s2"]["_spec"]["ELEC_VERIFY"]
    out, t = chain(140e-12, stage=full)                                   # inside the limit, and false once the gain is known
    assert chain(140e-12)[0]["verdict"] == "INCOMPLETE"
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "s2"


@pytest.mark.parametrize("claim", [5e-12, 131e-12, 200e-12])
def test_the_order_the_steps_are_listed_in_changes_nothing(claim):
    a, ta = chain(claim)
    b, tb = chain(claim, reverse=True)
    assert a["verdict"] == b["verdict"] and a["broken_at"] == b["broken_at"]
    for sid in ("s1", "s2"):
        assert {k: v for k, v in ta[sid].items() if k != "refutations"} == {k: v for k, v in tb[sid].items() if k != "refutations"}


def test_on_generated_stages_a_limit_refutes_only_what_every_load_refutes_and_never_confirms():
    rng = random.Random(20261203)
    refuted = 0
    for _ in range(60):
        mu, r, load = rng.uniform(5, 100), 10 ** rng.uniform(3, 5), 10 ** rng.uniform(3, 6)
        c_in, c_fb = 10 ** rng.uniform(-13, -10), 10 ** rng.uniform(-13, -10)
        gain = mu * load / (r + load)
        stage = {"open_circuit_gain": mu, "output_resistance_ohm": r, "claimed_loaded_gain": gain}
        caps = {"miller_input_F": c_in, "miller_feedback_F": c_fb}
        floor, ceiling, true_c = c_in + c_fb, c_in + c_fb * (1 + mu), c_in + c_fb * (1 + gain)
        for claim, want in ((true_c, "INCOMPLETE"), (ceiling * 1.05, "BROKEN"), (floor * 0.95, "BROKEN")):
            out, t = chain(claim, stage=stage, caps=caps)
            assert out["verdict"] == want, (mu, r, load, claim, out["verdict"], t["s2"]["detail"])
            assert t["s2"]["status"] != "CONFIRMED"
            if want == "BROKEN":
                refuted += 1
                for _load in range(4):                                    # false whatever the load is: try other loads
                    other = 10 ** rng.uniform(1, 8)
                    again, _ = chain(claim, stage=dict(stage, load_ohm=other, claimed_loaded_gain=mu * other / (r + other)),
                                     caps=caps)
                    assert again["verdict"] == "BROKEN", (mu, r, other, claim)
        assert chain(true_c, stage=dict(stage, load_ohm=load), caps=caps)[0]["verdict"] == "HOLDS"
    assert refuted == 120


# ── what does not travel: everything stays as it was ─────────────────────────────────────────────────────────────
def _unresolved(t, ref="s1.actual_gain", into="ELEC_VERIFY.miller_gain"):
    return (t["s2"]["status"] == "NOT_APPLICABLE" and t["s2"]["detail"] == f"unresolved binding(s): {into}<-{ref}"
            and t["s2"]["unresolved_binding"] == [f"{into}<-{ref}"] and "limit_carried" not in t["s2"]
            and "guidance" not in t["s2"])


def test_only_an_open_claim_hands_on_a_limit():
    out, t = chain(200e-12, stage=dict(OPEN_STAGE, claimed_loaded_gain=25))          # the stage's own claim is refuted
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "s1" and _unresolved(t)
    out, t = chain(200e-12, stage=dict(OPEN_STAGE, claimed_loaded_gain=-1))          # the stage's check errors
    assert out["verdict"] == "SYSTEM_ERROR" and _unresolved(t)
    out, t = chain(200e-12, stage={"voltage_V": 12})                                 # no check reads the stage at all
    assert out["verdict"] == "INCOMPLETE" and _unresolved(t)


@pytest.mark.parametrize("ref", ["s1", "s1.actual", "s1.actual_area", "s1.claimed_gain", "s1.limit", "s1.gain"])
def test_a_limit_travels_only_for_the_output_it_was_proved_for(ref):
    out, t = chain(200e-12, ref=ref)
    assert out["verdict"] == "INCOMPLETE" and _unresolved(t, ref=ref)


@pytest.mark.parametrize("into", ["ELEC_VERIFY.miller_feedback_F", "ELEC_VERIFY.open_circuit_gain", "ELEC_VERIFY.gain",
                                  "miller_gain_limit", "ELEC_VERIFY.miller_gain_limit"])
def test_a_limit_travels_only_into_an_input_its_module_declares(into):
    out, t = chain(200e-12, into=into)
    assert out["verdict"] == "INCOMPLETE" and _unresolved(t, into=into)


def test_with_the_declaration_withdrawn_the_bind_is_unresolved_as_before(monkeypatch):
    monkeypatch.setattr(E, "LIMIT_INPUTS", ())
    out, t = chain(200e-12)
    assert out["verdict"] == "INCOMPLETE" and _unresolved(t)


def test_an_open_claim_in_another_domain_is_not_handed_to_an_input_that_declares_nothing():
    quad = {"id": "s1", "domain": "geometry", "spec": {"GEOM_VERIFY": {
        "quad_a": 7, "quad_b": 24, "quad_c": 20, "quad_d": 15, "claimed_quad_area": 200}}}
    rect = {"id": "s2", "domain": "geometry", "spec": {"GEOM_VERIFY": {"quad_a": 7, "quad_b": 24, "quad_c": 20, "quad_d": 15,
                                                                         "claimed_quad_area": 300}},
            "bind": {"GEOM_VERIFY.quad_diagonal": "s1.actual_area"}}
    out = verify_derivation([quad, rect])
    t = {x["id"]: x for x in out["trail"]}
    assert t["s2"]["unresolved_binding"] == ["GEOM_VERIFY.quad_diagonal<-s1.actual_area"] and "limit_carried" not in t["s2"]


def test_every_declared_input_is_one_the_module_reads_both_ways():
    V._load_plugins()
    seen = 0
    for domain, path in sorted(V.VERIFIERS.items()):
        names = D._limit_inputs(domain)
        if not names:
            continue
        seen += 1
        fields = set(_analyse(_module_for(domain))["fields"])
        for name in names:
            assert name in fields and name + "_limit" in fields, (domain, name)
    assert seen >= 1 and D._limit_inputs("electrical") == ("miller_gain",)
    assert D._limit_inputs("geometry") == () and D._limit_inputs("no such domain") == () and D._limit_inputs("") == ()


# ── the limit as an input, with no bind at all ───────────────────────────────────────────────────────────────────
def test_a_caller_may_send_the_limit_directly():
    lim = {"above": 10, "below": 20}                                      # 3 + 8 * 11 = 91 pF, 3 + 8 * 21 = 171 pF
    r = miller(**CAPS, miller_gain_limit=lim, claimed_miller_input_F=123e-12)
    assert r.status == "NOT_APPLICABLE" and r.data["need"] == "miller_gain"
    assert r.data["limit"] == {"what": "input_capacitance", "unit": "F", "above": pytest.approx(91e-12),
                               "below": pytest.approx(171e-12), "holds_for": "every gain within the limit given"}
    assert r.data["framing_question"] == "What is the size of the stage's gain?"
    low = miller(**CAPS, miller_gain_limit=lim, claimed_miller_input_F=80e-12)
    assert low.status == "MISMATCH" and low.detail == (
        "claimed capacitance 8e-11 F is below 9.1e-11 F, what the two capacitances come to at a gain of 10, the least "
        "the limit given for the gain allows: false whatever the gain is within it")
    assert miller(**CAPS, miller_gain_limit=lim, claimed_miller_input_F=180e-12).status == "MISMATCH"


def test_each_side_keeps_whether_its_end_is_included():
    r = miller(**CAPS, miller_gain_limit={"at_least": 10, "at_most": 20}, claimed_miller_input_F=123e-12)
    assert r.data["limit"] == {"what": "input_capacitance", "unit": "F", "at_least": pytest.approx(91e-12),
                               "at_most": pytest.approx(171e-12), "holds_for": "every gain within the limit given"}
    assert "is at least 9.1e-11 F and at most 1.71e-10 F" in r.detail
    r = miller(**CAPS, miller_gain_limit={"below": 20}, claimed_miller_input_F=123e-12)          # one side only
    assert r.data["limit"] == {"what": "input_capacitance", "unit": "F", "at_least": pytest.approx(11e-12),
                               "below": pytest.approx(171e-12), "reached": "with no gain at all",
                               "holds_for": "every gain within the limit given"}
    low = miller(**CAPS, miller_gain_limit={"below": 20}, claimed_miller_input_F=5e-12)
    assert low.status == "MISMATCH" and low.detail.endswith("with no gain at all: false whatever the gain is")
    r = miller(**CAPS, miller_gain_limit={"above": 10}, claimed_miller_input_F=1e-6)             # no high side: no ceiling
    assert r.status == "NOT_APPLICABLE" and "below" not in r.data["limit"] and "at_most" not in r.data["limit"]
    assert miller(**CAPS, miller_gain_limit={"above": 10}, claimed_miller_input_F=80e-12).status == "MISMATCH"


def test_the_open_circuit_gain_and_the_limit_each_bound_the_gain_and_the_lower_ceiling_holds():
    r = miller(**CAPS, miller_gain_limit={"above": 0, "below": 20}, open_circuit_gain=15, claimed_miller_input_F=123e-12)
    assert r.data["limit"]["at_most"] == pytest.approx(131e-12) and "below" not in r.data["limit"]
    assert r.data["limit"]["holds_for"] == "every gain within the limit given up to the open-circuit gain"
    over = miller(**CAPS, miller_gain_limit={"above": 0, "below": 20}, open_circuit_gain=15, claimed_miller_input_F=150e-12)
    assert over.status == "MISMATCH" and "at the open-circuit gain" in over.detail
    r = miller(**CAPS, miller_gain_limit={"above": 0, "below": 20}, open_circuit_gain=50, claimed_miller_input_F=150e-12)
    assert r.status == "NOT_APPLICABLE" and r.data["limit"]["below"] == pytest.approx(171e-12)
    clash = miller(**CAPS, miller_gain_limit={"above": 30, "below": 40}, open_circuit_gain=20, claimed_miller_input_F=1e-10)
    assert clash.status == "ERROR" and "contradict each other" in clash.detail


@pytest.mark.parametrize("bad", [
    [0, 20], "0 to 20", 20, True, {}, {"what": "gain"}, {"above": "0", "below": 20}, {"above": True, "below": 20},
    {"above": 0, "below": None}, {"above": 5, "at_least": 5, "below": 20}, {"below": 20, "at_most": 20},
    {"above": 20, "below": 10}, {"above": 5, "below": 5}, {"at_least": 5, "at_most": 5},
    {"above": float("nan"), "below": 20}, {"above": 0, "below": float("inf")}, {"above": -1, "below": 20},
    {"below": 0}, {"at_most": -3}, {"above": 0, "below": 10 ** 400}, {"above": -(10 ** 400), "below": 20},
])
def test_what_is_not_a_limit_is_an_error_never_a_verdict(bad):
    for claim in (5e-12, 123e-12, 1e-6):
        assert miller(**CAPS, miller_gain_limit=bad, claimed_miller_input_F=claim).status == "ERROR", (bad, claim)


def test_a_limit_that_leaves_no_gain_says_so_in_its_own_words():
    """No open-circuit gain was sent here, so the reason may not name one."""
    for lim in ({"below": 0}, {"at_most": -3}):
        r = miller(**CAPS, miller_gain_limit=lim, claimed_miller_input_F=123e-12)
        assert r.status == "ERROR" and r.detail == "miller_gain_limit: the high side given leaves no gain above zero"
    r = miller(**CAPS, miller_gain_limit={"above": -1, "below": 20}, claimed_miller_input_F=123e-12)
    assert r.status == "ERROR" and r.detail == ("miller_gain_limit: the size of a gain is zero or more, and the low side "
                                                "given is below zero")
    r = miller(**CAPS, miller_gain_limit={"above": 0, "below": 10 ** 400}, claimed_miller_input_F=123e-12)
    assert r.status == "ERROR" and r.detail == "miller_gain_limit.below must be a finite number"


def test_a_value_and_a_limit_together_are_an_error():
    r = miller(**CAPS, miller_gain=14, miller_gain_limit={"above": 0, "below": 20}, claimed_miller_input_F=123e-12)
    assert r.status == "ERROR" and r.detail == ("miller_gain and miller_gain_limit were both sent: send the gain, or the "
                                                "limit it lies in")


def test_a_limit_never_confirms_and_never_refutes_a_capacitance_some_gain_in_it_gives():
    rng = random.Random(3)
    for _ in range(120):
        c_in, c_fb = 10 ** rng.uniform(-13, -9), 10 ** rng.uniform(-13, -9)
        lo = rng.uniform(0, 50)
        hi = lo + rng.uniform(0.5, 50)
        caps = {"miller_input_F": c_in, "miller_feedback_F": c_fb}
        floor, ceiling = c_in + c_fb * (1 + lo), c_in + c_fb * (1 + hi)
        for claim in [floor * 0.5, floor * 0.99, ceiling * 1.01, ceiling * 2] + [
                c_in + c_fb * (1 + rng.uniform(lo, hi)) for _ in range(6)]:
            r = miller(**caps, miller_gain_limit={"above": lo, "below": hi}, claimed_miller_input_F=claim)
            assert r.status in ("MISMATCH", "NOT_APPLICABLE"), (r.status, r.detail)
            possible = floor <= claim <= ceiling
            assert (r.status == "NOT_APPLICABLE") == possible, (lo, hi, claim, floor, ceiling, r.detail)
            if possible:                                                  # the gain that gives it is inside the limit
                gain = (claim - c_in) / c_fb - 1
                assert miller(**caps, miller_gain=max(0.0, gain), claimed_miller_input_F=claim).status == "CONFIRMED"


@pytest.mark.parametrize("wide", [0.5, 1e9, -0.5, "1"])
def test_a_tolerance_sent_with_the_limit_never_loosens_it(wide):
    lim = {"above": 10, "below": 20}
    assert miller(**CAPS, miller_gain_limit=lim, claimed_miller_input_F=90e-12, tolerance_relative=wide).status == "MISMATCH"
    assert miller(**CAPS, miller_gain_limit=lim, claimed_miller_input_F=172e-12, tolerance_relative=wide).status == "MISMATCH"


@pytest.mark.parametrize("scale", [1e-6, 1.0, 1e6])
def test_the_same_circuit_at_another_scale_gets_the_same_answers(scale):
    caps = {"miller_input_F": 3e-12 * scale, "miller_feedback_F": 8e-12 * scale}
    lim = {"above": 10, "below": 20}
    got = [miller(**caps, miller_gain_limit=lim, claimed_miller_input_F=c * scale).status
           for c in (80e-12, 90.9e-12, 91.05e-12, 123e-12, 170.9e-12, 171.3e-12, 180e-12)]
    assert got == ["MISMATCH", "MISMATCH", "NOT_APPLICABLE", "NOT_APPLICABLE", "NOT_APPLICABLE", "MISMATCH", "MISMATCH"]


def test_the_schema_takes_the_limit_field_and_names_a_misspelling():
    spec = dict(CAPS, claimed_miller_input_F=1e-10, miller_gain_limit={"above": 0, "below": 20})
    assert validate_steps([{"id": "s", "domain": "electrical", "spec": {"ELEC_VERIFY": spec}}]) == []
    wrong = dict(CAPS, claimed_miller_input_F=1e-10, miller_gain_limt={"above": 0, "below": 20})
    found = validate_steps([{"id": "s", "domain": "electrical", "spec": {"ELEC_VERIFY": wrong}}])
    assert found and "miller_gain_limit" in found[0]["nearest"]["miller_gain_limt"]


# ── the shared reader, and the two small helpers ─────────────────────────────────────────────────────────────────
def test_limit_in_reads_each_shape():
    assert limit_in(None, "x_limit") is None
    assert limit_in({"above": 0, "below": 20}, "x_limit") == (0.0, True, 20.0, True)
    assert limit_in({"at_least": 1, "at_most": 2.5}, "x_limit") == (1.0, False, 2.5, False)
    assert limit_in({"above": 3}, "x_limit") == (3.0, True, None, False)
    assert limit_in({"at_most": 3, "what": "gain", "one_of": [1, 2]}, "x_limit") == (None, False, 3.0, False)
    for bad, said in (([1, 2], "must be an object"), ({}, "gives neither side"), ({"above": 1, "at_least": 1}, "gives both"),
                      ({"above": "1"}, "x_limit.above must be a finite number"), ({"above": 2, "below": 1}, "is not a range"),
                      ({"at_most": 10 ** 400}, "x_limit.at_most must be a finite number"),
                      ({"above": True}, "x_limit.above must be a finite number"),
                      ({"above": float("inf")}, "x_limit.above must be a finite number"),
                      ({"above": 1, "below": 1}, "is not a range")):
        with pytest.raises(ValueError, match=said):
            limit_in(bad, "x_limit")


def test_the_path_helpers():
    spec = {"W": {"a": 1, "b": 2}, "c": 3}
    D._drop_spec_path(spec, "W.a")
    D._drop_spec_path(spec, "W.zz")
    D._drop_spec_path(spec, "nope.a")
    D._drop_spec_path(spec, "c.deeper")
    D._drop_spec_path(spec, "")
    assert spec == {"W": {"b": 2}, "c": 3}
    D._drop_spec_path(spec, "c")
    assert spec == {"W": {"b": 2}}
    assert D._need_fields("a") == {"a"} and D._need_fields("a with b") == {"a", "b"}
    assert D._need_fields("quad_cyclic, or quad_diagonal with quad_convex") == {"quad_cyclic", "quad_diagonal", "quad_convex"}
    assert D._need_fields(None) == set()


# ── any depth, with checks made for the test ─────────────────────────────────────────────────────────────────────
# y = 2 * x. Given x the claim is judged. Given x only as a limit, y is held to twice its ends. Given neither, y is
# above 0 and (with x_most) at most twice that: the root of a branch, whose missing fact is x.
def _doubling(spec, *, confirms_from_a_limit=False, also_needs_z=False):
    name = "doubling.y"
    claimed = float(spec.get("claimed_y"))
    lim = limit_in(spec.get("x_limit"), "x_limit")
    if spec.get("x") is not None and lim is None:
        return band(name, 2.0 * float(spec.get("x")), claimed, 1e-9 * abs(claimed), "y")
    if confirms_from_a_limit and lim is not None and claimed <= 2.0 * lim[2]:
        return confirm(name, "the limit allows the y that was claimed")   # the fault the derivation must catch
    low, low_open, high, high_open = lim or (0.0, True, spec.get("x_most"), False)
    limit = {"what": "y", "above" if low_open else "at_least": 2.0 * (low or 0.0)}
    if high is not None:
        over = bound(name, claimed, 2.0 * high, "max", "claimed y", tol=1e-9 * high)
        if over.status == "MISMATCH":
            return mismatch(name, f"claimed y {claimed:g} is above {2.0 * high:g}: false whatever x is", over.data)
        limit["below" if high_open else "at_most"] = 2.0 * high
    need = "x with z" if also_needs_z and spec.get("z") is None else "x"
    return na(name, f"x is missing. Missing: {need}", {"limit": limit, "need": need, "framing_question": f"What is {need}?",
                                                      "example": {"x": 3, "claimed_y": 6}})


@pytest.fixture
def doubling(monkeypatch):
    """Register a domain made for the test; returns (register, calls)."""
    calls = []

    def register(domain, limit_inputs=("x",), check=None, **how):
        mod = types.ModuleType("limit_test_" + domain)

        def run(packet):
            spec = packet.get("DOUBLE") or {}
            calls.append((domain, dict(spec)))
            return [check(spec) if check else _doubling(spec, **how)]
        mod.run = run
        mod.LIMIT_INPUTS = limit_inputs
        monkeypatch.setitem(sys.modules, mod.__name__, mod)
        monkeypatch.setitem(V.VERIFIERS, domain, mod.__name__)
        monkeypatch.setitem(V._LOADED_MODULES, mod.__name__, mod)
        return domain
    return register, calls


def _steps(domains, claims, root_extra):
    steps = [{"id": "f1", "domain": domains[0], "spec": {"DOUBLE": dict(root_extra, claimed_y=claims[0])}}]
    for n in range(1, len(domains)):
        steps.append({"id": f"f{n + 1}", "domain": domains[n], "spec": {"DOUBLE": {"claimed_y": claims[n]}},
                      "bind": {"DOUBLE.x": f"f{n}.actual_y"}})
    return steps


def test_the_limit_travels_as_many_steps_as_the_chain_is_long(doubling):
    register, _ = doubling
    d = register("doubling")
    # x at most 5 at the root: y1 at most 10, y2 at most 20, y3 at most 40, y4 at most 80
    out = verify_derivation(_steps([d] * 4, [6, 12, 24, 48], {"x_most": 5}))
    t = {x["id"]: x for x in out["trail"]}
    assert out["verdict"] == "INCOMPLETE"
    assert [t[f"f{n}"]["guidance"]["limit"]["at_most"] for n in (1, 2, 3, 4)] == [10.0, 20.0, 40.0, 80.0]
    for n in (2, 3, 4):                                                   # every step down names the one root
        assert t[f"f{n}"]["guidance"]["awaits"] == [{"step": "f1", "need": "x"}]
        assert "framing_question" not in t[f"f{n}"]["guidance"] and t[f"f{n}"]["limit_carried"] == [f"DOUBLE.x_limit<-f{n - 1}.actual_y"]
    assert [x["id"] for x in out["trail"] if "framing_question" in x.get("guidance", {})] == ["f1"]
    # a claim four steps down that the root's limit refutes
    out = verify_derivation(_steps([d] * 4, [6, 12, 24, 81], {"x_most": 5}))
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "f4"
    # refuted in the middle: the step after it is not handed a limit by a refuted step
    out = verify_derivation(_steps([d] * 4, [6, 21, 24, 48], {"x_most": 5}))
    t = {x["id"]: x for x in out["trail"]}
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "f2"
    assert t["f3"]["unresolved_binding"] == ["DOUBLE.x<-f2.actual_y"] and "limit_carried" not in t["f3"]
    # the root answered: every step is fixed and the chain holds, or breaks where its claim is false
    assert verify_derivation(_steps([d] * 4, [6, 12, 24, 48], {"x": 3}))["verdict"] == "HOLDS"
    out = verify_derivation(_steps([d] * 4, [6, 12, 25, 48], {"x": 3}))
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "f3"


def test_listed_in_any_order_the_long_chain_reads_the_same(doubling):
    register, _ = doubling
    d = register("doubling")
    steps = _steps([d] * 4, [6, 12, 24, 81], {"x_most": 5})
    first = verify_derivation(steps)
    rng = random.Random(4)
    for _ in range(6):
        mixed = steps[:]
        rng.shuffle(mixed)
        again = verify_derivation(mixed)
        assert again["verdict"] == first["verdict"] == "BROKEN" and again["broken_at"] == "f4"
        assert {x["id"]: x["status"] for x in again["trail"]} == {x["id"]: x["status"] for x in first["trail"]}


def test_a_check_that_confirms_from_a_limit_is_our_error_never_a_confirmation(doubling):
    register, _ = doubling
    good, bad = register("doubling"), register("careless", confirms_from_a_limit=True)
    out = verify_derivation(_steps([good, bad], [6, 12], {"x_most": 5}))
    t = {x["id"]: x for x in out["trail"]}
    assert out["verdict"] == "SYSTEM_ERROR" and out["error_at"] == "f2" and out["confirmed_steps"] == 0
    assert t["f2"]["status"] == "ERROR" and t["f2"]["detail"] == (
        "the check confirmed a claim from a limit, which fixes no value: our fault, and no verdict on the claim "
        "(DOUBLE.x_limit<-f1.actual_y)")
    # the same check, handed a value, may confirm
    assert verify_derivation(_steps([good, bad], [6, 12], {"x": 3}))["verdict"] == "HOLDS"


def test_a_module_that_declares_nothing_is_never_run_on_a_limit(doubling):
    register, calls = doubling
    good, plain = register("doubling"), register("undeclared", limit_inputs=())
    out = verify_derivation(_steps([good, plain], [6, 99], {"x_most": 5}))
    t = {x["id"]: x for x in out["trail"]}
    assert out["verdict"] == "INCOMPLETE" and t["f2"]["unresolved_binding"] == ["DOUBLE.x<-f1.actual_y"]
    assert [d for d, _ in calls] == ["doubling"]                          # the second step's check never ran


def test_a_step_that_lacks_a_fact_of_its_own_keeps_its_question_and_is_named_below_it(doubling):
    register, _ = doubling
    good, two = register("doubling"), register("needs_two", also_needs_z=True)
    out = verify_derivation(_steps([good, two, good], [6, 12, 24], {"x_most": 5}))
    t = {x["id"]: x for x in out["trail"]}
    assert t["f2"]["guidance"]["need"] == "x with z" and t["f2"]["guidance"]["framing_question"] == "What is x with z?"
    assert t["f2"]["guidance"]["awaits"] == [{"step": "f1", "need": "x"}]
    assert t["f3"]["guidance"]["awaits"] == [{"step": "f2", "need": "x with z"}, {"step": "f1", "need": "x"}]


def test_two_open_sources_are_both_named(doubling):
    register, _ = doubling
    d = register("doubling")
    mod = sys.modules["limit_test_doubling"]
    mod.LIMIT_INPUTS = ("x", "x_most")
    steps = [{"id": "a", "domain": d, "spec": {"DOUBLE": {"x_most": 5, "claimed_y": 6}}},
             {"id": "b", "domain": d, "spec": {"DOUBLE": {"x_most": 2, "claimed_y": 3}}},
             {"id": "c", "domain": d, "spec": {"DOUBLE": {"claimed_y": 7}},
              "bind": {"DOUBLE.x": "a.actual_y", "DOUBLE.unread": "b.actual_y"}}]
    t = {x["id"]: x for x in verify_derivation(steps)["trail"]}
    assert t["c"]["unresolved_binding"] == ["DOUBLE.unread<-b.actual_y"] and "limit_carried" not in t["c"]
    steps[2]["bind"] = {"DOUBLE.x": "a.actual_y", "DOUBLE.x_most": "b.actual_y"}
    out = verify_derivation(steps)
    t = {x["id"]: x for x in out["trail"]}
    assert t["c"]["limit_carried"] == ["DOUBLE.x_limit<-a.actual_y", "DOUBLE.x_most_limit<-b.actual_y"]
    assert t["c"]["guidance"]["awaits"] == [{"step": "a", "need": "x"}, {"step": "b", "need": "x"}]
    assert out["verdict"] == "INCOMPLETE" and math.isclose(t["c"]["guidance"]["limit"]["at_most"], 20.0)


# ── what a source may hand on, with sources made for the test ────────────────────────────────────────────────────
def _source(limit, confirms=False):
    """A check that answers with `limit`: open whatever it is sent, or (wrongly) confirmed with a limit in its data where
    the claim is the 4 it holds."""
    def check(spec):
        data = {"limit": limit, "need": "x", "actual_y": 4.0}
        return confirm("odd.y", "y = 4", data) if confirms and spec.get("claimed_y") == 4 else na("odd.y", "x is missing. Missing: x", data)
    return check


@pytest.mark.parametrize("limit", [
    {"what": "y", "one_of": [2, 4]},                                      # a list of values only: no reader takes it yet
    {"what": "y"}, {"what": "y", "above": "0", "below": 9}, {"what": "y", "above": 9, "below": 2},
    {"what": "y", "above": 0, "at_least": 0, "below": 3}, {"what": "y", "at_most": float("inf")}, "above 0", None,
])
def test_a_limit_the_shared_reader_cannot_read_does_not_travel(doubling, limit):
    register, calls = doubling
    odd, d = register("odd", check=_source(limit)), register("doubling")
    out = verify_derivation(_steps([odd, d], [6, 99], {}))
    t = {x["id"]: x for x in out["trail"]}
    assert out["verdict"] == "INCOMPLETE" and t["f2"]["unresolved_binding"] == ["DOUBLE.x<-f1.actual_y"]
    assert "limit_carried" not in t["f2"] and [dom for dom, _ in calls] == ["odd"]    # the reading check never ran


def test_a_list_of_values_rides_beside_the_sides_and_only_the_named_parts_travel(doubling):
    register, _ = doubling
    limit = {"what": "y", "unit": "m", "at_most": 4.0, "one_of": [2.0, 4.0], "reached": "at the far end",
             "holds_for": "every x", "note": "not part of a limit"}
    odd, d = register("odd", check=_source(limit)), register("doubling")
    out = verify_derivation(_steps([odd, d], [6, 9], {}))
    t = {x["id"]: x for x in out["trail"]}
    assert t["f2"]["_spec"]["DOUBLE"]["x_limit"] == {"what": "y", "unit": "m", "at_most": 4.0, "one_of": [2.0, 4.0]}
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "f2"                     # y is at most 8, and 9 was claimed


def test_a_confirmed_step_s_data_is_never_read_as_a_limit(doubling):
    """A step that is confirmed yet stands on an open one is a gap. Whatever its data holds, it hands on no limit."""
    register, calls = doubling
    d, odd = register("doubling"), register("odd", check=_source({"what": "y", "at_most": 4.0}, confirms=True))
    steps = [{"id": "f0", "domain": d, "spec": {"DOUBLE": {"x_most": 5, "claimed_y": 6}}},
             {"id": "f1", "domain": odd, "spec": {"DOUBLE": {"claimed_y": 4}}, "uses": ["f0"]},
             {"id": "f2", "domain": d, "spec": {"DOUBLE": {"claimed_y": 99}}, "bind": {"DOUBLE.x": "f1.actual_y"}}]
    out = verify_derivation(steps)
    t = {x["id"]: x for x in out["trail"]}
    assert t["f1"]["status"] == "CONFIRMED" and out["verdict"] == "INCOMPLETE"
    assert t["f2"]["unresolved_binding"] == ["DOUBLE.x<-f1.actual_y"] and "limit_carried" not in t["f2"]
    assert 99 not in [spec["claimed_y"] for _, spec in calls]            # the step that rests on it is never read


def test_an_open_step_broken_where_it_joins_another_field_hands_on_no_limit(doubling):
    """The open step's own claim is a category error at the join (a p-value taken as a proof), so the step is broken
    there. Its limit stays with it."""
    register, calls = doubling
    stats, d = register("statistics"), register("doubling")
    steps = [{"id": "s0", "domain": "mathematics", "spec": {"mode": "numeric", "params": {"numeric_expr": "2 + 2", "claimed_value": 4}}},
             {"id": "s1", "domain": stats, "spec": {"DOUBLE": {"x_most": 5, "claimed_y": 6}}, "uses": ["s0"],
              "claim": "the p-value is 0.001, therefore the theorem is proven for all n"},
             {"id": "s2", "domain": d, "spec": {"DOUBLE": {"claimed_y": 99}}, "bind": {"DOUBLE.x": "s1.actual_y"}}]
    out = verify_derivation(steps)
    t = {x["id"]: x for x in out["trail"]}
    assert t["s0"]["status"] == "CONFIRMED"                               # a real step in the other field, and it holds
    assert t["s1"]["status"] == "NOT_APPLICABLE" and t["s1"]["guidance"]["limit"]["at_most"] == 10.0     # open, with a limit
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "s1" and t["s1"]["bridge"]["bridge"] == "theory_inference"
    assert t["s2"]["unresolved_binding"] == ["DOUBLE.x<-s1.actual_y"] and "limit_carried" not in t["s2"]
    assert [dom for dom, _ in calls] == ["statistics"]                    # the reading check never ran
    steps[1].pop("claim")                                                 # the same steps with no such claim: it travels
    out = verify_derivation(steps)
    t = {x["id"]: x for x in out["trail"]}
    assert out["broken_at"] == "s2" and t["s2"]["limit_carried"] == ["DOUBLE.x_limit<-s1.actual_y"]


def test_a_root_reached_by_two_branches_is_named_once(doubling):
    register, _ = doubling
    d = register("doubling")
    sys.modules["limit_test_doubling"].LIMIT_INPUTS = ("x", "x_most")
    steps = [{"id": "r", "domain": d, "spec": {"DOUBLE": {"x_most": 5, "claimed_y": 6}}},
             {"id": "a", "domain": d, "spec": {"DOUBLE": {"claimed_y": 12}}, "bind": {"DOUBLE.x": "r.actual_y"}},
             {"id": "b", "domain": d, "spec": {"DOUBLE": {"claimed_y": 13}}, "bind": {"DOUBLE.x": "r.actual_y"}},
             {"id": "c", "domain": d, "spec": {"DOUBLE": {"claimed_y": 30}},
              "bind": {"DOUBLE.x": "a.actual_y", "DOUBLE.x_most": "b.actual_y"}}]
    out = verify_derivation(steps)
    t = {x["id"]: x for x in out["trail"]}
    assert out["verdict"] == "INCOMPLETE" and t["c"]["guidance"]["awaits"] == [{"step": "r", "need": "x"}]
    assert t["a"]["guidance"]["awaits"] == t["b"]["guidance"]["awaits"] == [{"step": "r", "need": "x"}]
    assert [x["id"] for x in out["trail"] if "framing_question" in x.get("guidance", {})] == ["r"]


def test_a_step_that_never_ran_shows_what_it_was_built_from_and_claims_no_limit(doubling):
    register, calls = doubling
    d = register("doubling")
    steps = [{"id": "a", "domain": d, "spec": {"DOUBLE": {"x_most": 5, "claimed_y": 6}}},
             {"id": "c", "domain": d, "spec": {"DOUBLE": {"claimed_y": 7, "x": 1}},
              "bind": {"DOUBLE.x": "a.actual_y", "DOUBLE.other": "a.no_such_output"}}]
    t = {x["id"]: x for x in verify_derivation(steps)["trail"]}
    assert t["c"]["unresolved_binding"] == ["DOUBLE.other<-a.no_such_output"] and "limit_carried" not in t["c"]
    assert t["c"]["_spec"]["DOUBLE"] == {"claimed_y": 7, "x_limit": {"what": "y", "above": 0.0, "at_most": 10.0}}
    assert len(calls) == 1                                                # only the root's check ran
