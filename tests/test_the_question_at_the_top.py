"""THE QUESTION AT THE TOP OF THE REPLY (derivation.verify_derivation `asks`, 2026-12-03).

A check that reads a claim it cannot settle names the missing fact and asks for it, on its own trail entry. Until
now a caller had to read the trail to find that question. The top of the reply named a step (`gap_at`), and with the
steps listed in another order it named a step that only waits, whose entry asks nothing. A document's reply and a
plain claim's reply carried no question at all, and a plain claim's said no extractor had recognised it.

Now every question the trail asks is listed once on the reply itself (`asks`), at the step where the fact is
missing, in the trail's own words. It is on the reply only: no sealed record names it.

Worked chain: a stage of open-circuit gain 20 behind 10 kilohm, its load missing; its gain multiplies 8 pF beside
3 pF. The capacitance step waits on the load, and the one question is asked at the stage.
"""
from __future__ import annotations

import copy
import itertools
import sys
import types

import pytest

from concordance_core import audit as A
from concordance_core import compose, receipts
from concordance_core import verifiers as V
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify, verify_derivation
from concordance_core.mcp import server
from concordance_core.tool_registry import BY_NAME
from concordance_core.verifiers.base import band, limit_in, mismatch, na

ASK_KEYS = {"step", "need", "framing_question", "example", "route"}
STAGE_ASK = {"step": "s1", "need": "load_ohm", "framing_question": "What is the load?",
             "example": {"open_circuit_gain": 20, "output_resistance_ohm": 10000, "load_ohm": 30000,
                         "claimed_loaded_gain": 15}}
QUAD = "A quadrilateral with sides 7, 24, 20 and 15 has area 230."
QUAD_QUOTE = "quadrilateral with sides 7, 24, 20 and 15 has area 230"
QUAD_ASK = {"claim": QUAD_QUOTE, "domain": "geometry", "need": "quad_cyclic, or quad_diagonal with quad_convex",
            "framing_question": "Do the corners lie on one circle? If not, what is the diagonal from the a-d corner "
                                "to the b-c corner, and is the figure convex?",
            "example": {"quad_a": 7, "quad_b": 24, "quad_c": 20, "quad_d": 15, "quad_diagonal": 25,
                        "claimed_quad_area": 234, "quad_convex": True}}
NOTHING_RECOGNISED = "no deterministic extractor recognised a checkable claim"
A_CHECK_ASKED = ("a check read this claim, and a fact it needs was not stated: `asks` names the fact, the question "
                 "and an example to send. This says nothing about whether the claim is true.")
CFG = EngineConfig()


def stage_steps(claim, load=None, reverse=False):
    s1 = {"open_circuit_gain": 20, "output_resistance_ohm": 10000, "claimed_loaded_gain": 15}
    if load is not None:
        s1["load_ohm"] = load
    steps = [{"id": "s1", "domain": "electrical", "spec": {"ELEC_VERIFY": s1}},
             {"id": "s2", "domain": "electrical", "spec": {"ELEC_VERIFY": {
                 "miller_input_F": 3e-12, "miller_feedback_F": 8e-12, "miller_gain": 0, "claimed_miller_input_F": claim}},
              "bind": {"ELEC_VERIFY.miller_gain": "s1.actual_gain"}}]
    return steps[::-1] if reverse else steps


def by_id(out):
    return {t["id"]: t for t in out["trail"]}


def lifted(out):
    """What the trail itself says is asked: every entry with a question or a named need, less the steps that only
    wait on a fact asked for upstream (a carried limit, no question of their own left)."""
    want = []
    for t in out["trail"]:
        g = t.get("guidance") or {}
        if "awaits" in g and "framing_question" not in g:
            continue
        if "framing_question" in g or "need" in g:
            want.append({"step": t["id"], **{k: g[k] for k in ("need", "framing_question", "example", "route") if k in g}})
    return want


def math_step(sid, mode, **params):
    return {"id": sid, "domain": "mathematics", "spec": {"mode": mode, "params": params}}


# ── the worked chain ─────────────────────────────────────────────────────────────────────────────────────────────
def test_the_one_question_is_at_the_top_at_the_step_where_the_fact_is_missing():
    out = verify_derivation(stage_steps(131e-12))
    t = by_id(out)
    assert out["verdict"] == "INCOMPLETE" and out["asks"] == [STAGE_ASK]
    assert t["s2"]["status"] == "NOT_APPLICABLE"                          # open too, and it asks nothing: it waits
    assert t["s2"]["guidance"]["awaits"] == [{"step": "s1", "need": "load_ohm"}]


def test_listed_in_reverse_the_pointer_names_the_waiting_step_and_the_question_still_names_the_root():
    out = verify_derivation(stage_steps(131e-12, reverse=True))
    assert out["gap_at"] == "s2" and "framing_question" not in by_id(out)["s2"]["guidance"]
    assert out["asks"] == [STAGE_ASK]


def test_a_refuted_claim_below_does_not_silence_the_open_step_s_question():
    out = verify_derivation(stage_steps(200e-12))
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "s2" and out["asks"] == [STAGE_ASK]


@pytest.mark.parametrize("claim,verdict", [(131e-12, "HOLDS"), (200e-12, "BROKEN")])
def test_with_the_fact_sent_nothing_is_asked(claim, verdict):
    out = verify_derivation(stage_steps(claim, load=30000))
    assert out["verdict"] == verdict and out["asks"] == []


@pytest.mark.parametrize("claim,verdict", [(131e-12, "HOLDS"), (171e-12, "BROKEN")])
@pytest.mark.parametrize("reverse", [False, True])
def test_a_caller_who_reads_only_the_top_reaches_the_verdict(claim, verdict, reverse):
    """Nothing but `verdict` and `asks` is read; the fact asked for is sent where it is asked for."""
    truth = {"load_ohm": 30000}
    steps = stage_steps(claim, reverse=reverse)
    for _ in range(3):
        out = verify_derivation(copy.deepcopy(steps))
        if not out["asks"]:
            break
        for ask in out["asks"]:
            spec = next(s for s in steps if s["id"] == ask["step"])["spec"]["ELEC_VERIFY"]
            assert set(ask["example"]) >= {ask["need"]}                   # the example shows the field to send
            spec[ask["need"]] = truth[ask["need"]]
    assert out["verdict"] == verdict and out["asks"] == []


# ── a copy of the trail's own words, and nothing else ────────────────────────────────────────────────────────────
CASES = {
    # name: (the steps, the verdict, how many questions)
    "stage, load missing": (lambda: stage_steps(131e-12), "INCOMPLETE", 1),
    "stage, refuted below": (lambda: stage_steps(200e-12), "BROKEN", 1),
    "stage, load sent": (lambda: stage_steps(131e-12, load=30000), "HOLDS", 0),
    "worked steps left in prose": (lambda: [math_step("m", "calc_chain", solution_text="She sold most and kept the rest.")],
                                   "INCOMPLETE", 1),
    "an equation to solve": (lambda: [math_step("m", "calc_chain", solution_text="solve 2*x = 10 for x")], "INCOMPLETE", 1),
    "the final step not written": (lambda: [math_step("m", "calc_chain", calc_steps=["16-3-4=9", "9*2=18"], claimed_answer=20)],
                                   "BROKEN", 1),
    "four sides alone": (lambda: [{"id": "q", "domain": "geometry", "spec": {"GEOM_VERIFY": {
        "quad_a": 7, "quad_b": 24, "quad_c": 20, "quad_d": 15, "claimed_quad_area": 230}}}], "INCOMPLETE", 1),
    "plain arithmetic": (lambda: [math_step("n", "numeric", numeric_expr="2 + 2", claimed_value=4)], "HOLDS", 0),
    "false arithmetic": (lambda: [math_step("n", "numeric", numeric_expr="2 + 2", claimed_value=5)], "BROKEN", 0),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_each_question_is_the_trail_s_own_in_listed_order(name):
    steps, verdict, questions = CASES[name]
    out = verify_derivation(steps())
    assert out["verdict"] == verdict and len(out["asks"]) == questions
    assert out["asks"] == lifted(out)
    for ask in out["asks"]:
        assert set(ask) <= ASK_KEYS and "step" in ask                     # what was proved, and who waits, stay on the trail


def test_the_question_at_the_top_is_a_copy_the_caller_may_change():
    out = verify_derivation(stage_steps(131e-12))
    guidance = by_id(out)["s1"]["guidance"]
    assert out["asks"][0]["example"] == guidance["example"] and out["asks"][0]["example"] is not guidance["example"]
    out["asks"][0]["example"]["load_ohm"] = 1
    assert guidance["example"]["load_ohm"] == 30000


def test_a_question_asked_with_a_route_keeps_it_and_a_refuted_step_s_question_is_asked_too():
    out = verify_derivation(CASES["worked steps left in prose"][0]())
    assert out["verdict"] == "INCOMPLETE" and out["asks"][0]["route"] == "mathematics mode=calc_chain"
    out = verify_derivation(CASES["the final step not written"][0]())
    assert out["verdict"] == "BROKEN" and out["gap_at"] is None
    assert out["asks"] == [{"step": "m", "need": "the final computation, written as a step",
                            "framing_question": by_id(out)["m"]["guidance"]["framing_question"]}]


def test_a_gap_that_asks_nothing_adds_nothing():
    """`asks` lists questions, never gaps: a step no check could read, or one that could not be built, has none."""
    unknown = verify_derivation([{"id": "u", "domain": "no_such_domain", "spec": {}}])
    absent = verify_derivation([dict(math_step("a", "numeric", numeric_expr="2 + 2", claimed_value=4), uses=["z"])])
    cycle = verify_derivation([dict(math_step("a", "numeric", numeric_expr="2 + 2", claimed_value=4), uses=["b"]),
                               dict(math_step("b", "numeric", numeric_expr="2 + 3", claimed_value=5), uses=["a"])])
    assert by_id(absent)["a"]["status"] == "CONFIRMED" and {t["status"] for t in cycle["trail"]} == {"CONFIRMED"}
    unbuilt = verify_derivation([math_step("a", "numeric", numeric_expr="2 + 2", claimed_value=5),
                                 {"id": "b", "domain": "geometry", "spec": {"GEOM_VERIFY": {"rect_width": 2, "claimed_area": 8}},
                                  "bind": {"GEOM_VERIFY.rect_length": "a.actual"}}])
    for out in (unknown, absent, cycle):
        assert out["verdict"] == "INCOMPLETE" and out["gap_at"] is not None and out["asks"] == []
    assert unbuilt["verdict"] == "BROKEN" and by_id(unbuilt)["b"]["unresolved_binding"] and unbuilt["asks"] == []


def test_one_claim_alone_and_no_steps_at_all():
    held = verify({"mode": "numeric", "params": {"numeric_expr": "2 + 2", "claimed_value": 4}})
    assert held["verdict"] == "HOLDS" and held["asks"] == []
    assert verify({"mode": "calc_chain", "params": {}})["asks"][0]["step"] == "b"
    assert "asks" not in verify_derivation([])                            # nothing was checked: the short reply is as it was


# ── any shape of chain, with checks made for the test ────────────────────────────────────────────────────────────
# y = 2 * x. Given x the claim is judged. Given x only as a limit, y is held to twice its ends and the step waits.
# Given neither, the step is open and asks for x: the root of a branch. `how` makes the odd answers.
def _doubling(spec, how=None):
    name = "doubling.y"
    if how == "need only":
        return na(name, "x is missing. Missing: x", {"need": "x"})
    if how == "question only":
        return na(name, "asks, and names no field", {"framing_question": "What is x?"})
    if how == "limit only":
        return na(name, "nothing is asked", {"limit": {"what": "y", "above": 0.0}})
    if how == "silent":
        return na(name, "declined, with nothing to say")
    if how == "refuted, and asks":
        return mismatch(name, "false as written", {"need": "the last step", "framing_question": "What is the last step?"})
    claimed = float(spec.get("claimed_y"))
    lim = limit_in(spec.get("x_limit"), "x_limit")
    if spec.get("x") is not None and lim is None:
        return band(name, 2.0 * float(spec.get("x")), claimed, 1e-9 * abs(claimed), "y")
    low, low_open, high, high_open = lim or (0.0, True, spec.get("x_most"), False)
    limit = {"what": "y", "above" if low_open else "at_least": 2.0 * (low or 0.0)}
    if high is not None:
        limit["below" if high_open else "at_most"] = 2.0 * high
    need = "x with z" if how == "needs z too" and spec.get("z") is None else "x"
    return na(name, f"x is missing. Missing: {need}", {"limit": limit, "need": need, "framing_question": f"What is {need}?",
                                                      "example": {"x": 3, "claimed_y": 6}})


@pytest.fixture
def made(monkeypatch):
    """Register a domain made for the test, answering as `how` says."""
    def register(domain, how=None):
        mod = types.ModuleType("ask_test_" + domain)
        mod.run = lambda packet: [_doubling(packet.get("DOUBLE") or {}, how)]
        mod.LIMIT_INPUTS = ("x",)
        monkeypatch.setitem(sys.modules, mod.__name__, mod)
        monkeypatch.setitem(V.VERIFIERS, domain, mod.__name__)
        monkeypatch.setitem(V._LOADED_MODULES, mod.__name__, mod)
        return domain
    return register


def _root(sid, domain, **extra):
    return {"id": sid, "domain": domain, "spec": {"DOUBLE": dict(extra, claimed_y=6)}}


def _bound(sid, domain, src, claimed=12):
    return {"id": sid, "domain": domain, "spec": {"DOUBLE": {"claimed_y": claimed}}, "bind": {"DOUBLE.x": src + ".actual_y"}}


def test_a_chain_four_steps_long_asks_once(made):
    d = made("doubling")
    steps = [_root("f1", d, x_most=5), _bound("f2", d, "f1"), _bound("f3", d, "f2", 24), _bound("f4", d, "f3", 48)]
    for order in itertools.permutations(steps):
        out = verify_derivation(list(order))
        assert out["verdict"] == "INCOMPLETE"
        assert out["asks"] == [{"step": "f1", "need": "x", "framing_question": "What is x?", "example": {"x": 3, "claimed_y": 6}}]
    assert sum(1 for t in out["trail"] if t["status"] == "NOT_APPLICABLE") == 4       # four open steps, one question


def test_a_root_two_branches_stand_on_is_asked_once(made):
    d = made("doubling")
    out = verify_derivation([_root("r", d, x_most=5), _bound("left", d, "r"), _bound("right", d, "r")])
    assert [a["step"] for a in out["asks"]] == ["r"]


def test_a_waiting_step_that_lacks_a_fact_of_its_own_is_asked_too(made):
    d, two = made("doubling"), made("needs_two", "needs z too")
    out = verify_derivation([_root("f1", d, x_most=5), _bound("f2", two, "f1"), _bound("f3", d, "f2", 24)])
    assert [(a["step"], a["need"], a["framing_question"]) for a in out["asks"]] == [
        ("f1", "x", "What is x?"), ("f2", "x with z", "What is x with z?")]
    assert out["asks"] == lifted(out)


def test_two_roots_are_two_questions_in_listed_order_whatever_the_order(made):
    d = made("doubling")
    steps = [_root("a", d), _root("b", d), _root("c", d, x=3)]
    seen = set()
    for order in itertools.permutations(steps):
        out = verify_derivation(list(order))
        assert [a["step"] for a in out["asks"]] == [s["id"] for s in order if s["id"] != "c"]
        seen.add(frozenset(a["step"] for a in out["asks"]))
    assert seen == {frozenset({"a", "b"})}


def test_a_need_or_a_question_alone_is_asked_and_a_limit_or_a_bare_decline_is_not(made):
    out = verify_derivation([_root("n", made("named", "need only")), _root("l", made("proved", "limit only")),
                             _root("s", made("quiet", "silent")), _root("q", made("asking", "question only"))])
    assert out["verdict"] == "INCOMPLETE"
    assert out["asks"] == [{"step": "n", "need": "x"}, {"step": "q", "framing_question": "What is x?"}]
    assert by_id(out)["l"]["guidance"] == {"limit": {"what": "y", "above": 0.0}}


def test_a_refuted_step_s_question_is_asked_whatever_made_the_check(made):
    out = verify_derivation([_root("r", made("wrong", "refuted, and asks"))])
    assert out["verdict"] == "BROKEN" and out["asks"] == [
        {"step": "r", "need": "the last step", "framing_question": "What is the last step?"}]


# ── on the reply only: no sealed record names it ─────────────────────────────────────────────────────────────────
def _has_key(obj, key):
    if isinstance(obj, dict):
        return key in obj or any(_has_key(v, key) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_has_key(v, key) for v in obj)
    return False


def test_no_sealed_record_names_the_question(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    from concordance_core import cas
    out = verify_derivation(stage_steps(131e-12))
    assert out["asks"]
    record = receipts.record_from_derivation(out).to_dict()
    assert not _has_key(record, "asks")
    assert record == receipts.record_from_derivation({k: v for k, v in out.items() if k != "asks"}).to_dict()
    doc = compose.seal_document({"title": "stage", "steps": stage_steps(131e-12)}, EngineConfig())
    assert doc["verdict"] == "INCOMPLETE" and doc["asks"] == [STAGE_ASK] and doc["root"]
    assert not _has_key(cas.fetch(doc["root"]), "asks")
    assert not _has_key(cas.fetch(doc["derivation_seal"]["content_hash"]), "asks")


# ── a document ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("reverse", [False, True])
def test_a_document_s_reply_asks_the_same_question(reverse):
    steps = stage_steps(131e-12, reverse=reverse)
    doc = compose.seal_document({"title": "stage", "steps": steps}, CFG, seal=False)
    assert doc["verdict"] == "INCOMPLETE" and doc["root"] is None
    assert doc["asks"] == verify_derivation(copy.deepcopy(steps))["asks"] == [STAGE_ASK]
    assert all("guidance" not in row for row in doc["steps"])             # the rows are as they were


def test_a_document_with_every_fact_asks_nothing():
    doc = compose.seal_document({"title": "stage", "steps": stage_steps(131e-12, load=30000)}, CFG, seal=False)
    assert doc["verdict"] == "HOLDS" and doc["asks"] == []


# ── a text, and a plain claim ────────────────────────────────────────────────────────────────────────────────────
def test_an_audit_asks_at_the_top_with_the_claim_it_was_asked_at():
    out = A.audit(QUAD, CFG, seal=False)
    assert out["verdict"] == "INCOMPLETE" and out["asks"] == [dict(QUAD_ASK, step="a1")]
    result = out["results"][0]
    assert result["claim"] == out["asks"][0]["claim"] and result["domain"] == out["asks"][0]["domain"]
    assert {k: v for k, v in out["asks"][0].items() if k in ("need", "framing_question", "example")} == {
        k: result["guidance"][k] for k in ("need", "framing_question", "example")}
    assert "limit" not in out["asks"][0] and "limit" in result["guidance"]


def test_an_audit_names_the_right_claim_among_several():
    out = A.audit("2 + 2 = 4. " + QUAD, CFG, seal=False)
    assert [r["status"] for r in out["results"]] == ["CONFIRMED", "NOT_APPLICABLE"]
    assert out["asks"] == [dict(QUAD_ASK, step="a2")]


def test_an_audit_with_nothing_missing_asks_nothing():
    out = A.audit("A cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.", CFG, seal=False)
    assert out["verdict"] == "HOLDS" and out["asks"] == []
    out = A.audit("A quadrilateral with sides 7, 24, 20 and 15 has area 300.", CFG, seal=False)
    assert out["verdict"] == "BROKEN" and out["asks"] == []


def plain(text):
    return server._call_tool("verify", {"claim": text, "seal": False}, CFG)


def test_a_plain_claim_s_reply_asks_at_the_top_and_says_a_check_read_it():
    out = plain(QUAD)
    assert out["verdict"] == "INCOMPLETE" and out["asks"] == [dict(QUAD_ASK, step="a1")]
    assert out["means"] == A_CHECK_ASKED and "structured" not in out      # never the template for an unread claim
    assert out["trail"][0]["id"] == "a1" and out["checks"][0]["claim"] == QUAD_QUOTE


def test_the_question_gets_the_caller_s_context_back_like_the_rest_of_the_reply(monkeypatch):
    """What is personal is held back before anything is checked and put back, by lookup, into the reply."""
    seen = {}

    def read(skeleton, config, seal=True, **_):
        seen["text"] = skeleton
        return {"verdict": "INCOMPLETE", "claims_found": 1, "results": [],
                "asks": [{"step": "a1", "claim": skeleton, "need": "x"}]}
    monkeypatch.setattr(A, "audit", read)
    text = "Write to jane.doe@example.com: " + QUAD
    out = plain(text)
    assert "jane.doe@example.com" not in seen["text"] and QUAD in seen["text"]
    assert out["asks"] == [{"step": "a1", "claim": text, "need": "x"}]


def test_a_plain_claim_no_extractor_read_is_answered_as_before():
    out = plain("The sky is pleasant today.")
    assert out["verdict"] == "INCOMPLETE" and out["asks"] == [] and out["means"].startswith(NOTHING_RECOGNISED)
    assert "structured" in out


def test_a_plain_claim_that_is_only_governed_is_answered_as_before():
    out = plain("It is not true that a quadrilateral with sides 7, 24, 20 and 15 has area 230.")
    assert out["verdict"] == "INCOMPLETE" and out["asks"] == []
    assert out["means"].startswith("every checkable claim here is governed")


def test_a_governed_claim_beside_an_open_one_is_not_called_every_claim():
    out = plain("It is false that 2 + 2 = 5. " + QUAD)
    assert out["verdict"] == "INCOMPLETE" and [c["verdict"] for c in out["checks"]] == ["DECLINED", "NOT_APPLICABLE"]
    assert out["asks"] == [dict(QUAD_ASK, step="a2")] and out["means"] == A_CHECK_ASKED
    assert out["coverage"]["governed"] == [{"claim": "2 + 2 = 5", "by": "false"}]


def test_a_broken_plain_claim_still_carries_the_other_claim_s_question():
    out = plain("2 + 2 = 5. " + QUAD)
    assert out["verdict"] == "BROKEN" and out["asks"] == [dict(QUAD_ASK, step="a2")] and "means" not in out
    assert plain("A cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.")["asks"] == []


def test_the_steps_and_document_forms_of_the_tool_carry_it_and_the_tool_says_so():
    steps = server._call_tool("verify", {"steps": stage_steps(131e-12), "seal": False}, CFG)
    doc = server._call_tool("verify", {"document": {"title": "stage", "steps": stage_steps(131e-12)}, "seal": False}, CFG)
    text = server._call_tool("audit", {"text": QUAD, "seal": False}, CFG)
    assert steps["asks"] == doc["asks"] == [STAGE_ASK] and text["asks"] == [dict(QUAD_ASK, step="a1")]
    assert "`asks`" in BY_NAME["verify"].description
