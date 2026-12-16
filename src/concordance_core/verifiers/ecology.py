"""Ecology verifier (metabolism + conservation/balance + information/encoding grid axes).

Logistic population growth, trophic efficiency, Shannon diversity index,
carbon footprint from transport.
Public-domain (standard ecology textbook formulas, IPCC emission factors).

Checks:
  * ecology.logistic_growth           — N(t) = K / (1 + ((K−N0)/N0) × e^(−r×t))
  * ecology.trophic_efficiency        — output = input × efficiency^levels  (10% rule)
  * ecology.shannon_diversity         — H = −Σ(p_i × ln(p_i))
  * ecology.carbon_footprint_transport — CO₂ kg = distance_km × emission_factor_kg_per_km

ECO_VERIFY shape (any subset):
    {
      "carrying_capacity_K": 1000.0,
      "initial_population_N0": 100.0,
      "growth_rate_r": 0.1,
      "time_t": 20.0,
      "claimed_population": 880.0,

      "energy_input": 10000.0,
      "trophic_levels_up": 2,
      "trophic_efficiency": 0.10,
      "claimed_energy_output": 100.0,

      "species_proportions": [0.5, 0.3, 0.2],
      "claimed_shannon_index": 1.0297,

      "distance_km": 500.0,
      "emission_factor_kg_per_km": 0.21,
      "claimed_co2_kg": 105.0,
    }
"""
from __future__ import annotations
import math
from typing import Any, Dict, List

from .base import VerifierResult, na, error, clamp_tol, band
from .base import dispatch  # declarative run() driver
from ._integer import _exact_integer  # THE RULE (verifiers/_integer.py)
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference), and back


def verify_logistic_growth(spec: Dict[str, Any]) -> VerifierResult:
    """N(t) = K / (1 + ((K − N0) / N0) × e^(−r×t))."""
    name = "ecology.logistic_growth"
    K = spec.get("carrying_capacity_K")
    N0 = spec.get("initial_population_N0")
    r = spec.get("growth_rate_r")
    t = spec.get("time_t")
    claimed = spec.get("claimed_population")
    if K is None or N0 is None or r is None or t is None or claimed is None:
        return na(name)
    try:
        Kf, N0f, rf, tf, cl = float(K), float(N0), float(r), float(t), float(claimed)
    except (TypeError, ValueError):
        return error(name, "carrying_capacity_K, initial_population_N0, growth_rate_r, time_t, claimed_population must be numeric")
    if Kf <= 0:
        return error(name, f"carrying_capacity_K must be positive, got {Kf}")
    if N0f <= 0:
        return error(name, f"initial_population_N0 must be positive, got {N0f}")
    if tf < 0:
        return error(name, f"time_t must be non-negative, got {tf}")
    if N0f > Kf:
        return error(name, f"initial_population_N0 ({N0f}) exceeds carrying_capacity_K ({Kf})")
    exponent = -rf * tf
    # Guard against overflow for very large exponents
    try:
        exp_term = LS.inverse(exponent, base=LS.E)
    except OverflowError:
        exp_term = math.inf
    denom = 1.0 + ((Kf - N0f) / N0f) * exp_term
    if denom == 0:
        return error(name, "logistic denominator is zero; check inputs")
    actual = Kf / denom
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-9)
    diff = abs(actual - cl)
    threshold = max(abs_tol, rel_tol * abs(actual) if actual else abs_tol)
    data = {
        "carrying_capacity_K": Kf,
        "initial_population_N0": N0f,
        "growth_rate_r": rf,
        "time_t": tf,
        "diff": diff,
        "formula": "N(t) = K / (1 + ((K−N0)/N0) × e^(−r×t))",
        "shared_law": LS.law(k=1.0, base=LS.E, inverse=True),
    }
    return band(name, actual, cl, threshold, "population", data)


def verify_trophic_efficiency(spec: Dict[str, Any]) -> VerifierResult:
    """output = input × efficiency^levels  (default efficiency = 0.10, the 10% rule)."""
    name = "ecology.trophic_efficiency"
    energy_input = spec.get("energy_input")
    levels = spec.get("trophic_levels_up")
    claimed = spec.get("claimed_energy_output")
    if energy_input is None or levels is None or claimed is None:
        return na(name)
    efficiency = spec.get("trophic_efficiency", 0.10)
    try:                                   # the number of levels is an input (THE RULE)
        lf = _exact_integer(levels, "trophic_levels_up")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    try:
        Ef, eff, cl = float(energy_input), float(efficiency), float(claimed)
    except (TypeError, ValueError):
        return error(name, "energy_input, trophic_levels_up, trophic_efficiency, and claimed_energy_output must be numeric")
    if Ef < 0:
        return error(name, f"energy_input must be non-negative, got {Ef}")
    if lf < 0:
        return error(name, f"trophic_levels_up must be a non-negative integer, got {lf}")
    if not (0.0 < eff <= 1.0):
        return error(name, f"trophic_efficiency must be in (0, 1], got {eff}")
    actual = Ef * (eff ** lf)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-9)
    diff = abs(actual - cl)
    threshold = max(abs_tol, rel_tol * abs(actual) if actual else abs_tol)
    data = {
        "energy_input": Ef,
        "trophic_levels_up": lf,
        "trophic_efficiency": eff,
        "diff": diff,
        "formula": "output = input × efficiency^levels",
        "note": "default efficiency is 0.10 (Lindeman 10% rule)",
    }
    return band(name, actual, cl, threshold, "energy_output", data)


def verify_shannon_diversity(spec: Dict[str, Any]) -> VerifierResult:
    """H = −Σ(p_i × ln(p_i)), proportions must sum to ≈ 1.0."""
    name = "ecology.shannon_diversity"
    proportions = spec.get("species_proportions")
    claimed = spec.get("claimed_shannon_index")
    if proportions is None or claimed is None:
        return na(name)
    if not isinstance(proportions, (list, tuple)) or len(proportions) == 0:
        return error(name, "species_proportions must be a non-empty list of floats")
    try:
        props = [float(p) for p in proportions]
        cl = float(claimed)
    except (TypeError, ValueError):
        return error(name, "all species_proportions and claimed_shannon_index must be numeric")
    if any(p < 0 for p in props):
        return error(name, "all species_proportions must be non-negative")
    total = sum(props)
    sum_tol = clamp_tol(spec, "tolerance_absolute", 0.001)
    if abs(total - 1.0) > sum_tol:
        return error(
            name,
            f"species_proportions sum to {total:.6f}, must be ≈ 1.0 (tolerance {sum_tol})",
        )
    # Compute H; skip p=0 terms (0 × ln 0 → 0 by convention)
    actual = LS.entropy(props, base=LS.E)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-9)
    diff = abs(actual - cl)
    threshold = max(abs_tol, rel_tol * abs(actual) if actual else abs_tol)
    data = {
        "species_proportions": props,
        "species_count": len(props),
        "proportions_sum": total,
        "diff": diff,
        "formula": "H = −Σ(p_i × ln(p_i))",
        "note": "zero-proportion terms excluded (0·ln0 = 0 by convention)",
        "shared_law": LS.law(k=-1.0, base=LS.E, entropy=True),
    }
    return band(name, actual, cl, threshold, "shannon_index", data)


def verify_carbon_footprint_transport(spec: Dict[str, Any]) -> VerifierResult:
    """CO₂ kg = distance_km × emission_factor_kg_per_km."""
    name = "ecology.carbon_footprint_transport"
    distance = spec.get("distance_km")
    factor = spec.get("emission_factor_kg_per_km")
    claimed = spec.get("claimed_co2_kg")
    if distance is None or factor is None or claimed is None:
        return na(name)
    try:
        df, ff, cl = float(distance), float(factor), float(claimed)
    except (TypeError, ValueError):
        return error(name, "distance_km, emission_factor_kg_per_km, and claimed_co2_kg must be numeric")
    if df < 0:
        return error(name, f"distance_km must be non-negative, got {df}")
    if ff < 0:
        return error(name, f"emission_factor_kg_per_km must be non-negative, got {ff}")
    actual = df * ff
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-9)
    diff = abs(actual - cl)
    threshold = max(abs_tol, rel_tol * abs(actual) if actual else abs_tol)
    data = {
        "distance_km": df,
        "emission_factor_kg_per_km": ff,
        "diff": diff,
        "formula": "CO₂_kg = distance_km × emission_factor_kg_per_km",
    }
    return band(name, actual, cl, threshold, "co2_kg", data)


_RULES = [
    (lambda ev: (all(ev.get(k) is not None for k in ("carrying_capacity_K", "initial_population_N0",
                                             "growth_rate_r", "time_t", "claimed_population"))), verify_logistic_growth),
    (lambda ev: (all(ev.get(k) is not None for k in ("energy_input", "trophic_levels_up",
                                             "claimed_energy_output"))), verify_trophic_efficiency),
    (lambda ev: (all(ev.get(k) is not None for k in ("species_proportions", "claimed_shannon_index"))), verify_shannon_diversity),
    (lambda ev: (all(ev.get(k) is not None for k in ("distance_km", "emission_factor_kg_per_km",
                                             "claimed_co2_kg"))), verify_carbon_footprint_transport),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'ECO_VERIFY', _RULES, domain='ecology', none_reason='no ECO_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "ecosystem", "biodiversity", "food web", "carbon", "sequestration", "habitat",
)
