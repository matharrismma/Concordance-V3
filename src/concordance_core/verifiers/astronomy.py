"""Astronomy verifier (engineering / physical-substance grid axis).

Deterministic checks against canonical celestial-mechanics formulas:
Kepler's 3rd law, Newtonian gravity, stellar parallax distance, and
the apparent-magnitude inverse-square law.

Public-domain references (NASA, IAU, generic textbooks). All physical
constants embedded as Python module constants.

Checks performed:

  * astronomy.kepler_third_law
      For solar-system orbits: T² (years²) = a³ (AU³). For arbitrary
      central masses, use the gravitational form: T² = 4π²·a³/(G·M).
  * astronomy.gravitational_force
      F = G·m₁·m₂ / r² matches claim.
  * astronomy.parallax_distance
      d (parsecs) = 1 / p (arcseconds). The fundamental stellar-distance
      formula.
  * astronomy.apparent_magnitude_distance
      Magnitude difference m - M = 5·log₁₀(d) - 5 (where d is in pc).
      Used to convert apparent → absolute magnitude given distance.

ASTRO_VERIFY packet shape (any subset of fields):
    {
      "orbital_period_years": 1.0,
      "semi_major_axis_au": 1.0,
      "claimed_kepler_consistent": true,

      "mass_1_kg": 5.972e24,
      "mass_2_kg": 7.342e22,
      "separation_m": 3.84e8,
      "claimed_gravitational_force_N": 1.985e20,

      "parallax_arcsec": 0.769,
      "claimed_distance_parsec": 1.30,

      "apparent_magnitude": 5.0,
      "absolute_magnitude": 4.83,
      "claimed_distance_parsec": 10.8,
    }
"""
from __future__ import annotations
from typing import Any, Dict, List

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band
from .base import outside_range, where_it_holds  # a formula's verdict only inside its range
from ._integer import _exact_bool  # THE RULE (verifiers/_integer.py)
from . import grav_scale as _gscale  # G-anchored escape velocity / Schwarzschild radius
from . import rela_scale as _rela  # c-anchored light-travel time
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference), and back


# Newtonian gravitational constant (SI: m³ kg⁻¹ s⁻²). CODATA 2018 and 2022 (unchanged).
_G = 6.67430e-11

# 1 parsec in meters (IAU 2015 nominal).
_PARSEC_M = 3.0856775814913673e16


def verify_kepler_third_law(spec: Dict[str, Any]) -> VerifierResult:
    """Solar-system simplification: T² (yr²) ≈ a³ (AU³).

    The claim is binary: 'is this orbit consistent with Kepler's 3rd law
    for the Sun?' True iff |T² - a³| / a³ <= tolerance_relative.
    """
    name = "astronomy.kepler_third_law"
    T = spec.get("orbital_period_years")
    a = spec.get("semi_major_axis_au")
    claimed = spec.get("claimed_kepler_consistent")
    if T is None or a is None or claimed is None:
        return na(name)
    try:
        Tf = float(T)
        af = float(a)
    except (TypeError, ValueError):
        return error(name, "orbital_period_years and semi_major_axis_au must be numeric")
    if Tf <= 0 or af <= 0:
        return error(name, f"period and semi-major axis must be positive, got T={Tf}, a={af}")
    T_squared = Tf * Tf
    a_cubed = af ** 3
    rel_diff = abs(T_squared - a_cubed) / a_cubed
    tol = clamp_tol(spec, "tolerance_relative", 0.05)
    consistent = rel_diff <= tol
    data = {"orbital_period_years": Tf, "semi_major_axis_au": af,
            "T_squared": T_squared, "a_cubed": a_cubed,
            "relative_diff": rel_diff, "tolerance_relative": tol,
            "actual_consistent": consistent, "claimed_consistent": _exact_bool(claimed, "claimed_kepler_consistent"),
            "reference": "Kepler's 3rd law (heliocentric, solar-system units)"}
    where = ("In years and astronomical units T² = a³ holds for a body orbiting the Sun and far lighter than it; "
             "about another star the period also depends on that star's mass.")
    if consistent == _exact_bool(claimed, "claimed_kepler_consistent"):
        return where_it_holds(confirm(name,
                                      f"T²={T_squared:.4f} vs a³={a_cubed:.4f} (rel diff {rel_diff:.4f}); "
                                      f"consistent={consistent} matches claim",
                                      data), where)
    return where_it_holds(mismatch(name,
                                   f"T²={T_squared:.4f}, a³={a_cubed:.4f}, rel diff {rel_diff:.4f} > tol {tol}; "
                                   f"actual consistent={consistent}, "
                                   f"claimed {_exact_bool(claimed, 'claimed_kepler_consistent')}",
                                   data), where)


def verify_gravitational_force(spec: Dict[str, Any]) -> VerifierResult:
    """Newton's law of universal gravitation: F = G·m₁·m₂ / r²."""
    name = "astronomy.gravitational_force"
    m1 = spec.get("mass_1_kg")
    m2 = spec.get("mass_2_kg")
    r = spec.get("separation_m")
    claimed = spec.get("claimed_gravitational_force_N")
    if m1 is None or m2 is None or r is None or claimed is None:
        return na(name)
    try:
        m1f = float(m1)
        m2f = float(m2)
        rf = float(r)
        cf = float(claimed)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if m1f <= 0 or m2f <= 0:
        return error(name, f"masses must be positive (got {m1f}, {m2f})")
    if rf <= 0:
        return error(name, f"separation must be positive (got {rf})")
    actual = _G * m1f * m2f / (rf * rf)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    diff = abs(actual - cf)
    threshold = rel_tol * abs(actual)
    data = {"mass_1_kg": m1f, "mass_2_kg": m2f, "separation_m": rf,
            "actual_force_N": actual, "claimed_force_N": cf, "diff_N": diff,
            "G": _G, "formula": "F = G·m₁·m₂/r²"}
    return band(name, actual, cf, threshold, "force_N", data, fmt="{:.4e}", unit="N")


def verify_parallax_distance(spec: Dict[str, Any]) -> VerifierResult:
    """d (parsecs) = 1 / p (arcseconds)."""
    name = "astronomy.parallax_distance"
    p = spec.get("parallax_arcsec")
    claimed = spec.get("claimed_distance_parsec")
    if p is None or claimed is None:
        return na(name)
    try:
        pf = float(p)
        cf = float(claimed)
    except (TypeError, ValueError):
        return error(name, "parallax and claimed_distance must be numeric")
    if pf <= 0:
        return error(name, f"parallax must be positive, got {pf}")
    actual = 1.0 / pf
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-2)
    diff = abs(actual - cf)
    threshold = max(0.01, rel_tol * abs(actual))
    data = {"parallax_arcsec": pf, "actual_distance_parsec": actual,
            "claimed_distance_parsec": cf, "diff_pc": diff,
            "formula": "d (pc) = 1 / p (arcsec)"}
    return band(name, actual, cf, threshold, "distance_parsec", data, fmt="{:.4f}", unit="pc")


def verify_distance_modulus(spec: Dict[str, Any]) -> VerifierResult:
    """m - M = 5·log₁₀(d) - 5, where d is in parsecs.

    Given apparent_magnitude m and absolute_magnitude M, derive distance
    and compare to the claim.
    """
    name = "astronomy.apparent_magnitude_distance"
    m = spec.get("apparent_magnitude")
    M = spec.get("absolute_magnitude")
    claimed = spec.get("claimed_distance_parsec")
    if m is None or M is None or claimed is None:
        return na(name)
    try:
        mf = float(m)
        Mf = float(M)
        cf = float(claimed)
    except (TypeError, ValueError):
        return error(name, "magnitudes and distance must be numeric")
    # m - M = 5·log10(d) - 5  ⇒  d = 10^((m - M + 5) / 5)
    actual = LS.inverse(mf - Mf + 5.0, k=5.0, base=10)
    rel_tol = clamp_tol(spec, "tolerance_relative", 5e-2)
    diff = abs(actual - cf)
    # absolute floor 0.01 pc (was 0.5 pc, which at Proxima's 1.3 pc was a 38 % window)
    threshold = max(0.01, rel_tol * abs(actual))
    data = {"apparent_magnitude": mf, "absolute_magnitude": Mf,
            "actual_distance_parsec": actual, "claimed_distance_parsec": cf,
            "diff_pc": diff,
            "formula": "d = 10^((m - M + 5) / 5)",
            "shared_law": LS.law(k=5.0, base=10, inverse=True)}
    return band(name, actual, cf, threshold, "distance_parsec", data, fmt="{:.4f}", unit="pc")


def verify_gravitational_scale(spec: Dict[str, Any]) -> VerifierResult:
    """Gravitational quantities set THROUGH the Newtonian constant G: the escape velocity
    v = sqrt(2 G M / r), and the Schwarzschild radius r_s = 2 G M / c^2."""
    name = "astronomy.gravitational_scale"
    if all(k in spec for k in ("escape_mass_kg", "escape_radius_m", "claimed_escape_velocity_m_s")):
        try:
            M = float(spec["escape_mass_kg"]); r = float(spec["escape_radius_m"])
        except (TypeError, ValueError):
            return error(name, "escape_mass_kg / escape_radius_m must be numeric")
        if M <= 0 or r <= 0:
            return error(name, "mass and radius must be positive")
        horizon = _gscale.schwarzschild_radius_m(M)     # THE FORMULA'S RANGE (verifiers.base.outside_range)
        if r <= horizon:
            return outside_range(name, f"the radius {r:,.6g} m is at or inside this mass's Schwarzschild radius "
                                       f"{horizon:,.6g} m, from where nothing escapes: the formula would give "
                                       f"{_gscale.escape_velocity_m_s(M, r):,.6g} m/s, the speed of light or more",
                                 {"escape_mass_kg": M, "escape_radius_m": r, "schwarzschild_radius_m": horizon},
                                 formula="v = sqrt(2 G M / r)")
        # The claim AS WRITTEN ("11.2 km/s"), when the front plain-text form hands it over, lets the check honour the
        # precision the person stated (scale_base.compare / base.stated_tolerance_abs, 2026-10-07): 11186 m/s
        # IS 11.2 km/s to three figures. The structured form sends none and keeps the strict 1e-3.
        import re as _re
        lit, factor = None, 1.0
        aw = spec.get("claimed_escape_velocity_as_written")
        if isinstance(aw, str) and aw.strip():
            mm = _re.match(r"\s*([-+]?[\d.,]+(?:[eE][-+]?\d+)?)\s*(.*)$", aw)
            if mm:
                unit = _re.sub(r"\s+", " ", mm.group(2).strip().lower())
                if unit in ("km/s", "kilometers per second", "kilometres per second"):
                    lit, factor = mm.group(1), 1000.0
                elif unit in ("m/s", "meters per second", "metres per second", ""):
                    lit, factor = mm.group(1), 1.0
                else:
                    lit, factor = None, 1.0      # an unknown unit earns NO window (review 2026-10-08: "24,000 mph")
        return _gscale.compare(name, _gscale.escape_velocity_m_s(M, r),
                               spec["claimed_escape_velocity_m_s"], 1e-3,
                               {"formula": "v = sqrt(2 G M / r)"}, as_written=lit, unit_factor=factor,
                               hedged=_exact_bool(spec.get("hedged"), "hedged", default=False))
    if "schwarzschild_mass_kg" in spec and "claimed_schwarzschild_radius_m" in spec:
        try:
            M = float(spec["schwarzschild_mass_kg"])
        except (TypeError, ValueError):
            return error(name, "schwarzschild_mass_kg must be numeric")
        if M <= 0:
            return error(name, "mass must be positive")
        return _gscale.compare(name, _gscale.schwarzschild_radius_m(M),
                               spec["claimed_schwarzschild_radius_m"], 1e-3,
                               {"formula": "r_s = 2 G M / c^2"})
    return na(name)


def verify_light_travel(spec: Dict[str, Any]) -> VerifierResult:
    """Light-travel time and distance — astronomy THROUGH the speed of light c: t = d / c and
    d = c t (e.g. 1 AU is ~499 light-seconds away)."""
    name = "astronomy.light_travel"
    if "light_distance_m" in spec and "claimed_light_time_s" in spec:
        try:
            d = float(spec["light_distance_m"])
        except (TypeError, ValueError):
            return error(name, "light_distance_m must be numeric")
        if d <= 0:
            return error(name, "distance must be positive")
        return _rela.compare(name, _rela.light_travel_time_s(d), spec["claimed_light_time_s"], 1e-3,
                             {"formula": "t = d / c"})
    if "light_time_s" in spec and "claimed_light_distance_m" in spec:
        try:
            t = float(spec["light_time_s"])
        except (TypeError, ValueError):
            return error(name, "light_time_s must be numeric")
        if t <= 0:
            return error(name, "time must be positive")
        return _rela.compare(name, _rela.light_travel_distance_m(t), spec["claimed_light_distance_m"], 1e-3,
                             {"formula": "d = c t"})
    return na(name)


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    results: List[VerifierResult] = []
    av = packet.get("ASTRO_VERIFY") or {}

    if ("light_distance_m" in av and "claimed_light_time_s" in av) or \
       ("light_time_s" in av and "claimed_light_distance_m" in av):
        results.append(verify_light_travel(av))

    if all(k in av for k in ("orbital_period_years", "semi_major_axis_au", "claimed_kepler_consistent")):
        results.append(verify_kepler_third_law(av))
    if all(k in av for k in ("mass_1_kg", "mass_2_kg", "separation_m", "claimed_gravitational_force_N")):
        results.append(verify_gravitational_force(av))
    if (all(k in av for k in ("escape_mass_kg", "escape_radius_m", "claimed_escape_velocity_m_s"))
            or ("schwarzschild_mass_kg" in av and "claimed_schwarzschild_radius_m" in av)):
        results.append(verify_gravitational_scale(av))
    if "parallax_arcsec" in av and "claimed_distance_parsec" in av:
        # Disambiguate: if magnitudes are also present, the claimed_distance
        # is for the magnitude path. parallax check only runs when
        # magnitude fields are absent.
        if not ("apparent_magnitude" in av and "absolute_magnitude" in av):
            results.append(verify_parallax_distance(av))
    if all(k in av for k in ("apparent_magnitude", "absolute_magnitude", "claimed_distance_parsec")):
        results.append(verify_distance_modulus(av))

    if not results:
        results.append(na("astronomy", "no ASTRO_VERIFY artifacts present"))
    return results


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "light year", "planet", "orbit", "galaxy", "parsec", "magnitude", "nebula",
)
