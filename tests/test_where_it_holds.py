"""WHERE A FORMULA HOLDS (2026-12-07), the rest of the range audit of 2026-12-02.

Some formulas hold only under a condition the asking does not carry: the ideal gas law for a gas far from condensing,
F = m a far below the speed of light, Hooke's law below the elastic limit, the deep-water wave speed in water deeper
than half a wavelength. The check cannot tell whether the asking is inside, so it keeps its verdict and says what the
verdict is by and where that holds (verifiers.base.where_it_holds), as the dosage check says it judges arithmetic only.
Every such check is pinned here: its status and data exactly as the formula alone gives them, the sentence added.

Where the asking does show the formula is past its range, there is no verdict (outside_range), and each new guard is
pinned at its edge: Clausius-Clapeyron where it gives no temperature at all, Tanaka's maximum heart rate under 18,
Bragg's law and a grating order where no angle has the sine."""
from __future__ import annotations

import math

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import (astronomy, condensed_matter, exercise_science, hydrology, materials_science,
                                   oceanography, photonics, physics, thermodynamics)
from concordance_core.verifiers.base import band, error, na, where_it_holds, VerifierResult


def _open(r: VerifierResult, *words: str) -> None:
    """r is a decline outside the range: no verdict, no band, the reason given, and every word of it present."""
    assert r.status == "NOT_APPLICABLE", (r.status, r.detail)
    assert r.detail.startswith("neither confirmed nor refuted, outside the range of"), r.detail
    assert isinstance((r.data or {}).get("outside_range"), dict) and r.data["outside_range"]["why"]
    assert "band" not in r.data
    for w in words:
        assert w in r.detail, (w, r.detail)


# ── the helper ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_verdict_keeps_its_status_and_data_and_says_where_its_law_holds():
    for claim in (10.0, 12.0):                              # a confirmation, then a refutation
        first = band("x.check", 10.0, claim, 0.5, "v", {"formula": "v = f"})
        r = where_it_holds(first, "By f, which holds here.")
        assert r.status == first.status and r.name == first.name
        assert r.detail == first.detail + ". By f, which holds here."
        assert r.data == dict(first.data, scope="By f, which holds here.")


def test_no_verdict_is_returned_as_it_is():
    for first in (na("x.check", "no artifact"), error("x.check", "must be numeric")):
        assert where_it_holds(first, "By f.") is first


def test_a_detail_that_ends_a_sentence_gets_no_second_full_stop():
    first = VerifierResult("x.check", "CONFIRMED", "it holds.", {"a": 1})
    assert where_it_holds(first, "By f.").detail == "it holds. By f."


# ── every check whose range the asking cannot show ─────────────────────────────────────────────────────────────────
# (module, function, an ordinary asking that holds, the claim's key, a claim that is refuted)
SCOPED = [
    (thermodynamics, "verify_ideal_gas_law",
     dict(volume_m3=0.022414, moles=1, temperature_K=273.15, claimed_pressure_Pa=101325), "claimed_pressure_Pa", 2e5),
    (thermodynamics, "verify_ideal_gas_law",
     dict(pressure_Pa=101325, moles=1, temperature_K=273.15, claimed_volume_m3=0.022414), "claimed_volume_m3", 0.03),
    (thermodynamics, "verify_ideal_gas_law",
     dict(pressure_Pa=101325, volume_m3=0.022414, moles=1, claimed_temperature_K=273.15), "claimed_temperature_K", 300),
    (thermodynamics, "verify_specific_heat",
     dict(mass_kg=1, specific_heat_J_per_kgK=4186, delta_T_K=10, claimed_heat_J=41860), "claimed_heat_J", 50000),
    (thermodynamics, "verify_entropy_change",
     dict(heat_J=1000, temperature_K=300, claimed_entropy_change_J_per_K=3.3333), "claimed_entropy_change_J_per_K", 4),
    (thermodynamics, "verify_clausius_clapeyron",
     dict(latent_heat_J_per_mol=40660, t_ref_K=373.15, p_ref=101325, pressure=70000, claimed_boiling_point_K=362.9),
     "claimed_boiling_point_K", 340),
    (hydrology, "verify_manning_velocity",
     dict(manning_n=0.03, hydraulic_radius_m=1, slope=0.001, claimed_velocity_m_s=1.0541), "claimed_velocity_m_s", 2),
    (hydrology, "verify_darcy_velocity",
     dict(darcy_K_m_s=1e-4, hydraulic_gradient=0.01, claimed_darcy_velocity_m_s=1e-6), "claimed_darcy_velocity_m_s",
     2e-6),
    (hydrology, "verify_rational_runoff",
     dict(runoff_coefficient=0.5, rainfall_intensity=2, drainage_area=10, claimed_runoff=10), "claimed_runoff", 12),
    (condensed_matter, "verify_dulong_petit",
     dict(claimed_molar_heat_capacity=24.94), "claimed_molar_heat_capacity", 30),
    (oceanography, "verify_deep_water_wave_speed",
     dict(wavelength_m=100, claimed_wave_speed_m_per_s=12.49), "claimed_wave_speed_m_per_s", 15),
    (astronomy, "verify_kepler_third_law",
     dict(orbital_period_years=1, semi_major_axis_au=1, claimed_kepler_consistent=True), "claimed_kepler_consistent",
     False),
    (physics, "verify_newtons_second_law",
     dict(mass_kg=2, acceleration_m_per_s2=3, claimed_force_N=6), "claimed_force_N", 7),
    (materials_science, "verify_stress_strain",
     dict(youngs_modulus_Pa=200e9, strain=0.001, claimed_stress_Pa=200e6), "claimed_stress_Pa", 300e6),
    (materials_science, "verify_stress_strain",
     dict(youngs_modulus_Pa=200e9, stress_Pa=200e6, claimed_strain=0.001), "claimed_strain", 0.002),
    (materials_science, "verify_thermal_expansion",
     dict(thermal_expansion_coeff=12e-6, original_length_m=10, delta_T_K=50, claimed_delta_length_m=0.006),
     "claimed_delta_length_m", 0.009),
    (exercise_science, "verify_max_heart_rate", dict(age_years=40, claimed_max_hr=180), "claimed_max_hr", 190),
    (exercise_science, "verify_target_heart_rate_zone",
     dict(age_years=40, resting_hr=60, intensity_low=0.6, intensity_high=0.8, claimed_zone_low_bpm=132,
          claimed_zone_high_bpm=156), "claimed_zone_high_bpm", 170),
]


@pytest.mark.parametrize("module, fn, spec, key, wrong", SCOPED,
                         ids=[f"{m.__name__.rsplit('.', 1)[1]}.{f}:{k}" for m, f, _, k, _ in SCOPED])
def test_the_verdict_is_the_formula_s_and_the_sentence_says_where_it_holds(monkeypatch, module, fn, spec, key, wrong):
    for asking, want in ((spec, "CONFIRMED"), (dict(spec, **{key: wrong}), "MISMATCH")):
        said = getattr(module, fn)(asking)
        with monkeypatch.context() as m:
            m.setattr(module, "where_it_holds", lambda r, scope: r)
            alone = getattr(module, fn)(asking)
        assert alone.status == said.status == want, (alone.status, said.status, alone.detail)
        scope = said.data["scope"]
        assert scope and not scope[0].islower() and scope.endswith("."), scope
        assert said.detail == alone.detail.rstrip(". ") + ". " + scope
        assert said.data == dict(alone.data, scope=scope)


def test_a_definition_says_nothing_more():
    """σ = F / A defines the stress: there is no range to state."""
    r = materials_science.verify_stress_strain(dict(force_N=1000, area_m2=0.01, claimed_stress_Pa=1e5))
    assert r.status == "CONFIRMED" and "scope" not in r.data and "Hooke" not in r.detail


def test_the_sentence_reaches_the_door_and_the_verdict_holds():
    j = verify_derivation([{"id": "s", "domain": "physics",
                            "spec": {"PHYS_VERIFY": dict(mass_kg=2, acceleration_m_per_s2=3, claimed_force_N=6)}}])
    assert j["verdict"] == "HOLDS"
    assert any("far slower than light" in str(t.get("detail")) for t in j["trail"] if isinstance(t, dict))


# ── the guards, each at its edge ───────────────────────────────────────────────────────────────────────────────────
WATER = dict(latent_heat_J_per_mol=40660.0, t_ref_K=373.15, p_ref=101325.0)
# where (R/L)·ln(P/P_ref) reaches 1/T_ref, the relation gives no temperature at all
NO_T = WATER["p_ref"] * math.exp(WATER["latent_heat_J_per_mol"] / (thermodynamics._R * WATER["t_ref_K"]))


def test_clausius_clapeyron_gives_no_verdict_past_every_temperature_it_can_give():
    _open(thermodynamics.verify_clausius_clapeyron(dict(WATER, pressure=NO_T * (1 + 1e-9), claimed_boiling_point_K=800)),
          "no temperature", "1/T = -")
    _open(thermodynamics.verify_clausius_clapeyron(dict(WATER, pressure=1e20, claimed_boiling_point_K=800)),
          "at 1e+20 against 101,325 at 373.15 K, with L = 40,660 J/mol")
    below = thermodynamics.verify_clausius_clapeyron(dict(WATER, pressure=NO_T * (1 - 1e-9), claimed_boiling_point_K=800))
    assert below.status == "MISMATCH" and "critical point" in below.detail, below.detail   # a huge T: the formula's own
    j = verify_derivation([{"id": "s", "domain": "thermodynamics",
                            "spec": {"THERMO_VERIFY": dict(WATER, pressure=1e20, claimed_boiling_point_K=800)}}])
    assert j["verdict"] == "INCOMPLETE"


def test_water_past_its_critical_pressure_holds_only_with_the_sentence_that_says_so():
    """The audit's case: at 1,000 atm, 789 K is the relation's value, and water has no boiling point there. The asking
    carries no critical point, so the verdict stays, and says where the relation describes boiling at all."""
    r = thermodynamics.verify_clausius_clapeyron(dict(WATER, pressure=101325e3, claimed_boiling_point_K=789))
    assert r.status == "CONFIRMED" and "above its critical pressure there is no boiling point" in r.detail


@pytest.mark.parametrize("fn, extra", [
    ("verify_max_heart_rate", dict(claimed_max_hr=195.4)),
    ("verify_target_heart_rate_zone", dict(resting_hr=60, intensity_low=0.6, intensity_high=0.8,
                                           claimed_zone_low_bpm=140, claimed_zone_high_bpm=167)),
])
def test_tanaka_s_maximum_is_for_adults(fn, extra):
    check = getattr(exercise_science, fn)
    _open(check(dict(extra, age_years=17.999)), "an equation for adults", "ages 18 to 81", "the age 17.999 is under 18")
    _open(check(dict(extra, age_years=0)), "the age 0 is under 18")
    at = check(dict(extra, age_years=18))
    assert at.status in ("CONFIRMED", "MISMATCH") and "about 10 beats/min" in at.detail, at.detail
    assert check(dict(extra, age_years=131)).status == "ERROR"          # not an age at all, as before


GRAZING = math.degrees(math.pi / 2)                        # the angle whose sine is 1


def test_bragg_gives_no_verdict_where_no_angle_has_the_sine():
    edge = dict(diff_order=2, wavelength_m=1e-10, plane_spacing_m=1e-10, claimed_theta_deg=GRAZING)   # n·λ/(2d) = 1 exactly
    assert condensed_matter.verify_bragg(edge).status == "CONFIRMED"
    _open(condensed_matter.verify_bragg(dict(edge, wavelength_m=1.0000001e-10)), "n·λ/(2d) is 1", "no reflection")
    _open(condensed_matter.verify_bragg(dict(edge, diff_order=3)), "n·λ/(2d) is 1.5", "no angle has a sine above 1")


def test_a_grating_order_past_the_grazing_angle_is_evanescent_on_either_side():
    edge = dict(grating_period_m=1e-6, order=1, wavelength_m=1e-6, claimed_angle_deg=GRAZING)          # m·λ/d = 1 exactly
    assert photonics.verify_grating_angle(edge).status == "CONFIRMED"
    assert photonics.verify_grating_angle(dict(edge, order=-1, claimed_angle_deg=-GRAZING)).status == "CONFIRMED"
    _open(photonics.verify_grating_angle(dict(edge, wavelength_m=1.0000001e-6)), "|m·λ/d| is 1", "evanescent")
    _open(photonics.verify_grating_angle(dict(edge, order=-2, claimed_angle_deg=-GRAZING)), "|m·λ/d| is 2", "evanescent")
