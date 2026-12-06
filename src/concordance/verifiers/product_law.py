"""The product law, written once: value = k * x1**p1 * x2**p2 * ... , a constant times a product of powers.

A circle's area (pi r**2) and circumference (2 pi r), a sphere's volume (4/3 pi r**3) and surface (4 pi r**2), a
cylinder's volume (pi r**2 h), a cube's volume (s**3) and surface (6 s**2), a rectangle's area (l w), kinetic energy
(1/2 m v**2), the rule of 72 (72 / rate), an hourly wage from a salary (salary / hours) and a unit conversion
(value * from / to) are one law with different constants and powers.

A verifier that uses it writes each formula once, as a `Form`: its constant and its named factors with their powers.
The form then does three things. `value` gives the double the verifier always computed. `law` is what the verifier
records in its data under `shared_law`, so the trail and the sealed record name the law, the constant and the powers
that grounded the check. And `opened_again` takes the verdict the doubles gave on a claim written out in figures and
asks the exact forms the same question.

THE ARITHMETIC of `value` is exactly what each verifier computed before it was moved here: the constant first, then
each factor in the order listed, left to right. A power of 1 multiplies; a power above 1 is the power operator, then
a multiplication; a negative power divides. pi is math.pi and a fraction is its correctly rounded double (4/3 is
4.0 / 3.0). So a factor listed twice is two multiplications (pi * r * r) and one listed once with power 2 is r ** 2;
the two can differ in the last bit, and each check keeps the one it always had. Multiplying by the constant 1
changes no bit.

THE EXACT FORMS. `expression` writes the same product for verifiers/mathematics.py: pi as pi, a fraction as itself,
and every factor as the exact rational its shortest decimal writes (0.1 is 1/10, never the double nearest it). A
product of doubles is right to a few parts in 2**52, so against a flat window it needs no second look, and a claim
sent with no literal gets none. Against a claim stated in figures it does: past about 15 figures the doubles confirm
their own rounding written back, and at the very edge of a window they cannot tell which side the claim is on. So
where the claim's own literal sets the window, the exact forms are asked whether the claim lies within it, and where
they can tell, their answer stands, both ways. Where they cannot be asked (the optional math extra is not installed,
a factor is not a finite number, the literal carries a scale word) the doubles' verdict stands as it was.

Not a verifier (no run(), not registered): a shared library, like log_scale and scale_base.
"""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Any, Callable, Dict, Optional, Tuple

from ._integer import _exact_bool
from .base import VerifierResult, _literal_text, literal_is_claim, mismatch, stated_precision

FORM = "product_of_powers"
LAW = "value = k * x1**p1 * x2**p2 * ..."


class _Pi:
    def __repr__(self) -> str:
        return "pi"


PI = _Pi()                              # the one constant that is not a number: math.pi in doubles, pi exactly


def _double(x: Any) -> float:
    return math.pi if x is PI else float(x)


def _exactly(x: Any) -> Optional[str]:
    """One constant or factor for the exact forms: pi, a whole number, or the ratio of two whole numbers. A number
    sent as text is the rational its text writes; a double is the one its shortest decimal writes."""
    if x is PI:
        return "pi"
    if isinstance(x, bool):
        return None
    try:
        q = (Fraction(x.strip()) if isinstance(x, str) else x if isinstance(x, (int, Fraction))
             else Fraction(repr(float(x))))
    except (TypeError, ValueError, OverflowError, ZeroDivisionError):
        return None                     # nan, an infinity, or not a number at all
    q = Fraction(q)
    return str(q.numerator) if q.denominator == 1 and q >= 0 else f"({q.numerator}/{q.denominator})"


class Form:
    """One formula of the law: a constant, then its factors in the order the arithmetic takes them, each a name and
    a power. `Form(PI, ("radius", 1), ("radius", 1))` is pi * r * r; `(PI, 1)` among the factors is pi itself."""

    def __init__(self, k: Any, *factors: Tuple[Any, int]) -> None:
        self.k, self.factors = k, tuple(factors)

    def value(self, **inputs: Any) -> float:
        """k times each factor to its power, left to right; a negative power divides."""
        acc = _double(self.k)
        for name, p in self.factors:
            f = _double(PI if name is PI else inputs[name])
            if p < 0:
                acc = acc / (f if p == -1 else f ** -p)
            else:
                acc = acc * (f if p == 1 else f ** p)
        return acc

    def expression(self, **inputs: Any) -> Optional[str]:
        """The product as the exact forms read it, each power written out as that many multiplications or divisions
        (no power operator, so no limit on a power applies); None when a factor is not a finite number."""
        out = _exactly(self.k)
        for name, p in self.factors:
            e = _exactly(PI if name is PI else inputs.get(name))
            if out is None or e is None:
                return None
            out += ("/" if p < 0 else "*").join([""] + [e] * abs(p))
        return out

    def record(self) -> Dict[str, Any]:
        """The constant with pi folded in, and each named factor's power, a factor listed twice counted twice."""
        k = "pi" if self.k is PI else None
        if k is None:
            q = Fraction(self.k)
            k = "" if q == 1 else str(q.numerator) if q.denominator == 1 else f"{q.numerator}/{q.denominator}"
        powers: Dict[str, int] = {}
        for name, p in self.factors:
            if name is PI:
                k = f"{k}*pi" if k else "pi"
            else:
                powers[str(name)] = powers.get(str(name), 0) + p
        return {"k": k or "1", "powers": powers}


def law(**of: Form) -> Dict[str, Any]:
    """What a verifier records beside its values: the law, and for each value it computes by it the constant and
    the power of each named input (`law(area=AREA, circumference=CIRCUMFERENCE)`)."""
    return {"form": FORM, "law": LAW, "of": {what: form.record() for what, form in of.items()}}


def opened_again(first: VerifierResult, form: Form, inputs: Dict[str, Any], literal: Any, hedged: Any, claimed: Any,
                 settled: Callable[[], VerifierResult], *, literal_factor: float = 1.0) -> VerifierResult:
    """THE DOUBLES' VERDICT, OPENED AGAIN ON THE EXACT FORMS. `first` is the check's band in doubles, at the window
    its stated literal earned. `literal` is the claim as it was written and `hedged` the hedge beside it; they count
    only when the literal states the number claimed (base.literal_is_claim), as for the window itself.

    The exact forms are asked the question the doubles answered: does the claim lie within the window its figures
    earn (mathematics._within_exactly), or, for one figure with no hedge, within the float-noise window such a claim
    is judged at (mathematics._close_exactly, 1e-9 of the value). Then:
      * they say no and the doubles confirmed it: the claim is refuted, with the exact value and how many of its
        figures are right, and no band, because nothing was measured in doubles. This is the double's own rounding
        written back to 17 figures, or a claim held only by the allowance for the engine's rounding;
      * they say yes and the doubles refuted it, or held it only by that allowance: `settled()` is returned, the
        check's own band rebuilt at the stated window with no allowance, widened to admit the claim and marked
        `settled_exactly`, so the confirmation no longer says the claim was not checked more closely;
      * they agree with the doubles, or cannot tell: `first`, untouched.
    A scale word on the literal (`literal_factor` other than 1) is not read here, and `first` stands."""
    if first.status not in ("CONFIRMED", "MISMATCH") or literal in (None, "") or literal_factor != 1.0:
        return first
    if not literal_is_claim(literal, claimed):
        return first
    text, expr = _literal_text(literal), form.expression(**inputs)
    sp = stated_precision(text)
    if expr is None or sp is None:
        return first
    from . import mathematics as _m     # the exact forms: without the optional math extra they answer None
    hedge = _exact_bool(hedged, "hedged", default=False)
    stated = sp[0] >= 2 or hedge
    inside = (_m._within_exactly(expr, [], text, hedge) if stated
              else _m._close_exactly(expr, [], text, 1e-9, of_actual=True))
    was = (first.data or {}).get("band") or {}
    allowed = bool(was.get("rounding"))                 # held only by the allowance for the engine's own rounding
    if inside is None or (inside and first.status == "CONFIRMED" and not allowed):
        return first
    if inside:
        return settled()
    if first.status == "MISMATCH":
        return first
    data = {key: v for key, v in (first.data or {}).items() if key not in ("band", "counterexample")}
    # the value is shown two figures past what the claim states, so a claim of more than twenty is seen to miss
    shown = _m._exact_text(expr, [], sp[0] + 2)
    right = _m._figures_right(expr, [], text) if stated else None
    data.update({"settled_exactly": True, "doubles_agree": not allowed})
    if shown is not None:
        data["exact_value"] = shown
    if right is not None:
        data["figures_right"] = right
    what = was.get("what", "the value")
    lead = (f"{what} = {shown} on the exact forms, at 60 digits" if shown is not None
            else f"{what} was settled on the exact forms, at 60 digits")
    why = (f"the claim {literal} is outside {_m._earned(sp[0], hedge)}"
           + (f" (it is right to {right})" if right is not None else "") if stated
           else f"the claim {literal} is not that value, and one stated figure earns no window")
    doubles = (f"The doubles give {was.get('actual')!r}, too near the edge of that window to tell." if allowed
               else f"The doubles give {was.get('actual')!r} and agree with the claim only through their own "
                    "rounding.")
    return mismatch(first.name, f"{lead}; {why}. {doubles}", data)


__all__ = ["FORM", "LAW", "PI", "Form", "law", "opened_again"]
