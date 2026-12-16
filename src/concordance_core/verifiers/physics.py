"""Physics verifier.

Checks performed:
  * dimensional_consistency: parses both sides of an equation and verifies
    that they reduce to the same SI dimension tuple
    (mass, length, time, current, temperature, amount, luminous_intensity)
  * conservation: given before/after dictionaries of conserved quantities
    (mass, energy, momentum, charge, ...), verify within tolerance
  * planck_units: the Planck length/time/mass/energy/temperature from h, G, c, k_B
    (claimed_planck_length_m, claimed_planck_time_s, claimed_planck_mass_kg,
     claimed_planck_energy_J, claimed_planck_energy_gev, claimed_planck_temperature_k)

Equation format for dimensional check:
    "F = m * a"           # symbolic — uses sympy.physics.units
    "v = sqrt(2 * g * h)" # mixed numeric/symbolic
    Each named symbol must appear in `symbols`, mapping name -> unit string,
    e.g. {"F": "newton", "m": "kilogram", "a": "meter/second**2"}.

Conservation format:
    {"before": {"momentum": 12.5, "energy": 100.0},
     "after":  {"momentum": 12.499, "energy": 99.998},
     "tolerance_relative": 0.001}
"""
from __future__ import annotations
from fractions import Fraction
from keyword import iskeyword
from typing import Any, Dict, List, Optional
from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band, merge_checks
from .base import held_in_range, outside_range, where_it_holds  # a formula's verdict only inside its range
from ._integer import _exact_bool  # THE RULE (verifiers/_integer.py)
from .mathematics import ExpressionRefused, parse_expression  # the one way a text reaches sympy
from . import product_law as _law  # one law behind every value that is a product of powers
from . import rela_scale as _rela  # c-anchored mass-energy / Lorentz factor
from . import grav_scale as _grav  # G-anchored Newtonian gravitation
from . import planck_scale as _planck  # h-anchored; the Planck units join h, G, c, k_B

# sympy (with sympy.physics.units) is a ~4s import. Only the dimensional-
# consistency check needs it, so it loads on first use rather than at module
# import — this keeps the engine's cold start fast.
Integer = simplify = Symbol = u = None   # populated by _ensure_sympy()
_UNIT_TABLE = None                       # built lazily (sympy unit objects)


def _ensure_sympy() -> None:
    """Import sympy and build the unit table on first use. Idempotent."""
    global Integer, simplify, Symbol, u, _UNIT_TABLE
    if _UNIT_TABLE is not None:
        return
    from sympy import Integer as _Integer, simplify as _simplify, Symbol as _Symbol
    from sympy.physics import units as _u
    Integer, simplify, Symbol, u = _Integer, _simplify, _Symbol, _u
    _UNIT_TABLE = {
        # length
        "m": u.meter, "meter": u.meter, "meters": u.meter,
        "cm": u.centimeter, "mm": u.millimeter, "km": u.kilometer,
        # mass
        "kg": u.kilogram, "kilogram": u.kilogram, "kilograms": u.kilogram,
        "g": u.gram, "gram": u.gram, "grams": u.gram,
        # time
        "s": u.second, "sec": u.second, "second": u.second, "seconds": u.second,
        "ms": u.millisecond, "min": u.minute, "hr": u.hour, "h": u.hour,
        # force/energy/power
        "N": u.newton, "newton": u.newton, "newtons": u.newton,
        "J": u.joule, "joule": u.joule, "joules": u.joule,
        "W": u.watt, "watt": u.watt,
        # charge / current
        "C": u.coulomb, "coulomb": u.coulomb,
        "A": u.ampere, "ampere": u.ampere,
        # temperature
        "K": u.kelvin, "kelvin": u.kelvin,
        # pressure
        "Pa": u.pascal, "pascal": u.pascal, "atm": u.atmosphere, "atmosphere": u.atmosphere,
        # frequency
        "Hz": u.hertz, "hertz": u.hertz,
    }


def _parse_unit(unit_str: str):
    """Parse 'meter/second**2' or 'kg*m/s**2' into a sympy units expression."""
    _ensure_sympy()
    if not isinstance(unit_str, str):
        raise ExpressionRefused("a unit is a text")
    return parse_expression(unit_str, _UNIT_TABLE)


def _plain_identifier(name: Any) -> bool:
    """A symbols key is a name the parser can read back: a Python identifier that is no keyword and does
    not begin with an underscore. Any other key is refused with the packet."""
    return isinstance(name, str) and name.isidentifier() and not iskeyword(name) and not name.startswith("_")


def verify_dimensional_consistency(
    equation: str,
    symbols: Dict[str, str],
) -> VerifierResult:
    """Verify both sides of an equation have the same SI dimensions.

    Strategy: substitute each symbol with its unit expression, then convert
    both sides to a fixed set of SI base units and compare unit signatures.

    An equation, a unit or a symbols table the parser will not read returns NOT_APPLICABLE: nothing was
    checked, so no reading can stand on it, and run() lets no passing check in the packet stand beside it.
    """
    _ensure_sympy()
    check = "physics.dimensional"
    if not isinstance(symbols, dict) or not symbols:
        return na(check, "symbols must name each symbol and its unit")
    if not all(_plain_identifier(k) for k in symbols):
        return na(check, "a symbols key must be a plain identifier")
    if not isinstance(equation, str):
        return na(check, "an equation is a text")
    if "=" not in equation:
        return error(check, f"no '=' in equation {equation!r}")

    lhs_str, rhs_str = equation.split("=", 1)

    # Parse equation with ONLY the user's variable names as locals so
    # that 'm', 's', etc. are read as variables, not as unit tokens.
    eq_locals = {name: Symbol(name) for name in symbols.keys()}
    try:
        lhs = parse_expression(lhs_str, eq_locals)
        rhs = parse_expression(rhs_str, eq_locals)
    except ExpressionRefused as e:
        return na(check, f"the equation is not read: {e}")

    # Parse units with the unit table (separate namespace).
    try:
        subs = {Symbol(name): _parse_unit(unit_str) for name, unit_str in symbols.items()}
    except ExpressionRefused as e:
        return na(check, f"a unit is not read: {e}")

    base_units = [u.kilogram, u.meter, u.second, u.ampere, u.kelvin, u.mol, u.candela]
    try:
        lhs_base = u.convert_to(lhs.subs(subs), base_units).n()
        rhs_base = u.convert_to(rhs.subs(subs), base_units).n()
    except Exception as e:
        return error("physics.dimensional", f"unit conversion failure: {e}")

    def _unit_signature(expr):
        if expr.is_number:
            return Integer(1)
        coeff, rest = expr.as_coeff_Mul()
        return rest

    lhs_sig = _unit_signature(lhs_base)
    rhs_sig = _unit_signature(rhs_base)

    if simplify(lhs_sig - rhs_sig) == 0:
        return confirm(
            "physics.dimensional",
            f"both sides reduce to {lhs_sig}",
            {"lhs_units": str(lhs_sig), "rhs_units": str(rhs_sig)},
        )
    return mismatch(
        "physics.dimensional",
        f"LHS units {lhs_sig} != RHS units {rhs_sig}",
        {"lhs_units": str(lhs_sig), "rhs_units": str(rhs_sig)},
    )


def verify_conservation(
    before: Dict[str, float],
    after: Dict[str, float],
    *,
    tolerance_relative: float = 1e-6,
    tolerance_absolute: float = 0.0,
) -> VerifierResult:
    """Check each named quantity is conserved within tolerance."""
    if not before or not after:
        return na("physics.conservation", "missing before or after dict")

    keys = sorted(set(before) | set(after))
    failures = []
    details = {}
    bands = []
    for k in keys:
        b = before.get(k)
        a = after.get(k)
        if b is None or a is None:
            failures.append(f"{k}: present in only one of before/after")
            continue
        diff = abs(a - b)
        scale = max(abs(b), abs(a), 1e-30)
        rel = diff / scale
        details[k] = {"before": b, "after": a, "abs_diff": diff, "rel_diff": rel}
        # conserved iff diff <= tolerance_absolute OR rel <= tolerance_relative: one band of the larger window
        bands.append(band("physics.conservation", b, a, max(tolerance_absolute, tolerance_relative * scale), k))
    merged = merge_checks("physics.conservation", bands, details)
    if failures:
        bad = failures + ([merged.detail] if merged.status == "MISMATCH" else [])
        return mismatch("physics.conservation", "; ".join(bad), merged.data)
    if merged.status == "CONFIRMED":
        return confirm("physics.conservation", f"all {len(keys)} quantities conserved; " + merged.detail, merged.data)
    return merged


def verify_kinematic_motion(spec: Dict[str, Any]) -> VerifierResult:
    """1D constant-acceleration kinematics: d = v0·t + 0.5·a·t².

    Inputs (all SI-consistent; the verifier doesn't enforce unit names):
        v0                   — initial velocity (m/s)
        a                    — acceleration (m/s²)
        t                    — elapsed time (s)
        claimed_displacement — claimed position change (m)
        tolerance_relative   — relative tolerance (default 1e-6)
        tolerance_absolute   — absolute tolerance floor (default 1e-9)
    """
    name = "physics.kinematic_motion"
    v0 = spec.get("v0")
    a = spec.get("a")
    t = spec.get("t")
    claimed = spec.get("claimed_displacement")
    if v0 is None or a is None or t is None or claimed is None:
        return na(name)
    try:
        v0_f, a_f, t_f, c_f = float(v0), float(a), float(t), float(claimed)
    except (TypeError, ValueError):
        return error(name, f"non-numeric input: v0={v0!r}, a={a!r}, t={t!r}, claimed={claimed!r}")
    if t_f < 0:
        return mismatch(name, f"time must be non-negative, got {t_f}")
    # THE FORMULA'S RANGE (verifiers.base.outside_range): steady acceleration holds only while the speed stays below light
    fastest = max(abs(v0_f), abs(v0_f + a_f * t_f))
    if fastest > _SPEED_OF_LIGHT_M_PER_S or (fastest == _SPEED_OF_LIGHT_M_PER_S and a_f != 0):
        return outside_range(name, f"the speed would reach {fastest:,.6g} m/s, and nothing moves faster than light, "
                                   f"or speeds up or slows down at its speed",
                             {"v0": v0_f, "a": a_f, "t": t_f, "claimed": c_f}, formula="d = v0·t + ½·a·t²")
    actual = v0_f * t_f + 0.5 * a_f * t_f * t_f
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-6)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-9)
    diff = abs(actual - c_f)
    return band(name, actual, c_f, max(abs_tol, rel_tol * max(abs(actual), abs(c_f))), "displacement",
                {"actual": actual, "claimed": c_f, "diff": diff, "v0": v0_f, "a": a_f, "t": t_f,
                 "formula": "d = v0·t + ½·a·t²"}, unit="m")


# Speed of light in vacuum (SI: m/s). Public-domain physical constant.
_SPEED_OF_LIGHT_M_PER_S = 299_792_458.0


def verify_relativistic_speed_limit(spec: Dict[str, Any]) -> VerifierResult:
    """Special relativity: no massive object travels at or above c.

    Inputs:
        speed_m_per_s   — claimed speed (in vacuum-equivalent units, m/s)
        massive         — bool: True for objects with rest mass (default True).
                          Photons/gluons/gravitons (massive=False) travel at c.
    A claim that a massive object reaches v ≥ c is a MISMATCH (the
    Lorentz factor diverges; v = c is not attainable for m > 0).
    """
    name = "physics.relativistic_speed_limit"
    v = spec.get("speed_m_per_s")
    if v is None:
        return na(name)
    try:
        v_f = float(v)
    except (TypeError, ValueError):
        return error(name, f"speed must be numeric, got {v!r}")
    if v_f < 0:
        return error(name, f"speed must be non-negative, got {v_f}")
    massive = spec.get("massive", True)
    c = _SPEED_OF_LIGHT_M_PER_S
    data = {"speed_m_per_s": v_f, "c_m_per_s": c, "fraction_of_c": v_f / c, "massive": _exact_bool(massive, "massive")}
    if not massive:
        # massless particles travel at exactly c.
        if abs(v_f - c) < 1.0:
            return confirm(name, "massless particle at v = c (within 1 m/s)", data)
        return mismatch(name,
                        f"massless particle should travel at c = {c:.0f} m/s, claim is {v_f:.0f}",
                        data)
    if v_f >= c:
        return mismatch(name,
                        f"massive object cannot reach v = {v_f:.0f} m/s ≥ c = {c:.0f} m/s; "
                        f"Lorentz factor diverges",
                        data)
    return confirm(name,
                   f"massive object at {v_f:.3g} m/s ({v_f/c:.4%} of c), within relativistic bound",
                   data)


def verify_newtons_second_law(spec: Dict[str, Any]) -> VerifierResult:
    """F = m × a (magnitude check, SI units).

    Closes a gap that dimensional analysis can't catch: if user says
    'F = 100 N when m=2 kg and a=3 m/s²', dimensional check is happy
    (units balance) but the magnitude is wrong by ~17×. This check
    verifies the actual product.
    """
    name = "physics.newtons_second_law"
    m = spec.get("mass_kg")
    a = spec.get("acceleration_m_per_s2")
    F_claimed = spec.get("claimed_force_N")
    if m is None or a is None or F_claimed is None:
        return na(name)
    try:
        mf, af, Ff = float(m), float(a), float(F_claimed)
    except (TypeError, ValueError):
        return error(name, "mass_kg, acceleration_m_per_s2, and claimed_force_N must be numeric")
    if not mf > 0:                                    # THE FORMULA'S RANGE: a body has mass (2026-12-11: −2 kg held)
        return outside_range(name, f"the mass {mf:g} kg is not positive, and F = m × a is a law of bodies with mass",
                             {"mass_kg": mf, "acceleration_m_per_s2": af, "claimed_force_N": Ff}, formula="F = m × a")
    actual_F = mf * af
    rel_tol = clamp_tol(spec, "rel_tol", 1e-3)
    abs_tol = clamp_tol(spec, "abs_tol", 1e-6)
    threshold = max(abs_tol, abs(actual_F) * rel_tol)
    diff = abs(actual_F - Ff)
    data = {
        "mass_kg": mf, "acceleration_m_per_s2": af,
        "actual_force_N": actual_F, "claimed_force_N": Ff,
        "diff": diff, "tol_abs": threshold,
        "formula": "F = m × a",
        "source": "Newton's second law (definition of force)",
    }
    return where_it_holds(band(name, actual_F, Ff, threshold, "force_N", data, unit="N"),
                          "By Newton's second law, for a body of constant mass moving far slower than light.")


_KINETIC_ENERGY = _law.Form(Fraction(1, 2), ("mass_kg", 1), ("velocity_m_per_s", 1), ("velocity_m_per_s", 1))


def verify_kinetic_energy_basic(spec: Dict[str, Any]) -> VerifierResult:
    """KE = ½ × m × v²  (magnitude check, SI units).

    Same pattern as F=ma: cover the magnitude version of a basic
    classical-mechanics identity. The `energy` verifier handles a
    similar check; this is here so claims classified as `physics`
    don't fall through.
    """
    name = "physics.kinetic_energy"
    m = spec.get("mass_kg")
    v = spec.get("velocity_m_per_s")
    KE_claimed = spec.get("claimed_kinetic_energy_J")
    if m is None or v is None or KE_claimed is None:
        return na(name)
    try:
        mf, vf, Kf = float(m), float(v), float(KE_claimed)
    except (TypeError, ValueError):
        return error(name, "mass_kg, velocity_m_per_s, claimed_kinetic_energy_J must be numeric")
    if not mf > 0:
        return outside_range(name, f"the mass {mf:g} kg is not positive, and KE = ½ m v² is the energy of a body with "
                                   f"mass", {"mass_kg": mf, "velocity_m_per_s": vf, "claimed_kinetic_energy_J": Kf},
                             formula="KE = ½ m v²")
    if abs(vf) >= _SPEED_OF_LIGHT_M_PER_S:            # THE FORMULA'S RANGE (verifiers.base.outside_range)
        return outside_range(name, f"the speed {vf:,.6g} m/s is at or past the speed of light, which no body with "
                                   f"mass reaches", {"mass_kg": mf, "velocity_m_per_s": vf,
                                                     "claimed_kinetic_energy_J": Kf}, formula="KE = ½ m v²")
    inputs = {"mass_kg": m, "velocity_m_per_s": v}
    actual = _KINETIC_ENERGY.value(**inputs)
    rel_tol = clamp_tol(spec, "rel_tol", 1e-3)
    abs_tol = clamp_tol(spec, "abs_tol", 1e-6)
    flat = max(abs_tol, abs(actual) * rel_tol)
    written = spec.get("claimed_kinetic_energy_as_written")

    def judged(rounding: Optional[float] = None, settled: bool = False) -> VerifierResult:
        threshold, extra = flat, {}
        if written:                                                 # the one rule (2026-10-08, H6)
            from .base import window_for
            threshold, extra = window_for(spec, "claimed_kinetic_energy_as_written", flat, 1.0, actual, claimed=Kf,
                                          rounding=rounding)
        if settled:                     # the exact forms hold the claim: the stated window, widened to admit it
            threshold, extra = max(threshold, abs(actual - Kf)), dict(extra, settled_exactly=True)
        data = {
            "mass_kg": mf, "velocity_m_per_s": vf,
            "actual_kinetic_energy_J": actual, "claimed_kinetic_energy_J": Kf,
            "diff": abs(actual - Kf), "tol_abs": threshold, **extra,
            "formula": "KE = ½ m v²",
            "source": "classical mechanics (definition of kinetic energy)",
            "shared_law": _law.law(kinetic_energy_J=_KINETIC_ENERGY),
        }
        return band(name, actual, Kf, threshold, "kinetic_energy_J", data, unit="J")

    # THE DOUBLES' VERDICT ON A STATED CLAIM IS OPENED AGAIN ON THE EXACT FORMS (verifiers/product_law.py)
    first = _law.opened_again(judged(), _KINETIC_ENERGY, inputs, written, spec.get("hedged"), Kf,
                              lambda: judged(0.0, True))
    # THE FORMULA'S RANGE: ½ m v² is the slow form of (γ − 1) m c² = m v² / (s (1 + s)), s = √(1 − v²/c²), written so
    # that nothing near 1 is taken from 1. Its verdict stands where that one gives the same.
    s = (1.0 - (vf / _SPEED_OF_LIGHT_M_PER_S) ** 2) ** 0.5
    return held_in_range(first, [mf * vf * vf / (s * (1.0 + s))], formula="KE = ½ m v²",
                         fuller="the relativistic kinetic energy (γ − 1) m c²")


def verify_mass_energy(spec: Dict[str, Any]) -> VerifierResult:
    """Mass-energy and time dilation — physics THROUGH the speed of light c: the rest energy
    E = m c^2, and the Lorentz factor gamma = 1 / sqrt(1 - (v/c)^2)."""
    name = "physics.mass_energy"
    if "rest_mass_kg" in spec and "claimed_rest_energy_J" in spec:
        try:
            m = float(spec["rest_mass_kg"])
        except (TypeError, ValueError):
            return error(name, "rest_mass_kg must be numeric")
        if m <= 0:
            return error(name, "rest mass must be positive")
        return _rela.compare(name, _rela.rest_energy_J(m), spec["claimed_rest_energy_J"], 1e-3,
                             {"formula": "E = m c^2"})
    if "lorentz_velocity_m_per_s" in spec and "claimed_lorentz_factor" in spec:
        try:
            g = _rela.lorentz_factor(float(spec["lorentz_velocity_m_per_s"]))
        except (TypeError, ValueError, ZeroDivisionError):  # v = c divides by zero; v > c is a ValueError
            return error(name, "lorentz_velocity_m_per_s must be numeric and below c")
        return _rela.compare(name, g, spec["claimed_lorentz_factor"], 1e-3,
                             {"formula": "gamma = 1/sqrt(1-(v/c)^2)"})
    return na(name)


def verify_gravitation(spec: Dict[str, Any]) -> VerifierResult:
    """Newton's law of universal gravitation F = G m1 m2 / r^2 — physics THROUGH the gravitational
    constant G."""
    name = "physics.gravitation"
    try:
        m1 = float(spec["grav_mass_1_kg"]); m2 = float(spec["grav_mass_2_kg"]); r = float(spec["grav_separation_m"])
    except (KeyError, TypeError, ValueError):
        return error(name, "grav_mass_1_kg / grav_mass_2_kg / grav_separation_m must be numeric")
    if m1 <= 0 or m2 <= 0 or r <= 0:
        return error(name, "masses and separation must be positive")
    return _grav.compare(name, _grav.gravitational_force_N(m1, m2, r),
                         spec["claimed_gravitational_force_N"], 1e-3, {"formula": "F = G m1 m2 / r^2"})


_PLANCK_CHECKS = (
    ("claimed_planck_length_m", _planck.planck_length_m, "l_P = sqrt(hbar G / c^3)", "m"),
    ("claimed_planck_time_s", _planck.planck_time_s, "t_P = sqrt(hbar G / c^5)", "s"),
    ("claimed_planck_mass_kg", _planck.planck_mass_kg, "m_P = sqrt(hbar c / G)", "kg"),
    ("claimed_planck_energy_J", _planck.planck_energy_J, "E_P = sqrt(hbar c^5 / G)", "J"),
    ("claimed_planck_energy_gev", _planck.planck_energy_GeV, "E_P = sqrt(hbar c^5 / G) / e", "GeV"),
    ("claimed_planck_temperature_k", _planck.planck_temperature_K, "T_P = E_P / k_B", "K"),
)


def verify_planck_units(spec: Dict[str, Any]) -> VerifierResult:
    """The Planck units — the Planck length l_P = sqrt(hbar G / c^3) (1.616255e-35 m, the smallest
    length with measured meaning: quantum, gravity and light in ONE number), Planck time t_P = l_P/c,
    Planck mass m_P = sqrt(hbar c / G), Planck energy E_P = m_P c^2 (1.2209e19 GeV) and Planck
    temperature T_P = E_P / k_B. physics THROUGH three anchors at once (h, G, c; k_B for T_P) — every
    value an exact function of the constant table. Any subset of the claimed_planck_* keys."""
    name = "physics.planck_units"
    asked = [chk for chk in _PLANCK_CHECKS if chk[0] in spec]
    if not asked:
        return na(name)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)   # G is known to 2.2e-5; 1e-3 absorbs a 4-digit claim
    data: Dict[str, Any] = {"h": _planck._h, "G": _planck._G, "c": _planck._c, "k_B": _planck._kB,
                            "rel_tol": rel_tol}
    results = []
    for key, fn, formula, unit in asked:
        try:
            cl = float(spec[key])
        except (TypeError, ValueError):
            return error(name, f"{key} must be numeric")
        actual = fn()
        what = key.replace("claimed_", "")
        data[what] = actual
        data[key] = cl
        results.append(band(name, actual, cl, rel_tol * abs(actual), what, {"formula_" + what: formula}, unit=unit))
    return merge_checks(name, results, data)


GOLDEN_PACKET_KEY = "PHYS_VERIFY"
GOLDEN_EXAMPLE = {"mass_kg": 2.0, "acceleration_m_per_s2": 3.0, "claimed_force_N": 6.0}  # F = ma


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    results: List[VerifierResult] = []
    pv = packet.get("PHYS_VERIFY") or {}

    if ("rest_mass_kg" in pv and "claimed_rest_energy_J" in pv) or \
       ("lorentz_velocity_m_per_s" in pv and "claimed_lorentz_factor" in pv):
        results.append(verify_mass_energy(pv))

    if all(k in pv for k in ("grav_mass_1_kg", "grav_mass_2_kg", "grav_separation_m",
                             "claimed_gravitational_force_N")):
        results.append(verify_gravitation(pv))

    if any(k in pv for k, _fn, _f, _u in _PLANCK_CHECKS):
        results.append(verify_planck_units(pv))

    if "equation" in pv and ("symbols" in pv or "dimensions" in pv):
        results.append(verify_dimensional_consistency(pv["equation"], pv.get("symbols") or pv.get("dimensions")))

    if "before" in pv and "after" in pv:
        # Clamp caller tolerances at the boundary: a caller may TIGHTEN but never LOOSEN past the
        # verifier default, else an adversarial packet widens the window to force CONFIRMED on a
        # quantity that is not actually conserved. (verify_kinematic/relativistic already clamp.)
        rel_tol = clamp_tol(pv, "tolerance_relative", 1e-6)
        abs_tol = clamp_tol(pv, "tolerance_absolute", 0.0)
        if pv.get("law"):
            results.append(
                verify_named_conservation(
                    pv["law"],
                    pv["before"],
                    pv["after"],
                    tolerance_relative=rel_tol,
                    tolerance_absolute=abs_tol,
                )
            )
        else:
            results.append(
                verify_conservation(
                    pv["before"],
                    pv["after"],
                    tolerance_relative=rel_tol,
                    tolerance_absolute=abs_tol,
                )
            )

    if all(k in pv for k in ("v0", "a", "t", "claimed_displacement")):
        results.append(verify_kinematic_motion(pv))

    if "speed_m_per_s" in pv:
        results.append(verify_relativistic_speed_limit(pv))

    # Magnitude checks for everyday claims (F=ma, KE=½mv²)
    if all(k in pv for k in ("mass_kg", "acceleration_m_per_s2", "claimed_force_N")):
        results.append(verify_newtons_second_law(pv))
    if all(k in pv for k in ("mass_kg", "velocity_m_per_s", "claimed_kinetic_energy_J")):
        results.append(verify_kinetic_energy_basic(pv))

    if not results:
        results.append(na("physics", "no PHYS_VERIFY artifacts present"))
    if any(r.name == "physics.dimensional" and r.status == "NOT_APPLICABLE" for r in results):
        # As in mathematics: a step's status drops NOT_APPLICABLE, so a passing check beside a refused text would read
        # the whole packet as HOLDS, and it goes. A MISMATCH or an error stands, so a refused text hides no false claim.
        return [r for r in results if r.status != "CONFIRMED"]
    return results


# ---------------------------------------------------------------------
# V5: named-law conservation presets
# ---------------------------------------------------------------------

_LAW_PROFILES = {
    "energy": {
        "required_keys_any_of": [
            ("kinetic_energy", "potential_energy"),
            ("KE", "PE"),
            ("E_total",),
            ("E",),
        ],
        "preferred_unit": "joule",
    },
    "momentum": {
        "required_keys_any_of": [
            ("p",), ("p_x", "p_y"), ("momentum",), ("p_x", "p_y", "p_z"),
        ],
        "preferred_unit": "kilogram*meter/second",
    },
    "charge": {
        "required_keys_any_of": [("Q",), ("q",), ("charge",), ("total_charge",)],
        "preferred_unit": "coulomb",
    },
    "mass": {
        "required_keys_any_of": [("m",), ("mass",), ("total_mass",)],
        "preferred_unit": "kilogram",
    },
}


def verify_named_conservation(
    law: str, before, after,
    tolerance_relative: float = 1e-6, tolerance_absolute: float = 0.0,
):
    """Conservation check that also enforces a named-law key profile.

    Confirms that the keys in `before` and `after` match a recognized profile
    for the named law, then runs the numeric conservation check.
    """
    law_key = (law or "").lower()
    profile = _LAW_PROFILES.get(law_key)
    if profile is None:
        return error(
            "physics.named_conservation",
            f"unknown law {law!r}; recognized: {sorted(_LAW_PROFILES)}",
        )
    keys = set(before.keys()) | set(after.keys())
    matched_profile = None
    for required in profile["required_keys_any_of"]:
        if all(k in keys for k in required):
            matched_profile = required
            break
    if matched_profile is None:
        return mismatch(
            "physics.named_conservation",
            f"{law} conservation requires one of {profile['required_keys_any_of']!r}; "
            f"got keys {sorted(keys)}",
        )
    # For multi-key profiles (e.g. KE + PE), sum into a total and compare.
    # For single-key profiles, fall back to per-quantity verify_conservation.
    if len(matched_profile) > 1:
        try:
            total_before = sum(float(before[k]) for k in matched_profile)
            total_after = sum(float(after[k]) for k in matched_profile)
        except Exception as e:
            return error("physics.named_conservation", f"sum failed: {e}")
        diff = abs(total_after - total_before)
        rel = diff / abs(total_before) if total_before != 0 else diff
        data = {"law": law, "matched_profile": list(matched_profile),
                "total_before": total_before, "total_after": total_after,
                "abs_diff": diff, "rel_diff": rel,
                "preferred_unit": profile["preferred_unit"]}
        # conserved iff diff <= tolerance_absolute OR rel <= tolerance_relative: one band of the larger window
        tol = max(tolerance_absolute, tolerance_relative * (abs(total_before) if total_before != 0 else 1.0))
        r = band("physics.named_conservation", total_before, total_after, tol, "total", data)
        if r.status == "ERROR":
            return r
        if r.passed:
            return confirm("physics.named_conservation", f"{law} conserved: " + r.detail, r.data)
        return mismatch("physics.named_conservation", f"{law} not conserved: " + r.detail, r.data)

    result = verify_conservation(
        before, after,
        tolerance_relative=tolerance_relative,
        tolerance_absolute=tolerance_absolute,
    )
    if result.status == "CONFIRMED":
        return confirm("physics.named_conservation",
                       f"{law} conserved (profile {matched_profile}): " + result.detail,
                       {**(result.data or {}), "law": law,
                        "matched_profile": list(matched_profile),
                        "preferred_unit": profile["preferred_unit"]})
    if result.status == "MISMATCH":
        return mismatch("physics.named_conservation",
                        f"{law} not conserved: " + result.detail,
                        {**(result.data or {}), "law": law,
                         "matched_profile": list(matched_profile)})
    return result


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "velocity", "acceleration", "momentum", "gravity", "friction", "kinetic", "terminal velocity", "projectile",
    "newtons", "accelerating", "accelerates", "from rest", "deceleration", "free fall",
)
