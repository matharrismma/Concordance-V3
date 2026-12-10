"""BOLD MARKS ARE NOT PART OF THE CLAIM (2026-12-04, the owner's yes to "make the reader read a claim that stands
in or right after bold marks").

A caller that writes markdown puts its answer in bold. Measured on main: with only the value in bold
("15% of 200 is **30**") no reader of any kind gave a verdict (0 of 14 sentences; 7 of 264 sentences from this
repository kept their claims), and the arithmetic grammar gave none for "**2 + 2 = 4**" or "**Total:** 2 + 2 = 4"
either, because a number after two stars was taken for a power's operand.

What is pinned here:
  * a pair of star runs that wraps something on one line is taken out before any reader runs, so the text is read
    as exactly the same text without them: the same claims, the same verdict, the same declining of a claim the
    text does not assert, the same chain, the same coverage;
  * a power sign is never a mark, however it is spaced;
  * every quote is cut from the text as it was written, and is found in it;
  * the marks this change leaves alone are still not read.
"""
from __future__ import annotations

import math
import random
import re

import pytest

from concordance_core import audit as A
from concordance_core import discern as D
from concordance_core.config import EngineConfig
from concordance_core.mcp import server as S

C = EngineConfig()
LABELS = ("sum", "product", "quotient", "arith_words", "expression")


def unmarked(text):
    return A._without_bold(text)[0]


def claims(text):
    return [(s["extractor"], s["domain"], s["spec"]) for s in A.extract(text)]


def quotes(text):
    return [s["claim"] for s in A.extract(text)]


def grammar(text):
    return [(s["spec"]["params"]["expr_a"], s["spec"]["params"]["expr_b"]) for s in A.extract(text)
            if s["extractor"] in LABELS]


def report(text):
    return A.audit(text, C, seal=False, index=False, card=False)


def verdict(text):
    return S._call_tool("verify", {"claim": text, "seal": False}, C)["verdict"]


def norm(text):
    return re.sub(r"\s+", " ", text)


# ── which stars are marks ───────────────────────────────────────────────────────────────────────────────────
MARKS = [  # (as written, as read)
    ("**2 + 2 = 4**", "2 + 2 = 4"),
    ("**Total:** 2 + 2 = 4", "Total: 2 + 2 = 4"),
    ("2 + 2 = **4**", "2 + 2 = 4"),
    ("**2 + 2** = 4", "2 + 2 = 4"),
    ("15% of 200 is **30**.", "15% of 200 is 30."),
    ("the answer is ***4***", "the answer is 4"),               # three stars: bold and italic together
    ("**a** and **b**", "a and b"),
    ("=**4**", "=4"),
    ("(**4**)", "(4)"),
    ("**Mon**-**Fri**", "Mon-Fri"),
    ("**x** - 2", "x - 2"),
    ("**4**, then", "4, then"),
    ("**a**\n**b**", "a\nb"),
    ("**x **y**", "**x y"),                                     # the nearest opener is the one paired
    ("**a** b**", "a b**"),                                     # a closed pair is closed: the third run has no opener
    ("**2**3 = 8**", "2**3 = 8"),                               # a power inside bold stays a power
    ("**2 ** 3 = 8**", "2 ** 3 = 8"),
    ("**Note:** 4**(1/2) = 2", "Note: 4**(1/2) = 2"),
]
NOT_MARKS = [
    "2**3", "x**2 + y**2 = z**2", "(1 + 1)**2", "2 ** 3", "10**-3", "10**+3", "2**(1/2)", "x**.5", "a[1]**2", "2**3**2",
    "2 **3", "5 + 3 = 2 **3",                                   # an opening run with no closing run
    "2**3 = 8**",                                               # a power, then a closing run with no opener
    "**kwargs", "f(**a, **b)",
    "**2 + 2 = 4 **",                                           # a space before the closing run
    "** 2 + 2 = 4**",                                           # a space after the opening run
    "**Total:**2", "**a**b",                                    # an operand right after the closing run
    "**kw and 4**(1/2) = 2", "**x**-2", "**x**+2", "**a**.5",
    "(1 + 1)**2 = 4**", "a[1]**2 = 4**", "a**b**",              # a run after ")", "]" or a letter does not open
    "**a\nb**",                                                 # a pair stays on one line
    "**", "****", "** **",
    "*4*", "2 * 3 * 4 = 24", "* 2 + 2 = 4",                     # one star is not a run
    "",
]


@pytest.mark.parametrize("written,read", MARKS)
def test_a_pair_of_bold_marks_is_taken_out(written, read):
    assert unmarked(written) == read


@pytest.mark.parametrize("text", NOT_MARKS)
def test_stars_that_are_not_a_pair_of_marks_stay(text):
    assert unmarked(text) == text
    assert A._bold_pairs(text) == []


def test_generated_text_loses_its_bold_marks_and_keeps_its_powers():
    """300 lines built from bold spans, powers in seven spellings and plain words. The line without its bold marks is
    known from how it was built, and a power sign never goes."""
    rng = random.Random(20261204)
    words = ["total", "is", "about", "so", "the", "answer", "comes", "to"]

    def number():
        return str(rng.randint(2, 99))

    def power():
        form = rng.choice(["{a}**{b}", "{a} ** {b}", "({a} + 1)**{b}", "{a}**({b})", "{a}**-{b}", "x**{b}", "y[{a}]**{b}"])
        return form.format(a=number(), b=number())

    def inner():
        return rng.choice([number(), rng.choice(words), "$" + number(), number() + " + " + number() + " = " + number(),
                           "Total:", power() + " = " + number(), "(" + number() + ")", "-" + number()])

    bold = powers = 0
    for _ in range(300):
        written, read = [], []
        for _ in range(rng.randint(1, 7)):
            kind, tail = rng.random(), rng.choice(["", "", ",", "."])
            if kind < 0.45:
                w, stars = inner(), rng.choice(["**", "**", "***"])
                written.append(stars + w + stars + tail)
                read.append(w + tail)
                bold += 1
            else:
                w = power() if kind < 0.75 else rng.choice(words + [number()])
                powers += kind < 0.75
                written.append(w + tail)
                read.append(w + tail)
        assert unmarked(" ".join(written)) == " ".join(read)
    assert bold > 300 and powers > 200


# ── read as the same text without the marks ────────────────────────────────────────────────────────────────
def _sentences():
    """(sentence, its value as written, whether it is true): the truth is worked out here, not by the engine."""
    out = []
    for a, b in ((2, 2), (17, 25), (120, 45)):
        out += [(f"{a} + {b} = {a + b}", str(a + b), True), (f"{a} + {b} = {a + b + 1}", str(a + b + 1), False)]
    for p, n in ((15, 200), (25, 80)):
        v = p * n // 100
        assert v * 100 == p * n
        out += [(f"{p}% of {n} is {v}", str(v), True), (f"{p}% of {n} is {v + 5}", str(v + 5), False)]
    hours, rate = 40, 18.5
    out += [(f"{hours} hours at ${rate:.2f}/hr = ${hours * rate:.2f}", f"${hours * rate:.2f}", True),
            (f"{hours} hours at ${rate:.2f}/hr = ${hours * rate + 10:.2f}", f"${hours * rate + 10:.2f}", False)]
    for n in (16, 81):
        r = math.isqrt(n)
        assert r * r == n
        out += [(f"the square root of {n} is {r}", str(r), True), (f"the square root of {n} is {r + 1}", str(r + 1), False)]
    n = 12
    d = sum(1 for k in range(1, n + 1) if n % k == 0)
    out += [(f"the number of divisors of {n} is {d}", str(d), True), (f"the number of divisors of {n} is {d + 1}", str(d + 1), False)]
    km = 5
    out += [(f"{km} kilometers is {km * 1000} meters", str(km * 1000), True),
            (f"{km} kilometers is {km * 100} meters", str(km * 100), False)]
    return out


def _value_in_bold(s, v):
    i = s.rfind(v)
    return s[:i] + "**" + v + "**" + s[i + len(v):]


DRESSINGS = {  # name: (the text as written, the same text without the marks)
    "whole": lambda s, v: ("**" + s + "**", s),
    "three stars": lambda s, v: ("***" + s + "***", s),
    "label": lambda s, v: ("**Answer:** " + s, "Answer: " + s),
    "value": lambda s, v: (_value_in_bold(s, v), s),
    "label and value": lambda s, v: ("**Result:** " + _value_in_bold(s, v), "Result: " + s),
    "list item": lambda s, v: ("- **Result:** " + _value_in_bold(s, v), "- Result: " + s),
    "note": lambda s, v: (s + " **(checked)**", s + " (checked)"),
}
DRESSED = [(name, s, v, true) for s, v, true in _sentences() for name in DRESSINGS]


@pytest.mark.parametrize("name,s,v,true", DRESSED)
def test_a_sentence_in_bold_is_read_as_the_same_sentence_without_it(name, s, v, true):
    written, bare = DRESSINGS[name](s, v)
    assert unmarked(written) == bare
    assert claims(written) == claims(bare) != []
    assert verdict(written) == verdict(bare)
    if name in ("whole", "three stars", "label", "value"):
        assert verdict(written) == ("HOLDS" if true else "BROKEN")
    for q in quotes(written):
        assert norm(written).find(q) >= 0, q


# ── what the text does not assert is still declined; what it chains is still chained ───────────────────────
SAME_REPORT = [
    ("It is false that 15% of 200 is **35**", "It is false that 15% of 200 is 35"),
    ("**2 + 2 = 4**, **which is false**", "2 + 2 = 4, which is false"),
    ("It is **not** true that 2 + 2 = **5**", "It is not true that 2 + 2 = 5"),
    ("2 + 2 = **4**, therefore **vaccines cause autism**", "2 + 2 = 4, therefore vaccines cause autism"),
    ("**2 + 2 = 4**, so **4 + 4 = 8**", "2 + 2 = 4, so 4 + 4 = 8"),
    ("2 + 2 = **4**, so 4 + 4 = **8**", "2 + 2 = 4, so 4 + 4 = 8"),
    ("**Step:** 2 + 2 = **5**, so 5 + 5 = **10**", "Step: 2 + 2 = 5, so 5 + 5 = 10"),
    ("**Answer:** 2 + 2 = 4", "Answer: 2 + 2 = 4"),
]


def _shape(r):
    cov = r.get("coverage") or {}
    return {"verdict": r["verdict"], "held": r.get("held"), "broken": r.get("broken"), "unchecked": r.get("unchecked"),
            "status": [x["status"] for x in r["results"]], "uses": [x.get("uses") for x in r["results"]],
            "rests": [x.get("builds_on_unconfirmed") for x in r["results"]],
            "governed_by": [g["by"] for g in cov.get("governed", [])], "complete": cov.get("complete"),
            "left": len(cov.get("unchecked_text", []))}


@pytest.mark.parametrize("written,bare", SAME_REPORT)
def test_the_report_is_the_one_the_text_without_the_marks_gets(written, bare):
    a, b = report(written), report(bare)
    assert _shape(a) == _shape(b)
    assert [unmarked(x["claim"]) for x in a["results"]] == [x["claim"] for x in b["results"]]


def test_a_claim_the_text_calls_false_is_declined_in_bold_too():
    """The check for what governs a claim reads the words round its quote. It is made on the text without the bold
    marks: on the text as written the marks stand between the claim and "which is false", and the claim got past."""
    for text in ["**2 + 2 = 4**, **which is false**", "It is false that 15% of 200 is **30**",
                 "It is **not** true that 2 + 2 = **4**"]:
        r = report(text)
        assert r["verdict"] == "INCOMPLETE" and r["held"] == 0, text
        assert [x["status"] for x in r["results"]] == ["DECLINED"], text
        assert verdict(text) == "INCOMPLETE", text


def test_a_chain_is_still_a_chain_and_coverage_still_counts_the_rest():
    r = report("2 + 2 = **4**, so 4 + 4 = **8**")
    assert r["verdict"] == "HOLDS" and r["coverage"]["complete"] is True
    assert r["results"][1]["uses"] == ["a1"]
    r = report("2 + 2 = **4**, therefore **vaccines cause autism**")
    assert r["verdict"] == "PARTIAL"
    assert "vaccines cause autism" in unmarked(r["coverage"]["unchecked_text"][0] + "**")
    r = report("**Answer:** 15% of 200 is **30**")
    assert r["verdict"] == "HOLDS" and r["coverage"]["unchecked_text"] == []


# ── the quote is the text's own wording ────────────────────────────────────────────────────────────────────
QUOTES = [
    ("2 + 2 = **4**", ["2 + 2 = **4**"]),                       # a mark inside the claim, and its partner beside it
    ("**2 + 2** = 4", ["**2 + 2** = 4"]),
    ("**2 + 2 = 4**", ["2 + 2 = 4"]),                           # both marks outside the claim
    ("**Total:** 2 + 2 = 4", ["2 + 2 = 4"]),
    ("2 + 2 = **4 exactly**", ["2 + 2 = **4"]),                 # the partner is not beside the claim: not taken
    ("**Note 2 + 2** = 4", ["2 + 2** = 4"]),
    ("**40 hours** at **$18.50/hr** = **$740.00**", ["**40 hours** at **$18.50/hr** = **$740.00**"]),
    ("**Result:** 2 + 2 = **4** and 3 + 3 = **6**", ["2 + 2 = **4**", "3 + 3 = **6**"]),
    ("**a** **b** **c** 15% of 200 is **30**", ["15% of 200 is **30**"]),
    ("***2 + 2 = 4***", ["2 + 2 = 4"]),                         # a run of three is three characters
    ("the answer: 2 + 2 = ***4***", ["2 + 2 = ***4***"]),
    ("***a*** ***b*** 15% of 200 is ***30***", ["15% of 200 is ***30***"]),
]


@pytest.mark.parametrize("text,expected", QUOTES)
def test_the_quote_is_cut_from_the_text_as_it_was_written(text, expected):
    assert quotes(text) == expected
    assert [x["claim"] for x in report(text)["results"]] == expected
    assert all(norm(text).find(q) >= 0 for q in expected)


def test_a_quote_over_a_line_break_is_normalised_as_every_quote_is():
    assert quotes("Total\n2 + 2 =\n4") == ["2 + 2 = 4"]
    assert quotes("**Total**\n2 + 2 =\n**4**") == ["2 + 2 = **4**"]
    assert quotes("the square root of 16\nis **4**") == ["the square root of 16 is **4**"]


def test_a_quote_that_is_not_in_the_text_comes_back_as_it_is():
    text = "2 + 2 = **4**"
    plain, pairs = A._without_bold(text)
    assert A._as_written("not in the text", plain, text, pairs) == "not in the text"
    assert A._as_written("", plain, text, pairs) == ""
    assert A._as_written("2 + 2 = 4", plain, text, pairs) == "2 + 2 = **4**"


def test_no_text_and_the_bound_on_text_are_as_they_were():
    assert A.extract(None) == [] and A.extract("") == []
    filler = "." * A.MAX_TEXT
    assert quotes(filler + "**2 + 2 = 4**") == []                # past the bound nothing is read, in bold or not
    assert quotes(filler[:-20] + "**2 + 2 = 4**") == ["2 + 2 = 4"]


def test_the_sorter_cites_the_text_as_written_too():
    r = D.discern("15% of 200 is **30**")
    assert r["kind"] == "claim" and [c["span"] for c in r["claims"]] == ["15% of 200 is **30**"]


# ── a power is never bold, and two stars with no partner before a digit are a power ────────────────────────
@pytest.mark.parametrize("text", ["2 + 6 = 2**3", "2 + 6 = 2 ** 3", "5 + 3 = 2 **3", "2**3 + 1 = 9", "x**2 + 1 = 5",
                                  "(1 + 1)**2 + 1 = 5", "5 + 3 = 2 **3 exactly"])
def test_a_power_is_not_read_by_the_plain_grammar(text):
    assert grammar(text) == []
    assert verdict(text) != "BROKEN"


@pytest.mark.parametrize("text,expected", [
    ("2 + 2 = 4 **(verified)**", [("2 + 2", "4")]),
    ("in bold: 2 + 2 = 4** and on", [("2 + 2", "4")]),          # a closing run with no opener
    ("2 + 2 = 4 **note the next line", [("2 + 2", "4")]),       # an opening run with no closer, before a word
    ("2 + 2 = 4 **(see the next line", [("2 + 2", "4")]),       # and before a bracket
    ("2 + 2 = 4 *so* it is", [("2 + 2", "4")]),
    ("2 + 2 = 4 **3 apples**", [("2 + 2", "4")]),               # a pair: taken out, and the number stands
])
def test_what_was_read_beside_stars_is_still_read(text, expected):
    assert grammar(text) == expected


# ── left alone ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text", ["2 + 2 = __4__", "2 + 2 = *4*", "2 + 2 = _4_", "2 + 2 = `4`", "2 + 2 = ~~4~~",
                                  "2 + 2 = <b>4</b>", "15% of 200 is __30__", "15% of 200 is ~~30~~"])
def test_marks_this_change_does_not_touch_are_still_not_read(text):
    """Underscores are letters in a name, one star is the multiplication sign, and a struck-out value is not
    asserted at all. None of these is taken out, and none of these sentences gets a verdict."""
    assert unmarked(text) == text
    assert verdict(text) not in ("HOLDS", "BROKEN")
