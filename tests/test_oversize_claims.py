"""TOO LARGE TO CHECK IS NOT OUR FAILURE (2026-12-04, the owner's yes to "make a claim over 4,000 characters
answer INCOMPLETE instead of SYSTEM_ERROR").

Two guards stand in front of every check and refuse a packet over a size bound before anything reads it
(derivation.verify_math and derivation.verify_domain). Each answered ERROR, which the composite reads as
SYSTEM_ERROR, "a failure on our side". Nothing had failed: the claim was not checked. Measured before the
change: a true column of money amounts over the bound came back SYSTEM_ERROR, and so did a true small claim
written beside it.

What is pinned here:
  * a packet over the bound is NOT_APPLICABLE from both guards, the composite is INCOMPLETE, and no reply says
    "a failure on our side";
  * the bound is where it was, to the character, and what is at it or under it is judged as before;
  * a false claim beside an oversize one is still BROKEN, and a true one beside it is INCOMPLETE;
  * the memo keeps no answer a setting gave, so with the bound raised the same packet is checked;
  * what was an ERROR for another reason is still one;
  * the plain-claim reply says a check read the claim and could not judge it, never that nothing was recognised.
"""
from __future__ import annotations

import json

import pytest

from concordance_core import audit as A
from concordance_core import bucket, derivation
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify_derivation, verify_step
from concordance_core.mcp import server as S

C = EngineConfig()
BOUND = 4000
SETTING = "CONCORDANCE_MAX_EXPR_CHARS"
TOO_LARGE = {"expression": {"status": "NOT_APPLICABLE", "detail": "expression too large to check (> 4000 chars)",
                            "setting": SETTING},
             "packet": {"status": "NOT_APPLICABLE", "detail": "packet too large to check (> 4000 chars)",
                        "setting": SETTING}}
OUR_FAILURE = "failure on our side"
READ_NOT_JUDGED = ("a check read this claim and could not judge it: `checks` gives the reason in each `detail`. "
                   "This says nothing about whether the claim is true.")
NOTHING_RECOGNISED = "no deterministic extractor recognised a checkable claim"
PUBFIN = {"par": 12_000_000, "annual_rate": 0.045, "term_months": 240, "claimed_monthly_pi": 75917.93}
QUAD = "A quadrilateral with sides 7, 24, 20 and 15 has area 230."


@pytest.fixture(autouse=True)
def _the_bound_as_shipped(monkeypatch):
    monkeypatch.setattr(derivation, "_MAX_SPEC_CHARS", BOUND)


@pytest.fixture
def memo(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "1")
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))


def ones(k):
    return " + ".join(["1"] * k)


def column(k):
    """k money amounts, their total, and a total one unit off."""
    amounts = [f"{1000 + 7 * i}.{(13 * i) % 100:02d}" for i in range(k)]
    cents = sum(int(a.replace(".", "")) for a in amounts)
    return " + ".join(amounts), f"{cents // 100}.{cents % 100:02d}", f"{cents // 100 + 1}.{cents % 100:02d}"


def padded(base, key, size):
    """`base` with a filler field that makes its JSON exactly `size` characters."""
    empty = len(json.dumps(dict(base, **{key: ""}), default=str))
    out = dict(base, **{key: "p" * (size - empty)})
    assert len(json.dumps(out, default=str)) == size
    return out


def equality(a, b, **more):
    return {"mode": "equality", "params": dict({"expr_a": a, "expr_b": b}, **more)}


def pubfin(claim=75917.93, **more):
    return {"PUBFIN_VERIFY": dict(PUBFIN, claimed_monthly_pi=claim, **more)}


def math_step(spec, sid="m", **more):
    return dict({"id": sid, "domain": "mathematics", "spec": spec}, **more)


def report(text):
    return A.audit(text, C, seal=False, index=False, card=False)


def plain(text):
    return S._call_tool("verify", {"claim": text, "seal": False}, C)


OVER_MATH = equality("1 + 1", "2", pad="p" * 5000)              # true, and checked once the bound allows it
OVER_PACKET = pubfin(note="n" * 5000)                           # likewise
LONG_SUM = ones(1100)                                           # 4,397 characters


# ---------------------------------------------------------------- the two guards


@pytest.mark.parametrize("spec", [
    equality("x" * 5000, "1"),
    equality("1", "x" * 5000),
    equality(LONG_SUM, "1100"),
    equality(LONG_SUM, "1101"),
    OVER_MATH,
    {"mode": "numeric", "params": {"numeric_expr": LONG_SUM, "claimed_value": 1100}},
    {"mode": "solve", "params": {"equation": "x = " + LONG_SUM, "claimed_solutions": ["1100"]}},
    {"mode": "system", "params": {"equations": ["x = 1"] * 600, "claimed_solution": {"x": "1"}}},
])
def test_an_expression_over_the_bound_is_not_checked_and_that_is_not_an_error(spec):
    assert verify_step("mathematics", spec) == TOO_LARGE["expression"]


@pytest.mark.parametrize("domain, spec", [
    ("public_finance", OVER_PACKET),
    ("public_finance", pubfin(80000.0, note="n" * 5000)),
    ("mathematics", {"MATH_VERIFY": {"mode": "numeric", "numeric_expr": LONG_SUM, "claimed_value": 1100}}),
    ("geometry", {"GEOM_VERIFY": {"quad_a": 7, "note": "n" * 5000}}),
    ("no_such_domain", {"X": "y" * 5000}),
])
def test_a_packet_over_the_bound_is_not_checked_and_that_is_not_an_error(domain, spec):
    assert verify_step(domain, spec) == TOO_LARGE["packet"]


def test_the_refusal_names_the_bound_in_force(monkeypatch):
    monkeypatch.setattr(derivation, "_MAX_SPEC_CHARS", 100)
    assert verify_step("mathematics", equality("1" * 200, "1"))["detail"] == "expression too large to check (> 100 chars)"
    assert verify_step("public_finance", pubfin(note="n" * 200))["detail"] == "packet too large to check (> 100 chars)"


@pytest.mark.parametrize("size, b, want", [
    (BOUND - 1, "2", "CONFIRMED"), (BOUND - 1, "3", "MISMATCH"),
    (BOUND, "2", "CONFIRMED"), (BOUND, "3", "MISMATCH"),
    (BOUND + 1, "2", "NOT_APPLICABLE"), (BOUND + 1, "3", "NOT_APPLICABLE"),
])
def test_the_expression_bound_is_where_it_was_to_the_character(size, b, want):
    got = verify_step("mathematics", {"mode": "equality", "params": padded({"expr_a": "1 + 1", "expr_b": b}, "pad", size)})
    assert got["status"] == want
    assert (got == TOO_LARGE["expression"]) == (size > BOUND)


@pytest.mark.parametrize("size, claim, want", [
    (BOUND - 1, 75917.93, "CONFIRMED"), (BOUND - 1, 80000.0, "MISMATCH"),
    (BOUND, 75917.93, "CONFIRMED"), (BOUND, 80000.0, "MISMATCH"),
    (BOUND + 1, 75917.93, "NOT_APPLICABLE"), (BOUND + 1, 80000.0, "NOT_APPLICABLE"),
])
def test_the_packet_bound_is_where_it_was_to_the_character(size, claim, want):
    got = verify_step("public_finance", padded(pubfin(claim), "note", size))
    assert got["status"] == want
    assert (got == TOO_LARGE["packet"]) == (size > BOUND)


def test_what_was_an_error_for_another_reason_is_still_one():
    big = {"expr_a": "x" * 5000, "expr_b": "1"}
    assert verify_step("mathematics", {"mode": "no_such_mode", "params": big}) == {
        "status": "ERROR", "detail": "unknown math mode 'no_such_mode'"}
    assert verify_step("", equality("x" * 5000, "1")) == {"status": "ERROR", "detail": "step missing 'domain'"}
    out = verify_derivation([math_step({"mode": "no_such_mode", "params": big})])
    assert out["verdict"] == "SYSTEM_ERROR" and OUR_FAILURE in out["means"]


def test_a_small_packet_no_check_applies_to_says_what_it_said():
    assert verify_step("no_such_domain", {"X": "y"}) == {
        "status": "NOT_APPLICABLE", "detail": "no applicable secular verifier for this domain/artifact"}


# ---------------------------------------------------------------- the composite


@pytest.mark.parametrize("step, what", [
    (math_step(equality(LONG_SUM, "1100")), "expression"),
    (math_step(equality(LONG_SUM, "1101")), "expression"),
    ({"id": "m", "domain": "public_finance", "spec": OVER_PACKET}, "packet"),
])
def test_one_step_over_the_bound_is_incomplete_and_no_failure_of_ours(step, what):
    out = verify_derivation([step])
    assert out["verdict"] == "INCOMPLETE" and "means" not in out
    assert out["gap_at"] == "m" and out["error_at"] is None and out["broken_at"] is None and out["asks"] == []
    assert "a gap, not a verdict" in out["read"]
    (entry,) = out["trail"]
    assert entry["status"] == "NOT_APPLICABLE" and entry["detail"] == TOO_LARGE[what]["detail"]
    assert "setting" not in entry and "guidance" not in entry


def test_beside_a_true_step_it_is_incomplete_and_beside_a_false_one_broken():
    over = math_step(equality(LONG_SUM, "1100"))
    true = verify_derivation([over, math_step(equality("2 + 2", "4"), "n")])
    assert true["verdict"] == "INCOMPLETE" and "means" not in true
    assert [t["status"] for t in true["trail"]] == ["NOT_APPLICABLE", "CONFIRMED"]
    false = verify_derivation([math_step(equality("2 + 2", "5"), "n"), over])
    assert false["verdict"] == "BROKEN" and false["broken_at"] == "n" and false["error_at"] is None


def test_a_step_that_stands_on_it_is_not_confirmed_by_it():
    out = verify_derivation([math_step(equality(LONG_SUM, "1100")),
                             math_step(equality("2 + 2", "4"), "n", uses=["m"])])
    assert out["verdict"] == "INCOMPLETE" and out["confirmed_steps"] == 0
    assert [(t["id"], t["status"], t["link_ok"]) for t in out["trail"]] == [("m", "NOT_APPLICABLE", True),
                                                                           ("n", "CONFIRMED", False)]


# ---------------------------------------------------------------- the memo


@pytest.mark.parametrize("step", [math_step(OVER_MATH), {"id": "m", "domain": "public_finance", "spec": OVER_PACKET}])
def test_the_memo_keeps_no_refusal_for_size_so_a_raised_bound_gets_the_packet_checked(memo, monkeypatch, step):
    first = verify_derivation([step])
    assert first["verdict"] == "INCOMPLETE"
    assert first["trail"][0]["memo"]["hit"] is False and first["trail"][0]["memo"]["stored"] is False
    assert bucket.stats()["buckets"] == 0
    again = verify_derivation([step])                                  # and it is not served from anywhere
    assert again["verdict"] == "INCOMPLETE" and again["trail"][0]["memo"]["hit"] is False
    monkeypatch.setattr(derivation, "_MAX_SPEC_CHARS", 3 * BOUND)      # the operator raises the bound
    raised = verify_derivation([step])
    assert raised["verdict"] == "HOLDS"
    assert raised["trail"][0]["memo"]["hit"] is False and raised["trail"][0]["memo"]["stored"] is True
    assert bucket.stats()["buckets"] == 1


@pytest.mark.parametrize("status", sorted(bucket._MEMO_STATUSES))
def test_store_keeps_an_answer_and_keeps_none_a_setting_gave(memo, status):
    key = bucket.key_for("public_finance", "a" * 64)
    assert bucket.store(key, {"status": status, "detail": "d", "setting": SETTING}, "public_finance", "a" * 64) is False
    assert bucket.lookup(key) is None and bucket.stats()["buckets"] == 0
    assert bucket.store(key, {"status": status, "detail": "d", "setting": None}, "public_finance", "a" * 64) is True
    assert bucket.lookup(key)["status"] == status
    assert "setting" not in bucket.lookup(key)


def test_store_still_keeps_no_error(memo):
    key = bucket.key_for("public_finance", "a" * 64)
    assert bucket.store(key, {"status": "ERROR", "detail": "d"}, "public_finance", "a" * 64) is False
    assert bucket.store(key, {"status": "ERROR", "detail": "d", "setting": SETTING}, "public_finance", "a" * 64) is False
    assert bucket.stats()["buckets"] == 0


def test_another_reason_a_check_did_not_apply_is_kept_as_it_was(memo):
    step = math_step(equality("x" + " + 1" * 99, "x + 99"))               # refused by the parser's own bound
    first = verify_derivation([step])
    assert first["trail"][0]["status"] == "NOT_APPLICABLE" and first["trail"][0]["memo"]["stored"] is True
    assert verify_derivation([step])["trail"][0]["memo"]["hit"] is True


# ---------------------------------------------------------------- as a text


@pytest.mark.parametrize("text", [
    LONG_SUM + " = 1100",
    LONG_SUM + " = 1101",
    " = ".join(column(420)[:2]),
    " = ".join(column(420)[::2]),
])
def test_a_text_claim_over_the_bound_gets_no_verdict_and_says_why(text):
    assert len(text) > BOUND
    r = report(text)
    assert r["verdict"] == "INCOMPLETE" and (r["held"], r["broken"], r["unchecked"]) == (0, 0, 1)
    (row,) = r["results"]
    assert row["status"] == "NOT_APPLICABLE" and row["detail"] == TOO_LARGE["expression"]["detail"]
    assert row["claim"] == text and r["coverage"]["complete"] is True and r["asks"] == []


def test_a_column_just_under_the_bound_is_judged():
    amounts, total, wrong = column(364)
    assert len(amounts + " = " + total) < BOUND
    assert report(amounts + " = " + total)["verdict"] == "HOLDS"
    assert report(amounts + " = " + wrong)["verdict"] == "BROKEN"


@pytest.mark.parametrize("text, verdict, statuses", [
    ("2 + 2 = 4. " + LONG_SUM + " = 1100", "INCOMPLETE", ["CONFIRMED", "NOT_APPLICABLE"]),
    (LONG_SUM + " = 1100. Also 2 + 2 = 4.", "INCOMPLETE", ["NOT_APPLICABLE", "CONFIRMED"]),
    ("2 + 2 = 5. " + LONG_SUM + " = 1100", "BROKEN", ["MISMATCH", "NOT_APPLICABLE"]),
    (LONG_SUM + " = 1100. Also 2 + 2 = 5.", "BROKEN", ["NOT_APPLICABLE", "MISMATCH"]),
])
def test_a_small_claim_beside_it_is_still_judged(text, verdict, statuses):
    r = report(text)
    assert r["verdict"] == verdict and [x["status"] for x in r["results"]] == statuses


# ---------------------------------------------------------------- through the tools


@pytest.mark.parametrize("args", [
    {"mode": "numeric", "params": {"numeric_expr": LONG_SUM, "claimed_value": 1100}},
    {"mode": "equality", "params": {"expr_a": LONG_SUM, "expr_b": "1100"}},
    {"steps": [math_step(equality(LONG_SUM, "1100"))]},
    {"steps": [{"id": "m", "domain": "public_finance", "spec": OVER_PACKET}]},
    {"claim": LONG_SUM + " = 1100"},
])
def test_the_verify_tool_answers_incomplete_and_never_a_failure_of_ours(args):
    out = S._call_tool("verify", dict(args, seal=False), C)
    assert out["verdict"] == "INCOMPLETE" and OUR_FAILURE not in json.dumps(out)
    assert [t["status"] for t in out["trail"]] == ["NOT_APPLICABLE"]
    assert "too large to check (> 4000 chars)" in out["trail"][0]["detail"]


def test_the_audit_tool_answers_incomplete():
    out = S._call_tool("audit", {"text": LONG_SUM + " = 1100", "seal": False}, C)
    assert out["verdict"] == "INCOMPLETE" and OUR_FAILURE not in json.dumps(out)


def test_sealed_it_is_held_and_not_judged(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    out = S._call_tool("verify", {"steps": [math_step(equality(LONG_SUM, "1100"))]}, EngineConfig())
    assert out["verdict"] == "INCOMPLETE" and out["seal"]["content_hash"]
    kept = S._call_tool("seal_fetch", {"hash": out["seal"]["content_hash"]}, EngineConfig())
    assert "error" not in kept and OUR_FAILURE not in json.dumps(kept) and "too large to check" in json.dumps(kept)
    assert kept["overall"] == "QUARANTINE"                 # held and not judged, as every INCOMPLETE is sealed
    assert [(v["status"], v["detail"]) for v in kept["verifier_results"]] == [
        ("NOT_APPLICABLE", TOO_LARGE["expression"]["detail"])]


# ---------------------------------------------------------------- the plain-claim reply


@pytest.mark.parametrize("text", [
    LONG_SUM + " = 1100",                                  # over the size bound
    ones(668) + " = 668",                                  # over the parser's own bound
    "limit of 1/x as x approaches 0 is oo",                # a limit with no one value
    "2 + 2 = 4. " + LONG_SUM + " = 1100",                  # beside a claim that holds
])
def test_a_claim_a_check_read_and_could_not_judge_is_said_to_be_that(text):
    out = plain(text)
    assert out["verdict"] == "INCOMPLETE" and out["asks"] == [] and out["means"] == READ_NOT_JUDGED
    assert "structured" not in out                         # never the template for a claim nothing recognised
    assert "NOT_APPLICABLE" in [c["verdict"] for c in out["checks"]]
    assert all(c["detail"] for c in out["checks"])


def test_beside_a_governed_claim_it_is_not_called_every_claim():
    out = plain("It is false that 2 + 2 = 5. " + ones(668) + " = 668")
    assert [c["verdict"] for c in out["checks"]] == ["DECLINED", "NOT_APPLICABLE"]
    assert out["means"] == READ_NOT_JUDGED


def test_a_question_a_check_asked_still_comes_first():
    out = plain(QUAD + " " + ones(668) + " = 668")
    assert len(out["asks"]) == 1 and out["means"].startswith("a check read this claim, and a fact it needs")


def test_the_other_three_explanations_are_as_they_were():
    nothing = plain("The sky is pleasant today.")
    assert nothing["means"].startswith(NOTHING_RECOGNISED) and "structured" in nothing and nothing["checks"] == []
    governed = plain("It is not true that 2 + 2 = 5.")
    assert governed["means"].startswith("every checkable claim here is governed")
    assert "means" not in plain("2 + 2 = 5. " + LONG_SUM + " = 1100")       # BROKEN explains itself


@pytest.mark.parametrize("results, asks, governed, want", [
    ([{"status": "NOT_APPLICABLE"}], [], [], "a check read this claim and could not"),
    ([{"status": "CONFIRMED"}, {"status": "NOT_APPLICABLE"}], [], [], "a check read this claim and could not"),
    ([{"status": "DECLINED"}, {"status": "NOT_APPLICABLE"}], [], [{"claim": "c", "by": "not"}],
     "a check read this claim and could not"),
    ([{"status": "NOT_APPLICABLE"}], [{"step": "a1", "need": "x"}], [], "a check read this claim, and a fact"),
    ([{"status": "DECLINED"}], [], [{"claim": "c", "by": "not"}], "every checkable claim here is governed"),
    ([{"status": "ERROR"}], [], [], NOTHING_RECOGNISED),
    ([{"status": "CONFIRMED"}], [], [], NOTHING_RECOGNISED),
    ([], [], [], NOTHING_RECOGNISED),
])
def test_which_explanation_an_incomplete_plain_reply_carries(monkeypatch, results, asks, governed, want):
    """The rule alone, on a report made by hand: a question first, then a claim read and not judged, then a
    reply where every claim is governed, and last a text nothing recognised."""
    def made(skeleton, config, seal=True, **_):
        return {"verdict": "INCOMPLETE", "claims_found": len(results), "asks": asks, "coverage": {"governed": governed},
                "results": [dict(r, claim="c", domain="mathematics", detail="d") for r in results]}
    monkeypatch.setattr(A, "audit", made)
    out = plain("anything at all")
    assert out["means"].startswith(want)
    assert ("structured" in out) == (want == NOTHING_RECOGNISED)
