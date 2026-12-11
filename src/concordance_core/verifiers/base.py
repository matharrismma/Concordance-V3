"""Verifier framework — the deterministic computational checks.

A verifier is a PURE function: it takes a spec and returns a VerifierResult.
No I/O, no LLM, no network. It either confirms the artifact's math/logic,
finds a mismatch, errors on malformed input, or declares itself not-applicable.

    CONFIRMED      — the artifact ran and agreed with the claim
    MISMATCH       — the artifact ran and contradicted the claim
    NOT_APPLICABLE — the relevant artifact was absent (verifier could not run)
    ERROR          — the artifact was present but malformed

Ported as-is from 1.0 — domain-neutral.
"""
from __future__ import annotations

import math
import re
import sys
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Literal, Optional, Sequence, Tuple, Union

from ._integer import _exact_integer, _exact_bool  # THE RULE (verifiers/_integer.py)

VerifierStatus = Literal["CONFIRMED", "MISMATCH", "NOT_APPLICABLE", "ERROR"]


@dataclass(frozen=True)
class VerifierResult:
    name: str
    status: VerifierStatus
    detail: str = ""
    data: Optional[Dict[str, Any]] = None

    @property
    def passed(self) -> bool:
        return self.status == "CONFIRMED"

    @property
    def failed(self) -> bool:
        return self.status in ("MISMATCH", "ERROR")

    @property
    def applicable(self) -> bool:
        return self.status != "NOT_APPLICABLE"


def na(name: str, reason: str = "no artifact provided",
       data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    return VerifierResult(name=name, status="NOT_APPLICABLE", detail=reason, data=data)


def confirm(name: str, detail: str = "", data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    return VerifierResult(name=name, status="CONFIRMED", detail=detail, data=data)


def mismatch(name: str, detail: str, data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    return VerifierResult(name=name, status="MISMATCH", detail=detail, data=data)


def error(name: str, detail: str, data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    return VerifierResult(name=name, status="ERROR", detail=detail, data=data)


def band(name: str, actual: float, claimed: float, tol: float, what: str = "value",
         data: Optional[Dict[str, Any]] = None, *, fmt: str = "{:,.6g}", unit: str = "",
         rounding: Optional[float] = None) -> VerifierResult:
    """The inverted comparison. A check does not find the true value; it names the BAND every true claim must
    lie in — [actual − tol, actual + tol] — and reports whether the claim is inside. Inside is a survived
    refutation (CONFIRMED); outside is a COUNTEREXAMPLE (MISMATCH) that carries the recomputed value, the band
    and the distance, so the refutation itself is re-runnable and stronger than any confirmation. `data.band`
    is the same shape either way; receipts and pages read it.

    Nothing not finite is ever inside, however the window's edges overflowed. A claim that is not finite against a
    finite recomputed value is false, so it is a MISMATCH. A recomputed value that is not finite is could-not-compare,
    so it is an ERROR and never a counterexample, and so is a window that is not finite around a finite claim: it
    would hold every number. A consumer of this result keeps that ERROR an ERROR.

    `rounding` is the part of `tol` that is there for the engine's own rounding and for nothing else
    (held_to_rounding adds it only to a claim that would otherwise be refuted by less than that). It is read from
    `data.rounding_allowance` when the caller recorded it there. The band then carries it (`band.rounding`) and the
    confirmation says the claim is held by it, so no reader takes that for a check to every figure stated."""
    tol = abs(float(tol))
    if rounding is None:
        rounding = (data or {}).get("rounding_allowance")
    try:
        rounding = abs(float(rounding or 0.0))
    except (TypeError, ValueError):
        rounding = 0.0
    if not math.isfinite(actual) or (math.isfinite(claimed) and not math.isfinite(tol)):
        held = f"{what} = {actual}" if not math.isfinite(actual) else f"the window around {what} is {tol}"
        return error(name, f"{held}, which is not finite, so the claim cannot be compared",
                     dict(data or {}, **{f"actual_{what}": actual, f"claimed_{what}": claimed}))
    lo, hi = actual - tol, actual + tol
    # a plain true or false: a check that works in numpy hands in numpy's own numbers, a comparison of those is
    # numpy's own yes or no, and the record of a verdict is written as JSON, which has no such thing
    inside = bool(math.isfinite(claimed) and lo <= claimed <= hi)
    off = claimed - actual
    # margin: how much of the allowance the claim spent — 0 is dead centre, 1 is the edge, >1 is outside.
    # The OTDR reading of a check: a pass at 0.98 is a pass, but it is a splice you would redo.
    used = (abs(off) / tol) if tol > 0 else (0.0 if off == 0 else float("inf"))
    bd = {"what": what, "low": lo, "high": hi, "actual": actual, "claimed": claimed, "tolerance": tol,
          "inside": inside, "off_by": off, "used": used, "unit": unit}
    if rounding:
        bd["rounding"] = rounding
    d = dict(data or {}, **{f"actual_{what}": actual, f"claimed_{what}": claimed, "band": bd})
    u = f" {unit}" if unit else ""
    if inside:
        held = (f"; held by ±{rounding:.3g} allowed for the engine's own rounding, and not checked more closely"
                if rounding else "")
        return confirm(name, f"{what} = {fmt.format(actual)}{u}; claim inside [{fmt.format(lo)}, "
                             f"{fmt.format(hi)}]{held}", d)
    d["counterexample"] = {"what": what, "claimed": claimed, "recomputed": actual, "band": [lo, hi], "off_by": off}
    return mismatch(name, f"{what} = {fmt.format(actual)}{u}; claimed {fmt.format(claimed)} is outside "
                          f"[{fmt.format(lo)}, {fmt.format(hi)}] (off by {off:+,.6g})", d)


def bound(name: str, value: float, limit: float, kind: str, what: str = "value",
          data: Optional[Dict[str, Any]] = None, *, fmt: str = "{:,.6g}", unit: str = "",
          tol: float = 0.0) -> VerifierResult:
    """A one-sided band: `kind` is "min" (value must be ≥ limit) or "max" (value must be ≤ limit). Minimum and
    maximum are how a constraint narrows; two of them bracket an optimum. `data.band` has the same shape as
    band() with the open side None, so receipts, the scribe and the page read both alike. A small `tol`
    forgives display rounding at the edge, never past it."""
    tol = abs(float(tol))
    if kind not in ("min", "max"):
        return error(name, f"bound kind must be 'min' or 'max', not {kind!r}")
    lo, hi = (limit, None) if kind == "min" else (None, limit)
    inside = bool((value >= limit - tol) if kind == "min" else (value <= limit + tol))     # plain, as band()'s is
    off = (value - limit)
    # headroom for a bound: how close to the limit, as a share of the limit (0 = far, 1 = at the limit, >1 = over).
    # A bound has no allowance to spend, so `used` is the ratio value/limit folded onto the constrained side.
    if limit != 0:
        used = (limit / value) if (kind == "min" and value != 0) else ((value / limit) if kind == "max" else float("inf"))
        used = max(0.0, used)
    else:
        used = 0.0 if inside else float("inf")
    bd = {"what": what, "low": lo, "high": hi, "actual": value, "claimed": value, "tolerance": tol,
          "inside": inside, "off_by": off, "used": used, "unit": unit, "kind": kind}
    d = dict(data or {}, **{what: value, "band": bd})
    u = f" {unit}" if unit else ""
    sym = "≥" if kind == "min" else "≤"
    if inside:
        return confirm(name, f"{what} = {fmt.format(value)}{u} {sym} {fmt.format(limit)} (inside the bound)", d)
    d["counterexample"] = {"what": what, "claimed": value, "recomputed": value,
                           "band": [lo, hi], "off_by": off, "kind": kind}
    return mismatch(name, f"{what} = {fmt.format(value)}{u} violates {sym} {fmt.format(limit)} "
                          f"(outside by {abs(off):,.6g})", d)


def merge_checks(name: str, results: Sequence[VerifierResult], data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    """Fold several band() results for one check into one VerifierResult without losing any band or
    counterexample: the first MISMATCH governs (a counterexample outranks any number of survivals), and
    `data.bands` keeps every band so the receipt can show the whole narrow way."""
    bands = [r.data["band"] for r in results if r.data and isinstance(r.data.get("band"), dict)]
    d = dict(data or {})
    for r in results:
        if r.data:
            d.update({k: v for k, v in r.data.items() if k not in ("band", "counterexample")})
    if bands:
        d["bands"] = bands
    bad = [r for r in results if r.status == "MISMATCH"]
    if bad:
        d["counterexample"] = (bad[0].data or {}).get("counterexample")
        d["band"] = (bad[0].data or {}).get("band")
        return mismatch(name, bad[0].detail, d)
    errs = [r for r in results if r.status == "ERROR"]
    if errs:
        return error(name, errs[0].detail, d)
    return confirm(name, "; ".join(r.detail for r in results if r.passed), d)


def clamp_tol(spec: Dict[str, Any], key: str, default: float) -> float:
    """Caller-supplied tolerance, clamped: a caller may TIGHTEN a tolerance but never LOOSEN
    it past the verifier's default — otherwise an adversarial caller could widen the window to
    force a CONFIRMED on a value that is actually wrong. Missing/malformed -> the default."""
    try:
        v = spec.get(key)
        if v is None:
            return default
        return min(abs(float(v)), abs(default))
    except (TypeError, ValueError):
        return default


def limit_in(raw: Any, field: str) -> Optional[Tuple[Optional[float], bool, Optional[float], bool]]:
    """A PROVED LIMIT GIVEN IN PLACE OF A VALUE. A check that could not settle a claim answers with the limit it
    proved (`data.limit`: "above" or "at_least" for the low side, "below" or "at_most" for the high side). The same
    shape may be handed to a check as an input, `<name>_limit`: by a caller who knows a quantity only that far, or by
    a bind whose source is such an open claim (derivation.verify_derivation carries it, into an input the module
    names in LIMIT_INPUTS). Pass the raw field and its name; returns None when nothing was sent, else
    (low, low_is_open, high, high_is_open), a side not given being None. A limit fixes no value, so a check may
    refute from it and may never confirm from it. Anything that is not such a limit raises ValueError with the
    reason: a caller's mistake is an ERROR, never a verdict."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f'{field} must be an object such as {{"above": 0, "below": 20}}')
    sides: List[Tuple[Optional[float], bool]] = []
    for open_key, shut_key in (("above", "at_least"), ("below", "at_most")):
        if open_key in raw and shut_key in raw:
            raise ValueError(f"{field} gives both {open_key} and {shut_key}: send one of them")
        key = open_key if open_key in raw else shut_key if shut_key in raw else None
        if key is None:
            sides.append((None, False))
            continue
        v = raw[key]
        try:
            finite = not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)
        except OverflowError:                           # an integer too large to be a float
            finite = False
        if not finite:
            raise ValueError(f"{field}.{key} must be a finite number")
        sides.append((float(v), key == open_key))
    (low, low_open), (high, high_open) = sides
    if low is None and high is None:
        raise ValueError(f"{field} gives neither side: send above or at_least, below or at_most, or both sides")
    if low is not None and high is not None and not low < high:
        raise ValueError(f"{field} is not a range: its low side {low:g} is not under its high side {high:g}")
    return low, low_open, high, high_open


_LITERAL = re.compile(r"[-+]?(\d*)(?:\.(\d*))?(?:[eE]([-+]?\d+))?")


_SCALE_WORDS = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12,
                "k": 1e3, "m": 1e6, "mn": 1e6, "b": 1e9, "bn": 1e9}


def literal_scale(literal: Any) -> Tuple[str, float]:
    """The number AS WRITTEN and its scale: "$29.3 million" -> ("29.3", 1e6); "$5k" -> ("5", 1e3);
    "41,600" -> ("41,600", 1.0). The literal keeps its own digits so stated_precision reads the figures the
    person gave, and the scale word becomes a factor (the failure report's H5: "$29.3 million" was read as 29.3).
    A one-letter scale (k, M, B, bn) counts only when attached to a $-number ("$29.3M"); a spaced "m" is metres."""
    import re
    s = str(literal or "").strip()
    m = re.match(r"^\$?\s*(-?\d[\d,]*(?:\.\d+)?)\s*(thousand|million|billion|trillion)\b", s, re.I)
    if m:
        return m.group(1), _SCALE_WORDS[m.group(2).lower()]
    m = re.match(r"^\$\s*(-?\d[\d,]*(?:\.\d+)?)(k|m|mn|b|bn)\b", s, re.I)
    if m:
        return m.group(1), _SCALE_WORDS[m.group(2).lower()]
    m = re.match(r"^\$?\s*(-?\d[\d,]*(?:\.\d+)?)", s)
    return (m.group(1) if m else s), 1.0


def _literal_text(literal: Any) -> str:
    return str(literal if literal is not None else "").strip().replace(",", "").replace(" ", "").replace("$", "")


def literal_value(literal: Any) -> Optional[float]:
    """The number a literal states, read the way stated_precision reads it: "41,600" -> 41600.0, "$5.0" -> 5.0,
    "3.0e8" -> 3e8. None when it is not a number, or is past a float, where no finite claim can be it. Pure."""
    s = _literal_text(literal)
    m = _LITERAL.fullmatch(s)
    if not m or not (m.group(1) or m.group(2)):
        return None
    v = float(s)
    return v if math.isfinite(v) else None


# "Up to float representation": the literal and the claim reach here by different roads (a scale word, a unit factor,
# a JSON number). The widest honest gap is a few units in the last place, about 1e-15 relative; this is the float
# noise the rest of this module allows. Anything looser would be a small window of its own, so it is not a knob.
_SAME_NUMBER_REL = 1e-9


def literal_is_claim(literal: Any, claimed: Any, literal_factor: float = 1.0) -> bool:
    """True when the literal states the number claimed: the only way a literal earns a wider window. The two are
    compared in the claim's own unit, before any conversion, so `literal_factor` is what takes the literal there
    ("$29.3 million" against 29300000: 1e6; "11.2 km/s" against 11200: 1000). An unreadable literal, and a claim that
    is not a finite number, are never the same number. Pure."""
    v = literal_value(literal)
    if v is None:
        return False
    try:
        c, f = float(claimed), abs(float(literal_factor)) or 1.0
    except (TypeError, ValueError, OverflowError):
        return False
    return math.isfinite(c) and math.isclose(v * f, c, rel_tol=_SAME_NUMBER_REL, abs_tol=0.0)


def stated_place(literal: Any) -> Optional[Tuple[int, int]]:
    """(significant figures, the power of ten of the last stated place) of a number AS THE PERSON WROTE IT, both read
    from its text as exact integers.

    "9.81" -> (3, -2)   "5730" -> (3, 1)   "3.0e8" -> (2, 7)   "3e8" -> (1, 8)   "0.0025" -> (2, -4)
    A bare integer's trailing zeros are NOT counted significant ("300000000" is one figure) — the
    conservative reading, so a round number never claims more precision than it shows. None when the
    literal is not a number, or its exponent runs to more digits than a whole number is read at (thousands: no
    place anything here holds). stated_precision gives the same reading with half a unit in that place as a float;
    this one is for a caller that compares exactly and must not recover the place by rounding a float. Pure."""
    m = _LITERAL.fullmatch(_literal_text(literal))
    if not m or not (m.group(1) or m.group(2)):
        return None
    try:
        ex = _exact_integer(m.group(3) or 0)                    # the exponent's own digits
    except ValueError:
        return None
    ip, fp = m.group(1) or "", m.group(2)
    if fp is not None:                       # a decimal point was written: every written decimal counts
        digits = (ip + fp).lstrip("0")
        return (len(digits) if digits else 1, ex - len(fp))
    core = ip.lstrip("0")
    if not core:
        return (1, ex)
    stripped = core.rstrip("0")
    trailing = len(core) - len(stripped)
    return (len(stripped), ex + trailing)


def stated_precision(literal: Any) -> Optional[Tuple[int, float]]:
    """(significant figures, half a unit in the last stated place) of a number AS THE PERSON WROTE IT.

    "9.81" -> (3, 0.005)   "5730" -> (3, 5.0)   "3.0e8" -> (2, 5e6)   "3e8" -> (1, 5e7)   "0.0025" -> (2, 5e-5)
    The figures and the place are stated_place's, read from the text. None when the literal is not a number, and
    when its last stated place is past 1e308: half a unit there is no double (the power raised OverflowError, and
    every check that reads a stated literal raised with it), so the literal states no window, as one that is not
    read states none. Its figures are still stated_place's to give. Pure."""
    sp = stated_place(literal)
    if sp is None or sp[1] > sys.float_info.max_10_exp:
        return None
    return sp[0], 0.5 * 10.0 ** sp[1]


_HEDGE_RE = None


def hedged_before(before: Any) -> bool:
    """True when the text just before a claimed number ends in a hedge word: about, approximately, roughly,
    around, nearly, almost, close to, circa, an estimated, ~ or ≈. Pure."""
    global _HEDGE_RE
    import re
    if _HEDGE_RE is None:
        _HEDGE_RE = re.compile(r"(?:\b(?:about|approximately|approx|roughly|around|nearly|almost|close\s+to|circa|"
                               r"ca|an?\s+estimated|on\s+the\s+order\s+of)\.?|[~≈])\s*$", re.I)
    return bool(_HEDGE_RE.search(str(before or "")[-32:]))


def stated_window(literal: Any, hedged: bool = False, unit_factor: float = 1.0) -> Optional[float]:
    """THE ONE TOLERANCE RULE for a claim stated in words (2026-10-08, the failure report H6: "about 10 years"
    passed for 10.29, a one-year miss passed, "approximately 300,000 km/s" and "1 mile is 1.6 km" were BROKEN —
    four windows, four rules). Now one:
      * two or more significant figures -> half a unit in the last stated place ("9.81" -> ±0.005);
      * a hedge word doubles that to a full unit ("about 9.81" -> ±0.01) and GRANTS the half-unit window to a
        one-figure claim that otherwise earns none ("about 10" -> ±5; "approximately 300,000 km/s" -> ±50,000);
      * nothing else widens it: a one-figure claim with no hedge ("10", "3e8") is judged exactly.
    `unit_factor` scales the window into the computed unit (km/s judged in m/s: 1000). None = no window."""
    sp = stated_precision(literal)
    if sp is None:
        return None
    try:
        f = abs(float(unit_factor)) or 1.0
    except (TypeError, ValueError):
        f = 1.0
    sig, half = sp
    if sig >= 2:
        return (2.0 * half if hedged else half) * f
    return half * f if hedged else None


# THE ENGINE'S OWN ROUNDING (2026-12-03). Every check recomputes in doubles. A double carries 53 bits, about 16
# figures, and each number read and each multiplication or division rounds once, by at most half a part in 2**52 of
# the value. So the value a claim is compared with is itself a few such parts from the true one, and a window narrower
# than that refutes on the engine's own error. Two kinds of true claim met it: a value written to 15 or more figures
# (half a unit in its last place is then below a double's spacing), and a value at the very edge of its window at
# any number of figures ("0.15 x 8.3 is 1.25": the product is 1.245, exactly half a unit away, and which side of
# the edge the doubles put it on is chance). Measured before this rule, truth from 60-digit decimals: of 600 true
# claims at the edge of a three-to-five-figure window 471 held, and of 3,300 true values written to 17 figures by
# the plain formulas here (a circle, a sphere, a rate, a conversion) 1,844 held.
# ROUNDING_EPS is how many parts in 2**52 a recomputed value may be off by. 8 covers a formula of about a dozen
# rounded steps (a sphere's volume has nine) and the comparison's own two; the largest error measured over those
# plain formulas was 3.44 units in the last place. A check whose formula multiplies its inputs' rounding (a power, a
# difference of near-equal lengths), or which rounds its own result, hands in its own figure as `rounding`.
ROUNDING_EPS = 8.0

ROUNDING_RULE = ("half a unit in the last stated place; the claim lies outside that by less than the engine's own "
                 "rounding (its arithmetic is in doubles, about 16 figures), which it cannot see below, so the claim "
                 "is held and is not checked more closely")


def rounding_allowance(actual: Any, parts: float = ROUNDING_EPS) -> float:
    """What the engine's own arithmetic can put between a recomputed value and the true one: `parts` parts in 2**52
    of the value. Zero for a value that is zero, or that is not a finite number. Pure."""
    try:
        a, p = abs(float(actual)), abs(float(parts))
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return p * sys.float_info.epsilon * a if math.isfinite(a) and math.isfinite(p) else 0.0


def held_to_rounding(threshold: float, info: Dict[str, Any], actual: Any, judged: Any,
                     rounding: Optional[float] = None) -> Tuple[float, Dict[str, Any]]:
    """NO STATED WINDOW REFUTES BELOW THE ARITHMETIC THAT CHECKS IT. Given the threshold a stated literal earned, the
    recomputed value, and the claimed value it will be compared with: when the claim is outside the window by no more
    than the engine's own rounding (rounding_allowance, or the check's own `rounding`), the threshold is widened by
    exactly that, and the record says so (`rounding_allowance`, and the `rule` where one is recorded). In every
    other case the threshold and the record come back untouched, so a claim inside its window, and a claim that is
    refuted, are recorded exactly as they were before this rule. The test is band()'s own, on the same doubles.
    A claim that is not a number (a yes or a no), or a value that is not finite, is left alone. Pure."""
    try:
        if isinstance(judged, bool) or isinstance(actual, bool):
            return threshold, info
        a, c, t = float(actual), float(judged), abs(float(threshold))
        allow = rounding_allowance(a) if rounding is None else abs(float(rounding))
    except (TypeError, ValueError, OverflowError):
        return threshold, info
    wide = t + allow
    if not (allow > 0.0 and math.isfinite(a) and math.isfinite(c) and math.isfinite(wide)):
        return threshold, info
    if a - t <= c <= a + t or not (a - wide <= c <= a + wide):
        return threshold, info
    out = dict(info, rounding_allowance=allow)
    if "rule" in out:
        out["rule"] = ROUNDING_RULE
    return wide, out


def judged_again(first: VerifierResult, again: Callable[[], Optional[VerifierResult]]) -> VerifierResult:
    """A VERDICT ON A LOOSER VALUE IS OPENED AGAIN, AND ONLY A MORE EXACT VALUE CAN OVERTURN IT. A check whose own
    recomputed value is looser than a double (a sum rounded for display, a power that multiplies its base's rounding)
    judges a stated claim against that value first, as it always has. `again` then judges the claim against the more
    exact value. Where the two verdicts differ the more exact one stands, and it carries the value it used: a
    refutation it does not repeat becomes a confirmation (2026-12-03), and a confirmation it refutes becomes a
    refutation (2026-12-04: the looser value had confirmed a claim that was its own rounding, such as a table sum
    padded with zeros). Where they agree, and for a first result that is neither, the first result is returned
    untouched, so nothing is recorded differently except a verdict the more exact value overturns. Pure."""
    if first.status not in ("MISMATCH", "CONFIRMED"):
        return first
    second = again()
    if second is None or second.status not in ("MISMATCH", "CONFIRMED") or second.status == first.status:
        return first
    return second


# THE FORMULA'S RANGE (2026-12-06). A check recomputes a claim with a formula, and a formula holds over a range: the
# classical kinetic energy while a body is slow beside light, a doubling rule near the rates it was made for, a fit over
# the people it was fit to. Outside that range a formula answers as surely as inside, and it was wrong there: of 43
# checks read on 2026-12-02, 15 confirmed what the formula gave where it does not hold, or refuted the true value (the
# classical energy of a body at 0.9 c held; at a rate of 1% the true doubling time was refused). The guards that
# existed answered ERROR, which a reader takes for a failure of the engine, and it is not one. So outside a formula's
# range no verdict is given, and the reason is said, in the asking's own figures.


def outside_range(name: str, why: str, data: Optional[Dict[str, Any]] = None, *, formula: str = "") -> VerifierResult:
    """NO VERDICT WHERE THE FORMULA DOES NOT HOLD, AND THE REASON SAID. `why` says what puts this asking outside the
    range of `formula`. The result is NOT_APPLICABLE and its data carries `outside_range` ({"formula", "why"}), which
    derivation._reduce_domain_results reads as a claim that was read and not settled: beside another check's
    confirmation the step stays open. No band is kept, since none was judged. Pure."""
    d = {k: v for k, v in (data or {}).items() if k not in ("band", "bands", "counterexample")}
    d["outside_range"] = {"formula": formula, "why": why}
    where = f"outside the range of {formula}" if formula else "outside the range of its formula"
    return na(name, f"neither confirmed nor refuted, {where}: {why}", d)


def not_settled(name: str, why: str, data: Optional[Dict[str, Any]] = None) -> VerifierResult:
    """NO VERDICT ON A CLAIM THAT WAS READ AND COULD NOT BE SETTLED: nothing here holds the answer, or what holds it does
    not say it plainly. As with outside_range the step stays open beside another check's confirmation: the right count
    of a word's letters does not confirm a count of its syllables nobody could look up. Pure."""
    return na(name, f"{why}: declined, not judged", dict(data or {}, not_settled={"why": why}))


def leaves_a_claim_open(r: VerifierResult) -> bool:
    """Whether a check read a claim and gave it no verdict: it proved only a limit, the claim is outside its formula's
    range, or nothing here could settle it. Another check's confirmation does not confirm that claim."""
    return not r.applicable and any(isinstance((r.data or {}).get(k), dict) for k in ("limit", "outside_range", "not_settled"))


def is_claim(field: Any) -> bool:
    """Whether a packet's field states something to be checked, by its name (claimed_mass, gloss_claim, calories_claimed).
    How a claimed number was written (claimed_literal, claimed_mass_as_written) is not one: it only sets a window."""
    f = str(field).lower()
    return (f.startswith("claimed") or f.endswith(("_claim", "_claimed"))) and not f.endswith(("_literal", "_as_written"))


# What a claim is swapped for, one after another: a number, and a text. No number at all, then more than any and less than
# any; no word at all (some checks strip it away, and are left with no claim), a word there is not, and a figure.
_SWAPS = ((math.nan, "\ufffd"), (math.inf, "qxzvk"), (-math.inf, "7"))


def _swapped(claim: Any, number: float, text: str) -> Any:
    """The same claim in kind, and not the one that was made: a yes for a no, `number` for a number, `text` for a text,
    and the like inside a list or an object. Its kind is kept because a check may turn away a word where a number belongs
    and still have nothing to say of a wrong number."""
    if isinstance(claim, bool):
        return not claim
    if isinstance(claim, (int, float)) or literal_value(claim) is not None:
        return number
    if isinstance(claim, (list, tuple)):
        return [_swapped(x, number, text) for x in claim] or [text]
    if isinstance(claim, dict):
        return {k: _swapped(x, number, text) for k, x in claim.items()} or {text: text}
    return text


def _claims_in(node: Any, at: Tuple[Any, ...] = ()) -> Iterable[Tuple[Tuple[Any, ...], Any]]:
    """Every claim a packet makes, at whatever depth, as (where it sits, what is claimed)."""
    for k, v in node.items() if isinstance(node, dict) else enumerate(node):
        if isinstance(node, dict) and is_claim(k):
            if v is not None:
                yield (*at, k), v
        elif isinstance(v, (dict, list)):
            yield from _claims_in(v, (*at, k))


def _put(node: Any, at: Tuple[Any, ...], value: Any) -> Any:
    """The same packet with one thing in it replaced; what it was made from is untouched."""
    if not at:
        return value
    copied = dict(node) if isinstance(node, dict) else list(node)
    copied[at[0]] = _put(node[at[0]], at[1:], value)
    return copied


def claims_not_read(name: str, read: Callable[[Dict[str, Any]], Sequence[VerifierResult]], packet: Dict[str, Any],
                    found: Sequence[VerifierResult]) -> List[VerifierResult]:
    """A CLAIM IS CHECKED ONLY IF THE VERDICT RESTS ON IT (2026-12-10). A check that lacks an input does not run, and it
    said nothing of the claim it would have tested; beside another check's confirmation the packet held with that claim
    unread. Measured on every known-true packet with one claim made false and one other field taken out: 296 of 3,096 held, in 36 domains.

    So where everything that was decided is a confirmation, each claim is swapped for another and the packet is read
    again. Where the same checks still confirm whatever it was swapped for (_SWAPS), none of them read it. One swap would
    not do: "$5 is below the minimum wage" stands when $5 becomes what is no number, and falls when it becomes more.
    (Nor would taking the claim out: a check may confirm its law with no claim beside it, and still judge the one it is
    given.) Returns one not_settled naming those claims, or nothing."""
    decided = [(r.name, r.status) for r in found if r.applicable]
    if not decided or any(status != "CONFIRMED" for _, status in decided):
        return []

    def holds_anyway(swapped: Dict[str, Any]) -> bool:
        try:
            return [(r.name, r.status) for r in read(swapped) if r.applicable] == decided
        except Exception:  # noqa: BLE001 - it raises on the swapped claim, so it was read
            return False

    unread = [".".join(map(str, at[1:] or at)) for at, claim in _claims_in(packet)
              if all(holds_anyway(_put(packet, at, _swapped(claim, *swap))) for swap in _SWAPS)]
    if not unread:
        return []
    return [not_settled(name, f"{', '.join(map(str, unread))}: no check here could read "
                              f"{'it' if len(unread) == 1 else 'them'} with the fields given",
                        {"claims_not_read": unread})]


def held_in_range(first: VerifierResult, holds_at: Sequence[float], *, formula: str, fuller: str) -> VerifierResult:
    """A FORMULA'S VERDICT STANDS ONLY WHERE A FULLER LAW GIVES THE SAME ONE. `first` is a check's band() on its formula;
    `holds_at` are the values a fuller law, named by `fuller`, gives for the same quantity: one, or several where the
    packet leaves the law more than one (the levels of a shell). A confirmation stands when the claim is inside first's
    own window around every one of them; a refutation stands when the claim is outside that window around the whole
    span from the least of them to the greatest. Each test allows the engine's own rounding
    (rounding_allowance), so the fuller law takes back a verdict only where it disagrees by more than the arithmetic
    can see. Where it takes one back, the formula's approximation was deciding the verdict, and no verdict is given
    (outside_range), with what each gave. Otherwise `first` is returned untouched: where the formula and the law agree,
    nothing is recorded differently. A first that is neither a confirmation nor a refutation, or that carries no band,
    is returned as it is. Pure."""
    if first.status not in ("CONFIRMED", "MISMATCH"):
        return first
    bd = (first.data or {}).get("band")
    if not isinstance(bd, dict):
        return first
    try:
        claimed, tol, got = float(bd["claimed"]), abs(float(bd["tolerance"])), float(bd["actual"])
        values = [float(v) for v in holds_at]
        lo, hi = min(values), max(values)
    except (KeyError, TypeError, ValueError, OverflowError):
        return first
    unit = f" {bd['unit']}" if bd.get("unit") else ""
    data = dict(first.data or {}, formula_value=got, fuller_law=fuller, fuller_values=values, window=tol)
    if not all(math.isfinite(v) for v in (lo, hi, *values)):
        return outside_range(first.name, f"it gives {got:,.6g}{unit} and {fuller} gives no finite value here",
                             data, formula=formula)
    if first.status == "CONFIRMED":
        if all(abs(claimed - v) <= tol + rounding_allowance(v) for v in values):
            return first
        held, other, ends = "inside", "outside", (lo, hi)
    else:
        allow = max(rounding_allowance(lo), rounding_allowance(hi))
        if not (math.isfinite(claimed) and lo - tol + allow <= claimed <= hi + tol - allow):
            return first
        held, other, ends = "outside", "inside", (lo, hi)
    # as many figures as tell the numbers apart, from six: at 30 m/s the two energies part only in the twelfth
    told = {got, lo, hi, claimed}
    p = next((p for p in range(6, 18) if len({f"{x:.{p}g}" for x in told}) == len(told)), 17)
    span = f"{ends[0]:,.{p}g}" if ends[0] == ends[1] else f"from {ends[0]:,.{p}g} to {ends[1]:,.{p}g}"
    return outside_range(first.name, f"it gives {got:,.{p}g}{unit} and {fuller} gives {span}{unit}; the claim "
                                     f"{claimed:,.{p}g} is {held} the window of ±{tol:,.6g} around the first and "
                                     f"{other} it around the second, so here the formula's approximation would decide "
                                     f"the verdict", data, formula=formula)


def where_it_holds(first: VerifierResult, scope: str) -> VerifierResult:
    """A VERDICT SAYS WHERE ITS LAW HOLDS WHEN THE ASKING CANNOT SHOW IT. Some formulas hold only under a condition the
    packet does not carry: the ideal gas law for a gas far from condensing, F = m a far below the speed of light, Hooke's
    law below the elastic limit. The check cannot tell whether the asking is inside, so it does not decline: it says what
    its verdict is by and where that holds, as the dosage check says it judges arithmetic only. `scope` is that sentence;
    it follows a confirmation's or a refutation's detail and is kept in data["scope"]. The status, and every other
    field of the data, are returned as they were. Any other status is returned as it is. Pure."""
    if first.status not in ("CONFIRMED", "MISMATCH"):
        return first
    return VerifierResult(first.name, first.status, f"{first.detail.rstrip('. ')}. {scope}",
                          dict(first.data or {}, scope=scope))


def stated_threshold(literal: Any, default: float, exact: float, *, claimed: Any, hedged: bool = False,
                     unit_factor: float = 1.0, literal_factor: float = 1.0, actual: Any = None,
                     judged: Any = None, rounding: Optional[float] = None) -> Tuple[float, Dict[str, Any]]:
    """THE ONE RULE'S TEST, for every reader of a stated literal: the threshold, and what to record about it.

    A literal that states the number claimed (literal_is_claim) sets the window: stated_window's, or `exact` (float
    noise only) when a one-figure claim carries no hedge, and it replaces `default`. A literal that is not the claim's
    own, or cannot be read, can only narrow: the threshold is the smaller of `default` and what the literal earned
    with no hedge, because a hedge widens only a literal that passed. `unit_factor` scales the window into the computed
    unit; `literal_factor` takes the literal into the claim's unit for the test. They differ where a claim is converted
    after it is read: physical_constants tests the claim as written, then judges it in the constant's unit.

    `actual` is the recomputed value. With it, a claim the window would refute by less than the engine's own rounding
    is held instead (held_to_rounding). `judged` is the claimed value as it will be compared with `actual`, where
    that is not `claimed` (a claim converted after it is read); `rounding` is the check's own allowance, where its
    formula loses more than the plain ones do."""
    own = literal_is_claim(literal, claimed, literal_factor)
    window = stated_window(literal, hedged and own, unit_factor)
    sp = stated_precision(literal)
    earned = window if window is not None else exact
    info = {"stated_literal": str(literal), "stated_sigfigs": sp[0] if sp else None, "hedged": hedged and own,
            "stated_window": window if window is not None else 0.0,
            "rule": ("half a unit in the last stated place (two or more figures); a hedge word doubles it and "
                     "grants it to a one-figure claim; nothing else widens it")}
    judged = claimed if judged is None else judged
    if own:
        return held_to_rounding(earned, info, actual, judged, rounding)
    asked = stated_window(literal, hedged, unit_factor)
    return held_to_rounding(min(default, earned), dict(info, literal_not_the_claim=True,
                                                       literal_asked=asked if asked is not None else exact),
                            actual, judged, rounding)


def window_for(spec: Dict[str, Any], literal_key: str, default: float, unit_factor: float = 1.0,
               actual: Optional[float] = None, *, claimed: Any, literal_factor: float = 1.0,
               judged: Any = None, rounding: Optional[float] = None) -> Tuple[float, Dict[str, Any]]:
    """The threshold a verifier compares against, and what to record about it. No literal in the spec (the
    structured form): the verifier's own `default`, and nothing recorded. A literal (the plain-text form): the
    threshold stated_threshold gives it, against `claimed`, the value the claim states in its own unit. `hedged` rides
    in the spec beside the literal (audit.extract sets it when a hedge word precedes the number in the quote).
    `judged` and `rounding` are stated_threshold's: the claim as it will be compared with `actual`, and the check's
    own allowance for its rounding."""
    lit = spec.get(literal_key)
    if lit in (None, ""):
        return default, {}
    # THE WINDOW IS THE SCALE OF THE QUANTITY, NEVER A FLAT FLOOR (2026-11-27). This was
    # `1e-9 * max(1.0, abs(actual))`, a flat ABSOLUTE 1e-9 for anything below 1, and TEN verifiers take
    # their default from here - physical_constants and units among them, whose quantities live far below 1
    # in SI. So "the elementary charge is 0 coulombs" HELD on the live public door: a one-figure literal
    # earns no stated window and fell onto a floor eleven orders wider than the charge itself.
    exact = 1e-9 * abs(float(actual)) if actual is not None else 1e-9
    return stated_threshold(lit, default, exact, claimed=claimed, hedged=_exact_bool(spec.get("hedged"), "hedged", default=False),
                            unit_factor=unit_factor, literal_factor=literal_factor, actual=actual, judged=judged,
                            rounding=rounding)


def stated_tolerance_abs(literal: Any, unit_factor: float = 1.0) -> Optional[float]:
    """The absolute tolerance a claim EARNS from its own stated precision — half a unit in its last stated
    place, scaled to the verifier's unit by `unit_factor` (a claim in km/s judged in m/s: 1000) — or None
    when it earns none: an unreadable literal, or a single significant figure, so "3e8" or "300000000"
    never passes as the exact value. The claim's own literal is the ONLY thing that can widen a window;
    a caller never hands in a tolerance (cf. clamp_tol, which only ever tightens). (2026-10-07: "earth
    gravity is 9.81 m/s^2" was refused by a flat 1e-4 — right to every figure stated, called false.)"""
    sp = stated_precision(literal)
    if sp is None or sp[0] < 2:
        return None
    try:
        f = abs(float(unit_factor)) or 1.0
    except (TypeError, ValueError):
        f = 1.0
    return sp[1] * f


# A rule is (requirement, verify_fn). requirement is EITHER a sequence of keys that must ALL
# be present in the artifact, OR a callable(artifact)->bool for irregular conditions (or/
# is-not-None/non-empty). verify_fn is callable(artifact)->VerifierResult.
Requirement = Union[Sequence[str], Callable[[Dict[str, Any]], bool]]
Rule = Tuple[Requirement, Callable[[Dict[str, Any]], "VerifierResult"]]


def dispatch(packet: Dict[str, Any], artifact_key: str, rules: Iterable[Rule], *,
             domain: str, none_reason: str = "") -> List["VerifierResult"]:
    """Declarative run() driver — read ONE artifact, fire each matching rule, and apply
    UNIFORM present-vs-null handling: an absent artifact OR no rule firing yields exactly one
    na(domain, ...). This is behaviour-identical to the hand-written pattern

        art = packet.get(KEY) or {}
        if <keys present>: results.append(fn(art))   # for each rule
        if not results: results.append(na(domain, ...))

    but declarative and consistent, so every verifier reports "nothing applicable" the same
    way and a new check is one line in a rules table. A requirement is a tuple of required
    keys (ALL must be present) or a callable(artifact)->bool for or/is-not-None conditions.

    The one decline says which it was. An absent artifact gives `none_reason`; an artifact that is given but fires
    no rule names the fields it was given, since "no artifacts present" would be false of it and the step's
    detail now carries this reason (derivation._reduce_domain_results)."""
    art = packet.get(artifact_key) or {}
    out: List["VerifierResult"] = []
    for req, fn in rules:
        fires = req(art) if callable(req) else all(k in art for k in req)
        if fires:
            out.append(fn(art))
    if not out:
        if isinstance(art, dict) and art:
            given = ", ".join(sorted(str(k) for k in art))
            given = given if len(given) <= 160 else given[:159] + "…"
            out.append(na(domain, f"{artifact_key} is given, but no check here has every field it needs "
                                  f"(given: {given})"))
        else:
            out.append(na(domain, none_reason or f"no {artifact_key} artifacts present"))
    return out
