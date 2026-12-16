"""Labor / employment verifier.

Deterministic checks on wage, overtime, and compensation calculations
using US FLSA standards and public-domain formulas. All thresholds are
from public law (FLSA 29 USC § 207, IRS Publication 15-T brackets).

Checks:
  * labor.gross_pay           — hourly_rate * hours_worked
  * labor.overtime_pay        — FLSA: regular (≤40h) + 1.5x (>40h)
  * labor.annual_to_hourly    — annual / 2080 (52 weeks × 40 hours)
  * labor.take_home_pay       — gross * (1 - total_tax_rate)
  * labor.minimum_wage_check  — compare claimed_hourly_rate to threshold

LABOR_VERIFY packet shape (any subset):
    {
      "hourly_rate": 18.50, "hours_worked": 45,
      "claimed_gross_pay": 850.75,

      "regular_hours": 40, "overtime_hours": 5,
      "claimed_overtime_pay": 878.75,

      "annual_salary": 52000,
      "claimed_hourly_equivalent": 25.0,

      "gross_pay": 1000, "total_tax_rate": 0.28,
      "claimed_take_home": 720.0,

      "claimed_hourly_rate": 7.25,
      "minimum_wage_threshold": 7.25,
      "claimed_compliant": true,
    }
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band
from .base import dispatch  # declarative run() driver
from . import product_law as _law  # one law behind every value that is a product of powers
from ._integer import _exact_bool  # THE RULE (verifiers/_integer.py)

# US federal minimum wage (effective 2009, public law)
_US_FEDERAL_MIN_WAGE = 7.25
_STANDARD_ANNUAL_HOURS = 2080  # 52 weeks × 40 hours


def verify_gross_pay(spec: Dict[str, Any]) -> VerifierResult:
    """Gross pay = hourly_rate * hours_worked (no overtime split)."""
    name = "labor.gross_pay"
    rate = spec.get("hourly_rate")
    hours = spec.get("hours_worked")
    claimed = spec.get("claimed_gross_pay")
    if any(v is None for v in (rate, hours, claimed)):
        return na(name)
    try:
        rf, hf, c = float(rate), float(hours), float(claimed)
    except (TypeError, ValueError):
        return error(name, "hourly_rate, hours_worked, claimed_gross_pay must be numeric")
    if rf < 0 or hf < 0:
        return error(name, "hourly_rate and hours_worked must be non-negative")
    actual = rf * hf
    tol = clamp_tol(spec, "tolerance", max(0.01, actual * 0.001))
    data = {"hourly_rate": rf, "hours_worked": hf,
            "actual_gross_pay": round(actual, 2), "claimed_gross_pay": c,
            "formula": "gross = hourly_rate * hours_worked"}
    return band(name, actual, c, tol, "gross_pay", data, fmt="{:,.2f}", unit="$")


def verify_overtime_pay(spec: Dict[str, Any]) -> VerifierResult:
    """FLSA overtime: regular_hours * rate + overtime_hours * rate * 1.5"""
    name = "labor.overtime_pay"
    rate = spec.get("hourly_rate")
    reg_h = spec.get("regular_hours")
    ot_h = spec.get("overtime_hours", 0)
    claimed = spec.get("claimed_overtime_pay")
    if any(v is None for v in (rate, reg_h, claimed)):
        return na(name)
    try:
        rf, rh, oh, c = float(rate), float(reg_h), float(ot_h), float(claimed)
    except (TypeError, ValueError):
        return error(name, "hourly_rate, regular_hours, overtime_hours, claimed_overtime_pay must be numeric")
    if rf < 0 or rh < 0 or oh < 0:
        return error(name, "all inputs must be non-negative")
    actual = rf * rh + rf * 1.5 * oh
    tol = clamp_tol(spec, "tolerance", max(0.01, actual * 0.001))
    data = {"hourly_rate": rf, "regular_hours": rh, "overtime_hours": oh,
            "overtime_multiplier": 1.5,
            "actual_total_pay": round(actual, 2), "claimed_total_pay": c,
            "formula": "pay = rate * reg_hours + rate * 1.5 * ot_hours (FLSA)",
            "standard": "FLSA 29 USC §207"}
    return band(name, actual, c, tol, "total_pay", data, fmt="{:,.2f}", unit="$")


_HOURLY = _law.Form(1, ("annual_salary", 1), ("annual_hours", -1))


def verify_annual_to_hourly(spec: Dict[str, Any]) -> VerifierResult:
    """Hourly equivalent = annual_salary / 2080 (52 × 40 hours)"""
    name = "labor.annual_to_hourly"
    annual = spec.get("annual_salary")
    claimed = spec.get("claimed_hourly_equivalent")
    if annual is None or claimed is None:
        return na(name)
    annual_hours = float(spec.get("annual_hours", _STANDARD_ANNUAL_HOURS))
    try:
        af, c = float(annual), float(claimed)
    except (TypeError, ValueError):
        return error(name, "annual_salary and claimed_hourly_equivalent must be numeric")
    if annual_hours <= 0:
        return error(name, f"annual_hours must be > 0, got {annual_hours}")
    inputs = {"annual_salary": annual, "annual_hours": annual_hours}
    actual = _HOURLY.value(**inputs)
    flat = clamp_tol(spec, "tolerance", max(0.01, actual * 0.001))
    written, lit_num, factor = spec.get("claimed_hourly_as_written"), None, 1.0
    if written:
        from .base import literal_scale
        lit_num, factor = literal_scale(written)

    def judged(rounding: Optional[float] = None, settled: bool = False) -> VerifierResult:
        tol = flat
        data = {"annual_salary": af, "annual_hours": annual_hours,
                "actual_hourly": round(actual, 4), "claimed_hourly": c,
                "formula": f"hourly = annual / {annual_hours}", "shared_law": _law.law(hourly=_HOURLY)}
        if written:                                                 # the one rule (2026-10-08, H6)
            from .base import window_for
            tol, info = window_for({**spec, "_lit": lit_num}, "_lit", flat, factor, actual, claimed=c,
                                   literal_factor=factor, rounding=rounding)
            data.update(info)
        if settled:                     # the exact forms hold the claim: the stated window, widened to admit it
            tol, data["settled_exactly"] = max(tol, abs(actual - c)), True
        return band(name, actual, c, tol, "hourly", data, fmt="{:,.4f}", unit="$")

    # THE DOUBLES' VERDICT ON A STATED CLAIM IS OPENED AGAIN ON THE EXACT FORMS (verifiers/product_law.py); a literal
    # with a scale word ("$5k") is not read there, and its verdict stands as the doubles gave it
    return _law.opened_again(judged(), _HOURLY, inputs, lit_num, spec.get("hedged"), c, lambda: judged(0.0, True),
                             literal_factor=factor)


def verify_hourly_to_annual(spec: Dict[str, Any]) -> VerifierResult:
    """Annual equivalent = hourly_rate * 2080 (52 × 40 hours) — the mirror of annual_to_hourly (2026-10-08, the
    failure report H1: "$20 per hour is $41,600 per year" reached no verifier). The claimed literal, when the prose
    plain-text form hands it over, sets the window at its stated precision; otherwise exact to the cent."""
    name = "labor.hourly_to_annual"
    rate = spec.get("hourly_rate")
    claimed = spec.get("claimed_annual_salary")
    if rate is None or claimed is None:
        return na(name)
    annual_hours = float(spec.get("annual_hours", _STANDARD_ANNUAL_HOURS))
    try:
        rf, c = float(rate), float(claimed)
    except (TypeError, ValueError):
        return error(name, "hourly_rate and claimed_annual_salary must be numeric")
    if annual_hours <= 0:
        return error(name, f"annual_hours must be > 0, got {annual_hours}")
    actual = rf * annual_hours
    tol = clamp_tol(spec, "tolerance", 0.01)
    data = {"hourly_rate": rf, "annual_hours": annual_hours, "actual_annual": round(actual, 2),
            "claimed_annual": c, "formula": f"annual = hourly * {annual_hours:g} (52 weeks x 40 hours)"}
    lit = spec.get("claimed_annual_as_written")
    if lit:
        from .base import literal_scale, window_for
        lit_num, factor = literal_scale(lit)
        tol, info = window_for({**spec, "_lit": lit_num}, "_lit", tol, factor, actual, claimed=c, literal_factor=factor)
        data.update(info)
    return band(name, actual, c, tol, "annual", data, fmt="{:,.2f}", unit="$")


def verify_take_home_pay(spec: Dict[str, Any]) -> VerifierResult:
    """Take-home = gross * (1 - total_tax_rate)"""
    name = "labor.take_home_pay"
    gross = spec.get("gross_pay")
    tax_rate = spec.get("total_tax_rate")
    claimed = spec.get("claimed_take_home")
    if any(v is None for v in (gross, tax_rate, claimed)):
        return na(name)
    try:
        gf, tf, c = float(gross), float(tax_rate), float(claimed)
    except (TypeError, ValueError):
        return error(name, "gross_pay, total_tax_rate, claimed_take_home must be numeric")
    if not (0.0 <= tf < 1.0):
        return error(name, f"total_tax_rate must be 0.0–0.99, got {tf}")
    actual = gf * (1.0 - tf)
    tol = clamp_tol(spec, "tolerance", max(0.01, actual * 0.001))
    data = {"gross_pay": gf, "total_tax_rate": tf,
            "actual_take_home": round(actual, 2), "claimed_take_home": c,
            "formula": "take_home = gross * (1 - total_tax_rate)"}
    return band(name, actual, c, tol, "take_home", data, fmt="{:,.2f}", unit="$")


def verify_minimum_wage_check(spec: Dict[str, Any]) -> VerifierResult:
    """Verify a wage meets or exceeds a minimum threshold."""
    name = "labor.minimum_wage_check"
    rate = spec.get("claimed_hourly_rate")
    threshold = spec.get("minimum_wage_threshold", _US_FEDERAL_MIN_WAGE)
    claimed_compliant = spec.get("claimed_compliant")
    if rate is None or claimed_compliant is None:
        return na(name)
    try:
        rf, tf = float(rate), float(threshold)
    except (TypeError, ValueError):
        return error(name, "claimed_hourly_rate and minimum_wage_threshold must be numeric")
    actually_compliant = rf >= tf
    data = {"claimed_hourly_rate": rf, "minimum_wage_threshold": tf,
            "compliant": actually_compliant,
            "standard": f"US federal minimum wage ${_US_FEDERAL_MIN_WAGE}/hr (FLSA)"}
    if _exact_bool(claimed_compliant, "claimed_compliant") == actually_compliant:
        status = "compliant" if actually_compliant else "non-compliant"
        return confirm(name, f"${rf:.2f}/hr is {status} vs ${tf:.2f} threshold (claim correct)", data)
    return mismatch(name,
                    f"${rf:.2f}/hr {'meets' if actually_compliant else 'does not meet'} "
                    f"${tf:.2f} threshold — claim says {'compliant' if claimed_compliant else 'non-compliant'}",
                    data)


_RULES = [
    (lambda lv: ("hourly_rate" in lv and "hours_worked" in lv and "claimed_gross_pay" in lv), verify_gross_pay),
    (lambda lv: ("hourly_rate" in lv and "regular_hours" in lv and "claimed_overtime_pay" in lv), verify_overtime_pay),
    (lambda lv: ("annual_salary" in lv and "claimed_hourly_equivalent" in lv), verify_annual_to_hourly),
    (lambda lv: ("hourly_rate" in lv and "claimed_annual_salary" in lv), verify_hourly_to_annual),
    (lambda lv: ("gross_pay" in lv and "total_tax_rate" in lv and "claimed_take_home" in lv), verify_take_home_pay),
    (lambda lv: ("claimed_hourly_rate" in lv and "claimed_compliant" in lv), verify_minimum_wage_check),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'LABOR_VERIFY', _RULES, domain='labor', none_reason='no LABOR_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "hourly", "per hour", "an hour", "hourly rate", "wage", "wages", "salary", "annual salary", "overtime",
    "gross pay", "net pay", "paycheck", "minimum wage", "hours worked", "hours", "hour", "paid", "earnings",
    "take home", "pay period",
)
