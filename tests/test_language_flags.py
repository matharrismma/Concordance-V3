"""The language side of `audit`, phase 1 (2026-12-16): sentences, and the shapes arithmetic cannot check.

A superlative or an unnamed authority asserts something no held source covers: CANNOT_CHECK, never wrong, and the
headline cannot be HOLDS beside it. A hedge or an opinion asserts nothing checkable: UNCHECKABLE, listed, never
counted. No flag changes a number's verdict. Every sentence that says something is accounted for in
`coverage.sentences`; what nothing read is `not_read`, verbatim. The fixture is invented.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance_core.audit import audit, language_flags, sentences  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402

CFG = EngineConfig(skip_schema_validation=True)
FIXTURE = (ROOT / "tests" / "fixtures" / "language_001.txt").read_text(encoding="utf-8").strip()


def _kinds(t):
    return [f["kind"] for f in language_flags(t)]


# ── sentences ───────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("t,n", [
    ("One. Two! Three?", 3),
    ("The rate is 6.5% a year. The term is 30 years.", 2),
    ("Dr. Hale met Mr. Ames in the U.S. last spring. They agreed.", 2),
    ("J. R. Smith signed it. Then he left.", 2),
    ("The payment is $1,798.65 a month.", 1),
    ('He said "it holds." Then he checked.', 2),
    ("", 0),
])
def test_sentences_are_spans_of_the_text(t, n):
    spans = sentences(t)
    assert len(spans) == n, [t[a:b] for a, b in spans]
    for a, b in spans:
        assert t[a:b] == t[a:b].strip() and t[a:b]


# ── each family: five that fire, five that do not ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("t", [
    "Its first project was a grain terminal.",
    "It is the only bank in the county.",
    "The mill is the largest employer in the region.",
    "She was the first woman to fly the route.",
    "Sales hit a record high in March.",
])
def test_superlative_fires(t):
    assert "superlative" in _kinds(t), t


@pytest.mark.parametrize("t", [
    "The first payment is due in June.",
    "At first the loan looked cheap.",
    "Last year the rate was 6%.",
    "In the first place, the term is 30 years.",
    "Only two towns joined.",
])
def test_superlative_stays_quiet(t):
    assert "superlative" not in _kinds(t), t


@pytest.mark.parametrize("t", [
    "Costs may rise next year.",
    "The mayor reportedly signed it.",
    "The well is believed to be 300 years old.",
    "It could be the cause.",
    "Some say the bridge is unsafe.",
])
def test_hedge_fires(t):
    assert "hedge" in _kinds(t), t


@pytest.mark.parametrize("t", [
    "The terminal opened in May 2004.",
    "On 5 May the board met.",
    "The bridge is 300 years old.",
    "The payment is $1,798.65 a month.",
    "Mayfield has 4,000 residents.",
])
def test_hedge_stays_quiet(t):
    assert "hedge" not in _kinds(t), t


@pytest.mark.parametrize("t", [
    "The board should expand the terminal.",
    "You must refinance now.",
    "It is important to save.",
    "Rates are expected to fall.",
    "This is the best plan.",
])
def test_opinion_fires(t):
    assert "opinion" in _kinds(t), t


@pytest.mark.parametrize("t", [
    "The board expanded the terminal.",
    "The rate fell to 5%.",
    "The terminal employs 250 people.",
    "Mustard seed costs $3.",
    "The town was founded in 1987.",
])
def test_opinion_stays_quiet(t):
    assert _kinds(t) == [], t


# ── the report ──────────────────────────────────────────────────────────────────────────────────────────────
def test_fixture_flags_and_accounts_for_every_sentence():
    r = audit(FIXTURE, CFG, seal=False)
    assert r["verdict"] == "NOTHING_TO_CHECK" and r.get("broken", 0) == 0
    kinds = [(f["kind"], f["phrase"]) for f in r["flags"]]
    assert kinds == [("superlative", "Its first project"), ("unnamed_authority", "Studies show")], kinds
    assert all(f["status"] == "CANNOT_CHECK" and "not called wrong" in f["reason"] for f in r["flags"])
    rows = r["coverage"]["sentences"]
    assert [x["status"] for x in rows] == ["not_read", "cannot_check", "cannot_check"], rows
    assert rows[0]["text"] in FIXTURE   # the residue is the text's own words


def test_no_flag_changes_a_number():
    held = "The loan of $300,000 at 6% for 30 years has a payment of $1,798.65 a month."
    assert audit(held, CFG, seal=False)["verdict"] == "HOLDS"
    r = audit("Rates may rise. " + held, CFG, seal=False)
    assert r["held"] == 1 and r["broken"] == 0 and r["flags"][0]["kind"] == "hedge"
    assert {x["status"] for x in r["coverage"]["sentences"]} == {"uncheckable", "checked"}
    r = audit("It is the largest loan the bank made. " + held.replace("1,798.65", "1,900.00"), CFG, seal=False)
    assert r["verdict"] == "BROKEN" and r["flags"][0]["kind"] == "superlative"


def test_a_superlative_beside_a_held_number_is_not_holds():
    r = audit("The loan of $300,000 at 6% for 30 years, the largest loan in the county, has a payment of "
              "$1,798.65 a month.", CFG, seal=False)
    assert r["held"] == 1 and r["verdict"] == "PARTIAL", r
