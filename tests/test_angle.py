"""ANGLE IN THE UNIT DOOR (2026-12-07, plan D3): an angle and a rate of turning are dimensions of their own.

The conversion check carried length, mass, volume and time, and no angle: "1 radian is 57.2958 degrees", "60 rpm is
1 Hz" and "1 Hz is 1 rad/s" were all declined. The trap in adding them is the SI's own algebra: its base units write
the radian as 1 and so both the hertz and the radian per second as s^-1, and "1 Hz = 1 rad/s" would hold, an error of
2 pi. Here a cycle is 2 pi rad and the hertz counts cycles, as the SI Brochure (9th edition, 2019) says of them in
Table 4's notes (b) and (d) and on pp. 136-137, so that claim is refuted and the verdict says why.

Pinned: each factor is q * pi**n exactly, and its double is the one compute writes; the three claims of the want and
their neighbours, against 60-digit truth; a claim is opened again with pi itself; two bare degrees, which may be two
temperature scales, are declined, and so is an angle against a time; the plain-text door and the compute door; the
unit a check records ("deg", "Hz") is the one a caller writes out ("degrees", "hertz"), so no bind is refused on a
spelling; and the dimensional algebra still has no radian, so Hz and rad/s never meet there as s^-1.
"""
from __future__ import annotations

import math
from decimal import Decimal, getcontext
from fractions import Fraction

import pytest

from concordance_core import audit, compute
from concordance_core.compute import _PI_FACTORS, _TEMP, _UNITS
from concordance_core.config import EngineConfig
from concordance_core.verifiers import si_units, units

getcontext().prec = 60
PI = Decimal("3.14159265358979323846264338327950288419716939937510582097494")


def _truth(value, fu: str, tu: str) -> Decimal:
    (_, q1, n1), (_, q2, n2) = _PI_FACTORS[fu], _PI_FACTORS[tu]
    q = Fraction(q1) / Fraction(q2)
    return Decimal(str(value)) * Decimal(q.numerator) / Decimal(q.denominator) * PI ** (n1 - n2)


def _check(fv, fu, tv, tu, literal=None):
    spec = {"from_value": fv, "from_unit": fu, "to_value": tv, "to_unit": tu}
    if literal is not None:
        spec["claimed_literal"] = literal
    return units.verify_conversion(spec)


def test_each_factor_is_q_times_a_power_of_pi_and_its_double_is_the_one_compute_writes():
    assert {dim for dim, _, _ in _PI_FACTORS.values()} == {"A", "A/T"}
    for spelling, (dim, q, n) in _PI_FACTORS.items():
        assert isinstance(q, Fraction) and n in (0, 1), spelling
        assert _UNITS[spelling] == (dim, math.pi ** n * q.numerator / q.denominator), spelling
        assert spelling not in _TEMP and spelling == spelling.lower().strip()
    assert _UNITS["degree"][1] == math.pi / 180 and _UNITS["hz"][1] == 2 * math.pi
    assert _UNITS["min"] == ("T", 60.0) and _UNITS["second"] == ("T", 1.0)       # time keeps its own words
    for absent in ("rev", "revs", "rps", "grad", "circle"):                     # Revelation, requests, a gradient
        assert absent not in _UNITS


@pytest.mark.parametrize("fv, fu, tu", [
    (1, "radian", "degrees"), (1, "hertz", "rad/s"), (60, "rpm", "hz"), (60, "rpm", "rad/s"), (180, "degrees", "rad"),
    (1, "turn", "radians"), (1, "degree", "arcminutes"), (1, "degree", "arcseconds"), (100, "gradians", "degrees"),
    (90, "deg/s", "rpm"), (1, "radians per second", "rpm"), (3, "revolutions per minute", "cycles per second"),
])
def test_a_true_value_holds_and_one_wrong_in_its_last_figure_is_refuted(fv, fu, tu):
    truth = _truth(fv, fu, tu)
    for figures in (4, 6, 9, 12, 15):
        text = f"{truth:.{figures}g}" if truth else "0"
        assert _check(fv, fu, float(text), tu, text).status == "CONFIRMED", (fu, tu, text)
        last = Decimal(text).as_tuple().exponent
        wrong = str(Decimal(text) + 2 * Decimal(10) ** (last if last < 0 else 0))
        assert _check(fv, fu, float(wrong), tu, wrong).status == "MISMATCH", (fu, tu, wrong)


def test_the_three_claims_of_the_want():
    r = _check(1, "hz", 1, "rad/s", "1")
    assert r.status == "MISMATCH" and abs(r.data["actual_value"] - 2 * math.pi) < 1e-12
    assert "SI Brochure" in r.data["source"] and "2 pi rad" in r.data["source"] and "s^-1" in r.data["source"]
    assert _check(60, "rpm", 1, "hz", "1").status == "CONFIRMED"
    assert _check(60, "rpm", 6.2832, "rad/s", "6.2832").status == "CONFIRMED"
    assert _check(1, "rad", 57.2958, "deg", "57.2958").status == "CONFIRMED"
    assert _check(60, "rpm", 1, "rad/s", "1").status == "MISMATCH"


def test_the_law_is_one_form_with_pi_as_a_factor_of_its_own():
    of = lambda r: r.data["shared_law"]["of"]["value"]                         # noqa: E731
    angle = {"k": "1", "powers": {"from_value": 1, "from_unit": 1, "to_unit": -1, "from_unit_pi": 1, "to_unit_pi": -1}}
    for fv, fu, tv, tu in ((1, "degree", 0.0174533, "radian"), (1, "radian", 57.2958, "degree"), (60, "rpm", 1, "hz")):
        assert of(_check(fv, fu, tv, tu)) == angle
    assert of(_check(1, "mile", 1.609344, "km")) == {"k": "1", "powers": {"from_value": 1, "from_unit": 1, "to_unit": -1}}
    # the exact text: the ratio q of each unit, and pi itself where its factor has one
    assert units._PI_CONVERSION.expression(**units._pi_inputs(1, "radian", "degree")) == "1*1*1/(1/180)*1/pi"
    assert units._PI_CONVERSION.expression(**units._pi_inputs(60, "rpm", "hz")) == "1*60*(1/30)/2*pi/pi"


def test_a_claim_is_opened_again_with_pi_itself():
    assert _check(1, "turn", 6.283185307179586, "radians", "6.283185307179586").status == "CONFIRMED"
    r = _check(1, "turn", 6.283185307179587, "radians", "6.283185307179587")      # 2 pi = 6.2831853071795864769...
    assert r.status == "MISMATCH" and r.data["exact_value"] == "6.2831853071795864769"
    assert r.data.get("settled_exactly") is True


@pytest.mark.parametrize("fu, tu", [("degrees", "degrees"), ("deg", "degree"), ("degree", "deg")])
def test_two_bare_degrees_are_declined_for_they_may_be_two_temperature_scales(fu, tu):
    r = _check(350, fu, 177, tu, "177")
    assert r.status == "NOT_APPLICABLE" and "temperature" in r.detail
    assert _check(1, fu, 1, tu, "1").status == "NOT_APPLICABLE"          # declined even where it would hold


@pytest.mark.parametrize("fu, tu", [("radian", "seconds"), ("hz", "seconds"), ("degrees", "celsius"),
                                    ("fahrenheit", "degrees"), ("rpm", "minutes"), ("turn", "meter")])
def test_an_angle_against_another_kind_of_quantity_is_declined(fu, tu):
    assert _check(1, fu, 1, tu, "1").status == "NOT_APPLICABLE"


@pytest.mark.parametrize("text, verdict", [
    ("1 radian is 57.2958 degrees", "HOLDS"),
    ("1 Hz is 1 rad/s", "BROKEN"),
    ("60 rpm is 1 Hz", "HOLDS"),
    ("60 rpm = 6.2832 rad/s", "HOLDS"),
    ("there are 60 arcminutes in a degree", "HOLDS"),
    ("there are 360 degrees in a turn", "HOLDS"),
    ("350 degrees is 177 degrees", "INCOMPLETE"),
    ("100 degrees fahrenheit is 37.78 degrees celsius", "HOLDS"),          # the temperature claim reads as it did
])
def test_the_plain_text_door(text, verdict):
    assert audit.audit(text, EngineConfig(), seal=False)["verdict"] == verdict


def test_the_compute_door():
    assert compute.answer("convert 90 degrees to radians") == "90 degrees = 1.5708 radians"
    assert compute.answer("how many degrees in a radian") == "1 radian = 57.2958 degrees"
    assert compute.answer("convert 60 rpm to hz") == "60 rpm = 1 hz"
    assert compute.answer("convert 100 degrees to fahrenheit") is None
    assert compute.answer("100 fahrenheit in celsius") == "100 °F = 37.78 °C"


def test_the_unit_a_check_records_is_the_one_a_caller_writes_out():
    named = {spelling: si_units.unit_named(spelling, _UNITS) for spelling in _PI_FACTORS}
    for spelling in ("radian", "radians", "rad"):
        assert named[spelling] == si_units.unit_named("rad") == "rad"
    for spelling in ("degree", "degrees", "deg"):
        assert named[spelling] == si_units.unit_named("deg") == si_units.unit_named("°") == "deg"
    for spelling in ("hz", "hertz", "cycles per second", "rev/s"):
        assert named[spelling] == si_units.unit_named("Hz") == "Hz"
    for spelling in ("rad/s", "radians per second"):
        assert named[spelling] == si_units.unit_named("rad/s") == "rad/s"
    assert si_units.conversion_between("Hz", "rad/s", _UNITS) == {"from_unit": "hz", "to_unit": "rad/s"}
    assert si_units.conversion_between("deg", "rad", _UNITS) == {"from_unit": "degree", "to_unit": "radian"}
    assert si_units.conversion_between("Hz", "s", _UNITS) is None


def test_the_dimensional_algebra_still_has_no_radian():
    """si_units.parse is the algebra the constants verifier uses. It knows Hz as s^-1 and no radian, so rad/s is no
    unit there and the two never meet as s^-1. Teaching it the radian as 1 would open the 2 pi trap this file shuts."""
    assert si_units.parse("Hz") == ({"s": -1}, 1.0)
    assert si_units.parse("rad") is None and si_units.parse("rad/s") is None
