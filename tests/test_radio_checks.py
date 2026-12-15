"""THE SUPERHETERODYNE'S OWN ARITHMETIC (2026-12-02).

A transistor radio is a superheterodyne: it moves every station to one fixed intermediate frequency by mixing it with a
local oscillator one IF away, and filters there. The price is the image, two IFs away, which converts to the same IF
and cannot be told from the wanted station afterwards. The engine checked Ohm's law and a Smith chart and nothing a
receiver's design rests on. Five electrical checks now do: where the oscillator sits, where the image falls, how much
of a band has its image inside the band, how far the tuning capacitor must swing, and the Q a bandwidth needs.

These tests pin each one's true and false case, the refusals that say WHY a claim is wrong (the oscillator named as the
image and the image as the oscillator; the other side of the signal; one IF counted for two; the frequency ratio named
as the capacitance ratio; Q upside down), the inputs each refuses, and that the live packet path and the schema both
carry them. Runnable with `pytest`.
"""
from __future__ import annotations

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.schema import validate_steps
from concordance_core.verifiers import electrical as E

AM = {"band_low_hz": 540e3, "band_high_hz": 1600e3}


def one(spec):
    """The single result an ELEC_VERIFY packet gives through the module's own dispatch."""
    out = [r for r in E.run({"ELEC_VERIFY": spec}) if r.applicable]
    assert len(out) == 1, [(r.name, r.status) for r in out]
    return out[0]


def verdict(spec):
    return verify_derivation([{"id": "s", "domain": "electrical", "spec": {"ELEC_VERIFY": spec}}])["verdict"]


# ── each check: a true claim holds, a false one is refused ──────────────────────────────────────────────────────────
CASES = [
    ("electrical.local_oscillator", {"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_oscillator_hz": 1115e3},
     {"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_oscillator_hz": 1200e3}),
    ("electrical.image_frequency", {"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_image_hz": 1570e3},
     {"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_image_hz": 1600e3}),
    ("electrical.image_share_in_band", dict(AM, intermediate_hz=455e3, claimed_image_share=0.1415),
     dict(AM, intermediate_hz=455e3, claimed_image_share=0.5057)),
    ("electrical.tuning_capacitance_ratio", {"tune_low_hz": 540e3, "tune_high_hz": 1600e3, "claimed_capacitance_ratio": 8.779},
     {"tune_low_hz": 540e3, "tune_high_hz": 1600e3, "claimed_capacitance_ratio": 4.27}),
    ("electrical.loaded_q", {"center_hz": 455e3, "bandwidth_hz": 10e3, "claimed_q": 45.5},
     {"center_hz": 455e3, "bandwidth_hz": 10e3, "claimed_q": 26.2}),
]


@pytest.mark.parametrize("check, true, false", CASES, ids=[c[0] for c in CASES])
def test_each_check_holds_a_true_claim_and_refuses_a_false_one(check, true, false):
    r = one(true)
    assert r.name == check and r.status == "CONFIRMED", r.detail
    assert r.data["band"]["inside"] is True
    f = one(false)
    assert f.name == check and f.status == "MISMATCH", f.detail
    assert "counterexample" in f.data
    assert verdict(true) == "HOLDS" and verdict(false) == "BROKEN"


def test_the_five_checks_are_named_in_the_module_docstring():
    named = {c for c in (E.__doc__ or "").split() if c.startswith("electrical.")}
    assert {c[0] for c in CASES} <= named


# ── the oscillator and the image: one IF away, and two ──────────────────────────────────────────────────────────────
def test_the_oscillator_is_one_if_from_the_signal_and_the_image_two():
    lo = one({"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_oscillator_hz": 1115e3})
    im = one({"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_image_hz": 1570e3})
    assert lo.data["oscillator_hz"] == 1115e3 and lo.data["image_hz"] == 1570e3
    assert im.data["image_hz"] - im.data["oscillator_hz"] == im.data["oscillator_hz"] - 660e3 == 455e3


def test_the_oscillator_named_as_the_image_is_refused_with_that_said():
    r = one({"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_image_hz": 1115e3})
    assert r.status == "MISMATCH" and "local OSCILLATOR" in r.detail and "1.57e+06" in r.detail
    assert r.data["counterexample"] and r.data["band"]["inside"] is False


def test_the_image_named_as_the_oscillator_is_refused_with_that_said():
    r = one({"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_oscillator_hz": 1570e3})
    assert r.status == "MISMATCH" and "is the IMAGE" in r.detail and "1.115e+06" in r.detail


def test_below_the_signal_both_fall_the_other_way():
    low = {"signal_hz": 1000e3, "intermediate_hz": 262e3, "injection": "low"}
    assert one(dict(low, claimed_oscillator_hz=738e3)).status == "CONFIRMED"
    assert one(dict(low, claimed_image_hz=476e3)).status == "CONFIRMED"
    assert one(dict(low, claimed_image_hz=1524e3)).status == "MISMATCH"


def test_the_other_side_of_the_signal_is_refused_with_that_said():
    lo = one({"signal_hz": 1000e3, "intermediate_hz": 262e3, "claimed_oscillator_hz": 738e3})
    assert lo.status == "MISMATCH" and "other side of the signal" in lo.detail and "injection high" in lo.detail
    im = one({"signal_hz": 1000e3, "intermediate_hz": 262e3, "injection": "low", "claimed_image_hz": 1524e3})
    assert im.status == "MISMATCH" and "other side of the signal" in im.detail and "injection low" in im.detail


def test_a_wrong_claim_that_is_none_of_these_is_refused_plainly():
    r = one({"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_image_hz": 1600e3})
    assert r.status == "MISMATCH" and "OSCILLATOR" not in r.detail and "other side" not in r.detail


# ── the image inside the band: what a lower IF costs ────────────────────────────────────────────────────────────────
def test_a_lower_if_puts_half_the_dial_on_its_own_image():
    high = one(dict(AM, intermediate_hz=455e3, claimed_image_share=0.1415))
    low = one(dict(AM, intermediate_hz=262e3, claimed_image_share=0.5057))
    assert high.status == low.status == "CONFIRMED"
    assert high.data["image_share"] == pytest.approx(150 / 1060) and low.data["image_share"] == pytest.approx(536 / 1060)
    assert low.data["image_offset_hz"] == 524e3


def test_an_if_past_half_the_band_leaves_no_image_inside_it():
    fm_if = dict(AM, intermediate_hz=10.7e6)
    assert one(dict(fm_if, claimed_image_share=0)).status == "CONFIRMED"
    assert one(dict(fm_if, claimed_image_share=0.1)).status == "MISMATCH"


def test_one_if_counted_for_two_is_refused_with_that_said():
    r = one(dict(AM, intermediate_hz=455e3, claimed_image_share=0.5708))      # 1 - 455/1060
    assert r.status == "MISMATCH" and "counts ONE intermediate frequency" in r.detail and "0.1415" in r.detail


def test_an_image_share_is_a_fraction_never_a_percent():
    r = one(dict(AM, intermediate_hz=455e3, claimed_image_share=14.15))
    assert r.status == "ERROR" and "fraction" in r.detail


@pytest.mark.parametrize("literal, hedged, status", [
    ("0.14", False, "CONFIRMED"),      # two figures: half a unit in the last place, +-0.005
    ("0.15", False, "MISMATCH"),       # 0.1415 is not 0.15 to two figures
    ("0.1", False, "MISMATCH"),        # one figure, no hedge: judged exactly
    ("0.1", True, "CONFIRMED"),        # "about 0.1": the hedge grants the half-unit window
])
def test_a_stated_literal_earns_its_own_window(literal, hedged, status):
    spec = dict(AM, intermediate_hz=455e3, claimed_image_share=float(literal), claimed_literal=literal)
    if hedged:
        spec["hedged"] = True
    assert one(spec).status == status


# ── the tuning capacitor and the filter ─────────────────────────────────────────────────────────────────────────────
def test_the_frequency_ratio_named_as_the_capacitance_ratio_is_refused_with_that_said():
    r = one({"tune_low_hz": 540e3, "tune_high_hz": 1600e3, "claimed_capacitance_ratio": 2.963})
    assert r.status == "MISMATCH" and "FREQUENCY ratio" in r.detail and "8.779" in r.detail
    assert r.data["frequency_ratio"] == pytest.approx(1600 / 540)


def test_the_oscillator_needs_a_smaller_swing_than_the_antenna_circuit():
    antenna = one({"tune_low_hz": 540e3, "tune_high_hz": 1600e3, "claimed_capacitance_ratio": 8.779})
    osc = one({"tune_low_hz": 995e3, "tune_high_hz": 2055e3, "claimed_capacitance_ratio": 4.2655})
    assert antenna.status == osc.status == "CONFIRMED"
    assert antenna.data["capacitance_ratio"] > 2 * osc.data["capacitance_ratio"]


def test_q_upside_down_is_refused_with_that_said():
    r = one({"center_hz": 455e3, "bandwidth_hz": 10e3, "claimed_q": 0.021978})
    assert r.status == "MISMATCH" and "Q is the inverse" in r.detail and "45.5" in r.detail


def test_one_fixed_if_is_one_q_where_the_dial_would_need_three_times_the_range():
    at = lambda f: one({"center_hz": f, "bandwidth_hz": 10e3, "claimed_q": f / 10e3}).data["q"]   # noqa: E731
    assert at(455e3) == 45.5 and at(540e3) == 54.0 and at(1600e3) == 160.0


# ── refusals: what each check will not read ─────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("spec, says", [
    ({"signal_hz": 0, "intermediate_hz": 455e3, "claimed_oscillator_hz": 1}, "must be > 0"),
    ({"signal_hz": 660e3, "intermediate_hz": "IF", "claimed_oscillator_hz": 1}, "must be numeric"),
    ({"signal_hz": 660e3, "intermediate_hz": 455e3, "injection": "sideways", "claimed_oscillator_hz": 1}, "'high'"),
    ({"signal_hz": 400e3, "intermediate_hz": 455e3, "injection": "low", "claimed_oscillator_hz": 1}, "must be above intermediate_hz"),
    ({"signal_hz": 660e3, "intermediate_hz": -455e3, "claimed_image_hz": 1}, "must be > 0"),
    ({"signal_hz": 660e3, "intermediate_hz": 455e3, "injection": "low", "claimed_image_hz": 1}, "not above zero"),
    ({"signal_hz": float("inf"), "intermediate_hz": 455e3, "claimed_image_hz": 1}, "must be > 0"),
    ({"band_low_hz": 1600e3, "band_high_hz": 540e3, "intermediate_hz": 455e3, "claimed_image_share": 0.1}, "must be above band_low_hz"),
    ({"band_low_hz": 540e3, "band_high_hz": 1600e3, "intermediate_hz": 0, "claimed_image_share": 0.1}, "must be > 0"),
    ({"tune_low_hz": 540e3, "tune_high_hz": 540e3, "claimed_capacitance_ratio": 1}, "must be above tune_low_hz"),
    ({"tune_low_hz": "low", "tune_high_hz": 1600e3, "claimed_capacitance_ratio": 1}, "must be numeric"),
    ({"center_hz": 455e3, "bandwidth_hz": 0, "claimed_q": 1}, "must be > 0"),
    ({"center_hz": float("nan"), "bandwidth_hz": 10e3, "claimed_q": 1}, "must be > 0"),
])
def test_each_check_refuses_what_it_cannot_read(spec, says):
    r = one(spec)
    assert r.status == "ERROR" and says in r.detail, r.detail
    assert verdict(spec) == "SYSTEM_ERROR"


def test_a_claim_that_is_not_finite_is_false():
    r = one({"center_hz": 455e3, "bandwidth_hz": 10e3, "claimed_q": float("inf")})
    assert r.status == "MISMATCH"


def test_a_caller_can_tighten_a_window_but_never_widen_it():
    spec = {"center_hz": 455e3, "bandwidth_hz": 10e3, "claimed_q": 45.53}
    assert one(spec).passed                                                # 0.07% off, inside the 0.1% default
    assert one(dict(spec, tolerance_relative=1e-4)).status == "MISMATCH"
    wide = {"center_hz": 455e3, "bandwidth_hz": 10e3, "claimed_q": 46.4, "tolerance_relative": 0.5}
    assert one(wide).status == "MISMATCH"                                  # 2% off; 0.5 is clamped to 0.001


def test_the_older_checks_answer_as_they_did():
    r = one({"voltage_V": 12.0, "current_A": 0.5, "resistance_ohm": 24.0})
    assert r.name == "electrical.ohms_law" and r.status == "CONFIRMED"


# ── the door: the schema knows the fields ───────────────────────────────────────────────────────────────────────────
def test_the_schema_accepts_every_new_field_and_names_a_misspelling():
    for _check, true, _false in CASES:
        assert validate_steps([{"id": "s", "domain": "electrical", "spec": {"ELEC_VERIFY": true}}]) == []
    assert validate_steps([{"id": "s", "domain": "electrical", "spec": {"ELEC_VERIFY": {
        "signal_hz": 1000e3, "intermediate_hz": 262e3, "injection": "low", "claimed_image_hz": 476e3}}}]) == []
    bad = validate_steps([{"id": "s", "domain": "electrical",
                           "spec": {"ELEC_VERIFY": {"signal_hz": 660e3, "intermediate_hz": 455e3, "claimed_image_hertz": 1570e3}}}])
    assert bad and bad[0]["field"] == "claimed_image_hertz" and "claimed_image_hz" in bad[0]["nearest"]["claimed_image_hertz"]
