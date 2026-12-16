"""Acoustics verifier (engineering / physical-substance grid axis).

Wave relations, decibel ratios, Doppler shift, harmonic series. All
formulas public-domain.

Checks:
  * acoustics.wave_relation       — c = f·λ
  * acoustics.decibel_ratio       — dB = 10·log10(I/I_ref) (intensity) or 20·log10(P/P_ref) (pressure)
  * acoustics.doppler_shift       — f_obs = f_src · (c + v_obs) / (c − v_src)   (v > 0 = closing)
  * acoustics.harmonic_frequency  — f_n = n · f_fundamental

ACOUS_VERIFY shape (any subset):
    {
      "speed_of_wave": 343.0, "frequency_hz": 440, "wavelength_m": 0.7795,
      "value": 1.0, "reference": 1e-12, "claimed_db": 120,
      "db_kind": "intensity",   # 'intensity' (×10) or 'pressure' (×20)
      "f_source_hz": 440, "v_observer_mps": 10, "v_source_mps": 0,
        "speed_medium_mps": 343, "claimed_f_observed_hz": 452.83,
      "fundamental_hz": 110, "harmonic_n": 4, "claimed_harmonic_hz": 440,
    }
"""
from __future__ import annotations
from typing import Any, Dict, List

from .base import VerifierResult, na, error, clamp_tol, band
from .base import outside_range  # a formula's verdict only inside its range
from .base import dispatch  # declarative run() driver
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference)
from ._integer import _exact_integer  # THE RULE (verifiers/_integer.py)


def _band(name, actual, claimed, what, data, rel_tol=1e-3, abs_tol=1e-6, unit=""):
    """The band every true claim must lie in: ±max(abs_tol, rel_tol·|actual|) around the recomputed value."""
    return band(name, actual, claimed, max(abs_tol, rel_tol * abs(actual)), what, data, unit=unit)


def verify_wave_relation(spec: Dict[str, Any]) -> VerifierResult:
    """c = f · λ. All three supplied; verify the relation holds."""
    name = "acoustics.wave_relation"
    c = spec.get("speed_of_wave")
    f = spec.get("frequency_hz")
    lam = spec.get("wavelength_m")
    if c is None or f is None or lam is None:
        return na(name)
    try:
        cf, ff, lf = float(c), float(f), float(lam)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if cf <= 0 or ff <= 0 or lf <= 0:
        return error(name, f"speed/frequency/wavelength must be positive (got {cf}, {ff}, {lf})")
    actual = ff * lf
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    diff = abs(actual - cf)
    data = {"speed": cf, "frequency": ff, "wavelength": lf,
            "f_times_lambda": actual, "diff": diff,
            "formula": "c = f · λ"}
    return _band(name, actual, cf, "speed", data, rel_tol=rel_tol)


def verify_decibel_ratio(spec: Dict[str, Any]) -> VerifierResult:
    """Intensity dB: dB = 10·log10(I/I_ref). Pressure dB: dB = 20·log10(P/P_ref)."""
    name = "acoustics.decibel_ratio"
    val = spec.get("value")
    ref = spec.get("reference")
    claimed = spec.get("claimed_db")
    kind = (spec.get("db_kind") or "intensity").lower()
    if val is None or ref is None or claimed is None:
        return na(name)
    try:
        v = float(val)
        rf = float(ref)
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "value, reference, claimed_db must be numeric")
    if v <= 0 or rf <= 0:
        return error(name, "value and reference must be positive for log")
    if kind not in ("intensity", "pressure", "power"):
        return error(name, f"db_kind must be 'intensity', 'pressure', or 'power'; got {kind!r}")
    multiplier = 20.0 if kind == "pressure" else 10.0
    actual = LS.level(v, rf, k=multiplier, base=10)
    tol = clamp_tol(spec, "tolerance_db", 0.1)
    diff = abs(actual - c)
    data = {"value": v, "reference": rf, "kind": kind,
            "actual_db": actual, "claimed_db": c, "diff_db": diff,
            "formula": f"dB = {multiplier:.0f}·log10(value/reference)",
            "shared_law": LS.law(k=multiplier, base=10, reference=rf)}
    return band(name, actual, c, tol, "db", data, fmt="{:.2f}", unit="dB")


def verify_doppler_shift(spec: Dict[str, Any]) -> VerifierResult:
    """f_obs = f_src · (c + v_obs) / (c − v_src). Sign convention:
    positive velocities are toward the other party (closing), for BOTH
    parties — an observer closing at +v hears higher (numerator grows), a
    source closing at +v is heard higher (denominator shrinks). The textbook
    (c + v_obs)/(c + v_src) form is the SAME law under the opposite source
    sign (v_src > 0 = receding); it was shipped here with the closing
    docstring, which rejected the true pitch of every approaching source and
    confirmed the receding one (Fable review 2026-10-01).
    """
    name = "acoustics.doppler_shift"
    f_src = spec.get("f_source_hz")
    v_obs = spec.get("v_observer_mps")
    v_src = spec.get("v_source_mps")
    c_med = spec.get("speed_medium_mps")
    claimed = spec.get("claimed_f_observed_hz")
    if (f_src is None or v_obs is None or v_src is None
            or c_med is None or claimed is None):
        return na(name)
    try:
        fs, vo, vs, c, fo_c = float(f_src), float(v_obs), float(v_src), float(c_med), float(claimed)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if fs <= 0 or c <= 0:
        return error(name, "source frequency and medium speed must be positive")
    # THE FORMULA'S RANGE (verifiers.base.outside_range): each party slower than the wave it sends or hears
    if c + vo <= 0:
        return outside_range(name, f"the observer moves away at {-vo:,.6g} m/s, at or above the wave speed "
                                   f"{c:,.6g} m/s, so the wave never reaches it",
                             {"f_source": fs, "v_observer": vo, "v_source": vs, "speed_medium": c},
                             formula="f_obs = f_src · (c + v_obs) / (c − v_src)")
    denom = c - vs
    if denom <= 0:
        return outside_range(name, f"the source closes at {vs:,.6g} m/s, at or above the wave speed {c:,.6g} m/s, "
                                   f"so it outruns its own waves and no steady pitch reaches the observer ahead of it",
                             {"f_source": fs, "v_observer": vo, "v_source": vs, "speed_medium": c},
                             formula="f_obs = f_src · (c + v_obs) / (c − v_src)")
    actual = fs * (c + vo) / denom
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    diff = abs(actual - fo_c)
    data = {"f_source": fs, "v_observer": vo, "v_source": vs,
            "speed_medium": c, "actual_f_observed": actual,
            "claimed_f_observed": fo_c, "diff_hz": diff,
            "formula": "f_obs = f_src · (c + v_obs) / (c − v_src)  (v > 0 = closing)"}
    return _band(name, actual, fo_c, "f_observed", data, rel_tol=rel_tol, unit="Hz")


def verify_harmonic_frequency(spec: Dict[str, Any]) -> VerifierResult:
    """f_n = n · f_fundamental for integer n >= 1."""
    name = "acoustics.harmonic_frequency"
    f1 = spec.get("fundamental_hz")
    n = spec.get("harmonic_n")
    claimed = spec.get("claimed_harmonic_hz")
    if f1 is None or n is None or claimed is None:
        return na(name)
    try:                                   # harmonic_n is an input (THE RULE)
        nf = _exact_integer(n, "harmonic_n")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    try:
        f1f = float(f1)
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "fundamental_hz and claimed_harmonic_hz numeric; harmonic_n integer")
    if f1f <= 0:
        return error(name, "fundamental_hz must be positive")
    if nf < 1:
        return error(name, "harmonic_n must be >= 1")
    actual = nf * f1f
    diff = abs(actual - c)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-6)
    data = {"fundamental": f1f, "n": nf, "actual_harmonic": actual,
            "claimed_harmonic": c, "diff": diff,
            "formula": "f_n = n · f_1"}
    return _band(name, actual, c, "harmonic", data, rel_tol=rel_tol, unit="Hz")


_RULES = [
    (lambda av: (all(av.get(k) is not None for k in ("speed_of_wave", "frequency_hz", "wavelength_m"))), verify_wave_relation),
    (lambda av: (all(av.get(k) is not None for k in ("value", "reference", "claimed_db"))), verify_decibel_ratio),
    (lambda av: (all(av.get(k) is not None for k in ("f_source_hz", "v_observer_mps",
                                            "v_source_mps", "speed_medium_mps",
                                            "claimed_f_observed_hz"))), verify_doppler_shift),
    (lambda av: (all(av.get(k) is not None for k in ("fundamental_hz", "harmonic_n", "claimed_harmonic_hz"))), verify_harmonic_frequency),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'ACOUS_VERIFY', _RULES, domain='acoustics', none_reason='no ACOUS_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "resonance", "resonant", "pitch", "decibel", "decibels", "sound wave", "hertz", "harmonic", "harmonics",
    "overtone", "overtones", "fundamental frequency", "wavelength", "sound intensity", "sound pressure",
    "speed of sound",
)
