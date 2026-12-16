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

from concordance_core.audit import audit, clauses, language_flags, sentences  # noqa: E402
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
    assert "opinion" not in _kinds(t), t


# ── the report ──────────────────────────────────────────────────────────────────────────────────────────────
def test_fixture_flags_and_accounts_for_every_sentence():
    r = audit(FIXTURE, CFG, seal=False)
    assert r["verdict"] == "NOTHING_TO_CHECK" and r.get("broken", 0) == 0
    kinds = [(f["kind"], f["phrase"]) for f in r["flags"]]
    assert kinds == [("dated_event", "founded in 1987"), ("count", "serves six towns"),
                     ("superlative", "Its first project"), ("dated_event", "opened in 2004"),
                     ("count", "employs 250 people"), ("unnamed_authority", "Studies show")], kinds
    assert all(f["status"] == "CANNOT_CHECK" and "not called wrong" in f["reason"] for f in r["flags"])
    rows = r["coverage"]["sentences"]
    assert [x["status"] for x in rows] == ["cannot_check"] * 3, rows
    assert all(x["sentence"] in FIXTURE for x in r["flags"])   # every flag quotes the text's own words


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


# ── clauses ─────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("t,want", [
    ("The cooperative was founded in 1987 and serves six towns.",
     ["The cooperative was founded in 1987", "and serves six towns."]),
    ("Its first project was a terminal, which opened in 2004 and employs 250 people.",
     ["Its first project was a terminal", "which opened in 2004", "and employs 250 people."]),
    ("The principal and the rate are fixed; the term is 30 years.",
     ["The principal and the rate are fixed", "the term is 30 years."]),
    ("The payment is $1,798.65 a month, and rates may rise.",
     ["The payment is $1,798.65 a month", "and rates may rise."]),
    ("My mortgage is $300,000 at 6% for 30 years and the payment is $1,798.65 a month.",
     ["My mortgage is $300,000 at 6% for 30 years and the payment is $1,798.65 a month."]),
    ("Bread and butter cost $3.", ["Bread and butter cost $3."]),
])
def test_clauses_are_spans_of_the_sentence(t, want):
    assert [t[a:b] for a, b in clauses(t)] == want


def test_fixture_clauses_each_have_a_status():
    r = audit(FIXTURE, CFG, seal=False)
    rows = r["coverage"]["sentences"]
    assert [c["status"] for c in rows[1]["clauses"]] == ["cannot_check"] * 3, rows[1]
    assert len(rows[0]["clauses"]) == 2 and "clauses" not in rows[2]
    assert r["coverage"]["clause_counts"] == {"checked": 0, "declined": 0, "cannot_check": 6, "uncheckable": 0,
                                              "not_read": 0}   # six clauses, six read, no residue


def test_a_hedge_beside_a_held_number_is_its_own_clause():
    r = audit("The loan of $300,000 at 6% for 30 years has a payment of $1,798.65 a month, and rates may rise.",
              CFG, seal=False)
    row = r["coverage"]["sentences"][0]
    assert r["verdict"] == "PARTIAL" and r["held"] == 1   # the clause after it is text nothing checked
    assert [c["status"] for c in row["clauses"]] == ["checked", "uncheckable"], row


# ── dated events and counts: read, named, never checked against a source the engine does not hold ───────────
@pytest.mark.parametrize("t,kind", [
    ("The cooperative was founded in 1987.", "dated_event"),
    ("The bridge opened on May 4, 2004.", "dated_event"),
    ("The charter was signed in March 1911.", "dated_event"),
    ("The terminal employs 250 people.", "count"),
    ("The district covers five counties.", "count"),
    ("The school enrolls about 1,200 students.", "count"),
])
def test_dated_events_and_counts_fire(t, kind):
    assert kind in _kinds(t), t


@pytest.mark.parametrize("t", [
    "The cooperative grew in 1987.",
    "The rate is 6% a year.",
    "He has $300 in savings.",
    "Payments open in the spring.",
    "The loan has a 6% rate.",
])
def test_dated_events_and_counts_stay_quiet(t):
    assert not {"dated_event", "count"} & set(_kinds(t)), t


def test_a_count_the_engine_checked_is_not_also_flagged():
    r = audit("The word 'apple' has 5 letters.", CFG, seal=False)
    assert r["held"] == 1 and r["verdict"] == "HOLDS", r
    assert not [f for f in r.get("flags", []) if f["kind"] == "count"]


# ── a count against the items it lists: the text held to itself ─────────────────────────────────────────────
@pytest.mark.parametrize("t,verdict", [
    ("The district serves five counties: Ash, Birch, Cedar and Dale.", "BROKEN"),
    ("The district serves four counties: Ash, Birch, Cedar and Dale.", "PARTIAL"),
    ("The board has three members (Ames, Bell, and Cole).", "PARTIAL"),
    ("The two founders: Ash and Birch.", "HOLDS"),
    ("The six towns — Ash, Birch, Cedar, Dale, Elm and Fir — joined.", "HOLDS"),
    ("The six towns — Ash, Birch, Cedar, Dale and Elm — joined.", "BROKEN"),
])
def test_a_count_is_held_to_its_list(t, verdict):
    r = audit(t, CFG, seal=False)
    assert r["verdict"] == verdict, r
    assert [x["extractor"] for x in r["results"]] == ["list_count"]


@pytest.mark.parametrize("t", [
    "It serves five counties, including Ash, Birch and Cedar.",
    "It serves five counties: Ash, Birch, Cedar, etc.",
    "Three firms: Smith and Sons, Jones, and Lee.",
    "The plan covers about five towns: Ash, Birch, Cedar and Dale.",
    "It serves five counties such as Ash and Birch.",
    "The term is 30 years: fixed.",
])
def test_a_list_that_may_be_partial_or_split_wrong_is_not_read(t):
    r = audit(t, CFG, seal=False)
    assert not [x for x in r["results"] if x["extractor"] == "list_count"], r
    assert r.get("broken", 0) == 0


# ── a quotation beside the passage it cites: read, and declined until a library holds the passage ───────────
@pytest.mark.parametrize("t,ref,q", [
    ('"In the beginning was the Word" (John 1:1)', "John 1:1", "In the beginning was the Word"),
    ('John 1:1 says, "In the beginning was the Word."', "John 1:1", "In the beginning was the Word."),
    ('“Blessed are the meek, for they” — Matthew 5:5', "Matthew 5:5", "Blessed are the meek, for they"),
    ('"Love is patient, love is kind" (1 Corinthians 13:4)', "1 Corinthians 13:4", "Love is patient, love is kind"),
])
def test_a_quotation_is_read_with_its_reference(t, ref, q):
    r = audit(t, CFG, seal=False)
    got = [x for x in r["results"] if x["extractor"] == "quotation"]
    assert len(got) == 1 and got[0]["status"] == "NOT_APPLICABLE" and r.get("broken", 0) == 0, r
    from concordance_core.audit import extract
    specs = [s["spec"]["LING_VERIFY"] for s in extract(t) if s["extractor"] == "quotation"]
    assert specs == [{"passage_ref": ref, "claimed_quotation": q}]


@pytest.mark.parametrize("t", [
    '"Too short" (John 1:1)',
    "John 1:1 is a verse.",
    '"In the beginning was the Word" was said.',
])
def test_no_quotation_without_four_words_and_a_reference(t):
    r = audit(t, CFG, seal=False)
    assert not [x for x in r["results"] if x["extractor"] == "quotation"]


def test_an_unread_clause_names_the_domain_whose_words_it_uses():
    r = audit("The loan principal is paid down annually and compounded.", CFG, seal=False)
    row = r["coverage"]["sentences"][0]
    assert row["status"] == "not_read" and row["nearest_domain"]["domain"] == "finance", row
    assert "principal" in row["nearest_domain"]["words"]
    r = audit("The bridge was painted blue in the spring.", CFG, seal=False)
    assert all("nearest_domain" not in x for x in r["coverage"]["sentences"])   # no one domain fits: nothing named
