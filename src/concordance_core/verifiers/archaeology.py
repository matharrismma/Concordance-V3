"""Archaeology verifier — dating the past by the same decay law the physics uses.

Public-domain checks:

  * archaeology.radiocarbon — age from the surviving fraction of carbon-14, read two ways:
        the conventional radiocarbon age every laboratory reports, t = -8033 · ln(fraction) years
        before AD 1950 (Libby's half-life 5568 yr, kept by convention: Stuiver & Polach 1977), and
        the decay age, t = -(5730 / ln 2) · ln(fraction) (the measured half-life). A claim holds as
        whichever it matches, and the receipt names it; "convention": "conventional" or "decay"
        reads one. Neither is a calendar date: calibration (IntCal) is not done here.
  * archaeology.radiometric — the same clock for any isotope (given its half-life)
        t = -(T_half / ln 2) · ln(fraction)
  * archaeology.half_lives_elapsed — how many half-lives a fraction represents
        n = -log2(fraction)

ARCH_VERIFY packet (any subset):
    {
      "fraction_remaining": 0.25, "claimed_age_years": 11460,     # "convention" optional
      "fraction_remaining_iso": 0.5, "half_life_years": 1250, "claimed_age_years_iso": 1250,
      "fraction_for_halflives": 0.125, "claimed_half_lives": 3,
    }
"""
from __future__ import annotations
import math
from typing import Any, Dict, List

from .base import VerifierResult, na, error, clamp_tol, band, confirm, mismatch
from .base import dispatch
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference)

_C14_HALFLIFE = 5730.0   # years: the measured (Cambridge) half-life, for a decay age
_LIBBY_MEAN_LIFE = 8033.0  # years: Libby's 5568 / ln 2, kept for every conventional radiocarbon age (Stuiver & Polach 1977)
_LN2 = math.log(2.0)
_READINGS = {
    "decay": ("the decay age, half-life 5730 yr", _C14_HALFLIFE / math.log(2.0)),
    "conventional": ("the conventional radiocarbon age, Libby half-life 5568 yr, in years before AD 1950 "
                     "(Stuiver & Polach 1977)", _LIBBY_MEAN_LIFE),
}
_NOT_CALENDAR = "a radiocarbon age is not a calendar date: calibration (IntCal) is not done here"


def _tol(actual: float, rel_tol: float = 1e-2, abs_tol: float = 1.0) -> float:
    return max(abs_tol, rel_tol * abs(actual))


def _reading(data: Dict[str, Any], ages: Dict[str, float], key: str) -> Dict[str, Any]:
    """The receipt of one reading of a radiocarbon fraction: which age, its law, the age itself."""
    words, mean_life = _READINGS[key]
    return dict(data, reading=words, age_years=ages[key], shared_law=LS.law(k=-mean_life, base=LS.E))


def verify_radiocarbon(spec: Dict[str, Any]) -> VerifierResult:
    """Carbon-14 age from the surviving fraction: the conventional radiocarbon age (-8033 ln f, BP) or the decay age
    (-(5730/ln2) ln f). 2026-12-12: it read only the decay age, so every laboratory's reported age was refused."""
    name = "archaeology.radiocarbon"
    frac, claimed = spec.get("fraction_remaining"), spec.get("claimed_age_years")
    if frac is None or claimed is None:
        return na(name)
    try:
        f, cl = float(frac), float(claimed)
    except (TypeError, ValueError):
        return error(name, "inputs must be numeric")
    if not 0.0 < f <= 1.0:
        return error(name, f"fraction remaining must be in (0, 1] (got {f})")
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-2)
    if spec.get("half_life_years") is not None:
        T = float(spec["half_life_years"])
        actual = LS.level(f, k=-(T / _LN2), base=LS.E)
        data = {"fraction": f, "half_life_yr": T, "age_years": actual, "claimed_years": cl,
                "formula": "t = -(T_half/ln2) ln(f)", "shared_law": LS.law(k=-(T / _LN2), base=LS.E)}
        return band(name, actual, cl, _tol(actual, rel_tol=rel_tol), "age_years", data, fmt="{:.0f}", unit="yr")
    convention = spec.get("convention")
    if convention is not None and (not isinstance(convention, str) or convention not in _READINGS):
        return error(name, f"convention is 'conventional' or 'decay', not {convention!r}")
    ages = {key: LS.level(f, k=-mean_life, base=LS.E) for key, (_, mean_life) in _READINGS.items()}
    data = {"fraction": f, "claimed_years": cl, "conventional_age_bp": ages["conventional"],
            "decay_age_years": ages["decay"], "not_checked": _NOT_CALENDAR,
            "formula": "t = -mean_life * ln(f); mean life 8033 yr (conventional) or 5730/ln2 yr (decay)"}
    keys = [convention] if convention else ["decay", "conventional"]
    first = band(name, ages[keys[0]], cl, _tol(ages[keys[0]], rel_tol=rel_tol), "age_years", _reading(data, ages, keys[0]),
                 fmt="{:.0f}", unit="yr")
    if first.status == "ERROR":
        return first
    if first.status == "CONFIRMED":
        return confirm(name, f"{first.detail}: {_READINGS[keys[0]][0]}", first.data)
    if convention:
        return mismatch(name, f"{first.detail} ({_READINGS[convention][0]})", first.data)
    second = band(name, ages["conventional"], cl, _tol(ages["conventional"], rel_tol=rel_tol), "age_years",
                  _reading(data, ages, "conventional"), fmt="{:.0f}", unit="yr")
    if second.status == "ERROR":
        return second
    if second.status == "CONFIRMED":
        return confirm(name, f"{second.detail}: {_READINGS['conventional'][0]}", second.data)
    return mismatch(name, f"{cl:g} is neither the conventional radiocarbon age of a fraction {f:g} "
                          f"({ages['conventional']:.0f} BP, Libby) nor its decay age ({ages['decay']:.0f} yr, 5730)",
                    dict(second.data, reading="both"))


def verify_radiometric(spec: Dict[str, Any]) -> VerifierResult:
    """The same decay clock for any isotope, given its half-life."""
    name = "archaeology.radiometric"
    frac, T, claimed = spec.get("fraction_remaining_iso"), spec.get("half_life_years"), spec.get("claimed_age_years_iso")
    if any(v is None for v in (frac, T, claimed)):
        return na(name)
    try:
        f, Tf, cl = float(frac), float(T), float(claimed)
    except (TypeError, ValueError):
        return error(name, "inputs must be numeric")
    if not 0.0 < f <= 1.0 or Tf <= 0:
        return error(name, f"fraction must be in (0,1] and half-life positive (f={f}, T={Tf})")
    actual = LS.level(f, k=-(Tf / _LN2), base=LS.E)
    lawrec = LS.law(k=-(Tf / _LN2), base=LS.E)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-2)
    data = {"fraction": f, "half_life_yr": Tf, "age_years": actual, "claimed_years": cl,
            "formula": "t = -(T_half/ln2) ln(f)", "shared_law": lawrec}
    return band(name, actual, cl, _tol(actual, rel_tol=rel_tol), "age_years", data, fmt="{:.4g}", unit="yr")


def verify_half_lives_elapsed(spec: Dict[str, Any]) -> VerifierResult:
    """n = -log2(fraction) — how many half-lives a surviving fraction represents."""
    name = "archaeology.half_lives_elapsed"
    frac, claimed = spec.get("fraction_for_halflives"), spec.get("claimed_half_lives")
    if frac is None or claimed is None:
        return na(name)
    try:
        f, cl = float(frac), float(claimed)
    except (TypeError, ValueError):
        return error(name, "inputs must be numeric")
    if not 0.0 < f <= 1.0:
        return error(name, f"fraction must be in (0, 1] (got {f})")
    actual = LS.level(f, k=-1.0, base=2)
    data = {"fraction": f, "half_lives": actual, "claimed": cl, "formula": "n = -log2(f)", "shared_law": LS.law(k=-1.0, base=2)}
    return band(name, actual, cl, _tol(actual, rel_tol=1e-3, abs_tol=1e-3), "half_lives", data, fmt="{:.4f}")


_RULES = [
    (("fraction_remaining", "claimed_age_years"), verify_radiocarbon),
    (("fraction_remaining_iso", "half_life_years", "claimed_age_years_iso"), verify_radiometric),
    (("fraction_for_halflives", "claimed_half_lives"), verify_half_lives_elapsed),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, "ARCH_VERIFY", _RULES, domain="archaeology",
                    none_reason="no ARCH_VERIFY artifacts present")
