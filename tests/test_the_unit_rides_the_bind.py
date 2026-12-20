"""THE UNIT RIDES THE BIND (derivation.verify_derivation, verifiers/si_units.py, 2026-12-04).

A bind hands one step's confirmed number to another step's field. The number has a unit, the one its check recorded
(`band.unit`), and the field reads one, the one its name ends in (`battery_wh`). Until now only the number travelled:
a day's kWh bound into a field that reads Wh, with a runtime worked from the numbers as wired, confirmed at every
step and the chain read HOLDS. Measured before, on 8 wrong wirings of 300 chains each (truth from 60-digit decimals):
HOLDS 2,400 of 2,400, the unit named 0 times.

Now, where BOTH units are ones the two closed tables know and they differ, the number is not put in. The step is a
gap that names both units and asks; nothing is converted and nothing is refuted. Where either is unknown, nothing is
said and the bind resolves as it always did.
"""
from __future__ import annotations

import ast
import copy
import os
import re
import sys
import types

import pytest

from concordance_core import bucket
from concordance_core import derivation as D
from concordance_core import verifiers as V
from concordance_core.compute import _UNITS as FACTORS            # the factor table, handed in as derivation.py hands it
from concordance_core.derivation import verify_derivation, verify_step
from concordance_core.receipts import record_from_derivation
from concordance_core.verifiers import si_units as U
from concordance_core.verifiers.base import band, merge_checks


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def step(sid, domain, key, bind=None, **spec):
    out = {"id": sid, "domain": domain, "spec": {key: spec}}
    if bind:
        out["bind"] = bind
    return out


POWER = step("p", "electrical", "ELEC_VERIFY", voltage_V=12, current_A=5, power_W_claim=60)                 # 60 W
SOLAR = step("y", "energy", "ENERGY_VERIFY", panel_W=400, peak_sun_hours=5, system_efficiency=0.8,
             claimed_daily_kwh=1.6)                                                                         # 1.6 kWh
AREA = step("a", "construction", "CONSTR_VERIFY", length_m=5, width_m=4, claimed_rect_area_m2=20)           # 20 m2
FORCE = step("f", "physics", "PHYS_VERIFY", mass_kg=10, acceleration_m_per_s2=2, claimed_force_N=20)        # 20 N
MOVE = step("d", "physics", "PHYS_VERIFY", v0=10, a=0, t=150, claimed_displacement=1500)                    # 1500 m
KWH_INTO_WH = "ENERGY_VERIFY.battery_wh<-y.actual_daily_kwh"


def runtime(bind, **spec):
    return step("r", "energy", "ENERGY_VERIFY", bind, **spec)


def wrong_runtime(claim=20):
    """A day's 1.6 kWh wired into the field that reads Wh; 1.6 / 0.08 is 20, so the numbers as wired agree."""
    return [SOLAR, runtime({"ENERGY_VERIFY.battery_wh": "y.actual_daily_kwh"}, battery_wh=0, load_W=0.08,
                           claimed_runtime_hours=claim)]


def stress(force="f.actual_force_N", area="a.actual_area_m2", claim=1):
    return step("s", "materials_science", "MAT_VERIFY", {"MAT_VERIFY.force_N": force, "MAT_VERIFY.area_m2": area},
                force_N=0, area_m2=0, claimed_stress_Pa=claim)


def co2(ref, claim):
    return step("c", "ecology", "ECO_VERIFY", {"ECO_VERIFY.distance_km": ref}, distance_km=0,
                emission_factor_kg_per_km=0.2, claimed_co2_kg=claim)


def to_km(from_unit="meter", to_value=1.5):
    return step("k", "units", "CONV_VERIFY", {"CONV_VERIFY.from_value": "d.actual_displacement"},
                from_unit=from_unit, to_unit="kilometer", from_value=0, to_value=to_value)


def run(steps):
    out = verify_derivation(steps)
    return out, {t["id"]: t for t in out["trail"]}


# -- the names a unit goes by ------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, name", [
    ("m", "m"), ("m²", "m2"), ("m2", "m2"), ("m³", "m3"), ("km²", "km2"), ("kg/m³", "kg/m3"),
    ("°", "deg"), ("deg", "deg"), ("°C", "degC"), ("°F", "degF"), ("years", "yr"), ("yr", "yr"),
    ("W", "W"), ("Wh", "Wh"), ("kWh", "kWh"), ("kwh", "kWh"), ("wh", "Wh"), ("hz", "Hz"), ("Hz", "Hz"),
    ("db", "dB"), ("kn", "kN"), ("pct", "%"), ("%", "%"), ("hours", "h"), ("seconds", "s"), ("mps", "m/s"),
    ("J/K", "J/K"), ("M", "M"), ("mV", "mV"), ("  kWh ", "kWh"),
    ("kilometers", "km"), ("Kilometer", "km"), ("km.", "km"), ("meter", "m"), ("metre", "m"), ("grams", "g"),
    ("kilograms", "kg"), ("hr", "h"), ("hour", "h"), ("sec", "s"), ("liters", "L"), ("l", "L"),
    ("miles", "mile"), ("mi", "mile"), ("feet", "foot"), ("days", "day"), ("cups", "cup"),
])
def test_the_one_name_a_unit_goes_by(text, name):
    assert U.unit_named(text, FACTORS) == name


@pytest.mark.parametrize("text", [
    "C",                # coulombs in one check, degrees Celsius in another
    "EV", "ev",         # exposure value, and electronvolts
    "kWh/day",          # a day's kWh is handed on as "kWh" by the check that makes it
    "", "   ", None, 5, 1.5, ["m"], {"m": 1}, "m_s", "m_per_s", "kg_m3", "furlong", "w", "k", "v", "mw", "MW",
    "bits/use", "MeV/nucleon", "s⁻¹", "sigma", "$/mo", "/acre", "per", "mol",
])
def test_a_spelling_that_is_not_listed_names_no_unit(text):
    assert U.unit_named(text, FACTORS) is None and U.unit_named(text) is None


@pytest.mark.parametrize("field, unit", [
    ("battery_wh", "Wh"), ("daily_load_kwh", "kWh"), ("load_W", "W"), ("force_N", "N"), ("total_load_kn", "kN"),
    ("area_m2", "m2"), ("volume_m3", "m3"), ("heat_J", "J"), ("intake_kcal", "kcal"), ("temperature_K", "K"),
    ("delta_T_K", "K"), ("T_K", "K"), ("claimed_stress_Pa", "Pa"), ("dead_load_kPa", "kPa"),
    ("distance_km", "km"), ("focal_length_mm", "mm"), ("mass_kg", "kg"), ("claimed_k_kg", "kg"), ("mass_g", "g"),
    ("light_time_s", "s"), ("half_life_seconds", "s"), ("claimed_runtime_hours", "h"), ("age_years", "yr"),
    ("frequency_hz", "Hz"), ("claimed_db", "dB"), ("input_power_dbm", "dBm"), ("theta_deg", "deg"),
    ("resistance_ohm", "ohm"), ("key_bits", "bits"), ("a1c_pct", "%"), ("rate_percent", "%"),
    ("velocity_m_s", "m/s"), ("velocity_m_per_s", "m/s"), ("v_source_mps", "m/s"), ("rho_kg_m3", "kg/m3"),
    ("density_kg_per_m3", "kg/m3"), ("entropy_change_J_per_K", "J/K"), ("intensity_kn_per_m", "kN/m"),
    ("actual_power_W", "W"), ("actual_area_m2", "m2"), ("R_K_from_alpha_ohm", "ohm"), ("max_per_call_s", "s"),
])
def test_the_unit_a_field_s_name_ends_in(field, unit):
    assert U.unit_of_field(field) == unit


@pytest.mark.parametrize("field", [
    "dose_mg_per_kg", "emission_factor_kg_per_km", "coefficient_per_m", "wire_resistance_ohm_per_m",       # behind "per"
    "momentum_kg_m_s", "darcy_K_m_s",                                   # behind another unit word: a longer compound
    "delta_S_J_mol_K", "delta_S_kJ_mol_K", "molar_heat_capacity_J_per_mol_K",                              # behind "mol"
    "mod_m", "a_pow_r_mod_N", "a_times_claimed_mod_m",                                                     # a modulus
    "m_s", "kg", "m", "W",                                              # nothing but the tail: it names no quantity
    "v_s", "length_m2", "carrying_capacity_K", "elo_K", "microstates_W", "shor_N", "row_payoff_A",         # by name
    "rect_w", "perm_k", "temperature_f", "claimed_c", "gate_a", "charge_C", "claimed_hartree_ev",          # one letter, C, ev
    "amount_mol", "generation_kwh_day", "specific_heat_J_per_kgK", "claimed_value", "voltage", "", None, 7,
])
def test_a_unit_is_never_read_out_of_part_of_a_name(field):
    assert U.unit_of_field(field) is None


def test_the_longest_tail_is_the_one_read():
    assert U.unit_of_field("claimed_velocity_m_s") == "m/s"            # never seconds
    assert U.unit_of_field("fluid_density_kg_m3") == "kg/m3"           # never cubic metres
    assert U.unit_of_field("claimed_load_intensity_kn_per_m") == "kN/m"
    assert U.unit_of_field("x_m_per_s") == "m/s" and U.unit_of_field("x_per_s") is None


def test_a_value_reads_the_unit_written_beside_it():
    def read(body, field):
        return U.unit_read_at(body, field, FACTORS)

    body = {"from_unit": "km", "from_value": 3, "to_unit": "Meters", "to_value": 3000}
    assert read(body, "from_value") == "km" and read(body, "to_value") == "m"
    assert read({"from_unit": "furlong"}, "from_value") is None                    # written, and not one we know
    assert read({"from_unit": 7}, "from_value") is None and read({}, "from_value") is None
    assert read({"from_unit": "  "}, "from_value") is None
    assert read(None, "from_value") is None and read("x", "load_W") == "W"
    assert read({"load_unit": "kW"}, "load_W") == "W"                              # only `<x>_value` looks beside it
    assert read({"present_unit": "km"}, "future_value") is None
    assert read({"value": 3, "unit": "kWh"}, "value") == "kWh"                     # the bare pair
    assert read({"xunit": "km"}, "xvalue") is None                                 # a whole word, never a suffix


def test_a_conversion_is_named_only_where_the_factor_table_can_check_it():
    def between(carried, read):
        return U.conversion_between(carried, read, FACTORS)

    assert between("m", "km") == {"from_unit": "meter", "to_unit": "kilometer"}
    assert between("h", "s") == {"from_unit": "hour", "to_unit": "second"}
    assert between("mile", "km") == {"from_unit": "mile", "to_unit": "kilometer"}
    assert between("m", "kg") is None                                  # two kinds of quantity
    assert between("kWh", "Wh") is None                                # the table carries no energy
    assert between("m2", "m3") is None and between(None, "m") is None


@pytest.mark.slow
def test_the_unit_module_reads_no_factor_table_of_its_own():
    """Seventeen domains read verifiers/si_units.py for dimensions. While the reader at its foot imported the factor
    table (compute.py, which also holds the plain-text reader), that file was in the memo closure of every one of
    them, so a stored verdict of theirs would have moved with each change to it. Measured 2026-12-04: compute in the
    closure of 1 domain on main, of 18 with the import. The table is handed in by the one caller that has it."""
    tree = ast.parse(open(U.__file__, encoding="utf-8").read())
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any("compute" in m for m in imported), imported
    reads_the_table = {V.VERIFIERS[d] for d in V.VERIFIERS if "concordance_core.compute" in (bucket.verifier_closure(d) or ())}
    assert reads_the_table == {"concordance_core.verifiers.units"}, reads_the_table       # the conversion check, no other
    assert U.unit_named("km") == "km"                                   # a short name needs no table
    assert U.unit_named("kilometers") is None and U.unit_named("kilometers", FACTORS) == "km"
    assert U.unit_read_at({"from_unit": "Meters"}, "from_value") is None
    assert U.unit_read_at({"from_unit": "Meters"}, "from_value", FACTORS) == "m"
    assert U.conversion_between("m", "km", None) is None and U.conversion_between("m", "km", {}) is None


# -- every field the reader takes a unit from was looked at --------------------------------------------------------
READ = {
    "%": (
        "a1c_pct actual_drop_pct actual_rate_percent actual_winning_pct claimed_at_least_percent "
        "claimed_at_most_percent claimed_drop_pct claimed_ee_percent claimed_percent "
        "claimed_winning_pct clay_pct diff_pct drop_pct ee_percent floor_pct gc_percent issuance_cost_pct margin_pct "
        "product_ee_percent rate_percent relative_humidity_pct sand_pct seed_ee_percent share_percent silt_pct "
        "spherical_error_percent tolerance_pct winning_pct "
    ),
    "A": (
        "current_A "
    ),
    "Ah": (
        "actual_required_Ah claimed_battery_Ah diff_Ah required_Ah "
    ),
    "Hz": (
        "band_high_hz band_low_hz band_span_hz bandwidth_hz center_hz claimed_f_observed_hz claimed_frequency_hz "
        "claimed_fsr_hz claimed_harmonic_hz claimed_image_hz claimed_oscillator_hz diff_hz f_source_hz freq_hz "
        "frequency_hz fsr_hz fundamental_hz image_hz image_offset_hz intermediate_hz oscillator_hz "
        "otdr_repetition_hz photon_frequency_hz qubit_frequency_hz signal_hz tune_high_hz tune_low_hz "
    ),
    "J": (
        "E_F_J E_J actual_heat_J actual_kinetic_energy_J boltzmann_energy_J claimed_J claimed_fermi_J claimed_heat_J "
        "claimed_kinetic_energy_J claimed_phonon_energy_J claimed_planck_energy_J claimed_rest_energy_J fermi_J "
        "heat_J kinetic_energy_J phonon_energy_J "
    ),
    "J/K": (
        "actual_entropy_change_J_per_K claimed_entropy_J_per_K claimed_entropy_change_J_per_K entropy_J_per_K "
        "entropy_change_J_per_K "
    ),
    "K": (
        "T_K T_cold_K T_hot_K boiling_point_K boltzmann_temperature_K claimed_K claimed_boiling_point_K "
        "claimed_debye_temp_K claimed_temperature_K debye_temp_K delta_T_K diff_K predicted_boiling_point_K "
        "scale_height_temp_K t_ref_K temp_K temperature_K thermal_temp_K theta_D_K "
    ),
    "L": (
        "volume_L "
    ),
    "MeV": (
        "BE_per_nucleon_MeV actual_BE_per_nucleon_MeV amu_to_MeV claimed_BE_per_nucleon_MeV claimed_rest_energy_MeV "
        "total_binding_energy_MeV "
    ),
    "N": (
        "actual_force_N claimed_force_N claimed_gravitational_force_N diff_N force_N "
    ),
    "Pa": (
        "P_atm_Pa actual_pressure_Pa claimed_pressure_Pa claimed_stress_Pa pressure_Pa stress_Pa youngs_modulus_Pa "
    ),
    "V": (
        "E_V actual_drop_V cell_V claimed_E_V claimed_V claimed_capacitor_voltage_V claimed_cell_V claimed_drop_V "
        "claimed_loop_sum_V diff_V drop_V e0_V e_anode_V e_cathode_V supply_V system_voltage_V voltage_V "
    ),
    "W": (
        "claimed_W input_W inverter_continuous_W load_W margin_W output_W panel_W peak_load_W power_W "
    ),
    "Wh": (
        "actual_wh battery_wh claimed_wh "
    ),
    "bits": (
        "capacity_bits claimed_bits claimed_capacity_bits claimed_entropy_bits computed_entropy_bits diff_bits "
        "entropy_bits key_bits tolerance_bits "
    ),
    "bpm": (
        "claimed_zone_high_bpm claimed_zone_low_bpm diff_bpm high_bpm low_bpm tolerance_bpm "
    ),
    "dB": (
        "actual_db actual_loss_db backscatter_step_db claimed_db claimed_event_loss_db claimed_loss_db "
        "claimed_reflectance_db claimed_return_loss_db diff_db event_loss_db loss_db otdr_loss_a_to_b_db "
        "otdr_loss_b_to_a_db otdr_peak_height_db reflectance_db return_loss_db tolerance_db "
    ),
    "dBm": (
        "claimed_output_dbm input_power_dbm output_dbm "
    ),
    "deg": (
        "actual_angle_deg actual_bearing_deg actual_critical_angle_deg actual_theta2_deg angle_deg aov_deg "
        "arcl_deg arcv_deg bearing_deg bond_angle_deg central_angle_deg claimed_angle_deg claimed_angle_of_view_deg claimed_bearing_deg "
        "claimed_bond_angle_deg claimed_central_angle_deg claimed_critical_angle_deg claimed_deg "
        "claimed_interior_angle_sum_deg claimed_least_deg claimed_most_deg claimed_separation_deg claimed_theta2_deg "
        "claimed_theta_deg claimed_within_deg compton_angle_deg critical_angle_deg "
        "diff_deg forward_azimuth_deg ideal_bond_angle_deg ideal_central_angle_deg reach_deg reverse_azimuth_deg "
        "separation_deg standard_cutoff_deg sum_deg theta1_deg theta2_deg theta_deg tolerance_deg "
    ),
    "eV": (
        "E_F_eV E_eV claimed_energy_level_eV "
    ),
    "g": (
        "alcohol_g carb_g claimed_g claimed_mass_g fat_g mass_g molar_mass_g protein_g "
    ),
    "h": (
        "actual_offset_hours actual_runtime_hours annual_hours claimed_offset_hours claimed_runtime_hours "
        "claimed_utc_offset_hours clock_hours diff_hours duration_hours offset_hours offset_tolerance_hours overtime_hours "
        "peak_sun_hours regular_hours runtime_hours tz_offset_hours "
    ),
    "kN": (
        "total_load_kn "
    ),
    "kN/m": (
        "actual_intensity_kn_per_m claimed_load_intensity_kn_per_m intensity_kn_per_m tolerance_kn_per_m "
    ),
    "kPa": (
        "actual_total_load_kPa claimed_total_load_kPa dead_load_kPa live_load_kPa snow_load_kPa total_load_kPa "
    ),
    "kWh": (
        "claimed_daily_kwh daily_kwh daily_load_kwh "
    ),
    "kcal": (
        "balance_kcal claimed_balance_kcal claimed_kcal diff_kcal expenditure_kcal intake_kcal tolerance_kcal "
    ),
    "kg": (
        "actual_weight_kg base_kg claimed_co2_kg claimed_ibw_kg claimed_k_kg claimed_mass_kg claimed_n_kg "
        "claimed_p_kg claimed_planck_mass_kg claimed_rebar_weight_kg claimed_weight_kg co2_kg escape_mass_kg "
        "grav_mass_1_kg grav_mass_2_kg ibw_kg mass_1_kg mass_2_kg mass_kg molecular_mass_kg orbit_central_mass_kg "
        "reference_k_kg reference_n_kg reference_p_kg rest_mass_kg schwarzschild_mass_kg surface_gravity_mass_kg "
        "tolerance_ibw_kg tolerance_kg weight_kg "
    ),
    "kg/m3": (
        "claimed_density_kg_per_m3 density_kg_per_m3 fluid_density_kg_m3 rho_kg_m3 rho_seawater_kg_m3 "
    ),
    "km": (
        "claimed_distance_km claimed_geodesic_km diff_km distance_km earth_radius_km geodesic_km length_km miss_km "
        "spherical_error_km spherical_haversine_km tolerance_km "
    ),
    "km2": (
        "area_km2 claimed_area_km2 diff_km2 "
    ),
    "m": (
        "H_m R_m actual_de_broglie_m actual_fringe_spacing_m aperture_m claimed_classical_electron_radius_m "
        "claimed_compton_shift_m claimed_compton_wavelength_m claimed_de_broglie_m claimed_delta_length_m "
        "claimed_distance_m claimed_fringe_spacing_m claimed_hyperfocal_distance_m claimed_light_distance_m "
        "claimed_planck_length_m claimed_range_m claimed_resolution_m claimed_resonance_wavelength_m "
        "claimed_scale_height_m claimed_schwarzschild_radius_m claimed_total_head_m compton_shift_m core_radius_m "
        "de_broglie_m delta_length_m depth_m diff_m distance_m elevation_m escape_radius_m focal_length_m "
        "fringe_spacing_m gap_m grating_period_m grav_separation_m head_m height_m hydraulic_radius_m "
        "image_distance_m length_m light_distance_m membrane_thickness_m object_distance_m orbit_semi_major_m "
        "original_length_m path_length_m perimeter_m photon_wavelength_m plane_spacing_m radius_m range_m "
        "rebar_length_m resolution_m resonance_wavelength_m ring_length_m schwarzschild_radius_m screen_distance_m semi_major_m separation_m "
        "slit_separation_m span_m surface_gravity_radius_m tidal_range_m wall_height_m wavelength_m width_m z_m "
    ),
    "m/s": (
        "c_m_per_s claimed_darcy_velocity_m_s claimed_escape_velocity_m_s claimed_velocity_m_s "
        "claimed_wave_speed_m_per_s lorentz_velocity_m_per_s q_m_s speed_m_per_s speed_medium_mps v_m_s "
        "v_observer_mps v_source_mps velocity_m_per_s velocity_m_s wave_speed_m_per_s "
    ),
    "m2": (
        "actual_area_m2 actual_wall_area_m2 area_m2 claimed_area_m2 claimed_circle_area_m2 claimed_rect_area_m2 "
        "claimed_thomson_cross_section_m2 claimed_wall_area_m2 floor_area_m2 gross_wall_area_m2 lot_area_m2 "
        "openings_m2 paint_area_m2 tile_area_m2 tile_size_m2 tolerance_m2 total_floor_area_m2 wall_area_m2 "
        "window_area_m2 "
    ),
    "m3": (
        "actual_volume_m3 claimed_concrete_m3 claimed_volume_m3 tolerance_m3 volume_m3 "
    ),
    "mV": (
        "E_mV Vm_mV claimed_mV claimed_vm_mV "
    ),
    "mg": (
        "claimed_dose_mg diff_mg dose_mg intake_mg tolerance_mg "
    ),
    "mm": (
        "circle_of_confusion_mm coc_mm focal_length_mm riser_height_mm sensor_dim_mm sensor_dimension_mm tolerance_mm "
        "tread_depth_mm "
    ),
    "ohm": (
        "R_K_from_alpha_ohm Z0_ohm Z_ohm claimed_hall_resistance_ohm claimed_ohm claimed_von_klitzing_ohm "
        "hall_resistance_ohm load_ohm output_resistance_ohm resistance_ohm to_centre_series_reactance_ohm "
        "von_klitzing_ohm z0_ohm z_imag_ohm z_real_ohm "
    ),
    "s": (
        "actual_half_life_seconds claimed_delay_s claimed_half_life_seconds claimed_light_time_s "
        "claimed_orbital_period_s claimed_planck_time_s delay_s diff_seconds duration_seconds elapsed_s "
        "elapsed_seconds half_life_seconds light_time_s max_per_call_s max_per_call_seconds max_total_seconds "
        "otdr_pulse_width_s otdr_round_trip_s required_seconds shutter_seconds target_seconds times_s "
        "tolerance_seconds wait_window_seconds "
    ),
    "yr": (
        "abatement_years actual_doubling_years actual_elapsed_years age_years claimed_age_years "
        "claimed_doubling_years claimed_elapsed_years claimed_years decay_age_years doubling_years elapsed_years "
        "half_life_years "
        "isotope_half_life_years orbital_period_years radiocarbon_sigma_years rounding_years time_years "
    ),
}
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+$")


def _names_in_the_checks():
    vdir = os.path.dirname(U.__file__)
    names = set()
    for fname in sorted(os.listdir(vdir)):
        if fname.endswith(".py"):
            tree = ast.parse(open(os.path.join(vdir, fname), encoding="utf-8").read())
            names |= {n.value for n in ast.walk(tree)
                      if isinstance(n, ast.Constant) and isinstance(n.value, str) and _NAME.match(n.value)}
    return names


def test_every_name_a_unit_is_read_from_is_one_that_was_reviewed():
    """Every name-shaped text in the checks (spec fields and data keys alike) that the reader takes a unit from, against
    the list a person read. A new field ending like a unit fails here until it is read and listed, or named in
    si_units._NOT_A_UNIT with what it is."""
    found = {}
    for name in sorted(_names_in_the_checks()):
        unit = U.unit_of_field(name)
        if unit:
            found.setdefault(unit, []).append(name)
    reviewed = {unit: names.split() for unit, names in READ.items()}
    assert sorted(found) == sorted(reviewed)
    for unit in sorted(found):
        assert found[unit] == reviewed[unit], unit
    # 469 since 2026-12-06: schwarzschild_radius_m, the horizon an escape speed is asked outside of (astronomy)
    # 483 since 2026-12-07: the superheterodyne's fourteen frequencies (electrical), each a frequency in Hz, read
    # 484 since 2026-12-12: decay_age_years, a radiocarbon fraction's age at the 5730-year half-life (archaeology), read
    # 490 since 2026-12-12: ephemeris.separation's six, each an angle on the sky in degrees (claimed_within_deg,
    # claimed_separation_deg, claimed_least_deg, claimed_most_deg, separation_deg, reach_deg), read
    # 496 since 2026-12-12: archaeology.calibration's six, four shares of a calibrated date in percent
    # (claimed_percent, claimed_at_least_percent, claimed_at_most_percent, share_percent) and two spans of years
    # (radiocarbon_sigma_years, rounding_years), read
    # 498 since 2026-12-12: ephemeris.crescent's arcl_deg and arcv_deg, Yallop's arc of light (the Sun-Moon angle) and
    # arc of vision (their difference in altitude), each an angle on the sky in degrees, read
    # 499 since 2026-12-13: ephemeris.separation's clock_hours, [from, to] hours on the date's own clock, read
    assert sum(len(v) for v in found.values()) == 499


def test_the_names_set_aside_are_still_in_the_checks():
    names = _names_in_the_checks()
    assert U._NOT_A_UNIT <= names                                       # an exclusion nothing spells is dead weight
    assert all(U.unit_of_field(n) is None for n in U._NOT_A_UNIT)


def test_every_tail_and_every_name_ends_in_a_name_the_other_table_knows():
    assert set(U._TAILS.values()) <= set(U._RECORDED.values())
    assert all(U.unit_named(v, FACTORS) == v for v in set(U._RECORDED.values()) - {"deg", "degC", "degF", "yr"})
    first = U._first_spellings(FACTORS)
    assert all(row in first for row in U._ROWS)


def test_a_check_s_recorded_unit_agrees_with_the_name_of_its_own_output():
    """Two things written apart: the unit a check hands to `band`, and the name of the output it lands under. Where
    the tables know both, they must be one unit. Run on the packets of this file and on every module's own example."""
    packets = [(s["domain"], s["spec"]) for s in (POWER, SOLAR, AREA, FORCE, MOVE)]
    for domain, path in sorted(V.VERIFIERS.items()):
        mod = sys.modules.get(path) or __import__(path, fromlist=["x"])
        if getattr(mod, "GOLDEN_EXAMPLE", None) and getattr(mod, "GOLDEN_PACKET_KEY", None):
            packets.append((domain, {mod.GOLDEN_PACKET_KEY: dict(mod.GOLDEN_EXAMPLE)}))
    both = 0
    for domain, spec in packets:
        for b in (verify_step(domain, spec).get("refutations") or {}).get("bands") or []:
            said, named = U.unit_named(b.get("unit"), FACTORS), U.unit_of_field("actual_" + str(b.get("what")))
            if said and named:
                both += 1
                assert said == named, (domain, b.get("check"), b.get("what"), b.get("unit"))
    assert both >= 5


# -- the bind ------------------------------------------------------------------------------------------------------
def test_a_number_bound_into_a_field_of_its_own_unit_goes_in_as_before():
    out, t = run([POWER, runtime({"ENERGY_VERIFY.load_W": "p.actual_power_W"}, battery_wh=1200, load_W=0,
                                 claimed_runtime_hours=20)])
    assert out["verdict"] == "HOLDS" and out["gap_at"] is None and out["asks"] == []
    assert t["r"]["status"] == "CONFIRMED" and t["r"]["link_ok"] is True
    assert "unit_mismatch" not in t["r"] and "unresolved_binding" not in t["r"]
    built = {"ENERGY_VERIFY": {"battery_wh": 1200, "load_W": 60.0, "claimed_runtime_hours": 20}}
    assert t["r"]["spec_hash"] == D._spec_hash(built)                   # the source's 60 W is what was checked
    out, t = run([FORCE, AREA, stress()])                               # two binds, each into its own unit
    assert out["verdict"] == "HOLDS" and t["s"]["status"] == "CONFIRMED"
    out, _ = run([POWER, runtime({"ENERGY_VERIFY.load_W": "p.actual_power_W"}, battery_wh=1200, load_W=0,
                                 claimed_runtime_hours=25)])
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "r"       # and a false claim on it is still refuted


def test_a_number_bound_into_a_field_of_another_unit_is_not_put_in():
    steps = wrong_runtime()
    before = copy.deepcopy(steps)
    out, t = run(steps)
    assert steps == before                                              # the caller's packet is not touched
    assert out["verdict"] == "INCOMPLETE" and out["gap_at"] == "r" and out["broken_at"] is None
    assert t["y"]["status"] == "CONFIRMED"                              # the source is right, and says so
    r = t["r"]
    assert r["status"] == "NOT_APPLICABLE" and r["link_ok"] is False
    assert r["detail"] == ("unit mismatch: y.actual_daily_kwh is in kWh and ENERGY_VERIFY.battery_wh reads Wh. "
                           "Nothing was converted and this step was not checked.")
    assert r["unit_mismatch"] == [{"bind": KWH_INTO_WH, "carries": "kWh", "reads": "Wh"}]
    assert r["unresolved_binding"] == [KWH_INTO_WH]
    assert r["guidance"] == {
        "need": "y.actual_daily_kwh in Wh",
        "framing_question": "y.actual_daily_kwh is in kWh and ENERGY_VERIFY.battery_wh reads Wh. Which is meant? "
                            "If Wh, send that value as a step of its own and bind this field to it; nothing is "
                            "converted for you."}
    assert out["asks"] == [{"step": "r", **r["guidance"]}]              # asked once, at the top, in the same words
    assert "refutations" not in r                                       # no check ran: nothing was attempted
    assert r["spec_hash"] == D._spec_hash(steps[1]["spec"])             # and what is named is the packet as sent


def test_the_step_s_check_never_runs_on_the_wrong_quantity(monkeypatch):
    ran = []
    real = D.verify_step
    monkeypatch.setattr(D, "verify_step", lambda domain, spec: (ran.append(domain), real(domain, spec))[1])
    run(wrong_runtime())
    assert ran == ["energy"]                                            # the source; never the step bound to it
    ran.clear()
    run([POWER, runtime({"ENERGY_VERIFY.load_W": "p.actual_power_W"}, battery_wh=1200, load_W=0,
                        claimed_runtime_hours=20)])
    assert ran == ["electrical", "energy"]


@pytest.mark.parametrize("claim", [20, 20000, 0.02, 7, -1])
def test_a_wrong_unit_is_a_gap_whatever_the_claim_built_on_it_says(claim):
    out, t = run(wrong_runtime(claim))
    assert out["verdict"] == "INCOMPLETE" and out["broken_at"] is None and t["r"]["status"] == "NOT_APPLICABLE"


def test_before_this_rule_the_same_chain_held(monkeypatch):
    """The control: with the unit reader answering nothing, the chain is what it was, HOLDS at every step."""
    monkeypatch.setattr(U, "unit_named", lambda text, factors=None: None)
    out, t = run(wrong_runtime())
    assert out["verdict"] == "HOLDS" and t["r"]["status"] == "CONFIRMED" and "unit_mismatch" not in t["r"]


def test_the_order_the_steps_are_listed_in_changes_nothing():
    a, ta = run(wrong_runtime())
    b, tb = run(wrong_runtime()[::-1])
    assert b["verdict"] == a["verdict"] == "INCOMPLETE" and b["gap_at"] == "r"
    assert tb["r"]["unit_mismatch"] == ta["r"]["unit_mismatch"] and tb["r"]["detail"] == ta["r"]["detail"]
    assert b["asks"] == a["asks"]


def test_a_step_that_stands_on_the_refused_one_does_not_hold():
    after = step("z", "energy", "ENERGY_VERIFY", battery_wh=1200, load_W=60, claimed_runtime_hours=20)
    after["uses"] = ["r"]
    out, t = run(wrong_runtime() + [after])
    assert out["verdict"] == "INCOMPLETE" and out["gap_at"] == "r"
    assert t["z"]["builds_on_unconfirmed"] == ["r"] and t["z"]["link_ok"] is False
    assert [a["step"] for a in out["asks"]] == ["r"]


def test_two_kinds_of_quantity_are_refused_and_no_conversion_is_named():
    out, t = run([AREA, step("m", "materials_science", "MAT_VERIFY", {"MAT_VERIFY.volume_m3": "a.actual_area_m2"},
                             volume_m3=0, density_kg_per_m3=1000, claimed_mass_kg=20000)])
    assert out["verdict"] == "INCOMPLETE" and out["gap_at"] == "m"
    assert t["m"]["unit_mismatch"] == [{"bind": "MAT_VERIFY.volume_m3<-a.actual_area_m2", "carries": "m2",
                                        "reads": "m3"}]
    assert "route" not in t["m"]["guidance"] and "route" not in out["asks"][0]


def test_every_bind_that_crosses_is_named_and_the_first_is_asked_about():
    out, t = run([FORCE, AREA, stress(force="a.actual_area_m2", area="f.actual_force_N")])
    s = t["s"]
    assert s["unit_mismatch"] == [
        {"bind": "MAT_VERIFY.force_N<-a.actual_area_m2", "carries": "m2", "reads": "N"},
        {"bind": "MAT_VERIFY.area_m2<-f.actual_force_N", "carries": "N", "reads": "m2"}]
    assert s["detail"] == ("unit mismatch: a.actual_area_m2 is in m2 and MAT_VERIFY.force_N reads N; "
                           "f.actual_force_N is in N and MAT_VERIFY.area_m2 reads m2. "
                           "Nothing was converted and this step was not checked.")
    assert s["guidance"]["need"] == "a.actual_area_m2 in N" and len(out["asks"]) == 1


def test_a_bind_unresolved_for_another_reason_is_named_beside_it():
    out, t = run([FORCE, AREA, stress(force="a.actual_area_m2", area="a.no_such")])
    s = t["s"]
    assert s["unresolved_binding"] == ["MAT_VERIFY.force_N<-a.actual_area_m2", "MAT_VERIFY.area_m2<-a.no_such"]
    assert s["unit_mismatch"] == [{"bind": "MAT_VERIFY.force_N<-a.actual_area_m2", "carries": "m2", "reads": "N"}]
    assert s["detail"].endswith("this step was not checked. Also unresolved: MAT_VERIFY.area_m2<-a.no_such")
    out, t = run([FORCE, AREA, stress(area="a.no_such")])              # and with no unit crossed, the old words
    assert t["s"]["detail"] == "unresolved binding(s): MAT_VERIFY.area_m2<-a.no_such"
    assert "unit_mismatch" not in t["s"] and "guidance" not in t["s"] and out["asks"] == []


def test_a_source_that_is_not_confirmed_is_unresolved_as_before_and_its_unit_is_not_read():
    false_yield = copy.deepcopy(SOLAR)
    false_yield["spec"]["ENERGY_VERIFY"]["claimed_daily_kwh"] = 9
    out, t = run([false_yield, wrong_runtime()[1]])
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "y"
    assert t["r"]["unresolved_binding"] == [KWH_INTO_WH] and "unit_mismatch" not in t["r"]
    assert t["r"]["detail"] == "unresolved binding(s): " + KWH_INTO_WH


# -- the conversion as a step of its own -------------------------------------------------------------------------
def test_metres_into_a_field_that_reads_kilometres_names_the_step_that_would_convert():
    out, t = run([MOVE, co2("d.actual_displacement", 300)])            # 1500 "km" at 0.2 kg/km is 300 kg: self-consistent
    assert out["verdict"] == "INCOMPLETE" and out["gap_at"] == "c"
    assert t["c"]["unit_mismatch"] == [{"bind": "ECO_VERIFY.distance_km<-d.actual_displacement", "carries": "m",
                                        "reads": "km"}]
    assert t["c"]["guidance"]["route"] == (
        "units CONV_VERIFY from_unit=meter to_unit=kilometer, from_value bound to d.actual_displacement, to_value "
        "yours; then bind ECO_VERIFY.distance_km to that step's actual_value")
    assert out["asks"][0]["route"] == t["c"]["guidance"]["route"]


def test_with_the_conversion_sent_as_a_step_the_chain_holds():
    out, t = run([MOVE, to_km(), co2("k.actual_value", 0.3)])           # 1500 m is 1.5 km; 1.5 km at 0.2 is 0.3 kg
    assert out["verdict"] == "HOLDS" and out["asks"] == []
    assert [t[i]["status"] for i in "dkc"] == ["CONFIRMED"] * 3
    assert all("unit_mismatch" not in t[i] for i in "dkc")
    out, t = run([MOVE, to_km(), co2("k.actual_value", 300)])           # and the wrong figure is refuted where it is made
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "c"
    out, t = run([MOVE, to_km(to_value=15), co2("k.actual_value", 3)])  # a wrong conversion is refuted at its own step
    assert out["verdict"] == "BROKEN" and out["broken_at"] == "k"


def test_a_conversion_that_names_another_unit_beside_the_value_is_refused_too():
    out, t = run([MOVE, to_km(from_unit="feet")])                       # the 1500 is metres, and the step says feet
    assert out["verdict"] == "INCOMPLETE" and out["gap_at"] == "k"
    assert t["k"]["unit_mismatch"] == [{"bind": "CONV_VERIFY.from_value<-d.actual_displacement", "carries": "m",
                                        "reads": "foot"}]
    out, t = run([MOVE, to_km(from_unit="Meters")])                     # the same unit under another spelling
    assert out["verdict"] == "HOLDS" and "unit_mismatch" not in t["k"]
    out, t = run([MOVE, to_km(from_unit="furlong")])                    # a unit we do not know: nothing is said here,
    assert "unit_mismatch" not in t["k"] and t["k"]["status"] == "NOT_APPLICABLE"   # and its own check declines
    assert "furlong" in t["k"]["detail"]


def test_the_output_of_a_conversion_carries_the_unit_it_converted_to():
    out, t = run([MOVE, to_km(), step("x", "materials_science", "MAT_VERIFY",
                                      {"MAT_VERIFY.original_length_m": "k.actual_value"}, original_length_m=0,
                                      thermal_expansion_coeff=1e-5, delta_T_K=10, claimed_delta_length_m=1.5e-4)])
    assert out["gap_at"] == "x"                                         # 1.5 is kilometres now, and this reads metres
    assert t["x"]["unit_mismatch"] == [{"bind": "MAT_VERIFY.original_length_m<-k.actual_value", "carries": "km",
                                        "reads": "m"}]


# -- where a unit is not known, nothing is said --------------------------------------------------------------------
@pytest.fixture
def made(monkeypatch):
    """Register a domain made for the test: `make(domain, check)` where check(spec) returns the results."""
    def make(domain, check):
        mod = types.ModuleType("unit_test_" + domain)
        mod.run = lambda packet: check(packet.get("MADE") or {})
        monkeypatch.setitem(sys.modules, mod.__name__, mod)
        monkeypatch.setitem(V.VERIFIERS, domain, mod.__name__)
        monkeypatch.setitem(V._LOADED_MODULES, mod.__name__, mod)
        return domain
    return make


def _hands_on(*units, what="y"):
    """A check that confirms 5 and records it once per unit given."""
    def check(spec):
        results = [band("made.out", 5.0, 5.0, 0.1, what, {}, unit=u) for u in units]
        return [results[0]] if len(results) == 1 else [merge_checks("made.out", results)]
    return check


def _reads(field):
    def check(spec):
        return [band("made.in", float(spec[field]), float(spec["claimed"]), 0.1, "z", {})]
    return check


def _made_chain(make, units, field, what="y"):
    make("handing", _hands_on(*units, what=what))
    make("reading", _reads(field))
    return run([{"id": "h", "domain": "handing", "spec": {"MADE": {}}},
                {"id": "g", "domain": "reading", "spec": {"MADE": {field: 0, "claimed": 5}},
                 "bind": {"MADE." + field: "h.actual_" + what}}])


@pytest.mark.parametrize("units, field", [
    (("kWh",), "x_kwh"), (("m²",), "x_m2"), (("years",), "x_years"), (("°",), "x_deg"),      # one unit, two spellings
    (("",), "x_wh"), (("kWh/day",), "x_wh"), (("C",), "x_wh"), (("furlong",), "x_wh"),          # the source's is not known
    (("kWh",), "x"), (("kWh",), "energy"), (("kWh",), "x_w"), (("kWh",), "x_kwh_day"),          # the field's is not known
    (("kWh", "Wh"), "x_wh"), (("kWh", ""), "x_wh"), (("kWh", "furlong"), "x_wh"),               # the source says two things
    (("Wh", "kWh"), "x_kwh"), (("", "kWh"), "x_wh"), (("kWh", "kWh", "Wh"), "x_wh"),
])
def test_where_either_unit_is_not_known_the_bind_resolves_as_it_always_did(made, units, field):
    out, t = _made_chain(made, units, field)
    assert out["verdict"] == "HOLDS" and "unit_mismatch" not in t["g"] and t["g"]["status"] == "CONFIRMED"


@pytest.mark.parametrize("units, field, carries, reads", [
    (("kWh",), "x_wh", "kWh", "Wh"), (("m²",), "x_m3", "m2", "m3"), (("°C",), "x_K", "degC", "K"),
    (("kWh", "kWh"), "x_wh", "kWh", "Wh"),                               # every band of the output names the one unit
    (("yr", "years"), "x_hours", "yr", "h"), (("$",), "x_kg", "$", "kg"), (("kilometers",), "x_m", "km", "m"),
])
def test_where_both_are_known_and_differ_the_bind_is_refused(made, units, field, carries, reads):
    out, t = _made_chain(made, units, field)
    assert out["verdict"] == "INCOMPLETE" and out["gap_at"] == "g"
    assert t["g"]["unit_mismatch"] == [{"bind": f"MADE.{field}<-h.actual_y", "carries": carries, "reads": reads}]


def test_only_the_bands_of_the_output_that_is_bound_are_read(made):
    def two_outputs(spec):
        return [merge_checks("made.out", [band("made.out", 5.0, 5.0, 0.1, "y", {}, unit="Wh"),
                                          band("made.out", 9.0, 9.0, 0.1, "other", {}, unit="kWh")])]
    made("handing", two_outputs)
    made("reading", _reads("x_wh"))
    out, t = run([{"id": "h", "domain": "handing", "spec": {"MADE": {}}},
                  {"id": "g", "domain": "reading", "spec": {"MADE": {"x_wh": 0, "claimed": 5}},
                   "bind": {"MADE.x_wh": "h.actual_y"}}])
    assert out["verdict"] == "HOLDS" and "unit_mismatch" not in t["g"]  # y is Wh; the kWh beside it is another output
    out, t = run([{"id": "h", "domain": "handing", "spec": {"MADE": {}}},
                  {"id": "g", "domain": "reading", "spec": {"MADE": {"x_wh": 0, "claimed": 9}},
                   "bind": {"MADE.x_wh": "h.actual_other"}}])
    assert out["gap_at"] == "g" and t["g"]["unit_mismatch"][0]["carries"] == "kWh"


def test_a_long_list_of_crossed_binds_keeps_the_detail_to_its_length(made):
    made("handing", _hands_on("kWh"))
    fields = ["first_quantity_wh", "second_quantity_m", "third_quantity_kg", "fourth_quantity_K", "fifth_quantity_N"]
    made("reading", _reads(fields[0]))
    out, t = run([{"id": "h", "domain": "handing", "spec": {"MADE": {}}},
                  {"id": "g", "domain": "reading", "spec": {"MADE": {"claimed": 5}},
                   "bind": {"MADE." + f: "h.actual_y" for f in fields}}])
    assert [c["reads"] for c in t["g"]["unit_mismatch"]] == ["Wh", "m", "kg", "K", "N"]      # all five are named,
    assert len(t["g"]["detail"]) == 300 and t["g"]["detail"].startswith("unit mismatch: h.actual_y is in kWh and ")


@pytest.mark.parametrize("path", ["", ".", "MADE.claimed.x_wh", "x_wh", "MADE..x_wh", "MADE.claimed.deep.x_wh"])
def test_a_path_that_is_empty_or_runs_through_a_number_is_read_without_a_fault(made, path):
    made("handing", _hands_on("kWh"))
    made("reading", _reads("x_wh"))
    out, t = run([{"id": "h", "domain": "handing", "spec": {"MADE": {}}},
                  {"id": "g", "domain": "reading", "spec": {"MADE": {"x_wh": 5, "claimed": 5}}, "bind": {path: "h.actual_y"}}])
    assert out["verdict"] in ("HOLDS", "INCOMPLETE") and out["error_at"] is None
    assert ("unit_mismatch" in t["g"]) == path.endswith("x_wh")          # the field's name is read wherever it sits


def test_an_output_no_band_names_carries_no_unit(made):
    def bare(spec):
        r = band("made.out", 5.0, 5.0, 0.1, "y", {"extra_kwh": 5.0}, unit="kWh")
        return [r]
    made("handing", bare)
    made("reading", _reads("x_wh"))
    out, t = run([{"id": "h", "domain": "handing", "spec": {"MADE": {}}},
                  {"id": "g", "domain": "reading", "spec": {"MADE": {"x_wh": 0, "claimed": 5}},
                   "bind": {"MADE.x_wh": "h.extra_kwh"}}])                # a data key beside the band, named like kWh
    assert out["verdict"] == "HOLDS" and "unit_mismatch" not in t["g"]  # only what a check RECORDED is a source's unit


def test_a_mathematics_step_has_no_unit_and_binds_as_before():
    num = {"id": "n", "domain": "mathematics",
           "spec": {"mode": "numeric", "params": {"numeric_expr": "1.6*1000", "claimed_value": "1600"}}}
    out, t = run([num, runtime({"ENERGY_VERIFY.battery_wh": "n.actual_value"}, battery_wh=0, load_W=80,
                               claimed_runtime_hours=20)])
    assert out["verdict"] == "HOLDS" and "unit_mismatch" not in t["r"]   # its band records no unit: nothing is said


# -- what is sealed ------------------------------------------------------------------------------------------------
def test_the_sealed_record_of_a_refused_chain_says_why():
    out, _ = run(wrong_runtime())
    rec = record_from_derivation(out)
    by = {v.name: v for v in rec.verifier_results}
    assert rec.overall != "PASS" and by["r"].status == "NOT_APPLICABLE"
    assert by["r"].detail.startswith("unit mismatch: y.actual_daily_kwh is in kWh and ENERGY_VERIFY.battery_wh reads Wh")
    assert by["r"].data["link_ok"] is False and "unit_mismatch" not in by["r"].data
