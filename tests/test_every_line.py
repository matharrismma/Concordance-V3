"""Every line of a worked solution is graded (2026-12-05).

A solution written one equation a line was graded on its first line only: the rule that leaves a mixed number
alone ("1 1/2 + 2") looked back across the line break, saw the digit that ended the line above, and skipped the
line. So "3 + 5 = 8" and then "4 + 4 = 9" was confirmed. A bulleted list was graded on its last item only: the
bullet that opened the next line was read as an operator after the result ("8 - 4 ..."), so the result was no
result. And a line that ended in a number, followed by a bulleted equation, was read as one expression on two
lines that nothing could parse.

Now a left side is read on one line, and the rules that leave a line alone look at that line. A line break with
an operator beside it is decided once, for the line above and the line below: items of one list, or one
expression on two lines. Where that cannot be told, neither line is graded.

And a result written before a comma was no number to the reader ("5 + 1 = 7, so ..."), so the line was skipped as
prose: "5 + 1 = 7, so 7 + 1 = 8" was confirmed by its second half. So was a decimal result before a full stop.
A result is now the number, and the comma the sentence's. Every text here is hand-checked.
"""
from __future__ import annotations

import ast
import random
import time
from fractions import Fraction

import pytest

from concordance_core.verifiers import mathematics as M

EN, DOT, MINUS = "–", "·", "−"
A = "3 + 5"


def read(text: str):
    """(status, the steps read) of a solution text."""
    r = M.verify_calc_chain({"solution_text": text})
    return r.status, (r.data or {}).get("chain")


def equations(text: str):
    return [(left, result) for _start, _end, left, result in M._Inline(text).equations()]


def L(*lines: str) -> str:
    return "\n".join(lines)


# ---------------------------------------------------------------- one equation a line
LINES = [
    (L("3 + 5 = 8", "4 + 4 = 8"), "CONFIRMED", ["3 + 5=8", "4 + 4=8"]),
    (L("3 + 5 = 8", "4 + 4 = 9"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),               # was confirmed
    (L("3 + 5 = 9", "4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("3 + 5 = 8", "4 + 4 = 8", "2 * 6 = 12"), "CONFIRMED", ["3 + 5=8", "4 + 4=8", "2 * 6=12"]),
    (L("3 + 5 = 8", "4 + 4 = 8", "2 * 6 = 13"), "MISMATCH", ["3 + 5=8", "4 + 4=8", "2 * 6=13"]),
    (L("3 + 5 = 8", "4 + 4 = 9", "2 * 6 = 12"), "MISMATCH", ["3 + 5=8", "4 + 4=9", "2 * 6=12"]),
    (L("(3 + 5) * 2 = 16", "(4 + 4) / 2 = 5"), "MISMATCH", ["(3 + 5) * 2=16", "(4 + 4) / 2=5"]),
    (L("2^3 + 5 = 13", "2^3 + 5 = 8"), "MISMATCH", ["2^3 + 5=13", "2^3 + 5=8"]),
    (L("3 + 5 = 8", "", "4 + 4 = 9"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    (L("3 + 5 = 8 ", "  4 + 4 = 9"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    ("3 + 5 = 8\r\n4 + 4 = 9", "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    (L("Total 12", "12 - 4 = 9"), "MISMATCH", ["12 - 4=9"]),                          # was not graded
    (L("She has 12", "12 - 4 = 8"), "CONFIRMED", ["12 - 4=8"]),
    (L("3 + 5 = 8", "1/2 + 2 = 3"), "MISMATCH", ["3 + 5=8", "1/2 + 2=3"]),            # the fraction opens a line
    (L("3 + 5 = 9", "1/2 + 2 = 2.5"), "MISMATCH", ["3 + 5=9", "1/2 + 2=2.5"]),
    (L("$3 + $5 = $8", "$4 + $4 = $9"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    (L("(3 + 5) = 8", "(4 + 4) = 9"), "MISMATCH", ["(3 + 5)=8", "(4 + 4)=9"]),
    (L("3 + 5 = (8)", "4 + 4 = 9"), "MISMATCH", ["4 + 4=9"]),
    # read as they were
    (L("3 + 5 = 8 apples", "4 + 4 = 9 pears"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    (L("3 + 5 = 8.", "4 + 4 = 9."), "MISMATCH", ["3 + 5=8.", "4 + 4=9."]),
    (L("First, 3 + 5 = 8", "Then 4 + 4 = 9"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    (L("Step 1: 3 + 5 = 8", "Step 2: 4 + 4 = 9"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    (L("1. 3 + 5 = 8", "2. 4 + 4 = 9"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    (L("1. 3 + 5 = 9", "2. 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
]

# ---------------------------------------------------------------- a bulleted list
LISTS = [
    (L("- 3 + 5 = 8", "- 4 + 4 = 8"), "CONFIRMED", ["3 + 5=8", "4 + 4=8"]),
    (L("- 3 + 5 = 9", "- 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),            # was confirmed
    (L("- 3 + 5 = 8", "- 4 + 4 = 9"), "MISMATCH", ["3 + 5=8", "4 + 4=9"]),
    (L("* 3 + 5 = 9", "* 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("+ 3 + 5 = 9", "+ 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L(f"{EN} 3 + 5 = 9", f"{EN} 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L(f"{DOT} 3 + 5 = 9", f"{DOT} 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("- 3 + 5 = 9", "- 4 + 4 = 8", "- 2 * 6 = 12"), "MISMATCH", ["3 + 5=9", "4 + 4=8", "2 * 6=12"]),
    (L("- 3 + 5 = 8", "- 4 + 4 = 9", "- 2 * 6 = 12"), "MISMATCH", ["3 + 5=8", "4 + 4=9", "2 * 6=12"]),
    (L("  - 3 + 5 = 9", "  - 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("-\t3 + 5 = 9", "-\t4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("Steps:", "- 3 + 5 = 9", "- 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("- 3 + 5 = 9", "", "- 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    ("- 3 + 5 = 9\r\n- 4 + 4 = 8", "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("- She has 12", "- 12 - 4 = 9"), "MISMATCH", ["12 - 4=9"]),                    # was one unreadable expression
    (L("- She has 12", "- 12 - 4 = 8"), "CONFIRMED", ["12 - 4=8"]),
    (L("- First 3 + 5 = 9", "- then 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("- -3 + 5 = 2", "- -4 + 6 = 3"), "MISMATCH", ["-3 + 5=2", "-4 + 6=3"]),
    (L("- **Step 1:** 3 + 5 = 9", "- **Step 2:** 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    # a list under a line that is no item of it: the line after the bullet shows the list
    (L("6 + 6 = 13", "- 3 + 5 = 8", "- 4 + 4 = 8"), "MISMATCH", ["6 + 6=13", "3 + 5=8", "4 + 4=8"]),
    (L("Total items: 12", "- 12 - 4 = 9 remain", "- 8 / 2 = 4 each"), "MISMATCH", ["12 - 4=9", "8 / 2=4"]),
    # a mark with words after it, and a full stop before a bullet, carry nothing on
    (L("3 + 5 = 9", "- then 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("3 + 5 = 9.", "- 4 + 4 = 8"), "MISMATCH", ["3 + 5=9.", "4 + 4=8"]),
    (L("3 + 5 = 9", "**Step 2:** 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("3 + 5 = 9", "*Step 2* 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("3 + 5 = 9!", "- 4 + 4 = 8"), "MISMATCH", ["3 + 5=9", "4 + 4=8"]),
    (L("6 + 6 = 13", "  - 3 + 5 = 8", "  - 4 + 4 = 8"), "MISMATCH", ["6 + 6=13", "3 + 5=8", "4 + 4=8"]),
    (L("12", "-", "3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),     # a sign alone on its line is a rule, and separates
    ("*3 + 5 = 18", "MISMATCH", ["3 + 5=18"]),               # a mark that opens the text carries nothing on
]

# ---------------------------------------------------------------- a line break that separates
SEPARATE = [
    (L("**Step 1:**", "3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),
    (L("Step one -", "3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),
    (L("-", "3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),
    (L("---", "3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),
    (L("10 -", "", "3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),                             # a blank line
    (L("The box", "3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),
    (L("Total: 12.", "- 3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),
    (L("3 + 5 = 9.", "-3 + 5 = 2"), "MISMATCH", ["3 + 5=9.", "-3 + 5=2"]),
    (L("12 apples", "- 3 + 5 = 9"), "MISMATCH", ["3 + 5=9"]),
    (L("6 + 6 = 13", "", "- 3 + 5 = 8"), "MISMATCH", ["6 + 6=13", "3 + 5=8"]),
    (L("3 + 5 = 9", "", "/ 2 = 4"), "MISMATCH", ["3 + 5=9"]),
]


# ---------------------------------------------------------------- a result before a comma
COMMAS = [
    ("5 + 1 = 7, so 7 + 1 = 8", "MISMATCH", ["5 + 1=7", "7 + 1=8"]),                 # was confirmed by its second half
    ("5 + 1 = 6, so 6 + 1 = 7", "CONFIRMED", ["5 + 1=6", "6 + 1=7"]),
    ("5 + 1 = 7, 7 + 1 = 8", "MISMATCH", ["5 + 1=7", "7 + 1=8"]),
    ("5 + 1 = 7, and 7 + 1 = 8", "MISMATCH", ["5 + 1=7", "7 + 1=8"]),
    ("First 5 + 1 = 7, then 7 + 1 = 8.", "MISMATCH", ["5 + 1=7", "7 + 1=8."]),
    (L("5 + 1 = 7,", "7 + 1 = 8"), "MISMATCH", ["5 + 1=7", "7 + 1=8"]),
    (L("5 + 1 = 6,", "6 + 1 = 8,", "8 + 1 = 9."), "MISMATCH", ["5 + 1=6", "6 + 1=8", "8 + 1=9."]),
    (L("- 5 + 1 = 7,", "- 7 + 1 = 8"), "MISMATCH", ["5 + 1=7", "7 + 1=8"]),
    (L("- 5 + 1 = 6,", "- 6 + 1 = 7"), "CONFIRMED", ["5 + 1=6", "6 + 1=7"]),
    ("5 + 1 = 7,\r\n7 + 1 = 8", "MISMATCH", ["5 + 1=7", "7 + 1=8"]),
    ("2.5 + 10 = 12.5.", "CONFIRMED", ["2.5 + 10=12.5"]),
    ("2.5 + 10 = 13.5.", "MISMATCH", ["2.5 + 10=13.5"]),                              # was not graded
    (L("2.5 + 10 = 13.5.", "4 + 4 = 8"), "MISMATCH", ["2.5 + 10=13.5", "4 + 4=8"]),
    ("2.5 + 10 = 13.5, so", "MISMATCH", ["2.5 + 10=13.5"]),
    ("1,000 + 1 = 1,002, so far", "MISMATCH", ["1000 + 1=1002"]),
    ("1,000 + 1 = 1,001, so far", "CONFIRMED", ["1000 + 1=1001"]),
    ("3 + 5 = 9... and so on", "MISMATCH", ["3 + 5=9"]),
    ("3 + 5 = $9, then", "MISMATCH", ["3 + 5=9"]),
    ("3 + 5 = 9.", "MISMATCH", ["3 + 5=9."]),                                        # one full stop, as it was written
    ("3 + 5 = 8.", "CONFIRMED", ["3 + 5=8."]),
]


@pytest.mark.parametrize("text,status,chain", LINES + LISTS + SEPARATE + COMMAS)
def test_every_line_is_graded(text, status, chain):
    assert read(text) == (status, chain)


@pytest.mark.parametrize("written,number", [
    ("8", "8"), ("8.", "8."), ("8,", "8"), ("12.5", "12.5"), ("12.5.", "12.5"), ("12.5,", "12.5"), ("8.,", "8"),
    ("8,.", "8"), ("8...", "8"), ("8,,", "8"), ("1,000", "1000"), ("1,000,", "1000"), ("1,000.", "1000."),
    ("1,000.50.", "1000.50"), ("$8,", "8"), ("9,5", "9,5"), ("1.2.3", "1.2.3"), ("0.5.", "0.5"), ("10.", "10."),
])
def test_a_result_is_the_number_and_the_comma_is_the_sentences(written, number):
    assert M._inline_result(written) == number


@pytest.mark.parametrize("text", ["3 + 5 = 9,5", "3 + 5 = 1.2.3", "3 + 5 = 8,5 or so"])
def test_a_result_that_is_no_number_is_still_not_graded(text):
    """A decimal comma to one reader, a list to another; a version number. No verdict."""
    assert read(text)[0] == "NOT_APPLICABLE"


# ---------------------------------------------------------------- one expression on two lines
# No line of these is an equation of its own, or it cannot be told. Graded line by line, each could be confirmed
# by a part of it; seven of the first fifteen were given a verdict.
WRAPPED = [
    L("10 -", "3 + 5 = 8"), L("10", "/2 + 5 = 7"), L("2 *", "3 + 5 = 8"), L("2 x", "3 + 5 = 8"),
    L("6 + 6 = 12", "- 3 + 5 = 8"), L("6 + 6 = 12", "-3 + 5 = 8"), L("6 + 6 = 12", "+ 3 + 5 = 8"),
    L("6 + 6 = 12", "*3 + 5 = 8"), L("Total 12", "- 3 + 5 = 8"), L("3 + 5 = 4", "+ 4"), L("3 + 5 = 10", "- 2 = 8"),
    L("3 + 5 = 8", "/ 2 = 4"), L(f"10 {MINUS}", "3 + 5 = 8"), L("3 + 5 = 8*", "4 + 4 = 8"), L("pi *", "3 + 5 = 8"),
    L("10 -  ", "  3 + 5 = 8"), "10 -\r\n3 + 5 = 8", L("6 + 6 = 12", f"{EN} 3 + 5 = 8"), L("(4 + 2)", "- 3 + 5 = 8"),
    L("50%", "- 3 + 5 = 8"), L("6 + 6 = 12", "* 3 + 5 = 8"), L("3 + 5 = 8**", "4 + 4 = 8"), L("6 + 6 = 12", "^2 + 5 = 8"),
    # signs one under another: a list of signed lines to one reader, a running sum to another
    L("-3 + 5 = 2", "-4 + 6 = 2"),
    # two marks are no list
    L("6 + 6 = 12", "- 3 + 5 = 8", "* 4 + 4 = 9"), L("- 3 + 5 = 8", "* 4 + 4 = 9"), L("* 3 + 5 = 8", "- 4 + 4 = 9"),
]


@pytest.mark.parametrize("text", WRAPPED)
def test_one_expression_on_two_lines_is_not_graded_by_either(text):
    assert read(text)[0] == "NOT_APPLICABLE"


def test_a_line_left_alone_takes_no_other_line_with_it():
    assert read(L("3 + 5 = 9", "", "10 -", "3 + 5 = 8")) == ("MISMATCH", ["3 + 5=9"])
    assert read(L("10 -", "3 + 5 = 8", "", "4 + 4 = 9")) == ("MISMATCH", ["4 + 4=9"])
    assert read(L("6 + 6 = 12", "- 3 + 5 = 8", "", "4 + 4 = 8")) == ("CONFIRMED", ["4 + 4=8"])
    assert read(L("6 + 6 = 12", "- 3 + 5 = 8", "* 4 + 4 = 9", "", "2 * 6 = 13")) == ("MISMATCH", ["2 * 6=13"])
    assert read(L("- 3 + 5 = 9", "- 4 + 4 = 8", "", "10 -", "3 + 5 = 8")) == ("MISMATCH", ["3 + 5=9", "4 + 4=8"])


# ---------------------------------------------------------------- a left side is read on one line
def test_a_left_side_does_not_run_over_a_line_break():
    assert equations(L("Total 12", "- 12 - 4 = 8")) == [("12 - 4", "8")]
    assert equations(L("10 -", "3 + 5 = 8")) == [("3 + 5", "8")]            # found, and left alone by joined()
    assert equations(L("10", "- 3 + 5 = 8")) == [("3 + 5", "8")]
    assert equations(L("(3 +", "5) * 2 = 16")) == []
    assert equations(L("2 x", "3 = 6")) == [] and equations(L("2 **", "3 = 8")) == []
    assert equations("3 + 5 = 8\r\n4 + 4 = 9") == [("3 + 5", "8"), ("4 + 4", "9")]
    assert equations("3 +\t5 = 8") == [("3 +\t5", "8")] and equations("3 + 5 = 8") == [("3 + 5", "8")]
    # the equals sign may stand on either side of a line break, as it could
    assert equations(L("3 + 5 =", "8")) == [("3 + 5", "8")] and equations(L("3 + 5", "= 8")) == [("3 + 5", "8")]


# ---------------------------------------------------------------- the parts
CARRIED = [
    # (text, where the sign stands, carries on the line before)
    (L("12", "- 3 + 5 = 8"), 3, True),
    (L("- 12", "- 3 + 5 = 8"), 5, False),                    # the line before opens with the same sign: a list
    (L("12", "- 3 + 5 = 8", "- 4 + 4 = 8"), 3, False),        # the line after does
    (L("12", "- 3 + 5 = 8", "* 4 + 4 = 8"), 3, True),         # another sign is no list
    (L("12", "- 3 + 5 = 8", "-4 + 4 = 8"), 3, True),          # no blank after it: no item
    (L("12", "- 3 + 5 = 8", "", "- 4 + 4 = 8"), 3, True),     # the line after is blank
    (L("* 12", "- 3 + 5 = 8"), 5, True),
    (L("-12", "- 3 + 5 = 8"), 4, True),
    (L("12.", "- 3 + 5 = 8"), 4, False),                     # a full stop ends it
    (L("twelve", "- 3 + 5 = 8"), 7, False),                  # a word
    (L("12", "", "- 3 + 5 = 8"), 4, False),                  # a blank line
    ("- 3 + 5 = 8", 0, False),                               # the first line
    (L("12", "- then 3 + 5 = 8"), 3, False),                 # no term after the sign
    (L("12", "-- 3 + 5 = 8"), 3, False),
    (L("12", "-"), 3, False),
    (L("12", "-", "3 + 5 = 8"), 3, False),                   # the term on the next line is not this sign's
    (L("12", "- ", "3 + 5 = 8"), 3, False),
    ("-3 + 5 = 12", 0, False), ("*3 + 5 = 18", 0, False),     # the first line carries nothing on
    (L("12", "  - 3 + 5 = 8", "  - 4 + 4 = 8"), 5, False),   # the line after is an item, set in as this one is
    (L("12", "- 3 + 5 = 8", "    - 4 + 4 = 8"), 3, False),
    (L("12", "-3 + 5 = 8"), 3, True),                        # written onto the term
    (L("- 12", "-3 + 5 = 8"), 5, True),
    (L("(12)", "- 3 + 5 = 8"), 5, True), (L("50%", "- 3 + 5 = 8"), 4, True),
    (L("[4]", "- 3"), 4, True), (L("{4}", "- 3"), 4, True),
    (L("8!", "- 3 + 5 = 8"), 3, False), (L("| 12 |", "- 3 + 5 = 8"), 7, False),
    (L("12  ", "  - 3 + 5 = 8"), 7, True),
    (L("  - 12", "  - 3 + 5 = 8"), 9, False),
    ("12\r\n- 3 + 5 = 8", 4, True), ("- 12\r\n- 3 + 5 = 8", 6, False),
    (L("12", "* 3 + 5 = 8"), 3, True), (L("12", "+ 3"), 3, True), (L("12", f"{EN} 3"), 3, True), (L("12", f"{DOT} 3"), 3, True),
    (L("* 12", "* 3 + 5 = 8"), 5, False), (L(f"{DOT} 12", f"{DOT} 3"), 5, False),
    (L("12", "-\t3 + 5 = 8", "-\t4 + 4 = 8"), 3, False),
    (L("12", "- $3 + 5 = 8"), 3, True), (L("12", "- (3 + 5) = 8"), 3, True), (L("12", "- -3 + 5 = 2"), 3, True),
    (L("12", "*3 + 5 = 8"), 3, True), (L("* 12", "*3 + 5 = 8"), 5, True),
]


@pytest.mark.parametrize("text,mark,carried", CARRIED)
def test_which_sign_carries_on_the_line_before(text, mark, carried):
    assert text[mark] in M._INLINE_BULLETS and not text[text.rfind("\n", 0, mark) + 1:mark].strip()
    assert M._Inline(text)._carried(mark) is carried


RESULTS = [
    # (text, whether the first equation's result is no result because more arithmetic follows it)
    ("3 + 5 = 8", False), ("3 + 5 = 8 apples", False), ("3 + 5 = 8 - 2", True), ("3 + 5 = 8^2", True),
    (L("3 + 5 = 8", "/ 2 = 4"), True), (L("3 + 5 = 8", "^2"), True), (L("3 + 5 = 8", "x 2 = 16"), True),
    (L("3 + 5 = 8", f"{MINUS} 2 = 6"), True),
    (L("3 + 5 = 8", "", "/ 2 = 4"), False), (L("3 + 5 = 8", "", "- 4 + 4 = 8"), False),          # a blank line
    # a sign that opens no item of a list carries on whatever follows it, as it did
    (L("3 + 5 = 8", "/ two"), True), (L("3 + 5 = 8", "^two"), True), (L("3 + 5 = 8.", "/ 2 = 4"), True),
    (L("3 + 5 = 8", "- 4 + 4 = 8"), True),
    (L("- 3 + 5 = 8", "- 4 + 4 = 8"), False),
    (L("3 + 5 = 8", "- 4 + 4 = 8", "- 2 * 6 = 12"), False),
    (L("3 + 5 = 8", "- then 4 + 4 = 8"), False),
    (L("3 + 5 = 8.", "- 4 + 4 = 8"), False),
    (L("3 + 5 = 8", "-4 + 4 = 8"), True),
    (L("3 + 5 = 8", "**Step 2:** 4 + 4 = 8"), False), (L("3 + 5 = 8", "*Step 2* 4 + 4 = 8"), False),
    (L("3 + 5 = 8", "+ 4"), True), (L("3 + 5 = 8", "+ tax"), False),
    (L("3 + 5 = 8 ", "  - 4 + 4 = 8"), True), ("3 + 5 = 8\r\n- 4 + 4 = 8", True), ("- 3 + 5 = 8\r\n- 4 + 4 = 8", False),
    (L("3 + 5 = 8", f"{EN} that is all"), False), (L("3 + 5 = 8", f"{EN} 4 + 4 = 8"), True),
    (L(f"{EN} 3 + 5 = 8", f"{EN} 4 + 4 = 8"), False), (L(f"{DOT} 3 + 5 = 8", f"{DOT} 4 + 4 = 8"), False),
    (L("3 + 5 = 8", "4 + 4 = 8"), False), (L("3 + 5 = 8", "1/2 + 2 = 2.5"), False),
]


@pytest.mark.parametrize("text,carries", RESULTS)
def test_which_result_is_carried_on(text, carries):
    _start, end, left, _result = next(M._Inline(text).equations())
    assert left == A
    assert M._Inline(text).carries_on(end) is carries


JOINS = [
    # (text, the left side, joined to what ends the line before)
    (L("10 -", "3 + 5 = 8"), A, True), (L("10 -", "", "3 + 5 = 8"), A, False), (L("10 -  ", "  3 + 5 = 8"), A, True),
    ("10 -\r\n3 + 5 = 8", A, True), (L("10 /", "3 + 5 = 8"), A, True), (L("10 ^", "3 + 5 = 8"), A, True),
    (L(f"10 {MINUS}", "3 + 5 = 8"), A, True), (L("pi x", "3 + 5 = 8"), A, True), (L("2 x", "3 + 5 = 8"), A, True),
    (L("pi *", "3 + 5 = 8"), A, True), (L("bold**", "3 + 5 = 8"), A, True), (L("/", "3 + 5 = 8"), A, True),
    (L("Step one -", "3 + 5 = 8"), A, False),               # a dash after a word, as on one line
    (L("**Step 1:**", "3 + 5 = 8"), A, False),              # a closing mark
    (L("*Step 1*", "3 + 5 = 8"), A, False),
    (L("The box", "3 + 5 = 8"), A, False), (L("12", "3 + 5 = 8"), A, False), (L("12.", "3 + 5 = 8"), A, False),
    (L("-", "3 + 5 = 8"), A, False), (L("---", "3 + 5 = 8"), A, False), (L("*", "3 + 5 = 8"), A, False),
    ("3 + 5 = 8 apples +.", A, False), ("3 + 5 = 8 or 4 -.", A, False),     # the first line has no line before it
    (L("12", "-", "3 + 5 = 8"), A, False),
    # a sign that opens a line: a minus that carries on the line before where that line ends in an operand
    (L("12", "-3 + 5 = 8"), "-3 + 5", True), (L("12.", "-3 + 5 = 8"), "-3 + 5", False),
    (L("12", "", "-3 + 5 = 8"), "-3 + 5", False), ("-3 + 5 = 8", "-3 + 5", False),
    (L("twelve", "-3 + 5 = 8"), "-3 + 5", False), (L("10 *", "-3 + 5 = 8"), "-3 + 5", True),
    # a bullet that opens a line
    (L("12", "- 3 + 5 = 8"), A, True), (L("- 12", "- 3 + 5 = 8"), A, False), (L("twelve", "- 3 + 5 = 8"), A, False),
    (L("12", "- 3 + 5 = 8", "- 4 + 4 = 9"), A, False), (L("12", "*3 + 5 = 8"), A, True), (L("ten", "*3 + 5 = 8"), A, False),
    (L("12", "+3 + 5 = 8"), A, True), (L("12", "", "- 3 + 5 = 8"), A, False),
]


@pytest.mark.parametrize("text,left,joined", JOINS)
def test_what_ends_the_line_before_may_join_it_to_this_one(text, left, joined):
    assert text.count(left) == 1
    assert (left, "8") in equations(text)
    assert M._Inline(text).joined(text.index(left)) is joined


def test_the_rules_that_leave_a_line_alone_look_at_that_line():
    """A mixed number, a coefficient and a fraction are on one line: they were looked for across the line break."""
    assert read("1 1/2 + 2 = 3")[0] == "NOT_APPLICABLE" and read("(1/2) 278 + 1 = 140")[0] == "NOT_APPLICABLE"
    assert read("3 + 4 = 7/2")[0] == "NOT_APPLICABLE" and read("3 + 4 = 3 1/2")[0] == "NOT_APPLICABLE"
    assert read(L("1", "1/2 + 2 = 2.5")) == ("CONFIRMED", ["1/2 + 2=2.5"])
    assert read(L("(1/2)", "278 + 1 = 279")) == ("CONFIRMED", ["278 + 1=279"])
    assert read(L("3 + 4 = 7", "3 1/2 + 1 = 4.5"))[1] == ["3 + 4=7"]              # the second line is the mixed number
    assert M._FRACTION_TAIL.match("8 /2", 1) and M._FRACTION_TAIL.match("8 1/2", 1) and M._FRACTION_TAIL.match("8/ 2", 1)
    assert not M._FRACTION_TAIL.match("8\n/2", 1) and not M._FRACTION_TAIL.match("8\n1/2", 1)


# ---------------------------------------------------------------- against exact arithmetic, line by line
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
    """(an equation, whether it is true): whole numbers joined by + - *, a group now and then, no negative value."""
    while True:
        terms = [str(rng.randint(1, 30)) for _ in range(rng.randint(2, 4))]
        ops = [rng.choice(["+", "-", "*"]) for _ in terms[1:]]
        left = terms[0]
        for i, (op, term) in enumerate(zip(ops, terms[1:])):
            left = f"({left} {op} {term})" if i == 0 and len(terms) > 2 and rng.random() < 0.3 else f"{left} {op} {term}"
        value = _exact(left)
        if value < 0:
            continue
        true = rng.random() < 0.7
        return f"{left} = {value if true else value + rng.choice([1, 2, 5])}", true


def _solution(rng: random.Random):
    layout = rng.choice(["plain", "plain", "bullets", "bullets", "numbered", "sentences", "spaced", "header", "one line"])
    made = [_equation(rng) for _ in range(rng.randint(2, 5))]
    if layout == "one line":
        text = made[0][0]
        for eq, _true in made[1:]:
            text += rng.choice([", so ", ", then ", "; ", " and "]) + eq
        return text, [eq for eq, _true in made], [true for _eq, true in made]
    mark = rng.choice(["-", "*", "+", EN, DOT])
    lines = []
    for i, (eq, _true) in enumerate(made):
        end = rng.choice(["", "", ".", ",", ";", " apples", " in all"])
        opens = {"bullets": f"{mark} ", "numbered": f"{i + 1}. ", "sentences": rng.choice(["So ", "Then ", "Next, "])}.get(layout, "")
        lines.append(opens + eq + end)
    text = ("\n\n" if layout == "spaced" else "\n").join(lines)
    return ("Working:\n" + text if layout == "header" else text), lines, [true for _eq, true in made]


def test_a_solution_is_read_as_its_lines_are_read_one_by_one():
    """400 generated solutions of two to five equations: one a line (plain, bulleted, numbered, in sentences,
    spaced out, under a heading, ending in nothing, a full stop, a comma, a semicolon or a word) or run together
    in one sentence. Every equation is graded, the steps are those of the equations read alone, and the solution
    is confirmed only where every one is true."""
    rng = random.Random(20261206)
    false_ones = 0
    for _ in range(400):
        text, lines, true = _solution(rng)
        steps, seen = [], set()
        for line in lines:
            status, chain = read(line)
            assert status in ("CONFIRMED", "MISMATCH") and len(chain) == 1, line
            if chain[0] not in seen:
                seen.add(chain[0])
                steps.append(chain[0])
        assert read(text) == ("CONFIRMED" if all(true) else "MISMATCH", steps), text
        false_ones += not all(true)
    assert false_ones > 150


# ---------------------------------------------------------------- what many lines cost
def test_many_lines_are_read_in_time():
    """Measured 2026-12-05: 0.02 s for the 3,000 equations of these 4,000 lines. Each rule looks at one line
    or two, never at the whole text again."""
    lines = []
    for i in range(1000):
        lines += [f"- {i} + 1 = {i + 1}", f"{i} * 2 = {2 * i}.", f"Step {i} -", f"{i} + 3 = {i + 3}"]
    text = "\n".join(lines)
    started = time.perf_counter()
    inline = M._Inline(text)
    found = [(inline.joined(start), inline.carries_on(end)) for start, end, _left, _result in inline.equations()]
    assert time.perf_counter() - started < 5.0
    assert len(found) == 3000
