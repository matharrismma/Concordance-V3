"""Money sentences in any word order (2026-12-15): slotfill.MONEY took the place of four fixed-order regexes.

"My mortgage is $300,000 at 6% for 30 years and the payment is $1,798.65 a month" reached no verifier while
"a $300,000 mortgage at 6% for 30 years is $1,798.65 a month" held. Each reader now sorts the numbers of a sentence
by what they carry (a rate, a term, a monthly amount, an amount) and fills the packet from the labels, so word order
does not matter. Pinned here: (1) the right number in many orders HOLDS; (2) its wrong twin BREAKS; (3) a sentence
with a slot missing or doubled extracts nothing — a miss stays a miss; (4) two readings the regexes got wrong — a
scale ("$300k" read as 300) and a stated compounding frequency (monthly read as annual) — are read as written.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance_core.audit import audit, extract  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402

CFG = EngineConfig(skip_schema_validation=True)


def _names(text):
    return [s["extractor"] for s in extract(text)]


def _holds(text, name):
    assert name in _names(text), text
    r = audit(text, CFG, seal=False)
    assert r["held"] == 1 and r["broken"] == 0, (text, r["results"])
    return r


def _breaks(text, name):
    assert name in _names(text), text
    r = audit(text, CFG, seal=False)
    assert r["broken"] == 1 and r["held"] == 0, (text, r["results"])


# ---- monthly loan payment: $300,000 at 6% for 30 years is $1,798.65 a month ----

LOAN_ORDERS = [
    "My mortgage is $300,000 at 6% for 30 years and the payment is {} a month.",
    "a $300,000 mortgage at 6% for 30 years is {} a month",
    "The monthly payment on a 30-year, $300,000 mortgage at 6% is {}.",
    "At 6% over 30 years, a $300,000 loan costs {} per month.",
    "I pay {} a month on a $300,000 mortgage at 6% for 30 years.",
    "We borrowed $300,000 for 30 years at 6% APR, so the payment is {} per month.",
    "a $300k mortgage at 6% for 30 years is {} a month",
    "We bought a $375,000 house with a $300,000 mortgage at 6% for 30 years, paying {} a month.",
]


@pytest.mark.parametrize("t", LOAN_ORDERS)
def test_loan_payment_any_order_holds(t):
    _holds(t.format("$1,798.65"), "loan_payment")


@pytest.mark.parametrize("t", LOAN_ORDERS)
def test_loan_payment_any_order_wrong_twin_breaks(t):
    _breaks(t.format("$2,100"), "loan_payment")


def test_loan_payment_term_in_payments():
    _holds("a $12,000 loan at 6% paid in 12 monthly payments is $1,032.80 a month", "loan_payment")


@pytest.mark.parametrize("t", [
    "I took out a big loan at the bank",
    "the loan was for 12 months",
    "a $300,000 mortgage at 6% for 30 years",                                     # no payment
    "a $300,000 mortgage at 6% or 7% for 30 years is $1,798.65 a month",          # two rates
    "a $300,000 mortgage at 0.5% a month for 30 years is $1,798.65 a month",      # a monthly rate is not annual
    "a $300,000 mortgage at 6% for 30 years is $1,798.65",                        # no month: could be anything
    "a $375,000 price and a $300,000 balance at 6% for 30 years is $1,798.65 a month",  # unlabelled pair
    "My salary is $5,000 a month and I am 30 years old with a 6% raise",          # no loan word
])
def test_loan_payment_near_misses_extract_nothing(t):
    assert "loan_payment" not in _names(t), t


# ---- compound growth ----

@pytest.mark.parametrize("t", [
    "$10,000 at 5% compounded annually for 10 years grows to $16,288.95",
    "Invest $10,000 for 10 years at 5% compounded annually and you get $16,288.95.",
    "After 10 years of 5% annual compounding, $10,000 becomes $16,288.95.",
    "With interest compounded yearly at 5%, $10,000 is worth $16,288.95 after 10 years.",
])
def test_compound_any_order_holds(t):
    _holds(t, "compound_interest")


def test_compound_wrong_twin_breaks():
    _breaks("Invest $10,000 for 10 years at 5% compounded annually and you get $17,000.", "compound_interest")


def test_compound_reads_a_stated_frequency():
    # 10000·(1 + .05/12)^120 = 16,470.09; the regex read "monthly" as annual and called this BROKEN
    r = _holds("$10,000 at 5% compounded monthly for 10 years grows to $16,470.09", "compound_interest")
    assert extract("$10,000 at 5% compounded monthly for 10 years grows to $16,470.09")[0]["spec"]["FIN_VERIFY"][
        "compounding_per_year"] == 12, r


@pytest.mark.parametrize("t", [
    "$10,000 at 5% for 10 years grows to $16,288.95",                      # no 'compound': could be simple
    "$10,000 at 5% compounded continuously for 10 years grows to $16,487.21",  # continuous is another formula
    "$10,000 at 5% compounded monthly or quarterly for 10 years grows to $16,470.09",  # two frequencies
    "$10,000 and $5,000 at 5% compounded for 10 years",                    # no result verb
])
def test_compound_near_misses_extract_nothing(t):
    assert "compound_interest" not in _names(t), t


# ---- LTV and DSCR ----

@pytest.mark.parametrize("t", [
    "We borrowed 240,000 against a home appraised at 300,000, an LTV of 80%.",
    "The LTV is 80% on a $300,000 home with a $240,000 mortgage.",
    "At an 80% loan-to-value, a $300,000 property carries a $240,000 loan.",
])
def test_ltv_any_order_holds(t):
    _holds(t, "ltv")


def test_ltv_wrong_twin_breaks():
    _breaks("The LTV is 90% on a $300,000 home with a $240,000 mortgage.", "ltv")


@pytest.mark.parametrize("t", [
    "The DSCR is 1.055 with 24,000 NOI and 22,755 in annual debt service.",
    "With annual debt service of 22,755 and net operating income of 24,000, the debt service coverage ratio is 1.055.",
])
def test_dscr_any_order_holds(t):
    _holds(t, "dscr")


def test_dscr_wrong_twin_breaks():
    _breaks("The DSCR is 2.0 with 24,000 NOI and 22,755 in annual debt service.", "dscr")


@pytest.mark.parametrize("t", [
    "The LTV is 80% on a $300,000 home.",                                      # no loan amount
    "The LTV is 80% on a $300,000 home and a $250,000 home with a $240,000 loan.",  # two values
    "The DSCR is 1.055 with 24,000 NOI.",                                      # no debt service
])
def test_ratio_near_misses_extract_nothing(t):
    assert not ({"ltv", "dscr"} & set(_names(t))), t
