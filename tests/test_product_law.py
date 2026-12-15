"""ONE LAW, MANY CONSTANTS: value = k * x1**p1 * x2**p2 * ..., written once in verifiers/product_law.py (2026-12-04).

Twelve values in nine checks were the same law written out separately: a circle's area and circumference, a sphere's
volume and surface, a cylinder's volume, a cube's volume and surface, a rectangle's area, kinetic energy, the rule of
72, an hourly wage from a salary, and a unit conversion by factors. Each now takes its double from one written form,
records the law with its own constant and powers (`shared_law`), and has the verdict the doubles gave on a claim
stated in figures opened again on the exact forms.

Pinned here: the form's double is the old formula's bit for bit; every check names the law with its own constant and
powers, and the seal and the trail carry it; a claim sent with no literal is never asked of the exact forms; a true
value written to any number of figures holds and one wrong in its last figure is refuted (truth from 60-digit
decimals, never from a check); the double's own rounding written back is refuted with the exact value and how many of
its figures are right; a claim at the very edge of its window is settled, not held by an allowance; and where the
exact forms cannot be asked the doubles' verdict stands as it was.
"""
from __future__ import annotations

import math
import os
import random
import subprocess
import sys
from decimal import ROUND_HALF_EVEN, Decimal, getcontext
from fractions import Fraction
from pathlib import Path

import pytest

from concordance_core import receipts
from concordance_core.compute import _UNITS
from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import economics, geometry, labor, mathematics, physics, units
from concordance_core.verifiers import product_law as PL
from concordance_core.verifiers.base import band, confirm, error, mismatch

ROOT = Path(__file__).resolve().parents[1]
getcontext().prec = 60
PI = Decimal("3.14159265358979323846264338327950288419716939937510582097494")
LAW = {"form": "product_of_powers", "law": "value = k * x1**p1 * x2**p2 * ..."}


def _of(**of):
    return dict(LAW, of=of)


def D(x) -> Decimal:
    return Decimal(repr(x)) if isinstance(x, float) else Decimal(str(x))


# name, the check, its fixed fields, the claim's key, its literal's key, the truth (60-digit decimals), the old
# formula (doubles, as each check wrote it before the law), the form, and the record the check must make
def _family(name, call, fields, claim, written, truth, old, form, record, what):
    return pytest.param(call, fields, claim, written, truth, old, form, record, what, id=name)


FAMILIES = [
    _family("circle area", geometry.verify_circle_properties, ("circle_radius",), "claimed_circle_area",
            "claimed_circle_area_as_written", lambda r: PI * r * r, lambda r: math.pi * r * r, geometry._CIRCLE_AREA,
            _of(area={"k": "pi", "powers": {"circle_radius": 2}},
                circumference={"k": "2*pi", "powers": {"circle_radius": 1}}), "area"),
    _family("circle circumference", geometry.verify_circle_properties, ("circle_radius",),
            "claimed_circle_circumference", "claimed_circle_circumference_as_written", lambda r: 2 * PI * r,
            lambda r: 2.0 * math.pi * r, geometry._CIRCLE_CIRCUMFERENCE,
            _of(area={"k": "pi", "powers": {"circle_radius": 2}},
                circumference={"k": "2*pi", "powers": {"circle_radius": 1}}), "circumference"),
    _family("rectangle area", geometry.verify_rectangle_properties, ("rect_length", "rect_width"), "claimed_rect_area",
            "claimed_rect_area_as_written", lambda a, b: a * b, lambda a, b: a * b, geometry._RECT_AREA,
            _of(area={"k": "1", "powers": {"rect_length": 1, "rect_width": 1}}), "area"),
    _family("sphere volume", geometry.verify_sphere_properties, ("sphere_radius",), "claimed_sphere_volume",
            "claimed_sphere_volume_as_written", lambda r: Decimal(4) / 3 * PI * r ** 3,
            lambda r: (4.0 / 3.0) * math.pi * r**3, geometry._SPHERE_VOLUME,
            _of(volume={"k": "4/3*pi", "powers": {"sphere_radius": 3}},
                surface_area={"k": "4*pi", "powers": {"sphere_radius": 2}}), "volume"),
    _family("sphere surface", geometry.verify_sphere_properties, ("sphere_radius",), "claimed_sphere_surface_area",
            "claimed_sphere_surface_area_as_written", lambda r: 4 * PI * r * r, lambda r: 4.0 * math.pi * r**2,
            geometry._SPHERE_AREA,
            _of(volume={"k": "4/3*pi", "powers": {"sphere_radius": 3}},
                surface_area={"k": "4*pi", "powers": {"sphere_radius": 2}}), "surface_area"),
    _family("cylinder volume", geometry.verify_cylinder_properties, ("cyl_radius", "cyl_height"), "claimed_cyl_volume",
            "claimed_cyl_volume_as_written", lambda r, h: PI * r * r * h, lambda r, h: math.pi * r**2 * h,
            geometry._CYLINDER_VOLUME, _of(volume={"k": "pi", "powers": {"cyl_radius": 2, "cyl_height": 1}}), "volume"),
    _family("cube volume", geometry.verify_cube_properties, ("cube_side",), "claimed_cube_volume",
            "claimed_cube_volume_as_written", lambda s: s ** 3, lambda s: s**3, geometry._CUBE_VOLUME,
            _of(volume={"k": "1", "powers": {"cube_side": 3}}, surface_area={"k": "6", "powers": {"cube_side": 2}}),
            "volume"),
    _family("cube surface", geometry.verify_cube_properties, ("cube_side",), "claimed_cube_surface_area",
            "claimed_cube_surface_area_as_written", lambda s: 6 * s * s, lambda s: 6.0 * s**2, geometry._CUBE_AREA,
            _of(volume={"k": "1", "powers": {"cube_side": 3}}, surface_area={"k": "6", "powers": {"cube_side": 2}}),
            "surface_area"),
    _family("kinetic energy", physics.verify_kinetic_energy_basic, ("mass_kg", "velocity_m_per_s"),
            "claimed_kinetic_energy_J", "claimed_kinetic_energy_as_written", lambda m, v: m * v * v / 2,
            lambda m, v: 0.5 * m * v * v, physics._KINETIC_ENERGY,
            _of(kinetic_energy_J={"k": "1/2", "powers": {"mass_kg": 1, "velocity_m_per_s": 2}}), "kinetic_energy_J"),
    _family("rule of 72", economics.verify_rule_of_72, ("rate_percent",), "claimed_doubling_years",
            "claimed_doubling_years_as_written", lambda r: Decimal(72) / r, lambda r: 72.0 / r, economics._RULE_OF_72,
            _of(doubling_years={"k": "72", "powers": {"rate_percent": -1}}), "doubling_years"),
    _family("hourly wage", labor.verify_annual_to_hourly, ("annual_salary", "annual_hours"), "claimed_hourly_equivalent",
            "claimed_hourly_as_written", lambda a, h: a / h, lambda a, h: a / h, labor._HOURLY,
            _of(hourly={"k": "1", "powers": {"annual_salary": 1, "annual_hours": -1}}), "hourly"),
]
CONVERSION = _of(value={"k": "1", "powers": {"from_value": 1, "from_unit": 1, "to_unit": -1}})


@pytest.fixture
def the_formula_alone(monkeypatch):
    """THE FORMULA'S RANGE (2026-12-06, verifiers.base.held_in_range) set aside. The tests that take it pin the product
    law's own arithmetic: the formula's value, at any depth, judged on the exact forms. Two of the checks now hold a
    verdict only where a fuller law gives the same one, the relativistic kinetic energy and the doubling time
    compounding once a period, and those part from the formula in the twelfth figure at 30 m/s and in the second at a
    few percent. That the range is in force is pinned by test_the_formula_s_range_is_in_force_where_a_fuller_law_is."""
    def alone(first, *args, **kwargs):
        return first

    monkeypatch.setattr(physics, "held_in_range", alone)
    monkeypatch.setattr(economics, "held_in_range", alone)


def _inputs(rng, fields):
    return [Decimal(str(round(rng.uniform(0.5, 60), rng.choice((1, 2, 3))))) for _ in fields]


def _written(value: Decimal, figures: int) -> str:
    """The value rounded to that many significant figures, as a plain decimal."""
    place = value.adjusted() - figures + 1
    return format(value.quantize(Decimal(1).scaleb(place), rounding=ROUND_HALF_EVEN), "f")


def _moved(text: str, units: int) -> str:
    """The same text with its last written figure moved by that many units of its place."""
    d = Decimal(text)
    return format(d + units * Decimal(1).scaleb(d.as_tuple().exponent), "f")


def _ask(call, fields, values, claim, written, literal, **more):
    spec = {f: float(v) for f, v in zip(fields, values)}
    spec.update({claim: float(literal), written: literal}, **more)
    return call(spec)


def _true(truth: Decimal, literal: str, hedged: bool = False) -> bool:
    d = Decimal(literal)
    half = Decimal(1).scaleb(d.as_tuple().exponent) / 2
    return abs(d - truth) <= (2 * half if hedged else half)


# ---------------------------------------------------------------- the form: its double, its record, its exact text
@pytest.mark.parametrize("call, fields, claim, written, truth, old, form, record, what", FAMILIES)
def test_the_form_gives_the_double_the_old_formula_gave_bit_for_bit(call, fields, claim, written, truth, old, form,
                                                                    record, what):
    rng = random.Random(20261204)
    names = [n for n, _p in form.factors if n is not PL.PI]
    names = list(dict.fromkeys(names))
    assert names == list(fields)
    for _ in range(600):
        xs = [rng.choice((1, -1)) * 10 ** rng.uniform(-40, 40) if rng.random() < 0.5 else round(rng.uniform(0, 99), 3)
              for _ in fields]
        if 0.0 in xs and any(p < 0 for _n, p in form.factors):
            continue
        assert form.value(**dict(zip(fields, xs))).hex() == old(*xs).hex()
        assert form.value(**{f: repr(x) for f, x in zip(fields, xs)}).hex() == old(*xs).hex()      # sent as text
    # x ** 2 is not x * x for about one double in two thousand (985 of 2,000,000 here, 2026-12-04), and 600 draws
    # seldom meet one: where the formula raised to a power, some are found, and the form is held to them too
    raised = {n: p for n, p in form.factors if n is not PL.PI and p > 1}
    hard = []
    for _ in range(1_000_000 if raised else 0):
        x = rng.uniform(0.001, 999)
        if all(x ** p != math.prod([x] * p) for p in raised.values()):
            hard.append(x)
        if len(hard) == 8:
            break
    assert len(hard) == (8 if raised else 0)
    for x in hard:
        xs = [x if f in raised else round(rng.uniform(0.5, 99), 3) for f in fields]
        assert form.value(**dict(zip(fields, xs))).hex() == old(*xs).hex()


def test_the_formula_s_range_is_in_force_where_a_fuller_law_is():
    """Without the fixture above. The classical energy of 2 kg at 30 m/s, written to fifteen figures, is the formula's
    value and not the energy: the relativistic one is larger by 6.75e-12 J, beyond the half unit of 5e-13 the claim
    states, so no verdict, and why; to ten figures the two agree and it holds. At 3% the rule's value, judged to within
    the flat half year, is not the doubling time compounding once a period (23.45 years); at 8% the two agree."""
    def energy(text):
        return physics.verify_kinetic_energy_basic({"mass_kg": 2.0, "velocity_m_per_s": 30.0,
                                                    "claimed_kinetic_energy_J": float(text),
                                                    "claimed_kinetic_energy_as_written": text})
    deep = energy("900.000000000000")
    assert deep.status == "NOT_APPLICABLE" and deep.data["outside_range"]["formula"] == "KE = ½ m v²"
    assert "gives 900.00000000001 J" in deep.detail and energy("900.0000000").status == "CONFIRMED"
    rule = economics.verify_rule_of_72({"rate_percent": 3, "claimed_doubling_years": 24.0})
    assert rule.status == "NOT_APPLICABLE" and "compounding once a period gives 23.4498 years" in rule.detail
    assert economics.verify_rule_of_72({"rate_percent": 8, "claimed_doubling_years": 9.0,
                                        "claimed_doubling_years_as_written": "9.0"}).status == "CONFIRMED"


def test_the_conversion_form_is_the_arithmetic_it_was_bit_for_bit():
    rng = random.Random(7)
    factors = sorted({row[1] for row in _UNITS.values()})
    for _ in range(600):
        v, a, b = 10 ** rng.uniform(-9, 9), rng.choice(factors), rng.choice(factors)
        assert units._CONVERSION.value(from_value=v, from_unit=a, to_unit=b).hex() == (v * a / b).hex()


def test_a_form_past_a_double_fails_as_its_formula_did():
    with pytest.raises(OverflowError):
        geometry._CUBE_VOLUME.value(cube_side=1e200)                    # 1e200 ** 3 raised, and still does
    for form, of in ((geometry._CUBE_AREA, "cube_side"), (geometry._SPHERE_AREA, "sphere_radius"),
                     (geometry._CYLINDER_VOLUME, "cyl_radius")):
        with pytest.raises(OverflowError):                              # and so did 1e200 ** 2
            form.value(**{of: 1e200, "cyl_height": 1.0} if of == "cyl_radius" else {of: 1e200})
    assert geometry._CIRCLE_AREA.value(circle_radius=1e200) == math.inf  # pi * r * r overflowed to inf, and still does


def test_the_record_folds_pi_into_the_constant_and_adds_a_repeated_factor():
    assert PL.Form(1).record() == {"k": "1", "powers": {}}
    assert PL.Form(PL.PI, ("r", 1), ("r", 1)).record() == {"k": "pi", "powers": {"r": 2}}
    assert PL.Form(Fraction(4, 3), (PL.PI, 1), ("r", 3)).record() == {"k": "4/3*pi", "powers": {"r": 3}}
    assert PL.Form(72, ("rate", -1)).record() == {"k": "72", "powers": {"rate": -1}}
    assert PL.Form(1, (PL.PI, 1)).record() == {"k": "pi", "powers": {}}
    assert PL.law(a=PL.Form(6, ("s", 2))) == _of(a={"k": "6", "powers": {"s": 2}})
    assert repr(PL.PI) == "pi"


@pytest.mark.parametrize("form, inputs, text", [
    (PL.Form(PL.PI, ("r", 1), ("r", 1)), {"r": 0.1}, "pi*(1/10)*(1/10)"),
    (PL.Form(PL.PI, ("r", 1), ("r", 1)), {"r": 3}, "pi*3*3"),
    (PL.Form(Fraction(4, 3), (PL.PI, 1), ("r", 3)), {"r": 2.5}, "(4/3)*pi*(5/2)*(5/2)*(5/2)"),
    (PL.Form(72, ("rate", -1)), {"rate": 7}, "72/7"),
    (PL.Form(1, ("a", 1), ("h", -2)), {"a": "0.5", "h": 4.0}, "1*(1/2)/4/4"),
    (PL.Form(1, ("a", 1)), {"a": -3}, "1*(-3/1)"),
    (PL.Form(1, ("a", 1)), {"a": " 1e3 "}, "1*1000"),
    (PL.Form(1, ("a", 1)), {"a": Fraction(2, 3)}, "1*(2/3)"),
    (PL.Form(1, ("a", 1)), {"a": 1e-7}, "1*(1/10000000)"),                      # the shortest decimal, exactly
])
def test_the_exact_text_writes_each_factor_as_the_rational_it_is(form, inputs, text):
    assert form.expression(**inputs) == text
    assert mathematics._parse(text, [], rational=True) is not None


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, None, "seven", "nan", [1], ""])
def test_a_factor_that_is_no_finite_number_has_no_exact_text(bad):
    assert PL.Form(1, ("a", 1)).expression(a=bad) is None
    assert PL.Form(1, ("a", 1), ("b", 1)).expression(a=2) is None                # a factor that was not sent


# ---------------------------------------------------------------- every check names the law
@pytest.mark.parametrize("call, fields, claim, written, truth, old, form, record, what", FAMILIES)
def test_each_check_names_the_law_and_computes_what_its_old_formula_did(call, fields, claim, written, truth, old,
                                                                        form, record, what, the_formula_alone):
    rng = random.Random(3)
    for _ in range(25):
        xs = [float(v) for v in _inputs(rng, fields)]
        for claimed, status in ((old(*xs), "CONFIRMED"), (old(*xs) * 1.5 + 1.0, "MISMATCH")):
            r = call(dict(zip(fields, xs), **{claim: claimed}))
            assert r.status == status, r.detail
            assert r.data["shared_law"] == record
            assert r.data["actual_" + what].hex() == old(*xs).hex()
            assert "settled_exactly" not in r.data


def test_a_conversion_by_factors_names_the_law_and_one_by_an_offset_does_not():
    r = units.verify_conversion({"from_value": 26.2, "from_unit": "miles", "to_unit": "km", "to_value": 42.16})
    assert r.status == "CONFIRMED" and r.data["shared_law"] == CONVERSION
    assert r.data["actual_value"].hex() == (26.2 * 1609.344 / 1000.0).hex()
    r = units.verify_conversion({"from_value": 100, "from_unit": "celsius", "to_unit": "fahrenheit", "to_value": 212})
    assert r.status == "CONFIRMED" and "shared_law" not in r.data
    r = units.verify_conversion({"from_value": 1, "from_unit": "gallon", "to_unit": "liter", "to_value": 3.785})
    assert r.status == "CONFIRMED" and r.data["shared_law"] == CONVERSION       # the law, whatever the factor


def test_the_rectangle_names_the_law_for_its_area_only():
    r = geometry.verify_rectangle_properties({"rect_l": 3, "rect_w": 4, "claimed_rect_perimeter": 14})
    assert r.status == "CONFIRMED" and list(r.data["shared_law"]["of"]) == ["area"]


def _sealed_record(step):
    res = verify_derivation([step])
    return res, receipts.record_from_derivation(res, domain=step["domain"])


def test_the_seal_and_the_trail_carry_the_law_and_a_record_without_it_is_unchanged():
    res, rec = _sealed_record({"id": "c", "domain": "geometry", "spec": {"GEOM_VERIFY": {
        "circle_radius": 3, "claimed_circle_area": 28.2743}}})
    assert res["verdict"] == "HOLDS"
    assert res["trail"][0]["shared_law"] == FAMILIES[0].values[7]
    assert rec.verifier_results[0].data["shared_law"] == FAMILIES[0].values[7]
    res, rec = _sealed_record({"id": "t", "domain": "geometry", "spec": {"GEOM_VERIFY": {
        "polygon_n": 6, "claimed_interior_angle_sum_deg": 720}}})
    assert res["verdict"] == "HOLDS" and "shared_law" not in rec.verifier_results[0].data


# ---------------------------------------------------------------- the exact forms are asked only of a stated claim
def _never(*_a, **_k):
    raise AssertionError("the exact forms were asked")


@pytest.mark.parametrize("call, fields, claim, written, truth, old, form, record, what", FAMILIES)
def test_a_claim_sent_with_no_literal_is_never_asked_of_the_exact_forms(monkeypatch, call, fields, claim, written,
                                                                        truth, old, form, record, what):
    monkeypatch.setattr(mathematics, "_within_exactly", _never)
    monkeypatch.setattr(mathematics, "_close_exactly", _never)
    xs = [float(v) for v in _inputs(random.Random(5), fields)]
    assert call(dict(zip(fields, xs), **{claim: old(*xs)})).status == "CONFIRMED"
    assert call(dict(zip(fields, xs), **{claim: old(*xs) * 2 + 1})).status == "MISMATCH"


def test_a_literal_that_is_not_the_claims_own_is_never_asked(monkeypatch):
    monkeypatch.setattr(mathematics, "_within_exactly", _never)
    monkeypatch.setattr(mathematics, "_close_exactly", _never)
    r = geometry.verify_circle_properties({"circle_radius": 3, "claimed_circle_area": 28.28,
                                           "claimed_circle_circumference_as_written": "18.85"})
    assert r.status == "MISMATCH" and r.data["literal_not_the_claim"] is True    # the foreign literal still narrows
    r = geometry.verify_circle_properties({"circle_radius": 3, "claimed_circle_area": 28.274333882308138,
                                           "claimed_circle_circumference_as_written": "18.85"})
    assert r.status == "CONFIRMED" and "settled_exactly" not in r.data and r.data["literal_not_the_claim"] is True


def test_a_literal_with_a_scale_word_is_never_asked(monkeypatch):
    monkeypatch.setattr(mathematics, "_within_exactly", _never)
    monkeypatch.setattr(mathematics, "_close_exactly", _never)
    r = labor.verify_annual_to_hourly({"annual_salary": 104000000, "claimed_hourly_equivalent": 50000.0,
                                       "claimed_hourly_as_written": "$50.0 thousand"})
    assert r.status == "CONFIRMED" and "settled_exactly" not in r.data


def test_a_result_that_is_no_verdict_is_never_asked(monkeypatch):
    monkeypatch.setattr(mathematics, "_within_exactly", _never)
    r = geometry.verify_circle_properties({"circle_radius": 1e200, "claimed_circle_area": 3.0,
                                           "claimed_circle_area_as_written": "3.0"})
    assert r.status == "ERROR"                                                   # could not compare stays that


# ---------------------------------------------------------------- the mirror, both ways, at any number of figures
@pytest.mark.parametrize("call, fields, claim, written, truth, old, form, record, what", FAMILIES)
def test_a_true_value_holds_and_one_wrong_in_its_last_figure_is_refuted_at_any_depth(call, fields, claim, written,
                                                                                     truth, old, form, record, what,
                                                                                     the_formula_alone):
    rng = random.Random(11)
    for _ in range(6):
        values = _inputs(rng, fields)
        t = truth(*values)
        for figures in (4, 9, 15, 17, 22):
            right = _written(t, figures)
            if Decimal(right).as_tuple().exponent > -1 and figures < 5:
                continue                        # a whole number: its trailing zeros would not count as figures
            assert _true(t, right)
            r = _ask(call, fields, values, claim, written, right)
            assert r.status == "CONFIRMED", (right, r.detail)
            assert (r.data.get("band") or r.data["bands"][0]).get("rounding") is None or figures >= 15
            for units_off in (2, -2):
                wrong = _moved(right, units_off)
                assert not _true(t, wrong)
                r = _ask(call, fields, values, claim, written, wrong)
                assert r.status == "MISMATCH", (wrong, r.detail)


@pytest.mark.parametrize("call, fields, claim, written, truth, old, form, record, what", FAMILIES)
def test_the_doubles_own_value_written_back_is_judged_by_the_truth(call, fields, claim, written, truth, old, form,
                                                                   record, what, the_formula_alone):
    rng, false, true = random.Random(13), 0, 0
    for _ in range(40):
        values = _inputs(rng, fields)
        t, pasted = truth(*values), repr(old(*[float(v) for v in values]))
        if "e" in pasted or len(pasted.replace(".", "").lstrip("0")) < 16:
            continue                            # not written to the figures a double cannot hold
        r = _ask(call, fields, values, claim, written, pasted)
        if _true(t, pasted):
            true += 1
            assert r.status == "CONFIRMED", (pasted, r.detail)
            continue
        false += 1
        assert r.status == "MISMATCH", (pasted, r.detail)
        assert r.data["settled_exactly"] is True and r.data["doubles_agree"] is True
        assert not r.data.get("band") and not r.data.get("counterexample")     # nothing was measured in doubles
        assert Decimal(r.data["exact_value"]) == Decimal(_written(t, 20))
        assert 14 <= r.data["figures_right"] < len(pasted.replace(".", "").lstrip("0"))
        assert "on the exact forms, at 60 digits" in r.detail and f"the claim {pasted} is outside" in r.detail
        assert "agree with the claim only through their own rounding" in r.detail
        assert r.data["shared_law"] == record
    assert true + false >= 10                   # which way each falls is the truth's, never the check's


def test_the_exact_forms_answer_in_a_process_that_has_loaded_nothing_else():
    """The math extra loads on first use, and the first check of a process may be one of these, with nothing parsed
    before it. Asked then, the exact forms answered nothing and the doubles' verdict stood (found 2026-12-04)."""
    code = ("from concordance_core.verifiers import geometry\n"
            "r = geometry.verify_rectangle_properties({'rect_length': 1.1, 'rect_width': 1.1, "
            "'claimed_rect_area': 1.2100000000000004, 'claimed_rect_area_as_written': '1.2100000000000004'})\n"
            "print(r.status, r.data.get('settled_exactly'))\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                         env=dict(os.environ, PYTHONPATH=str(ROOT / "src")))
    assert out.stdout.split() == ["MISMATCH", "True"], out.stderr[-400:]


def test_some_pasted_doubles_are_false_and_every_one_of_them_was_confirmed_by_the_doubles(monkeypatch):
    """The control: with the exact forms unable to answer, every one of these false claims is confirmed."""
    call, fields, claim, written, truth, old, *_ = FAMILIES[0].values
    rng, false = random.Random(13), []
    for _ in range(60):
        values = _inputs(rng, fields)
        pasted = repr(old(*[float(v) for v in values]))
        if len(pasted.replace(".", "").lstrip("0")) >= 16 and not _true(truth(*values), pasted):
            false.append((values, pasted))
    assert len(false) >= 20
    assert all(_ask(call, fields, v, claim, written, p).status == "MISMATCH" for v, p in false)
    monkeypatch.setattr(mathematics, "_within_exactly", lambda *a, **k: None)
    assert all(_ask(call, fields, v, claim, written, p).status == "CONFIRMED" for v, p in false)


RECT = (geometry.verify_rectangle_properties, ("rect_length", "rect_width"), "claimed_rect_area",
        "claimed_rect_area_as_written")


def test_a_claim_at_the_very_edge_of_its_window_is_settled_not_held_by_an_allowance():
    """0.15 x 8.3 is 1.245 exactly, half a unit from 1.25 and from 1.24. In doubles the product is the double just
    above 1.245, so 1.24 is outside its window by one part in 1e16 and was held by the rounding allowance."""
    values = (Decimal("0.15"), Decimal("8.3"))
    assert Decimal(0.15 * 8.3) > Decimal("1.245") and abs(0.15 * 8.3 - 1.24) > 0.005
    r = _ask(*RECT[:2], values, *RECT[2:], "1.24")
    assert r.status == "CONFIRMED" and r.data["settled_exactly"] is True
    assert "rounding" not in r.data["bands"][0] and "not checked more closely" not in r.detail
    assert r.data["bands"][0]["inside"] is True and r.data["bands"][0]["tolerance"] == abs(0.15 * 8.3 - 1.24)
    r = _ask(*RECT[:2], values, *RECT[2:], "1.25")
    assert r.status == "CONFIRMED" and "settled_exactly" not in r.data          # the doubles were right: untouched
    assert r.data["bands"][0]["tolerance"] == 0.005
    assert _ask(*RECT[:2], values, *RECT[2:], "1.26").status == "MISMATCH"
    assert _ask(*RECT[:2], values, *RECT[2:], "1.23").status == "MISMATCH"


def test_a_false_claim_the_allowance_held_is_refuted_and_says_the_doubles_could_not_tell():
    """1.1 x 1.1 is 1.21. The claim 1.2100000000000004 is the double next above the engine's own product: outside
    its window by less than the allowance for the engine's rounding, so it was held; and it is not 1.21."""
    values = (Decimal("1.1"), Decimal("1.1"))
    r = _ask(*RECT[:2], values, *RECT[2:], "1.2100000000000004")
    assert r.status == "MISMATCH" and r.data["settled_exactly"] is True and r.data["doubles_agree"] is False
    assert r.data["exact_value"] == "1.21" and r.data["figures_right"] == 16
    assert "too near the edge of that window to tell" in r.detail and "agree with the claim" not in r.detail


def test_without_the_exact_forms_the_allowance_holds_as_it_did(monkeypatch):
    monkeypatch.setattr(mathematics, "_within_exactly", lambda *a, **k: None)
    r = _ask(*RECT[:2], (Decimal("0.15"), Decimal("8.3")), *RECT[2:], "1.24")
    assert r.status == "CONFIRMED" and "settled_exactly" not in r.data
    assert r.data["bands"][0]["rounding"] > 0 and "not checked more closely" in r.detail
    r = _ask(*RECT[:2], (Decimal("1.1"), Decimal("1.1")), *RECT[2:], "1.2100000000000004")
    assert r.status == "CONFIRMED" and r.data["bands"][0]["rounding"] > 0


def test_a_hedge_is_carried_to_the_exact_forms():
    """1.245 against "1.244": one whole unit away, which a hedge allows and a bare claim does not. The doubles put
    it outside the whole unit by one part in 1e16, so only the exact forms, told of the hedge, can hold it."""
    values = (Decimal("0.15"), Decimal("8.3"))
    assert abs(0.15 * 8.3 - 1.244) > 0.001
    r = _ask(*RECT[:2], values, *RECT[2:], "1.244", hedged=True)
    assert r.status == "CONFIRMED" and r.data["settled_exactly"] is True
    assert _ask(*RECT[:2], values, *RECT[2:], "1.244").status == "MISMATCH"
    assert _ask(*RECT[:2], values, *RECT[2:], "1.243", hedged=True).status == "MISMATCH"


def test_a_number_sent_as_text_is_read_as_the_text_writes_it():
    """A side sent as text with more figures than a double holds: the exact forms read the text."""
    spec = {"cube_side": "2.00000000000000000001", "claimed_cube_surface_area": 24.0,
            "claimed_cube_surface_area_as_written": "24.0000000000000000000"}
    r = geometry.verify_cube_properties(spec)
    assert r.status == "MISMATCH" and r.data["settled_exactly"] is True          # 6 s**2 is 24.00000000000000000024
    assert r.data["exact_value"] == "24.00000000000000000024"
    spec["cube_side"] = "2"
    assert geometry.verify_cube_properties(spec).status == "CONFIRMED"


def test_one_stated_figure_is_asked_at_the_window_such_a_claim_is_judged_at(monkeypatch):
    spec = {"rect_length": 5, "rect_width": 6, "claimed_rect_area": 30.0, "claimed_rect_area_as_written": "30"}
    asked = []
    real = mathematics._close_exactly
    monkeypatch.setattr(mathematics, "_within_exactly", _never)
    monkeypatch.setattr(mathematics, "_close_exactly", lambda *a, **k: asked.append((a, k)) or real(*a, **k))
    assert geometry.verify_rectangle_properties(spec).status == "CONFIRMED"
    assert asked == [(("1*5*6", [], "30", 1e-9), {"of_actual": True})]
    monkeypatch.setattr(mathematics, "_close_exactly", lambda *a, **k: False)
    r = geometry.verify_rectangle_properties(spec)
    assert r.status == "MISMATCH" and "figures_right" not in r.data
    assert "the claim 30 is not that value, and one stated figure earns no window" in r.detail


def test_a_literal_with_a_comma_or_a_currency_sign_is_read():
    hourly = lambda salary, lit: labor.verify_annual_to_hourly(  # noqa: E731
        {"annual_salary": salary, "claimed_hourly_equivalent": float(lit.replace("$", "").replace(",", "")),
         "claimed_hourly_as_written": lit})
    assert hourly(86528.0, "$41.600000000000000").status == "CONFIRMED"         # 86528 / 2080 is 41.6 exactly
    r = hourly(86528.0, "$41.600000000000001")
    assert r.status == "MISMATCH" and r.data["settled_exactly"] is True and r.data["exact_value"] == "41.6"
    assert "the claim 41.600000000000001 is outside" in r.detail
    assert hourly(2567760.0, "1,234.5000000000000000").status == "CONFIRMED"    # 2,567,760 / 2080 is 1234.5
    assert hourly(2567760.0, "1,234.5000000000000001").status == "MISMATCH"


# ---------------------------------------------------------------- opened_again, on its own
def _first(status="CONFIRMED", rounding=None):
    r = band("made.check", 2.0, 2.0 if status == "CONFIRMED" else 5.0, 0.5, "y", {"kept": 1}, rounding=rounding)
    assert r.status == status
    return r


FORM = PL.Form(1, ("a", 1))
SETTLED = confirm("made.check", "settled", {"settled_exactly": True})


def _again(first, inside, monkeypatch, literal="2.0", claimed=2.0, **more):
    monkeypatch.setattr(mathematics, "_within_exactly", lambda *a, **k: inside)
    return PL.opened_again(first, FORM, {"a": 2}, literal, False, claimed, lambda: SETTLED, **more)


@pytest.mark.parametrize("status, rounding, inside, want", [
    ("CONFIRMED", None, True, "first"), ("CONFIRMED", None, None, "first"), ("CONFIRMED", None, False, "refuted"),
    ("CONFIRMED", 0.25, True, "settled"), ("CONFIRMED", 0.25, None, "first"), ("CONFIRMED", 0.25, False, "refuted"),
    ("MISMATCH", None, True, "settled"), ("MISMATCH", None, None, "first"), ("MISMATCH", None, False, "first"),
])
def test_the_exact_answer_stands_both_ways_and_agreement_changes_nothing(monkeypatch, status, rounding, inside, want):
    first = _first(status, rounding)
    claimed = 2.0 if status == "CONFIRMED" else 5.0
    out = _again(first, inside, monkeypatch, literal=repr(claimed), claimed=claimed)
    if want == "first":
        assert out is first
    elif want == "settled":
        assert out is SETTLED
    else:
        assert out.status == "MISMATCH" and out.name == "made.check" and out.data["kept"] == 1
        assert out.data["settled_exactly"] is True and out.data["doubles_agree"] is (rounding is None)
        assert "band" not in out.data and "counterexample" not in out.data
        assert out.data["exact_value"] == "2" and out.detail.startswith("y = 2 on the exact forms, at 60 digits; ")


@pytest.mark.parametrize("first", [error("made.check", "could not compare"), confirm("made.check", "no band here")])
def test_a_first_result_that_is_no_band_verdict_is_handled(monkeypatch, first):
    out = _again(first, False, monkeypatch)
    assert out is first if first.status == "ERROR" else out.status == "MISMATCH"


@pytest.mark.parametrize("literal, claimed, more", [
    (None, 2.0, {}), ("", 2.0, {}), ("7.0", 2.0, {}), ("two", 2.0, {}), ("2.0", 2.0, {"literal_factor": 1000.0}),
])
def test_what_is_not_the_claims_own_plain_number_is_not_asked(monkeypatch, literal, claimed, more):
    first = _first()
    monkeypatch.setattr(mathematics, "_within_exactly", _never)
    assert PL.opened_again(first, FORM, {"a": 2}, literal, False, claimed, _never, **more) is first


def test_a_factor_with_no_exact_text_is_not_asked(monkeypatch):
    first = _first()
    monkeypatch.setattr(mathematics, "_within_exactly", _never)
    assert PL.opened_again(first, FORM, {"a": math.nan}, "2.0", False, 2.0, _never) is first


def test_a_refuted_first_result_with_a_mismatch_of_its_own_is_returned(monkeypatch):
    first = mismatch("made.check", "the doubles refute it", {"band": {"what": "y", "actual": 2.0}})
    assert _again(first, False, monkeypatch) is first


def test_a_wage_written_with_a_scale_word_is_handed_over_with_its_scale(monkeypatch):
    """"$50k" is the figures 50 and the scale 1,000. The exact forms read figures, not scale words, so the wage hands
    the scale over and the law leaves that verdict as the doubles gave it."""
    seen = []
    real = PL.opened_again

    def spy(first, form, inputs, literal, hedged, claimed, settled, *, literal_factor=1.0):
        seen.append((literal, literal_factor, claimed))
        return real(first, form, inputs, literal, hedged, claimed, settled, literal_factor=literal_factor)

    monkeypatch.setattr(PL, "opened_again", spy)
    monkeypatch.setattr(mathematics, "_within_exactly", _never)
    r = labor.verify_annual_to_hourly({"annual_salary": 104000000, "claimed_hourly_equivalent": 50000.0,
                                       "claimed_hourly_as_written": "$50k"})
    assert seen == [("50", 1000.0, 50000.0)] and r.status == "CONFIRMED"


# ---------------------------------------------------------------- the rule of 72 and the conversion table
def test_the_rule_of_72_says_how_to_state_a_one_figure_claim_and_not_on_an_exact_refutation():
    r = economics.verify_rule_of_72({"rate_percent": 7, "claimed_doubling_years": 10,
                                     "claimed_doubling_years_as_written": "10"})
    assert r.status == "MISMATCH" and "states one figure and no hedge" in r.detail
    refuted = 0
    for tenths in range(11, 400):                    # the double's own quotient written back, where that is false
        rate, pasted = tenths / 10, repr(72.0 / (tenths / 10))
        if len(pasted.replace(".", "").lstrip("0")) < 16 or _true(Decimal(72) / D(rate), pasted):
            continue
        r = economics.verify_rule_of_72({"rate_percent": rate, "claimed_doubling_years": float(pasted),
                                         "claimed_doubling_years_as_written": pasted})
        assert r.status == "MISMATCH" and r.data["settled_exactly"] is True, (rate, pasted)
        assert "states one figure" not in r.detail and "on the exact forms" in r.detail
        tight = economics.verify_rule_of_72({"rate_percent": rate, "claimed_doubling_years": float(pasted),
                                             "claimed_doubling_years_as_written": pasted, "tolerance": 0.01})
        assert tight.status == "MISMATCH" and "states one figure" not in tight.detail    # nor with a tight flat window
        refuted += 1
    assert refuted >= 20


# what each unit of the factor table is by definition, in the table's own base unit (metre, gram, litre, second)
INCH, POUND = Fraction("0.0254"), Fraction("453.59237")
GALLON = 231 * (INCH * 10) ** 3                                                 # 231 cubic inches, in litres
DEFINED = {
    "meter": 1, "kilometer": 1000, "mile": 5280 * 12 * INCH, "foot": 12 * INCH, "inch": INCH, "yard": 36 * INCH,
    "centimeter": Fraction(1, 100), "millimeter": Fraction(1, 1000),
    "gram": 1, "milligram": Fraction(1, 1000), "microgram": Fraction(1, 10 ** 6), "kilogram": 1000, "pound": POUND,
    "ounce": POUND / 16, "ton": 2000 * POUND,
    "liter": 1, "milliliter": Fraction(1, 1000), "gallon": GALLON, "quart": GALLON / 4, "pint": GALLON / 8,
    "cup": GALLON / 16, "tablespoon": GALLON / 256, "teaspoon": GALLON / 768,
    "second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800,
}


def test_every_factor_of_the_table_is_its_definition():
    """Each factor is the unit's definition written out in full, so exact arithmetic on it is the exact value. Seven
    were cut short until 2026-12-04 (an ounce, and the six US volumes from the gallon down), and a claim in one of
    them was left to the doubles and never opened again. The angle rows (2026-12-07) are q * pi**n, which no ratio
    writes: each is checked against its (q, n) in tests/test_angle.py, and opened again with pi itself."""
    from concordance_core.compute import _PI_FACTORS
    rows = {}
    for spelling, row in _UNITS.items():
        if spelling not in _PI_FACTORS:
            rows.setdefault(row, []).append(spelling)
    assert {r for r in rows} == {_UNITS[name] for name in DEFINED}               # every row has its definition here
    cut = {name for name, exact in DEFINED.items() if Fraction(repr(_UNITS[name][1])) != Fraction(exact)}
    assert cut == set() and len(DEFINED) == 28 and not hasattr(units, "_CUT_SHORT")
    assert _UNITS["gallon"][1] == 3.785411784 and _UNITS["oz"][1] == 28.349523125 and _UNITS["tsp"][1] == 0.00492892159375


def test_a_conversion_between_defined_units_is_opened_again():
    spec = {"from_value": 1, "from_unit": "mile", "to_unit": "km", "to_value": 1.609344, "claimed_literal": "1.609344"}
    assert units.verify_conversion(spec).status == "CONFIRMED"
    pasted = repr(1 * 1609.344 / 0.9144)                                        # a mile in yards is 1760 exactly
    r = units.verify_conversion({"from_value": 1, "from_unit": "mile", "to_unit": "yard", "to_value": float(pasted),
                                 "claimed_literal": pasted})
    assert (r.status == "CONFIRMED") == (Decimal(pasted) == 1760)
    r = units.verify_conversion({"from_value": 3, "from_unit": "feet", "to_unit": "inches",
                                 "to_value": 36.000000000000007, "claimed_literal": "36.000000000000007"})
    assert r.status == "MISMATCH" and r.data["exact_value"] == "36" and r.data["shared_law"] == CONVERSION
    for unit in ("gallon", "cups", "tsp", "oz", "quarts", "pint", "tbsp"):
        base = "liter" if _UNITS[unit][0] == "V" else "gram"
        value = _UNITS[unit][1]
        r = units.verify_conversion({"from_value": 1, "from_unit": unit, "to_unit": base, "to_value": value,
                                     "claimed_literal": repr(value)})
        assert r.status == "CONFIRMED"
        r = units.verify_conversion({"from_value": value, "from_unit": base, "to_unit": unit, "to_value": 1.0,
                                     "claimed_literal": "1.0000"})
        assert r.status == "CONFIRMED"


# The definition itself, a whole number of one unit in another, and what the table held until 2026-12-04.
SEVEN = (
    (1, "gallon", "liter", "3.785411784", True), (1, "gallon", "liter", "3.785411", False),      # cut, not rounded
    (1, "gallon", "liter", "3.785412", True), (1, "ounce", "gram", "28.349523125", True),
    (1, "quart", "liter", "0.946352946", True), (1, "pint", "liter", "0.473176473", True),
    (1, "cup", "liter", "0.2365882365", True), (1, "tablespoon", "liter", "0.01478676478125", True),
    (1, "teaspoon", "liter", "0.00492892159375", True), (1, "teaspoon", "milliliter", "4.92892159375", True),
    (1, "gallon", "cups", "16.000000", True), (1, "gallon", "teaspoons", "768.00000", True),
    (1, "cup", "tablespoons", "16.000000", True), (1, "tablespoon", "teaspoons", "3.0000000", True),
    (1, "pound", "ounces", "16.000000", True), (1, "gallon", "quarts", "4.0000000", True),
    (1, "gallon", "cups", "16.000013", False), (1, "pound", "ounces", "16.000001", False),
    (2, "cups", "pint", "1.0000000", True), (3, "teaspoons", "tablespoon", "1.0000000", True),
)


@pytest.mark.parametrize("amount,unit,into,text,true", SEVEN)
def test_a_claim_in_one_of_the_seven_units_is_judged_by_its_definition(amount, unit, into, text, true):
    name = {"cups": "cup", "teaspoons": "teaspoon", "tablespoons": "tablespoon", "ounces": "ounce", "quarts": "quart"}
    exact = amount * Fraction(DEFINED[name.get(unit, unit)]) / Fraction(DEFINED[name.get(into, into)])
    half = Fraction(1, 2) * Fraction(10) ** Decimal(text).as_tuple().exponent
    assert (abs(Fraction(text) - exact) <= half) is true                        # the label, from the definitions
    r = units.verify_conversion({"from_value": amount, "from_unit": unit, "to_unit": into, "to_value": float(text),
                                 "claimed_literal": text})
    assert r.status == ("CONFIRMED" if true else "MISMATCH")


@pytest.mark.parametrize("amount,unit,into,whole", (
    (3, "gallons", "quarts", 12), (3, "gallons", "cups", 48), (3, "quarts", "pints", 6), (3, "cups", "tablespoons", 48),
    (12, "quarts", "gallons", 3), (12, "pints", "cups", 24), (12, "cups", "pints", 6), (1, "gallon", "cups", 16),
    (1, "pound", "ounces", 16), (1, "tablespoon", "teaspoons", 3),
))
def test_the_doubles_own_rounding_in_one_of_the_seven_units_is_refuted_with_the_exact_value(amount, unit, into, whole):
    """Three gallons are twelve quarts, and the doubles make it 11.999999999999998. Written back to 17 figures, that
    held while these units were left to the doubles."""
    pasted = repr(amount * _UNITS[unit][1] / _UNITS[into][1])
    r = units.verify_conversion({"from_value": amount, "from_unit": unit, "to_unit": into, "to_value": float(pasted),
                                 "claimed_literal": pasted})
    if Decimal(pasted) == whole:
        assert r.status == "CONFIRMED"
    else:
        assert r.status == "MISMATCH" and r.data["exact_value"] == str(whole) and r.data["settled_exactly"] is True


def test_some_whole_conversion_in_the_seven_units_is_not_whole_in_doubles():
    assert repr(3 * _UNITS["gallon"][1] / _UNITS["quart"][1]) != "12.0"          # or the test above shows nothing


def test_every_conversion_through_the_seven_units_is_settled_by_the_definitions():
    """The double's own answer, written back to all its figures, is true or false of the definitions, and the check
    says which. Left to the doubles it was confirmed every time. Truth here is exact fractions of the definitions."""
    seven = {"ounce", "gallon", "quart", "pint", "cup", "tablespoon", "teaspoon"}
    asked, false, by_unit = 0, 0, {name: 0 for name in seven}
    for unit in DEFINED:
        for into in DEFINED:
            if unit == into or _UNITS[unit][0] != _UNITS[into][0] or not {unit, into} & seven:
                continue
            for amount in (1, 3, 7.5, 12, 0.375):                               # each one a double exactly
                pasted = repr(amount * _UNITS[unit][1] / _UNITS[into][1])
                if "e" in pasted:
                    continue
                exact = Fraction(amount) * Fraction(DEFINED[unit]) / Fraction(DEFINED[into])
                half = Fraction(1, 2) * Fraction(10) ** Decimal(pasted).as_tuple().exponent
                true = abs(Fraction(pasted) - exact) <= half
                r = units.verify_conversion({"from_value": amount, "from_unit": unit, "to_unit": into,
                                             "to_value": float(pasted), "claimed_literal": pasted})
                assert r.status == ("CONFIRMED" if true else "MISMATCH"), (amount, unit, into, pasted)
                asked += 1
                if not true:
                    false += 1
                    for name in {unit, into} & seven:
                        by_unit[name] += 1
    assert asked >= 300 and false >= 30 and min(by_unit.values()) >= 3, (asked, false, by_unit)


# ── where each constant and each power comes from ─────────────────────────────────────────────────────────────────
def test_each_geometry_form_is_what_its_own_map_integrates_to():
    """The constant and the powers of a form are written by hand in verifiers/geometry.py. Each is the integral of
    the shape's own parametrization over its patch: the area element sqrt(E*G - F**2) of a surface r(u, v), the
    speed of a curve, or |det J| of a solid's map. Here the eight are derived that way, exactly (rationals and pi,
    no doubles), and compared with what each form records and with the exact text it writes."""
    import sympy as sp
    r, h, ln, w, a = sp.symbols("r h ln w a", positive=True)
    s, u, t, p, z, x, y, q = sp.symbols("s u t p z x y q", positive=True)

    def element(X, uu, vv):
        X = sp.Matrix(X)
        Xu, Xv = X.diff(uu), X.diff(vv)
        return sp.sqrt(sp.simplify(Xu.dot(Xu) * Xv.dot(Xv) - Xu.dot(Xv) ** 2))

    def solid(X, *c):
        return sp.Abs(sp.simplify(sp.Matrix(X).jacobian(list(c)).det()))

    def over(f, *ranges):
        # 0 <= t <= pi is the chart these are taken over: off it the element is r**2 |sin t|, and no one chart
        # covers the sphere
        return sp.integrate(sp.simplify(f.subs(sp.Abs(sp.sin(t)), sp.sin(t))), *ranges)

    ball = [q * sp.sin(t) * sp.cos(p), q * sp.sin(t) * sp.sin(p), q * sp.cos(t)]
    turn, half = (u, 0, 2 * sp.pi), (t, 0, sp.pi)
    speed = sp.sqrt(sp.simplify(sp.diff(r * sp.cos(u), u) ** 2 + sp.diff(r * sp.sin(u), u) ** 2))
    maps = [
        (geometry._CIRCLE_AREA, {"circle_radius": r},
         over(element([s * sp.cos(u), s * sp.sin(u), 0], s, u), (s, 0, r), turn)),
        (geometry._CIRCLE_CIRCUMFERENCE, {"circle_radius": r}, over(speed, turn)),
        (geometry._RECT_AREA, {"rect_length": ln, "rect_width": w},
         over(element([x, y, 0], x, y), (x, 0, ln), (y, 0, w))),
        (geometry._SPHERE_VOLUME, {"sphere_radius": r},
         over(solid(ball, q, t, p), (q, 0, r), half, (p, 0, 2 * sp.pi))),
        (geometry._SPHERE_AREA, {"sphere_radius": r},
         over(element([c.subs(q, r) for c in ball], t, p), half, (p, 0, 2 * sp.pi))),
        (geometry._CYLINDER_VOLUME, {"cyl_radius": r, "cyl_height": h},
         over(solid([s * sp.cos(u), s * sp.sin(u), z], s, u, z), (s, 0, r), turn, (z, 0, h))),
        (geometry._CUBE_VOLUME, {"cube_side": a}, over(solid([x, y, z], x, y, z), (x, 0, a), (y, 0, a), (z, 0, a))),
        (geometry._CUBE_AREA, {"cube_side": a}, 6 * over(element([x, y, 0], x, y), (x, 0, a), (y, 0, a))),
    ]
    at = {r: sp.Rational(7, 3), h: sp.Rational(5, 2), ln: sp.Rational(9, 4), w: sp.Rational(11, 7),
          a: sp.Rational(13, 5)}
    for form, of, integral in maps:
        record = form.record()
        recorded = sp.sympify(record["k"]) * sp.Mul(*[of[name] ** power for name, power in record["powers"].items()])
        assert set(record["powers"]) == set(of) and sp.simplify(integral - recorded) == 0, (record, integral)
        written = sp.sympify(form.expression(**{name: f"{at[v].p}/{at[v].q}" for name, v in of.items()}))
        assert sp.simplify(integral.subs(at) - written) == 0, (record, written)
    # the element the sphere's own map gives, before the chart is chosen: the guard is in the mathematics
    assert element([c.subs(q, r) for c in ball], t, p) == r ** 2 * sp.Abs(sp.sin(t))
