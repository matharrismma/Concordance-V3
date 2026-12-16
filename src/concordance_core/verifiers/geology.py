"""Geology verifier (physical-substance + time-sequence grid axes).

Radiometric dating, Mohs hardness comparisons, Richter magnitude.
Public-domain (USGS, generic textbook physics).

Checks:
  * geology.radiometric_decay   — N(t) = N₀ · 2^(-t/T_half)
  * geology.mohs_scratch        — harder material scratches softer
  * geology.richter_amplitude   — A2/A1 = 10^(M2 - M1)

GEO_VERIFY shape (any subset):
    {
      "isotope_half_life_years": 5730,
      "elapsed_years": 5730,
      "initial_amount": 1.0,
      "claimed_remaining_amount": 0.5,

      "harder_mineral_mohs": 7,
      "softer_mineral_mohs": 5,
      "claimed_can_scratch": true,

      "richter_M1": 5.0,
      "richter_M2": 7.0,
      "claimed_amplitude_ratio": 100.0,
    }
"""
from __future__ import annotations
from typing import Any, Dict, List

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band
from .base import dispatch  # declarative run() driver
from ._integer import _exact_bool  # THE RULE (verifiers/_integer.py)
from . import grav_scale as _grav  # G-anchored surface gravity
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference), and back


def verify_radiometric_decay(spec: Dict[str, Any]) -> VerifierResult:
    name = "geology.radiometric_decay"
    T = spec.get("isotope_half_life_years")
    t = spec.get("elapsed_years")
    N0 = spec.get("initial_amount")
    claimed = spec.get("claimed_remaining_amount")
    if T is None or t is None or N0 is None or claimed is None:
        return na(name)
    try:
        Tf, tf, N0f, c = float(T), float(t), float(N0), float(claimed)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if Tf <= 0:
        return error(name, f"half-life must be positive, got {Tf}")
    if tf < 0 or N0f < 0:
        return error(name, "elapsed_years and initial_amount must be non-negative")
    actual = LS.inverse(tf, N0f, k=-Tf, base=2)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-9)
    diff = abs(actual - c)
    threshold = max(abs_tol, rel_tol * abs(actual) if actual else abs_tol)
    data = {"half_life_years": Tf, "elapsed_years": tf,
            "initial_amount": N0f, "diff": diff,
            "n_half_lives": tf / Tf,
            "formula": "N(t) = N₀ · 2^(−t/T_½)",
            "shared_law": LS.law(k=-Tf, base=2, reference=N0f, inverse=True)}
    return band(name, actual, c, threshold, "remaining", data)


def verify_mohs_scratch(spec: Dict[str, Any]) -> VerifierResult:
    name = "geology.mohs_scratch"
    h = spec.get("harder_mineral_mohs")
    s = spec.get("softer_mineral_mohs")
    claimed = spec.get("claimed_can_scratch")
    if h is None or s is None or claimed is None:
        return na(name)
    try:
        hf, sf = float(h), float(s)
    except (TypeError, ValueError):
        return error(name, "Mohs values must be numeric")
    if not (1 <= hf <= 10) or not (1 <= sf <= 10):
        return error(name, "Mohs scale is 1-10 (talc to diamond)")
    actual = hf > sf  # strictly harder
    data = {"harder_mohs": hf, "softer_mohs": sf,
            "actual_can_scratch": actual,
            "claimed_can_scratch": _exact_bool(claimed, "claimed_can_scratch"),
            "rule": "harder mineral scratches softer mineral (strict inequality)"}
    if actual == _exact_bool(claimed, "claimed_can_scratch"):
        return confirm(name,
                       f"Mohs {hf} {'>' if actual else '≤'} {sf} → can_scratch={actual} (matches claim)",
                       data)
    return mismatch(name,
                    f"Mohs {hf} vs {sf} → can_scratch={actual}, claimed {_exact_bool(claimed, 'claimed_can_scratch')}",
                    data)


def verify_richter_amplitude(spec: Dict[str, Any]) -> VerifierResult:
    """A2/A1 = 10^(M2 − M1). +1 magnitude = 10× amplitude."""
    name = "geology.richter_amplitude"
    M1 = spec.get("richter_M1")
    M2 = spec.get("richter_M2")
    claimed = spec.get("claimed_amplitude_ratio")
    if M1 is None or M2 is None or claimed is None:
        return na(name)
    try:
        M1f, M2f, c = float(M1), float(M2), float(claimed)
    except (TypeError, ValueError):
        return error(name, "magnitudes and claimed_amplitude_ratio must be numeric")
    actual = LS.inverse(M2f - M1f, base=10)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    diff = abs(actual - c)
    threshold = max(1e-6, rel_tol * abs(actual))
    data = {"M1": M1f, "M2": M2f, "diff": diff,
            "formula": "A₂/A₁ = 10^(M₂−M₁)",
            "shared_law": LS.law(k=1.0, base=10, inverse=True)}
    return band(name, actual, c, threshold, "ratio", data, fmt="{:.4g}")


def verify_surface_gravity(spec: Dict[str, Any]) -> VerifierResult:
    """Surface gravity g = G M / r^2 — geology THROUGH the gravitational constant G (Earth ~9.82
    m/s^2). The acceleration a body's own mass produces at its surface."""
    name = "geology.surface_gravity"
    try:
        M = float(spec["surface_gravity_mass_kg"]); r = float(spec["surface_gravity_radius_m"])
    except (KeyError, TypeError, ValueError):
        return error(name, "surface_gravity_mass_kg / surface_gravity_radius_m must be numeric")
    if M <= 0 or r <= 0:
        return error(name, "mass and radius must be positive")
    return _grav.compare(name, _grav.surface_gravity_m_s2(M, r),
                         spec["claimed_surface_gravity_m_s2"], 1e-3, {"formula": "g = G M / r^2"})


_RULES = [
    (lambda gv: (all(k in gv for k in ("surface_gravity_mass_kg", "surface_gravity_radius_m",
                                       "claimed_surface_gravity_m_s2"))), verify_surface_gravity),
    (lambda gv: (all(gv.get(k) is not None for k in ("isotope_half_life_years", "elapsed_years",
                                            "initial_amount", "claimed_remaining_amount"))), verify_radiometric_decay),
    (lambda gv: (all(gv.get(k) is not None for k in ("harder_mineral_mohs", "softer_mineral_mohs", "claimed_can_scratch"))), verify_mohs_scratch),
    (lambda gv: (all(gv.get(k) is not None for k in ("richter_M1", "richter_M2", "claimed_amplitude_ratio"))), verify_richter_amplitude),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'GEO_VERIFY', _RULES, domain='geology', none_reason='no GEO_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "mineral", "sediment", "strata", "erosion", "fault", "earthquake", "radiometric",
)
