"""Unit-conversion verifier.

Checks a CLAIMED conversion equality — "1 mile is 1.609 kilometers", "500 mg is 0.5 grams",
"100 degrees fahrenheit is 37.78 celsius" — against exact SI / US conversion factors. It VERIFIES,
it never generates: given both sides of the claim it confirms or refutes; it does not answer an open
"convert X to Y" (that is the compute route). The factor table is the ONE in ``compute._UNITS``
(single source of truth — a unit added there is checkable here for free), and temperature uses the
same affine forms as ``compute`` (a factor cannot express an offset scale).

CONV_VERIFY shape:
    {
      "from_value": 1, "from_unit": "mile",
      "to_value": 1.609, "to_unit": "km",
      "rel_tol": 1e-3,          # optional, default 1e-3 (a claim is usually a rounded figure)
    }

Discipline: only a SAME-DIMENSION claim is ever confirmed or refuted. A cross-dimension pair
("2 cups is 16 ounces" — volume vs the table's mass ounce) is declared NOT_APPLICABLE, never a
MISMATCH: "ounce" and friends are ambiguous (mass vs fluid), so we decline rather than risk telling
someone their true claim is false. An unknown unit is likewise NOT_APPLICABLE.

ANGLE (2026-12-07): an angle and a rate of turning are dimensions of their own (compute._PI_FACTORS), so
"1 radian is 57.2958 degrees" and "60 rpm is 1 Hz" hold, and "1 Hz is 1 rad/s" is refuted: a cycle is 2 pi rad
and the hertz counts cycles, which is what the SI Brochure says of them, though its base units write both as s^-1
(the verdict's source says so). Two bare degrees ("350 degrees is 177 degrees") are declined: the word is also a
temperature's, on scales the claim does not name.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..compute import _UNITS, _TEMP, _PI_FACTORS, _to_celsius, _from_celsius
from .base import VerifierResult, na, band, clamp_tol, dispatch
from . import product_law as _law  # one law behind every value that is a product of powers


def _u(s: Any) -> str:
    return str(s or "").strip().lower().rstrip(".")


# A conversion by factors is the product law: the value, times the factor of the unit it is in, over the factor of
# the unit it is claimed in (the two factors recorded under the names of the fields that chose them).
_CONVERSION = _law.Form(1, ("from_value", 1), ("from_unit", 1), ("to_unit", -1))
# Every factor of the table is its unit's definition written out in full (compute._UNITS), so exact arithmetic on
# the factors is the exact value, and every conversion by factors is opened again on the exact forms.

# An angle, or a rate of turning, has a factor of q * pi**n (compute._PI_FACTORS), which no double writes exactly. So
# its conversion is the same law with each factor in two parts: the ratio q, and pi itself where n is 1 (else 1).
# "1 rad = 57.2958 deg" is 1 * 1 / (1/180) * 1 / pi on the exact forms. One form for every pair, fixed here, so the
# lookup names the law each angle conversion records (schema.py reads it from this source).
_PI_CONVERSION = _law.Form(1, ("from_value", 1), ("from_unit", 1), ("to_unit", -1), ("from_unit_pi", 1),
                           ("to_unit_pi", -1))
_DEGREE = frozenset({"degree", "degrees", "deg"})   # also the word of a temperature, on any of its scales


def _pi_inputs(value: Any, fu: str, tu: str) -> Dict[str, Any]:
    (_, q1, n1), (_, q2, n2) = _PI_FACTORS[fu], _PI_FACTORS[tu]
    return {"from_value": value, "from_unit": q1, "to_unit": q2,
            "from_unit_pi": _law.PI if n1 else 1, "to_unit_pi": _law.PI if n2 else 1}


def verify_conversion(spec: Dict[str, Any]) -> VerifierResult:
    name = "units.conversion"
    fu, tu = _u(spec.get("from_unit")), _u(spec.get("to_unit"))
    fv_raw, tv_raw = spec.get("from_value"), spec.get("to_value")
    if not fu or not tu or fv_raw is None or tv_raw is None:
        return na(name)
    try:
        fv, tv = float(fv_raw), float(tv_raw)
    except (TypeError, ValueError):
        return na(name)
    rel_tol = clamp_tol(spec, "rel_tol", 1e-3)
    inputs: Optional[Dict[str, Any]] = None                 # the product law's, where the conversion is by factors
    form = _CONVERSION
    if fu in _DEGREE and tu in _DEGREE:     # "350 degrees is 177 degrees": two temperature scales, or no claim at all
        return na(name, f"two bare degrees ({fu}, {tu}) may be two temperature scales, not one angle")

    if fu in _TEMP or tu in _TEMP:
        if fu not in _TEMP or tu not in _TEMP:          # temperature vs non-temperature — decline
            return na(name, f"cannot convert between {fu} and {tu}")
        actual = _from_celsius(_to_celsius(fv, _TEMP[fu]), _TEMP[tu])
    else:
        a, b = _UNITS.get(fu), _UNITS.get(tu)
        if not a or not b:                              # a unit we don't carry — decline, not a finding
            return na(name, f"unit not in the table: {fu if not a else tu}")
        if a[0] != b[0]:                                # different dimensions — decline (ambiguous units)
            return na(name, f"{fu} and {tu} are different dimensions ({a[0]} vs {b[0]})")
        if fu in _PI_FACTORS and tu in _PI_FACTORS:
            form, inputs = _PI_CONVERSION, _pi_inputs(fv_raw, fu, tu)
        else:
            inputs = {"from_value": fv_raw, "from_unit": a[1], "to_unit": b[1]}
        actual = form.value(**inputs)

    flat = abs(actual) * rel_tol if actual != 0 else 1e-9
    # STATED PRECISION (2026-10-08): "1 mile is 1.6 km" is right to the two figures it states (1.60934). The
    # claimed literal, when the plain-text form hands it over, sets the window; a structured call stays at rel_tol.
    lit = spec.get("claimed_literal")

    def judged(rounding: Optional[float] = None, settled: bool = False) -> VerifierResult:
        threshold, info = flat, {}
        if lit not in (None, ""):
            from .base import window_for
            threshold, info = window_for(spec, "claimed_literal", flat, 1.0, actual, claimed=tv, rounding=rounding)
        if settled:                     # the exact forms hold the claim: the stated window, widened to admit it
            threshold, info = max(threshold, abs(actual - tv)), dict(info, settled_exactly=True)
        data = {"from_value": fv, "from_unit": fu, "to_unit": tu,
                "actual_value": actual, "claimed_value": tv, "rel_tol": rel_tol, **info,
                "source": "SI / US customary conversion factors"}
        if form is _PI_CONVERSION:
            data["source"] = _ANGLE_SOURCE
            data["shared_law"] = _law.law(value=_PI_CONVERSION)
        elif inputs is not None:
            data["shared_law"] = _law.law(value=_CONVERSION)
        return band(name, actual, tv, threshold, "value", data, unit=tu)

    if inputs is None:
        return judged()
    # THE DOUBLES' VERDICT ON A STATED CLAIM IS OPENED AGAIN ON THE EXACT FORMS (verifiers/product_law.py)
    return _law.opened_again(judged(), form, inputs, lit, spec.get("hedged"), tv, lambda: judged(0.0, True))


_ANGLE_SOURCE = ("angle as a dimension of its own, the radian its unit: a cycle (a turn, a revolution) is 2 pi rad "
                 "and the hertz one cycle per second, so 1 Hz = 2 pi rad/s (SI Brochure, 9th edition, 2019: Table 4 "
                 "notes (b) and (d), and pp. 136-137, where frequency and angular frequency differ by 2 pi; the SI's "
                 "base units write both as s^-1)")


_RULES = [
    (lambda cv: (cv.get("from_unit") and cv.get("to_unit")
                 and cv.get("from_value") is not None and cv.get("to_value") is not None),
     verify_conversion),
]


GOLDEN_PACKET_KEY = "CONV_VERIFY"
GOLDEN_FALSIFY_KEYS = ["to_value"]  # the claim here is to_value, not a 'claimed_'-prefixed field
GOLDEN_EXAMPLE = {"from_unit": "km", "to_unit": "m", "from_value": 1.0, "to_value": 1000.0}


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, "CONV_VERIFY", _RULES, domain="unit_conversion",
                    none_reason="no artifact provided")


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "convert", "conversion", "fahrenheit", "celsius", "kelvin", "metric", "gallons", "liters", "ounces",
    "kilograms", "miles", "kilometers", "cups", "tablespoons", "mile", "meters", "meter", "kilometer", "inch",
    "inches", "yard", "yards", "centimeter", "centimeters", "millimeter",
)
