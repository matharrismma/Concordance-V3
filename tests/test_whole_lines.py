"""A line of a worked solution is graded by its whole left side, or it is not graded (2026-12-05).

The text reader of calc_chain found an equation wherever numbers joined by + - * / x ended at an "=". A line that
opened with a power or a bracketed group was read from the first place such a run could start, which is its tail:
"2^3 + 5 = 13" was read as "3 + 5 = 13" and called false, and "2^3 + 5 = 8" was read as "3 + 5 = 8" and
confirmed. The same happened after a minus sign, a function call, another kind of bracket, a typeset minus sign.

Now the left side is read whole: numbers and bracketed groups joined by + - * / ^ and the multiplication sign,
with a minus sign written onto a term. Where what stands before it on the line is an operator that joins it to
something this reader does not read, the line is left alone. The same on the right: a result with a power or a
typeset sign after it is no result. Every line here is hand-checked arithmetic.
"""
from __future__ import annotations

import ast
import random
import re
import time
from fractions import Fraction

import pytest

from concordance_core import derivation as D
from concordance_core.verifiers import mathematics as M

TIMES, DIVIDE, MINUS, EN, DOT, CDOT = "×", "÷", "−", "–", "·", "⋅"
PROSE = "the answer is stated in prose"


def read(text: str):
    """(status, the steps read) of a solution text."""
    r = M.verify_calc_chain({"solution_text": text})
    return r.status, (r.data or {}).get("chain")


def equations(text: str):
    return [(left, result) for _start, _end, left, result in M._Inline(text).equations()]


# ---------------------------------------------------------------- a true line that opens with a power or a group
WHOLE = [
    ("2^3 + 5 = 13", "2^3 + 5=13"),
    ("2**3 + 5 = 13", "2**3 + 5=13"),
    ("2 ** 3 + 5 = 13", "2 ** 3 + 5=13"),
    ("(4 + 2)*3 + 1 = 19", "(4 + 2)*3 + 1=19"),
    ("(4 + 2) * 3 + 1 = 19", "(4 + 2) * 3 + 1=19"),
    ("3*(4 + 2) + 1 = 19", "3*(4 + 2) + 1=19"),
    ("(10 - 4)/2 + 7 = 10", "(10 - 4)/2 + 7=10"),
    ("5^2 - 4*3 = 13", "5^2 - 4*3=13"),
    ("(1 + 1)*(2 + 3) = 10", "(1 + 1)*(2 + 3)=10"),
    ("2*(3 + 4) = 14", "2*(3 + 4)=14"),
    ("10^2 + 10 = 110", "10^2 + 10=110"),
    ("(8 - 3) + 2 = 7", "(8 - 3) + 2=7"),
    ("4*(2 + 1) - 2 = 10", "4*(2 + 1) - 2=10"),
    ("((2 + 3)*2 + 1)*2 = 22", "((2 + 3)*2 + 1)*2=22"),
    ("2 x (3 + 4) = 14", "2*(3 + 4)=14"),
    ("$(4 + 2) x 3 = $18", "(4 + 2)*3=18"),
    (f"(4 + 2) {TIMES} 3 = 18", "(4 + 2) * 3=18"),
    ("2^(1 + 2) + 5 = 13", "2^(1 + 2) + 5=13"),
    ("(2 + 1)^2 + 1 = 10", "(2 + 1)^2 + 1=10"),
    ("1,000*(2 + 3) = 5,000", "1000*(2 + 3)=5000"),
    ("(1.5 + 2.5)*2 = 8", "(1.5 + 2.5)*2=8"),
    ("( 4 + 2 ) * 3 = 18", "( 4 + 2 ) * 3=18"),
    ("4^0.5 + 1 = 3", "4^0.5 + 1=3"),
]


@pytest.mark.parametrize("text,step", WHOLE)
def test_a_true_line_is_read_whole_and_holds(text, step):
    assert read(text) == ("CONFIRMED", [step])
    assert read("So " + text + " apples") == ("CONFIRMED", [step])


# a false line whose tail is true arithmetic: each was confirmed
TRUE_TAIL = [
    ("2^3 + 5 = 8", "2^3 + 5"),
    ("2**3 + 5 = 8", "2**3 + 5"),
    ("2 ** 3 + 5 = 8", "2 ** 3 + 5"),
    ("(4 + 2)*3 + 1 = 4", "(4 + 2)*3 + 1"),
    ("(4 + 2) * 3 + 1 = 4", "(4 + 2) * 3 + 1"),
    ("(10 - 4)/2 + 7 = 9", "(10 - 4)/2 + 7"),
    ("10^2 + 10 = 12", "10^2 + 10"),
    ("5^2 + 4*3 = 14", "5^2 + 4*3"),
    ("(2 + 1)^2 + 1 = 3", "(2 + 1)^2 + 1"),
]
# false, and its tail false too; or false with no tail the reader before could start
FALSE = [
    ("2^3 + 5 = 14", "2^3 + 5"),
    ("(4 + 2)*3 + 1 = 20", "(4 + 2)*3 + 1"),
    ("2*(3 + 4) = 15", "2*(3 + 4)"),
    ("(8 - 3) + 2 = 8", "(8 - 3) + 2"),
    ("3*(4 + 2) + 1 = 20", "3*(4 + 2) + 1"),
]


@pytest.mark.parametrize("text,left", TRUE_TAIL + FALSE)
def test_a_false_line_is_found_false_by_its_whole_left_side(text, left):
    r = M.verify_calc_chain({"solution_text": text})
    result = text.rsplit("=", 1)[1].strip()
    assert (r.status, r.detail) == ("MISMATCH", f"step 1: {left} != {result}")


def test_the_composite_verdict_follows():
    def verdict(text):
        return D.verify_derivation([{"id": "s", "domain": "mathematics",
                                     "spec": {"mode": "calc_chain", "params": {"solution_text": text}}}])["verdict"]
    assert verdict("2^3 + 5 = 13") == "HOLDS"
    assert verdict("2^3 + 5 = 8") == "BROKEN"
    assert verdict("sqrt(4)*3 + 1 = 4") == "INCOMPLETE"


# ---------------------------------------------------------------- a minus sign written onto a term
SIGNED = [
    ("-3 + 5 = 2", "CONFIRMED", ["-3 + 5=2"]),
    ("-3 + 5 = 8", "MISMATCH", ["-3 + 5=8"]),
    ("The change is -3 + 5 = 2", "CONFIRMED", ["-3 + 5=2"]),
    ("The change is -3 + 5 = 8", "MISMATCH", ["-3 + 5=8"]),
    ("(-3 + 5)*2 = 4", "CONFIRMED", ["(-3 + 5)*2=4"]),
    ("2*-3 + 10 = 4", "CONFIRMED", ["2*-3 + 10=4"]),
    ("2*-3 + 10 = 7", "MISMATCH", ["2*-3 + 10=7"]),
    ("2 x (-3) + 10 = 4", "CONFIRMED", ["2*(-3) + 10=4"]),
    ("5 - -3 = 8", "CONFIRMED", ["5 - -3=8"]),
    ("-(3 + 5) + 10 = 2", "CONFIRMED", ["-(3 + 5) + 10=2"]),
    ("-$3 + $5 = $2", "CONFIRMED", ["-3 + 5=2"]),
    ("Net: -3 + 5 = 2", "CONFIRMED", ["-3 + 5=2"]),
    ("so (-3 + 5 = 2)", "CONFIRMED", ["-3 + 5=2"]),
    ("`-3 + 5 = 2`", "CONFIRMED", ["-3 + 5=2"]),
    ("- -3 + 5 = 2", "CONFIRMED", ["-3 + 5=2"]),              # a bullet, then a sign
    ("8 -3 + 5 = 10", "CONFIRMED", ["8 -3 + 5=10"]),           # a minus between two numbers is no sign
]


@pytest.mark.parametrize("text,status,chain", SIGNED)
def test_a_minus_sign_written_onto_a_term_is_read_with_it(text, status, chain):
    assert read(text) == (status, chain)


def test_a_letter_x_before_a_sign_reads_as_algebra_as_it_did():
    """"x -3" is a variable in an operation to the rule that was there: the text is an equation to solve."""
    r = M.verify_calc_chain({"solution_text": "2 x -3 + 10 = 4"})
    assert r.status == "NOT_APPLICABLE" and "SOLVE" in r.detail
    assert equations("2 x -3 + 10 = 4") == [("2 x -3 + 10", "4")]


# ---------------------------------------------------------------- joined to something that is not read
# The left side that could be read is the tail of something longer. Each false line here was confirmed by its tail,
# and each true one was called false or confirmed for the wrong reason.
JOINED = [
    "sqrt(4)*3 + 1 = 7", "sqrt(4)*3 + 1 = 4", "pi*2 + 1 = 3", "pi * 2 + 1 = 3", "pi* 2 + 1 = 3", "pi *2 + 1 = 3",
    "50% + 3 + 4 = 7", "3! + 3 + 4 = 7", "[4 + 2]*3 + 1 = 4", "{4 + 2}*3 + 1 = 4", "|4 - 6|*3 + 1 = 4",
    "4 + 2)*3 + 1 = 4", ".5/2 + 3 = 5", "2(3 + 4) + 1 + 1 = 2", "Step-3 + 5 = 8", "COVID-19 + 5 = 24",
    "pi*-3 + 10 = 7", "n - 3 + 5 = 8", "abc3 + 5 + 1 = 6", "f(2) - 3 + 5 = 8", "1) - 3 + 5 = 8",
    "Total* 3 + 5 = 8", "then * 3 + 5 = 8", "C++ 3 + 5 = 8", "pi x 3 + 5 = 8", "sqrt(4) x 3 + 5 = 8", "x 3 + 5 = 8",
    "/ 3 + 5 = 8", "^3 + 5 = 8", "--3 + 5 = 8", "2 * - 3 + 5 = 8", "(- 3 + 5 = 8)", "= - 3 + 5 = 8",
    # a sign or an operator this reader does not read
    f"8 {MINUS} 3 + 5 = 8", f"8 {EN} 3 + 5 = 8", f"8{EN}3 + 5 = 8", f"{MINUS}3 + 5 = 8", f"{EN}3 + 5 = 8",
    f"{MINUS} 3 + 5 = 8", f"8 {DIVIDE} 2 + 3 = 5", f"8 {DOT} 2 + 3 = 5", f"so; {MINUS}3 + 5 = 8",
    f"pi {TIMES} 3 + 5 = 8", f"{TIMES} 3 + 5 = 8", f"pages 3{EN}5 + 2 = 7", "x.-3 + 5 = 2",
    f"8 {CDOT} 2 + 3 = 5", f"8{DOT}2 + 3 = 5", f"n {DOT} 3 + 5 = 8", f"{DOT}3 + 5 = 8", f"{CDOT} 3 + 5 = 8",
    f"8 {DOT}-3 + 5 = 8",
    # a hyphen written onto what ends an operand is no sign of the number after it
    "50%-3 + 5 = 8", "3!-3 + 5 = 8", "[4]-3 + 5 = 8", "{4}-3 + 5 = 8", "|4|-3 + 5 = 8", "$-3 + 5 = 8", "y.-3 + 5 = 8",
]


@pytest.mark.parametrize("text", JOINED)
def test_a_line_joined_to_something_not_read_is_left_alone(text):
    r = M.verify_calc_chain({"solution_text": text})
    assert r.status == "NOT_APPLICABLE" and "chain" not in (r.data or {}), (r.status, r.detail)


def test_a_joined_line_is_left_out_and_the_lines_beside_it_are_graded():
    assert read("First 3 + 5 = 8. Then sqrt(4)*3 + 1 = 4. Last 4 + 4 = 8.") == ("CONFIRMED", ["3 + 5=8.", "4 + 4=8."])
    assert read("First 3 + 5 = 9. Then sqrt(4)*3 + 1 = 4.") == ("MISMATCH", ["3 + 5=9."])


# ---------------------------------------------------------------- the layout of a line, read as it was
PLAIN = ["3 + 5=8"]
LAYOUT = [
    "3 + 5 = 8", "- 3 + 5 = 8", "* 3 + 5 = 8", "+ 3 + 5 = 8", "1. 3 + 5 = 8", "**Step 1:** 3 + 5 = 8",
    "**Step 1** 3 + 5 = 8", "*Step 1* 3 + 5 = 8", "***Step 1*** 3 + 5 = 8", "Step **1** 3 + 5 = 8", "(3 + 5 = 8)",
    "She has 8 (3 + 5 = 8) apples", "Total: $3 + $5 = $8", "Sum = 3 + 5 = 8", "3 + 5 = 8 apples", "> 3 + 5 = 8",
    "= 3 + 5 = 8", "`3 + 5 = 8`", "-- 3 + 5 = 8", "--- 3 + 5 = 8", f"{EN} 3 + 5 = 8", f"{DOT} 3 + 5 = 8",
    "*3 + 5 = 8", "+3 + 5 = 8", "Box 3 + 5 = 8", "max 3 + 5 = 8", "| 3 + 5 = 8 |", "Q1: 3 + 5 = 8",
    "* **Step 1:** 3 + 5 = 8", "done; - 3 + 5 = 8", "done; * 3 + 5 = 8", "done, + 3 + 5 = 8", f"done; {DOT} 3 + 5 = 8",
    # a dash after a word is a dash: left as it was
    "Total - 3 + 5 = 8", f"Total {EN} 3 + 5 = 8", "Monday -- 3 + 5 = 8", f"Total {DOT} 3 + 5 = 8",
]


@pytest.mark.parametrize("text", LAYOUT)
def test_a_plain_line_is_read_as_it_was_whatever_opens_it(text):
    assert read(text) == ("CONFIRMED", PLAIN)


def test_a_closing_star_is_no_multiplication():
    """Read as arithmetic, "*Step 2* 3 + 5 = 8" was 2*3 + 5 = 8 and false, and "**Step 2** 3 + 5 = 8" is no power."""
    assert read("*Step 2* 3 + 5 = 8") == ("CONFIRMED", PLAIN)
    assert read("**Step 2** 3 + 5 = 8") == ("CONFIRMED", PLAIN)
    assert read("**Step 2** 3 + 5 = 9") == ("MISMATCH", ["3 + 5=9"])
    assert read("2* 3 + 5 = 11") == ("CONFIRMED", ["2* 3 + 5=11"])        # no star before it on the line: a product
    assert read("2 *3 + 5 = 11") == ("CONFIRMED", ["2 *3 + 5=11"])
    assert read("2* 3 + 5 = 11; note 4 *") == ("CONFIRMED", ["2* 3 + 5=11"])          # a later star closes nothing
    assert read("2***3 + 5 = 13")[0] == "NOT_APPLICABLE"                   # three stars are no operator


def test_two_stars_are_a_power_only_where_written_alike_on_both_sides():
    """"Step 2** 3 + 5 = 8" holds a stray mark. Read as a power of 2 the line is false; it is left alone."""
    assert read("2**3 + 5 = 13") == ("CONFIRMED", ["2**3 + 5=13"])
    assert read("2 ** 3 + 5 = 13") == ("CONFIRMED", ["2 ** 3 + 5=13"])
    for text in ("2** 3 + 5 = 13", "2 **3 + 5 = 13", "Step 2** 3 + 5 = 8", "2 **3 + 5 = 8", "(1 + 1)** 3 + 5 = 8"):
        assert read(text)[0] == "NOT_APPLICABLE", text
    assert equations("Step 2** 3 + 5 = 8") == [("3 + 5", "8")] and M._Inline("Step 2** 3 + 5 = 8").joined(9)


# not graded before and not graded now: what stands round the line makes it no plain equation
STILL_LEFT = ["1) 3 + 5 = 8", "a) 3 + 5 = 8", "__3 + 5 = 8__", "**3 + 5 = 8**", "*3 + 5 = 8*", "2 **3 + 5 = 8**",
              "12/20 x 100% = 60%", "3 + 4 = 7/2", "1 1/2 + 2 = 3", "(1/2) 278 + 1 = 140", "2x + 3 = 7", "x = 3 + 4 = 7",
              "Step 2 (4 + 2)*3 = 18", "5 = 5", "(5) = 5", "-5 = 5", "2^3^2 + 1 = 65", "3 - 5 = -2"]


@pytest.mark.parametrize("text", STILL_LEFT)
def test_what_was_not_graded_is_not_graded(text):
    assert read(text)[0] == "NOT_APPLICABLE"


# ---------------------------------------------------------------- a result that carries on
def test_a_chain_on_one_line_is_graded_from_its_middle_term_whole():
    """"A = B op C = D": B is no result, and B op C = D is the next equation. It was read from C."""
    assert read("4 * 60 / 5 = 4 * 12 = 48") == ("CONFIRMED", ["4 * 12=48"])
    assert read("4 * 60 / 5 = 4 * 12 = 49") == ("MISMATCH", ["4 * 12=49"])
    assert read("4 * 60 / 5 = 4 * 12 + 0 = 48") == ("CONFIRMED", ["4 * 12 + 0=48"])      # was "12 + 0 = 48", false
    assert read("6 + 6 = 12 - 4 + 2 = 10") == ("CONFIRMED", ["12 - 4 + 2=10"])           # was "4 + 2 = 10", false
    assert read("6 + 6 = 12 - 4 + 2 = 6") == ("MISMATCH", ["12 - 4 + 2=6"])              # was "4 + 2 = 6", confirmed
    assert read("(4 + 2)*3 = 6*3 = 18") == ("CONFIRMED", ["6*3=18"])
    assert read("(4 + 2)*3 = 6*3 = 19") == ("MISMATCH", ["6*3=19"])
    assert read("1 + 1 = 2^3 = 8") == ("CONFIRMED", ["2^3=8"])
    assert read("3 + 4 = 7/2 + 1 = 4.5") == ("CONFIRMED", ["7/2 + 1=4.5"])
    assert equations("1 + 1 = 2 * 3 = 6") == [("1 + 1", "2"), ("2 * 3", "6")]
    assert equations("1 + 1 = $2 * 3 = 6") == [("1 + 1", "2"), ("$2 * 3", "6")]
    assert equations("1 + 1 = 2**3 = 8") == [("1 + 1", "2"), ("2**3", "8")]
    assert equations("1 + 1 = 2 x 3 = 6") == [("1 + 1", "2"), ("2 x 3", "6")]
    assert equations("1 + 1 = 2 - -3 = 5") == [("1 + 1", "2"), ("2 - -3", "5")]
    assert equations("1 + 1 = 2 + (3) = 5") == [("1 + 1", "2"), ("2 + (3)", "5")]
    assert equations(f"1 + 1 = 2 {TIMES} 3 = 6") == [("1 + 1", "2"), (f"2 {TIMES} 3", "6")]
    assert equations("1 + 1 = 2 * $3 = 6") == [("1 + 1", "2"), ("2 * $3", "6")]


def test_a_result_carries_on_only_on_its_own_line_and_only_from_a_digit():
    """A point ends a sentence, and a star at the end of a line marks something: the next equation is its own."""
    assert equations("1 + 1 = 2. * 3 + 1 = 4") == [("1 + 1", "2."), ("3 + 1", "4")]
    assert equations("1 + 1 = 2 *\n3 + 1 = 4") == [("1 + 1", "2"), ("3 + 1", "4")]
    assert equations("1 + 1 = 2\n* 3 + 1 = 4") == [("1 + 1", "2"), ("3 + 1", "4")]
    assert equations("1 + 1 = 2**\n3 + 1 = 4") == [("1 + 1", "2"), ("3 + 1", "4")]
    assert equations("1 + 1 = 2 * then 3 + 1 = 4") == [("1 + 1", "2"), ("3 + 1", "4")]
    # in the reader a star that ends a line may join it to the next: neither line is graded (test_every_line.py)
    assert read("3 + 5 = 8*\n4 + 4 = 8")[0] == "NOT_APPLICABLE"
    assert read("**3 + 5 = 8**\n4 + 4 = 8") == ("CONFIRMED", ["4 + 4=8"])       # a closing mark joins nothing
    assert read("3 + 5 = 8. - 2 x 4 = 8") == ("CONFIRMED", ["2*4=8"])
    assert read("3 + 5 = 8. + 2 x 4 = 8.") == ("CONFIRMED", ["2*4=8."])


RIGHT = ["3 + 5 = 8^2", "3 + 5 = 8 ^ 2", f"3 + 5 = 8 {MINUS} 3", f"3 + 5 = 8 {DIVIDE} 2", f"3 + 5 = 8 {EN} 3",
         f"3 + 5 = 8 {EN} $3", f"3 + 5 = 8 {EN} (3)", "3 + 5 = 8 - 3", "3 + 5 = 8*2", "3 + 5 = 8 x 2",
         f"3 + 5 = 8 {DOT} 2", f"3 + 5 = 8{DOT}2", f"3 + 5 = 8 {CDOT} 2", f"3 + 5 = 8 {CDOT} two"]


@pytest.mark.parametrize("text", RIGHT)
def test_a_result_with_more_arithmetic_after_it_is_no_result(text):
    """"3 + 5 = 8^2" was graded as "3 + 5 = 8"."""
    assert read(text)[0] == "NOT_APPLICABLE"


def test_a_dash_after_a_result_with_a_word_after_it_is_a_dash():
    assert read(f"3 + 5 = 8 {EN} that is all") == ("CONFIRMED", PLAIN)
    assert read(f"3 + 5 = 8 {EN} 2 of them red")[0] == "NOT_APPLICABLE"
    assert read(f"3 + 5 = 8 {DOT} that is all") == ("CONFIRMED", PLAIN)


def test_a_bracketed_number_then_a_dash_is_read_as_arithmetic():
    """A label to one reader and a term to another. Read whole it is (1) - 3 + 5, which is 3; it was graded by its
    tail and confirmed. Without the dash it is left alone, as it was."""
    r = M.verify_calc_chain({"solution_text": "(1) - 3 + 5 = 8"})
    assert (r.status, r.detail) == ("MISMATCH", "step 1: (1) - 3 + 5 != 8")
    assert read("(1) - 3 + 5 = 3") == ("CONFIRMED", ["(1) - 3 + 5=3"])
    assert read("(1) 3 + 5 = 8")[0] == "NOT_APPLICABLE"


# ---------------------------------------------------------------- lines, as they were
def test_an_expression_that_runs_over_a_line_break_is_not_graded_by_its_last_line():
    assert read("10 -\n3 + 5 = 8")[0] == "NOT_APPLICABLE"
    assert read("10\n/2 + 5 = 7")[0] == "NOT_APPLICABLE"
    assert read("- 3 + 5 = 8\n- 4 + 4 = 8") == ("CONFIRMED", ["3 + 5=8", "4 + 4=8"])       # each item of a list
    assert read("* 3 + 5 = 8\n* 4 + 4 = 8") == ("CONFIRMED", ["3 + 5=8", "4 + 4=8"])


def test_calculator_annotations_stand_beside_a_line_read_whole():
    assert read("<<2^3=8>>8 and 2^3 + 5 = 13") == ("CONFIRMED", ["2^3=8", "2^3 + 5=13"])
    r = M.verify_calc_chain({"solution_text": "<<2^3=8>>8 and 2^3 + 5 = 8"})
    assert (r.status, r.detail) == ("MISMATCH", "step 2: 2^3 + 5 != 8")
    assert read("(4 + 2)*3 + 1 = <<(4+2)*3+1=19>>19") == ("CONFIRMED", ["(4+2)*3+1=19"])
    assert read("(4 + 2)*3 = <<(4+2)*3=18>>18 and (4 + 2)*3 = 18") == ("CONFIRMED", ["(4+2)*3=18"])     # one step, once
    assert read("(4 + 2)*3 + 1 = 19\n#### 19") == ("CONFIRMED", ["(4 + 2)*3 + 1=19"])
    assert read("(4 + 2)*3 + 1 = 19\n#### 20")[0] == "MISMATCH"


# ---------------------------------------------------------------- what the parser refuses
def test_a_left_side_the_parser_refuses_reads_as_it_did():
    r = M.verify_calc_chain({"solution_text": "2^20000 + 1 = 5"})
    assert (r.status, r.detail) == ("NOT_APPLICABLE", "cannot parse expression: step 1: exponent too large")
    r = M.verify_calc_chain({"solution_text": "(1/0) + 5 = 6"})
    assert r.status == "MISMATCH" and r.detail.startswith("step 1: unparseable")
    assert read("2^3^2 + 1 = 65")[0] == "NOT_APPLICABLE"       # a power tower: prose to this reader, and no tail of it
    assert equations("2^3^2 + 1 = 65") == [("2^3^2 + 1", "65")]


def nest(depth: int) -> str:
    return "(" * depth + "1 + 1" + ")" * depth + " + 1 = 3"


def test_groups_are_read_as_deep_as_the_parser_reads():
    deep = M._MAX_AST_DEPTH
    assert read(nest(20)) == ("CONFIRMED", [nest(20).replace(" = ", "=")])
    assert equations(nest(deep)) == [(nest(deep)[:-4], "3")]
    assert read(nest(deep)) == ("CONFIRMED", [nest(deep).replace(" = ", "=")])
    assert read(nest(deep)[:-1] + "4")[0] == "MISMATCH"
    assert equations(nest(deep + 1)) == []            # past it: no left side, and no tail of one
    assert read(nest(deep + 1))[0] == "NOT_APPLICABLE"
    assert read(nest(deep + 1)[:-1] + "2")[0] == "NOT_APPLICABLE"       # "1 + 1 ... = 2" is no tail to grade


# ---------------------------------------------------------------- the parts
def test_the_equations_of_a_text_left_to_right():
    assert list(M._Inline("So 2^3 + 5 = 13 apples").equations()) == [(3, 15, "2^3 + 5", "13")]
    assert list(M._Inline("x = $1,000 + $5 = $1,005.").equations()) == [(4, 25, "$1,000 + $5", "1,005.")]
    assert equations("(3 + 5 = 8)") == [("3 + 5", "8")]                   # a bracket that opens prose
    assert equations("(3 + 5) = 8") == [("(3 + 5)", "8")]
    assert equations("(3 + 5 * (2 + 1) = 18") == [("3 + 5 * (2 + 1)", "18")]
    assert equations("3 + 5 - = 8") == []                                  # an operator with no term after it
    assert equations("3 + = 8") == []
    assert equations("5 = 5") == [] and equations("(5) = 5") == [] and equations("-5 = 5") == []
    assert equations("3 +5=8") == [("3 +5", "8")]
    assert equations("3 + 5 =\n8") == [("3 + 5", "8")]
    assert equations("3 + 5 == 8") == []
    assert equations("2***3 + 5 = 13") == [("3 + 5", "13")]                # three stars are no operator
    assert equations("3 + 5 = $8") == [("3 + 5", "8")] and equations("3 + 5 = 8.") == [("3 + 5", "8.")]
    assert equations("sqrt(4)*3 + 1 = 7") == [("3 + 1", "7")]              # found, and left alone by joined()
    assert equations("abc3 + 5 + 1 = 9") == [("5 + 1", "9")]
    assert equations("2(3 + 4) = 14") == []                                # a group written onto a number is no start
    assert equations("3 x 4 = 12") == [("3 x 4", "12")]
    assert equations("3 xylophones + 2 = 5") == []
    assert equations(f"3 {TIMES} (4 + 1) = 15") == [(f"3 {TIMES} (4 + 1)", "15")]
    assert equations("3 + 5 = 8 and 4 + 4 = 8") == [("3 + 5", "8"), ("4 + 4", "8")]
    assert equations("") == [] and equations("no numbers here") == []


def test_the_multiplication_sign_between_terms_is_normalised():
    assert M._norm_inline("2 x (3 + 4)") == "2*(3 + 4)"
    assert M._norm_inline("(4 + 2) x 3") == "(4 + 2)*3"
    assert M._norm_inline("2 x -3 + 10") == "2*-3 + 10"
    assert M._norm_inline("3 xylophones") == "3 xylophones"
    assert M._norm_inline("$1,000 \u00d7 2") == "1000 * 2"


def test_where_a_term_has_its_key():
    assert M._inline_key("-$3", 0) == 2 and M._inline_key("$3", 0) == 1 and M._inline_key("-3", 0) == 1
    assert M._inline_key("3", 0) == 0 and M._inline_key("a (3)", 2) == 2 and M._inline_key("-(3)", 0) == 1


def test_star_runs_by_line():
    runs = M._star_runs("**a** b* c\n*d* **e")
    assert runs == {0: (False, True), 3: (True, False), 7: (False, False), 11: (False, True), 13: (True, False),
                    15: (False, False)}
    assert M._star_runs("no stars") == {}


EMPHASIS = [
    ("**Step 2** 3", 8, 2, True),        # closes what an earlier run opened
    ("Step 2** 3", 6, 2, False),         # nothing opened it
    ("*Step 2** 3", 7, 2, False),        # a run of another length did
    ("2 **3 + 5 = 8**", 2, 2, True),     # opens what a later run closes
    ("2 **3 + 5 = 8", 2, 2, False),
    ("2**3", 1, 2, False),               # written onto both sides: arithmetic
    ("2 ** 3", 2, 2, False),             # and onto neither
    ("*a* 2*3", 5, 1, False),
    ("*a* 2* 3", 5, 1, True),
    ("a*\n2* 3", 4, 1, False),           # the earlier run is on another line
    ("**3 + 5 = 8**", 0, 2, True),
    ("3 + 5 = 8**", 9, 2, False),
    # the like run must stand on the side the stars are written away from
    ("2* 3 + 5 = 11 and 4* 2", 1, 1, False),     # written onto the 2: a later run closes nothing here
    ("2* 3 + 5 = 11 and 4* 2", 19, 1, True),
    ("5* 2 *3", 5, 1, False),                    # written onto the 3: an earlier run opens nothing here
    ("5* 2 *3", 1, 1, False),
]


@pytest.mark.parametrize("text,at,n,marks", EMPHASIS)
def test_which_stars_mark_emphasis(text, at, n, marks):
    assert text[at:at + n] == "*" * n
    assert M._Inline(text)._emphasis(at, n) is marks


A, B_, C_ = "3 + 5", "2 + 1", "3 + 4"
JOINS = [
    # (text, the left side as the finder gives it, joined to something before it)
    ("3 + 5 = 8", A, False), ("So 3 + 5 = 8", A, False), ("  3 + 5 = 8", A, False),
    # first on its line: a bullet where a blank follows, a mark or a plus sign where none does
    ("- 3 + 5 = 8", A, False), ("* 3 + 5 = 8", A, False), ("+ 3 + 5 = 8", A, False), (f"{EN} 3 + 5 = 8", A, False),
    (f"{DOT} 3 + 5 = 8", A, False), ("/ 3 + 5 = 8", A, True), ("^ 3 + 5 = 8", A, True), (f"{TIMES} 3 + 5 = 8", A, True),
    (f"{MINUS} 3 + 5 = 8", A, True), (f"{DIVIDE} 3 + 5 = 8", A, True), ("x 3 + 5 = 8", A, True),
    (f"{CDOT} 3 + 5 = 8", A, True), ("*3 + 5 = 8", A, False), ("+3 + 5 = 8", A, False), ("--3 + 5 = 8", A, True),
    (f"{MINUS}3 + 5 = 8", A, True), (f"{EN}3 + 5 = 8", A, True), ("/3 + 5 = 8", A, True), ("^3 + 5 = 8", A, True),
    (f"{DOT}3 + 5 = 8", A, True), ("  - 3 + 5 = 8", A, False), ("  /3 + 5 = 8", A, True),
    # an operator with something before it to join to
    ("pi*2 + 1 = 3", B_, True), ("pi * 2 + 1 = 3", B_, True), ("pi* 2 + 1 = 3", B_, True), ("pi *2 + 1 = 3", B_, True),
    ("f(4)*2 + 1 = 9", B_, True), ("[4]*2 + 1 = 9", B_, True), ("{4}*2 + 1 = 9", B_, True), ("|4|*2 + 1 = 9", B_, True),
    ("50% + 3 + 4 = 7", C_, True), ("6! + 3 + 4 = 7", C_, True), ("2 * - 3 + 5 = 8", A, True),
    ("then * 3 + 5 = 8", A, True), ("then + 3 + 5 = 8", A, True), ("then / 3 + 5 = 8", A, True),
    (f"8 {DOT} 3 + 5 = 8", A, True), (f"8 {CDOT} 3 + 5 = 8", A, True), (f"n {DOT} 3 + 5 = 8", A, True),
    ("+ - 3 + 5 = 8", A, True), ("then /\t3 + 5 = 8", A, True),
    # nothing before it to join to: after punctuation an operator opens a new clause
    ("done; * 3 + 5 = 8", A, False), ("done. / 3 + 5 = 8", A, False), ("done, + 3 + 5 = 8", A, False),
    ("done: - 3 + 5 = 8", A, False), (f"done; {DOT} 3 + 5 = 8", A, False), ("so; x 3 + 5 = 8", A, False),
    ("(+ 3 + 5 = 8)", A, False), ("= * 3 + 5 = 8", A, False), ("= + 3 + 5 = 8", A, False),
    # a dash: a separator after a word and a blank, a minus sign anywhere else
    ("Total - 3 + 5 = 8", A, False), (f"Total {EN} 3 + 5 = 8", A, False), (f"Total {DOT} 3 + 5 = 8", A, False),
    ("n - 3 + 5 = 8", A, True), ("Total- 3 + 5 = 8", A, True), ("Step-3 + 5 = 8", A, True), ("Total4 - 3 + 5 = 8", A, True),
    (f"Total {MINUS} 3 + 5 = 8", A, True), (f"8 {EN} 3 + 5 = 8", A, True), ("f(4) - 3 + 5 = 8", A, True),
    ("50% - 3 + 5 = 8", A, True), ("(- 3 + 5 = 8)", A, True), ("= - 3 + 5 = 8", A, True), (f"= {MINUS} 3 + 5 = 8", A, True),
    (f"({EN} 3 + 5 = 8)", A, True), (f"so; {MINUS}3 + 5 = 8", A, True), ("y.-3 + 5 = 2", A, True), ("1) - 3 + 5 = 8", A, True),
    (f"so; {EN}3 + 5 = 8", A, True), (f"Total {DOT}3 + 5 = 8", A, True), ("so; -3 + 5 = 8", "-3 + 5", False),
    ("Total -3 + 5 = 8", "-3 + 5", False),      # the sign was read with the number
    # a letter x: the multiplication sign where it stands alone, the end of a word elsewhere
    ("Box 3 + 5 = 8", A, False), ("max 3 + 5 = 8", A, False), ("pi x 3 + 5 = 8", A, True), ("f(4) x 3 + 5 = 8", A, True),
    # stars: emphasis where a like run closes or opens them on the line, an operator elsewhere
    ("**Step 2** 3 + 5 = 8", A, False), ("Step 2** 3 + 5 = 8", A, True), ("**Step 2:** 3 + 5 = 8", A, False),
    ("2 **3 + 5 = 8**", A, False), ("pi **3 + 5 = 8", A, True), ("*Step 2* 3 + 5 = 8", A, False),
    ("*Step 2** 3 + 5 = 8", A, True), ("2 **3 + 5 = 8", A, True),
    # where the left side opens its line, the line just before is asked; a blank line separates
    ("ten\n* 3 + 5 = 8", A, False), ("pi *\n3 + 5 = 8", A, True), ("pi *\n\n  3 + 5 = 8", A, False),
    ("pi *\n/ 3 + 5 = 8", A, True),
]


@pytest.mark.parametrize("text,left,joined", JOINS)
def test_what_joins_a_left_side_to_something_before_it(text, left, joined):
    assert text.count(left) == 1
    start = text.index(left)
    assert (left, text.rsplit("= ", 1)[1].rstrip(")*")) in equations(text)
    assert M._Inline(text).joined(start) is joined


# ---------------------------------------------------------------- the reader before, on what it read
_BEFORE_EQ = re.compile(r"(?<![\w.)])(\$?\d[\d.,]*(?:\s*[-+*/x×]\s*\$?\d[\d.,]*)+)\s*=\s*\$?(\d[\d.,]*)")
_BEFORE_CHAINED = re.compile(r"\s*[-+*/x×]")


def before(text: str):
    """The steps the reader read from a text with no annotations until 2026-12-05, by its own pattern and rules.
    One thing is as it is now: a result is the number, and a comma after it the sentence's (test_every_line.py).
    The reader before skipped such a line as prose."""
    if M._ALGEBRA.search(text):
        return None
    steps, seen = [], set()
    for m in _BEFORE_EQ.finditer(text):
        if "%" in text[m.start():m.end() + 1] or M._FRACTION_TAIL.match(text, m.end()) or _BEFORE_CHAINED.match(text, m.end()):
            continue
        pre = text[:m.start()].rstrip()
        if pre and (pre[-1].isdigit() or pre[-1] == ")"):
            continue
        lhs, rhs = M._norm_inline(m.group(1)), M._inline_result(m.group(2))
        key = re.sub(r"\s+", "", lhs) + "=" + re.sub(r"\s+", "", rhs)
        if key in seen or M._inline_is_prose(lhs, rhs, []):
            continue
        seen.add(key)
        steps.append(f"{lhs.strip()}={rhs.strip()}")
    return steps or None


OPENS = ["", "", "So ", "Total: ", "- ", "* ", "1. ", "Step 2: ", "**Step 2:** ", "Then ", "(", "He has ", "= ", "> ",
         "a) ", "A. ", "i.e. ", "No. ", "~", "week 1, ", "(1) ", "and/or ", "2nd: ", "Sum = ", "cost: $", "#", "| ", "Q1: "]
ENDS = ["", "", ".", " apples", ", so", " = 5", "%", "/2", " 1/2", " left", "!", ")", " (ok)", " |", ";", ":", "?", ","]


def _plain(rng: random.Random, lines=None) -> str:
    def number():
        pick = rng.random()
        if pick < 0.6:
            return str(rng.randint(1, 40))
        if pick < 0.8:
            return f"{rng.randint(1, 40)}.{rng.choice(['5', '25', '0'])}"
        return ("$" if pick < 0.9 else "") + f"{rng.randint(1, 9)},{rng.randint(0, 999):03d}"
    count, lines = lines or rng.choice([1, 1, 2, 3]), []
    for _ in range(count):
        left = number()
        for _i in range(rng.randint(1, 4)):
            op = rng.choice(["+", "-", "*", "/", "x", TIMES])
            left += (f" {op} " if op in ("x", TIMES) or rng.random() < 0.8 else op) + number()
        result = str(rng.randint(1, 300)) + rng.choice(["", "", ".5"])
        lines.append(rng.choice(OPENS) + left + rng.choice([" = ", "=", " =", "= "]) + result + rng.choice(ENDS))
    return "\n".join(lines)


def test_text_of_the_shapes_read_before_is_read_as_it_was():
    """Numbers joined by + - * / x on one line, under openings and endings that hold no operator: the same steps
    as the pattern and rules before read, on 600 generated lines. Most results are wrong on purpose: what is
    compared is what was read. (More lines than one are read line by line since: test_every_line.py.)"""
    rng = random.Random(20261205)
    read_some = 0
    for _ in range(600):
        text = _plain(rng, 1)
        was = before(text)
        assert read(text)[1] == was, text
        read_some += was is not None
    assert read_some > 200, read_some


# ---------------------------------------------------------------- against exact arithmetic
def _exact(text: str):
    def walk(node):
        if isinstance(node, ast.Constant):
            return Fraction(str(node.value))
        if isinstance(node, ast.UnaryOp):
            return -walk(node.operand)
        a, b = walk(node.left), walk(node.right)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            return a / b
        return a ** int(b)
    try:
        return walk(ast.parse(text.replace("^", "**").replace("x", "*"), mode="eval").body)
    except (ZeroDivisionError, SyntaxError):
        return None


def _tree(rng: random.Random, depth: int):
    if depth == 0 or rng.random() < 0.3:
        return str(rng.randint(1, 12)) + rng.choice(["", "", ".5"])
    op = rng.choice(["+", "+", "-", "*", "*", "/", "^"])
    return (op, _tree(rng, depth - 1), str(rng.randint(0, 3)) if op == "^" else _tree(rng, depth - 1))


_RANK = {"+": 1, "-": 1, "*": 2, "/": 2, "^": 3}


def _written(rng: random.Random, node, parent=None, right=False) -> str:
    if isinstance(node, str):
        if rng.random() < 0.08:
            return "(-" + node + ")" if parent else "-" + node
        return node
    op, a, b = node
    gap = rng.choice(["", " ", " "])
    shown = rng.choice(["x", "*", "*"]) if op == "*" else rng.choice(["**", "^", "^"]) if op == "^" else op
    gap = " " if shown == "x" else gap
    text = _written(rng, a, op, False) + gap + shown + gap + _written(rng, b, op, True)
    need = parent is not None and (_RANK[op] < _RANK[parent] or parent == "^" or (_RANK[op] == _RANK[parent] and right))
    return "(" + text + ")" if need or rng.random() < 0.1 else text


def _shown(value):
    if value is None or value < 0 or (value * 1000).denominator != 1 or value > 10 ** 6:
        return None
    return str(value.numerator) if value.denominator == 1 else f"{float(value):.3f}".rstrip("0")


def test_generated_lines_with_groups_powers_and_signs_against_exact_fractions():
    """400 lines whose truth is known by exact arithmetic, a third true, a third off by a little, a third stating
    the value of one of the line's own tails. Every one is graded, and none wrongly. Before, the same 400 gave
    wrong verdicts both ways."""
    rng = random.Random(5021226)
    made = {"true": 0, "off": 0, "tail": 0}
    while sum(made.values()) < 400:
        node = _tree(rng, rng.randint(1, 3))
        if isinstance(node, str):
            continue
        left = _written(rng, node)
        true = _exact(left)
        if _shown(true) is None:
            continue
        kind = rng.choice(["true", "off", "tail"])
        value = true
        if kind == "off":
            value = true + rng.choice([1, 2, 5])
        if kind == "tail":
            tails = sorted({v for i in range(1, len(left)) if left[i].isdigit() and not (left[i - 1].isdigit() or left[i - 1] == ".")
                            for v in [_exact(left[i:])] if v is not None and v != true and _shown(v) is not None})
            if not tails:
                continue
            value = rng.choice(tails)
        text = rng.choice(["", "So ", "- ", "Total: ", "**Step 2:** ", "(", "Answer = "]) + left + " = " + _shown(value)
        status = read(text)[0]
        assert status == ("CONFIRMED" if value == true else "MISMATCH"), text
        made[kind] += 1
    assert min(made.values()) > 100


# ---------------------------------------------------------------- what a hard text costs
def _fill(unit: str, chars: int) -> str:
    return (unit * (chars // len(unit) + 1))[:chars]


HARD = {
    "a sum with no equals sign": _fill("1 + ", 40000),
    "minus signs on every term": _fill("1 -1 ", 40000),
    "currency on every term": _fill("$1 + ", 40000),
    "open brackets, then a sum": "(" * 2000 + _fill("1 + ", 2000),
    "many open brackets, a sum, as many closed": "(" * 59 + _fill("1 + ", 3880) + "1" + ")" * 59,
    "groups in a row": _fill("(1 + 1) ", 40000),
    "nested, each with a term": _fill("(1 + ", 4000),
    "stars written onto the left": _fill("1* ", 40000),
    "stars written onto the right": _fill("1 *", 40000),
    "bold spans": _fill("**1** ", 40000),
    "tails": _fill("pi*2 + 1 = 3. ", 40000),
}


@pytest.mark.parametrize("unit", ["1 + ", "1 -1 ", "$1 + ", "-1 + ", "(1 + 1) ", "1 * (1) - "])
def test_a_run_that_ends_at_no_equals_sign_is_read_once(monkeypatch, unit):
    """Counted, not timed: the terms read are a few for each term written, however long the run. Read again from
    each of its terms, a run of 1,000 terms is half a million reads."""
    calls = []
    term = M._Inline._term
    monkeypatch.setattr(M._Inline, "_term", lambda self, i, depth: calls.append(i) or term(self, i, depth))
    text = _fill(unit, 4000)
    assert list(M._Inline(text).equations()) == []
    assert 0 < len(calls) < 4 * text.count("1")


@pytest.mark.parametrize("name", sorted(HARD))
def test_a_hard_text_is_read_in_time(name):
    """Measured 2026-12-05: none over 0.2 s at these sizes, where the pattern before took 8 to 13 s on four of
    them. A run that ends at no "=" is read once, not once from each of its terms."""
    started = time.perf_counter()
    list(M._Inline(HARD[name]).equations())
    assert time.perf_counter() - started < 5.0
