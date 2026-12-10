"""EACH SIDE WHOLE, OR NOTHING (2026-12-04, the owner's yes to "an expression on the right of the equals sign is
read whole").

The plain reader (verify's `claim`, and audit) took an arithmetic claim as "<expr> <verb> <number>": right of the
verb it took one number and dropped the rest. So "2 + 2 = 1 + 3" was checked as "2 + 2 = 1" and called BROKEN, and
"2 + 2 = 4 + 1" was checked as "2 + 2 = 4" and its true piece confirmed. The same equality sent as a packet
(mode: equality) was always judged right. Only the reader cut it.

Measured on main over two sets of sentences, the first written before the change and the second after its design
and before its code: 37 of 76 and 49 of 101 came back with a wrong verdict or a raise. After: 1 of 76 and 2 of
101, the three named at the foot of this file.

What is pinned here:
  * each side of the verb is read whole, and both go to the one equality check;
  * one signed number on the right is the claimed value exactly as before;
  * a piece of an equation is not the equation: where either side goes on with something the grammar does not
    read, nothing is taken and no verdict is given;
  * what was read before the change is still read;
  * a division before a bracket no longer raises.
"""
from __future__ import annotations

import random

import pytest

from concordance_core.audit import audit, extract
from concordance_core.config import EngineConfig
from concordance_core.mcp import server as S

C = EngineConfig()
LABELS = ("sum", "product", "quotient", "arith_words", "expression")
VERDICTS = ("HOLDS", "BROKEN")


def took(text):
    return [(s["extractor"], s["spec"]["params"]["expr_a"], s["spec"]["params"]["expr_b"])
            for s in extract(text) if s["extractor"] in LABELS]


def sides(text):
    return [(a, b) for _label, a, b in took(text)]


def plain(claim):
    return S._call_tool("verify", {"claim": claim, "seal": False}, C)["verdict"]


def packet(a, b):
    return S._call_tool("verify", {"mode": "equality", "params": {"expr_a": a, "expr_b": b}, "seal": False}, C)["verdict"]


# ── each side whole ─────────────────────────────────────────────────────────────────────────────────────────────
TRUE = [
    ("2 + 2 = 1 + 3", "2 + 2", "1 + 3"),
    ("6 * 4 = 8 * 3", "6 * 4", "8 * 3"),
    ("12 * 300 * 7 = 420 * 60", "12 * 300 * 7", "420 * 60"),
    ("100 / 4 = 5 * 5", "100 / 4", "5 * 5"),
    ("9 - 4 = 2 + 3", "9 - 4", "2 + 3"),
    ("0.5 + 0.25 = 3 / 4", "0.5 + 0.25", "3 / 4"),
    ("0.1 + 0.2 = 0.3 + 0", "0.1 + 0.2", "0.3 + 0"),
    ("2 + 2 = (1 + 3)", "2 + 2", "( 1 + 3 )"),
    ("2 + 2 = (4)", "2 + 2", "( 4 )"),
    ("2 + 2 = -(1 - 5)", "2 + 2", "- ( 1 - 5 )"),
    ("2 plus 2 equals 1 plus 3", "2 + 2", "1 + 3"),
    ("3 times 4 equals 2 times 6", "3 * 4", "2 * 6"),
    ("64 mod 9 is 10 mod 9", "64 % 9", "10 % 9"),
    ("8 / (2 + 2) = 1 + 1", "8 / ( 2 + 2 )", "1 + 1"),
    ("2 - 5 = -3 + 0", "2 - 5", "- 3 + 0"),
    ("-3 + 5 = 4 - 2", "- 3 + 5", "4 - 2"),
    ("12 / 4 = 9 / 3", "12 / 4", "9 / 3"),
    ("2 + 3 * 4 = 7 * 2", "2 + 3 * 4", "7 * 2"),
    ("(2 + 3) * 4 = 10 + 10", "( 2 + 3 ) * 4", "10 + 10"),
    ("1/2 + 1/4 = 3/4", "1 / 2 + 1 / 4", "3 / 4"),
    ("3 x 4 = 2 x 6", "3 * 4", "2 * 6"),
    ("$5 + $5 = 2 x $5", "5 + 5", "2 * 5"),
    ("1,000 + 24 = 256 * 4", "1000 + 24", "256 * 4"),
]
FALSE = [
    ("2 + 2 = 1 + 4", "2 + 2", "1 + 4"),
    ("6 * 4 = 8 * 4", "6 * 4", "8 * 4"),
    ("12 / 4 = 9 / 4", "12 / 4", "9 / 4"),
    ("2 + 2 = (1 + 4)", "2 + 2", "( 1 + 4 )"),
    ("1/2 + 1/4 = 2/3", "1 / 2 + 1 / 4", "2 / 3"),
    ("2 + 2 = 1 + 3 + 1", "2 + 2", "1 + 3 + 1"),
    # the first number on the right is the left side's value, so the cut piece was true and came back confirmed
    ("2 + 2 = 4 + 1", "2 + 2", "4 + 1"),
    ("6 * 4 = 24 * 2", "6 * 4", "24 * 2"),
    ("7 * 6 = 42 + 5", "7 * 6", "42 + 5"),
    ("9 - 4 = 5 - 1", "9 - 4", "5 - 1"),
    ("2 plus 2 equals 4 plus 1", "2 + 2", "4 + 1"),
    ("0.1 + 0.2 = 0.3 + 0.1", "0.1 + 0.2", "0.3 + 0.1"),
]


@pytest.mark.parametrize("claim,a,b", TRUE, ids=[t[0] for t in TRUE])
def test_a_true_equality_with_an_expression_on_the_right_holds(claim, a, b):
    assert sides(claim) == [(a, b)]
    assert plain(claim) == "HOLDS"
    assert audit(claim + ".", C, seal=False)["verdict"] == "HOLDS"
    assert packet(a, b) == "HOLDS"                      # the reader sends what a caller would have sent by hand


@pytest.mark.parametrize("claim,a,b", FALSE, ids=[t[0] for t in FALSE])
def test_a_false_one_is_broken(claim, a, b):
    assert sides(claim) == [(a, b)]
    assert plain(claim) == "BROKEN"
    assert audit(claim + ".", C, seal=False)["verdict"] == "BROKEN"
    assert packet(a, b) == "BROKEN"


def _side(rng):
    """A sum of products over small whole numbers, as text, and its value worked out here in Python."""
    text, value = "", 0
    for n in range(rng.randint(1, 3)):
        factors = [rng.randint(0, 12) for _ in range(rng.randint(1, 2))]
        if rng.random() < 0.25:
            p, q = rng.randint(0, 9), rng.randint(0, 9)
            term, tv = f"({p} + {q})", p + q
        else:
            term, tv = str(factors[0]), factors[0]
        for f in factors[1:]:
            term, tv = f"{term} * {f}", tv * f
        sign = 1 if n == 0 or rng.random() < 0.6 else -1
        text = term if n == 0 else f"{text} {'+' if sign > 0 else '-'} {term}"
        value += sign * tv
    return text, value


def _equalities():
    """60 true and 60 false equalities with an expression on each side. The truth is Python's arithmetic."""
    rng, out = random.Random(20261204), []
    while len(out) < 120:
        left, lv = _side(rng)
        right, rv = _side(rng)
        if not any(op in left for op in "+-*") or not any(op in right for op in "+-*"):
            continue
        if len(out) % 2 == 0:                                  # make it true: close the gap with one more term
            gap = lv - rv
            right, rv = f"{right} {'+' if gap >= 0 else '-'} {abs(gap)}", lv
        elif lv == rv:
            continue
        out.append((f"{left} = {right}", lv == rv))
    return out


EQUALITIES = _equalities()


def test_the_generated_set_is_half_true_and_half_false():
    assert sum(t for _c, t in EQUALITIES) == 60 and len({c for c, _t in EQUALITIES}) > 110


@pytest.mark.parametrize("claim,true", EQUALITIES, ids=[c for c, _t in EQUALITIES])
def test_generated_equalities_get_the_verdict_arithmetic_gives(claim, true):
    assert plain(claim) == ("HOLDS" if true else "BROKEN")


def test_the_label_is_the_left_sides_and_the_claim_is_taken_once():
    assert took("2 + 2 = 2 * 2") == [("sum", "2 + 2", "2 * 2")]
    assert took("2 * 2 = 2 + 2") == [("product", "2 * 2", "2 + 2")]
    assert took("8 / 2 = 2 + 2") == [("quotient", "8 / 2", "2 + 2")]
    assert took("2 plus 2 equals 8 / 2") == [("arith_words", "2 + 2", "8 / 2")]
    assert took("2 + 3 * 4 = 7 + 7") == [("expression", "2 + 3 * 4", "7 + 7")]


def test_the_quote_is_the_whole_claim_and_nothing_of_it_is_left_unchecked():
    got = [s for s in extract("so 2 + 2 = 1 + 3 they say") if s["extractor"] in LABELS]
    assert [s["claim"] for s in got] == ["2 + 2 = 1 + 3"]
    assert "claimed_literal" not in got[0]["spec"]["params"]       # two expressions: neither is a rounded literal
    r = audit("2 + 2 = 4 + 1.", C, seal=False)
    assert r["verdict"] == "BROKEN" and r["coverage"]["checked"] == ["2 + 2 = 4 + 1"]
    assert r["coverage"]["unchecked_text"] == []                   # before: "2 + 2 = 4" confirmed, "+ 1" left over


# ── one number on the right: as before ──────────────────────────────────────────────────────────────────────────
def test_one_number_on_the_right_is_the_claimed_value_exactly_as_before():
    def spec(text):
        return [s["spec"] for s in extract(text) if s["extractor"] in LABELS]
    assert spec("2 + 2 = 4") == [{"mode": "equality", "params": {"expr_a": "2 + 2", "expr_b": "4", "claimed_literal": "4"}}]
    assert spec("2 - 5 = -3") == [{"mode": "equality", "params": {"expr_a": "2 - 5", "expr_b": "-3", "claimed_literal": "-3"}}]
    assert spec("500 / 7 = 71.4") == [{"mode": "equality", "params": {"expr_a": "500 / 7", "expr_b": "71.4",
                                                                     "claimed_literal": "71.4"}}]
    assert spec("$620 + $2,090 = $2,710") == [{"mode": "equality", "params": {"expr_a": "620 + 2090", "expr_b": "2710",
                                                                             "claimed_literal": "2710"}}]
    assert plain("500 / 7 = 71.4") == "HOLDS"                      # the literal still sets the rounding window
    assert plain("2 + 2 = 5") == "BROKEN" and plain("2 plus 2 is 4") == "HOLDS"


ONE, TWO = [("2 + 2", "4")], [("2 + 2", "4"), ("3 + 3", "6")]
KEPT = [
    ("2 + 2 = 4.", ONE),
    ("2 + 2 = 4 - obviously", ONE),                                # a dash in prose
    ("2 + 2 = 5 - obviously not", [("2 + 2", "5")]),
    ("2 + 2 = 4 - a classic", ONE),
    ("2 + 2 = 4 - I checked", ONE),
    ("$1,200 + $300 = $1,500/month", [("1200 + 300", "1500")]),    # a rate
    ("40 x $18.50 = $740/week", [("40 * 18.50", "740")]),
    ("40 x $18.50 = $740 /week", [("40 * 18.50", "740")]),
    ("40 + 60 = 100 percentage points", [("40 + 60", "100")]),     # not "percent": points add
    ("3 + 3 = 6 e4 was played", [("3 + 3", "6")]),                 # not "6e4"
    ("Answer - 2 + 2 = 4", ONE),                                   # a dash before the claim
    ("2 + 2 = 4 *\nand so on", ONE),                               # a star that ends its line multiplies nothing
    ("5 x 12 = 60 times a year", [("5 * 12", "60")]),              # "times" counts occurrences
    ("2 + 2 = 4 (1)", ONE),                                        # a note in brackets
    ("2 + 2 = 4 (see note 3)", ONE),
    ("2 + 2 = 4 (as everyone knows)", ONE),
    ("*2 + 2 = 4*", ONE),                                          # emphasis marks
    ("2 + 2 = 4 **(verified)**", ONE),
    ("in bold: 2 + 2 = 4** and on", ONE),
    ("2 + 2 = 4 *so they say*", ONE),
    ("3 x 4 = 12* (estimated)", [("3 * 4", "12")]),                # a note mark
    ("3 x 4 = 12* see below", [("3 * 4", "12")]),
    ("2 + 2 = 4!", ONE),
    ("2 + 2 = 4, and 3 + 3 = 6", TWO),
    ("2 + 2 = 4 and 3 + 3 = 6", TWO),
    ("2 + 2 = 4; 3 + 3 = 6", TWO),
    ("2 + 2 = 4 3 + 3 = 6", TWO),
    ("2 + 2 = 4\n3 + 3 = 6", TWO),
    ("2 + 2 = 4\n- 3 + 3 = 6", TWO),                               # a list mark opens the next line
    ("2 + 2 = 4\n* 3 + 3 = 6", TWO),
    ("2 + 2 = 4\n+ 3 + 3 = 6", TWO),
    ("Sums:\n+ 2 + 2 = 4\n+ 3 + 3 = 6", TWO),
    ("+ 2 + 2 = 4\n+ 3 + 3 = 6", TWO),                             # the list opens the text
    ("Sums:\r\n+ 2 + 2 = 4\r\n+ 3 + 3 = 6", TWO),
    ("* 2 + 2 = 4\n* 3 + 3 = 6", TWO),
    ("1. 2 + 2 = 4\n2. 3 + 3 = 6", TWO),
    ("2 + 2 =\n4", ONE),
    ("1,200 +\n300 = 1,500", [("1200 + 300", "1500")]),
    ("3 + 4 = 7 = 7", [("3 + 4", "7")]),
    ("2 + 2 = 4 = 2 * 2", ONE),
    ("The answer is 2 + 2 = 4", ONE),
    ("So we have 2 + 2 = 4", ONE),                                 # a word ending in e is not "1e3"
    ("(2 + 3) * 4 = 20", [("( 2 + 3 ) * 4", "20")]),
    ("Total (2 + 3) * 4 = 20", [("( 2 + 3 ) * 4", "20")]),
    ("8 x 5 = 40 hours = 1 week", [("8 * 5", "40")]),
    ("-2 + 2 = 0", [("- 2 + 2", "0")]),                            # a sign is still a sign
    ("Temp: -2 + 2 = 0", [("- 2 + 2", "0")]),
    ("so -2 + 2 = 0", [("- 2 + 2", "0")]),
]


@pytest.mark.parametrize("text,want", KEPT, ids=[repr(t[0]) for t in KEPT])
def test_what_was_read_before_is_still_read(text, want):
    assert sides(text) == want


def test_a_dash_opening_the_text_is_a_list_mark_like_the_dash_opening_any_other_line():
    # before, the first line of a dashed list was read "- 2 + 2 = 4" and called BROKEN; the second line never was
    assert sides("- 2 + 2 = 4\n- 3 + 3 = 6") == TWO
    assert plain("- 2 + 2 = 4\n- 3 + 3 = 6") == "HOLDS"


# ── a piece of an equation is not the equation ──────────────────────────────────────────────────────────────────
GOES_ON = [
    "2 + 6 = 2^3", "2 + 6 = 2 ^ 3", "2 + 6 = 2**3", "2 + 6 = 2 ** 3",          # a power
    "15 / 60 = 25%", "15 / 60 = 25 percent", "1 / 4 = 25 pct", "40 + 60 = 100%",  # a percent is not the bare number
    "5 * 200 = 1e3", "5 * 200 = 1E3",
    "6 + 2 = 2(3 + 1)", "6 + 2 = 2 (3 + 1)", "7 + 1 = 2(4)", "6 + 2 = 12 (10 + 2)",  # a product without a sign
    "2 + 1 = 4-1", "2 + 1 = 4 -1",                                              # a minus written tight
    "1 + 1/2 = 1 1/2",                                                          # a mixed number
    "2 + 2 = 4 + x", "2 + 2 = 5 - x", "2 + 2 = 4 / y", "2 + 2 = 4/y", "2 + 2 = 4 * z", "2 + 2 = 4*z",
    "2 plus 2 equals 5 minus x", "2 + 2 = 1 + 3 + x", "2 + 2 = 4 * (x + 1)", "2 + 2 = 4 / total",
    "100 + 8 = 108 + tax", "100 + 8 = 108 plus tax",
    "2 + 2 = 1 +\n3",                                                           # the right side stays on its line
]
LEFT_TAIL = [
    "x + 2 + 2 = 5", "x * 2 + 2 = 5", "y / 2 + 2 = 5", "a+2+2=5", "3 ft + 2 + 2 = 7", "50% + 2 + 2 = 4",
    "sqrt(16) + 1 = 5", "f(2) + 1 = 5", "2(3 + 1) = 8", "2 (3 + 1) = 8", "2(3 + 1) + 1 = 9",
    "5-2 + 2 = 5", "5 -2 + 2 = 5", "x-2 + 2 = 0", "x -2 + 2 = 0", "abc-2 + 2 = 0", "1e3 + 1 = 1001",
    "five times 2 + 2 = 12",
    "x^3 - 8 = 0",                                                              # the pin this guard began with
]


@pytest.mark.parametrize("text", GOES_ON, ids=[repr(t) for t in GOES_ON])
def test_a_right_side_that_goes_on_is_not_taken(text):
    assert took(text) == []
    assert plain(text) not in VERDICTS


@pytest.mark.parametrize("text", LEFT_TAIL, ids=[repr(t) for t in LEFT_TAIL])
def test_nor_a_left_side_that_is_the_tail_of_something_longer(text):
    assert took(text) == []
    assert plain(text) not in VERDICTS


def test_a_gap_on_one_claim_does_not_take_the_next_one_with_it():
    assert sides("2 + 2 = 4 + x, and 3 + 3 = 6") == [("3 + 3", "6")]
    assert sides("2 + 6 = 2^3. 3 + 3 = 6") == [("3 + 3", "6")]
    assert sides("x + 2 + 2 = 5 and 3 + 3 = 6") == [("3 + 3", "6")]
    assert sides("6 + 2 = 2 (3 + 1) = 8") == []                    # nor is the bracket read as a claim of its own
    assert sides("1 + 1/2 = 1 1/2 = 1.5") == []


# ── a chain, and a running calculation ──────────────────────────────────────────────────────────────────────────
def test_in_a_chain_the_part_both_readings_share_is_what_is_checked():
    # "a = b + c = d": to one writer a = (b + c); to another a = b, and then b + c = d. "b + c = d" is in both.
    assert took("2 + 2 = 1 + 3 = 4") == [("sum", "1 + 3", "4")]
    assert took("2 + 2 = 2 x 2 = 4") == [("product", "2 * 2", "4")]
    assert took("8 x 5 = 40 + 10 = 50") == [("sum", "40 + 10", "50")]
    assert took("2 + 2 = (5 - 1) = 4") == [("expression", "( 5 - 1 )", "4")]     # a dash in brackets separates nothing
    assert took("2 + 2 = 5 minus 1 = 4") == [("arith_words", "5 - 1", "4")]      # nor does the word
    assert plain("2 + 2 = 1 + 3 = 5") == "BROKEN" and plain("2 + 2 = 2 x 2 = 5") == "BROKEN"
    assert plain("2 + 2 = 1 + 3 = 4") != "BROKEN" and plain("8 x 5 = 40 + 10 = 50") != "BROKEN"


RUNNING = [
    "2 x $3.50 = $7.00 + $0.56 tax = $7.56",
    "8 x $20 = $160 + $15 bonus = $175",
    "8 x $20 = $160 + $15 bonus is $175",
    "8 x $20 = $160 + $15 bonus comes to $175",
    "1 + 1 = 2 - 3 + 3 = 6",                       # a chain, or two sums with a dash between them
    "10 - 4 = 9 - 3 = 6",
]


@pytest.mark.parametrize("text", RUNNING, ids=RUNNING)
def test_a_running_calculation_is_not_called_broken(text):
    assert took(text) == []
    assert plain(text) != "BROKEN"


def test_two_equalities_in_one_sentence_are_not_a_chain():
    assert sides("2 + 2 = 1 + 3, and 5 + 5 = 10") == [("2 + 2", "1 + 3"), ("5 + 5", "10")]
    assert sides("2 + 2 = 1 + 3 and 5 + 5 = 10") == [("2 + 2", "1 + 3"), ("5 + 5", "10")]
    assert sides("2 + 2 = 1 + 3 which is nice") == [("2 + 2", "1 + 3")]
    assert sides("2 + 2 = 1 + 3\n5 + 5 = 10") == [("2 + 2", "1 + 3"), ("5 + 5", "10")]
    assert sides("1/2 + 1/4 = 3/4 cup") == [("1 / 2 + 1 / 4", "3 / 4")]


# ── a divisor ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_division_before_a_bracket_is_read_and_does_not_raise():
    # before: ValueError out of the reader, an internal failure over the wire, for every one of these
    assert plain("8 / (2 + 2) = 2") == "HOLDS" and plain("3600 / (2 * 15) = 120") == "HOLDS"
    assert plain("8 / (2 + 2) = 3") == "BROKEN" and plain("6 / (1 + 2) = 3") == "BROKEN"
    assert sides("8 / (2 + 2) = 2") == [("8 / ( 2 + 2 )", "2")]


@pytest.mark.parametrize("text", ["8 / 0 = 4", "8 / 0.0 = 4", "8 / -0 = 4", "1 + 1 = 4 / 0", "8 / (2 - 2) = 4",
                                  "1 + 1 = 4 / (2 - 2)", "5 mod 0 = 0"])
def test_a_zero_divisor_on_either_side_is_never_a_verdict(text):
    assert plain(text) not in VERDICTS


def test_a_literal_zero_divisor_is_not_taken_on_either_side():
    assert took("8 / 0 = 4") == [] and took("8 / -0 = 4") == [] and took("1 + 1 = 4 / 0") == []


# ── left alone, and said ────────────────────────────────────────────────────────────────────────────────────────
def test_three_readings_that_did_not_change():
    """Each has two readings and the reader keeps the one it had. A mark after a number is read as punctuation, a
    letter on a number as a unit, a lone bracketed number as a note: so a factorial, "4 times x" and "2 times 4"
    written these ways are still cut. And a number alone on the left ("24 = 6 * 4") is still not a claim."""
    assert sides("3 * 2 = 3!") == [("3 * 2", "3")]
    assert sides("2 + 2 = 4x") == [("2 + 2", "4")]
    assert sides("7 + 1 = 2 (4)") == [("7 + 1", "2")]
    assert took("24 = 6 * 4") == [] and took("15 = 3 * 6") == []
