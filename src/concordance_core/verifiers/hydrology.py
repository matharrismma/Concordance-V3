"""Hydrology verifier (physical-substance grid axis — water/fluid flow).

Manning's equation, Darcy's law, rational runoff, Bernoulli head.
Public-domain civil-engineering / water-resources formulas.

Checks:
  * hydrology.manning_velocity   — V = (1/n) · R^(2/3) · S^(1/2)  (SI; m/s)
  * hydrology.darcy_velocity     — q = K · i  (Darcy flux)
  * hydrology.rational_runoff    — Q = C · i · A  (rational method)
  * hydrology.bernoulli_head     — total head h = z + p/(ρg) + v²/(2g)

HYD_VERIFY shape (any subset):
    {
      "manning_n": 0.013, "hydraulic_radius_m": 1.0, "slope": 0.001,
      "claimed_velocity_m_s": 2.43,

      "darcy_K_m_s": 1.0e-4, "hydraulic_gradient": 0.01,
      "claimed_darcy_velocity_m_s": 1.0e-6,

      "runoff_coefficient": 0.7, "rainfall_intensity": 50.0,
      "drainage_area": 100.0, "claimed_runoff": 3500.0,

      "elevation_m": 10.0, "pressure_pa": 101325.0,
      "velocity_m_s": 2.0, "fluid_density_kg_m3": 1000.0,
      "claimed_total_head_m": 20.534,
    }
"""
from __future__ import annotations
from typing import Any, Dict, List

from .base import VerifierResult, na, error, clamp_tol, band
from .base import dispatch  # declarative run() driver
from .base import where_it_holds  # a verdict says where its law holds


_G = 9.80665  # standard gravity m/s²


def verify_manning_velocity(spec: Dict[str, Any]) -> VerifierResult:
    name = "hydrology.manning_velocity"
    n = spec.get("manning_n")
    R = spec.get("hydraulic_radius_m")
    S = spec.get("slope")
    claimed = spec.get("claimed_velocity_m_s")
    if any(v is None for v in (n, R, S, claimed)):
        return na(name)
    try:
        nf, Rf, Sf, c = float(n), float(R), float(S), float(claimed)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if nf <= 0 or Rf <= 0 or Sf < 0:
        return error(name, "n>0, R>0, S>=0 required")
    actual = (1.0 / nf) * (Rf ** (2.0 / 3.0)) * (Sf ** 0.5)
    rel_tol = clamp_tol(spec, "tolerance_relative", 0.01)
    threshold = max(1e-6, rel_tol * actual) if actual > 0 else 1e-6
    data = {"n": nf, "R_m": Rf, "S": Sf,
            "formula": "V = (1/n)·R^(2/3)·S^(1/2)  [SI]"}
    return where_it_holds(band(name, actual, c, threshold, "v_m_s", data, fmt="{:.4f}", unit="m/s"),
                          "By Manning's formula, for steady, uniform, turbulent flow in an open channel.")


def verify_darcy_velocity(spec: Dict[str, Any]) -> VerifierResult:
    name = "hydrology.darcy_velocity"
    K = spec.get("darcy_K_m_s")
    i = spec.get("hydraulic_gradient")
    claimed = spec.get("claimed_darcy_velocity_m_s")
    if any(v is None for v in (K, i, claimed)):
        return na(name)
    try:
        Kf, ig, c = float(K), float(i), float(claimed)
    except (TypeError, ValueError):
        return error(name, "K, i, and claim must be numeric")
    if Kf < 0:
        return error(name, "hydraulic conductivity must be non-negative")
    actual = Kf * ig
    rel_tol = clamp_tol(spec, "tolerance_relative", 0.01)
    threshold = max(1e-15, rel_tol * abs(actual)) if actual != 0 else 1e-15
    data = {"K_m_s": Kf, "i": ig,
            "formula": "q = K · i  (Darcy's law, magnitude)"}
    return where_it_holds(band(name, actual, c, threshold, "q_m_s", data, fmt="{:.6e}", unit="m/s"),
                          "By Darcy's law, which holds for slow, laminar flow through a porous medium.")


def verify_rational_runoff(spec: Dict[str, Any]) -> VerifierResult:
    """Q = C · i · A. Units depend on convention; we just verify the product."""
    name = "hydrology.rational_runoff"
    C = spec.get("runoff_coefficient")
    i = spec.get("rainfall_intensity")
    A = spec.get("drainage_area")
    claimed = spec.get("claimed_runoff")
    if any(v is None for v in (C, i, A, claimed)):
        return na(name)
    try:
        Cf, If, Af, c = float(C), float(i), float(A), float(claimed)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if not (0 <= Cf <= 1):
        return error(name, f"runoff coefficient must be in [0, 1], got {Cf}")
    if If < 0 or Af < 0:
        return error(name, "rainfall intensity and area must be non-negative")
    actual = Cf * If * Af
    rel_tol = clamp_tol(spec, "tolerance_relative", 0.01)
    threshold = max(1e-6, rel_tol * actual) if actual > 0 else 1e-6
    data = {"C": Cf, "i": If, "A": Af,
            "formula": "Q = C · i · A  (rational method)"}
    return where_it_holds(band(name, actual, c, threshold, "runoff", data, fmt="{:.4f}", unit=""),
                          "By the rational method, made for small drainage areas, with rain of steady intensity over "
                          "the whole area for at least its time of concentration.")


def verify_bernoulli_head(spec: Dict[str, Any]) -> VerifierResult:
    """Total head h = z + p/(ρg) + v²/(2g)."""
    name = "hydrology.bernoulli_head"
    z = spec.get("elevation_m")
    p = spec.get("pressure_pa")
    v = spec.get("velocity_m_s")
    rho = spec.get("fluid_density_kg_m3")
    claimed = spec.get("claimed_total_head_m")
    if any(x is None for x in (z, p, v, rho, claimed)):
        return na(name)
    try:
        zf, pf, vf, rf, c = float(z), float(p), float(v), float(rho), float(claimed)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if rf <= 0:
        return error(name, "fluid density must be positive")
    actual = zf + pf / (rf * _G) + (vf * vf) / (2 * _G)
    rel_tol = clamp_tol(spec, "tolerance_relative", 0.01)
    threshold = max(1e-3, rel_tol * abs(actual)) if actual != 0 else 1e-3
    data = {"z_m": zf, "p_pa": pf, "v_m_s": vf, "rho_kg_m3": rf,
            "formula": "h = z + p/(ρg) + v²/(2g)"}
    return band(name, actual, c, threshold, "head_m", data, fmt="{:.4f}", unit="m")


_RULES = [
    (lambda hv: (all(k in hv for k in ("manning_n", "hydraulic_radius_m", "slope", "claimed_velocity_m_s"))), verify_manning_velocity),
    (lambda hv: (all(k in hv for k in ("darcy_K_m_s", "hydraulic_gradient", "claimed_darcy_velocity_m_s"))), verify_darcy_velocity),
    (lambda hv: (all(k in hv for k in ("runoff_coefficient", "rainfall_intensity", "drainage_area", "claimed_runoff"))), verify_rational_runoff),
    (lambda hv: (all(k in hv for k in ("elevation_m", "pressure_pa", "velocity_m_s",
                              "fluid_density_kg_m3", "claimed_total_head_m"))), verify_bernoulli_head),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'HYD_VERIFY', _RULES, domain='hydrology', none_reason='no HYD_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "rainfall", "rain", "rain barrel", "rainwater", "runoff", "watershed", "drainage", "aquifer", "flow rate",
    "cubic feet", "gallons off",
)
