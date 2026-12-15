"""THE FORMULA'S RANGE (2026-12-06). A check recomputes a claim with a formula, and outside the range where that formula
holds it answered as surely as inside: the read-only audit of 2026-12-02 found 15 checks that confirmed the formula's
value where it does not hold, or refuted the true one. Now there is one way to answer there (verifiers.base):

  * outside_range: no verdict, and the reason said in the asking's own figures (an input past what the formula is
    for: a speed past light, a height under the one a fit starts at, a temperature outside a fit's span);
  * held_in_range: where a fuller law exists, the formula's verdict stands only where that law gives the same one, so
    the formula's own approximation never decides a verdict.

Every case of the audit is pinned here with the audit's own figures, beside the ordinary values each check answered
before, which it must answer to the last bit as it did."""
from __future__ import annotations

import math

from concordance_core.derivation import _reduce_domain_results, verify_derivation
from concordance_core.verifiers import (acoustics, astronomy, atomic, chemistry, condensed_matter, economics, medicine,
                                   meteorology, oceanography, optics, photonics, physics)
from concordance_core.verifiers.base import (band, confirm, error, held_in_range, outside_range, rounding_allowance,
                                        VerifierResult)

C = 299792458.0
RULE_AT_1 = economics._RULE_OF_72.value(rate_percent=1)      # the rule's own value at 1%, from the check itself


def _open(r: VerifierResult, *words: str) -> None:
    """r is a decline outside the range: no verdict, no band, the reason given, and every word of it present."""
    assert r.status == "NOT_APPLICABLE", (r.status, r.detail)
    assert r.detail.startswith("neither confirmed nor refuted, outside the range of"), r.detail
    assert isinstance((r.data or {}).get("outside_range"), dict) and r.data["outside_range"]["why"]
    assert "band" not in r.data and "counterexample" not in r.data
    for w in words:
        assert w in r.detail, (w, r.detail)


# ── the two helpers ────────────────────────────────────────────────────────────────────────────────────────────────
def test_outside_range_is_no_verdict_with_its_reason():
    r = outside_range("x.check", "the speed 4e+08 m/s is past light", {"band": {"low": 1}, "v": 4e8}, formula="F")
    _open(r, "outside the range of F: the speed 4e+08 m/s is past light")
    assert r.data["v"] == 4e8 and r.data["outside_range"] == {"formula": "F", "why": "the speed 4e+08 m/s is past light"}


def test_held_in_range_returns_the_verdict_itself_where_the_law_agrees():
    for claim in (10.0, 10.4, 12.0):
        first = band("x", 10.0, claim, 0.5, "v")
        assert held_in_range(first, [10.1], formula="F", fuller="L") is first


def test_held_in_range_takes_back_a_confirmation_the_law_refutes_and_a_refutation_it_confirms():
    held = band("x", 10.0, 10.4, 0.5, "v")                 # inside the formula's window, outside the law's
    _open(held_in_range(held, [11.0], formula="F", fuller="L"), "it gives 10", "L gives 11",
          "inside the window of ±0.5 around the first and outside it around the second")
    refuted = band("x", 10.0, 10.8, 0.5, "v")              # outside the formula's window, inside the law's
    _open(held_in_range(refuted, [11.0], formula="F", fuller="L"), "outside the window", "inside it around the second")


def test_a_confirmation_stands_only_inside_every_value_a_refutation_only_outside_them_all():
    first = band("x", 10.0, 10.2, 0.5, "v")
    assert held_in_range(first, [9.9, 10.6], formula="F", fuller="L") is first
    _open(held_in_range(first, [9.9, 10.8], formula="F", fuller="L"), "from 9.9 to 10.8")
    far = band("x", 10.0, 13.0, 0.5, "v")
    assert held_in_range(far, [9.9, 10.8], formula="F", fuller="L") is far


def test_the_law_takes_nothing_back_by_the_engines_own_rounding():
    actual = 1.0
    edge = band("x", actual, actual + 0.5, 0.5, "v")         # at the very edge of its window
    assert edge.status == "CONFIRMED"
    off = actual - 2 * rounding_allowance(actual) / 8         # the law a few parts in 2**52 away, on the far side
    assert held_in_range(edge, [off], formula="F", fuller="L") is edge
    assert held_in_range(edge, [actual - 1e-9], formula="F", fuller="L").status == "NOT_APPLICABLE"


def test_held_in_range_passes_through_what_is_neither_verdict_and_declines_on_no_finite_value():
    for r in (error("x", "bad"), confirm("x", "no band")):
        assert held_in_range(r, [1.0], formula="F", fuller="L") is r
    _open(held_in_range(band("x", 1.0, 1.0, 0.1, "v"), [math.inf], formula="F", fuller="L"), "no finite value")


def test_an_outside_range_decline_keeps_the_step_open_beside_a_confirmation():
    step = _reduce_domain_results([confirm("a", "fine"), outside_range("b", "past it", formula="F")])
    assert step["status"] == "NOT_APPLICABLE" and "outside the range of F" in step["detail"]
    assert "limit" not in step["data"]


# ── the audit's fifteen, with its own figures ──────────────────────────────────────────────────────────────────────
def test_kinetic_energy_at_nine_tenths_of_light_is_no_verdict_either_way():
    v, m = 0.9 * C, 2.0
    classical, relativistic = 0.5 * m * v * v, (1 / math.sqrt(1 - 0.81) - 1) * m * C * C
    ke = physics.verify_kinetic_energy_basic
    for claim in (classical, relativistic):
        _open(ke({"mass_kg": m, "velocity_m_per_s": v, "claimed_kinetic_energy_J": claim}),
              "the relativistic kinetic energy (γ − 1) m c²")
    assert ke({"mass_kg": m, "velocity_m_per_s": v, "claimed_kinetic_energy_J": 0.0}).status == "MISMATCH"
    _open(ke({"mass_kg": m, "velocity_m_per_s": C, "claimed_kinetic_energy_J": 1.0}), "at or past the speed of light")
    assert ke({"mass_kg": 2, "velocity_m_per_s": 3, "claimed_kinetic_energy_J": 9}).status == "CONFIRMED"
    assert ke({"mass_kg": 2, "velocity_m_per_s": 3, "claimed_kinetic_energy_J": 10}).status == "MISMATCH"


def test_kinematics_past_the_speed_of_light():
    km = physics.verify_kinematic_motion
    _open(km({"v0": 0, "a": 10, "t": 1e8, "claimed_displacement": 5e16}), "the speed would reach 1e+09 m/s")
    assert km({"v0": 0, "a": 9.81, "t": 2, "claimed_displacement": 19.62}).status == "CONFIRMED"
    assert km({"v0": C, "a": 0, "t": 1, "claimed_displacement": C}).status == "CONFIRMED"      # light, unaccelerated


def test_de_broglie_of_an_electron_at_nine_tenths_of_light():
    db = optics.verify_de_broglie
    me = 9.1093837015e-31
    for claim in (2.696e-12, 1.175e-12):                    # the slow form's value and the true one
        _open(db({"mass_kg": me, "velocity_m_s": 0.9 * C, "claimed_de_broglie_m": claim}), "γ m v")
    assert db({"mass_kg": me, "velocity_m_s": 1e3, "claimed_de_broglie_m": 6.62607015e-34 / (me * 1e3)}).status == "CONFIRMED"
    assert db({"momentum_kg_m_s": 1e-24, "claimed_de_broglie_m": 6.62607015e-10}).status == "CONFIRMED"


def test_bohr_levels_at_uranium_and_at_hydrogen():
    lv = atomic.verify_energy_level
    for claim in (-115159.0, -132280.0):                    # Bohr's value at Z = 92, and Dirac's
        _open(lv({"level_n": 1, "level_Z": 92, "claimed_energy_level_eV": claim}), "the Dirac equation")
    assert lv({"level_n": 1, "level_Z": 1, "claimed_energy_level_eV": -13.6057}).status == "CONFIRMED"
    assert lv({"level_n": 2, "level_Z": 1, "claimed_energy_level_eV": -3.4}).status == "CONFIRMED"
    assert lv({"line_lower": 2, "line_upper": 3, "line_Z": 1, "claimed_line_nm": 656.1}).status == "CONFIRMED"
    _open(lv({"level_n": 1, "level_Z": 150, "claimed_energy_level_eV": -300000.0}), "Z α is 1.09")


def test_the_free_electron_fermi_energy_in_a_white_dwarf():
    fe = condensed_matter.verify_fermi_energy
    hbar, me = 1.054571817e-34, 9.1093837015e-31
    slow = hbar ** 2 / (2 * me) * (3 * math.pi ** 2 * 1e36) ** (2 / 3)
    _open(fe({"number_density": 1e36, "claimed_fermi_J": slow}), "the relativistic Fermi energy")
    copper = hbar ** 2 / (2 * me) * (3 * math.pi ** 2 * 8.5e28) ** (2 / 3)
    assert fe({"number_density": 8.5e28, "claimed_fermi_J": copper}).status == "CONFIRMED"


def test_second_harmonic_never_more_out_than_in():
    sh = photonics.verify_second_harmonic
    _open(sh({"reference_fundamental_w": 1, "reference_shg_w": 0.5, "test_fundamental_w": 10, "claimed_shg_w": 50}),
          "50 W of second harmonic out of 10 W in")
    _open(sh({"reference_fundamental_w": 1, "reference_shg_w": 2, "test_fundamental_w": 1, "claimed_shg_w": 2}),
          "2 W of second harmonic out of 1 W in")
    assert sh({"reference_fundamental_w": 1, "reference_shg_w": 0.01, "test_fundamental_w": 2,
               "claimed_shg_w": 0.04}).status == "CONFIRMED"


def test_double_slit_and_rayleigh_at_wide_angles():
    ds, ry = optics.verify_double_slit, optics.verify_rayleigh_diffraction
    for claim in (0.5, 0.577):                              # λ/d = 0.5: the small-angle value and the true one
        _open(ds({"wavelength_m": 5e-7, "slit_separation_m": 1e-6, "screen_distance_m": 1, "claimed_fringe_spacing_m": claim}),
              "L·tan(asin(λ/d))")
    _open(ds({"wavelength_m": 1e-6, "slit_separation_m": 5e-7, "screen_distance_m": 1, "claimed_fringe_spacing_m": 2}),
          "no first bright fringe")
    assert ds({"wavelength_m": 5e-7, "slit_separation_m": 1e-4, "screen_distance_m": 1,
               "claimed_fringe_spacing_m": 5e-3}).status == "CONFIRMED"
    _open(ry({"wavelength_m": 2e-6, "aperture_m": 1e-6, "claimed_diffraction_rad": 2.44}), "no first dark ring")
    assert ry({"wavelength_m": 5e-7, "aperture_m": 0.1, "claimed_diffraction_rad": 6.1e-6}).status == "CONFIRMED"


def test_doppler_when_either_party_outruns_the_wave():
    dp = acoustics.verify_doppler_shift
    base = {"f_source_hz": 440, "speed_medium_mps": 343}
    _open(dp(dict(base, v_observer_mps=-400, v_source_mps=0, claimed_f_observed_hz=-73.12)), "never reaches it")
    _open(dp(dict(base, v_observer_mps=0, v_source_mps=400, claimed_f_observed_hz=1.0)), "outruns its own waves")
    assert dp(dict(base, v_observer_mps=0, v_source_mps=10, claimed_f_observed_hz=440 * 343 / 333)).status == "CONFIRMED"


def test_escape_velocity_inside_the_horizon():
    gs = astronomy.verify_gravitational_scale
    _open(gs({"escape_mass_kg": 1.989e30, "escape_radius_m": 1e3, "claimed_escape_velocity_m_s": 5.15e8}),
          "Schwarzschild radius")
    assert gs({"escape_mass_kg": 5.972e24, "escape_radius_m": 6.371e6,
               "claimed_escape_velocity_m_s": 11186}).status == "CONFIRMED"


def test_three_medical_fits_outside_what_they_were_made_from():
    _open(medicine.verify_a1c_to_eag({"a1c_pct": 1.0, "claimed_eag_mg_dl": -18.0}), "-18.0 mg/dL")
    assert medicine.verify_a1c_to_eag({"a1c_pct": 7.0, "claimed_eag_mg_dl": 154.2}).status == "CONFIRMED"
    _open(medicine.verify_ibw_devine({"height_in": 30, "claimed_ibw_kg": -19.0}), "under 60")
    assert medicine.verify_ibw_devine({"height_in": 70, "claimed_ibw_kg": 73.0}).status == "CONFIRMED"
    cg = medicine.verify_egfr_cockcroft
    _open(cg({"age_years": 150, "weight_kg": 70, "serum_creatinine": 1.0, "claimed_egfr": -9.7}), "-9.7 mL/min")
    _open(cg({"age_years": 10, "weight_kg": 30, "serum_creatinine": 0.5, "claimed_egfr": 108.3}), "under 18")
    assert cg({"age_years": 40, "weight_kg": 70, "serum_creatinine": 1.0, "claimed_egfr": 97.2}).status == "CONFIRMED"


def test_the_rule_at_one_percent_and_at_eight():
    r72 = economics.verify_rule_of_72
    per_period = math.log(2) / math.log1p(0.01)              # 69.66: compounding once a period at 1%
    for claim in (RULE_AT_1, round(per_period, 2)):
        _open(r72({"rate_percent": 1, "claimed_doubling_years": claim}), "compounding once a period")
    assert r72({"rate_percent": 1, "claimed_doubling_years": 5}).status == "MISMATCH"
    assert r72({"rate_percent": 8, "claimed_doubling_years": 9}).status == "CONFIRMED"
    # the advice offers only a wording that the check, asked it, confirms: at 1% the rule's own value no longer
    told = r72({"rate_percent": 1, "claimed_doubling_years": 70.0, "claimed_doubling_years_as_written": "70"})
    assert told.status == "MISMATCH" and "'about 70 years' would hold" in told.detail
    assert f"'{RULE_AT_1:.1f} years'" not in told.detail


def test_ph_past_zero_to_fourteen_is_no_verdict_not_a_refutation():
    _open(chemistry.verify_ph_classification({"pH": -1, "claimed_classification": "acid"}), "pH -1 lies outside 0 to 14")
    assert chemistry.verify_ph_classification({"pH": 3, "claimed_classification": "acid"}).status == "CONFIRMED"


def test_magnus_outside_the_span_it_was_fit_over():
    _open(meteorology.verify_dew_point({"temperature_c": -60, "relative_humidity_pct": 50, "claimed_dew_point_c": -63}),
          "-40 °C to +50 °C", "the temperature -60 °C")
    _open(meteorology.verify_dew_point({"temperature_c": 10, "relative_humidity_pct": 1, "claimed_dew_point_c": -42}),
          "the dew point it gives")
    _open(meteorology.verify_saturation_vapor_pressure({"temperature_c_for_es": 60,
                                                        "claimed_saturation_vapor_pressure_hpa": 199.0}), "60 °C")
    assert meteorology.verify_dew_point({"temperature_c": 25, "relative_humidity_pct": 60,
                                         "claimed_dew_point_c": 16.7}).status == "CONFIRMED"


def test_the_guards_that_said_error_now_say_why():
    _open(meteorology.verify_heat_index({"temperature_f": 70, "relative_humidity_pct_for_hi": 50,
                                         "claimed_heat_index_f": 70}), "T ≥ 80°F")
    _open(meteorology.verify_wind_chill({"temperature_f_for_wc": 60, "wind_speed_mph": 10,
                                         "claimed_wind_chill_f": 60}), "T ≤ 50°F")
    _open(meteorology.verify_wind_chill_metric({"temp_c": 15, "wind_kmh": 20, "claimed_wc_c": 15}), "T < 10°C")
    _open(acoustics.verify_doppler_shift({"f_source_hz": 440, "speed_medium_mps": 343, "v_observer_mps": 0,
                                          "v_source_mps": 343, "claimed_f_observed_hz": 1}), "343 m/s")


def test_pressure_deeper_than_any_ocean():
    _open(oceanography.verify_pressure_at_depth({"depth_m": 1e6, "claimed_pressure_Pa": 1e10}), "deeper than any ocean")
    o = oceanography
    at_ten = (o._P_ATM + o._RHO_SEAWATER * o._G * 10) / o._P_ATM
    assert o.verify_pressure_at_depth({"depth_m": 10, "claimed_pressure_atm": at_ten}).status == "CONFIRMED"


# ── the edges, each where a defect planted at it would pass (2026-12-06) ───────────────────────────────────────────
def test_a_refutation_inside_the_span_of_the_laws_values_is_taken_back_at_either_end():
    first = band("x", 10.0, 12.0, 0.5, "v")                 # refuted by the formula
    _open(held_in_range(first, [9.0, 14.0], formula="F", fuller="L"), "from 9 to 14")
    _open(held_in_range(first, [14.0, 9.0], formula="F", fuller="L"), "from 9 to 14")
    assert held_in_range(first, [9.0, 11.0], formula="F", fuller="L") is first     # 12 is past 11 + 0.5


def _dirac_eV(Z: int, n: int, k: int) -> float:
    """The Dirac level of a point nucleus, worked here apart from the check (CODATA 2018: m_e c^2, alpha)."""
    za = Z * 7.2973525693e-3
    big_n = n - k + math.sqrt(k * k - za * za)
    return 510998.95 * (1 / math.sqrt(1 + (za / big_n) ** 2) - 1)


def test_the_upper_level_of_a_shell_and_the_shorter_line_are_dirac_values_too():
    """At Z = 80, Bohr's E_2 is -21,769 eV and Dirac's levels of shell 2 run from -24,622 (j = 1/2) to -22,254 eV
    (j = 3/2). A claim of the upper level is one Bohr refutes and Dirac holds: no verdict. So is the 2p3/2 to 1s line,
    the shortest of the shell's lines to the ground."""
    lv = atomic.verify_energy_level
    upper = _dirac_eV(80, 2, 2)
    _open(lv({"level_n": 2, "level_Z": 80, "claimed_energy_level_eV": upper}), "from -24,622.16")
    shortest_nm = 1239.84198 / (upper - _dirac_eV(80, 1, 1))
    _open(lv({"line_lower": 1, "line_upper": 2, "line_Z": 80, "claimed_line_nm": shortest_nm}), "the Dirac equation")
    longest_nm = 1239.84198 / (_dirac_eV(80, 2, 1) - _dirac_eV(80, 1, 1))
    _open(lv({"line_lower": 1, "line_upper": 2, "line_Z": 80, "claimed_line_nm": longest_nm}), "the Dirac equation")
    assert lv({"line_lower": 1, "line_upper": 2, "line_Z": 80, "claimed_line_nm": 0.03}).status == "MISMATCH"


def test_light_itself_and_past_it_between_one_and_two():
    km, db = physics.verify_kinematic_motion, optics.verify_de_broglie
    _open(km({"v0": 1.5 * C, "a": 0, "t": 1, "claimed_displacement": 1.5 * C}), "the speed would reach")
    _open(km({"v0": C, "a": -1, "t": 1, "claimed_displacement": C - 0.5}), "the speed would reach")   # at light, accelerated
    _open(db({"mass_kg": 9.1093837015e-31, "velocity_m_s": 1.5 * C, "claimed_de_broglie_m": 1e-12}),
          "at or past the speed of light")
    _open(db({"mass_kg": 9.1093837015e-31, "velocity_m_s": C, "claimed_de_broglie_m": 1e-12}),
          "at or past the speed of light")


def test_the_wide_angle_edges_of_the_slit_and_the_aperture():
    ds, ry = optics.verify_double_slit, optics.verify_rayleigh_diffraction
    _open(ds({"wavelength_m": 1e-6, "slit_separation_m": 1e-6, "screen_distance_m": 1, "claimed_fringe_spacing_m": 1}),
          "no first bright fringe")                          # λ/d exactly 1: the fringe at ninety degrees
    _open(ry({"wavelength_m": 1e-6, "aperture_m": 1e-6, "claimed_diffraction_rad": 1.22}), "no first dark ring")
    for claim in (0.5, math.asin(0.5)):                      # 1.22 λ/D = 0.5: the small-angle value and the true one
        _open(ry({"wavelength_m": 5e-7, "aperture_m": 1.22e-6, "claimed_diffraction_rad": claim}), "asin(1.22·λ/D)")


def test_each_range_at_its_own_edge():
    dp = acoustics.verify_doppler_shift
    _open(dp({"f_source_hz": 440, "speed_medium_mps": 343, "v_observer_mps": -343, "v_source_mps": 0,
              "claimed_f_observed_hz": 0.0}), "never reaches it")                     # receding at the wave speed
    gs = astronomy.verify_gravitational_scale
    horizon = 2 * 6.67430e-11 * 1.989e30 / C ** 2
    _open(gs({"escape_mass_kg": 1.989e30, "escape_radius_m": horizon, "claimed_escape_velocity_m_s": C}),
          "Schwarzschild radius")
    zero = 46.7 / 28.7                                       # the A1C at which the fit gives a glucose of 0 mg/dL
    assert 28.7 * zero - 46.7 == 0.0
    _open(medicine.verify_a1c_to_eag({"a1c_pct": zero, "claimed_eag_mg_dl": 0.0}), "mg/dL")
    cg = medicine.verify_egfr_cockcroft
    _open(cg({"age_years": 17, "weight_kg": 70, "serum_creatinine": 1.0, "claimed_egfr": 120.0}), "under 18")
    assert cg({"age_years": 18, "weight_kg": 70, "serum_creatinine": 1.0,
               "claimed_egfr": 118.6}).status == "CONFIRMED"
    _open(medicine.verify_ibw_devine({"height_in": 59, "claimed_ibw_kg": 47.7}), "under 60")
    assert medicine.verify_ibw_devine({"height_in": 60, "claimed_ibw_kg": 50.0}).status == "CONFIRMED"
    o = oceanography
    for depth, deep in ((11000, False), (11500, True)):
        atm = (o._P_ATM + o._RHO_SEAWATER * o._G * depth) / o._P_ATM
        r = o.verify_pressure_at_depth({"depth_m": depth, "claimed_pressure_atm": atm})
        assert (r.status == "NOT_APPLICABLE") is deep and (r.status == "CONFIRMED") is not deep, (depth, r.detail)


# ── through a whole asking ─────────────────────────────────────────────────────────────────────────────────────────
def test_a_packet_outside_the_range_reads_incomplete_with_its_reason():
    v = 0.9 * C
    res = verify_derivation([{"id": "k", "domain": "physics", "spec": {"PHYS_VERIFY": {
        "mass_kg": 2, "velocity_m_per_s": v, "claimed_kinetic_energy_J": 0.5 * 2 * v * v}}}])
    assert res["verdict"] == "INCOMPLETE", res["verdict"]
    assert "outside the range of KE = ½ m v²" in res["trail"][0]["detail"]


def test_the_plain_sentence_at_one_percent_is_no_longer_refuted():
    import os
    import tempfile
    os.environ.setdefault("CONCORDANCE_DATA_DIR", tempfile.mkdtemp(prefix="nh-range-"))
    from concordance_core.audit import audit
    from concordance_core.config import EngineConfig
    out = audit("At 1% annual interest, money doubles in 69.7 years.", EngineConfig("secular"), seal=False,
                index=False, card=False)
    assert out["verdict"] == "INCOMPLETE", out["verdict"]
    assert any("compounding once a period" in str(r.get("detail")) for r in out["results"])
