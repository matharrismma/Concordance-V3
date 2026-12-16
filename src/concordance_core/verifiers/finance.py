"""Finance verifier (economic governance umbrella sibling).

Deterministic checks against public-domain financial-math identities:
the accounting equation (assets = liabilities + equity), discounted
cash-flow valuations (NPV, IRR), compound-interest formulas, and
present-value / future-value of money.

All formulas are public-domain (GAAP / IFRS basics, generic finance
literature). No external data required.

Checks performed:

  * finance.accounting_identity
      Assets == Liabilities + Equity (the fundamental balance-sheet
      identity). Tolerance configurable for floating-point.
  * finance.compound_interest
      A = P · (1 + r/n)^(n·t). Future value matches claim.
  * finance.npv
      NPV = Σ CF_t / (1 + r)^t. Computes against a list of cashflows
      and discount rate; matches claim.
  * finance.present_value
      PV = FV / (1 + r)^t. Single-period discount.

FIN_VERIFY packet shape (any subset of fields):
    {
      "assets": 1000.0, "liabilities": 600.0, "equity": 400.0,
      "tolerance": 1e-2,

      "principal": 1000.0, "rate": 0.05,
      "compounding_per_year": 12, "years": 10,
      "claimed_future_value": 1647.01,

      "cashflows": [-1000, 300, 400, 500, 200],
      "discount_rate": 0.10,
      "claimed_npv": 64.36,

      "future_value": 1100.0, "pv_discount_rate": 0.10, "pv_periods": 1,
      "claimed_present_value": 1000.0,
    }
"""
from __future__ import annotations
import math
from typing import Any, Dict, List

from .base import VerifierResult, na, error, clamp_tol, band
from .base import dispatch  # declarative run() driver


def verify_accounting_identity(spec: Dict[str, Any]) -> VerifierResult:
    """Assets == Liabilities + Equity."""
    name = "finance.accounting_identity"
    a = spec.get("assets")
    l = spec.get("liabilities")
    e = spec.get("equity")
    if a is None or l is None or e is None:
        return na(name)
    try:
        af, lf, ef = float(a), float(l), float(e)
    except (TypeError, ValueError):
        return error(name, "assets/liabilities/equity must be numeric")
    tol = clamp_tol(spec, "tolerance", 1e-2)
    actual_le = lf + ef
    diff = abs(af - actual_le)
    data = {"assets": af, "liabilities": lf, "equity": ef,
            "liab_plus_equity": actual_le, "diff": diff, "tolerance": tol,
            "reference": "Balance Sheet Identity (GAAP / IFRS)"}
    return band(name, actual_le, af, tol, "assets", data, fmt="{:,.4f}")


def verify_compound_interest(spec: Dict[str, Any]) -> VerifierResult:
    """A = P · (1 + r/n)^(n·t)."""
    name = "finance.compound_interest"
    p = spec.get("principal")
    r = spec.get("rate")
    n = spec.get("compounding_per_year", 1)
    t = spec.get("years")
    claimed = spec.get("claimed_future_value")
    if p is None or r is None or t is None or claimed is None:
        return na(name)
    try:
        pf = float(p)
        rf = float(r)
        nf = float(n)
        tf = float(t)
        cf = float(claimed)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if pf < 0:
        return error(name, f"principal cannot be negative ({pf})")
    if nf <= 0:
        return error(name, f"compounding_per_year must be > 0, got {nf}")
    if tf < 0:
        return error(name, f"years cannot be negative ({tf})")
    actual = pf * (1.0 + rf / nf) ** (nf * tf)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-4)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-2)
    diff = abs(actual - cf)
    threshold = max(abs_tol, rel_tol * abs(actual))
    data = {"principal": pf, "rate": rf, "compounding_per_year": nf, "years": tf,
            "actual_future_value": actual, "claimed_future_value": cf,
            "diff": diff, "formula": "A = P·(1 + r/n)^(n·t)"}
    # STATED PRECISION (2026-10-08, the failure report C3): "$29.3 million" is right to the three figures it
    # states (FV = 29.3201 million). The literal as written, with its scale word, sets the window: half a unit
    # in its last stated place, times the scale; below two figures no window. Structured calls without the
    # literal keep the flat tolerances above.
    lit = spec.get("claimed_future_value_as_written")
    if not lit:
        return band(name, actual, cf, threshold, "future_value", data, fmt="{:,.4f}")
    from .base import ROUNDING_EPS, judged_again, literal_scale, rounding_allowance, window_for
    lit_num, factor = literal_scale(lit)
    stated, plain = {**spec, "_lit": lit_num}, dict(data)
    threshold, info = window_for(stated, "_lit", threshold, factor, actual, claimed=cf, literal_factor=factor)
    data.update(info)
    first = band(name, actual, cf, threshold, "future_value", data, fmt="{:,.4f}")
    # THE POWER MULTIPLIES THE BASE'S ROUNDING (2026-12-03). 1 + r/n is rounded once, half a part in 2**52; raising it
    # to n·t multiplies that by n·t, so daily compounding over decades is computed thousands of parts off (measured
    # against 60-digit decimals: up to 11,533 units in the last place at n·t <= 14,600, and 45 of 300 true values
    # written to 12 figures were refuted). So before a stated claim is refuted it is judged once more, against
    # P·exp(n·t·log1p(r/n)), which loses a few parts times the exponent and no more. The power's verdict is opened
    # again on that steadier value (base.judged_again), and where the two differ the steadier one stands: so a claim
    # that is the power's own rounding is refuted too (2026-12-04; 6 of 300 daily claims false in their twelfth
    # figure had been confirmed). Every other result is the power's.
    def steadier() -> Any:
        if not 1.0 + rf / nf > 0.0:
            return None
        try:
            growth = nf * tf * math.log1p(rf / nf)
            steady = pf * math.exp(growth)
        except (OverflowError, ValueError):
            return None
        if not math.isfinite(steady):
            return None
        window, held = window_for(stated, "_lit", max(abs_tol, rel_tol * abs(steady)), factor, steady, claimed=cf,
                                  literal_factor=factor,
                                  rounding=rounding_allowance(steady, ROUNDING_EPS + 4.0 * abs(growth)))
        return band(name, steady, cf, window, "future_value",
                    dict(plain, **held, actual_future_value=steady, diff=abs(steady - cf), power_form_value=actual,
                         recomputed_as="P·exp(n·t·log1p(r/n))"), fmt="{:,.4f}")
    return judged_again(first, steadier)


def verify_npv(spec: Dict[str, Any]) -> VerifierResult:
    """NPV = Σ CF_t / (1 + r)^t. CF_0 is the initial outlay (typically negative)."""
    name = "finance.npv"
    cfs = spec.get("cashflows")
    rate = spec.get("discount_rate")
    claimed = spec.get("claimed_npv")
    if cfs is None or rate is None or claimed is None:
        return na(name)
    if not isinstance(cfs, (list, tuple)) or len(cfs) == 0:
        return error(name, "cashflows must be a non-empty list")
    try:
        cfs_f = [float(x) for x in cfs]
        r = float(rate)
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "cashflows / discount_rate / claimed_npv must be numeric")
    if r <= -1.0:
        return error(name, f"discount_rate must be > -1, got {r}")
    actual = sum(cf / ((1 + r) ** t) for t, cf in enumerate(cfs_f))
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 0.5)
    diff = abs(actual - c)
    threshold = max(abs_tol, rel_tol * abs(actual))
    data = {"cashflows": cfs_f, "discount_rate": r,
            "actual_npv": actual, "claimed_npv": c, "diff": diff,
            "n_periods": len(cfs_f),
            "formula": "NPV = Σ CF_t / (1+r)^t"}
    return band(name, actual, c, threshold, "npv", data, fmt="{:,.4f}")


def verify_present_value(spec: Dict[str, Any]) -> VerifierResult:
    """PV = FV / (1 + r)^t."""
    name = "finance.present_value"
    fv = spec.get("future_value")
    r = spec.get("pv_discount_rate")
    t = spec.get("pv_periods")
    claimed = spec.get("claimed_present_value")
    if fv is None or r is None or t is None or claimed is None:
        return na(name)
    try:
        fvf = float(fv)
        rf = float(r)
        tf = float(t)
        cf = float(claimed)
    except (TypeError, ValueError):
        return error(name, "future_value / pv_discount_rate / pv_periods / claimed_present_value must be numeric")
    if rf <= -1.0:
        return error(name, f"discount_rate must be > -1, got {rf}")
    if tf < 0:
        return error(name, f"periods cannot be negative ({tf})")
    actual = fvf / ((1 + rf) ** tf)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-4)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-2)
    diff = abs(actual - cf)
    threshold = max(abs_tol, rel_tol * abs(actual))
    data = {"future_value": fvf, "discount_rate": rf, "periods": tf,
            "actual_present_value": actual, "claimed_present_value": cf,
            "diff": diff, "formula": "PV = FV / (1+r)^t"}
    return band(name, actual, cf, threshold, "present_value", data, fmt="{:,.4f}")


_RULES = [
    (lambda fv: (all(k in fv for k in ("assets", "liabilities", "equity"))), verify_accounting_identity),
    (lambda fv: (all(k in fv for k in ("principal", "rate", "years", "claimed_future_value"))), verify_compound_interest),
    (lambda fv: (all(k in fv for k in ("cashflows", "discount_rate", "claimed_npv"))), verify_npv),
    (lambda fv: (all(k in fv for k in ("future_value", "pv_discount_rate", "pv_periods", "claimed_present_value"))), verify_present_value),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'FIN_VERIFY', _RULES, domain='finance', none_reason='no FIN_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "interest", "compound interest", "savings", "invest", "invested", "investment", "loan", "principal",
    "retirement", "dividend", "grow at", "dollars", "grow", "compound", "compounded", "compounding", "doubles",
    "annually",
)
