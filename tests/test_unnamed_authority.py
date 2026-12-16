"""An unnamed authority is not a source (2026-12-15).

"Studies show …", "experts agree …", "it is well known …" lean on someone the text never names. The auditor flags
the phrase as CANNOT_CHECK with its reason and never calls it wrong; a number in the same sentence is still checked
(the arithmetic holds or breaks whoever says it), and the headline cannot be HOLDS while the attribution stands
unchecked. A named or specific source is left alone.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance_core.audit import audit, unnamed_authorities  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402

CFG = EngineConfig(skip_schema_validation=True)


@pytest.mark.parametrize("t", [
    "Experts agree coffee is healthy.",
    "Many experts agree coffee is healthy.",
    "Studies show red wine is good for you.",
    "So studies show the sky is green.",
    "Research has shown that sugar is addictive.",
    "According to experts, butter is fine.",
    "It is well known that the moon is far away.",
    "Everyone knows carrots help your eyes.",
])
def test_unnamed_authority_is_cannot_check_never_wrong(t):
    r = audit(t, CFG, seal=False)
    assert r["verdict"] == "NOTHING_TO_CHECK", r
    assert r.get("broken", 0) == 0
    flags = [f for f in r["flags"] if f["kind"] == "unnamed_authority"]
    assert len(flags) == 1 and flags[0]["status"] == "CANNOT_CHECK"
    assert "unnamed authority" in flags[0]["reason"] and "not called wrong" in flags[0]["reason"]
    assert "Can't check" in r["note"]


def test_the_math_beside_it_is_still_checked_and_the_headline_is_partial():
    r = audit("Studies show that a $300,000 mortgage at 6% for 30 years is $1,798.65 a month.", CFG, seal=False)
    assert r["held"] == 1 and r["verdict"] == "PARTIAL", r
    assert any("cannot_check" in [x["status"]] + x.get("also", []) for x in r["coverage"]["sentences"]) and not r["coverage"]["complete"]


def test_a_wrong_number_beside_it_still_breaks():
    r = audit("Studies show 2 + 2 = 5.", CFG, seal=False)
    assert r["verdict"] == "BROKEN" and r["flags"]


@pytest.mark.parametrize("t", [
    "Harvard researchers found that the drug works.",
    "Yale scientists say the sky is blue.",
    "These experts say the sky is blue.",
    "The 2020 study found that coffee is fine.",
    "2 + 2 = 4",
    "My mortgage is $300,000 at 6% for 30 years and the payment is $1,798.65 a month.",
])
def test_named_sources_and_plain_claims_are_not_flagged(t):
    assert unnamed_authorities(t) == [], t
    r = audit(t, CFG, seal=False)
    assert not [f for f in r.get("flags", []) if f["kind"] == "unnamed_authority"]
