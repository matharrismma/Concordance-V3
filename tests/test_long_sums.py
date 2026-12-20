"""A LONG SUM IS NOT A DEEP ONE (2026-12-04, the owner's yes to "make the checker judge long sums").

Python reads "a + b + c" as a tree that goes down its left side one level for every term, and the expression
parser bounds how deep a tree may go. So a column of sixty numbers added up was refused as "too deeply nested",
and a claim that stated its total got no verdict. Measured before the change: 59 terms were judged, 60 were not.
And where a sum of forty terms was judged and true, the report still said PARTIAL: the arithmetic reader cut its
quote of the claim at 160 characters, the report finds what was checked by that quote, and so the rest of the sum
was listed as text nobody checked.

What is pinned here:
  * what a tree of written numbers is, and which step down a tree carries the same sum or product on;
  * such a step is no deeper in a tree of written numbers, and is counted as it always was in any other tree;
  * everything that walks a tree goes along a flat chain in a loop, at a length no stack could go down;
  * each value built on the way meets the rule a value meets at a node of its own;
  * long sums, differences, products and quotients are judged, true and false, as a spec and as a text;
  * the report of a long true sum says HOLDS, and its quote is the claim whole;
  * what is still refused, and the time.
"""
from __future__ import annotations

import ast
import fractions
import random
import sys
import time

import pytest
import sympy as sp

from concordance_core import audit as A
from concordance_core import discern as D
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify_derivation
from concordance_core.mcp import server as S
from concordance_core.verifiers import mathematics as M

C = EngineConfig()
assert M._ensure_sympy()
# terms: a walk that went down a chain this long would run out of stack. Twice the limit and no more: Python 3.12's
# own parser gives out near three times it (2,997 terms measured at a limit of 1,000), and 3.14's does not.
LONG = sys.getrecursionlimit() * 2


def tree(text):
    return ast.parse(text, mode="eval")


def bound(text) -> str:
    try:
        M._bound_tree(tree(text))
    except M.ExpressionRefused as e:
        return str(e)
    return "within"


def status(expr, claimed):
    out = verify_derivation([{"id": "s1", "domain": "mathematics", "spec": {
        "mode": "equality", "params": {"expr_a": expr, "expr_b": claimed, "claimed_literal": claimed}}}])
    return out["trail"][0]["status"], out["trail"][0].get("detail") or ""


def report(text):
    return A.audit(text, C, seal=False, index=False, card=False)


def ones(k, op=" + "):
    return op.join(["1"] * k)


def amounts(k):
    """k money amounts, and their total as it would be written."""
    column = [f"{1000 + 7 * i}.{(13 * i) % 100:02d}" for i in range(k)]
    cents = sum(int(a.replace(".", "")) for a in column)
    return column, f"{cents // 100}.{cents % 100:02d}"


# ---------------------------------------------------------------- what a tree of written numbers is

@pytest.mark.parametrize("text", [
    "1", "1 + 2", "1 - 2 * 3 / 4", "-1 + +2", "1.5 + 2", "(1 + 2) * 3", "1e3 + 1", "-(1 + 2)", "2 * -3", "0.5 / 4 - 1",
])
def test_arithmetic_on_written_numbers(text):
    assert M._only_numbers(tree(text)) is True


@pytest.mark.parametrize("text", [
    "x", "x + 1", "1 + x", "1 + 2 + x", "sqrt(4) + 1", "2 ** 3", "1 + 2 ** 3", "7 % 3", "1 + 7 % 3", "7 // 2", "1 < 2",
    "(1, 2)", "True + 1", "1 + None", "1j + 1", "'1' + 1", "~1", "not 1", "1 if 1 else 2", "[1][0]", "1 @ 2",
    "1 << 2", "1 | 2", "1 and 2", "1 + ...", "1 + b'1'",
])
def test_anything_else_in_the_tree_and_it_is_not(text):
    assert M._only_numbers(tree(text)) is False


# ---------------------------------------------------------------- which step carries a sum or a product on

@pytest.mark.parametrize("text, child, carries", [
    ("1 + 2 + 3", "left", True),
    ("1 - 2 + 3", "left", True),
    ("1 + 2 - 3", "left", True),
    ("1 - 2 - 3", "left", True),
    ("1 * 2 * 3", "left", True),
    ("1 * 2 / 3", "left", True),
    ("1 / 2 * 3", "left", True),
    ("1 / 2 / 3", "left", True),
    ("1 * 2 + 3", "left", False),            # a product in a sum is a term of it
    ("(1 + 2) * 3", "left", False),          # a sum in a product is a factor of it
    ("(1 - 2) / 3", "left", False),
    ("1 + 2", "left", False),                # a number carries nothing on
    ("1 + 2 * 3", "right", False),
    ("1 + (2 + 3)", "right", False),         # the right side is where a writer nests
    ("1 * (2 * 3)", "right", False),
    ("1 - (2 - 3)", "right", False),
    ("(2 ** 3) ** 4", "left", False),
    ("2 ** 3 ** 4", "right", False),
    ("(7 % 3) % 2", "left", False),
    ("(7 // 3) // 2", "left", False),
    ("(2 ** 3) + 4", "left", False),
    ("(1 + 2) ** 3", "left", False),
    ("-(1 + 2)", "operand", False),
])
def test_what_carries_a_sum_on(text, child, carries):
    node = tree(text).body
    assert M._continues(node, getattr(node, child)) is carries


# ---------------------------------------------------------------- the depth a tree is counted at

@pytest.mark.parametrize("op", [" + ", " - ", " * ", " / ", "+", "-", "*", "/"])
@pytest.mark.parametrize("k", [59, 60, 61, 100, 400, 667])
def test_a_flat_chain_of_written_numbers_is_within_the_bound(op, k):
    assert bound(ones(k, op)) == "within"


@pytest.mark.parametrize("text", [
    " + ".join(["3 - 1"] * 300),                                        # terms added and taken away in turn
    " * ".join(["3 / 2"] * 300),
    " + ".join(["2 * 19.99"] * 300),                                    # a sum of products: each one a term
    " + ".join(["(2 + 3)"] * 300),                                      # a bracketed term nests once, not 300 times
    " * ".join(["(2 + 3)"] * 300),
    " + ".join(["-4"] * 400),
    "-(" + ones(400) + ")",
    "2 * (" + ones(400) + ")",
    "(" + ones(200) + ") / (" + ones(200, " * ") + ")",
    ones(300, " * ") + " + " + ones(300),                               # a product, then the sum it starts
    " + ".join(["12.5", "0.25", "1e2"] * 200),
])
def test_what_a_writer_would_call_flat_is_within_the_bound(text):
    assert bound(text) == "within"


def test_the_node_bound_is_where_it_was():
    assert bound(ones(667)) == "within"                                 # 2,000 nodes exactly
    assert bound(ones(668)) == "expression too large"


@pytest.mark.parametrize("lead", ["x", "sqrt(4)", "2 ** 2", "7 % 3", "7 // 2", "True", "(1, 2)", "(1 < 2)"])
def test_a_chain_that_holds_anything_else_is_counted_as_it_always_was(lead):
    # there the depth also bounds what sympy is handed
    assert bound(lead + " + 1" * 99) == "expression too deeply nested"
    assert bound(ones(99) + " + " + lead) == "expression too deeply nested"
    assert bound(ones(50) + " + " + lead + " + " + ones(49)) == "expression too deeply nested"


def test_the_edge_of_a_chain_with_a_name_in_it_has_not_moved():
    assert bound("x" + " + 1" * 57) == "within"                         # 58 terms: 60 deep, by the name's own node
    assert bound("x" + " + 1" * 58) == "expression too deeply nested"
    assert bound(ones(58) + " + x") == "within"
    assert bound(ones(59) + " + x") == "expression too deeply nested"


def test_a_tree_of_written_numbers_is_still_bounded_where_it_nests():
    assert bound("-" * 58 + "1") == "within"                            # 60 deep
    assert bound("-" * 59 + "1") == "expression too deeply nested"
    assert bound("1 + (" * 58 + "1" + ")" * 58) == "within"             # nested on the right: a level each
    assert bound("1 + (" * 59 + "1" + ")" * 59) == "expression too deeply nested"
    assert bound("1 * (" * 58 + "1" + ")" * 58) == "within"
    assert bound("1 * (" * 59 + "1" + ")" * 59) == "expression too deeply nested"


def test_a_nest_at_either_end_of_a_long_sum_is_counted_from_where_the_sum_stands():
    # the sum is one level, however long: it neither adds to the nest's depth nor takes from it
    for k in (2, 100, 400):
        assert bound("-" * 57 + "1" + " + 1" * k) == "within"
        assert bound("-" * 58 + "1" + " + 1" * k) == "expression too deeply nested"
        assert bound(ones(k) + " + " + "-" * 57 + "1") == "within"
        assert bound(ones(k) + " + " + "-" * 58 + "1") == "expression too deeply nested"


def nest_of_turns(n):
    """A sum in a product in a sum ..., n times, all down the left side: every turn is a level."""
    text = "1"
    for _ in range(n):
        text = "(" + text + " + 1) * 2"
    return text


def test_a_sum_in_a_product_in_a_sum_is_a_level_each_time():
    assert bound(nest_of_turns(29)) == "within"
    assert bound(nest_of_turns(30)) == "expression too deeply nested"
    assert bound(nest_of_turns(100)) == "expression too deeply nested"


# ---------------------------------------------------------------- along a chain, never down it

def read(source, evaluate=True, rational=True):
    return M._Reader(source, {}, rational, evaluate).read(tree(source).body)


@pytest.mark.parametrize("source, value", [
    (ones(LONG), LONG),
    ("0" + " - 1" * LONG, -LONG),
    (ones(LONG, " * "), 1),
    ("1" + " / 1" * LONG, 1),
    ("0" + " + 1 - 1" * (LONG // 2), 0),
    ("1" + " * 2 / 2" * (LONG // 2), 1),
    ("0.5" + " + 0.5" * (LONG - 1), sp.Rational(LONG, 2)),
])
def test_a_chain_is_folded_in_a_loop(source, value):
    assert read(source) == value


def test_the_read_that_builds_nothing_goes_along_a_chain_too():
    assert len(read(ones(LONG), evaluate=False).args) == LONG
    assert len(read("0" + " - 1" * LONG, evaluate=False).args) == LONG + 1
    assert len(read(ones(LONG, " * "), evaluate=False).args) == LONG
    assert len(read("2" + " / 3" * LONG, evaluate=False).args) == LONG + 1


@pytest.mark.parametrize("source, written", [
    ("x + " + " - ".join(["x", "3", "y * 2"] * (LONG // 3)), True),
    ("x" + " * 2 / y" * (LONG // 2), True),
    ("sqrt(2)" + " + x" * LONG, False),                                 # the term at the far end is off the list
    ("1.5" + " + x" * LONG, False),
    ("x" + " + x" * (LONG // 2) + " + 1.5" + " + x" * (LONG // 2), False),
    ("x" + " + x" * LONG + " + 1.5", False),
])
def test_the_list_of_what_is_written_out_is_read_along_a_chain(source, written):
    assert M._written_out(tree(source).body) is written


@pytest.mark.parametrize("source, listed", [
    ("x + " + " - ".join(["x", "3", "exp(y) * 2"] * (LONG // 3)), True),
    ("oo" + " + x" * LONG, False),
    ("1.5" + " * x" * LONG, False),
    ("x" + " + x" * (LONG // 2) + " + oo" + " + x" * (LONG // 2), False),
    ("x" + " + x" * LONG + " + f(x)", False),
])
def test_the_list_with_calls_is_read_along_a_chain(source, listed):
    assert M._listed_with_calls(tree(source).body, {}) is listed


@pytest.mark.parametrize("source, polynomial", [
    ("x" + " + 2 * x - 1.5" * (LONG // 2), True),
    ("x" + " / 2" * LONG, True),
    ("y" + " + x" * LONG, False),                                       # y is no generator here
    ("1 / x" + " / 2" * LONG, False),                                   # a division by what holds a generator
    ("1" + " / 2" * LONG + " / x", False),
    ("x" + " + x" * (LONG // 2) + " + sqrt(x)" + " + x" * (LONG // 2), False),
])
def test_the_list_of_a_polynomial_is_read_along_a_chain(source, polynomial):
    assert M._polynomial_form(tree(source).body, ["x"]) is polynomial


@pytest.mark.parametrize("walk, source, on_the_list", [
    (lambda body: M._written_out(body), "x ** 2 + 1", True),
    (lambda body: M._written_out(body), "x ** -2 - y", True),
    (lambda body: M._written_out(body), "x ** y + 1", False),             # a power is not a step of a chain
    (lambda body: M._written_out(body), "1 + x ** y", False),
    (lambda body: M._written_out(body), "x % 2 + 1", False),
    (lambda body: M._listed_with_calls(body, {}), "x ** 2 + exp(x)", True),
    (lambda body: M._listed_with_calls(body, {}), "x ** y + 1", False),
    (lambda body: M._listed_with_calls(body, {}), "x % 2 + 1", False),
    (lambda body: M._polynomial_form(body, ["x", "y"]), "x ** 2 + y / 2", True),
    (lambda body: M._polynomial_form(body, ["x", "y"]), "x ** y + 1", False),
    (lambda body: M._polynomial_form(body, ["x", "y"]), "x % 2 + 1", False),
    (lambda body: M._polynomial_form(body, ["x", "y"]), "x / y + 1", False),
    (lambda body: M._polynomial_form(body, ["x", "y"]), "1 + x / 2 / y", False),
])
def test_only_plus_minus_times_and_divide_are_steps_of_a_chain(walk, source, on_the_list):
    assert walk(tree(source).body) is on_the_list


def shape(value):
    """A value as it is held: its arguments in the order it holds them. srepr sorts the terms of a sum."""
    return (type(value).__name__, [shape(arg) for arg in value.args]) if value.args else sp.srepr(value)


@pytest.mark.parametrize("source", ["x*y + z", "x - y - z", "x - (y - z)", "x/y/z", "x/(y/z)", "x*y/z + 2*x - 3",
                                    "x + (y + z)", "x*(y*z)", "(x + y)*z - x", "-x + y - -z", "x + y*z/2 - (x - 1)/y",
                                    "z + y + x", "z*y*x", "c - b + a - d", "d / c * b / a", "c - b - (a - d) + b*a/c"])
def test_the_read_that_builds_nothing_is_what_sympy_builds(source):
    # the pole reading stands on this: the same arguments, in the order written, as sympify(evaluate=False) gives
    assert shape(M.parse_expression(source, evaluate=False)) == shape(sp.sympify(source, evaluate=False))


def test_the_arguments_of_a_chain_stand_in_the_order_written():
    a, b, c, d = sp.symbols("a b c d")
    assert M.parse_expression("c - b + a - d", evaluate=False).args == (
        c, sp.Mul(-1, b, evaluate=False), a, sp.Mul(-1, d, evaluate=False))
    assert M.parse_expression("d / c * b / a", evaluate=False).args == (
        d, sp.Pow(c, -1, evaluate=False), b, sp.Pow(a, -1, evaluate=False))
    assert M.parse_expression("d + (c + b) + a", evaluate=False).args == (d, c, b, a)


# ---------------------------------------------------------------- each value built on the way is a node of its own

def test_a_value_with_no_meaning_is_refused_where_it_is_built():
    with pytest.raises(M.NoMeaningRefused, match="no meaning"):
        M.parse_expression("1/0 + 1 + 1")
    with pytest.raises(M.NoMeaningRefused, match="no meaning"):
        M.parse_expression("1/0 + _x")                                  # before the next operand is read at all
    with pytest.raises(M.NoMeaningRefused, match="no meaning"):
        M.parse_expression("2 + 0/0 * 3 - 1")


def test_a_written_infinity_is_carried_along_the_chain():
    assert M.parse_expression("oo + 1 + 1") == sp.oo
    assert M.parse_expression("1 + oo - 2 + x") == sp.Symbol("x") + sp.oo
    assert M.parse_expression("2 - oo - 1 - 1") == -sp.oo
    assert M.parse_expression("x / oo + 1 + 1") == 2                    # reduced to a number: nothing is carried on


def test_what_the_arithmetic_hands_back_is_tested_before_it_is_built_on(monkeypatch):
    monkeypatch.setitem(M._ARITHMETIC, ast.Add, lambda a, b: sp.Tuple(a, b))
    with pytest.raises(M.ExpressionRefused, match="never a tuple"):
        M.parse_expression("1 + 2 + 3")


def test_an_infinity_that_reduced_to_a_number_carries_nothing_further(monkeypatch):
    # x / oo is 0. If the next step then handed back an infinity, nobody would have written it.
    monkeypatch.setitem(M._ARITHMETIC, ast.Sub, lambda a, b: sp.oo if b == 7 else a - b)
    with pytest.raises(M.NoMeaningRefused, match="nobody wrote"):
        M.parse_expression("x / oo - 7")
    with pytest.raises(M.NoMeaningRefused, match="nobody wrote"):
        M.parse_expression("x / oo - 7 + 1")
    with pytest.raises(M.NoMeaningRefused, match="nobody wrote"):
        M.parse_expression("x / oo + 1 - 7 + 1")


@pytest.mark.slow
def test_long_sums_against_exact_arithmetic_that_uses_nothing_of_the_engine():
    rng = random.Random(20261204)
    for _ in range(120):
        k = rng.randint(2, 600)
        ops = rng.choice([["+"], ["-"], ["+", "-"], ["+", "-", "*"], ["+", "-", "*", "/"]])
        numbers = [rng.choice(["1", "2", "3", "12", "0.5", "1.25", "19.99", "100", "7"]) for _ in range(k)]
        text, terms, signs, factor = numbers[0], [], [1], fractions.Fraction(numbers[0])
        for n in numbers[1:]:
            op = rng.choice(ops)
            text += f" {op} {n}"
            if op == "*":
                factor *= fractions.Fraction(n)
            elif op == "/":
                factor /= fractions.Fraction(n)
            else:
                terms.append(factor)
                signs.append(1 if op == "+" else -1)
                factor = fractions.Fraction(n)
        terms.append(factor)
        want = sum(sign * term for sign, term in zip(signs, terms))
        assert M.parse_expression(text, rational=True) == sp.Rational(want.numerator, want.denominator), text[:80]


# ---------------------------------------------------------------- judged, as a spec

@pytest.mark.parametrize("k", [59, 60, 61, 100, 300, 667])
def test_a_long_sum_is_judged(k):
    assert status(ones(k), str(k))[0] == "CONFIRMED"
    assert status(ones(k), str(k + 1))[0] == "MISMATCH"
    assert status(ones(k), str(k - 1))[0] == "MISMATCH"


@pytest.mark.parametrize("k", [60, 100, 300, 364])
def test_a_column_of_money_is_judged_to_the_cent(k):
    column, total = amounts(k)
    cents = int(total.replace(".", ""))
    assert status(" + ".join(column), total)[0] == "CONFIRMED"
    assert status(" + ".join(column), f"{(cents + 1) // 100}.{(cents + 1) % 100:02d}")[0] == "MISMATCH"
    assert status(" + ".join(column), f"{(cents - 1) // 100}.{(cents - 1) % 100:02d}")[0] == "MISMATCH"
    assert status(" + ".join(column[:-1]), total)[0] == "MISMATCH"      # a line left out


@pytest.mark.parametrize("expr, true, false", [
    ("1000" + " - 1" * 99, "901", "900"),
    ("1000" + " - 1" * 599, "401", "400"),
    ("2" + " * 1" * 299, "2", "3"),
    ("3" + " * 1" * 599, "3", "1"),
    ("1000" + " / 1" * 99, "1000", "100"),
    ("1" + " * 2 / 2" * 150, "1", "2"),
    (" + ".join(["3 - 1"] * 100), "200", "201"),
    (" + ".join(["-1"] * 100), "-100", "100"),
    (" + ".join(["(2 + 3)"] * 100), "500", "505"),
    (" + ".join(f"{1 + i % 7} * {3 + i % 11}.5" for i in range(200)), "6710.00", "6710.25"),
])
def test_differences_products_and_quotients_are_judged(expr, true, false):
    assert status(expr, true)[0] == "CONFIRMED"
    assert status(expr, false)[0] == "MISMATCH"


def test_a_long_sum_with_a_symbol_in_it_is_refused_as_it_was():
    got, detail = status("x" + " + 1" * 99, "x + 99")
    assert got == "NOT_APPLICABLE" and "too deeply nested" in detail
    assert status("x" + " + 1" * 57, "x + 57")[0] == "CONFIRMED"


def test_a_sum_over_the_node_bound_is_refused_and_says_so():
    got, detail = status(ones(668), "668")
    assert got == "NOT_APPLICABLE" and "expression too large" in detail


# ---------------------------------------------------------------- judged, as a text

@pytest.mark.parametrize("k", [20, 40, 41, 60, 100, 300, 667])
def test_a_long_true_sum_holds_and_its_quote_is_the_claim_whole(k):
    text = ones(k) + f" = {k}"
    r = report(text)
    assert r["verdict"] == "HOLDS"
    assert [x["status"] for x in r["results"]] == ["CONFIRMED"]
    assert r["results"][0]["claim"] == text
    cov = {k: r["coverage"][k] for k in ("complete", "checked", "unchecked_text", "governed")}
    assert cov == {"complete": True, "checked": [text], "unchecked_text": [], "governed": []}
    assert r["coverage"]["sentences"] == [{"text": text, "status": "checked"}]


@pytest.mark.parametrize("k", [20, 40, 41, 60, 100, 300, 667])
def test_a_long_false_sum_is_broken(k):
    r = report(ones(k) + f" = {k + 1}")
    assert r["verdict"] == "BROKEN" and [x["status"] for x in r["results"]] == ["MISMATCH"]


@pytest.mark.parametrize("k", [20, 100, 364])
def test_a_column_of_money_as_a_text(k):
    column, total = amounts(k)
    cents = int(total.replace(".", "")) + 1
    assert report(" + ".join(column) + " = " + total)["verdict"] == "HOLDS"
    assert report("\n+ ".join(column) + "\n= " + total)["verdict"] == "HOLDS"            # one amount to a line
    assert report(" + ".join(column) + f" = {cents // 100}.{cents % 100:02d}")["verdict"] == "BROKEN"


@pytest.mark.parametrize("text", [
    "1000" + " - 1" * 599 + " = 401",
    "2" + " * 1" * 599 + " = 2",
    "1000" + " / 1" * 99 + " = 1000",
    " plus ".join(["1"] * 100) + " equals 100",
    " + ".join(["3 - 1"] * 100) + " = 200",
    "-1" + " + -1" * 99 + " = -100",
    " + ".join(["(2 + 3)"] * 100) + " = 500",
    " + ".join(f"{1 + i % 7} * {3 + i % 11}.5" for i in range(200)) + " = 6710.00",
    ones(100) + " = " + ones(50) + " + 50",
])
def test_other_long_arithmetic_holds_as_a_text(text):
    r = report(text)
    assert r["verdict"] == "HOLDS" and r["coverage"]["complete"] is True
    assert r["results"][0]["claim"] == text


def test_what_stands_beside_a_long_sum_is_still_named_as_not_checked():
    r = report(ones(100) + " = 100. The moon is made of green cheese.")
    assert r["verdict"] == "PARTIAL"
    assert r["coverage"]["unchecked_text"] == ["The moon is made of green cheese"]


def test_a_long_sum_the_text_calls_false_is_declined():
    # what governs a claim is looked for where the claim ends, and that was 160 characters in
    for claimed in ("100", "101"):
        r = report(ones(100) + f" = {claimed} is false")
        assert [x["status"] for x in r["results"]] == ["DECLINED"]
        assert r["verdict"] == "INCOMPLETE"
    r = report("It is not true that " + ones(100) + " = 101")
    assert [x["status"] for x in r["results"]] == ["DECLINED"]


def test_a_claim_built_on_a_long_sum_is_read_as_built_on_it():
    held = report(ones(50) + " = 50, so 50 * 2 = 100")
    assert held["verdict"] == "HOLDS"
    assert [x.get("uses") for x in held["results"]] == [None, ["a1"]]
    broken = report(ones(50) + " = 51, so 51 * 2 = 102")
    assert broken["verdict"] == "BROKEN"
    assert [x["status"] for x in broken["results"]] == ["MISMATCH", "CONFIRMED"]
    assert broken["results"][1].get("builds_on_unconfirmed") == ["a1"]


def test_a_long_sum_with_its_total_in_bold():
    text = "**Total:** " + ones(100) + " = **100**"
    r = report(text)
    assert r["verdict"] == "HOLDS"
    assert r["results"][0]["claim"] == ones(100) + " = **100**"


def test_every_text_route_judges_a_long_sum():
    text, wrong = ones(100) + " = 100", ones(100) + " = 99"
    assert S._call_tool("verify", {"claim": text, "seal": False}, C)["verdict"] == "HOLDS"
    assert S._call_tool("verify", {"claim": wrong, "seal": False}, C)["verdict"] == "BROKEN"
    assert S._call_tool("audit", {"text": text, "seal": False}, C)["verdict"] == "HOLDS"
    assert S._call_tool("audit", {"text": wrong, "seal": False}, C)["verdict"] == "BROKEN"
    found = D.discern(text)
    assert found["kind"] == "claim" and [c["span"] for c in found["claims"]] == [text]


def test_a_short_claim_is_quoted_as_it_was():
    assert [s["claim"] for s in A.extract("the bill: 12.50 + 7.25 = 19.75, paid in cash")] == ["12.50 + 7.25 = 19.75"]


def test_a_text_sum_over_the_node_bound_gets_no_verdict():
    r = report(ones(668) + " = 668")
    assert r["verdict"] == "INCOMPLETE"
    assert [x["status"] for x in r["results"]] == ["NOT_APPLICABLE"]
    assert "expression too large" in r["results"][0]["detail"]


# ---------------------------------------------------------------- the time

@pytest.mark.parametrize("text", [
    ones(667) + " = 667",
    " + ".join(amounts(364)[0]) + " = " + amounts(364)[1],
    "1000" + " / 1" * 660 + " = 1000",
    "2" + " * 1" * 660 + " = 2",
    "0.1" + " + 0.1" * 599 + " = 60",
])
def test_a_sum_at_the_bound_is_judged_in_time(text):
    t0 = time.perf_counter()
    assert report(text)["verdict"] == "HOLDS"
    assert time.perf_counter() - t0 < 2.0
