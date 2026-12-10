"""What stands beside a step a worked chain graded (2026-12-05).

A chain that left a line reads PARTIAL and not HOLDS. Four things still read HOLDS over something nobody checked,
and each of them hid a false statement, or called a true one false:

  steps that are no list   calc_steps as a dict was read by its keys and what it held was dropped without a count
                           (HOLDS); as a text it was read letter by letter and a true step was called false
                           (BROKEN); as a number it raised (SYSTEM_ERROR). Now each is refused, and a solution
                           text given beside a list of steps is said to be unread.
  an equals sign unread    a line was graded where a step was read from it, whatever else it said: "12 = 3 + 5 = 8"
                           and "3 + 5 = 8 = 9" were graded in full. Now every equals sign on a counted line is
                           part of something read, or the line was read in part. A name before the arithmetic
                           ("Total = 3 + 5 = 8") is such a sign, with its own reason.
  beside an annotation     "4 + 5 = <<3+5=8>>8" and "3 + 5 = <<3+5=8>>9" were graded in full: the annotation holds,
                           and what is written says something else. Now what is written before an annotation is
                           its left side (the same text, or plain arithmetic of the same value) and the number
                           written onto it is its result, or the line was read in part. Nothing more is graded.
  an operator in a word    "3 times 4 + 5 = 17" was read as "4 + 5 = 17" and called false, "3 times 4 + 5 = 9" was
                           confirmed, and "4 + 5 = 9 times 2" too. Now a word this reader knows to be arithmetic
                           joins as a sign does, and the line is left alone. The list of words is closed.
"""
from __future__ import annotations

import random

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import mathematics as M

NAME, OUTSIDE, BESIDE = M._WHY_NAME, M._WHY_OUTSIDE, M._WHY_BESIDE
JOINED, CARRIED, NOTHING, ALGEBRA = M._WHY_JOINED, M._WHY_CARRIED, M._WHY_NOTHING, M._WHY_ALGEBRA
REFUSED = "calc_steps is not a list of steps"


def L(*lines: str) -> str:
    return "\n".join(lines)


def read(text: str):
    r = M.verify_calc_chain({"solution_text": text})
    return r.status, (r.data or {}).get("coverage")


def left(coverage):
    """The lines a reply lists as not graded in full: (line, why), or (line, why, "part") where a step was read."""
    return [(e["line"], e["why"]) + (("part",) if e.get("in_part") else ()) for e in coverage["unread_at"]]


def over(params):
    """The reply to one worked-chain step."""
    return verify_derivation([{"id": "s1", "domain": "mathematics", "spec": {"mode": "calc_chain", "params": params}}])


def check(text, status, found, graded, unread):
    got, coverage = read(text)
    assert got == status
    assert (coverage["found"], coverage["graded"], coverage["unread"]) == (found, graded, len(unread))
    assert left(coverage) == unread
    assert coverage["complete"] is (graded > 0 and not unread)
    wanted = {"MISMATCH": "BROKEN", "NOT_APPLICABLE": "INCOMPLETE"}.get(status, "PARTIAL" if unread else "HOLDS")
    reply = over({"solution_text": text})
    assert reply["verdict"] == wanted
    assert reply["partial_at"] == ("s1" if status == "CONFIRMED" and unread else None)
    assert wanted == "HOLDS" or reply.get("trust") is None       # what a HOLDS earns is said of no other verdict


# ---------------------------------------------------------------- steps that are no list
NOT_LISTS = [
    {"3+5=8": 1, "junk": 2},        # read by its keys, "junk" dropped without a count: HOLDS
    {"3+5=8": 1},
    {"3+5=9": 1},                   # a false key was caught, and is now refused with the rest: a dict is no list
    {"lhs": "3+5", "rhs": "8"},     # one step, and not in a list
    "3+5=8",                        # read letter by letter: "step 1: unparseable (=)", BROKEN on a true step
    "3+5=9",
    5, 2.5, True,                   # raised TypeError: SYSTEM_ERROR
    {"3+5=8"}, frozenset(["3+5=8"]),
]


@pytest.mark.parametrize("steps", NOT_LISTS, ids=repr)
def test_steps_that_are_no_list_are_refused(steps):
    r = M.verify_calc_chain({"calc_steps": steps})
    assert r.status == "NOT_APPLICABLE" and r.detail.startswith(REFUSED)
    assert set(r.data) == {"need", "framing_question", "example", "route"}      # a question, and no count
    reply = over({"calc_steps": steps}) if not isinstance(steps, (set, frozenset)) else None
    if reply is not None:
        assert reply["verdict"] == "INCOMPLETE" and reply["partial_at"] is None and reply.get("trust") is None
        assert reply["trail"][0]["detail"].startswith(REFUSED)


def test_a_refusal_does_not_read_the_text_beside_it_either():
    r = M.verify_calc_chain({"calc_steps": {"3+5=8": 1}, "solution_text": "3 + 5 = 8"})
    assert r.status == "NOT_APPLICABLE" and r.detail.startswith(REFUSED)


def test_what_the_refusal_asks_for_is_accepted():
    asked = M.verify_calc_chain({"calc_steps": "3+5=8"}).data
    assert M.verify_calc_chain(asked["example"]).status == "CONFIRMED"
    assert "list" in asked["need"] and "solution_text" in asked["need"] and "list" in asked["framing_question"]


@pytest.mark.parametrize("steps", [["3+5=8", "4+4=8"], ("3+5=8", "4+4=8"), [{"lhs": "3+5", "rhs": "8"}]], ids=repr)
def test_a_list_and_a_tuple_are_graded_as_they_were(steps):
    r = M.verify_calc_chain({"calc_steps": steps})
    assert r.status == "CONFIRMED" and r.data["coverage"]["complete"] and "not_read" not in r.data["coverage"]
    assert over({"calc_steps": list(steps)})["verdict"] == "HOLDS"


@pytest.mark.parametrize("nothing", [{}, "", 0, None, False, [], ()], ids=repr)
def test_steps_that_are_nothing_are_nothing_given(nothing):
    """Nothing was given as steps: a text beside it is read, as it was, and with none there is nothing to grade."""
    assert M.verify_calc_chain({"calc_steps": nothing, "solution_text": "3 + 5 = 8"}).status == "CONFIRMED"
    assert M.verify_calc_chain({"calc_steps": nothing, "solution_text": "3 + 5 = 9"}).status == "MISMATCH"
    r = M.verify_calc_chain({"calc_steps": nothing})
    assert r.status == "NOT_APPLICABLE" and r.detail == "no worked solution provided to grade"


# ---------------------------------------------------------------- a text given beside the steps
def test_a_text_given_beside_the_steps_is_said_to_be_unread():
    """The steps are what is graded. The text was ignored without a word: a false text beside a true step read
    HOLDS with a complete count."""
    r = M.verify_calc_chain({"calc_steps": ["3+5=8"], "solution_text": "4 + 4 = 9"})
    assert r.status == "CONFIRMED"
    assert r.detail == "all 1 steps verified; the solution text given beside the steps was not read"
    assert r.data["coverage"] == {"complete": False, "unit": "step", "found": 1, "graded": 1, "unread": 0,
                                  "unread_at": [], "not_read": ["solution_text"]}
    reply = over({"calc_steps": ["3+5=8"], "solution_text": "4 + 4 = 9"})
    assert reply["verdict"] == "PARTIAL" and reply["partial_at"] == "s1" and reply.get("trust") is None
    assert "a check did not grade all it was given" in reply["read"]
    assert reply["trail"][0]["coverage"]["not_read"] == ["solution_text"]


def test_a_step_left_and_a_text_left_are_both_said():
    r = M.verify_calc_chain({"calc_steps": ["3+5=8", "junk"], "solution_text": "4 + 4 = 9"})
    assert r.detail == ("all 1 steps verified; 1 of 2 steps given was not graded (step 2); "
                        "the solution text given beside the steps was not read")
    assert (r.data["coverage"]["unread"], r.data["coverage"]["not_read"]) == (1, ["solution_text"])
    false = M.verify_calc_chain({"calc_steps": ["3+5=9"], "solution_text": "4 + 4 = 8"})
    assert false.status == "MISMATCH"
    assert false.detail == "step 1: 3+5 != 9; the solution text given beside the steps was not read"
    none = M.verify_calc_chain({"calc_steps": ["junk"], "solution_text": "4 + 4 = 8"})
    assert none.status == "NOT_APPLICABLE" and none.data["coverage"]["not_read"] == ["solution_text"]
    assert none.data["coverage"]["complete"] is False


def test_the_words_about_the_text_stay_within_what_a_seal_keeps():
    answer = "8." + "0" * 400
    r = M.verify_calc_chain({"calc_steps": ["3+5=8"], "solution_text": "4 + 4 = 9", "claimed_answer": answer})
    assert r.status == "CONFIRMED" and len(r.detail) == 300
    assert r.detail.endswith("0; the solution text given beside the steps was not read")


@pytest.mark.parametrize("beside", ["", "  \n\t", None, 7, ["4 + 4 = 9"], {"text": "4 + 4 = 9"}], ids=repr)
def test_a_blank_or_something_that_is_no_text_is_not_a_text_given(beside):
    r = M.verify_calc_chain({"calc_steps": ["3+5=8"], "solution_text": beside})
    assert r.status == "CONFIRMED" and r.detail == "all 1 steps verified"
    assert r.data["coverage"]["complete"] is True and "not_read" not in r.data["coverage"]


# ---------------------------------------------------------------- an equals sign nobody read
SIGNS = [
    # (text, status, lines with an equals sign, graded in full, the lines left)
    ("Total = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, NAME, "part")]),
    ("Total = 3 + 5 = 9", "MISMATCH", 1, 0, [(1, NAME, "part")]),
    ("Total cost = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, NAME, "part")]),
    ("- Total = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, NAME, "part")]),
    ("**Total** = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, NAME, "part")]),
    (L("3 + 5 = 8", "Total = 2 + 2 = 4"), "CONFIRMED", 2, 1, [(2, NAME, "part")]),
    (L("Apples = 3 + 5 = 8", "Pears = 8 - 2 = 6"), "CONFIRMED", 2, 0, [(1, NAME, "part"), (2, NAME, "part")]),
    ("Sum = 3 + 5 = 8, product = 3 x 5 = 15", "CONFIRMED", 1, 0, [(1, NAME, "part")]),    # the first sign unread names it
    ("Total = 3 + 5 = 8, and 2 = 3", "CONFIRMED", 1, 0, [(1, NAME, "part")]),       # one reason a line, the first found
    ("Day 2 = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),               # a number before the sign: no name alone
    # no name alone: a number stands before the sign too, or the sign is not the line's first
    ("12 = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),           # false, and it was graded in full
    ("Total (2 days) = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),
    ("f(2) = 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),
    ("3 + 5 = 8 = 9", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),            # false
    ("3 + 5 = 8 = 2 x 5", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),        # false
    ("3 + 5 = 8 = 2 x 4", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),        # true, and not read either
    ("3 + 5 = 8 = Total", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),
    ("3 + 5 = 8, so the answer = 8", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),
    ("3 + 5 = 8, and 2 = 3", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),             # false: no step is "2 = 3"
    ("3 + 5 = 8=9", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),              # the sign written onto the result
    ("= 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),              # nothing before the sign is no name
    ("3 + 5 = ? Then 3 + 5 = 8", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),
    (L("3 + 5 = 8", "4 + 4 = 8 = 9", "6 + 1 = 7"), "CONFIRMED", 3, 2, [(2, OUTSIDE, "part")]),
    # every sign read: graded in full, as it was
    ("Total: 3 + 5 = 8", "CONFIRMED", 1, 1, []),
    ("The total is 3 + 5 = 8", "CONFIRMED", 1, 1, []),
    ("3 + 5 = 8 and 4 + 4 = 8", "CONFIRMED", 1, 1, []),
    ("3 + 5 = 8, so 8 x 2 = 16", "CONFIRMED", 1, 1, []),
    ("3 + 5 = 8 >= 7", "CONFIRMED", 1, 1, []),                               # a comparison is no equals sign
    (L("3 + 5", "= 8"), "CONFIRMED", 1, 1, []),
    # a line nothing was read from keeps the reason it had: the rule is about lines a step was read from
    (L("Total = 12", "3 + 5 = 8"), "CONFIRMED", 2, 1, [(1, NOTHING)]),
    (L("8 = 3 + 5", "3 + 5 = 8"), "CONFIRMED", 2, 1, [(1, NOTHING)]),
    # and a line something was left alone on keeps that reason
    ("Total = 6 + 6 = 13 - 5 = 8", "CONFIRMED", 1, 0, [(1, CARRIED, "part")]),
]


@pytest.mark.parametrize("text,status,found,graded,unread", SIGNS)
def test_every_equals_sign_on_a_counted_line_is_read_or_the_line_is_read_in_part(text, status, found, graded, unread):
    check(text, status, found, graded, unread)


def test_a_sign_unread_changes_no_step_and_no_status():
    """The count is all that moves: the steps graded, their order and the status are what they were."""
    for text, status, _found, _graded, _unread in SIGNS:
        r = M.verify_calc_chain({"solution_text": text})
        assert r.status == status and r.data["steps"] == len(r.data["chain"]) > 0
    r = M.verify_calc_chain({"solution_text": "Sum = 3 + 5 = 8, product = 3 x 5 = 15"})
    assert r.data["chain"] == ["3 + 5=8", "3*5=15"]
    assert r.detail == "all 2 steps verified; 1 of 1 lines with an equals sign was not graded in full (line 1)"


def test_what_was_read_is_one_stretch_however_its_pieces_lie():
    """A piece read inside another, or handed over out of order, shortens nothing: a sign inside either is read."""
    text = "3 + 5 = 8 = 8"
    for spans in ([(0, 13), (2, 5)], [(2, 5), (0, 13)], [(0, 7), (7, 13)], [(6, 13), (0, 7)]):
        count = M._text_coverage(text, spans, [], [])
        assert (count["complete"], count["graded"], count["unread_at"]) == (True, 1, []), spans
    assert left(M._text_coverage(text, [(0, 9)], [], [])) == [(1, OUTSIDE, "part")]
    assert left(M._text_coverage(text, [(0, 5), (11, 13)], [], [])) == [(1, OUTSIDE, "part")]


def test_the_reasons_are_sentences_of_their_own():
    reasons = [NAME, OUTSIDE, BESIDE, JOINED, CARRIED, NOTHING, ALGEBRA, M._WHY_PERCENT, M._WHY_FRACTION,
               M._WHY_MIXED, M._WHY_PROSE, M._WHY_NO_EQUALS, M._WHY_NO_SIDE, M._WHY_NOT_A_STEP]
    assert len(set(reasons)) == len(reasons) and all(r and r == r.strip() for r in reasons)


# ---------------------------------------------------------------- what is written beside an annotation
NOTES = [
    # written as the annotation says: graded in full, as it was
    ("3 + 5 = <<3+5=8>>8", "CONFIRMED", 1, 1, []),
    ("She has 3 + 5 = <<3+5=8>>8 apples.", "CONFIRMED", 1, 1, []),
    ("3+5=<<3+5=8>>8", "CONFIRMED", 1, 1, []),
    ("0.2 x 50 = $<<0.2*50=10>>10", "CONFIRMED", 1, 1, []),
    ("$100 - $80 = $<<100-80=20>>20", "CONFIRMED", 1, 1, []),
    ("1,000 + 5 = <<1000+5=1005>>1,005", "CONFIRMED", 1, 1, []),
    ("3 + 5 = <<3+5=8>>8.", "CONFIRMED", 1, 1, []),                          # the sentence's own point
    ("3 + 5 = <<3+5=8>>8, then", "CONFIRMED", 1, 1, []),
    ("3 + 5 = <<3+5=8>>8.0", "CONFIRMED", 1, 1, []),                         # one value
    ("10 / 4 = <<10/4=2.5>>2.50", "CONFIRMED", 1, 1, []),
    ("1 / 2 = <<1/2=0.5>>1/2", "CONFIRMED", 1, 1, []),
    ("3 - 5 = <<3-5=-2>>-2", "CONFIRMED", 1, 1, []),
    ("3 - 5 = <<3-5=-2>>−2", "CONFIRMED", 1, 1, []),
    ("3 + 5 = <<3+5=8>>$8", "CONFIRMED", 1, 1, []),
    ("3 - 11 = <<3-11=- 8>>-8", "CONFIRMED", 1, 1, []),                      # a blank inside the annotation's result
    ("(3 + 5) = <<3+5=8>>8", "CONFIRMED", 1, 1, []),                         # plain arithmetic of the same value
    ("5 + 3 = <<3+5=8>>8", "CONFIRMED", 1, 1, []),
    ("4 + 4 = <<3+5=8>>8", "CONFIRMED", 1, 1, []),                           # says 4 + 4 = 8, which holds where 3 + 5 = 8 does
    ("4 + 4 = <<3+5=9>>9", "MISMATCH", 1, 1, []),                            # and fails where it fails
    ("<<3+5=8>>8", "CONFIRMED", 1, 1, []),
    ("<<3+5=8>>", "CONFIRMED", 1, 1, []),
    ("The sum is <<3+5=8>>8", "CONFIRMED", 1, 1, []),
    ("3 + 5 = <<3+5=8>>8 + 1 = 9", "CONFIRMED", 1, 1, []),                   # the result opens the next equation
    ("3 + 5 = <<3+5=8>>8 + 1 = 10", "MISMATCH", 1, 1, []),
    # written otherwise: the annotation is graded, and the line is read in part
    ("4 + 5 = <<3+5=8>>8", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),        # says 4 + 5 = 8
    ("3 + 5 = <<3+5=8>>9", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),        # says 3 + 5 = 9
    ("3 + 5 = <<3+5=8>>8.5", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),
    ("3 + 5 = <<3+5=8>>80", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),
    ("3 - 5 = <<3-5=-2>>2", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),
    ("3 - 5 = <<3-5=-2>>-3", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),
    ("3 - 5 = <<3-5=-2>>−3", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),             # a typeset minus
    ("3 + 5 = <<3+5=8>>$9", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),              # a price written onto it
    ("3 + 5 = <<3+5=8>>9 + 1 = 10", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),      # says 3 + 5 = 9 + 1
    ("half of 16 = <<16/2=8>>8", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),         # "16" is what can be read there
    ("2 hours = <<2*60=120>>120 minutes", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),       # nothing readable ends at the sign
    ("3 times 3 + 5 = <<3+5=8>>8", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),       # the left side before it is a tail
    ("1 3 + 5 = <<3+5=8>>8", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),
    ("(1/2) 3 + 5 = <<3+5=8>>8", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),
    ("sqrt(4)*3 + 5 = <<3+5=8>>8", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),
    ("Total = <<3+5=8>>8", "CONFIRMED", 1, 0, [(1, NAME, "part")]),                 # nothing to read before the sign
    ("The total = <<3+5=8>>8 apples", "CONFIRMED", 1, 0, [(1, NAME, "part")]),
    ("3 + 5 = <<3+5=8>>8 = 9", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),
    ("3 + 5 = <<3+5=8>> = 9", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),
    ("3 + 5 = <<3+5=8>>= 9", "CONFIRMED", 1, 0, [(1, OUTSIDE, "part")]),            # ">>=" is no ">="
    ("3 + 5 = <<3+5=8>>= 2x", "CONFIRMED", 1, 0, [(1, ALGEBRA, "part")]),
    (L("3 + 5 = <<3+5=8>>8", "4 + 5 = <<4+4=8>>8", "#### 8"), "CONFIRMED", 2, 1, [(2, BESIDE, "part")]),
    # one reason a line: what was left alone is named before what is written beside, as it was named until now
    ("4 * 60 / 5 = 4 * 12 = <<4*60/5=48>>48", "CONFIRMED", 1, 0, [(1, CARRIED, "part")]),
    ("5 + 3 = <<5+3=8>>9, and 100 * 20 = 50%", "CONFIRMED", 1, 0, [(1, M._WHY_PERCENT, "part")]),
    # a segment left alone as algebra: the sign is still the annotation's own where the left side is written
    ("twice as many, 2x: 2 * 5 = <<2*5=10>>10", "CONFIRMED", 1, 1, []),
    ("twice as many, 2x: 2 * 6 = <<2*5=10>>10", "CONFIRMED", 1, 0, [(1, BESIDE, "part")]),
]


@pytest.mark.parametrize("text,status,found,graded,unread", NOTES)
def test_what_is_written_beside_an_annotation_is_what_it_says_or_the_line_is_read_in_part(text, status, found, graded, unread):
    check(text, status, found, graded, unread)


def test_an_annotation_is_graded_as_it_was_whatever_stands_beside_it():
    for text, _status, _found, _graded, _unread in NOTES:
        before = M._CALC_ANNOTATION.search(text)
        r = M.verify_calc_chain({"solution_text": text})
        said = f"{before.group(1)}={before.group(2)}".replace(" ", "")
        assert r.data["chain"][0].replace(" ", "") in (said, "4*60/5=48")
    assert M.verify_calc_chain({"solution_text": "4 + 5 = <<3+5=8>>8"}).data["chain"] == ["3+5=8"]


def test_a_number_a_blank_away_from_an_annotation_is_not_its_result():
    """Only the number written onto the annotation is compared: one a blank away may open something else."""
    check("3 + 5 = <<3+5=8>> 2 + 2 = 4", "CONFIRMED", 1, 1, [])
    check("3 + 5 = <<3+5=8>> 9 apples", "CONFIRMED", 1, 1, [])


@pytest.mark.parametrize("seg,at", [
    ("3 + 5 = ", 6), ("3 + 5 =", 6), ("3 + 5 = $", 6), ("3 + 5 = $ \n", 6), ("3 + 5 =\n", 6), ("=", 0), ("= ", 0),
    ("3 + 5", -1), ("", -1), ("  ", -1), ("3 + 5 = 8", -1), ("3 + 5 == ", -1), ("3 + 5 >= ", -1), ("3 + 5 != ", -1),
    ("3 + 5 <= ", -1), ("$", -1), ("3 + 5 = $$", -1),
])
def test_where_the_sign_stands_that_an_annotation_would_own(seg, at):
    assert M._echo_sign(seg) == at


@pytest.mark.parametrize("seg,found", [
    ("3 + 5 = ", (0, "3 + 5")), ("She has 3 + 5 = ", (8, "3 + 5")), ("2 x 3 + 5 = ", (0, "2 x 3 + 5")),
    ("(3 + 5) * 2 = ", (0, "(3 + 5) * 2")), ("-3 + 5 = ", (0, "-3 + 5")), ("8 = ", (0, "8")), ("$3 + $5 = $", (0, "$3 + $5")),
    ("12 3 + 5 = ", (3, "3 + 5")),              # the run from 12 ends short of the sign: the next start is tried
    ("3 + 5 = 8\n4 + 4 = ", (10, "4 + 4")),     # on the sign's own line
    ("Total = ", None), ("half of = ", None), ("3 + 5 apples = ", None), ("3 + = ", None), ("= ", None),
    ("3 + 5\n= ", None),                        # nothing on the sign's line
])
def test_the_left_side_written_before_a_sign(seg, found):
    inline = M._Inline(seg)
    assert inline.left_before(M._echo_sign(seg)) == found


@pytest.mark.parametrize("written,said,same", [
    ("3 + 5", "3+5", True), ("0.2 x 50", "0.2*50", True), ("$100 - $80", "100-80", True), ("1,000 + 5", "1000+5", True),
    ("(3 + 5)", "3+5", True), ("5 + 3", "3+5", True), ("4 + 4", "3+5", True), ("2 * 4", "3+5", True), ("8", "3+5", True),
    ("4 + 5", "3+5", False), ("3 + 6", "3+5", False), ("16", "16/2", False), ("3 + 5", "x+5", False),
    ("3 + 5", "sqrt(64)", True), ("3 / 0", "3/0", True), ("1 / 0", "3/0", False), ("2 ^ 3", "2**3", True),
])
def test_what_is_written_is_the_annotations_left_side_by_text_or_by_value(written, said, same):
    assert M._same_left_side(written, said, []) is same


def test_a_comparison_that_cannot_be_worked_out_is_no_match(monkeypatch):
    """Whatever the arithmetic raises, what is written is then not the annotation's left side: never a crash."""
    assert M._same_left_side("4 + 4", "3+5", []) is True
    monkeypatch.setattr(M, "simplify", lambda expr: 1 // 0)
    assert M._same_left_side("4 + 4", "3+5", []) is False
    assert M._same_left_side("3 + 5", "3+5", []) is True          # the same text needs no arithmetic


def test_the_left_side_is_looked_for_on_the_signs_line_only(monkeypatch):
    seg = "1 + 1\n" * 2000 + "2 + 2 = "
    inline = M._Inline(seg)
    calls = []
    term = M._Inline._term
    monkeypatch.setattr(M._Inline, "_term", lambda self, i, depth: calls.append(i) or term(self, i, depth))
    assert inline.left_before(M._echo_sign(seg)) == (len(seg) - 8, "2 + 2")
    assert 0 < len(calls) < 10


def test_no_left_side_is_looked_for_where_no_sign_stands(monkeypatch):
    asked = []
    left_before = M._Inline.left_before
    monkeypatch.setattr(M._Inline, "left_before", lambda self, eq: asked.append(eq) or left_before(self, eq))
    r = M.verify_calc_chain({"solution_text": "The sum is <<3+5=8>>8, and 2 + 2 = <<2+2=4>>4"})
    assert r.status == "CONFIRMED" and r.data["coverage"]["complete"]
    assert len(asked) == 1 and asked[0] >= 0


def test_only_plain_numbers_are_compared_by_value():
    assert M._same_left_side("x + 5", "x+5", ["x"]) is True         # the same text
    assert M._same_left_side("5 + x", "x+5", ["x"]) is False        # the same value for every x, and no plain number


@pytest.mark.parametrize("shown,said,same", [
    ("8", "8", True), ("8.", "8", True), ("8,", "8", True), ("8.0", "8", True), ("08", "8", True), ("$8", "8", True),
    ("1,005", "1005", True), ("2.50", "2.5", True), ("1/2", "0.5", True), ("1/2", "1/2", True), ("-2", "-2", True),
    ("−2", "-2", True), (".5", "0.5", True), ("8", " 8 ", True), ("8", "2*4", False), ("2*4", "2*4", True),
    ("-8", "- 8", True), ("8", "- 8", False), ("-2.0", "-2", True), ("-1/2", "-0.5", True),
    ("9", "8", False), ("8.5", "8", False), ("80", "8", False), ("2", "-2", False), ("1/0", "8", False), ("8", "8%", False),
    ("1000", "1e3", False), ("1_000", "1000", False), ("8", "0x8", False),      # one way to write a number, on every Python
])
def test_the_number_written_onto_an_annotation_is_its_result_by_text_or_by_value(shown, said, same):
    assert M._same_number(shown, said) is same


# ---------------------------------------------------------------- an operator said in a word
FRACTIONS = ["half", "third", "thirds", "quarter", "quarters", "fourth", "fourths", "fifth", "fifths", "sixth", "sixths",
             "seventh", "sevenths", "eighth", "eighths", "ninth", "ninths", "tenth", "tenths"]
JOINS = [
    # each was graded as "4 + 5 = ...": the first of a pair is true as written and was called false,
    # the second is false as written and was confirmed
    "3 times 4 + 5 = 17", "3 times 4 + 5 = 9", "three times 4 + 5 = 17", "3 TIMES 4 + 5 = 17", "3 Times 4 + 5 = 9",
    "3 plus 4 + 5 = 12", "3 plus 4 + 5 = 9", "10 minus 4 + 5 = 11", "10 minus 4 + 5 = 9",
    "twice 4 + 5 = 13", "twice 4 + 5 = 9", "thrice 4 + 5 = 17", "double 4 + 5 = 13", "triple 4 + 5 = 17",
    "5 less than 4 + 5 = 4", "5 more than 4 + 5 = 14", "5 more than 4 + 5 = 9", "10 mod 4 + 5 = 7", "10 modulo 4 + 5 = 7",
    "12 divided by 4 + 5 = 8", "12 divided by 4 + 5 = 9", "3 multiplied by 4 + 5 = 17",
    "12 over 4 + 5 = 8", "(10 + 2) over 4 + 5 = 8", "3 by 4 + 5 = 17", "2 of 4 + 5 = 13",
    "20% of 50 + 5 = 15", "20% of 50 + 5 = 55", "(2/3) of 9 + 1 = 7", "2/3 of 9 + 1 = 7",
    "20 percent of 50 + 5 = 15", "twice of 4 + 5 = 13", "double of 4 + 5 = 13", "triple of 4 + 5 = 17",
    "the square root of 16 + 5 = 9", "the square of 3 + 5 = 14", "the cube of 2 + 5 = 13",
    "2 to the power of 3 + 5 = 13", "the product of 3 and 4 + 5 = 17", "the sum of 3 and 4 + 5 = 12",
    "between 3 and 4 + 5 = 9", "the product of $3 and 4 + 5 = 17",
    "3 times (4 + 5) = 27", "3 times -4 + 5 = 1", "3 times $4 + $5 = $17", "3 times  4 + 5 = 17", "3 times\t4 + 5 = 17",
    *[f"a {w} of 8 + 2 = 10" for w in FRACTIONS],
]


@pytest.mark.parametrize("line", JOINS)
def test_a_word_that_says_an_operator_joins_as_a_sign_does(line):
    check(line, "NOT_APPLICABLE", 1, 0, [(1, JOINED)])
    check(L("6 + 1 = 7", line), "CONFIRMED", 2, 1, [(2, JOINED)])
    check(L("6 + 1 = 8", line), "MISMATCH", 2, 1, [(2, JOINED)])


@pytest.mark.parametrize("above,line", [
    ("which is 20% of", "50 + 5 = 55"), ("3 times", "4 + 5 = 9"), ("half of", "8 + 2 = 10"), ("the product of 3 and", "4 + 5 = 9"),
])
def test_the_word_may_end_the_line_before(above, line):
    """Each second line holds by itself, and is false with the line above it: it is left alone."""
    check(L(above, line), "NOT_APPLICABLE", 1, 0, [(2, JOINED)])
    check(L(above, "", line), "CONFIRMED", 1, 1, [])        # past a blank line nothing joins


PROSE = [
    # a word that is not arithmetic here: the line is graded, as it was
    "a total of 4 + 5 = 9", "the sum of 4 + 5 = 9", "a profit of 4 + 5 = 9", "packs of 4 + 5 = 9", "3 packs of 4 + 5 = 9",
    "increased by 4 + 5 = 9", "left over 4 + 5 = 9", "adds up to 4 + 5 = 9", "3 apples and 4 + 5 = 9", "and 4 + 5 = 9",
    "Step 3 gives 4 + 5 = 9", "sometimes 4 + 5 = 9", "a surplus 4 + 5 = 9", "Nathan 4 + 5 = 9", "a roof 4 + 5 = 9",
    "hereby 4 + 5 = 9", "a goodbye 4 + 5 = 9", "the first half 4 + 5 = 9", "a square 4 + 5 = 9", "a hand 4 + 5 = 9",
    "5 + 1 = 6, and 4 + 5 = 9", "5 + 1 = 6 and 4 + 5 = 9", "5 + 1 = $6 and 4 + 5 = 9", "5 + 1 = 6.0 and 4 + 5 = 9",
    "<<2+1=3>>3 and 4 + 5 = 9", "3 - 5 = -2 and 4 + 5 = 9",
    # the word stands further back: what ends the text before the arithmetic is prose
    "divided by 2 that is 4 + 5 = 9", "3 times a day 4 + 5 = 9", "half of them, so 4 + 5 = 9", "2 of the 3 had 4 + 5 = 9",
    "on behalf of 4 + 5 = 9",       # a word that only ends as one on the list does
]


@pytest.mark.parametrize("line", PROSE)
def test_a_word_that_is_prose_joins_nothing(line):
    status, coverage = read(line)
    assert status == "CONFIRMED" and "4 + 5=9" in M.verify_calc_chain({"solution_text": line}).data["chain"]
    assert JOINED not in [e["why"] for e in coverage["unread_at"]]
    assert M.verify_calc_chain({"solution_text": line.replace("= 9", "= 10")}).status == "MISMATCH"


def test_the_list_of_words_is_closed():
    """Not closed, and said so: a word that is not on the list is prose, and the line is graded by what follows
    it, as every such line was. "3 lots of 4 + 5 = 17" is still called false, and "3 into 4 + 5 = 9" confirmed."""
    assert read("3 lots of 4 + 5 = 17")[0] == "MISMATCH"
    assert read("3 into 4 + 5 = 9")[0] == "CONFIRMED"
    assert read("3 and 4 + 5 = 9")[0] == "CONFIRMED"         # a number that opens the line may be a result
    assert read("3 time 4 + 5 = 9")[0] == "CONFIRMED"


CARRIES = [
    "4 + 5 = 9 times 2", "4 + 5 = 9 TIMES 2", "4 + 5 = 9 plus 1", "4 + 5 = 9 minus 1", "4 + 5 = 9 over 3", "4 + 5 = 9 mod 2",
    "4 + 5 = 9 modulo 2", "4 + 5 = 9 divided by 3", "4 + 5 = 9 multiplied by 2", "4 + 5 = 9 squared", "4 + 5 = 9 cubed",
    "4 + 5 = 9 times (2)", "4 + 5 = 9 times -2", "4 + 5 = 9 times $2", "4 + 5 = $9 times 2", "4 + 5 = 9, plus 1",
    "4 + 5 = 9 squared.", "4 + 5 = 9  times  2",
]


@pytest.mark.parametrize("line", CARRIES)
def test_a_word_after_the_result_carries_it_on_as_a_sign_does(line):
    check(line, "NOT_APPLICABLE", 1, 0, [(1, CARRIED)])
    check(L("6 + 1 = 7", line), "CONFIRMED", 2, 1, [(2, CARRIED)])


@pytest.mark.parametrize("line", [
    "She ran 4 + 5 = 9 times", "4 + 5 = 9 times a day", "4 + 5 = 9 times.", "4 + 5 = 9 plus tax", "4 + 5 = 9 over the week",
    "4 + 5 = 9 squares", "4 + 5 = 9 timestamps", "4 + 5 = 9 minus the deposit", "4 + 5 = 9 divided fairly",
    "4 + 5 = 9 by 2", "4 + 5 = 9 of them", "4 + 5 = 9 and 2", "4 + 5 = 9\ntimes 2",
    "4 + 5 = 9 apples plus 1",      # the word stands further on: what follows the result is prose
    "4 + 5 = 9 divided 3 ways",     # "divided by" is on the list, "divided" is not
])
def test_a_word_after_the_result_with_no_term_after_it_is_prose(line):
    check(line, "CONFIRMED", 1, 1, [])


def test_a_word_that_ends_a_line_carries_nothing_on_and_joins_the_line_after():
    """ "9 times" at the end of a line counts something and is the result. The line after it opens after a word
    that joins, and is left alone: whether the two lines are one expression cannot be told."""
    check(L("4 + 5 = 9 times", "2 + 2 = 4"), "CONFIRMED", 2, 1, [(2, JOINED)])
    check(L("4 + 5 = 9 times", "", "2 + 2 = 4"), "CONFIRMED", 2, 2, [])


def test_the_words_are_matched_whole_and_at_the_end_of_what_stands_before():
    join = M._INLINE_WORD_JOINS.search
    for held in ("3 times", "TIMES", "one plus", "x minus", "twice", "more than", "divided by", "multiplied  by", "3 of",
                 "3of", "20% of", ") of", "3 over", "3 by", "half of", "two thirds of", "root of", "power of", "of 3 and",
                 "of $3 and", "of 1,000 and", "percent of"):
        assert join(held), held
    for held in ("sometimes", "surplus", "Nathan", "times a", "a total of", "left over", "increased by", "3 apples and",
                 "= 3 and", "= $3 and", "3 and", "/3 and", "half", "of", "roof", "thirdsof", "3 often", "times,", "to", "divided", "multiplied",
                 "of 3and"):
        assert not join(held), held


# ---------------------------------------------------------------- reading what is written costs little
def test_reading_what_is_written_before_an_annotation_costs_little(monkeypatch):
    """Two long runs before the sign, the first ending short of it: each term is read a bounded number of times."""
    run = " + ".join(["1"] * 3000)
    text = f"{run} and then {run} = <<1+1=2>>2"
    calls = []
    term = M._Inline._term
    monkeypatch.setattr(M._Inline, "_term", lambda self, i, depth: calls.append(i) or term(self, i, depth))
    r = M.verify_calc_chain({"solution_text": text})
    assert r.status == "CONFIRMED" and left(r.data["coverage"]) == [(1, BESIDE, "part")]
    assert 0 < len(calls) < 4 * text.count("1")


# ---------------------------------------------------------------- solutions whose lines are known
NAMES = ["Total", "Sum", "Cost", "Net pay", "In all"]
OPENERS = ["", "So ", "Then ", "a total of ", "which adds up to ", "She now has "]


def _arithmetic(rng: random.Random):
    """(as written, as an annotation writes it, its value): two whole numbers and one sign, never below zero."""
    a, b, op = rng.randint(2, 40), rng.randint(2, 40), rng.choice("+-*x")
    if op == "-" and b > a:
        a, b = b, a
    value = a + b if op == "+" else a - b if op == "-" else a * b
    return f"{a} {op} {b}", f"{a}{'*' if op == 'x' else op}{b}", value, (a, b, op)


def _worded(rng: random.Random, parts, value: int):
    """(words before the arithmetic, the value of the line read whole) for a word this reader does not read."""
    a, b, op = parts
    k = rng.randint(2, 9)
    rest = (lambda first: first + b if op == "+" else first - b if op == "-" else first * b)   # precedence as written
    return rng.choice([
        (f"{k} times ", rest(k * a)), (f"{k} plus ", k + value), ("twice ", rest(2 * a)), ("double ", rest(2 * a)),
        (f"{k} more than ", value + k), (f"the product of {k} and ", rest(k * a)), (f"{k} multiplied by ", rest(k * a)),
    ])


def line(rng: random.Random):
    """One line of a solution and what is known of it: (text, the step graded holds / fails / none is graded,
    why it is left or None, read in part, what the line says as written: True, False or None where that is not
    decided here)."""
    written, noted, value, parts = _arithmetic(rng)
    true = rng.random() < 0.8
    said = value if true else value + rng.randint(1, 9)
    kind = rng.choice(["plain", "plain", "plain", "name", "after", "before", "word", "carried", "note", "note",
                       "note_left", "note_same", "note_result"])
    if kind == "plain":
        return f"{rng.choice(OPENERS)}{written} = {said}", true, None, False, true
    if kind == "name":
        return f"{rng.choice(NAMES)} = {written} = {said}", true, NAME, True, true
    if kind == "after":
        other = said if rng.random() < 0.5 else said + rng.randint(1, 9)
        return f"{written} = {said} = {other}", true, OUTSIDE, True, true and other == said
    if kind == "before":
        first = value if rng.random() < 0.5 else value + rng.randint(1, 9)
        return f"{first} = {written} = {said}", true, OUTSIDE, True, true and first == value
    if kind == "word":
        words, whole = _worded(rng, parts, value)
        as_a_whole = rng.random() < 0.5            # true as written, or true only by its tail
        says = whole if as_a_whole else value
        return f"{words}{written} = {says}", None, JOINED, False, says == whole
    if kind == "carried":
        k = rng.randint(2, 9)
        return f"{written} = {value} {rng.choice(['times', 'plus'])} {k}", None, CARRIED, False, False
    if kind == "note":
        return f"{rng.choice(OPENERS)}{written} = <<{noted}={said}>>{said}", true, None, False, true
    if kind == "note_same":
        return f"({written}) = <<{noted}={said}>>{said}", true, None, False, true
    if kind == "note_left":
        while True:
            other, _noted, other_value, _parts = _arithmetic(rng)
            if other_value != value:
                break
        return f"{other} = <<{noted}={said}>>{said}", true, BESIDE, True, False if true else None
    shown = said + rng.randint(1, 9)
    return f"{written} = <<{noted}={said}>>{shown}", true, BESIDE, True, False if true else None


def solution(rng: random.Random):
    """(text, the status wanted, the lines left as (line, why[, "part"]), what each line says as written)."""
    lines = [line(rng) for _ in range(rng.randint(1, 6))]
    steps = [step for _text, step, _why, _part, _says in lines if step is not None]
    status = "NOT_APPLICABLE" if not steps else "CONFIRMED" if all(steps) else "MISMATCH"
    unread = [(n, why) + (("part",) if part else ()) for n, (_t, _s, why, part, _says) in enumerate(lines, 1) if why]
    return "\n".join(t for t, *_ in lines), status, unread, [says for *_, says in lines]


def test_the_verdict_is_right_on_solutions_whose_lines_are_known():
    """400 generated solutions. The status, the count and the verdict are what is known of the lines. No solution
    a line of which says something false reads HOLDS, and none whose every line is true as written reads BROKEN:
    before this, "3 times 4 + 5 = 17" was called false and "3 times 4 + 5 = 9" confirmed."""
    rng = random.Random(20261210)
    seen = set()
    for _ in range(400):
        text, status, unread, says = solution(rng)
        got, coverage = read(text)
        assert got == status, text
        assert left(coverage) == unread, text
        assert coverage["found"] == text.count("\n") + 1 and coverage["graded"] == coverage["found"] - len(unread), text
        verdict = over({"solution_text": text})["verdict"]
        wanted = {"MISMATCH": "BROKEN", "NOT_APPLICABLE": "INCOMPLETE"}.get(status, "PARTIAL" if unread else "HOLDS")
        assert verdict == wanted, text
        if False in says:
            assert verdict != "HOLDS", text
        if all(s is True for s in says):
            assert verdict != "BROKEN", text
        seen.add(verdict)
    assert seen == {"HOLDS", "PARTIAL", "BROKEN", "INCOMPLETE"}
