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
  * archaeology.calibration — a radiocarbon age read as calendar years on the IntCal20 curve (Reimer et al. 2020,
        the Northern Hemisphere atmosphere, 0 to 55,000 cal BP), the file's bytes pinned by their hash. The age's
        likelihood exp(-(r - mu(t))^2 / 2(s^2 + sc(t)^2)) / sqrt(s^2 + sc(t)^2) is read for every whole year t
        (Stuiver & Reimer 1993; Bronk Ramsey 2009) and a claimed range's share of it is judged: "claimed_percent"
        (a reported range, its ends taken as rounded up to 10 years), "claimed_at_least_percent" or
        "claimed_at_most_percent". Reservoir effects, contamination and the other curves are not checked.

ARCH_VERIFY packet (any subset):
    {
      "fraction_remaining": 0.25, "claimed_age_years": 11460,     # "convention" optional
      "fraction_remaining_iso": 0.5, "half_life_years": 1250, "claimed_age_years_iso": 1250,
      "fraction_for_halflives": 0.125, "claimed_half_lives": 3,
      "radiocarbon_age_bp": 4990, "radiocarbon_sigma_years": 30,
      "claimed_range": [["3936 BC", "3875 BC"], ["3805 BC", "3698 BC"]], "claimed_percent": 95.4,
    }
"""
from __future__ import annotations
import hashlib
import math
import re
from importlib import resources
from typing import Any, Dict, List, Optional, Tuple

from .base import VerifierResult, na, error, clamp_tol, band, confirm, mismatch, outside_range, not_settled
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


# ── Calibration: a radiocarbon age read as calendar years on IntCal20 ──────────────────────────────────────────────
# The curve's bytes (LF line ends) as Heaton (an IntCal20 author), Blaauw (rintcal) and ChronoModel keep them: the
# three copies agree byte for byte. intcal.org itself did not answer on 2026-12-12.
_INTCAL20_SHA256 = "974a66649f2ac8a53e6c99e256b019ac6982f999b12dcf7193162d4c1c09168e"
_INTCAL20_SOURCE = ("IntCal20 (Reimer et al. 2020, Radiocarbon 62: 725-757, doi:10.1017/RDC.2020.41, CC BY 4.0), "
                    "the Northern Hemisphere atmosphere, 0 to 55,000 cal BP")
_SHARE_MARGIN = 1.0       # percentage points a share may differ by method: currycarbon (Student t) differs by 0.3
_ROUNDING_YEARS = 10.0    # how far a reported range's ends may have been rounded outward (Damon et al. 1989: 10)
_EDGE_SHARE = 1e-3        # a date with more than this share in the curve's last 25 years at either end runs off it
_CALIBRATION_FORMULA = "p(t) ∝ exp(-(r - mu(t))² / 2(s² + sc(t)²)) / sqrt(s² + sc(t)²), every whole cal BP year"
_curve: Optional[Tuple[int, List[float], List[float]]] = None


def _intcal20() -> Tuple[int, List[float], List[float]]:
    """IntCal20 at every whole cal BP year (mu and sigma straight between its rows), read once and checked by hash."""
    global _curve
    if _curve is None:
        raw = (resources.files("concordance_core") / "data" / "intcal20.14c").read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw).hexdigest() != _INTCAL20_SHA256:
            raise ValueError("the IntCal20 file is not the one measured: its bytes have changed")
        rows: List[Tuple[int, float, float]] = []
        for line in raw.decode("utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                cal, c14, sig = line.split(",")[:3]
                rows.append((int(cal), float(c14), float(sig)))
        rows.sort()
        mu: List[float] = []
        sg: List[float] = []
        for (b0, m0, s0), (b1, m1, s1) in zip(rows, rows[1:]):
            for t in range(b0, b1):
                w = (t - b0) / (b1 - b0)
                mu.append(m0 + w * (m1 - m0))
                sg.append(s0 + w * (s1 - s0))
        mu.append(rows[-1][1])
        sg.append(rows[-1][2])
        _curve = (rows[0][0], mu, sg)
    return _curve


_YEAR = re.compile(r"^\s*(?:cal\s*)?(?:(BCE|BC|CE|AD|BP)\s+)?(\d+(?:\.\d+)?)\s*(?:cal\s*)?(BCE|BC|CE|AD|BP)?\s*$", re.I)


def _cal_bp(text: Any) -> Tuple[float, str]:
    """A calendar year as cal BP (before AD 1950): "3936 BC" -> 5885, "AD 1260" -> 690, "5885 cal BP" -> 5885.
    There is no year 0: 1 BC is 1950 BP and AD 1 is 1949 BP. A bare number names no era, so it is refused."""
    if isinstance(text, bool) or not isinstance(text, str):
        raise ValueError(f"a year is written with its era, as \"3936 BC\", \"AD 1260\" or \"5885 cal BP\", not {text!r}")
    m = _YEAR.match(text)
    if not m or bool(m.group(1)) == bool(m.group(3)):
        raise ValueError(f"cannot read {text!r} as a year with one era (BC, BCE, AD, CE or cal BP)")
    era, y = (m.group(1) or m.group(3)).upper(), float(m.group(2))
    if y % 1:
        raise ValueError(f"{text!r} is not a whole year")
    if era == "BP":
        return y, f"{y:.0f} cal BP"
    if y == 0:
        raise ValueError(f"{text!r}: there is no year 0 between 1 BC and AD 1")
    if era in ("BC", "BCE"):
        return 1949.0 + y, f"{y:.0f} BC"
    return 1950.0 - y, f"AD {y:.0f}"


def _read_ranges(raw: Any) -> List[Tuple[float, float, str]]:
    """The claimed range: one [from, to] pair or a list of them, each end a year with its era. Older end first."""
    if isinstance(raw, list) and len(raw) == 2 and all(isinstance(v, str) for v in raw):
        raw = [raw]
    if not isinstance(raw, list) or not raw or not all(isinstance(p, list) and len(p) == 2 for p in raw):
        raise ValueError('claimed_range is ["3936 BC", "3875 BC"] or a list of such pairs')
    out = []
    for a, b in raw:
        (ya, ta), (yb, tb) = _cal_bp(a), _cal_bp(b)
        out.append((max(ya, yb), min(ya, yb), f"{ta if ya >= yb else tb} to {tb if ya >= yb else ta}"))
    return out


def _share(t0: int, p: List[float], spans: List[Tuple[float, float]]) -> float:
    """The percentage of the calibrated date in the union of the spans (cal BP, ends counted)."""
    total = 0.0
    for i, x in enumerate(p):
        t = t0 + i
        if any(lo <= t <= hi for hi, lo in spans):
            total += x
    return 100.0 * total


def _hpd(t0: int, p: List[float], percent: float) -> List[Tuple[int, int]]:
    """The highest-density ranges holding `percent` of the date, as (older, younger) cal BP pairs, oldest first."""
    order = sorted(range(len(p)), key=lambda i: -p[i])
    keep, acc = [], 0.0
    for i in order:
        if acc >= percent / 100.0:
            break
        keep.append(i)
        acc += p[i]
    keep.sort()
    runs, start = [], keep[0]
    for a, b in zip(keep, keep[1:]):
        if b != a + 1:
            runs.append((start, a))
            start = b
    runs.append((start, keep[-1]))
    return [(t0 + b, t0 + a) for a, b in reversed(runs)]


def _year_text(bp: float) -> str:
    y = 1950 - bp
    return f"{1 - y:.0f} BC" if y <= 0 else f"AD {y:.0f}"


def verify_calibration(spec: Dict[str, Any]) -> VerifierResult:
    """A radiocarbon age read on IntCal20, and the share of the calendar date a claimed range holds."""
    name = "archaeology.calibration"
    try:
        r, s = spec.get("radiocarbon_age_bp"), spec.get("radiocarbon_sigma_years")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (r, s)):
            raise ValueError("radiocarbon_age_bp and radiocarbon_sigma_years are numbers (years BP and years)")
        r, s = float(r), float(s)
        if not (math.isfinite(r) and math.isfinite(s)) or s <= 0:
            raise ValueError(f"the age must be finite and its error above 0 (got {r:g} ± {s:g})")
        kinds = [k for k in ("claimed_percent", "claimed_at_least_percent", "claimed_at_most_percent")
                 if spec.get(k) is not None]
        if len(kinds) != 1:
            raise ValueError("give one of claimed_percent, claimed_at_least_percent, claimed_at_most_percent")
        kind, pc = kinds[0], spec.get(kinds[0])
        if isinstance(pc, bool) or not isinstance(pc, (int, float)) or not 0 < pc <= 100:
            raise ValueError(f"{kind} is a percentage above 0 and at most 100, not {pc!r}")
        pc = float(pc)
        ranges = _read_ranges(spec.get("claimed_range"))
        curve = spec.get("curve")
        if curve is not None and not isinstance(curve, str):
            raise ValueError(f"curve is a name such as \"IntCal20\", not {curve!r}")
    except ValueError as e:
        return error(name, str(e))
    spans = [(hi, lo) for hi, lo, _ in ranges]
    claimed_words = ", ".join(t for _, _, t in ranges)
    data: Dict[str, Any] = {
        "radiocarbon_age_bp": r, "radiocarbon_sigma_years": s, "claimed_range": claimed_words,
        "claimed_range_cal_bp": [[hi, lo] for hi, lo in spans], kind: pc,
        "curve": _INTCAL20_SOURCE, "curve_sha256": _INTCAL20_SHA256, "formula": _CALIBRATION_FORMULA,
        "not_checked": ("whether the sample's carbon came from the air of its own years: reservoir and marine effects, "
                        "old wood, contamination; the Southern Hemisphere and marine curves are not held here"),
    }
    if curve is not None and curve.replace(" ", "").lower() != "intcal20":
        return not_settled(name, f"the range was read on {curve}; only IntCal20 is held here", data)
    try:
        t0, mu, sg = _intcal20()
    except (OSError, ValueError) as e:
        return error(name, f"IntCal20 could not be read: {e}", data)
    dens = []
    for m, c in zip(mu, sg):
        v = s * s + c * c
        dens.append(math.exp(-(r - m) ** 2 / (2.0 * v)) / math.sqrt(v))
    z = sum(dens)
    if z <= 0.0:
        return outside_range(name, f"an age of {r:g} ± {s:g} BP lies off IntCal20 altogether", data,
                             formula=_CALIBRATION_FORMULA)
    p = [x / z for x in dens]
    edge = max(sum(p[:25]), sum(p[-25:]))
    if edge > _EDGE_SHARE:
        return outside_range(name, f"an age of {r:g} ± {s:g} BP runs off an end of IntCal20 (0 to 55,000 cal BP)",
                             data, formula=_CALIBRATION_FORMULA)
    share = _share(t0, p, spans)
    level = pc if kind == "claimed_percent" else 95.4
    data["share_percent"] = share
    data["recomputed_ranges"] = {"percent": level, "ranges": [f"{_year_text(a)} to {_year_text(b)}"
                                                             for a, b in _hpd(t0, p, level)]}
    margin = _SHARE_MARGIN
    if kind == "claimed_percent":
        tau = clamp_tol(spec, "rounding_years", _ROUNDING_YEARS)
        inner = [(hi - tau, lo + tau) for hi, lo in spans if hi - tau >= lo + tau]
        low = _share(t0, p, inner) if inner else 0.0
        high = _share(t0, p, [(hi + tau, lo - tau) for hi, lo in spans])
        data.update(rounding_years=tau, share_percent_least=low, share_percent_most=high)
        said = f"{claimed_words} holds {share:.1f}% of the date ({low:.1f}% to {high:.1f}% with its ends moved {tau:g} years)"
        if low - margin <= pc <= high + margin:
            return confirm(name, f"{r:g} ± {s:g} BP on IntCal20: {said}, so the claimed {pc:g}% range holds", data)
        if pc < low - 3 * margin or pc > high + 3 * margin:
            data["counterexample"] = {"what": "share_percent", "claimed": pc, "recomputed": [low, high]}
            return mismatch(name, f"{r:g} ± {s:g} BP on IntCal20: {said}, not the claimed {pc:g}%; its "
                                  f"{level:g}% range is {', '.join(data['recomputed_ranges']['ranges'])}", data)
        return na(name, f"{r:g} ± {s:g} BP on IntCal20: {said}; within this method's margin of the claimed {pc:g}%, "
                        f"too near to decide", data)
    most = kind == "claimed_at_most_percent"
    word = "at most" if most else "at least"
    said = f"{r:g} ± {s:g} BP on IntCal20: {claimed_words} holds {share:.1f}% of the date"
    holds = share + margin <= pc if most else share - margin >= pc
    fails = share - margin > pc if most else share + margin < pc
    if holds:
        return confirm(name, f"{said}, so {word} {pc:g}% holds", data)
    if fails:
        data["counterexample"] = {"what": "share_percent", "claimed": pc, "recomputed": share}
        return mismatch(name, f"{said}, not {word} {pc:g}%", data)
    return na(name, f"{said}: within this method's margin of {word} {pc:g}%, too near to decide", data)


_RULES = [
    (("fraction_remaining", "claimed_age_years"), verify_radiocarbon),
    (("fraction_remaining_iso", "half_life_years", "claimed_age_years_iso"), verify_radiometric),
    (("fraction_for_halflives", "claimed_half_lives"), verify_half_lives_elapsed),
    (("radiocarbon_age_bp", "claimed_range"), verify_calibration),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, "ARCH_VERIFY", _RULES, domain="archaeology",
                    none_reason="no ARCH_VERIFY artifacts present")


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "carbon dating", "radiocarbon dating", "radiometric dating", "half lives", "artifact age", "dating the sample",
    "potassium argon", "uranium lead", "decay dating", "sample age",
)
