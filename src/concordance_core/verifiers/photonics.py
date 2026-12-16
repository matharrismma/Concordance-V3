"""Photonics verifier — light engineered as a signal and computing medium.

Guided, resonant, active, and nonlinear light: the physics of integrated and optical
interconnect, distinct from classical ray/wave optics (which lives in `optics`). Every
check is a closed-form, public-domain relation, verified deterministically: given the
inputs, compute the quantity and compare it to the claim.

These calculations instantiate forms the Atlas already carries across many fields — a
waveguide is a `wave`, a resonator is `periodic`, gain/absorption is `decay`, fiber loss
is `logarithmic`, an electro-optic modulator is `linear_flux`, harmonic generation is a
`power_law` — which is why photonics is a connective domain, a bridge between optics,
electrical, quantum, and materials.

Checks:
  * photonics.waveguide_v_number  — V = 2*pi*a*NA/lambda ; single-mode iff V <= 2.405
  * photonics.ring_resonator_fsr  — FSR = c / (n_g * L)
  * photonics.fiber_loss          — P_out(dBm) = P_in(dBm) - alpha * L
  * photonics.electro_optic_vpi   — V_pi = lambda * d / (n^3 * r * L)
  * photonics.second_harmonic     — P_2w is proportional to P_w^2
  * photonics.laser_slope         — P_out = eta * (I - I_th)   (0 below threshold)
  * photonics.grating_angle       — d * sin(theta) = m * lambda
  * photonics.beer_lambert        — I(z) = I0 * exp(-alpha * z)
  * photonics.propagation_delay   — t = n_g * L / c
  * photonics.latency_reduction   — 1 - n_g/n_ref (the delay cut; n_ref/n_g - 1 is the speed gain)
  * photonics.thermal_delay_drift — dt = TCD * L * dT
  * photonics.antiresonance       — lambda_m = 2 t sqrt(n^2 - 1) / m   (hollow-core membrane resonances)
  * photonics.otdr_distance       — z = c * t / (2 n_g)
  * photonics.otdr_resolution     — dz = c * tau / (2 n_g)
  * photonics.otdr_range          — L = c / (2 n_g f_rep)
  * photonics.otdr_bidirectional_loss — loss = (A->B + B->A) / 2
  * photonics.otdr_reflectance    — R = BC_1ns + 10 log10(tau/1ns) + 10 log10(10^(H/5) - 1)

PHOT_VERIFY shape (any subset; each check fires when its keys are present):
    {
      "core_radius_m": 4e-6, "numerical_aperture": 0.14, "wavelength_m": 1.31e-6,
      "claimed_v_number": 2.68,

      "group_index": 4.2, "ring_length_m": 6.28e-5, "claimed_fsr_hz": 1.136e12,

      "input_power_dbm": 3.0, "attenuation_db_per_km": 0.2, "length_km": 40.0,
      "claimed_output_dbm": -5.0,

      "wavelength_m": 1.55e-6, "gap_m": 1e-5, "index": 2.2,
      "eo_coefficient_m_per_v": 3.1e-11, "length_m": 0.02, "claimed_vpi_v": 2.35,

      "reference_fundamental_w": 1.0, "reference_shg_w": 0.01,
      "test_fundamental_w": 2.0, "claimed_shg_w": 0.04,

      "threshold_current_a": 0.015, "slope_efficiency_w_per_a": 0.9,
      "drive_current_a": 0.05, "claimed_output_w": 0.0315,

      "grating_period_m": 3.0e-6, "order": 1, "claimed_angle_deg": 31.1,   # at 1.55e-6 m

      "input_intensity": 1.0, "coefficient_per_m": 200.0, "path_length_m": 0.001,
      "claimed_output_intensity": 0.8187,

      "group_index": 1.003, "length_km": 10.0, "claimed_delay_s": 3.3456e-5,
      "reference_group_index": 1.468, "claimed_latency_reduction": 0.3168,
      "thermal_delay_coefficient_ps_per_km_c": 40, "temperature_change_c": 20, "claimed_delay_drift_ps": 8000,
      "membrane_thickness_m": 5e-7, "membrane_index": 1.444, "resonance_order": 1,
      "claimed_resonance_wavelength_m": 1.0417e-6,
      "otdr_round_trip_s": 4.8967e-5, "claimed_distance_m": 5000,
      "otdr_pulse_width_s": 1e-8, "claimed_resolution_m": 1.0211,
      "otdr_repetition_hz": 4000, "claimed_range_m": 25527,
      "otdr_loss_a_to_b_db": -0.25, "otdr_loss_b_to_a_db": 0.35, "claimed_event_loss_db": 0.05,
      "otdr_backscatter_db_1ns": -81.7, "otdr_peak_height_db": 13.3546, "claimed_reflectance_db": -45.0,
    }
"""
from __future__ import annotations
import math
from typing import Any, Dict, List

from .base import VerifierResult, na, error, mismatch, clamp_tol, band, window_for
from .base import outside_range  # a formula's verdict only inside its range
from ._integer import _exact_integer  # THE RULE (verifiers/_integer.py)
from .base import dispatch  # declarative run() driver
from . import alpha_scale as _ascale  # alpha-anchored Compton scale
from . import planck_scale as _planck  # h-anchored photon energy E = h nu
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference), and back

_C = 299792458.0  # speed of light in vacuum, m/s


def _band(name: str, a: float, b: float, what: str, data: Dict[str, Any], rel: float = 1e-2,
          abs_: float = 1e-12, unit: str = ""):
    """The band every true claim must lie in: ±max(abs_, rel·max(|actual|, |claimed|)) around the recomputed value."""
    return band(name, a, b, max(abs_, rel * max(abs(a), abs(b))), what, data, fmt="{:.4g}", unit=unit)


def _nums(*vals):
    return [float(v) for v in vals]


def verify_waveguide_v_number(spec: Dict[str, Any]) -> VerifierResult:
    name = "photonics.waveguide_v_number"
    a, NA, lam, claimed = (spec.get("core_radius_m"), spec.get("numerical_aperture"),
                           spec.get("wavelength_m"), spec.get("claimed_v_number"))
    if a is None or NA is None or lam is None or claimed is None:
        return na(name)
    try:
        a, NA, lam, c = _nums(a, NA, lam, claimed)
    except (TypeError, ValueError):
        return error(name, "core_radius_m, numerical_aperture, wavelength_m, claimed_v_number must be numeric")
    if lam <= 0:
        return error(name, "wavelength must be > 0")
    V = 2 * math.pi * a * NA / lam
    sm = V <= 2.405
    return _band(name, V, c, "v_number", {"V": V, "single_mode": sm, "claimed": c, "formula": "V = 2*pi*a*NA/lambda"},
                 clamp_tol(spec, "tolerance", 1e-2))


def verify_ring_resonator_fsr(spec: Dict[str, Any]) -> VerifierResult:
    name = "photonics.ring_resonator_fsr"
    ng, L, claimed = spec.get("group_index"), spec.get("ring_length_m"), spec.get("claimed_fsr_hz")
    if ng is None or L is None or claimed is None:
        return na(name)
    try:
        ng, L, c = _nums(ng, L, claimed)
    except (TypeError, ValueError):
        return error(name, "group_index, ring_length_m, claimed_fsr_hz must be numeric")
    if ng <= 0 or L <= 0:
        return error(name, "group_index and ring_length_m must be > 0")
    fsr = _C / (ng * L)
    return _band(name, fsr, c, "fsr_hz", {"fsr_hz": fsr, "claimed": c, "formula": "FSR = c/(n_g*L)"},
                 clamp_tol(spec, "tolerance", 1e-2), unit="Hz")


def verify_fiber_loss(spec: Dict[str, Any]) -> VerifierResult:
    name = "photonics.fiber_loss"
    pin, alpha, Lkm, claimed = (spec.get("input_power_dbm"), spec.get("attenuation_db_per_km"),
                                spec.get("length_km"), spec.get("claimed_output_dbm"))
    if pin is None or alpha is None or Lkm is None or claimed is None:
        return na(name)
    try:
        pin, alpha, Lkm, c = _nums(pin, alpha, Lkm, claimed)
    except (TypeError, ValueError):
        return error(name, "input_power_dbm, attenuation_db_per_km, length_km, claimed_output_dbm must be numeric")
    out = pin - alpha * Lkm
    # dBm is logarithmic: an ABSOLUTE dB window (as acoustics.decibel_ratio uses), never a
    # window relative to the dBm figure, which widened with distance from 0 dBm.
    return band(name, out, c, clamp_tol(spec, "tolerance_db", 0.1), "output_dbm",
                {"output_dbm": out, "claimed": c, "formula": "P_out = P_in - alpha*L"}, fmt="{:.4g}", unit="dBm")


def verify_electro_optic_vpi(spec: Dict[str, Any]) -> VerifierResult:
    name = "photonics.electro_optic_vpi"
    lam, d, n, r, L, claimed = (spec.get("wavelength_m"), spec.get("gap_m"), spec.get("index"),
                                spec.get("eo_coefficient_m_per_v"), spec.get("length_m"), spec.get("claimed_vpi_v"))
    if lam is None or d is None or n is None or r is None or L is None or claimed is None:
        return na(name)
    try:
        lam, d, n, r, L, c = _nums(lam, d, n, r, L, claimed)
    except (TypeError, ValueError):
        return error(name, "wavelength_m, gap_m, index, eo_coefficient_m_per_v, length_m, claimed_vpi_v must be numeric")
    if n <= 0 or r == 0 or L <= 0:
        return error(name, "index and length must be > 0, eo_coefficient nonzero")
    vpi = lam * d / (n ** 3 * r * L)
    return _band(name, vpi, c, "vpi_v", {"vpi_v": vpi, "claimed": c, "formula": "V_pi = lambda*d/(n^3*r*L)"},
                 clamp_tol(spec, "tolerance", 1e-2), unit="V")


def verify_second_harmonic(spec: Dict[str, Any]) -> VerifierResult:
    name = "photonics.second_harmonic"
    p_ref, shg_ref, p_test, claimed = (spec.get("reference_fundamental_w"), spec.get("reference_shg_w"),
                                       spec.get("test_fundamental_w"), spec.get("claimed_shg_w"))
    if p_ref is None or shg_ref is None or p_test is None or claimed is None:
        return na(name)
    try:
        p_ref, shg_ref, p_test, c = _nums(p_ref, shg_ref, p_test, claimed)
    except (TypeError, ValueError):
        return error(name, "reference_fundamental_w, reference_shg_w, test_fundamental_w, claimed_shg_w must be numeric")
    if p_ref <= 0:
        return error(name, "reference_fundamental_w must be > 0")
    pred = shg_ref * (p_test / p_ref) ** 2  # P_2w proportional to P_w^2
    # THE FORMULA'S RANGE (verifiers.base.outside_range): P² holds while a small part of the fundamental is converted
    if shg_ref >= p_ref or 0 < p_test <= pred:
        into, out = (p_ref, shg_ref) if shg_ref >= p_ref else (p_test, pred)
        return outside_range(name, f"it would take {out:,.6g} W of second harmonic out of {into:,.6g} W in, and no more "
                                   f"power comes out than goes in: the scaling holds only while a small part of the "
                                   f"fundamental is converted", {"shg_w": pred, "claimed": c}, formula="P_2w ~ P_w^2")
    return _band(name, pred, c, "shg_w", {"shg_w": pred, "claimed": c, "formula": "P_2w ~ P_w^2"},
                 clamp_tol(spec, "tolerance", 1e-2), unit="W")


def verify_laser_slope(spec: Dict[str, Any]) -> VerifierResult:
    name = "photonics.laser_slope"
    Ith, eta, I, claimed = (spec.get("threshold_current_a"), spec.get("slope_efficiency_w_per_a"),
                            spec.get("drive_current_a"), spec.get("claimed_output_w"))
    if Ith is None or eta is None or I is None or claimed is None:
        return na(name)
    try:
        Ith, eta, I, c = _nums(Ith, eta, I, claimed)
    except (TypeError, ValueError):
        return error(name, "threshold_current_a, slope_efficiency_w_per_a, drive_current_a, claimed_output_w must be numeric")
    P = max(0.0, eta * (I - Ith))  # linear above threshold, dark below
    return _band(name, P, c, "output_w", {"output_w": P, "claimed": c, "formula": "P_out = eta*(I - I_th)"},
                 clamp_tol(spec, "tolerance", 1e-2), abs_=1e-6, unit="W")


def verify_grating_angle(spec: Dict[str, Any]) -> VerifierResult:
    name = "photonics.grating_angle"
    d, m, lam, claimed = (spec.get("grating_period_m"), spec.get("order"),
                          spec.get("wavelength_m"), spec.get("claimed_angle_deg"))
    if d is None or m is None or lam is None or claimed is None:
        return na(name)
    try:
        d, m, lam, c = _nums(d, m, lam, claimed)
    except (TypeError, ValueError):
        return error(name, "grating_period_m, order, wavelength_m, claimed_angle_deg must be numeric")
    if d <= 0:
        return error(name, "grating_period_m must be > 0")
    s = m * lam / d
    if abs(s) > 1:                      # THE FORMULA'S RANGE (verifiers.base.outside_range)
        return outside_range(name, f"|m·λ/d| is {abs(s):,.6g}, more than 1, so this order is evanescent: no angle has a "
                                   f"sine above 1", {"grating_period_m": d, "order": m, "wavelength_m": lam,
                                                     "claimed": c}, formula="d sin θ = m λ")
    theta = math.degrees(math.asin(s))
    return _band(name, theta, c, "angle_deg", {"angle_deg": theta, "claimed": c, "formula": "d*sin(theta) = m*lambda"},
                 clamp_tol(spec, "tolerance", 1e-2), abs_=1e-3, unit="deg")


def verify_beer_lambert(spec: Dict[str, Any]) -> VerifierResult:
    name = "photonics.beer_lambert"
    # path_length_m is the length (metres); the legacy key length_m2 (chosen to avoid colliding
    # with electro_optic_vpi's length_m) is still honoured but reads as an area — prefer the new one.
    z = spec.get("path_length_m", spec.get("length_m2"))
    I0, alpha, claimed = (spec.get("input_intensity"), spec.get("coefficient_per_m"),
                          spec.get("claimed_output_intensity"))
    if I0 is None or alpha is None or z is None or claimed is None:
        return na(name)
    try:
        I0, alpha, z, c = _nums(I0, alpha, z, claimed)
    except (TypeError, ValueError):
        return error(name, "input_intensity, coefficient_per_m, path_length_m, claimed_output_intensity must be numeric")
    I = LS.inverse(-alpha * z, I0, base=LS.E)  # absorption (alpha>0) or gain (alpha<0)
    return _band(name, I, c, "output_intensity", {"output_intensity": I, "claimed": c, "formula": "I(z) = I0*exp(-alpha*z)",
                                              "shared_law": LS.law(k=1.0, base=LS.E, reference=I0, inverse=True)},
                 clamp_tol(spec, "tolerance", 1e-2))


_RULES = [
    (lambda pv: "core_radius_m" in pv and "claimed_v_number" in pv, verify_waveguide_v_number),
    (lambda pv: "group_index" in pv and "claimed_fsr_hz" in pv, verify_ring_resonator_fsr),
    (lambda pv: "input_power_dbm" in pv and "claimed_output_dbm" in pv, verify_fiber_loss),
    (lambda pv: "eo_coefficient_m_per_v" in pv and "claimed_vpi_v" in pv, verify_electro_optic_vpi),
    (lambda pv: "reference_shg_w" in pv and "claimed_shg_w" in pv, verify_second_harmonic),
    (lambda pv: "slope_efficiency_w_per_a" in pv and "claimed_output_w" in pv, verify_laser_slope),
    (lambda pv: "grating_period_m" in pv and "claimed_angle_deg" in pv, verify_grating_angle),
    (lambda pv: "coefficient_per_m" in pv and "claimed_output_intensity" in pv, verify_beer_lambert),
]


def verify_compton(spec: Dict[str, Any]) -> VerifierResult:
    """The Compton wavelength and scattering shift — photon-electron interaction THROUGH alpha:
    lambda_C = h/(m_e c) = 2 pi alpha a_0, and the shift d_lambda = lambda_C (1 - cos theta)."""
    name = "photonics.compton"
    if "claimed_compton_wavelength_m" in spec:
        return _ascale.compare(name, _ascale.compton_wavelength_m(),
                               spec["claimed_compton_wavelength_m"], 1e-3,
                               {"formula": "lambda_C = h/(m_e c) = 2 pi alpha a_0"})
    if "compton_angle_deg" in spec and "claimed_compton_shift_m" in spec:
        try:
            th = math.radians(float(spec["compton_angle_deg"]))
        except (TypeError, ValueError):
            return error(name, "compton_angle_deg must be numeric")
        shift = _ascale.compton_wavelength_m() * (1.0 - math.cos(th))
        if shift == 0.0:  # theta = 0: no scattering, no shift — compare() cannot take a zero actual
            try:
                cl = float(spec["claimed_compton_shift_m"])
            except (TypeError, ValueError):
                return error(name, "claimed_compton_shift_m must be numeric")
            dat = {"formula": "d_lambda = lambda_C (1 - cos theta)", "angle_deg": spec["compton_angle_deg"],
                   "actual": 0.0, "claimed": cl}
            return band(name, 0.0, cl, 1e-15, "compton_shift_m", dat, fmt="{:.4g}", unit="m")
        return _ascale.compare(name, shift, spec["claimed_compton_shift_m"], 1e-3,
                               {"formula": "d_lambda = lambda_C (1 - cos theta)",
                                "angle_deg": spec["compton_angle_deg"]})
    return na(name)


def verify_photon_energy(spec: Dict[str, Any]) -> VerifierResult:
    """Photon energy E = h nu = h c / lambda — photonics THROUGH the Planck constant (~2.48 eV at
    500 nm)."""
    name = "photonics.photon_energy"
    if "photon_frequency_hz" in spec and "claimed_photon_energy_ev" in spec:
        try:
            nu = float(spec["photon_frequency_hz"])
        except (TypeError, ValueError):
            return error(name, "photon_frequency_hz must be numeric")
        if nu <= 0:
            return error(name, "frequency must be positive")
        return _planck.compare(name, _planck.photon_energy_eV_from_freq(nu),
                               spec["claimed_photon_energy_ev"], 1e-3, {"formula": "E = h nu"})
    if "photon_wavelength_m" in spec and "claimed_photon_energy_ev" in spec:
        try:
            lam = float(spec["photon_wavelength_m"])
        except (TypeError, ValueError):
            return error(name, "photon_wavelength_m must be numeric")
        if lam <= 0:
            return error(name, "wavelength must be positive")
        return _planck.compare(name, _planck.photon_energy_eV_from_wavelength(lam),
                               spec["claimed_photon_energy_ev"], 1e-3, {"formula": "E = h c / lambda"})
    return na(name)


_RULES = _RULES + [
    (lambda pv: ("claimed_compton_wavelength_m" in pv
                 or ("compton_angle_deg" in pv and "claimed_compton_shift_m" in pv)), verify_compton),
    (lambda pv: (("photon_frequency_hz" in pv or "photon_wavelength_m" in pv)
                 and "claimed_photon_energy_ev" in pv), verify_photon_energy),
]


# ── FIBER TIMING, THE HOLLOW CORE, AND THE OTDR (2026-11-30, Matt: "Build them. The same with the OTDR") ───────────
# A hollow-core fiber carries light in air (group index ~1.003 against ~1.468 in silica), so total internal
# reflection cannot hold it: optics.critical_angle reads an air core BROKEN ("no TIR"). Thin glass membranes hold it
# instead, each run OFF its resonance (the ARROW picture). The first four checks are that fiber's arithmetic: the time
# light takes, how much less it takes, how much that time moves with temperature, and where a membrane stops being a
# mirror. The last five read an OTDR trace: where an event is, how close two can be told apart, how far one pulse
# reaches before the next, what a joint loses when read from both ends, and what a reflection's peak height means.
# Each claim is judged by band() at the check's default window or, when the claim's own literal is sent
# (`claimed_literal`, `hedged`), at the window that literal earns (THE ONE RULE, base.window_for).

def _stated_band(name: str, spec: Dict[str, Any], actual: float, claimed: float, default_tol: float, what: str,
                 data: Dict[str, Any], unit: str = "") -> VerifierResult:
    tol, info = window_for(spec, "claimed_literal", default_tol, 1.0, actual, claimed=claimed)
    return band(name, actual, claimed, tol, what, dict(data, **info), fmt="{:.6g}", unit=unit)


def _rel(spec: Dict[str, Any], actual: float, claimed: float, default: float, floor: float) -> float:
    return max(floor, clamp_tol(spec, "tolerance", default) * max(abs(actual), abs(claimed)))


def _finite_positive(*vals: float) -> bool:
    return all(math.isfinite(v) and v > 0 for v in vals)


def verify_propagation_delay(spec: Dict[str, Any]) -> VerifierResult:
    """Time of flight: t = n_g * L / c. A pulse travels at the GROUP velocity c/n_g, so the group index (1.468 in
    silica single-mode fiber at 1550 nm, ~1.003 in hollow core) sets the delay: 4.90 against 3.35 us per km."""
    name = "photonics.propagation_delay"
    ng, Lkm, claimed = spec.get("group_index"), spec.get("length_km"), spec.get("claimed_delay_s")
    if ng is None or Lkm is None or claimed is None:
        return na(name)
    try:
        ng, Lkm, c = _nums(ng, Lkm, claimed)
    except (TypeError, ValueError):
        return error(name, "group_index, length_km, claimed_delay_s must be numeric")
    if not _finite_positive(ng) or not (math.isfinite(Lkm) and Lkm >= 0):
        return error(name, "group_index must be > 0 and length_km >= 0")
    t = ng * Lkm * 1e3 / _C
    return _stated_band(name, spec, t, c, _rel(spec, t, c, 1e-3, 1e-15), "delay_s",
                        {"delay_s": t, "delay_us_per_km": ng / _C * 1e9, "claimed": c, "formula": "t = n_g*L/c"},
                        unit="s")


def verify_latency_reduction(spec: Dict[str, Any]) -> VerifierResult:
    """How much LESS time light takes in a fiber of group index n_g than in one of n_ref over the same length:
    1 - n_g/n_ref, a fraction. It is not the speed gain n_ref/n_g - 1. Hollow core against silica (1.003 against
    1.468) cuts the delay 31.7% and raises the speed 46.4%: one fact, two percentages, and a claim that names the
    speed gain as the latency cut is refused with that said."""
    name = "photonics.latency_reduction"
    ng, nref, claimed = spec.get("group_index"), spec.get("reference_group_index"), spec.get("claimed_latency_reduction")
    if ng is None or nref is None or claimed is None:
        return na(name)
    try:
        ng, nref, c = _nums(ng, nref, claimed)
    except (TypeError, ValueError):
        return error(name, "group_index, reference_group_index, claimed_latency_reduction must be numeric")
    if not _finite_positive(ng, nref):
        return error(name, "group_index and reference_group_index must be > 0")
    if math.isfinite(c) and abs(c) > 1:
        return error(name, f"claimed_latency_reduction is a fraction (0.32 for 32%), not {c:g}")
    cut, gain = 1.0 - ng / nref, nref / ng - 1.0
    r = _stated_band(name, spec, cut, c, _rel(spec, cut, c, 1e-3, 1e-9), "latency_reduction",
                     {"latency_reduction": cut, "speed_gain": gain, "claimed": c,
                      "formula": "1 - n_g/n_ref (the delay cut); n_ref/n_g - 1 is the speed gain"})
    if r.status == "MISMATCH" and abs(c - gain) < abs(c - cut) and abs(c - gain) <= max(0.02 * abs(gain), 0.005):
        return mismatch(name, f"{r.detail} - {c:.4g} is the SPEED gain n_ref/n_g - 1 = {gain:.4g}; the delay "
                              f"falls by {cut:.4g}", r.data)
    return r


def verify_thermal_delay_drift(spec: Dict[str, Any]) -> VerifierResult:
    """How far a fiber's delay moves with temperature: dt = TCD * L * dT, with the thermal coefficient of delay in
    ps per km per degree C (about 40 in silica single-mode fiber; about 2 bare and 6 coated in hollow core)."""
    name = "photonics.thermal_delay_drift"
    tcd, Lkm, dT, claimed = (spec.get("thermal_delay_coefficient_ps_per_km_c"), spec.get("length_km"),
                             spec.get("temperature_change_c"), spec.get("claimed_delay_drift_ps"))
    if tcd is None or Lkm is None or dT is None or claimed is None:
        return na(name)
    try:
        tcd, Lkm, dT, c = _nums(tcd, Lkm, dT, claimed)
    except (TypeError, ValueError):
        return error(name, "thermal_delay_coefficient_ps_per_km_c, length_km, temperature_change_c, "
                           "claimed_delay_drift_ps must be numeric")
    if not (math.isfinite(tcd) and math.isfinite(dT) and math.isfinite(Lkm) and Lkm >= 0):
        return error(name, "the coefficient and temperature change must be finite and length_km >= 0")
    drift = tcd * Lkm * dT
    return _stated_band(name, spec, drift, c, _rel(spec, drift, c, 1e-3, 1e-9), "delay_drift_ps",
                        {"delay_drift_ps": drift, "claimed": c, "formula": "dt = TCD * L * dT"}, unit="ps")


def verify_antiresonance(spec: Dict[str, Any]) -> VerifierResult:
    """Where a glass membrane of thickness t and index n stops reflecting: its resonances lambda_m =
    2 t sqrt(n^2 - 1) / m (m = 1, 2, ...). A hollow-core fiber guides in the windows BETWEEN them, where the membrane
    is a mirror; at a resonance it is a window and the light leaks out. The ARROW form drops the core mode's small
    grazing term, so it locates a resonance; it does not price a loss."""
    name = "photonics.antiresonance"
    t, n, claimed = spec.get("membrane_thickness_m"), spec.get("membrane_index"), spec.get("claimed_resonance_wavelength_m")
    if t is None or n is None or claimed is None:
        return na(name)
    try:
        t, n, c = _nums(t, n, claimed)
    except (TypeError, ValueError):
        return error(name, "membrane_thickness_m, membrane_index, claimed_resonance_wavelength_m must be numeric")
    try:
        m = _exact_integer(spec.get("resonance_order", 1), "resonance_order")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if not _finite_positive(t) or not (math.isfinite(n) and n > 1) or m < 1:
        return error(name, "membrane_thickness_m must be > 0, membrane_index > 1 and resonance_order >= 1")
    lam = 2.0 * t * math.sqrt(n * n - 1.0) / m
    return _stated_band(name, spec, lam, c, _rel(spec, lam, c, 1e-3, 1e-18), "resonance_wavelength_m",
                        {"resonance_wavelength_m": lam, "order": m, "claimed": c,
                         "formula": "lambda_m = 2 t sqrt(n^2 - 1) / m"}, unit="m")


def verify_otdr_distance(spec: Dict[str, Any]) -> VerifierResult:
    """Where an OTDR places an event: z = c * t / (2 n_g), half the round trip at the group velocity. The group index
    is the instrument's IOR setting: a hollow-core fault 10 km out, read with silica's 1.468 instead of 1.003, is shown
    at 6.83 km."""
    name = "photonics.otdr_distance"
    t, ng, claimed = spec.get("otdr_round_trip_s"), spec.get("group_index"), spec.get("claimed_distance_m")
    if t is None or ng is None or claimed is None:
        return na(name)
    try:
        t, ng, c = _nums(t, ng, claimed)
    except (TypeError, ValueError):
        return error(name, "otdr_round_trip_s, group_index, claimed_distance_m must be numeric")
    if not _finite_positive(ng) or not (math.isfinite(t) and t >= 0):
        return error(name, "group_index must be > 0 and otdr_round_trip_s >= 0")
    z = _C * t / (2.0 * ng)
    return _stated_band(name, spec, z, c, _rel(spec, z, c, 1e-3, 1e-6), "distance_m",
                        {"distance_m": z, "claimed": c, "formula": "z = c*t/(2*n_g)"}, unit="m")


def verify_otdr_resolution(spec: Dict[str, Any]) -> VerifierResult:
    """The length one OTDR pulse fills on the trace, below which two events merge: dz = c * tau / (2 n_g), about
    0.10 m per ns of pulse in silica and 0.15 m per ns in hollow core."""
    name = "photonics.otdr_resolution"
    tau, ng, claimed = spec.get("otdr_pulse_width_s"), spec.get("group_index"), spec.get("claimed_resolution_m")
    if tau is None or ng is None or claimed is None:
        return na(name)
    try:
        tau, ng, c = _nums(tau, ng, claimed)
    except (TypeError, ValueError):
        return error(name, "otdr_pulse_width_s, group_index, claimed_resolution_m must be numeric")
    if not _finite_positive(tau, ng):
        return error(name, "otdr_pulse_width_s and group_index must be > 0")
    dz = _C * tau / (2.0 * ng)
    return _stated_band(name, spec, dz, c, _rel(spec, dz, c, 1e-3, 1e-9), "resolution_m",
                        {"resolution_m": dz, "claimed": c, "formula": "dz = c*tau/(2*n_g)"}, unit="m")


def verify_otdr_range(spec: Dict[str, Any]) -> VerifierResult:
    """The farthest an OTDR reads before the next pulse's echoes overlap the last: L = c / (2 n_g f_rep)."""
    name = "photonics.otdr_range"
    f, ng, claimed = spec.get("otdr_repetition_hz"), spec.get("group_index"), spec.get("claimed_range_m")
    if f is None or ng is None or claimed is None:
        return na(name)
    try:
        f, ng, c = _nums(f, ng, claimed)
    except (TypeError, ValueError):
        return error(name, "otdr_repetition_hz, group_index, claimed_range_m must be numeric")
    if not _finite_positive(f, ng):
        return error(name, "otdr_repetition_hz and group_index must be > 0")
    L = _C / (2.0 * ng * f)
    return _stated_band(name, spec, L, c, _rel(spec, L, c, 1e-3, 1e-6), "range_m",
                        {"range_m": L, "claimed": c, "formula": "L = c/(2*n_g*f_rep)"}, unit="m")


def verify_otdr_bidirectional_loss(spec: Dict[str, Any]) -> VerifierResult:
    """A joint's loss read from both ends: the mean of the two one-way readings. Each one-way reading carries half the
    difference in backscatter coefficient across the joint (reading A to B: loss + (BC_A - BC_B)/2), so one end can
    show a gain; the two differ by BC_A - BC_B, and the mean is the loss. A joint from silica to hollow core, whose
    backscatter is some 30-46 dB weaker, reads about +15 to +23 dB one way and as large a gain the other."""
    name = "photonics.otdr_bidirectional_loss"
    ab, ba, claimed = spec.get("otdr_loss_a_to_b_db"), spec.get("otdr_loss_b_to_a_db"), spec.get("claimed_event_loss_db")
    if ab is None or ba is None or claimed is None:
        return na(name)
    try:
        ab, ba, c = _nums(ab, ba, claimed)
    except (TypeError, ValueError):
        return error(name, "otdr_loss_a_to_b_db, otdr_loss_b_to_a_db, claimed_event_loss_db must be numeric")
    if not (math.isfinite(ab) and math.isfinite(ba)):
        return error(name, "both one-way readings must be finite")
    loss = (ab + ba) / 2.0
    tol = clamp_tol(spec, "tolerance_db", 0.01)
    data = {"event_loss_db": loss, "claimed": c, "backscatter_step_db": ab - ba,
            "gain_shown_from": "A" if ab < 0 else ("B" if ba < 0 else None),
            "formula": "loss = (A->B + B->A)/2; A->B - B->A = BC_A - BC_B"}
    r = _stated_band(name, spec, loss, c, tol, "event_loss_db", data, unit="dB")
    if r.status == "MISMATCH" and min(abs(c - ab), abs(c - ba)) <= tol:
        one = "A->B" if abs(c - ab) <= abs(c - ba) else "B->A"
        return mismatch(name, f"{r.detail} - {c:.4g} is the {one} reading alone, which carries half the backscatter "
                              f"step ({(ab - ba) / 2:+.4g} dB)", r.data)
    return r


def verify_otdr_reflectance(spec: Dict[str, Any]) -> VerifierResult:
    """A reflection's reflectance from its peak on the trace: R = BC_1ns + 10 log10(tau / 1 ns) + 10 log10(10^(H/5) - 1),
    with H the peak's height in dB above the backscatter, BC_1ns the backscatter coefficient for a 1 ns pulse and tau
    the pulse width. An OTDR plots 5 log10 of power, so 10^(H/5) is (reflected + backscattered) / backscattered;
    dropping the "- 1" costs 4.3 dB on a 1 dB peak."""
    name = "photonics.otdr_reflectance"
    bc, tau, H, claimed = (spec.get("otdr_backscatter_db_1ns"), spec.get("otdr_pulse_width_s"),
                           spec.get("otdr_peak_height_db"), spec.get("claimed_reflectance_db"))
    if bc is None or tau is None or H is None or claimed is None:
        return na(name)
    try:
        bc, tau, H, c = _nums(bc, tau, H, claimed)
    except (TypeError, ValueError):
        return error(name, "otdr_backscatter_db_1ns, otdr_pulse_width_s, otdr_peak_height_db, claimed_reflectance_db "
                           "must be numeric")
    if not math.isfinite(bc) or not _finite_positive(tau, H):
        return error(name, "otdr_backscatter_db_1ns must be finite, otdr_pulse_width_s and otdr_peak_height_db > 0 "
                           "(a peak of 0 dB is no reflection)")
    excess = 10.0 ** (H / 5.0) - 1.0          # reflected over backscattered power
    if not excess > 0:
        return error(name, f"a peak of {H:g} dB is below what a double can tell from the backscatter")
    R = bc + LS.level(tau, 1e-9, k=10.0, base=10) + LS.level(excess, k=10.0, base=10)
    return _stated_band(name, spec, R, c, clamp_tol(spec, "tolerance_db", 0.1), "reflectance_db",
                        {"reflectance_db": R, "claimed": c,
                         "formula": "R = BC_1ns + 10 log10(tau/1ns) + 10 log10(10^(H/5) - 1)"}, unit="dB")


_RULES = _RULES + [
    (lambda pv: "group_index" in pv and "claimed_delay_s" in pv, verify_propagation_delay),
    (lambda pv: "reference_group_index" in pv and "claimed_latency_reduction" in pv, verify_latency_reduction),
    (lambda pv: "thermal_delay_coefficient_ps_per_km_c" in pv and "claimed_delay_drift_ps" in pv,
     verify_thermal_delay_drift),
    (lambda pv: "membrane_thickness_m" in pv and "claimed_resonance_wavelength_m" in pv, verify_antiresonance),
    (lambda pv: "otdr_round_trip_s" in pv and "claimed_distance_m" in pv, verify_otdr_distance),
    (lambda pv: "otdr_pulse_width_s" in pv and "claimed_resolution_m" in pv, verify_otdr_resolution),
    (lambda pv: "otdr_repetition_hz" in pv and "claimed_range_m" in pv, verify_otdr_range),
    (lambda pv: "otdr_loss_a_to_b_db" in pv and "claimed_event_loss_db" in pv, verify_otdr_bidirectional_loss),
    (lambda pv: "otdr_peak_height_db" in pv and "claimed_reflectance_db" in pv, verify_otdr_reflectance),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'PHOT_VERIFY', _RULES, domain='photonics',
                    none_reason='no PHOT_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "waveguide", "ring resonator", "free spectral range", "fiber loss", "attenuation", "electro optic",
    "half wave voltage", "second harmonic", "slope efficiency", "silicon photonics", "photonic",
    "single mode fiber", "fiber optic", "cutoff wavelength",
)
