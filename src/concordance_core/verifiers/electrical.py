"""Electrical engineering verifier (engineering / physical-substance grid axis
sibling to chemistry, physics, manufacturing, astronomy).

Deterministic checks against canonical electrical-circuits laws:
Ohm's law, electrical power, Kirchhoff's voltage/current laws, and
RC time constants. All formulas are public-domain.

Checks performed:

  * electrical.ohms_law
      V = I·R. Given any two of (V, I, R), the third must match claim
      within tolerance.
  * electrical.power
      P = V·I = I²·R = V²/R. Three forms cross-checked against claim.
  * electrical.kirchhoff_voltage_loop
      Sum of EMF/voltage drops around any closed loop = 0. Given
      a list of signed voltages, the sum must equal claim within tol.
  * electrical.rc_time_constant
      τ = R·C (seconds). Capacitor voltage v(t) = V·(1 - e^(-t/τ)).
      Given R, C, and t, the claimed fraction-of-final must match.
  * electrical.loaded_gain
      A = mu·R/(r + R): a source of open-circuit gain mu behind the resistance r inside it, into a load R.
      All three fix it; with one missing, a claim above mu is false and any other is left open, the
      missing fact and the proved limit named.
  * electrical.miller_input_capacitance
      C_in = C_i + C_f·(1 + A). Without the gain A the claim is held to the floor C_i + C_f (and, with
      the open-circuit gain, to a ceiling) and otherwise left open.
  * electrical.reflection_coefficient — THE SMITH CHART'S OWN MAP, in its literal domain
      z = Z/Z0 (complex), Γ = (z − 1)/(z + 1), z = (1 + Γ)/(1 − Γ); |Γ| ≤ 1 for a passive load,
      VSWR = (1 + |Γ|)/(1 − |Γ|), return loss = −20·log10|Γ|. Given Z (re, im) and Z0, the claimed
      Γ (re, im), |Γ|, VSWR or return loss must match; the inverse is checked too (Γ → Z). A single
      frequency, lossless reference, no component model — the idealized chart, nothing more.
  * electrical.local_oscillator         - f_LO = f_signal + f_IF (oscillator above) or f_signal - f_IF (below)
  * electrical.image_frequency          - f_image = f_signal + 2 f_IF (above) or f_signal - 2 f_IF (below)
  * electrical.image_share_in_band      - max(0, 1 - 2 f_IF / (f_high - f_low)): the share of a band whose image
                                          falls inside the band
  * electrical.tuning_capacitance_ratio - C_max / C_min = (f_high / f_low)^2
  * electrical.loaded_q                 - Q = f_0 / bandwidth

ELEC_VERIFY packet shape (any subset of fields):
    {
      "voltage_V": 12.0, "current_A": 0.5, "resistance_ohm": 24.0,

      "open_circuit_gain": 20, "output_resistance_ohm": 10000, "load_ohm": 30000, "claimed_loaded_gain": 15,
      "miller_input_F": 3e-12, "miller_feedback_F": 8e-12, "miller_gain": 14, "claimed_miller_input_F": 123e-12,

      "power_W_claim": 6.0,

      "voltages_in_loop": [9, -4.5, -4.5],
      "claimed_loop_sum_V": 0.0,

      "z_real_ohm": 50, "z_imag_ohm": 50, "z0_ohm": 50,
      "claimed_gamma_real": 0.2, "claimed_gamma_imag": 0.4, "claimed_gamma_mag": 0.4472,
      "claimed_vswr": 2.618, "claimed_return_loss_db": 6.99,

      "resistance_ohm_rc": 1000, "capacitance_F": 1e-6,
      "elapsed_s": 1e-3,
      "supply_V": 5.0,
      "claimed_capacitor_voltage_V": 3.16,

      "signal_hz": 660e3, "intermediate_hz": 455e3, "injection": "high",
      "claimed_oscillator_hz": 1115e3, "claimed_image_hz": 1570e3,
      "band_low_hz": 540e3, "band_high_hz": 1600e3, "claimed_image_share": 0.1415,
      "tune_low_hz": 540e3, "tune_high_hz": 1600e3, "claimed_capacitance_ratio": 8.779,
      "center_hz": 455e3, "bandwidth_hz": 10e3, "claimed_q": 45.5,
    }
"""
from __future__ import annotations
import math
from typing import Any, Dict, List

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band, merge_checks, window_for
from .base import dispatch  # declarative run() driver
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference)


def _band(name: str, actual: float, claimed: float, what: str, data: Dict[str, Any],
          rel_tol: float = 1e-3, abs_tol: float = 1e-6, unit: str = ""):
    """The band every true claim must lie in: ±max(abs_tol, rel_tol·|actual|) around the recomputed value."""
    return band(name, actual, claimed, max(abs_tol, rel_tol * abs(actual)), what, data, unit=unit)


from .base import bound, limit_in  # the one-sided limit an open claim is held to, and a limit handed in as an input


# -- A STAGE WITH A FACT MISSING (2026-12-03) --------------------------------------------------------------------------
# An amplifying stage is a source of open-circuit gain mu behind the resistance inside it, working into a load: the
# load and that resistance divide the output, so the gain is A = mu * R / (r + R). A triode stage is this with its
# amplification factor and plate resistance, and so is any amplifier's output into a load. Its output also reaches
# back to its input through whatever capacitance joins the two, and that capacitance is seen 1 + A times over (Miller,
# 1920): C_in = C_i + C_f * (1 + A). Each claim is fixed only when every fact in its formula is given. With one
# missing, these two checks answer as geometry.quadrilateral_area does: a claim outside the limit the given facts
# prove is a MISMATCH, false whatever the missing fact is; any other is NOT_APPLICABLE, with the missing fact (`need`)
# and the proved limit (`limit`) named, and derivation._reduce_domain_results keeps the step from CONFIRMED.
# The window is the scale of the quantity (rel_tol * actual), never a flat floor: a capacitance is 1e-12 of a farad.
# A LIMIT HANDED ON. The gain that multiplies the capacitance may itself be open: a stage whose load is missing proves
# only "above 0, below mu". An input named in LIMIT_INPUTS can be handed as that proved limit in place of a value
# (the field `<name>_limit`, read with base.limit_in), by a caller or by a bind whose source is an open claim
# (derivation.verify_derivation carries it only into an input named here). A limit refutes; it never confirms.
LIMIT_INPUTS = ("miller_gain",)
_STAGE_FACTS = (("open_circuit_gain", "the open-circuit gain"), ("output_resistance_ohm", "the resistance inside the source"),
                ("load_ohm", "the load"))


def _optional(value: Any) -> Any:
    return None if value is None else float(value)


def verify_loaded_gain(spec: Dict[str, Any]) -> VerifierResult:
    """A = mu * R / (r + R): open_circuit_gain mu, output_resistance_ohm r (zero for an ideal source), load_ohm R, and
    claimed_loaded_gain, the SIZE of the gain (no sign is read). All three facts fix it. With mu given and the load or
    the resistance missing, the gain is above zero and never above mu, so a claim above mu is false whatever the
    missing fact is. Without mu nothing limits it from above.
      ELEC_VERIFY: {"open_circuit_gain": 20, "output_resistance_ohm": 10000, "load_ohm": 30000,
                    "claimed_loaded_gain": 15}"""
    name = "electrical.loaded_gain"
    try:
        claimed = float(spec.get("claimed_loaded_gain"))
        mu = _optional(spec.get("open_circuit_gain"))
        inside = _optional(spec.get("output_resistance_ohm"))
        load = _optional(spec.get("load_ohm"))
    except (TypeError, ValueError, OverflowError):
        return error(name, "the claimed gain and each fact given must be numeric")
    if mu is not None and not (math.isfinite(mu) and mu > 0):
        return error(name, "open_circuit_gain must be positive and finite")
    if inside is not None and not (math.isfinite(inside) and inside >= 0):
        return error(name, "output_resistance_ohm must be zero or more, and finite")
    if load is not None and not (math.isfinite(load) and load > 0):
        return error(name, "load_ohm must be positive and finite")
    if claimed < 0:
        return error(name, "claimed_loaded_gain is the size of the gain: this check reads no sign, so send it without one")
    data: Dict[str, Any] = {"formula": "A = mu * R / (r + R)"}
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    if mu is not None and inside is not None and (load is not None or inside == 0):
        actual = mu if inside == 0 else mu * (load / (inside + load))
        return band(name, actual, claimed, rel_tol * actual, "gain", dict(data, open_circuit_gain=mu))
    # A fact is missing. The limit the given facts prove is all that can be judged.
    if not math.isfinite(claimed) or claimed == 0:
        return mismatch(name, f"claimed gain {claimed:g}: the size of a stage's gain is above zero and finite", data)
    given = {"open_circuit_gain": mu, "output_resistance_ohm": inside, "load_ohm": load}
    missing = [(k, words) for k, words in _STAGE_FACTS if given[k] is None]
    need = " with ".join(k for k, _ in missing)
    ask = ("What is " if len(missing) == 1 else "What are ") + " and ".join(words for _, words in missing) + "?"
    limit: Dict[str, Any] = {"what": "gain", "above": 0.0}
    if mu is None:
        limit["holds_for"] = "every stage: no open-circuit gain was given to limit it from above"
        room = f"The gain is above 0 and nothing given limits it from above; claimed {claimed:,.6g} is within that"
    else:
        over = bound(name, claimed, mu, "max", "claimed gain", data, tol=rel_tol * mu)
        if over.status == "MISMATCH":
            return mismatch(name, f"claimed gain {claimed:,.6g} is above {mu:,.6g}, the open-circuit gain, which the gain "
                                  f"into a load never passes: false whatever {' and '.join(w for _, w in missing)} "
                                  f"{'is' if len(missing) == 1 else 'are'}", over.data)
        if over.status != "CONFIRMED":
            return over
        limit.update({"below" if inside is not None else "at_most": mu,
                      "reached": ("by no load: the gain nears it as the load grows" if inside is not None
                                  else "only with no resistance inside the source"),
                      "holds_for": "every value of " + " and ".join(k for k, _ in missing)})
        room = f"The gain is above 0 and never above {mu:,.6g}; claimed {claimed:,.6g} is within that"
    return na(name, f"the gain into a load needs three facts and {('none was', 'one was', 'two were')[3 - len(missing)]} given. "
                    f"Missing: {need}. {room}: neither confirmed nor refuted",
              dict(data, limit=limit, need=need, framing_question=ask,
                   example={"open_circuit_gain": 20, "output_resistance_ohm": 10000, "load_ohm": 30000,
                            "claimed_loaded_gain": 15}))


def verify_miller_input_capacitance(spec: Dict[str, Any]) -> VerifierResult:
    """C_in = C_i + C_f * (1 + A): miller_input_F C_i from the input to the common side, miller_feedback_F C_f from the
    input to the output, miller_gain A the size of the inverting gain, and claimed_miller_input_F. With the gain given
    the claim is judged. Without it, C_in is at least C_i + C_f (no gain at all), and with open_circuit_gain mu given
    it is at most C_i + C_f * (1 + mu), since no stage has more gain than that: a claim outside is false whatever the
    gain is. The gain may also be given as the limit it is proved to lie in, miller_gain_limit (the shape an open
    claim's own `limit` has; a stage whose load is missing hands its gain on this way through a bind). The capacitance
    is then held to what the ends of that limit give: refuted outside them, never confirmed inside them.
      ELEC_VERIFY: {"miller_input_F": 3e-12, "miller_feedback_F": 8e-12, "miller_gain": 14,
                    "claimed_miller_input_F": 123e-12}"""
    name = "electrical.miller_input_capacitance"
    try:
        claimed = float(spec.get("claimed_miller_input_F"))
        c_in, c_fb = float(spec.get("miller_input_F")), float(spec.get("miller_feedback_F"))
        gain = _optional(spec.get("miller_gain"))
        mu = _optional(spec.get("open_circuit_gain"))
    except (TypeError, ValueError, OverflowError):
        return error(name, "the claimed capacitance and each fact given must be numeric")
    try:
        given = limit_in(spec.get("miller_gain_limit"), "miller_gain_limit")
    except ValueError as e:
        return error(name, str(e))
    if not (math.isfinite(c_in) and c_in >= 0):
        return error(name, "miller_input_F must be zero or more, and finite")
    if not (math.isfinite(c_fb) and c_fb > 0):
        return error(name, "miller_feedback_F must be positive and finite")
    if gain is not None and not (math.isfinite(gain) and gain >= 0):
        return error(name, "miller_gain is the size of the gain: zero or more, and finite")
    if mu is not None and not (math.isfinite(mu) and mu > 0):
        return error(name, "open_circuit_gain must be positive and finite")
    if given is not None and gain is not None:
        return error(name, "miller_gain and miller_gain_limit were both sent: send the gain, or the limit it lies in")
    data: Dict[str, Any] = {"formula": "C_in = C_i + C_f * (1 + A)"}
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    if gain is not None:
        if mu is not None and gain > mu * (1 + rel_tol):
            return error(name, f"miller_gain and open_circuit_gain contradict each other: a stage's gain into a load "
                               f"never passes its open-circuit gain, {mu:,.6g}, and {gain:,.6g} does")
        actual = c_in + c_fb * (1.0 + gain)
        return band(name, actual, claimed, rel_tol * actual, "input_capacitance", dict(data, multiplied_by=1.0 + gain), unit="F")
    # The gain is missing, or known only as a limit. Its least value proves a floor and its greatest a ceiling. With
    # nothing sent the least is no gain at all; the open-circuit gain, when given, is a greatest.
    low, low_open, high, high_open = given or (None, False, None, False)
    if low is not None and low < 0:
        return error(name, "miller_gain_limit: the size of a gain is zero or more, and the low side given is below zero")
    if high is not None and high <= 0:
        return error(name, "miller_gain_limit: the high side given leaves no gain above zero")
    least, least_open = (low, low_open) if low is not None else (0.0, False)
    most, most_open, by_mu = high, high_open, False
    if mu is not None and (most is None or mu < most):
        most, most_open, by_mu = mu, False, True
    if most is not None and not least < most:
        return error(name, f"miller_gain_limit and open_circuit_gain contradict each other: the limit starts at "
                           f"{least:,.6g}, and a stage's gain into a load never passes its open-circuit gain, {most:,.6g}")
    floor = c_in + c_fb * (1.0 + least)
    if not math.isfinite(claimed):
        return mismatch(name, f"claimed capacitance {claimed:g}: a capacitance is finite", data)
    under = bound(name, claimed, floor, "min", "claimed capacitance", data, unit="F", tol=rel_tol * floor)
    if under.status == "MISMATCH":
        why = ("with no gain at all: false whatever the gain is" if low is None else
               f"at a gain of {least:,.6g}, the least the limit given for the gain allows: false whatever the gain is within it")
        return mismatch(name, f"claimed capacitance {claimed:,.6g} F is below {floor:,.6g} F, what the two capacitances "
                              f"come to {why}", under.data)
    if under.status != "CONFIRMED":
        return under
    limit: Dict[str, Any] = {"what": "input_capacitance", "unit": "F", "above" if least_open else "at_least": floor,
                             "holds_for": "every gain within the limit given" if given is not None else "every gain"}
    if low is None:
        limit["reached"] = "with no gain at all"
    room = f"The input capacitance is {'above' if least_open else 'at least'} {floor:,.6g} F"
    if most is not None:
        ceiling = c_in + c_fb * (1.0 + most)
        over = bound(name, claimed, ceiling, "max", "claimed capacitance", data, unit="F", tol=rel_tol * ceiling)
        if over.status == "MISMATCH":
            why = ("the open-circuit gain, which the gain into a load never passes: false whatever the gain is" if by_mu else
                   f"a gain of {most:,.6g}, the most the limit given for the gain allows: false whatever the gain is within it")
            return mismatch(name, f"claimed capacitance {claimed:,.6g} F is above {ceiling:,.6g} F, what it comes to at "
                                  f"{why}", over.data)
        if over.status != "CONFIRMED":
            return over
        limit["below" if most_open else "at_most"] = ceiling
        if by_mu:
            limit["holds_for"] += " up to the open-circuit gain"
        room += f" and {'below' if most_open else 'at most'} {ceiling:,.6g} F"
    reason = ("the gain was given as a limit, which fixes no value" if given is not None else
              "the gain multiplies this capacitance and no gain was given")
    return na(name, f"{reason}. Missing: miller_gain. {room}; claimed {claimed:,.6g} F is within that: neither confirmed "
                    f"nor refuted",
              dict(data, limit=limit, need="miller_gain", framing_question="What is the size of the stage's gain?",
                   example={"miller_input_F": 3e-12, "miller_feedback_F": 8e-12, "miller_gain": 14,
                            "claimed_miller_input_F": 123e-12}))


def verify_ohms_law(spec: Dict[str, Any]) -> VerifierResult:
    """V = I·R. Provide two of three; the verifier checks the third."""
    name = "electrical.ohms_law"
    V = spec.get("voltage_V")
    I = spec.get("current_A")
    R = spec.get("resistance_ohm")
    provided = sum(1 for x in (V, I, R) if x is not None)
    if provided < 3:
        return na(name, "ohms_law needs all three of (voltage_V, current_A, resistance_ohm)")
    try:
        Vf, If, Rf = float(V), float(I), float(R)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if Rf < 0 or If < 0 and Vf > 0:
        # Negative R/I flips sign convention but still computes; only error on R<0.
        if Rf < 0:
            return error(name, f"resistance must be non-negative, got {Rf}")
    actual_V = If * Rf
    diff = abs(actual_V - Vf)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    threshold = max(1e-6, rel_tol * abs(actual_V) if actual_V else 1e-6)
    data = {"voltage_V": Vf, "current_A": If, "resistance_ohm": Rf,
            "actual_V_from_IR": actual_V, "diff_V": diff,
            "formula": "V = I · R"}
    return band(name, actual_V, Vf, threshold, "V_from_IR", data, unit="V")


def verify_power(spec: Dict[str, Any]) -> VerifierResult:
    """P = V·I (or I²R or V²/R) matches claim."""
    name = "electrical.power"
    V = spec.get("voltage_V")
    I = spec.get("current_A")
    R = spec.get("resistance_ohm")
    claimed = spec.get("power_W_claim")
    if claimed is None:
        return na(name)
    # Need at least two of (V, I, R).
    forms = []
    if V is not None and I is not None:
        try:
            forms.append(("V·I", float(V) * float(I)))
        except (TypeError, ValueError):
            return error(name, "V/I must be numeric")
    if I is not None and R is not None:
        try:
            Rf = float(R)
            forms.append(("I²·R", float(I) ** 2 * Rf))
        except (TypeError, ValueError):
            return error(name, "I/R must be numeric")
    if V is not None and R is not None:
        try:
            Rf = float(R)
            if Rf == 0:
                return error(name, "cannot compute V²/R with R=0")
            forms.append(("V²/R", float(V) ** 2 / Rf))
        except (TypeError, ValueError):
            return error(name, "V/R must be numeric")
    if not forms:
        return na(name, "need at least two of (voltage_V, current_A, resistance_ohm)")
    try:
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, f"power_W_claim must be numeric, got {claimed!r}")
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    matches = [(label, p, abs(p - c)) for (label, p) in forms]
    data = {"forms": [{"label": label, "value": p, "diff": d} for (label, p, d) in matches],
            "claimed_W": c, "tolerance_relative": rel_tol,
            "formulas": "P = V·I = I²·R = V²/R"}
    results = [_band(name, p, c, "power_W", {"form": label}, rel_tol=rel_tol, unit="W") for (label, p, _) in matches]
    return merge_checks(name, results, data)


def verify_kirchhoff_voltage_loop(spec: Dict[str, Any]) -> VerifierResult:
    """Sum of signed voltages around a loop equals claim (typically 0)."""
    name = "electrical.kirchhoff_voltage_loop"
    voltages = spec.get("voltages_in_loop")
    claimed = spec.get("claimed_loop_sum_V")
    if voltages is None or claimed is None:
        return na(name)
    if not isinstance(voltages, (list, tuple)) or not voltages:
        return error(name, "voltages_in_loop must be a non-empty list")
    try:
        vs = [float(v) for v in voltages]
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "voltages must be numeric")
    actual = sum(vs)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-6)
    threshold = max(abs_tol, rel_tol * max(abs(actual), 1.0))
    diff = abs(actual - c)
    data = {"voltages_in_loop": vs, "actual_sum": actual, "claimed_sum": c,
            "diff": diff, "formula": "ΣV = 0 (KVL)"}
    return band(name, actual, c, threshold, "sum", data, unit="V")


def verify_rc_time_constant(spec: Dict[str, Any]) -> VerifierResult:
    """RC charging: v(t) = V·(1 - e^(-t/RC))."""
    name = "electrical.rc_time_constant"
    R = spec.get("resistance_ohm_rc")
    C = spec.get("capacitance_F")
    t = spec.get("elapsed_s")
    V = spec.get("supply_V")
    claimed = spec.get("claimed_capacitor_voltage_V")
    if R is None or C is None or t is None or V is None or claimed is None:
        return na(name)
    try:
        Rf, Cf, tf, Vf, cf = float(R), float(C), float(t), float(V), float(claimed)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if Rf <= 0 or Cf <= 0:
        return error(name, f"R and C must be positive, got R={Rf}, C={Cf}")
    if tf < 0:
        return error(name, f"elapsed time cannot be negative, got {tf}")
    tau = Rf * Cf
    actual = Vf * (1.0 - LS.inverse(-tf, k=tau, base=LS.E))
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-3)
    threshold = max(abs_tol, rel_tol * abs(actual))
    diff = abs(actual - cf)
    data = {"R": Rf, "C": Cf, "elapsed_s": tf, "supply_V": Vf,
            "tau": tau, "actual_v": actual, "claimed_v": cf,
            "diff": diff, "formula": "v(t) = V(1 − e^(−t/RC))",
            "shared_law": LS.law(k=tau, base=LS.E, inverse=True)}
    return band(name, actual, cf, threshold, "v", data, fmt="{:.4f}", unit="V")



def verify_reflection_coefficient(spec: Dict[str, Any]) -> VerifierResult:
    """The Smith chart's own mapping, literal: a load Z = R + jX against a real reference Z0 reflects
    Γ = (Z − Z0)/(Z + Z0) = (z − 1)/(z + 1) with z = Z/Z0; the inverse z = (1 + Γ)/(1 − Γ) is checked
    back; |Γ| ≤ 1 for a passive load (R ≥ 0), VSWR = (1+|Γ|)/(1−|Γ|), return loss = −20 log10|Γ|.
    One frequency, a lossless real Z0, no component model — the idealized chart (the handoff's
    fixture: Z0 = 50 Ω, Z = 50 + j50 Ω → Γ = 0.2 + 0.4j; a series −j50 Ω reaches the centre)."""
    name = "electrical.reflection_coefficient"
    claims = ("claimed_gamma_real", "claimed_gamma_imag", "claimed_gamma_mag", "claimed_vswr", "claimed_return_loss_db")
    if "z0_ohm" not in spec or "z_real_ohm" not in spec or not any(k in spec for k in claims):
        return na(name)
    try:
        R = float(spec["z_real_ohm"]); X = float(spec.get("z_imag_ohm", 0.0)); Z0 = float(spec["z0_ohm"])
    except (TypeError, ValueError):
        return error(name, "z_real_ohm, z_imag_ohm and z0_ohm must be numeric")
    if not all(math.isfinite(v) for v in (R, X, Z0)):
        return error(name, "impedances must be finite")
    if Z0 <= 0:
        return error(name, "the reference impedance Z0 must be a positive real number")
    if R < 0:
        return error(name, "a passive load has nonnegative resistance (R >= 0); an active load lies outside the unit disk")
    z = complex(R, X) / Z0
    if z == -1:
        return error(name, "z = -1 (Z = -Z0): the map has no finite image here")
    gamma = (z - 1) / (z + 1)
    back = (1 + gamma) / (1 - gamma) if gamma != 1 else None       # the inverse, checked
    mag = abs(gamma)
    vswr = (1 + mag) / (1 - mag) if mag < 1 else float("inf")
    rl = LS.level(mag, k=-20.0, base=10) if mag > 0 else float("inf")
    data = {"Z_ohm": [R, X], "Z0_ohm": Z0, "z_normalized": [z.real, z.imag],
            "gamma": [gamma.real, gamma.imag], "gamma_mag": mag, "vswr": vswr, "return_loss_db": rl,
            "shared_law": LS.law(k=-20.0, base=10),
            "inverse_z": [back.real, back.imag] if back is not None else None,
            "inverse_holds": (back is not None and abs(back - z) < 1e-9),
            "to_centre_series_reactance_ohm": -X if abs(R - Z0) < 1e-9 else None,
            "formula": "Γ = (z−1)/(z+1), z = Z/Z0; z = (1+Γ)/(1−Γ); VSWR = (1+|Γ|)/(1−|Γ|); RL = −20·log10|Γ|",
            "model": "single frequency, lossless real Z0, no component/tolerance model — the idealized Smith chart"}
    tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    bad = []
    results = []
    for key, val in (("claimed_gamma_real", gamma.real), ("claimed_gamma_imag", gamma.imag), ("claimed_gamma_mag", mag),
                     ("claimed_vswr", vswr), ("claimed_return_loss_db", rl)):
        if key in spec:
            try:
                cl = float(spec[key])
            except (TypeError, ValueError):
                return error(name, f"{key} must be numeric")
            if not math.isfinite(val):
                if not (isinstance(cl, float) and math.isinf(cl)):
                    bad.append(f"{key.replace('claimed_', '')} is unbounded (|Γ| = 1), claimed {cl:g}")
                continue
            results.append(band(name, val, cl, max(1e-4, tol * abs(val)), key.replace("claimed_", ""), None))
    if not data["inverse_holds"]:
        bad.append("the inverse map did not return the load (numerical failure)")
    merged = merge_checks(name, results, data)
    if bad:
        return mismatch(name, "; ".join(bad + ([merged.detail] if merged.status == "MISMATCH" else [])), merged.data)
    if merged.status == "CONFIRMED":
        return confirm(name, f"z = {z.real:.4g}{z.imag:+.4g}j → Γ = {gamma.real:.4g}{gamma.imag:+.4g}j (|Γ| = {mag:.4g}, "
                             f"VSWR {vswr:.4g}, RL {rl:.4g} dB); inverse returns z; " + merged.detail, merged.data)
    return merged


# -- THE SUPERHETERODYNE'S OWN ARITHMETIC (2026-12-02) ----------------------------------------------------------------
# A superheterodyne receiver moves every station to one fixed intermediate frequency (IF) by mixing it with a local
# oscillator set one IF away, and builds its sharp filters there once. The price is the IMAGE: a second frequency, two
# IFs from the wanted one on the oscillator's side, converts to the same IF, and nothing after the mixer can tell the two
# apart, so it is filtered out in front or not at all. These five checks are that receiver's arithmetic: where the
# oscillator sits, where the image falls, how much of a band has its image inside the band, how far the tuning capacitor
# must swing, and the Q a filter needs for a bandwidth. Each claim is judged by band() at the check's default window or,
# when the claim's own literal is sent (`claimed_literal`, `hedged`), at the window that literal earns (base.window_for).

def _radio_band(name: str, spec: Dict[str, Any], actual: float, claimed: float, default_tol: float, what: str,
                data: Dict[str, Any], unit: str = "") -> VerifierResult:
    tol, info = window_for(spec, "claimed_literal", default_tol, 1.0, actual, claimed=claimed)
    return band(name, actual, claimed, tol, what, dict(data, **info), fmt="{:.6g}", unit=unit)


def _radio_tol(spec: Dict[str, Any], actual: float, claimed: float, floor: float) -> float:
    return max(floor, clamp_tol(spec, "tolerance_relative", 1e-3) * max(abs(actual), abs(claimed)))


def _positive(*vals: float) -> bool:
    return all(math.isfinite(v) and v > 0 for v in vals)


def _is(claimed: float, value: float) -> bool:
    """Is the claim this other quantity? Used only to SAY what a refused claim is; it never passes one."""
    return math.isfinite(claimed) and math.isfinite(value) and abs(claimed - value) <= max(1e-9, 1e-3 * abs(value))


def _injection(spec: Dict[str, Any]) -> float:
    """+1 with the local oscillator ABOVE the signal ("high", the broadcast receiver's convention and the default),
    -1 with it below ("low")."""
    raw = spec.get("injection", "high")
    side = str(raw).strip().lower()
    if side not in ("high", "low"):
        raise ValueError(f"injection is 'high' (the oscillator above the signal) or 'low' (below it), not {raw!r}")
    return 1.0 if side == "high" else -1.0


def verify_local_oscillator(spec: Dict[str, Any]) -> VerifierResult:
    """Where a superheterodyne's local oscillator sits: one intermediate frequency from the signal, f_LO = f_signal +
    f_IF with the oscillator above (a 660 kHz station through a 455 kHz IF: 1115 kHz) or f_signal - f_IF below. It is
    not the image, which is two away."""
    name = "electrical.local_oscillator"
    fs, fi, claimed = spec.get("signal_hz"), spec.get("intermediate_hz"), spec.get("claimed_oscillator_hz")
    if fs is None or fi is None or claimed is None:
        return na(name)
    try:
        fs, fi, c = float(fs), float(fi), float(claimed)
    except (TypeError, ValueError):
        return error(name, "signal_hz, intermediate_hz, claimed_oscillator_hz must be numeric")
    try:
        sign = _injection(spec)
    except ValueError as e:
        return error(name, str(e))
    if not _positive(fs, fi):
        return error(name, "signal_hz and intermediate_hz must be > 0")
    if sign < 0 and fs <= fi:
        return error(name, "with the oscillator below the signal, signal_hz must be above intermediate_hz")
    lo, image, other = fs + sign * fi, fs + 2.0 * sign * fi, fs - sign * fi
    r = _radio_band(name, spec, lo, c, _radio_tol(spec, lo, c, 1e-9), "oscillator_hz",
                    {"oscillator_hz": lo, "image_hz": image if image > 0 else None,
                     "injection": "high" if sign > 0 else "low", "claimed": c,
                     "formula": "f_LO = f_signal + f_IF (oscillator above) or f_signal - f_IF (below)"}, unit="Hz")
    if r.status == "MISMATCH" and _is(c, image):
        return mismatch(name, f"{r.detail} - {c:.6g} is the IMAGE, two intermediate frequencies from the signal; the "
                              f"oscillator is one away, at {lo:.6g}", r.data)
    if r.status == "MISMATCH" and other > 0 and _is(c, other):
        return mismatch(name, f"{r.detail} - {c:.6g} is the oscillator on the other side of the signal; with injection "
                              f"{'high' if sign > 0 else 'low'} it is {lo:.6g}", r.data)
    return r


def verify_image_frequency(spec: Dict[str, Any]) -> VerifierResult:
    """The frequency a superheterodyne cannot tell from the wanted one: two intermediate frequencies away on the
    oscillator's side, f_image = f_signal + 2 f_IF with the oscillator above (660 kHz through 455 kHz: 1570 kHz) or
    f_signal - 2 f_IF below. Both convert to the same IF, so the IF filter passes both; the image is rejected ahead of
    the mixer or not at all."""
    name = "electrical.image_frequency"
    fs, fi, claimed = spec.get("signal_hz"), spec.get("intermediate_hz"), spec.get("claimed_image_hz")
    if fs is None or fi is None or claimed is None:
        return na(name)
    try:
        fs, fi, c = float(fs), float(fi), float(claimed)
    except (TypeError, ValueError):
        return error(name, "signal_hz, intermediate_hz, claimed_image_hz must be numeric")
    try:
        sign = _injection(spec)
    except ValueError as e:
        return error(name, str(e))
    if not _positive(fs, fi):
        return error(name, "signal_hz and intermediate_hz must be > 0")
    if sign < 0 and fs <= 2.0 * fi:
        return error(name, "with the oscillator below the signal the image is signal_hz - 2 * intermediate_hz, "
                           "which is not above zero here")
    lo, image, other = fs + sign * fi, fs + 2.0 * sign * fi, fs - 2.0 * sign * fi
    r = _radio_band(name, spec, image, c, _radio_tol(spec, image, c, 1e-9), "image_hz",
                    {"image_hz": image, "oscillator_hz": lo, "injection": "high" if sign > 0 else "low", "claimed": c,
                     "formula": "f_image = f_signal + 2 f_IF (oscillator above) or f_signal - 2 f_IF (below)"},
                    unit="Hz")
    if r.status == "MISMATCH" and _is(c, lo):
        return mismatch(name, f"{r.detail} - {c:.6g} is the local OSCILLATOR, one intermediate frequency from the "
                              f"signal; the image is two away, at {image:.6g}", r.data)
    if r.status == "MISMATCH" and other > 0 and _is(c, other):
        return mismatch(name, f"{r.detail} - {c:.6g} is the image on the other side of the signal; with injection "
                              f"{'high' if sign > 0 else 'low'} it is {image:.6g}", r.data)
    return r


def verify_image_share_in_band(spec: Dict[str, Any]) -> VerifierResult:
    """How much of a band has its image INSIDE the band, where another station can sit on it: the image is 2 f_IF from
    the signal, so of a band from f_low to f_high the share max(0, 1 - 2 f_IF / (f_high - f_low)), a fraction, and the
    same whether the oscillator runs above or below. Over 540-1600 kHz a 455 kHz IF leaves 14.2% of the dial exposed and
    a 262 kHz IF 50.6%: a lower IF is easier to amplify and filter, and pays in images."""
    name = "electrical.image_share_in_band"
    lo, hi, fi, claimed = (spec.get("band_low_hz"), spec.get("band_high_hz"), spec.get("intermediate_hz"),
                           spec.get("claimed_image_share"))
    if lo is None or hi is None or fi is None or claimed is None:
        return na(name)
    try:
        lo, hi, fi, c = float(lo), float(hi), float(fi), float(claimed)
    except (TypeError, ValueError):
        return error(name, "band_low_hz, band_high_hz, intermediate_hz, claimed_image_share must be numeric")
    if not _positive(lo, hi, fi) or hi <= lo:
        return error(name, "band_high_hz must be above band_low_hz, and both and intermediate_hz must be > 0")
    if math.isfinite(c) and abs(c) > 1:
        return error(name, f"claimed_image_share is a fraction (0.14 for 14%), not {c:g}")
    span = hi - lo
    share, one_if = max(0.0, 1.0 - 2.0 * fi / span), max(0.0, 1.0 - fi / span)
    r = _radio_band(name, spec, share, c, _radio_tol(spec, share, c, 1e-9), "image_share",
                    {"image_share": share, "image_offset_hz": 2.0 * fi, "band_span_hz": span, "claimed": c,
                     "formula": "max(0, 1 - 2 f_IF / (f_high - f_low))"})
    if r.status == "MISMATCH" and one_if != share and _is(c, one_if):
        return mismatch(name, f"{r.detail} - {c:.4g} counts ONE intermediate frequency; the image is two from the "
                              f"signal, and the share is {share:.4g}", r.data)
    return r


def verify_tuning_capacitance_ratio(spec: Dict[str, Any]) -> VerifierResult:
    """How far a tuning capacitor must swing to cover a range with a fixed coil: f = 1 / (2 pi sqrt(L C)), so
    C_max / C_min = (f_high / f_low)^2. 540-1600 kHz needs 8.78 to 1, though the frequencies are only 2.96 to 1; a
    superheterodyne's oscillator, tuning one IF higher, needs less (4.27 to 1 at 455 kHz), which is why the two tuned
    circuits cannot share one plain capacitor."""
    name = "electrical.tuning_capacitance_ratio"
    lo, hi, claimed = spec.get("tune_low_hz"), spec.get("tune_high_hz"), spec.get("claimed_capacitance_ratio")
    if lo is None or hi is None or claimed is None:
        return na(name)
    try:
        lo, hi, c = float(lo), float(hi), float(claimed)
    except (TypeError, ValueError):
        return error(name, "tune_low_hz, tune_high_hz, claimed_capacitance_ratio must be numeric")
    if not _positive(lo, hi) or hi <= lo:
        return error(name, "tune_high_hz must be above tune_low_hz, and both must be > 0")
    freq = hi / lo
    ratio = freq * freq
    r = _radio_band(name, spec, ratio, c, _radio_tol(spec, ratio, c, 1e-9), "capacitance_ratio",
                    {"capacitance_ratio": ratio, "frequency_ratio": freq, "claimed": c,
                     "formula": "C_max / C_min = (f_high / f_low)^2, from f = 1 / (2 pi sqrt(L C))"})
    if r.status == "MISMATCH" and _is(c, freq):
        return mismatch(name, f"{r.detail} - {c:.4g} is the FREQUENCY ratio f_high / f_low; capacitance goes as its "
                              f"square, {ratio:.4g}", r.data)
    return r


def verify_loaded_q(spec: Dict[str, Any]) -> VerifierResult:
    """The Q a tuned circuit needs to pass a bandwidth: Q = f_0 / bandwidth (the -3 dB width). A 10 kHz channel takes a
    Q of 45.5 at 455 kHz, and 54 to 160 if it were filtered at the station's own frequency across 540-1600 kHz: one
    fixed intermediate frequency is one filter, built once."""
    name = "electrical.loaded_q"
    f0, bw, claimed = spec.get("center_hz"), spec.get("bandwidth_hz"), spec.get("claimed_q")
    if f0 is None or bw is None or claimed is None:
        return na(name)
    try:
        f0, bw, c = float(f0), float(bw), float(claimed)
    except (TypeError, ValueError):
        return error(name, "center_hz, bandwidth_hz, claimed_q must be numeric")
    if not _positive(f0, bw):
        return error(name, "center_hz and bandwidth_hz must be > 0")
    q = f0 / bw
    r = _radio_band(name, spec, q, c, _radio_tol(spec, q, c, 1e-9), "q",
                    {"q": q, "fractional_bandwidth": bw / f0, "claimed": c, "formula": "Q = f_0 / bandwidth"})
    if r.status == "MISMATCH" and q != bw / f0 and _is(c, bw / f0):
        return mismatch(name, f"{r.detail} - {c:.4g} is the bandwidth over the centre frequency; Q is the inverse, "
                              f"{q:.4g}", r.data)
    return r

_RULES = [
    (lambda ev: "claimed_loaded_gain" in ev, verify_loaded_gain),
    (lambda ev: all(k in ev for k in ("miller_input_F", "miller_feedback_F", "claimed_miller_input_F")), verify_miller_input_capacitance),
    (lambda ev: (all(ev.get(k) is not None for k in ("voltage_V", "current_A", "resistance_ohm"))), verify_ohms_law),
    (lambda ev: ("power_W_claim" in ev), verify_power),
    (lambda ev: ("voltages_in_loop" in ev and "claimed_loop_sum_V" in ev), verify_kirchhoff_voltage_loop),
    (lambda ev: (all(k in ev for k in ("resistance_ohm_rc", "capacitance_F", "elapsed_s",
                             "supply_V", "claimed_capacitor_voltage_V"))), verify_rc_time_constant),
    (lambda ev: "z0_ohm" in ev and "z_real_ohm" in ev and any(k in ev for k in ("claimed_gamma_real", "claimed_gamma_imag", "claimed_gamma_mag", "claimed_vswr", "claimed_return_loss_db")), verify_reflection_coefficient),
    (lambda ev: all(k in ev for k in ("signal_hz", "intermediate_hz", "claimed_oscillator_hz")), verify_local_oscillator),
    (lambda ev: all(k in ev for k in ("signal_hz", "intermediate_hz", "claimed_image_hz")), verify_image_frequency),
    (lambda ev: all(k in ev for k in ("band_low_hz", "band_high_hz", "intermediate_hz", "claimed_image_share")), verify_image_share_in_band),
    (lambda ev: all(k in ev for k in ("tune_low_hz", "tune_high_hz", "claimed_capacitance_ratio")), verify_tuning_capacitance_ratio),
    (lambda ev: all(k in ev for k in ("center_hz", "bandwidth_hz", "claimed_q")), verify_loaded_q),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'ELEC_VERIFY', _RULES, domain='electrical', none_reason='no ELEC_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "amp", "amps", "amperage", "volt", "volts", "voltage", "watt", "watts", "wattage", "circuit", "breaker",
    "wiring", "outlet", "ohm", "ohms", "resistor", "capacitor", "horsepower", "kilowatt",
)
