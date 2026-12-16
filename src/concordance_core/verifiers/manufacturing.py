"""Manufacturing verifier (engineering umbrella sibling to chemistry + physics).

Deterministic checks against public-domain manufacturing-statistics
formulas: Six Sigma sigma-level math, Statistical Process Control (SPC)
limit calculation, Process Capability indices (Cp / Cpk), and tolerance
stack-up arithmetic.

All formulas are public-domain (ISO 13053, ASTM, generic SPC literature).
No external dataset required.

Checks performed:

  * manufacturing.sigma_level
      Defects-per-million-opportunities (DPMO) maps to a sigma level.
      Uses the standard +1.5σ shift convention used in industry. For
      DPMO ≤ 1e-9 (effectively perfect) the verifier reports >= 6σ
      with a tolerance band; otherwise compares the implied σ to claim.
  * manufacturing.spc_control_limits
      X-bar chart: UCL = mean + k·σ, LCL = mean - k·σ. Default k = 3
      (the standard 3-sigma rule). Claimed limits match within tolerance.
  * manufacturing.process_capability
      Cp = (USL - LSL) / (6σ);   Cpk = min((USL - μ)/(3σ), (μ - LSL)/(3σ)).
      A claim 'capable' (Cp >= 1.33) / 'not_capable' must match.
  * manufacturing.tolerance_stack_rss
      Statistical (root-sum-of-squares) tolerance stack-up:
      total = sqrt(sum(t_i²)). Compares to worst-case (linear sum) for
      claim verification.
  * manufacturing.peaks_within_limits
      Each measured peak against the limit admitted for it: one part of
      the checker docs/WINDOW_AND_RECORD.md describes (section 6). Every
      reading listed for a quantity is compared with every limit on it,
      exactly: no tolerance, no unit conversion, and a peak equal to its
      limit is inside. All inside is CONFIRMED; any outside is a MISMATCH
      with the two numbers; anything that cannot be determined, with none
      outside, is NOT_APPLICABLE and says why. It reads no chain, seal or
      state, and it never says a machine was safe.

MFG_VERIFY packet shape (any subset of fields):
    {
      "dpmo": 233,
      "claimed_sigma": 5.0,
      "tolerance_sigma": 0.1,

      "mean": 100.0,
      "sigma": 2.0,
      "k": 3,
      "claimed_ucl": 106.0,
      "claimed_lcl": 94.0,

      "usl": 110.0,
      "lsl": 90.0,
      "process_mean": 100.0,
      "process_sigma": 2.0,
      "claimed_cp_capable": true,

      "tolerances": [0.01, 0.02, 0.015],
      "claimed_rss": 0.027,

      "limits": [{"quantity": "torque", "bound": "max", "value": 12.0, "unit": "N·m"}],
      "peaks": [{"quantity": "torque", "peak": 9.4, "unit": "N·m", "source_id": "tq-J1"}],
    }
"""
from __future__ import annotations
import math
from dataclasses import replace
from typing import Any, Callable, Dict, List, Optional, Tuple

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band, bound, merge_checks
from .base import dispatch  # declarative run() driver
from ._integer import _exact_bool  # THE RULE (verifiers/_integer.py)


# Sigma-level → DPMO table (public-domain, 1.5σ shift convention).
# Values from Six Sigma literature.
_SIGMA_TO_DPMO = [
    (1.0, 691462),
    (2.0, 308538),
    (3.0,  66807),
    (4.0,   6210),
    (4.5,   1350),
    (5.0,    233),
    (5.5,     32),
    (6.0,    3.4),
    (6.5,    0.5),
    (7.0,    0.02),
]


def _dpmo_to_sigma(dpmo: float) -> float:
    """Inverse-lookup the closest sigma level via the standard table.
    For values between table entries, linear-interpolate."""
    if dpmo <= 0:
        return 7.0  # near-perfect
    if dpmo >= _SIGMA_TO_DPMO[0][1]:
        return _SIGMA_TO_DPMO[0][0]
    # Linear interpolate between the two surrounding rows.
    for i in range(len(_SIGMA_TO_DPMO) - 1):
        s_hi, d_hi = _SIGMA_TO_DPMO[i]
        s_lo, d_lo = _SIGMA_TO_DPMO[i + 1]
        if d_lo <= dpmo <= d_hi:
            # Linear interp on log(dpmo) for smoother result
            if d_lo == d_hi:
                return s_hi
            f = (math.log(dpmo) - math.log(d_lo)) / (math.log(d_hi) - math.log(d_lo))
            return s_lo + f * (s_hi - s_lo)
    return _SIGMA_TO_DPMO[-1][0]


def verify_sigma_level(spec: Dict[str, Any]) -> VerifierResult:
    name = "manufacturing.sigma_level"
    dpmo = spec.get("dpmo")
    claimed = spec.get("claimed_sigma")
    if dpmo is None or claimed is None:
        return na(name)
    try:
        d = float(dpmo)
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "dpmo and claimed_sigma must be numeric")
    if d < 0:
        return error(name, f"DPMO must be non-negative, got {d}")
    actual = _dpmo_to_sigma(d)
    tol = clamp_tol(spec, "tolerance_sigma", 0.2)
    diff = abs(actual - c)
    data = {"dpmo": d, "actual_sigma": actual, "claimed_sigma": c,
            "diff_sigma": diff, "tolerance_sigma": tol}
    return band(name, actual, c, tol, "sigma", data, fmt="{:.2f}", unit="σ")


def verify_spc_control_limits(spec: Dict[str, Any]) -> VerifierResult:
    """UCL = mean + k·σ, LCL = mean - k·σ (default k=3)."""
    name = "manufacturing.spc_control_limits"
    mean = spec.get("mean")
    sigma = spec.get("sigma")
    cl_ucl = spec.get("claimed_ucl")
    cl_lcl = spec.get("claimed_lcl")
    if mean is None or sigma is None or cl_ucl is None or cl_lcl is None:
        return na(name)
    try:
        m = float(mean)
        s = float(sigma)
        u = float(cl_ucl)
        l = float(cl_lcl)
    except (TypeError, ValueError):
        return error(name, "all inputs must be numeric")
    if s <= 0:
        return error(name, f"sigma must be > 0, got {s}")
    k = float(spec.get("k", 3))
    actual_ucl = m + k * s
    actual_lcl = m - k * s
    tol = clamp_tol(spec, "tolerance", 1e-6)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-6)
    diff_u = abs(actual_ucl - u)
    diff_l = abs(actual_lcl - l)
    data = {"mean": m, "sigma": s, "k": k,
            "actual_ucl": actual_ucl, "actual_lcl": actual_lcl,
            "claimed_ucl": u, "claimed_lcl": l,
            "diff_ucl": diff_u, "diff_lcl": diff_l, "tolerance": tol}
    threshold_u = max(tol, rel_tol * abs(actual_ucl))
    threshold_l = max(tol, rel_tol * abs(actual_lcl))
    return merge_checks(name, [band(name, actual_ucl, u, threshold_u, "ucl", data, fmt="{:g}"),
                               band(name, actual_lcl, l, threshold_l, "lcl", data, fmt="{:g}")], data)


def verify_process_capability(spec: Dict[str, Any]) -> VerifierResult:
    """Cp / Cpk capability indices.

    Cp ≥ 1.33 is the conventional 'capable' threshold.
    Cpk also accounts for centering.
    """
    name = "manufacturing.process_capability"
    usl = spec.get("usl")
    lsl = spec.get("lsl")
    pmean = spec.get("process_mean")
    psig = spec.get("process_sigma")
    claimed_capable = spec.get("claimed_cp_capable")
    if usl is None or lsl is None or pmean is None or psig is None or claimed_capable is None:
        return na(name)
    try:
        u = float(usl)
        l = float(lsl)
        m = float(pmean)
        s = float(psig)
    except (TypeError, ValueError):
        return error(name, "usl/lsl/process_mean/process_sigma must be numeric")
    if s <= 0:
        return error(name, f"process_sigma must be > 0, got {s}")
    if u <= l:
        return error(name, f"usl ({u}) must be > lsl ({l})")
    cp = (u - l) / (6.0 * s)
    cpk_upper = (u - m) / (3.0 * s)
    cpk_lower = (m - l) / (3.0 * s)
    cpk = min(cpk_upper, cpk_lower)
    threshold = float(spec.get("capable_threshold", 1.33))
    capable = cp >= threshold and cpk >= threshold
    data = {"cp": cp, "cpk": cpk, "capable": capable,
            "claimed_capable": _exact_bool(claimed_capable, "claimed_cp_capable"),
            "threshold": threshold}
    if capable == _exact_bool(claimed_capable, "claimed_cp_capable"):
        return confirm(name,
                       f"Cp={cp:.3f}, Cpk={cpk:.3f}, capable={capable} (matches claim, threshold {threshold})",
                       data)
    return mismatch(name,
                    f"Cp={cp:.3f}, Cpk={cpk:.3f} → capable={capable}, claimed {_exact_bool(claimed_capable, 'claimed_cp_capable')}",
                    data)


def verify_tolerance_stack_rss(spec: Dict[str, Any]) -> VerifierResult:
    """Root-sum-of-squares tolerance stack-up: total = sqrt(sum(t_i²))."""
    name = "manufacturing.tolerance_stack_rss"
    tols = spec.get("tolerances")
    claimed = spec.get("claimed_rss")
    if tols is None or claimed is None:
        return na(name)
    if not isinstance(tols, (list, tuple)) or not tols:
        return error(name, "tolerances must be a non-empty list")
    try:
        ts = [float(t) for t in tols]
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "tolerances and claimed_rss must be numeric")
    if any(t < 0 for t in ts):
        return error(name, "individual tolerances must be non-negative")
    actual = math.sqrt(sum(t * t for t in ts))
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    abs_tol = clamp_tol(spec, "tolerance_absolute", 1e-6)
    diff = abs(actual - c)
    data = {"tolerances": ts, "actual_rss": actual, "claimed_rss": c,
            "diff": diff, "worst_case_sum": sum(ts)}
    return band(name, actual, c, max(abs_tol, rel_tol * actual), "rss", data, fmt="{:.6f}")


# ── peaks within limits ────────────────────────────────────────────
# One part of the checker docs/WINDOW_AND_RECORD.md describes (section 6): each measured peak against the limit
# admitted for it. A caller's mistake is never an ERROR here, because an ERROR reads as a fault of the engine:
# whatever cannot be compared is "cannot determine", with the reason, and reads INCOMPLETE.

_INSIDE, _OUTSIDE, _CANNOT = "inside", "outside", "cannot determine"
_MAX_COMPARISONS = 256      # one answer per comparison rides in the verdict, so the list is bounded
_MAX_NAME_CHARS = 64        # a quantity, a unit or a source id longer than this is not read as one
_MAX_NOTES = 12             # how many unread entries are named; the count of the rest is given
_EXACT_INTEGER = 2 ** 53    # past this an integer is no longer exactly a float, so it is not compared
_PEAK_RULE = ("every reading listed for a quantity is compared with every limit on it; a peak equal to its limit is "
              "inside; no tolerance is applied and no unit is converted; the limits are the ones given here, and a "
              "limit copied into a peak entry is not read")
# What a caller needs when something could not be determined. A step's data does not travel out with a verdict,
# but `need` and `example` do (the trail's guidance), so the reasons ride there as well as in the detail.
_PEAK_NEED = "every limit and every peak as an entry that reads, and for every limit a peak in the same unit"
_PEAK_EXAMPLE = ('{"limits": [{"quantity": "torque", "bound": "max", "value": 12.0, "unit": "N·m"}], '
                 '"peaks": [{"quantity": "torque", "peak": 9.4, "unit": "N·m", "source_id": "tq-J1"}]}')


def _plain_number(v: Any) -> Optional[float]:
    """A JSON number that is finite and exact as a float. Text, a boolean, NaN, an infinity and an integer past
    2**53 are not numbers here: None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if isinstance(v, int):
        return float(v) if abs(v) <= _EXACT_INTEGER else None
    return v if math.isfinite(v) else None


def _not_a_number(v: Any) -> str:
    """Why `v` was not read as a number, in a few words."""
    if v is None:
        return "is missing"
    if isinstance(v, bool):
        return "is true or false, not a number"
    if isinstance(v, str):
        return "is text, not a number"
    if isinstance(v, int):
        return "is an integer past 2**53, which is not compared"
    if isinstance(v, float):
        return "is not finite"
    return "is not a number"


def _plain_name(v: Any) -> Optional[str]:
    """A short name as written, less the space around it, or None."""
    if not isinstance(v, str):
        return None
    s = v.strip()
    return s if s and len(s) <= _MAX_NAME_CHARS else None


_NO_NAME = f"is missing or is not text of at most {_MAX_NAME_CHARS} characters"


def _read_limit(entry: Any, i: int) -> Tuple[Optional[Dict[str, Any]], str]:
    """One entry of `limits` as (limit, ""), or (None, why it is not read)."""
    if not isinstance(entry, dict):
        return None, f"limits[{i}] is not an object"
    quantity = _plain_name(entry.get("quantity"))
    if quantity is None:
        return None, f"limits[{i}]: quantity {_NO_NAME}"
    kind = entry.get("bound")
    if not isinstance(kind, str) or kind not in ("max", "min"):
        return None, f"limits[{i}] ({quantity}): bound must be 'max' or 'min'"
    value = _plain_number(entry.get("value"))
    if value is None:
        return None, f"limits[{i}] ({quantity}): value {_not_a_number(entry.get('value'))}"
    unit = _plain_name(entry.get("unit"))
    if unit is None:
        return None, f"limits[{i}] ({quantity}): unit {_NO_NAME}"
    return {"quantity": quantity, "bound": kind, "value": value, "unit": unit}, ""


def _read_peak(entry: Any, i: int) -> Tuple[Optional[Dict[str, Any]], str]:
    """One entry of `peaks` as (reading, ""), or (None, why it is not read)."""
    if not isinstance(entry, dict):
        return None, f"peaks[{i}] is not an object"
    quantity = _plain_name(entry.get("quantity"))
    if quantity is None:
        return None, f"peaks[{i}]: quantity {_NO_NAME}"
    value = _plain_number(entry.get("peak"))
    if value is None:
        return None, f"peaks[{i}] ({quantity}): peak {_not_a_number(entry.get('peak'))}"
    unit = _plain_name(entry.get("unit"))
    if unit is None:
        return None, f"peaks[{i}] ({quantity}): unit {_NO_NAME}"
    return {"quantity": quantity, "peak": value, "unit": unit, "source_id": _plain_name(entry.get("source_id"))}, ""


def _read_all(entries: List[Any], read: Callable[[Any, int], Tuple[Optional[Dict[str, Any]], str]],
              unread: List[str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for i, entry in enumerate(entries):
        got, why = read(entry, i)
        if got is None:
            unread.append(why)
        else:
            out.append(got)
    return out


def _peak_against_limit(name: str, lim: Dict[str, Any], pk: Dict[str, Any]
                        ) -> Tuple[Dict[str, Any], Optional[VerifierResult]]:
    """One reading against one limit: the answer, and bound()'s result when it compared the two. Anything bound()
    did not settle as inside or outside stays "cannot determine" and hands no result on."""
    compared = {"peak": pk["peak"], "limit": lim["value"], "unit": lim["unit"]}
    answer: Dict[str, Any] = {"quantity": lim["quantity"], "bound": lim["bound"], "answer": _CANNOT,
                              "compared": compared}
    if pk["source_id"]:
        answer["source_id"] = pk["source_id"]
    if pk["unit"] != lim["unit"]:
        compared["peak_unit"] = pk["unit"]
        answer["reason"] = f"units differ ({pk['unit']!r} against {lim['unit']!r}), and no unit is converted"
        return answer, None
    what = f"{lim['quantity']} peak" + (f" from {pk['source_id']}" if pk["source_id"] else "")
    r = bound(name, pk["peak"], lim["value"], lim["bound"], what, fmt="{!r}", unit=lim["unit"])
    if r.status == "CONFIRMED":
        answer["answer"] = _INSIDE
    elif r.status == "MISMATCH":
        answer["answer"] = _OUTSIDE
    else:
        answer["reason"] = r.detail
        return answer, None
    # bound() reads how close a value is to its limit as a ratio, which is a share only where the limit is positive
    # and the reading is not negative (or the limit is zero). A joint held above -45 degrees has no such share, so
    # none is stated; inside or outside is exact either way.
    share = lim["value"] == 0 or (lim["value"] > 0 and pk["peak"] >= 0)
    held = dict(r.data["band"]) if share else dict(r.data["band"], used=None)
    kept = {"band": held}
    if "counterexample" in r.data:
        kept["counterexample"] = r.data["counterexample"]
    return answer, replace(r, data=kept)


def _peaks_within_limits(name: str, limits: Any, peaks: Any) -> VerifierResult:
    shape = {"need": _PEAK_NEED, "example": _PEAK_EXAMPLE}
    not_lists = [key for key, given in (("limits", limits), ("peaks", peaks)) if not isinstance(given, list)]
    if not_lists:
        return na(name, f"{_CANNOT}: {' and '.join(not_lists)} must be given as a list "
                        "(limits from the window, peaks from the record)", shape)
    if not limits:
        return na(name, f"{_CANNOT}: no limit is given, so nothing was admitted to compare a peak against", shape)
    unread: List[str] = []
    lims = _read_all(limits, _read_limit, unread)
    readings: Dict[str, List[Dict[str, Any]]] = {}
    for pk in _read_all(peaks, _read_peak, unread):
        readings.setdefault(pk["quantity"], []).append(pk)
    comparisons = sum(max(1, len(readings.get(lim["quantity"], ()))) for lim in lims)
    if comparisons > _MAX_COMPARISONS:
        return na(name, f"{_CANNOT}: {comparisons} comparisons are asked and one step answers at most "
                        f"{_MAX_COMPARISONS}; send fewer limits or peaks in each step",
                  {"need": f"at most {_MAX_COMPARISONS} comparisons in one step", "example": _PEAK_EXAMPLE})
    answers: List[Dict[str, Any]] = []
    compared: List[VerifierResult] = []
    for lim in lims:
        mine = readings.get(lim["quantity"])
        if not mine:
            answers.append({"quantity": lim["quantity"], "bound": lim["bound"], "answer": _CANNOT,
                            "compared": {"peak": None, "limit": lim["value"], "unit": lim["unit"]},
                            "reason": "no peak that can be read is given for this quantity"})
            continue
        for pk in mine:
            answer, result = _peak_against_limit(name, lim, pk)
            answers.append(answer)
            if result is not None:
                compared.append(result)
    count = {a: sum(1 for x in answers if x["answer"] == a) for a in (_INSIDE, _OUTSIDE, _CANNOT)}
    data = {"answers": answers, "inside": count[_INSIDE], "outside": count[_OUTSIDE],
            "cannot_determine": count[_CANNOT], "unread_entries": unread[:_MAX_NOTES], "unread_count": len(unread),
            "peaks_without_a_limit": sorted(set(readings) - {lim["quantity"] for lim in lims}), "rule": _PEAK_RULE}
    why = [f"{x['quantity']} ({x['bound']}): {x['reason']}" for x in answers if x["answer"] == _CANNOT] + unread
    if why:
        more = f"; and {len(why) - _MAX_NOTES} more" if len(why) > _MAX_NOTES else ""
        data["need"] = f"{_PEAK_NEED}. Open: " + "; ".join(why[:_MAX_NOTES]) + more
        data["example"] = _PEAK_EXAMPLE
    if why and not count[_OUTSIDE]:
        rest = f"; and {len(why) - 3} more" if len(why) > 3 else ""
        return na(name, f"{_CANNOT}: " + "; ".join(why[:3]) + rest, data)
    # every comparison made is inside, or at least one is outside: a counterexample outranks what could not be read
    return merge_checks(name, compared, data)


def verify_peaks_within_limits(spec: Dict[str, Any]) -> VerifierResult:
    """Each measured peak against the limit admitted for it: `limits` from a window, `peaks` from its record
    (docs/WINDOW_AND_RECORD.md). CONFIRMED when every limit has a reading and every reading is inside; MISMATCH
    when any reading is outside, with the two numbers; NOT_APPLICABLE, with the reason, when anything cannot be
    determined and nothing is outside. `data.answers` holds one answer per comparison."""
    return _peaks_within_limits("manufacturing.peaks_within_limits", spec.get("limits"), spec.get("peaks"))


_RULES = [
    (lambda mv: ("dpmo" in mv and "claimed_sigma" in mv), verify_sigma_level),
    (lambda mv: (all(k in mv for k in ("mean", "sigma", "claimed_ucl", "claimed_lcl"))), verify_spc_control_limits),
    (lambda mv: (all(k in mv for k in ("usl", "lsl", "process_mean", "process_sigma", "claimed_cp_capable"))), verify_process_capability),
    (lambda mv: ("tolerances" in mv and "claimed_rss" in mv), verify_tolerance_stack_rss),
    # either list alone still fires, so the answer names the one that is missing
    (lambda mv: isinstance(mv, dict) and ("limits" in mv or "peaks" in mv), verify_peaks_within_limits),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'MFG_VERIFY', _RULES, domain='manufacturing', none_reason='no MFG_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "six sigma", "sigma level", "control limits", "control chart", "process capability", "cpk", "tolerance stack",
    "tolerance stackup", "defects per million", "dpmo", "upper control limit", "lower control limit",
)
