"""A LONG RUN OF BLANKS IS SHORTENED FOR THE READERS (2026-12-04, the owner's yes to "clamp long runs of blank
space before reading, the way long digit runs already are").

Reader patterns let blanks stand between the parts of a claim and are tried from every character of the text, so
a run of N blanks cost the reading pass N * N steps or worse. Measured before the change: one small claim followed
by 3,000 spaces took about 5 s on every text route, and by 19,965 spaces (a text at the size bound) 180 s.

What is pinned here:
  * what the shortening keeps: the first and last MAX_BLANKS // 2 characters of the run and one of each kind of
    blank that stood only between them, so a line break stays a line break;
  * both entry points give the readers the shortened text, with the digit clamp applied first;
  * a text with long runs gets the report the same text gets with short ones, quotes included, and a run of
    padding no longer stops a reader's bounded window;
  * the time;
  * the attribution frame steps over the blanks that open a text (the same cost, in the de-identifying step).
"""
from __future__ import annotations

import random
import re
import sys
import time

import pytest

from concordance_core import audit as A
from concordance_core import context as CX
from concordance_core.config import EngineConfig

C = EngineConfig()
HALF = A.MAX_BLANKS // 2


def report(text):
    return A.audit(text, C, seal=False, index=False, card=False)


def findings(text):
    return [(r["claim"], r["status"]) for r in report(text)["results"]]


# ---------------------------------------------------------------- what the shortening keeps

def test_the_bound():
    assert A.MAX_BLANKS == 8


SHORTENED = [  # (a run, the run the readers are given)
    (" " * 8, " " * 8),                                        # at the bound: as written
    ("\n\t \r" * 2, "\n\t \r" * 2),
    (" " * 9, " " * 8),
    (" " * 3000, " " * 8),
    ("\n" * 3000, "\n" * 8),
    ("\t" * 40, "\t" * 8),
    (" " * 40, " " * 8),                             # no-break spaces
    ("\r\n" * 40, "\r\n" * 4),
    ("\t" + " " * 20 + "\n", "\t   " + "   \n"),               # the same start and the same end
    (" " * 10 + "\n" + " " * 10, "    \n    "),                # a line break that stood only between them is kept
    (" " * 10 + "\n\n\n" + " " * 10, "    \n    "),            # ... once
    (" " * 5 + "\r\n" + " " * 5, "    \r\n    "),              # each kind, in the order they came
    (" " * 4 + "\n\n\t\t\n " + " " * 4, "    \n\t     "),
    ("\n" + " " * 20 + "\n\n" + " " * 20, "\n   " + "    "),   # a kind the start already holds is not added
    (" " * 10 + "\n" * 10, "    " + "\n\n\n\n"),               # nor one the end holds
    ("\n" * 10 + " " * 10, "\n\n\n\n" + "    "),
]


@pytest.mark.parametrize("run, given", SHORTENED)
def test_a_run_is_shortened_to(run, given):
    assert A._clamp_blanks(run) == given
    assert A._clamp_blanks("a" + run + "b") == "a" + given + "b"


def test_every_run_in_a_text_is_shortened_and_nothing_else_is_touched():
    text = "one" + " " * 50 + "two\tthree" + "\n" * 50 + "four  five" + "\t" * 9
    assert A._clamp_blanks(text) == "one" + " " * 8 + "two\tthree" + "\n" * 8 + "four  five" + "\t" * 8
    assert A._clamp_blanks("no long run here,  at all\n") == "no long run here,  at all\n"
    assert A._clamp_blanks("") == ""


def test_every_blank_character_is_covered():
    for blank in (chr(i) for i in range(sys.maxunicode + 1) if chr(i).isspace()):
        assert A._clamp_blanks("a" + blank * 100 + "b") == "a" + blank * A.MAX_BLANKS + "b", hex(ord(blank))


def test_what_the_shortening_keeps():
    rng = random.Random(20261204)
    kinds = [" ", "\t", "\n", "\r", " ", " ", "\x0c"]
    for _ in range(400):
        alphabet = rng.sample(kinds, rng.randint(1, len(kinds)))
        run = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 60)))
        short = A._clamp_blanks(run)
        if len(run) <= A.MAX_BLANKS:
            assert short == run
            continue
        assert short[:HALF] == run[:HALF] and short[-HALF:] == run[-HALF:]
        assert set(short) == set(run)                                  # the same kinds of blank
        between = short[HALF:-HALF]
        assert len(set(between)) == len(between) and not set(between) & set(run[:HALF] + run[-HALF:])
        assert A._clamp_blanks(short) == short                         # shortening twice changes nothing more
        assert A._clamp_blanks("x" + run + "y" + run + "z").split() == ["x", "y", "z"]


# ---------------------------------------------------------------- the readers are given the shortened text

GIVEN = [
    ("Note that 2 + 2 = 4" + " " * 600 + "and **so**" + "\n" * 600 + "on",
     "Note that 2 + 2 = 4" + " " * 8 + "and so" + "\n" * 8 + "on"),
    # the digit clamp writes a blank on each side of its marker, so it goes first
    ("x" + " " * 8 + "1" * 50 + " " * 8 + "y", "x" + " " * 8 + "(large number)" + " " * 8 + "y"),
]


@pytest.mark.parametrize("entry", ["extract", "audit"])
@pytest.mark.parametrize("text, given", GIVEN)
def test_the_readers_are_given_the_shortened_text(entry, text, given, monkeypatch):
    seen, readers = [], A._extract_run
    monkeypatch.setattr(A, "_extract_run", lambda t: seen.append(t) or readers(t))
    A._extract_memo.cache_clear()
    try:
        A.extract(text) if entry == "extract" else report(text)
    finally:
        A._extract_memo.cache_clear()
    assert seen == [given]


# ---------------------------------------------------------------- the report is the short text's report

SENTENCES = [  # {} is where the run goes
    "2 + 2 ={}4", "2 + 2 ={}5", "2 +{}2 = 4", "It is not true that{}2 + 2 = 5", "2 + 2 = 4,{}so 4 * 3 = 12",
    "2 + 2 = 5,{}so 5 * 3 = 15", "2 + 2 = 4{}+ 1", "Total:{}2 + 2 = 4",
    "2 + 2 = 4{}and the cat sat on the mat for a long while today", "15% of 80 is{}12", "15% of{}80 is 12",
    "a 240,000 loan on a 300,000 property is{}80% LTV", "**2 + 2 ={}4**", "2 + 2 ={}**4**",
    "2 + 2 = 4{}**and** 3 + 3 = 6", "my mom said{}2 + 2 = 4", "no claim{}at all",
]


@pytest.mark.parametrize("blank", [" ", "\n", "\t", " "])
@pytest.mark.parametrize("sentence", SENTENCES)
def test_a_long_run_gets_the_report_of_the_short_one(sentence, blank):
    short = sentence.format(blank * A.MAX_BLANKS)
    for n in (A.MAX_BLANKS + 1, 600):
        long = sentence.format(blank * n)
        assert report(long) == report(short)
        assert A.extract(long) == A.extract(short)


def test_what_the_padded_sentences_come_to():
    gap = " " * 600
    assert findings("2 + 2 =" + gap + "4") == [("2 + 2 = 4", "CONFIRMED")]
    assert findings("2 + 2 =" + gap + "5") == [("2 + 2 = 5", "MISMATCH")]
    assert findings("It is not true that" + gap + "2 + 2 = 5") == [("2 + 2 = 5", "DECLINED")]
    chained = report("2 + 2 = 4," + gap + "so 4 * 3 = 12")
    assert chained["verdict"] == "HOLDS" and chained["results"][1]["uses"] == ["a1"]
    rest = report("2 + 2 = 4" + gap + "and the cat sat on the mat for a long while today")
    assert rest["verdict"] == "PARTIAL"
    assert rest["coverage"]["unchecked_text"] == ["and the cat sat on the mat for a long while today"]


def test_a_line_break_in_a_long_run_still_ends_the_line():
    # the right side of an equality is read to the end of its line
    assert findings("2 + 2 = 4" + " " * 600 + "+ 1") == [("2 + 2 = 4 + 1", "MISMATCH")]
    assert findings("2 + 2 = 4" + " " * 300 + "\n" + " " * 300 + "+ 1") == [("2 + 2 = 4", "CONFIRMED")]
    assert findings("2 + 2 = 4" + "\n" * 600 + "+ 1") == [("2 + 2 = 4", "CONFIRMED")]


def test_quotes_are_whitespace_normalised_and_cite_the_text_as_sent():
    text = "Total:" + "\n" * 50 + "2 +" + " " * 600 + "2 =" + "\t" * 600 + "**4**"
    r = report(text)
    assert [(x["claim"], x["status"]) for x in r["results"]] == [("2 + 2 = **4**", "CONFIRMED")]
    assert r["verdict"] == "HOLDS" and r["coverage"]["unchecked_text"] == []
    assert r["results"][0]["claim"] in " ".join(text.split())


def test_padding_no_longer_stops_a_bounded_window():
    # the reader allows 45 characters between the loan and what it is set against; 60 spaces used to exhaust that,
    # and the padded sentence then got no verdict from this reader. It now reads as the sentence with less padding.
    padded = "a 240,000 loan" + " " * 60 + "on a 300,000 property is 80% LTV"
    tight = "a 240,000 loan on a 300,000 property is 80% LTV"
    assert findings(padded) == findings(tight) == [("240,000 loan on a 300,000 property is 80% LTV", "CONFIRMED")]
    wrong = "a 240,000 loan" + " " * 60 + "on a 300,000 property is 70% LTV"
    assert findings(wrong) == [("240,000 loan on a 300,000 property is 70% LTV", "MISMATCH")]


# ---------------------------------------------------------------- the attribution frame

FRAMED = [  # (text, where its leading attribution frame ends; 0 = no frame)
    ("my mom said 2 + 2 = 4", 12), ("my mom said that 2 + 2 = 4", 17), ("according to the manual, 2 + 2 = 4", 25),
    ("my mom said   ", 14), ("2 + 2 = 4", 0), ("the weather is fine", 0), ("", 0),
]


@pytest.mark.parametrize("lead", ["", " ", "   ", "\n\t ", "  ", " " * 500])
@pytest.mark.parametrize("text, end", FRAMED)
def test_blanks_before_an_attribution_frame_are_counted_in_its_offset(text, end, lead):
    assert CX._framing_end(lead + text) == (len(lead) + end if end else 0)


def test_no_text_has_no_frame():
    assert CX._framing_end(None) == 0


def test_a_frame_after_leading_blanks_is_held_home_whole():
    text = "  \n my mom said 2 + 2 = 4"
    s = CX.decontextualize(text, minimal=True)
    assert (s.framing(), s.travels(), s.reattach()) == ("  \n my mom said ", "2 + 2 = 4", text)


def test_the_blanks_stepped_over_are_the_ones_the_pattern_calls_blank():
    blank = re.compile(r"\s")
    assert all(bool(blank.match(chr(i))) == chr(i).isspace() for i in range(sys.maxunicode + 1))


# ---------------------------------------------------------------- the time (each took 10 s or more before)

@pytest.mark.parametrize("blank", [" ", "\n", " \t\n\r  "])
def test_a_long_blank_run_is_read_fast(blank):
    text = "Note that 2 + 2 = 4" + (blank * 6000)[:6000] + "and that is all."
    A._extract_memo.cache_clear()
    t0 = time.perf_counter()
    found = findings(text)
    assert time.perf_counter() - t0 < 2.0
    assert found == [("2 + 2 = 4", "CONFIRMED")]


def test_numbers_far_apart_are_read_fast():
    text = ("12" + " " * 64) * 200
    A._extract_memo.cache_clear()
    t0 = time.perf_counter()
    assert A.extract(text) == []
    assert time.perf_counter() - t0 < 2.0


def test_blanks_that_open_a_text_cost_no_more_than_their_length():
    # the cost came when NO frame follows: the pattern then tried every way to share the run between two of its gaps
    text = " \t\n " * 3000 + "2 + 2 = 4"
    t0 = time.perf_counter()
    s = CX.decontextualize(text, minimal=True)
    assert time.perf_counter() - t0 < 2.0
    assert (s.travels(), s.framing()) == (text, "")
