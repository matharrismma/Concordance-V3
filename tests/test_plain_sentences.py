"""Plain sentences the checker did not read (2026-12-19).

"Half of 90 is 40" and "the simple interest on $12,000 at 6% for 3 years is $2,160" reached no verifier, so the site
answered them with a reading list instead of a verdict, and the structured-form template for the first offered
90 = 40, dropping "half of". Pinned here: (1) a part or multiple in words ("half of", "two thirds of", "twice") and
simple interest, in the statement and the question form, HOLD when right and BREAK when wrong; (2) the near misses
stay unread, a miss and never a guess; (3) the template keeps a word that acts on a lone number as a slot to fill.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance_core.audit import audit, extract, structured_hint  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402

CFG = EngineConfig(skip_schema_validation=True)


def _read_by(text):
    return [s["extractor"] for s in extract(text)]


def _verdict(text):
    return audit(text, CFG, seal=False)["verdict"]


@pytest.mark.parametrize("right,wrong", [
    ("Half of 90 is 45.", "Half of 90 is 40."),
    ("Is half of 90 is 45 true?", "Is half of 90 is 40 true?"),
    ("Is half of 90 45?", "Is half of 90 40?"),
    ("Is half of 90 equal to 45?", "Is half of 90 equal to 40?"),
    ("A third of 90 = 30", "A third of 90 = 31"),
    ("Two thirds of 90 is 60.", "Two thirds of 90 is 66."),
    ("Three quarters of 200 is 150.", "Three quarters of 200 is 175."),
    ("Half of 1.5 million is 750,000.", "Half of 1.5 million is 7,500."),
    ("Twice 7 is 14.", "Twice 7 is 15."),
    ("Double $45 is $90.", "Double $45 is $80."),
])
def test_a_part_or_multiple_in_words_is_read(right, wrong):
    assert _read_by(right) == ["part_of"] and _read_by(wrong) == ["part_of"]
    assert _verdict(right) == "HOLDS"
    assert _verdict(wrong) == "BROKEN"


@pytest.mark.parametrize("text", [
    "Is half of 90 is 40 true?", "Is half of 90 40?", "Twice 7 is 15.",
    "Is the simple interest on $12,000 at 6% for 3 years $2,160?",
    "The principal is $12,000 and the simple interest at 6% for 3 years is $2,160.",
])
def test_each_quote_reads_again_on_its_own(text):
    """A host re-reads a claim from its quote alone (concordance-2's candidate routing does): the quote of the question
    form keeps its "Is ... ?", or the claim read in the sentence is lost when it is checked."""
    for step in extract(text):
        again = extract(step["claim"])
        assert [s["spec"] for s in again] == [step["spec"]], (step["claim"], again)


def test_the_question_quotes_the_claim_not_the_question_word():
    assert extract("Is half of 90 is 40 true?")[0]["claim"] == "half of 90 is 40"
    assert extract("Half of 90 is 40.")[0]["spec"]["params"]["expr_a"] == "90/2"
    assert extract("Two thirds of 90 is 60.")[0]["spec"]["params"]["expr_a"] == "2*90/3"


@pytest.mark.parametrize("text", [
    "Half of 90 workers is 40.",          # a unit between: which 90?
    "One and a half of 90 is 45.",        # not half of 90
    "Half of 8 + 1 = 5",                  # two readings
    "Half of 90 is 45%.",                 # 45% is not 45
    "thirds of 9 is 3",                   # no count
    "half of 90 40?",                     # a question needs its "is"
    "Is a quarter of 100 25%?",
])
def test_near_misses_stay_unread(text):
    assert "part_of" not in _read_by(text)


@pytest.mark.parametrize("right,wrong", [
    ("The simple interest on $12,000 at 6% for 3 years is $2,160.",
     "The simple interest on $12,000 at 6% for 3 years is $2,000."),
    ("Is the simple interest on $12,000 at 6% for 3 years $2,160?",
     "Is the simple interest on $12,000 at 6% for 3 years $2,000?"),
    ("Simple interest: $12,000 at 6% for 3 years = $2,160.",
     "Simple interest: $12,000 at 6% for 3 years = $2,016."),
    ("I paid $2,160 in simple interest on a $12,000 loan at 6% for 3 years.",
     "I paid $2,600 in simple interest on a $12,000 loan at 6% for 3 years."),
    ("The principal is $12,000 and the simple interest at 6% for 3 years is $2,160.",
     "The principal is $12,000 and the simple interest at 6% for 3 years is $1,260."),
    ("$5,000 earns simple interest of $750 at 5% over 3 years.",
     "$5,000 earns simple interest of $775 at 5% over 3 years."),
    ("The simple interest on $10,000 at 4% for 18 months is $600.",
     "The simple interest on $10,000 at 4% for 18 months is $720."),
])
def test_simple_interest_is_read_in_any_order(right, wrong):
    assert "simple_interest" in _read_by(right) and "simple_interest" in _read_by(wrong)
    assert _verdict(right) == "HOLDS"
    assert _verdict(wrong) == "BROKEN"


@pytest.mark.parametrize("text", [
    "$12,000 at 6% for 3 years is $2,160.",                                    # no "simple interest": could be compound
    "The simple interest on $12,000 at 6% is $2,160.",                         # no term
    "The simple interest on $12,000 at 6% for 3 years on $9,000 is $2,160.",   # three amounts
    "The simple interest on $12,000 at 0.5% a month for 3 years is $2,160.",   # a monthly rate is not an annual rate
])
def test_simple_interest_with_a_slot_missing_or_doubled_is_not_read(text):
    assert "simple_interest" not in _read_by(text)


def test_the_template_keeps_a_word_that_acts_on_a_lone_number():
    t = structured_hint("Half of 90 workers is 40")["template"]["params"]
    assert t["expr_a"] == "<Half of 90 workers>" and t["expr_b"] == "40"
    assert structured_hint("90 is 40")["template"]["params"] == {"expr_a": "90", "expr_b": "40"}
    assert structured_hint("$90 is $40")["template"]["params"]["expr_a"] == "90"
