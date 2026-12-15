"""What one request may cost (2026-12-10). Each step had its own eight seconds, and a body holds thousands of steps."""
from __future__ import annotations

import time

from concordance_core import derivation


def step(a, b):
    return {"domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": a, "expr_b": b}}}


def test_one_request_has_one_share_of_the_clock(monkeypatch):
    ran = []

    def slow(domain, spec):
        ran.append(1)
        time.sleep(0.05)
        return {"status": "CONFIRMED", "detail": "", "data": {}}
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")
    monkeypatch.setattr(derivation, "verify_step", slow)
    monkeypatch.setattr(derivation, "_DERIVATION_BUDGET_S", 0.2)
    out = derivation.verify_derivation([step(f"2 + {n}", str(n + 2)) for n in range(400)])
    assert len(ran) < 10 and out["verdict"] == "SYSTEM_ERROR" and len(out["trail"]) == 400
    assert "not checked" in out["trail"][-1]["detail"]


def test_a_step_left_unchecked_hides_no_falsehood_and_is_not_remembered(monkeypatch):
    claims = [step("2 + 2", "4"), step("2 + 2", "5")]
    monkeypatch.setattr(derivation, "_DERIVATION_BUDGET_S", -1.0)
    assert derivation.verify_derivation(claims)["verdict"] == "SYSTEM_ERROR"      # neither BROKEN nor HOLDS: not checked
    monkeypatch.setattr(derivation, "_DERIVATION_BUDGET_S", 30.0)
    assert derivation.verify_derivation(claims)["verdict"] == "BROKEN"


def test_with_every_slot_taken_a_true_claim_is_shed_as_our_failure_and_logged(caplog):
    """Never a false HOLDS and never a BROKEN, and the operator can see that it happened."""
    held = 0
    while derivation._SLOTS.acquire(blocking=False):
        held += 1
    try:
        for domain, spec in (("statistics", {"STAT_VERIFY": {"estimate": 1.0, "ci_low": 0.0, "ci_high": 2.0}}),
                             ("mathematics", step("2 + 2", "4")["spec"])):
            caplog.clear()
            assert derivation.verify_step(domain, spec)["status"] == "ERROR"
            assert "saturated" in caplog.text
    finally:
        for _ in range(held):
            derivation._SLOTS.release()
