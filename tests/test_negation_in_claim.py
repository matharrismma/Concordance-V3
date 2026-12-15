"""A negation inside the claim (2026-12-15): a sentence that denies a claim is never checked as asserting it.

"A force of 10 N on a 2 kg mass does not give an acceleration of 7 m/s^2" is true, and read BROKEN: the slot
readers took the numbers and stepped over the "not" between them, and _governor only read the sentence around the
quote. audit._negation_ignored reads the quote again with its negation made positive; when the same reader gives the
same packet, the negation was ignored and the claim is declined. Readers that take a negation into their packet
("2024 is not a leap year", "7 is not prime") keep their verdicts. Every case of tools/negations.py is pinned here.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import negations  # noqa: E402
from concordance_core.audit import audit  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402

CFG = EngineConfig(skip_schema_validation=True)


def _got(text):
    r = audit(text, CFG, seal=False)
    return r, ("BROKEN" if r.get("broken") else ("HOLDS" if r.get("held") else None))


@pytest.mark.parametrize("text", negations.DENIED)
def test_a_denied_claim_is_declined_never_broken(text):
    r, got = _got(text)
    assert got is None, (got, text)
    assert r["verdict"] == "INCOMPLETE"
    assert r["coverage"]["governed"], text


@pytest.mark.parametrize("text", negations.ASSERTED)
def test_its_positive_twin_still_breaks(text):
    assert _got(text)[1] == "BROKEN", text


@pytest.mark.parametrize("text,want", negations.READ)
def test_a_reader_that_takes_the_negation_keeps_its_verdict(text, want):
    assert _got(text)[1] == want, text


def test_the_governor_names_the_negation():
    r, _ = _got("A $300,000 loan at 6% for 30 years never has a monthly payment of $2,100.")
    assert r["coverage"]["governed"][0]["by"].lower() == "never"


def test_the_tool_measures_every_case_right():
    right, wrong, unread, _ = negations.run(str(ROOT / "src"))
    assert (right, wrong, unread) == (len(negations.CASES), 0, 0)
