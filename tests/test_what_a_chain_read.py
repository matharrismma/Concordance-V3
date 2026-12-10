"""A worked chain's reply says what it graded and what it left alone (2026-12-05).

A chain is confirmed when every step it GRADED holds. A line it could not read was skipped without a word, so a
confirmed solution could hold a line nobody checked ("3 - 5 = -2", a wrapped expression, a line that reads as
algebra) and the reply did not say so. A step of calc_steps that was no "lhs = rhs" was dropped the same way.

Now every reply counts. Of a solution text, the lines that hold an equals sign: such a line is graded when a step
was read from it and no equation found on it was left alone. Of calc_steps, the steps given. The rest are listed,
each with where it stands and why. The count is in the reply's data (`coverage`), on the trail of a tool's reply,
and in words in the detail, which a seal keeps. It changes no verdict. Every text here is hand-checked.
"""
from __future__ import annotations

import ast
import random
import time
from fractions import Fraction

import pytest

from concordance_core import receipts
from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import mathematics as M

NOTHING, PERCENT, FRACTION, CARRIED = M._WHY_NOTHING, M._WHY_PERCENT, M._WHY_FRACTION, M._WHY_CARRIED
MIXED, JOINED, PROSE, ALGEBRA = M._WHY_MIXED, M._WHY_JOINED, M._WHY_PROSE, M._WHY_ALGEBRA
NAME, OUTSIDE, BESIDE = M._WHY_NAME, M._WHY_OUTSIDE, M._WHY_BESIDE


def L(*lines: str) -> str:
    return "\n".join(lines)


def read(text: str):
    r = M.verify_calc_chain({"solution_text": text})
    return r.status, r.detail, (r.data or {}).get("coverage")


def left(coverage):
    """The lines a reply lists as not graded in full: (line, why), or (line, why, "part") where a step was read."""
    return [(e["line"], e["why"]) + (("part",) if e.get("in_part") else ()) for e in coverage["unread_at"]]


def test_the_reasons_are_different_sentences():
    reasons = [NOTHING, PERCENT, FRACTION, CARRIED, MIXED, JOINED, PROSE, ALGEBRA, NAME, OUTSIDE, BESIDE,
               M._WHY_NO_EQUALS, M._WHY_NO_SIDE, M._WHY_NOT_A_STEP]
    assert len(set(reasons)) == len(reasons) and all(r and r == r.strip() for r in reasons)


# ---------------------------------------------------------------- a solution text, by its lines
GSM = L("She has 16 - 3 = <<16-3=13>>13 eggs.", "She sells them for 13 * 2 = <<13*2=26>>26 dollars.", "#### 26")
TEXTS = [
    # (text, status, lines with an equals sign, graded in full, the lines left)
    (L("3 + 5 = 8", "4 + 4 = 8"), "CONFIRMED", 2, 2, []),
    (L("3 + 5 = 8", "4 + 4 = 9"), "MISMATCH", 2, 2, []),
    ("Total = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, NAME, "part")]),   # the name was not checked (graded until 12-05)
    (GSM, "CONFIRMED", 2, 2, []),                                    # the sign before an annotation is its own
    (L("3 + 5 =", "8"), "CONFIRMED", 1, 1, []),
    (L("3 + 5", "= 8"), "CONFIRMED", 1, 1, []),                      # the sign on the second line, the step on both
    (L("3 + 5 = 8", "As said, 3 + 5 = 8"), "CONFIRMED", 2, 2, []),   # said again: graded once, read twice
    (L("5 >= 3", "3 + 5 = 8", "a => b", "4 != 5", "2 == 2", "1 <= 2"), "CONFIRMED", 1, 1, []),
    # a line no step could be read from
    (L("3 + 5 = 8", "3 - 5 = -2"), "CONFIRMED", 2, 1, [(2, NOTHING)]),
    (L("3 + 5 = 8", "", "3 - 5 = -2"), "CONFIRMED", 2, 1, [(3, NOTHING)]),      # a blank line is a line
    ("3 + 5 = 8\r\n3 - 5 = -2", "CONFIRMED", 2, 1, [(2, NOTHING)]),
    (L("Total = 12", "3 + 5 = 8"), "CONFIRMED", 2, 1, [(1, NOTHING)]),
    (L("3 + 5 = 8, so 8 * 2 = 16", "3 times 4 = 12"), "CONFIRMED", 2, 1, [(2, NOTHING)]),
    (L("3 + 5 = 8", "4 + 4 = 9", "50% of 10 = 5"), "MISMATCH", 3, 2, [(3, NOTHING)]),
    (L("- 3 + 5 = 8", "- 4 + 4 = 8", "- 12 apples = 3 boxes"), "CONFIRMED", 3, 2, [(3, NOTHING)]),
    # an equation found and left alone, by the rule that left it
    (L("100 * 20 = 50%", "3 + 5 = 8"), "CONFIRMED", 2, 1, [(1, PERCENT)]),
    (L("3 + 4 = 7/2", "3 + 5 = 8"), "CONFIRMED", 2, 1, [(1, FRACTION)]),
    (L("3 + 5 = 8", "3 + 5 = 9 1/2"), "CONFIRMED", 2, 1, [(2, FRACTION)]),
    (L("1 1/2 + 2 = 3.5", "3 + 5 = 8"), "CONFIRMED", 2, 1, [(1, MIXED)]),
    (L("sqrt(4)*3 + 1 = 4", "3 + 5 = 8"), "CONFIRMED", 2, 1, [(1, JOINED)]),
    (L("3 + 5 = 8 - 2", "4 + 4 = 8"), "CONFIRMED", 2, 1, [(1, CARRIED)]),
    (L("3 + 5 = 8,5 or so", "4 + 4 = 8"), "CONFIRMED", 2, 1, [(1, PROSE)]),
    (L("3 + 5 = 8", "10 -", "4 + 4 = 8"), "CONFIRMED", 2, 1, [(3, JOINED)]),      # one expression on two lines
    (L("6 + 6 = 12", "- 3 + 5 = 8"), "NOT_APPLICABLE", 2, 0, [(1, CARRIED), (2, JOINED)]),
    (L("3 + 5 = 9", "", "6 + 6 = 12", "- 3 + 5 = 8"), "MISMATCH", 3, 1, [(3, CARRIED), (4, JOINED)]),
    # a line read in part: a step was read from it, and something else on it was left alone
    ("6 + 6 = 13 - 5 = 8", "CONFIRMED", 1, 0, [(1, CARRIED, "part")]),
    ("5 + 3 = <<5+3=8>>8, and 100 * 20 = 50%", "CONFIRMED", 1, 0, [(1, PERCENT, "part")]),
    (L("3 + 5 = 8 and 3 + 4 = 7/2", "4 + 4 = 8"), "CONFIRMED", 2, 1, [(1, FRACTION, "part")]),
    # algebra: the segment is left alone whole
    # "x =" is not the annotation's left side: its line is read in part (it was graded until 2026-12-05)
    (L("2x + 3 = 11", "so x = <<(11-3)/2=4>>4"), "CONFIRMED", 2, 0, [(1, ALGEBRA), (2, ALGEBRA, "part")]),
    (L("x = 5", "3 + 5 = 8"), "NOT_APPLICABLE", 2, 0, [(1, ALGEBRA), (2, ALGEBRA)]),
    (L("3 + 5 = <<3+5=8>>8", "2x = 16"), "CONFIRMED", 2, 1, [(2, ALGEBRA)]),
    ("2x + 3 = 11, so x = <<(11-3)/2=4>>4", "CONFIRMED", 1, 0, [(1, ALGEBRA, "part")]),
    ("2x = <<8*2=16>>16", "CONFIRMED", 1, 0, [(1, ALGEBRA, "part")]),      # "2x" is not what the annotation computes
    ("2 * 8 = <<8*2=16>>16", "CONFIRMED", 1, 1, []),                 # of one value with it: the annotation's own sign
    ("= 2x + 1", "NOT_APPLICABLE", 1, 0, [(1, ALGEBRA)]),            # the sign that opens the segment is inside it
    (L("3 + 5 = <<3+5=8>>8", "2x ="), "CONFIRMED", 2, 1, [(2, ALGEBRA)]),         # the text's last sign is no annotation's
    # an equation after an annotation stands where it is written
    (L("5 + 3 = <<5+3=8>>8", "", "100 * 20 = 50%", "4 + 4 = 8"), "CONFIRMED", 3, 2, [(3, PERCENT)]),
    (L("5 + 3 = <<5+3=8>>8", "3 - 5 = -2", "4 + 4 = 8"), "CONFIRMED", 3, 2, [(2, NOTHING)]),
    # nothing to count
    ("no arithmetic here", "NOT_APPLICABLE", 0, 0, []),
]


@pytest.mark.parametrize("text,status,found,graded,unread", TEXTS)
def test_the_lines_of_a_text_are_counted(text, status, found, graded, unread):
    got, _detail, coverage = read(text)
    assert got == status
    assert coverage["unit"] == "line"
    assert (coverage["found"], coverage["graded"], coverage["unread"]) == (found, graded, len(unread))
    assert left(coverage) == unread
    assert coverage["complete"] is (graded > 0 and not unread)


def test_the_detail_says_the_count_in_words():
    """The detail is what a seal keeps. Where every line was graded it is what it was."""
    assert read(L("3 + 5 = 8", "4 + 4 = 8"))[1] == "all 2 steps verified"
    assert read(GSM)[1] == "all 2 steps verified; final answer 26"
    assert read(L("3 + 5 = 8", "3 - 5 = -2"))[1] == (
        "all 1 steps verified; 1 of 2 lines with an equals sign was not graded in full (line 2)")
    assert read(L("3 + 5 = 8", "3 - 5 = -2", "10 -", "4 + 4 = 8", "", "6 * 2 = 12, so 12 / 4 = 3"))[1] == (
        "all 3 steps verified; 2 of 4 lines with an equals sign were not graded in full (lines 2, 4)")
    assert read(L("3 + 5 = 8", "4 + 4 = 9", "50% of 10 = 5"))[1] == (
        "step 2: 4 + 4 != 9; 1 of 3 lines with an equals sign was not graded in full (line 3)")
    assert read(GSM + "\n3 - 5 = -2")[1] == (
        "all 2 steps verified; final answer 26; 1 of 3 lines with an equals sign was not graded in full (line 4)")
    # a reply with nothing graded keeps its own sentence, and counts in its data
    status, detail, coverage = read(L("x = 5", "3 + 5 = 8"))
    assert status == "NOT_APPLICABLE" and detail.startswith("reads as an equation to SOLVE") and "graded" not in detail
    assert coverage["unread"] == 2


def test_a_long_list_is_counted_whole_and_shown_in_part():
    text = L("3 + 5 = 8", *[f"{n} - {n + 1} = -1" for n in range(1, 31)])
    status, detail, coverage = read(text)
    assert status == "CONFIRMED"
    assert (coverage["found"], coverage["graded"], coverage["unread"]) == (31, 1, 30)
    assert [e["line"] for e in coverage["unread_at"]] == list(range(2, 2 + M._COVERAGE_SHOWN)) and M._COVERAGE_SHOWN == 20
    assert detail == ("all 1 steps verified; 30 of 31 lines with an equals sign were not graded in full "
                      "(lines 2, 3, 4, 5, 6, ...)")
    five = read(L("3 + 5 = 8", *[f"{n} - {n + 1} = -1" for n in range(1, 6)]))[1]
    assert five.endswith("(lines 2, 3, 4, 5, 6)")


def test_a_false_chain_keeps_its_failures_and_its_count_within_the_bound():
    """A detail is cut at 300 characters. The count is not what is cut."""
    text = L(*[f"{n} + 1 = {n + 3}" for n in range(1, 41)], "3 - 5 = -2")
    status, detail, coverage = read(text)
    assert status == "MISMATCH" and len(detail) == 300
    assert detail.startswith("step 1: 1 + 1 != 4; step 2: 2 + 1 != 5")
    assert detail.endswith("; 1 of 41 lines with an equals sign was not graded in full (line 41)")
    assert coverage["graded"] == 40


def test_a_confirmed_chain_keeps_its_count_within_the_bound_too():
    """A tool's reply and a seal keep 300 characters of a detail. A long final answer does not push the count out
    of them. Where nothing was left the detail is as long as it was."""
    answer = "8." + "0" * 400
    text = L("3 + 5 = 8", "3 - 5 = -2")
    one_left = M.verify_calc_chain({"solution_text": text, "claimed_answer": answer})
    assert one_left.status == "CONFIRMED" and len(one_left.detail) == 300
    assert one_left.detail.startswith("all 1 steps verified; final answer 8.000")
    assert one_left.detail.endswith("0; 1 of 2 lines with an equals sign was not graded in full (line 2)")
    whole = M.verify_calc_chain({"solution_text": "3 + 5 = 8", "claimed_answer": answer})
    assert whole.status == "CONFIRMED" and whole.detail == "all 1 steps verified; final answer " + answer
    steps = M.verify_calc_chain({"calc_steps": ["3+5=8", "no"], "claimed_answer": answer})
    assert len(steps.detail) == 300 and steps.detail.endswith("0; 1 of 2 steps given was not graded (step 2)")
    spec = {"mode": "calc_chain", "params": {"solution_text": text, "claimed_answer": answer}}
    entry = verify_derivation([{"id": "s1", "domain": "mathematics", "spec": spec}])["trail"][0]
    assert entry["detail"] == one_left.detail and entry["coverage"]["unread"] == 1


def test_the_count_changes_no_verdict_and_no_step():
    for text, status, _found, _graded, _unread in TEXTS:
        r = M.verify_calc_chain({"solution_text": text})
        data = dict(r.data or {})
        coverage = data.pop("coverage")
        assert r.status == status
        if status == "NOT_APPLICABLE":
            assert set(data) == {"need", "framing_question", "example", "route"}      # the question it asked, as it was
        else:
            assert set(data) - {"framing_question", "need"} == {"steps", "final_answer", "step_rel_tol", "chain"}
            assert data["steps"] == len(data["chain"]) > 0
        assert coverage["found"] == coverage["graded"] + coverage["unread"]


# ---------------------------------------------------------------- the equals signs that are counted
@pytest.mark.parametrize("line,counted", [
    ("3 + 5 = 8", True), ("a = b", True), ("<<3+5=8>>", True), ("x := 5", True), ("3 + 5 =", True), ("= 8", True),
    ("5 >= 3", False), ("1 <= 2", False), ("4 != 5", False), ("2 == 2", False), ("a => b", False), ("no sign", False),
    ("a === b", False), ("3 + 5 = 8 >= 7", True),
])
def test_which_equals_sign_makes_a_line_count(line, counted):
    assert bool(M._COVERAGE_EQUALS.search(line)) is counted
    assert read(line)[2]["found"] == (1 if counted else 0)


def test_the_parts_of_the_count():
    text = L("one = 1", "", "two", "three = 3 = 3", "four = 4")        # line starts at 0, 8, 9, 13, 27
    assert [text[i:i + 3] for i in (0, 9, 13, 27)] == ["one", "two", "thr", "fou"]
    cover = lambda spans=(), alone=(), algebra=(), own=(): M._text_coverage(  # noqa: E731
        text, list(spans), list(alone), list(algebra), set(own))
    assert left(cover()) == [(1, NOTHING), (4, NOTHING), (5, NOTHING)] and cover()["found"] == 3
    assert left(cover(spans=[(0, 7)])) == [(4, NOTHING), (5, NOTHING)]
    assert left(cover(spans=[(0, 7), (13, 26), (27, 35)])) == [] and cover(spans=[(0, 7), (13, 26), (27, 35)])["complete"]
    # a span is counted on every line it touches, and on no other
    assert left(cover(spans=[(0, 26)])) == [(5, NOTHING)]
    assert left(cover(spans=[(0, 13)])) == [(4, NOTHING), (5, NOTHING)]
    assert left(cover(spans=[(0, 14)])) == [(4, NAME, "part"), (5, NOTHING)]      # touched: read from, and not in full
    assert left(cover(spans=[(26, 35)])) == [(1, NOTHING), (4, NAME, "part")]
    # left alone outranks graded, the first reason on a line is the one given, and one span may lie on two lines
    assert left(cover(spans=[(13, 20)], alone=[(21, 26, CARRIED), (13, 16, JOINED)])) == [(1, NOTHING), (4, CARRIED, "part"), (5, NOTHING)]
    assert left(cover(alone=[(13, 28, MIXED)])) == [(1, NOTHING), (4, MIXED), (5, MIXED)]
    # algebra: a line with an equals sign inside a segment left alone whole
    assert left(cover(spans=[(27, 35)], algebra=[(0, 26)])) == [(1, ALGEBRA), (4, ALGEBRA)]
    assert left(cover(spans=[(0, 7)], algebra=[(13, 26), (27, 35)])) == [(4, ALGEBRA), (5, ALGEBRA)]
    assert left(cover(spans=[(13, 35)], algebra=[(0, 4)])) == [(1, NOTHING)]     # the segment ends before the sign
    assert left(cover(spans=[(13, 35)], algebra=[(4, 7)])) == [(1, ALGEBRA)]     # the sign opens the segment
    assert left(cover(spans=[(0, 7), (27, 35)], algebra=[(20, 26)])) == [(4, ALGEBRA)]   # its second sign is inside
    assert left(cover(spans=[(0, 7), (13, 26), (27, 35)], algebra=[(20, 23)])) == []      # neither sign is inside
    # a sign that is an annotation's own is no algebra and needs no span: "one =" and then an annotation at 6
    assert left(cover(spans=[(6, 7), (13, 35)], algebra=[(0, 6)], own=[4])) == []
    assert left(cover(spans=[(6, 7), (13, 35)], algebra=[(0, 6)])) == [(1, ALGEBRA, "part")]     # not its own: algebra
    assert left(cover(spans=[(13, 35)], algebra=[(0, 6)], own=[4])) == [(1, NOTHING)]            # and nothing read there
    # of two signs in a segment only the one named is the annotation's: "three = 3 =" and then one at 24
    assert left(cover(spans=[(0, 7), (24, 26), (27, 35)], algebra=[(13, 24)], own=[23])) == [(4, ALGEBRA, "part")]
    assert left(cover(spans=[(0, 7), (24, 26), (27, 35)], algebra=[(21, 24)], own=[23])) == [(4, NAME, "part")]
    # every sign on a line a step was read from is part of something read, or the line is read in part (2026-12-05)
    assert left(cover(spans=[(0, 7), (13, 22), (27, 35)])) == [(4, OUTSIDE, "part")]       # "three = 3" read, "= 3" not
    assert left(cover(spans=[(0, 7), (21, 26), (27, 35)])) == [(4, NAME, "part")]          # "= 3" read, "three =" not
    assert left(cover(spans=[(0, 7), (21, 26), (27, 35)], own=[19])) == []                 # unless that sign is one's own
    assert left(cover(spans=[(0, 7), (13, 20), (19, 26), (27, 35)])) == []                 # two spans that meet
    assert left(cover(spans=[(2, 3), (13, 26), (27, 35)])) == [(1, NAME, "part")]          # a span that ends before the sign
    assert left(cover(spans=[(5, 7), (13, 26), (27, 35)])) == [(1, NAME, "part")]          # and one that starts after it


# ---------------------------------------------------------------- steps given outright
STEPS = [
    # (calc_steps, status, given, graded, the steps left)
    (["16-3=13", "13*2=26"], "CONFIRMED", 2, 2, []),
    (("16-3=13", "13*2=26"), "CONFIRMED", 2, 2, []),
    ([{"lhs": "16-3", "rhs": "13"}, {"expr": "13*2", "result": "26"}], "CONFIRMED", 2, 2, []),
    (["16-3=13", "then double it", "13*2=26"], "CONFIRMED", 3, 2, [(2, M._WHY_NO_EQUALS)]),      # was dropped in silence
    (["16-3=14", "then double it"], "MISMATCH", 2, 1, [(2, M._WHY_NO_EQUALS)]),
    (["16-3=13", {"rhs": "26"}, 7, None, ["13*2=26"]], "CONFIRMED", 5, 1,
     [(2, M._WHY_NO_SIDE), (3, M._WHY_NOT_A_STEP), (4, M._WHY_NOT_A_STEP), (5, M._WHY_NOT_A_STEP)]),
    (["nothing"], "NOT_APPLICABLE", 1, 0, [(1, M._WHY_NO_EQUALS)]),
]


@pytest.mark.parametrize("steps,status,given,graded,unread", STEPS)
def test_the_steps_given_are_counted(steps, status, given, graded, unread):
    r = M.verify_calc_chain({"calc_steps": steps})
    coverage = r.data["coverage"]
    assert r.status == status and coverage["unit"] == "step"
    assert (coverage["found"], coverage["graded"], coverage["unread"]) == (given, graded, len(unread))
    assert [(e["step"], e["why"]) for e in coverage["unread_at"]] == unread
    assert coverage["complete"] is (graded > 0 and not unread)


def test_the_detail_counts_the_steps_given():
    assert M.verify_calc_chain({"calc_steps": ["16-3=13", "13*2=26"]}).detail == "all 2 steps verified"
    assert M.verify_calc_chain({"calc_steps": ["16-3=13", "then double it", "13*2=26"]}).detail == (
        "all 2 steps verified; 1 of 3 steps given was not graded (step 2)")
    assert M.verify_calc_chain({"calc_steps": ["16-3=13", "a", "b"], "claimed_answer": 13}).detail == (
        "all 1 steps verified; final answer 13; 2 of 3 steps given were not graded (steps 2, 3)")
    assert M.verify_calc_chain({"calc_steps": ["16-3=14", "a"]}).detail == (
        "step 1: 16-3 != 14; 1 of 2 steps given was not graded (step 2)")


def test_nothing_given_counts_nothing():
    r = M.verify_calc_chain({})
    assert r.status == "NOT_APPLICABLE" and "coverage" not in (r.data or {})


# ---------------------------------------------------------------- through a tool's reply, and into the seal
def _step(text):
    return {"id": "s1", "domain": "mathematics", "spec": {"mode": "calc_chain", "params": {"solution_text": text}}}


@pytest.mark.parametrize("text,status,found,graded,unread", TEXTS)
def test_the_trail_carries_the_count_and_the_seal_carries_the_words(text, status, found, graded, unread):
    own = M.verify_calc_chain({"solution_text": text})
    out = verify_derivation([_step(text)])
    entry = out["trail"][0]
    assert entry["status"] == status and entry["detail"] == own.detail
    assert entry["coverage"] == own.data["coverage"]
    record = receipts.record_from_derivation(out)
    sealed = record.verifier_results[0]
    assert sealed.detail == own.detail
    assert "coverage" not in sealed.data and set(sealed.data) <= {
        "claim", "domain", "uses", "link_ok", "spec_hash", "shared_law", "certificate", "refutations"}


def test_a_step_of_another_kind_carries_no_count():
    out = verify_derivation([{"id": "s1", "domain": "mathematics",
                              "spec": {"mode": "equality", "params": {"expr_a": "3 + 5", "expr_b": "8"}}}])
    assert out["trail"][0]["status"] == "CONFIRMED" and "coverage" not in out["trail"][0]


# ---------------------------------------------------------------- against texts whose lines are known
def _exact(text: str) -> Fraction:
    def walk(node):
        if isinstance(node, ast.Constant):
            return Fraction(str(node.value))
        a, b = walk(node.left), walk(node.right)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        return a * b
    return walk(ast.parse(text, mode="eval").body)


def _equation(rng: random.Random):
    """(an equation this reader grades, whether it is true)."""
    while True:
        terms = [str(rng.randint(1, 30)) for _ in range(rng.randint(2, 4))]
        ops = [rng.choice(["+", "-", "*"]) for _ in terms[1:]]
        text = terms[0]
        for i, (op, term) in enumerate(zip(ops, terms[1:])):
            text = f"({text} {op} {term})" if i == 0 and len(terms) > 2 and rng.random() < 0.3 else f"{text} {op} {term}"
        value = _exact(text)
        if value < 0:
            continue
        true = rng.random() < 0.7
        return f"{text} = {value if true else value + rng.choice([1, 2, 5])}", true


def _left_alone(rng: random.Random):
    """(a line with an equals sign that this reader does not grade, why)."""
    a, b = rng.randint(1, 30), rng.randint(31, 60)
    return rng.choice([
        (f"{a} - {b} = -{b - a}", NOTHING),                     # a negative result
        (f"Total = {a}", NOTHING),                              # a label and a number
        (f"{a} times {b} = {a * b}", NOTHING),                  # a word for an operator
        (f"{a} * {b} = {a * b}%", PERCENT),
        (f"{a} + {b} = {2 * (a + b) + 1}/2", FRACTION),
        (f"1 1/2 + {a} = {a + 1}.5", MIXED),
        (f"sqrt(4)*{a} + {b} = {2 * a + b}", JOINED),
        (f"{a} + {b} = {a + b + 4} - 4", CARRIED),
    ])


def solution(rng: random.Random):
    """(text, the truth of each graded line, the lines left alone as (line, why), lines with an equals sign)."""
    layout = rng.choice(["plain", "plain", "bullets", "numbered", "sentences", "spaced", "header"])
    mark = rng.choice(["-", "*", "+"])
    count = rng.randint(2, 6)
    readable = [rng.random() < 0.65 for _ in range(count)]
    readable[rng.randrange(count)] = True
    lines, truth, alone = [], [], []
    gap, first = (2 if layout == "spaced" else 1), (2 if layout == "header" else 1)
    for i, yes in enumerate(readable):
        opens = {"bullets": f"{mark} ", "numbered": f"{i + 1}. ", "sentences": rng.choice(["So ", "Then ", "Next, "])}.get(layout, "")
        if yes:
            eq, true = _equation(rng)
            truth.append(true)
            lines.append(opens + eq + rng.choice(["", "", ".", ",", ";", " apples", " in all"]))
        else:
            eq, why = _left_alone(rng)
            alone.append((first + gap * i, why))
            lines.append(opens + eq)
    text = ("\n" * gap).join(lines)
    return ("Working:\n" + text if layout == "header" else text), truth, alone, count


def test_the_count_is_right_on_texts_whose_lines_are_known():
    """400 generated solutions of two to six lines in six layouts. Each line is an equation this reader grades,
    true or false, or a line of one of eight kinds it does not. The verdict is that of the graded lines alone,
    and the lines listed are the others, each with its reason, and no other line."""
    rng = random.Random(20261208)
    incomplete = confirmed_over_a_line = 0
    for _ in range(400):
        text, truth, alone, count = solution(rng)
        status, detail, coverage = read(text)
        assert status == ("CONFIRMED" if all(truth) else "MISMATCH"), text
        assert (coverage["found"], coverage["graded"], coverage["unread"]) == (count, len(truth), len(alone)), text
        assert left(coverage) == alone, text
        assert coverage["complete"] is (not alone), text
        if alone:
            n = len(alone)
            said = (f"; {n} of {count} lines with an equals sign {'was' if n == 1 else 'were'} not graded in full "
                    f"(line{'' if n == 1 else 's'} {', '.join(str(line) for line, _why in alone[:5])})")
            assert detail.endswith(said), text
        else:
            assert "not graded" not in detail, text
        incomplete += bool(alone)
        confirmed_over_a_line += bool(alone) and all(truth)
    assert incomplete > 200 and confirmed_over_a_line > 60


def test_counting_many_lines_costs_little():
    """Measured 2026-12-05: 0.01 s to count 8,000 lines, three in four of them left alone. Reading 4,000 plain
    lines takes the whole reader 0.56 s, as it did before it counted (0.54 s)."""
    lines = []
    for i in range(2000):
        lines += [f"- {i} + 1 = {i + 1}", f"x{i} = {i}", f"{i} - {i + 1} = -1", f"<<{i}*2={2 * i}>> and a = b",
                  f"<<{i}*2={2 * i}>>= {2 * i}", f"<<{i}*2={2 * i}>>{2 * i}"]
    text = "\n".join(lines)
    spans = [(m.start(), m.end()) for m in M._CALC_ANNOTATION.finditer(text)]
    alone = [(m.start(), m.end(), NOTHING) for m in M._re.finditer(r"- \d+ = -1", text)]
    algebra = [(m.start(), m.end()) for m in M._re.finditer(r"x\d+ = \d+", text)]
    started = time.perf_counter()
    coverage = M._text_coverage(text, spans, alone, algebra, set(), spans)
    assert time.perf_counter() - started < 5.0
    # of each six lines one is graded: the fourth and the fifth hold a sign nobody read, and the fifth's stands
    # just after an annotation's closing marks, which are no comparison
    assert (coverage["found"], coverage["unread"]) == (12000, 10000)
    assert M._text_coverage(text, spans, alone, algebra)["unread"] == 8000       # unmasked, ">>=" reads as ">="
