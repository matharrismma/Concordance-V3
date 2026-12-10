"""A chain that held over a line it did not read is PARTIAL, not HOLDS (2026-12-05).

A worked chain is CONFIRMED when every step it graded holds. Since the count (tests/test_what_a_chain_read.py)
its reply says which lines or steps it left, and the verdict over it still read HOLDS: "3 + 5 = 8" and then
"3 - 5 = -2" held, with the second line never checked. The verdict is what gets quoted.

Now a check that held over less than it was given carries the cause "partial" beside its rails. Every step
holding, with one of them so, reads PARTIAL. BROKEN, SYSTEM_ERROR and INCOMPLETE come before it, as they come
before HOLDS. The step's status is CONFIRMED as it was, and a step that uses it stands on it. The reply names
the step (`partial_at`), carries no `trust`, and its seal is held (QUARANTINE), never passed and never ledgered:
the sealed packet holds the lines nobody read. The rule is the derivation's, for any check that reports a
`coverage` that is not complete. Every text here is hand-checked.
"""
from __future__ import annotations

import itertools
import random

import pytest

from concordance_core import audit as A
from concordance_core import cas, compose, ledger, receipts, tool_registry
from concordance_core import derivation as D
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify_derivation
from concordance_core.mcp import server as S
from concordance_core.verifiers import mathematics as M

from test_what_a_chain_read import STEPS, TEXTS, L, solution

C = EngineConfig()
ONE_LEFT = L("3 + 5 = 8", "3 - 5 = -2")             # the second line is no step this reader grades
WHOLE = L("3 + 5 = 8", "4 + 4 = 8")
FALSE = L("3 + 5 = 9", "3 - 5 = -2")
NOTHING_READ = "3 - 5 = -2"


@pytest.fixture(scope="module", autouse=True)
def _warm():
    D.warm()


def chain(text, sid="c", **more):
    return {"id": sid, "domain": "mathematics", "spec": {"mode": "calc_chain", "params": {"solution_text": text}},
            **more}


def steps_given(steps, sid="c"):
    return {"id": sid, "domain": "mathematics", "spec": {"mode": "calc_chain", "params": {"calc_steps": steps}}}


def equal(a, b, sid, **more):
    return {"id": sid, "domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": a, "expr_b": b}},
            **more}


VERDICT = {"CONFIRMED": "HOLDS", "MISMATCH": "BROKEN", "NOT_APPLICABLE": "INCOMPLETE"}


# ---------------------------------------------------------------- the law
def test_the_cause_rides_beside_a_rail_that_is_on():
    assert D._PARTIAL == D._Rails(True, False, frozenset({"confirmed", "partial"}))
    assert D._r1(D._PARTIAL) and D._r2(D._PARTIAL)
    assert "partial" not in D._CONFIRMED.why and D._PARTIAL != D._CONFIRMED


@pytest.mark.parametrize("values,verdict", [
    (("_CONFIRMED",), "HOLDS"),
    (("_PARTIAL",), "PARTIAL"),
    (("_PARTIAL", "_CONFIRMED"), "PARTIAL"),
    (("_CONFIRMED", "_PARTIAL", "_CONFIRMED"), "PARTIAL"),
    (("_PARTIAL", "_PARTIAL"), "PARTIAL"),
    (("_PARTIAL", "_BROKEN"), "BROKEN"),            # a false step is false whatever was left beside it
    (("_PARTIAL", "_ERROR"), "SYSTEM_ERROR"),
    (("_PARTIAL", "_GAP"), "INCOMPLETE"),
    (("_PARTIAL", "_CUT"), "INCOMPLETE"),
    (("_PARTIAL", "_GAP", "_BROKEN", "_ERROR"), "BROKEN"),
])
def test_partial_comes_after_every_other_verdict_and_before_holds(values, verdict):
    for order in itertools.permutations(values):
        assert D._readout(D._meet(getattr(D, v) for v in order)) == verdict, order


NODE = {"id": "x", "at": 0, "missing": [], "seams": [], "repeated": False}


def test_the_cause_is_a_steps_own_and_is_never_inherited():
    assert D._transfer(NODE, D._PARTIAL, []) == (D._PARTIAL, False, None)
    assert D._transfer(NODE, D._PARTIAL, [D._CONFIRMED]) == (D._PARTIAL, False, None)
    # a step that stands on one holds, and carries no cause of its own
    assert D._transfer(NODE, D._CONFIRMED, [D._PARTIAL]) == (D._CONFIRMED, False, None)
    # and what it stands on governs it as it governs any holding step
    assert D._transfer(NODE, D._PARTIAL, [D._BROKEN]) == (D._BROKEN, False, None)
    assert D._transfer(NODE, D._PARTIAL, [D._ERROR]) == (D._ERROR, False, None)
    assert D._transfer(NODE, D._PARTIAL, [D._GAP]) == (D._GAP, False, None)
    assert D._transfer(NODE, D._PARTIAL, [None]) is None


LEFT = {"complete": False, "unit": "line", "found": 2, "graded": 1, "unread": 1, "unread_at": [{"line": 2, "why": "x"}]}


@pytest.mark.parametrize("result,left", [
    ({"status": "CONFIRMED", "data": {"coverage": LEFT}}, True),
    ({"status": "CONFIRMED", "data": {"coverage": {"complete": False}}}, True),
    ({"status": "CONFIRMED", "data": {"coverage": dict(LEFT, complete=True, unread=0)}}, False),
    ({"status": "CONFIRMED", "data": {"coverage": {}}}, False),             # says nothing either way
    ({"status": "CONFIRMED", "data": {"coverage": {"complete": None}}}, False),
    ({"status": "CONFIRMED", "data": {"coverage": "not complete"}}, False),
    ({"status": "CONFIRMED", "data": {}}, False),
    ({"status": "CONFIRMED", "data": None}, False),
    ({"status": "CONFIRMED"}, False),
    ({"status": "MISMATCH", "data": {"coverage": LEFT}}, False),            # false is false
    ({"status": "NOT_APPLICABLE", "data": {"coverage": LEFT}}, False),      # it gave no verdict to qualify
    ({"status": "ERROR", "data": {"coverage": LEFT}}, False),
    (None, False),
])
def test_what_makes_a_check_one_that_left_something(result, left):
    got = D._left(result)
    assert (got is not None) is left
    if left:
        assert got is result["data"]["coverage"]


# ---------------------------------------------------------------- one chain, by its text
@pytest.mark.parametrize("text,status,found,graded,unread", TEXTS)
def test_the_verdict_over_one_chain(text, status, found, graded, unread):
    own = M.verify_calc_chain({"solution_text": text})
    out = verify_derivation([chain(text)])
    entry = out["trail"][0]
    assert (entry["status"], entry["detail"]) == (status, own.detail)          # the step is what it was
    partial = status == "CONFIRMED" and bool(unread)
    assert out["verdict"] == ("PARTIAL" if partial else VERDICT[status]), text
    assert out["partial_at"] == ("c" if partial else None)
    assert out["confirmed_steps"] == (1 if status == "CONFIRMED" else 0)
    assert (out["broken_at"], out["gap_at"], out["error_at"]) == (
        "c" if status == "MISMATCH" else None, "c" if status == "NOT_APPLICABLE" else None, None)
    if partial:
        assert out["trust"] is None and entry["coverage"]["complete"] is False
        assert out["read"].startswith("what was graded survived 1 attempted refutation; ")


def test_the_table_holds_every_kind():
    kinds = {(status, bool(unread)) for _t, status, _f, _g, unread in TEXTS}
    assert kinds == {(s, u) for s in ("CONFIRMED", "MISMATCH", "NOT_APPLICABLE") for u in (False, True)}
    assert sum(1 for _t, status, _f, _g, unread in TEXTS if status == "CONFIRMED" and unread) >= 20


@pytest.mark.parametrize("steps,status,given,graded,unread", STEPS)
def test_the_verdict_over_steps_given(steps, status, given, graded, unread):
    out = verify_derivation([steps_given(list(steps))])
    partial = status == "CONFIRMED" and bool(unread)
    assert out["trail"][0]["status"] == status
    assert out["verdict"] == ("PARTIAL" if partial else VERDICT[status])
    assert out["partial_at"] == ("c" if partial else None)


def test_a_line_read_in_part_is_a_line_left():
    text = "3 + 5 = 8 and 100 * 20 = 50%"
    out = verify_derivation([chain(text)])
    assert out["trail"][0]["coverage"]["unread_at"] == [{"line": 1, "why": M._WHY_PERCENT, "in_part": True}]
    assert (out["verdict"], out["partial_at"]) == ("PARTIAL", "c")


def test_only_a_holds_carries_trust(monkeypatch):
    monkeypatch.setattr(D, "_trust", lambda: {"available": True, "said": "of a survival"})
    assert verify_derivation([chain(WHOLE)])["trust"] == {"available": True, "said": "of a survival"}
    for text in (ONE_LEFT, FALSE, NOTHING_READ):
        assert verify_derivation([chain(text)])["trust"] is None


# ---------------------------------------------------------------- the sentence
TAIL = ", and nothing is said of what was left: `coverage` on the trail names it; not shown true"


def test_the_sentence_says_what_was_left():
    one = verify_derivation([chain(ONE_LEFT)])
    assert one["read"] == ("what was graded survived 1 attempted refutation; 1 line of what a check was given was "
                           "not graded in full" + TAIL)
    three = verify_derivation([chain(L("3 + 5 = 8", "3 - 5 = -2", "Total = 12", "3 + 4 = 7/2"))])
    assert three["read"] == ("what was graded survived 1 attempted refutation; 3 lines of what a check was given "
                             "were not graded in full" + TAIL)
    given = verify_derivation([steps_given(["3+5=8", "then", "add"])])
    assert given["read"] == ("what was graded survived 1 attempted refutation; 2 steps of what a check was given "
                             "were not graded" + TAIL)
    two = verify_derivation([chain(ONE_LEFT, "a"), chain(L("1 + 1 = 2", "2 - 5 = -3", "1 - 5 = -4"), "b")])
    assert two["read"] == ("what was graded survived 2 attempted refutations; 3 lines of what 2 checks were given "
                           "were not graded in full" + TAIL)
    mixed = verify_derivation([chain(ONE_LEFT, "a"), steps_given(["3+5=8", "then"], "b")])
    assert mixed["read"] == ("what was graded survived 2 attempted refutations; 2 lines or steps of what 2 checks "
                             "were given were not graded in full" + TAIL)
    assert verify_derivation([chain(WHOLE)])["read"].startswith("survived 1 attempted refutation; not shown true")
    # a step beside it that read all it was given is no check that left something
    beside = verify_derivation([chain(WHOLE, "w"), chain(ONE_LEFT), equal("3 + 5", "8", "t")])
    assert beside["read"] == ("what was graded survived 3 attempted refutations; 1 line of what a check was given "
                              "was not graded in full" + TAIL)


def test_the_sentence_of_a_count_that_names_no_number():
    agg = {"attempted": 4, "survived": 3, "counterexamples": 0}       # what survived is counted, not what was tried
    assert D._read("PARTIAL", agg, [{"complete": False}]) == (
        "what was graded survived 3 attempted refutations; a check did not grade all it was given" + TAIL)
    assert D._read("PARTIAL", agg, [{"complete": False}, {}]) == (
        "what was graded survived 3 attempted refutations; 2 checks did not grade all they were given" + TAIL)
    assert D._read("PARTIAL", agg, [{"unit": "row", "unread": 1}]) == (
        "what was graded survived 3 attempted refutations; 1 row of what a check was given was not graded" + TAIL)


# ---------------------------------------------------------------- among other steps
TRUE_STEP, FALSE_STEP = equal("3 + 5", "8", "t"), equal("3 + 5", "9", "f")
GAP_STEP = chain(NOTHING_READ, "g")
ERROR_STEP = {"id": "e", "domain": "mathematics", "spec": {"mode": "no such mode", "params": {}}}


@pytest.mark.parametrize("others,verdict,pointers", [
    ([TRUE_STEP], "PARTIAL", {}),
    ([FALSE_STEP], "BROKEN", {"broken_at": "f"}),
    ([GAP_STEP], "INCOMPLETE", {"gap_at": "g"}),
    ([ERROR_STEP], "SYSTEM_ERROR", {"error_at": "e"}),
    ([TRUE_STEP, GAP_STEP, FALSE_STEP], "BROKEN", {"broken_at": "f", "gap_at": "g"}),
])
def test_the_verdict_among_other_steps_in_every_order(others, verdict, pointers):
    listing = [chain(ONE_LEFT)] + others
    for order in itertools.permutations(listing):
        out = verify_derivation([dict(s) for s in order])
        assert out["verdict"] == verdict, [s["id"] for s in order]
        assert out["partial_at"] == "c"             # the chain held over a line it left, whatever stands beside it
        for field in ("broken_at", "gap_at", "error_at"):
            assert out[field] == pointers.get(field)
        by_id = {t["id"]: t for t in out["trail"]}
        assert by_id["c"]["status"] == "CONFIRMED" and by_id["c"]["coverage"]["unread"] == 1


def test_a_step_may_stand_on_a_chain_that_left_a_line():
    out = verify_derivation([chain(ONE_LEFT), equal("3 + 5", "8", "t", uses=["c"])])
    after = out["trail"][1]
    assert after["status"] == "CONFIRMED" and after["link_ok"] and "builds_on_unconfirmed" not in after
    assert (out["verdict"], out["partial_at"], out["confirmed_steps"]) == ("PARTIAL", "c", 2)


def test_a_chain_that_stands_on_a_false_step_is_not_what_held():
    out = verify_derivation([FALSE_STEP, chain(ONE_LEFT, uses=["f"])])
    assert (out["verdict"], out["broken_at"], out["partial_at"]) == ("BROKEN", "f", None)
    assert out["trail"][1]["builds_on_unconfirmed"] == ["f"]


def test_the_first_such_step_in_listed_order_is_named():
    a, b = chain(ONE_LEFT, "a"), steps_given(["3+5=8", "then"], "b")
    assert verify_derivation([a, b])["partial_at"] == "a"
    assert verify_derivation([b, a])["partial_at"] == "b"
    assert verify_derivation([chain(WHOLE, "w"), b, a])["partial_at"] == "b"


def test_the_rule_is_the_derivations_for_any_check(monkeypatch):
    """A check of any domain that reports a count that is not complete: the verdict is PARTIAL by that alone."""
    def said(domain, spec):
        cov = spec.get("coverage")
        return {"status": spec["status"], "detail": "said", "data": {} if cov is None else {"coverage": cov}}

    monkeypatch.setattr(D, "verify_step", said)

    def step(status, coverage=None, sid="s"):
        return {"id": sid, "domain": "physics", "spec": {"status": status, "coverage": coverage}}

    assert verify_derivation([step("CONFIRMED")])["verdict"] == "HOLDS"
    assert verify_derivation([step("CONFIRMED", {"complete": True})])["verdict"] == "HOLDS"
    out = verify_derivation([step("CONFIRMED", {"complete": False})])
    assert (out["verdict"], out["partial_at"]) == ("PARTIAL", "s")
    assert out["read"] == "what was graded survived 0 attempted refutations; a check did not grade all it was given" + TAIL
    assert verify_derivation([step("MISMATCH", {"complete": False})])["verdict"] == "BROKEN"
    assert verify_derivation([step("NOT_APPLICABLE", {"complete": False})])["verdict"] == "INCOMPLETE"
    assert verify_derivation([step("NOT_APPLICABLE", {"complete": False})])["partial_at"] is None


# ---------------------------------------------------------------- the seal
@pytest.fixture
def stores(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    for var in ("CONCORDANCE_CAS_DIR", "CONCORDANCE_LEDGER_DIR"):
        monkeypatch.delenv(var, raising=False)
    return tmp_path


def test_every_verdict_of_a_derivation_has_its_seal_status():
    assert receipts._VERDICT_TO_OVERALL["PARTIAL"] == "QUARANTINE"
    reached = {D._readout(D._meet(v)) for n in range(4) for v in itertools.product(
        (D._CONFIRMED, D._PARTIAL, D._BROKEN, D._ERROR, D._GAP, D._CUT), repeat=n)}
    assert reached == {"HOLDS", "PARTIAL", "BROKEN", "SYSTEM_ERROR", "INCOMPLETE"}
    assert reached <= set(receipts._VERDICT_TO_OVERALL)     # none falls to the default, which is REJECT
    assert [v for v, o in receipts._VERDICT_TO_OVERALL.items() if o == "PASS"] == ["HOLDS"]


def test_a_partial_verdict_is_sealed_held_and_never_ledgered(stores):
    out = verify_derivation([chain(ONE_LEFT)])
    sealed = receipts.attach(out, config=C, domain="mathematics", enabled=True)
    assert sealed["verdict"] == "PARTIAL" and sealed["seal"]["ledgered"] is False
    record = cas.fetch(sealed["seal"]["content_hash"])
    assert record["overall"] == "QUARANTINE"
    gate = record["gate_results"][0]
    assert (gate["status"], gate["reasons"]) == ("REJECT", ["derivation verdict: PARTIAL"])
    assert gate["details"]["verdict"] == "PARTIAL" and gate["details"]["partial_at"] == "c"
    assert gate["details"]["read"] == out["read"]
    step = record["verifier_results"][0]
    assert step["status"] == "CONFIRMED"
    assert step["detail"] == "all 1 steps verified; 1 of 2 lines with an equals sign was not graded in full (line 2)"
    assert ledger.verify_chain()["total"] == 0


def test_a_chain_read_whole_is_sealed_as_it_was(stores):
    out = verify_derivation([chain(WHOLE)])
    sealed = receipts.attach(out, config=C, domain="mathematics", enabled=True)
    assert sealed["verdict"] == "HOLDS" and sealed["seal"]["ledgered"] is True
    record = cas.fetch(sealed["seal"]["content_hash"])
    assert record["overall"] == "PASS" and record["gate_results"][0]["status"] == "PASS"
    assert "partial_at" not in record["gate_results"][0]["details"]          # no new key in a record with none
    assert ledger.verify_chain()["total"] == 1


def test_a_record_names_the_step_whatever_its_verdict():
    broken = receipts.record_from_derivation(verify_derivation([chain(ONE_LEFT), FALSE_STEP])).to_dict()
    assert broken["overall"] == "REJECT" and broken["gate_results"][0]["details"]["partial_at"] == "c"
    for listing in ([FALSE_STEP], [GAP_STEP], [TRUE_STEP], [chain(FALSE)]):
        details = receipts.record_from_derivation(verify_derivation(listing)).to_dict()["gate_results"][0]["details"]
        assert "partial_at" not in details


def test_the_same_verdict_gives_the_same_seal(stores):
    one = receipts.attach(verify_derivation([chain(ONE_LEFT)]), config=C, domain="mathematics", enabled=True)
    two = receipts.attach(verify_derivation([chain(ONE_LEFT)]), config=C, domain="mathematics", enabled=True)
    assert one["seal"]["content_hash"] == two["seal"]["content_hash"]
    other = receipts.attach(verify_derivation([chain(WHOLE)]), config=C, domain="mathematics", enabled=True)
    assert other["seal"]["content_hash"] != one["seal"]["content_hash"]


# ---------------------------------------------------------------- through the tools
def test_the_verify_tool_says_partial_by_steps_and_by_mode():
    by_steps = S._call_tool("verify", {"steps": [chain(ONE_LEFT)], "seal": False}, C)
    assert (by_steps["verdict"], by_steps["partial_at"]) == ("PARTIAL", "c")
    assert by_steps["trail"][0]["coverage"]["unread_at"] == [{"line": 2, "why": M._WHY_NOTHING}]
    by_mode = S._call_tool("verify", {"mode": "calc_chain", "params": {"solution_text": ONE_LEFT}, "seal": False}, C)
    assert (by_mode["verdict"], by_mode["partial_at"]) == ("PARTIAL", "b")
    whole = S._call_tool("verify", {"steps": [chain(WHOLE)], "seal": False}, C)
    assert (whole["verdict"], whole["partial_at"]) == ("HOLDS", None)


def test_a_sealed_reply_of_the_tool_is_held(stores):
    reply = S._call_tool("verify", {"steps": [chain(ONE_LEFT)]}, C)
    assert reply["verdict"] == "PARTIAL" and reply["seal"]["ledgered"] is False
    assert cas.fetch(reply["seal"]["content_hash"])["overall"] == "QUARANTINE"


def test_a_document_over_such_a_chain_is_partial(stores):
    doc = compose.seal_document({"title": "a worked sum", "steps": [chain(ONE_LEFT), TRUE_STEP]}, C)
    assert doc["verdict"] == "PARTIAL" and doc["root"]
    assert cas.fetch(doc["root"])["verdict"] == "PARTIAL"
    assert cas.fetch(doc["derivation_seal"]["content_hash"])["overall"] == "QUARANTINE"
    assert doc["derivation_seal"]["ledgered"] is False
    whole = compose.seal_document({"title": "a worked sum", "steps": [chain(WHOLE), TRUE_STEP]}, C)
    assert whole["verdict"] == "HOLDS" and whole["derivation_seal"]["ledgered"] is True


def test_the_audit_tools_own_partial_is_what_it_was(stores):
    """Its seal covers the claims it checked and none of the text around them, so that seal still passes."""
    r = A.audit("3 + 5 = 8. The moon is made of green cheese.", C, seal=True)
    assert r["verdict"] == "PARTIAL" and r["coverage"]["unchecked_text"] == ["The moon is made of green cheese"]
    assert cas.fetch(r["seal"]["content_hash"])["overall"] == "PASS" and r["seal"]["ledgered"] is True


def test_the_tools_words_name_the_verdict():
    said = tool_registry.BY_NAME["verify"].description
    assert "PARTIAL means what was checked held and something was left unchecked" in said
    assert "`partial_at` names the step" in said
    assert "PARTIAL = what was checked held and something was left unchecked" in S.INSTRUCTIONS


def test_a_scribes_cell_over_a_chain_read_in_part_proves_nothing():
    from concordance_core.scribe import core
    part = [{"id": "c", "domain": "mathematics",
             "spec": {"mode": "calc_chain", "params": {"calc_steps": ["3+5=8", "then"], "claimed_answer": "<value>"}}}]
    whole = [{"id": "c", "domain": "mathematics",
              "spec": {"mode": "calc_chain", "params": {"calc_steps": ["3+5=8"], "claimed_answer": "<value>"}}}]
    cells = core.verify_matrix(["w1", "w2"], ["part", "whole"], [[8, 8], [9, 9]], {"part": part, "whole": whole})
    assert cells["w1"]["whole"]["verdict"] == "CONFIRMED"
    assert cells["w1"]["part"] == {
        "verdict": "UNCHECKED", "composite": "PARTIAL",
        "detail": "all 1 steps verified; final answer 8.0; 1 of 2 steps given was not graded (step 2)"}
    assert cells["w2"]["part"]["verdict"] == cells["w2"]["whole"]["verdict"] == "MISMATCH"     # false is false


# ---------------------------------------------------------------- against texts whose lines are known
def test_the_verdict_is_right_on_texts_whose_lines_are_known():
    """400 generated solutions of two to six lines in six layouts (the count's own generator, another seed). Each
    line is an equation this reader grades, true or false, or a line of one of eight kinds it does not. A false
    graded line is BROKEN; all true with a line left is PARTIAL; all true with every line graded is HOLDS."""
    rng = random.Random(20261209)
    seen = {"HOLDS": 0, "PARTIAL": 0, "BROKEN": 0}
    for _ in range(400):
        text, truth, alone, _count = solution(rng)
        out = verify_derivation([chain(text)])
        want = "BROKEN" if not all(truth) else "PARTIAL" if alone else "HOLDS"
        assert out["verdict"] == want, text
        assert out["partial_at"] == ("c" if want == "PARTIAL" else None), text
        assert (out["trust"] is None) or want == "HOLDS", text
        seen[want] += 1
    assert seen["HOLDS"] > 40 and seen["PARTIAL"] > 60 and seen["BROKEN"] > 150, seen
