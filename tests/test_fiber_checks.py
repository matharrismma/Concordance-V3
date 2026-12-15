"""FIBER TIMING, THE HOLLOW CORE, AND THE OTDR (2026-11-30, Matt: "Build them. The same with the OTDR").

A hollow-core fiber carries light in air, so total internal reflection cannot hold it: optics.critical_angle reads an
air core BROKEN, and the engine had no check for what does. Nine photonics checks now read that fiber and the OTDR
that tests it. These tests pin each one's true and false case, the refusals that say WHY a claim is wrong (the speed
gain named as the latency cut; one direction of a joint named as its loss; the wrong IOR; the dropped "- 1"), the
inputs each refuses, and that the live packet path and the schema both carry them. Runnable with `pytest`.
"""
from __future__ import annotations

import math

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.schema import validate_steps
from concordance_core.verifiers import optics, photonics as P

C = 299_792_458.0


def one(spec):
    """The single result a PHOT_VERIFY packet gives through the module's own dispatch."""
    out = [r for r in P.run({"PHOT_VERIFY": spec}) if r.applicable]
    assert len(out) == 1, [(r.name, r.status) for r in out]
    return out[0]


def verdict(spec):
    return verify_derivation([{"id": "s", "domain": "photonics", "spec": {"PHOT_VERIFY": spec}}])["verdict"]


# ── each check: a true claim holds, a false one is refused ──────────────────────────────────────────────────────
CASES = [
    ("photonics.propagation_delay", {"group_index": 1.003, "length_km": 10, "claimed_delay_s": 3.3456e-5},
     {"group_index": 1.003, "length_km": 10, "claimed_delay_s": 4.8967e-5}),
    ("photonics.latency_reduction", {"group_index": 1.003, "reference_group_index": 1.468, "claimed_latency_reduction": 0.3168},
     {"group_index": 1.003, "reference_group_index": 1.468, "claimed_latency_reduction": 0.47}),
    ("photonics.thermal_delay_drift", {"thermal_delay_coefficient_ps_per_km_c": 40, "length_km": 10,
                                       "temperature_change_c": 20, "claimed_delay_drift_ps": 8000},
     {"thermal_delay_coefficient_ps_per_km_c": 2, "length_km": 10, "temperature_change_c": 20, "claimed_delay_drift_ps": 8000}),
    ("photonics.antiresonance", {"membrane_thickness_m": 5e-7, "membrane_index": 1.444, "claimed_resonance_wavelength_m": 1.0417e-6},
     {"membrane_thickness_m": 5e-7, "membrane_index": 1.444, "claimed_resonance_wavelength_m": 1.55e-6}),
    ("photonics.otdr_distance", {"otdr_round_trip_s": 4.8967e-5, "group_index": 1.468, "claimed_distance_m": 5000},
     {"otdr_round_trip_s": 4.8967e-5, "group_index": 1.468, "claimed_distance_m": 10000}),
    ("photonics.otdr_resolution", {"otdr_pulse_width_s": 1e-8, "group_index": 1.468, "claimed_resolution_m": 1.0211},
     {"otdr_pulse_width_s": 1e-8, "group_index": 1.468, "claimed_resolution_m": 2.0422}),
    ("photonics.otdr_range", {"otdr_repetition_hz": 4000, "group_index": 1.468, "claimed_range_m": 25527},
     {"otdr_repetition_hz": 4000, "group_index": 1.468, "claimed_range_m": 51054}),
    ("photonics.otdr_bidirectional_loss", {"otdr_loss_a_to_b_db": -0.25, "otdr_loss_b_to_a_db": 0.35, "claimed_event_loss_db": 0.05},
     {"otdr_loss_a_to_b_db": -0.25, "otdr_loss_b_to_a_db": 0.35, "claimed_event_loss_db": 0.35}),
    ("photonics.otdr_reflectance", {"otdr_backscatter_db_1ns": -81.7, "otdr_pulse_width_s": 1e-8,
                                    "otdr_peak_height_db": 13.3546, "claimed_reflectance_db": -45.0},
     {"otdr_backscatter_db_1ns": -81.7, "otdr_pulse_width_s": 1e-8, "otdr_peak_height_db": 13.3546,
      "claimed_reflectance_db": -40.0}),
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


def test_the_nine_checks_are_named_in_the_module_docstring():
    named = {c for c in (P.__doc__ or "").split() if c.startswith("photonics.")}
    assert {c[0] for c in CASES} <= named


# ── the hollow core: what total internal reflection cannot hold ─────────────────────────────────────────────────
def test_an_air_core_has_no_total_internal_reflection():
    r = optics.verify_critical_angle({"n_core": 1.0, "n_cladding": 1.444, "claimed_critical_angle_deg": 43.8})
    assert r.status == "MISMATCH" and "no TIR" in r.detail


def test_the_delay_is_4_90_us_per_km_in_glass_and_3_35_in_hollow_core():
    assert one({"group_index": 1.468, "length_km": 1, "claimed_delay_s": 4.8967e-6}).passed
    r = one({"group_index": 1.003, "length_km": 1, "claimed_delay_s": 3.3456e-6})
    assert r.passed and abs(r.data["delay_us_per_km"] - 3.34565) < 1e-4


def test_the_speed_gain_named_as_the_latency_cut_is_refused_with_that_said():
    r = one({"group_index": 1.003, "reference_group_index": 1.468, "claimed_latency_reduction": 0.47})
    assert r.status == "MISMATCH" and "SPEED gain" in r.detail and "0.4636" in r.detail
    assert abs(r.data["latency_reduction"] - 0.3167575) < 1e-6 and abs(r.data["speed_gain"] - 0.4636092) < 1e-6
    far = one({"group_index": 1.003, "reference_group_index": 1.468, "claimed_latency_reduction": 0.6})
    assert far.status == "MISMATCH" and "SPEED gain" not in far.detail      # only a claim that IS the speed gain


def test_a_latency_cut_is_a_fraction_never_a_percent():
    r = one({"group_index": 1.003, "reference_group_index": 1.468, "claimed_latency_reduction": 47})
    assert r.status == "ERROR" and "fraction" in r.detail


@pytest.mark.parametrize("literal, hedged, status", [
    ("0.32", False, "CONFIRMED"),      # two figures: half a unit in the last place, +-0.005
    ("0.31", False, "MISMATCH"),       # 0.3168 is not 0.31 to two figures
    ("0.3", False, "MISMATCH"),        # one figure, no hedge: judged exactly
    ("0.3", True, "CONFIRMED"),        # "about 0.3": the hedge grants the half-unit window
])
def test_a_stated_literal_earns_its_own_window(literal, hedged, status):
    spec = {"group_index": 1.003, "reference_group_index": 1.468, "claimed_latency_reduction": float(literal),
            "claimed_literal": literal}
    if hedged:
        spec["hedged"] = True
    assert one(spec).status == status


def test_the_thermal_drift_is_twenty_times_smaller_in_bare_hollow_core():
    assert one({"thermal_delay_coefficient_ps_per_km_c": 2, "length_km": 10, "temperature_change_c": 20,
                "claimed_delay_drift_ps": 400}).passed
    cooling = one({"thermal_delay_coefficient_ps_per_km_c": 40, "length_km": 10, "temperature_change_c": -20,
                   "claimed_delay_drift_ps": 8000})
    assert cooling.status == "MISMATCH"                                    # a fall in temperature shortens it


def test_the_membrane_resonances_fall_as_one_over_the_order():
    first = one({"membrane_thickness_m": 5e-7, "membrane_index": 1.444, "claimed_resonance_wavelength_m": 1.0417e-6})
    second = one({"membrane_thickness_m": 5e-7, "membrane_index": 1.444, "resonance_order": 2,
                  "claimed_resonance_wavelength_m": 5.2085e-7})
    assert first.passed and second.passed
    assert math.isclose(first.data["resonance_wavelength_m"], 2 * second.data["resonance_wavelength_m"])


@pytest.mark.parametrize("order, status, says", [
    (1.5, "ERROR", "resonance_order is not a whole number"),
    (True, "ERROR", "resonance_order"),
    ("2", "CONFIRMED", ""),                                                # a text integer reads as its integer
    (0, "ERROR", "resonance_order >= 1"),
    (None, "ERROR", "resonance_order"),
])
def test_the_resonance_order_is_read_by_the_rule(order, status, says):
    r = one({"membrane_thickness_m": 5e-7, "membrane_index": 1.444, "resonance_order": order,
             "claimed_resonance_wavelength_m": 5.2085e-7})
    assert r.status == status and says in r.detail


def test_a_membrane_no_denser_than_air_has_no_resonance():
    r = one({"membrane_thickness_m": 5e-7, "membrane_index": 1.0, "claimed_resonance_wavelength_m": 1e-6})
    assert r.status == "ERROR" and "membrane_index > 1" in r.detail


# ── the OTDR ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_hollow_core_fault_read_with_the_glass_ior_is_shown_too_near():
    t = 2 * 1.003 * 10_000 / C                                             # the round trip to a fault 10 km out
    assert one({"otdr_round_trip_s": t, "group_index": 1.003, "claimed_distance_m": 10_000}).passed
    wrong = one({"otdr_round_trip_s": t, "group_index": 1.468, "claimed_distance_m": 10_000})
    assert wrong.status == "MISMATCH" and abs(wrong.data["distance_m"] - 6832.4) < 0.1


def test_a_pulse_fills_more_trace_in_hollow_core():
    glass = one({"otdr_pulse_width_s": 1e-9, "group_index": 1.468, "claimed_resolution_m": 0.1021})
    air = one({"otdr_pulse_width_s": 1e-9, "group_index": 1.003, "claimed_resolution_m": 0.1494})
    assert glass.passed and air.passed


def test_a_joint_into_hollow_core_reads_fifteen_db_one_way_and_a_gain_the_other():
    spec = {"otdr_loss_a_to_b_db": 15.3, "otdr_loss_b_to_a_db": -14.7}
    r = one(dict(spec, claimed_event_loss_db=0.30))
    assert r.passed and r.data["backscatter_step_db"] == pytest.approx(30.0) and r.data["gain_shown_from"] == "B"
    one_way = one(dict(spec, claimed_event_loss_db=15.3))
    assert one_way.status == "MISMATCH" and "A->B reading alone" in one_way.detail
    other = one(dict(spec, claimed_event_loss_db=-14.7))
    assert other.status == "MISMATCH" and "B->A reading alone" in other.detail


def test_reflectance_and_peak_height_undo_each_other():
    R, bc, tau = -45.0, -81.7, 1e-8
    H = 5 * math.log10(1 + 10 ** ((R - bc - 10 * math.log10(tau / 1e-9)) / 10))
    r = one({"otdr_backscatter_db_1ns": bc, "otdr_pulse_width_s": tau, "otdr_peak_height_db": H,
             "claimed_reflectance_db": R})
    assert r.passed and abs(r.data["reflectance_db"] - R) < 1e-9


def test_dropping_the_minus_one_misreads_a_small_peak_by_four_db():
    spec = {"otdr_backscatter_db_1ns": -81.7, "otdr_pulse_width_s": 1e-8, "otdr_peak_height_db": 1.0}
    approx = -81.7 + 10 + 2 * 1.0                                          # BC + 10 log10(10) + 10 log10(10^(H/5))
    r = one(dict(spec, claimed_reflectance_db=approx))
    assert r.status == "MISMATCH" and abs(r.data["band"]["off_by"]) > 4.3


# ── refusals: what each check will not read ──────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("spec, says", [
    ({"group_index": 0, "length_km": 1, "claimed_delay_s": 1e-6}, "group_index must be > 0"),
    ({"group_index": 1.468, "length_km": -1, "claimed_delay_s": 1e-6}, "length_km >= 0"),
    ({"group_index": "fast", "length_km": 1, "claimed_delay_s": 1e-6}, "must be numeric"),
    ({"group_index": 1.0, "reference_group_index": -1.468, "claimed_latency_reduction": 0.3}, "must be > 0"),
    ({"thermal_delay_coefficient_ps_per_km_c": float("inf"), "length_km": 1, "temperature_change_c": 1,
      "claimed_delay_drift_ps": 1}, "finite"),
    ({"otdr_round_trip_s": -1e-6, "group_index": 1.468, "claimed_distance_m": 100}, "otdr_round_trip_s >= 0"),
    ({"otdr_pulse_width_s": 0, "group_index": 1.468, "claimed_resolution_m": 1}, "must be > 0"),
    ({"otdr_repetition_hz": 0, "group_index": 1.468, "claimed_range_m": 1}, "must be > 0"),
    ({"otdr_loss_a_to_b_db": float("nan"), "otdr_loss_b_to_a_db": 0.1, "claimed_event_loss_db": 0.1}, "finite"),
    ({"otdr_backscatter_db_1ns": -81.7, "otdr_pulse_width_s": 1e-8, "otdr_peak_height_db": 0,
      "claimed_reflectance_db": -50}, "a peak of 0 dB is no reflection"),
    ({"otdr_backscatter_db_1ns": -81.7, "otdr_pulse_width_s": 1e-8, "otdr_peak_height_db": 1e-20,
      "claimed_reflectance_db": -50}, "below what a double can tell"),
])
def test_each_check_refuses_what_it_cannot_read(spec, says):
    r = one(spec)
    assert r.status == "ERROR" and says in r.detail, r.detail
    assert verdict(spec) == "SYSTEM_ERROR"


def test_a_claim_that_is_not_finite_is_false():
    r = one({"group_index": 1.468, "length_km": 1, "claimed_delay_s": float("inf")})
    assert r.status == "MISMATCH"


def test_a_caller_can_tighten_a_window_but_never_widen_it():
    spec = {"group_index": 1.468, "length_km": 1, "claimed_delay_s": 4.9e-6}
    assert one(spec).passed                                                # 0.07% off, inside the 0.1% default
    assert one(dict(spec, tolerance=1e-4)).status == "MISMATCH"
    wide = {"group_index": 1.468, "length_km": 1, "claimed_delay_s": 5e-6, "tolerance": 0.5}
    assert one(wide).status == "MISMATCH"                                  # 2% off; 0.5 is clamped to 0.001


# ── the door: the schema knows the fields ────────────────────────────────────────────────────────────────────────
def test_the_schema_accepts_every_new_field_and_names_a_misspelling():
    for _check, true, _false in CASES:
        assert validate_steps([{"id": "s", "domain": "photonics", "spec": {"PHOT_VERIFY": true}}]) == []
    bad = validate_steps([{"id": "s", "domain": "photonics",
                           "spec": {"PHOT_VERIFY": {"group_index": 1.468, "length_km": 1, "claimed_delay_sec": 4.9e-6}}}])
    assert bad and bad[0]["field"] == "claimed_delay_sec" and "claimed_delay_s" in bad[0]["nearest"]["claimed_delay_sec"]
