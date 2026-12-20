"""Phase 2 of the language plan (2026-12-19): who says it (attribution), where it is written (citation), what it
points at (ambiguous), and the wider readers for crowds, superlatives, dated events and counts. Every flag is a span
of the text, CANNOT_CHECK, never a verdict on the claim."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("CONCORDANCE_MEMO", "0")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from concordance_core.audit import audit, language_flags  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402

CFG = EngineConfig(skip_schema_validation=True)


def _kinds(t):
    return [(f["kind"], f["phrase"]) for f in language_flags(t)]


@pytest.mark.parametrize("t,phrase", [
    ("According to the Dunmore Port Authority, traffic doubled.", "According to the Dunmore Port Authority"),
    ("Dr. Wen Holt said the bridge is safe.", "Dr. Wen Holt said"),
    ("The town treasurer reported a surplus.", "The town treasurer reported"),
    ("Its chair, Ida Moss, told reporters the vote was close.", "Its chair, Ida Moss, told reporters"),
    ("Hollis and colleagues note that yields rose.", "Hollis and colleagues note"),
    ("Rates are fixed, per the lender's terms.", "per the lender's terms"),
])
def test_a_named_source_is_an_attribution(t, phrase):
    got = [f for f in language_flags(t) if f["kind"] == "attribution"]
    assert [f["phrase"] for f in got] == [phrase], _kinds(t)
    assert got[0]["status"] == "CANNOT_CHECK"


@pytest.mark.parametrize("t", [
    "It said nothing.", "We found the keys.", "They say it rains.", "The plan calls for two cups of flour.",
    "Ann Vale wrote three novels.", "Experts say it is safe.",
])
def test_not_an_attribution(t):
    assert not [f for f in language_flags(t) if f["kind"] == "attribution"], _kinds(t)


@pytest.mark.parametrize("t,phrase", [
    ("Yields rose 4% (Okafor et al., 2021).", "(Okafor et al., 2021)"),
    ("See doi:10.5555/abc.12 for the method.", "doi:10.5555/abc.12"),
    ("The table is at https://example.org/t1.csv.", "https://example.org/t1.csv"),
    ("Naomi's words are in Ruth 1:16.", "Ruth 1:16"),
])
def test_a_reference_is_a_citation(t, phrase):
    assert ("citation", phrase) in _kinds(t), _kinds(t)


@pytest.mark.parametrize("t", ["We meet At 10:30 sharp.", "The ratio was 3:2.", "Section 4 covers it."])
def test_not_a_citation(t):
    assert not [f for f in language_flags(t) if f["kind"] == "citation"], _kinds(t)


@pytest.mark.parametrize("t,phrase", [
    ("Sales fell last quarter.", "last quarter"),
    ("The mill closed three years ago.", "three years ago"),
    ("Recently the fee went up.", "Recently"),
    ("The ORB approved the plan.", "The ORB"),
])
def test_an_unanchored_time_or_an_unspelled_acronym_is_ambiguous(t, phrase):
    assert ("ambiguous", phrase) in _kinds(t), _kinds(t)


@pytest.mark.parametrize("t", [
    "The Ostrow River Board (ORB) approved the plan. The ORB meets monthly.",
    "The Ostrow River Board approved it, and the ORB meets monthly.",
    "The CEO met the FDA in the US.",
    "Chapter IV covers it.",
])
def test_a_spelled_out_or_known_acronym_is_not_ambiguous(t):
    assert not [f for f in language_flags(t) if f["kind"] == "ambiguous"], _kinds(t)


def test_an_acronym_a_check_reads_is_not_flagged():
    r = audit("TLS 1.0 is deprecated.", CFG, seal=False)
    assert r["verdict"] == "HOLDS", r


@pytest.mark.parametrize("t,kind,phrase", [
    ("Nutritionists recommend oats.", "unnamed_authority", "Nutritionists recommend"),
    ("The fee, which critics say is unfair, rose.", "unnamed_authority", "critics say"),
    ("Sources close to the mayor say she will run.", "unnamed_authority", "Sources close to the mayor say"),
    ("It is the leading supplier in the state.", "superlative", "the leading supplier"),
    ("She is its longest-serving judge.", "superlative", "its longest-serving judge"),
    ("He was elected mayor in 1988.", "dated_event", "elected mayor in 1988"),
    ("The ferry carries forty cars.", "count", "carries forty cars"),
])
def test_wider_readers(t, kind, phrase):
    assert (kind, phrase) in _kinds(t), _kinds(t)


@pytest.mark.parametrize("t", [
    "Harvard nutritionists say oats help.", "The critics say it is late.", "The room covers 400 square feet.",
    "The course takes 20 minutes.", "Its interest rate is 5%.", "The Pinecrest Library is open.",
])
def test_wider_readers_leave_these_alone(t):
    assert not [f for f in language_flags(t)
                if f["kind"] in ("unnamed_authority", "superlative", "count")], _kinds(t)


def test_new_flags_are_asked_about_and_never_break_a_claim():
    r = audit("According to the Vell Gazette, the fair began in 1971. Last year 9,000 came, and 9,000 + 1,000 = "
              "10,000.", CFG, seal=False)
    assert r["verdict"] == "PARTIAL"
    kinds = {q["kind"] for q in r["questions"]}
    assert {"attribution", "ambiguous", "dated_event"} <= kinds
