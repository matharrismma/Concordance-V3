"""Dates before AD 1, and ephemeris.eclipse, read against NASA's Five Millennium Canon (tests/fixtures/nasa_eclipses.csv,
read by tools/eclipse_canon.py). A year is astronomical (0 is 1 BC); a date is Julian before 1582-10-15."""
from __future__ import annotations

import importlib.util
import os

import pytest

from concordance_core.verifiers import ephemeris as EP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _canon_tool():
    spec = importlib.util.spec_from_file_location("eclipse_canon", os.path.join(ROOT, "tools", "eclipse_canon.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _julian_count(y: int, m: int, d: int) -> float:
    """The Julian Day at noon, by counting the days of the Julian calendar from 4713 BC January 1 (Julian Day 0)."""
    days = sum(366 if yy % 4 == 0 else 365 for yy in range(-4712, y))
    month = [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return float(days + sum(month[: m - 1]) + d - 1)


def test_a_year_before_ad_1_reads_astronomically():
    for iso in ("-4712-01-01", "-0762-06-15", "-0584-05-28", "0000-02-29", "0001-01-01", "1582-10-04"):
        y, m, d = EP._read_date(iso, bc=True)
        assert EP._julian_day(y, m, d + 0.5) == _julian_count(y, m, d), iso
        r = EP.verify_julian_day({"iso_date": iso, "claimed_julian_day": _julian_count(y, m, d)})
        assert r.status == "CONFIRMED", r.detail
        assert EP._jd_to_iso_date(EP._julian_day(y, m, d + 0.5)) == iso
    # the calendars meet: the Julian 1582-10-04 is the day before the Gregorian 1582-10-15
    assert EP._julian_day(1582, 10, 15.5) - EP._julian_day(1582, 10, 4.5) == 1
    assert EP.verify_julian_day({"iso_date": "-0762-06-15", "claimed_julian_day": 1443000}).status == "MISMATCH"
    assert EP.verify_julian_day({"iso_date": "-4713-12-31", "claimed_julian_day": -1}).status == "ERROR"


@pytest.mark.parametrize("iso, is_a_day", [
    ("1500-02-29", True),        # a Julian leap year, though not a Gregorian one
    ("1700-02-29", False),
    ("0000-02-29", True),        # 1 BC
    ("-0001-02-29", False),      # 2 BC
    ("1582-10-10", False),       # never happened
    ("2024-02-30", False),
    ("-0762-13-01", False),
    ("763 BC", False),
    ("2024-06-20T12:00Z", True),
    ("2024-06-20Tnoon", False),
])
def test_a_date_is_a_day_of_its_own_calendar(iso, is_a_day):
    assert (EP._parse_iso_date(iso, bc=True) is not None) == is_a_day


def test_a_check_not_measured_before_ad_1_refuses_such_a_year():
    sun = EP.verify_sunrise_sunset({"iso_date": "-0762-06-15", "lat": 36.3, "lon": 43.1, "tz_offset_hours": 3,
                                    "claimed_sunrise_hour": 4.9})
    assert sun.status == "ERROR" and "before AD 1" in sun.detail
    bad = EP.verify_sunrise_sunset({"iso_date": "2024-02-30", "lat": 40.7, "lon": -74.0, "tz_offset_hours": -5,
                                    "claimed_sunrise_hour": 7.0})
    assert bad.status == "ERROR"                       # a day that is not one is never "polar night or day"
    season = EP.verify_equinox_solstice({"year": 1500, "event": "vernal_equinox", "claimed_event_iso": "1500-02-29"})
    assert season.status == "MISMATCH"                 # a Julian leap day, read by the day count


def test_the_moon_phase_reads_a_bc_date():
    assert EP.verify_moon_phase({"iso_date": "-0762-06-15", "claimed_moon_phase": "new"}).status == "CONFIRMED"
    assert EP.verify_moon_phase({"iso_date": "-0762-06-15", "claimed_moon_phase": "full"}).status == "MISMATCH"
    assert EP.verify_moon_phase({"iso_date": "-2500-01-01", "claimed_moon_phase": "new"}).status == "ERROR"
    # a modern date moved by the ΔT and T² terms only by about a hundredth of a day
    assert EP.verify_moon_phase({"iso_date": "2024-01-26", "claimed_moon_phase": "full"}).status == "CONFIRMED"


def test_the_bur_sagale_eclipse():
    """763 BC June 15 (Julian), the eclipse of the Assyrian eponym list: total, greatest about 08:14 UT."""
    r = EP.verify_eclipse({"iso_date": "-0762-06-15", "claimed_eclipse": "total solar"})
    assert r.status == "CONFIRMED", r.detail
    assert r.data["nearest"]["greatest_eclipse_ut"].startswith("-0762-06-15 08:")
    assert r.data["year"] == "763 BC" and r.data["calendar"] == "Julian"
    assert "where it was seen is not checked" in r.detail
    for claim in ("annular solar", "partial solar", "lunar"):
        assert EP.verify_eclipse({"iso_date": "-0762-06-15", "claimed_eclipse": claim}).status == "MISMATCH", claim
    # kept by a clock of Assyria, the day before is not the day
    local = {"claimed_eclipse": "solar", "tz_offset_hours": 3}
    assert EP.verify_eclipse(dict(local, iso_date="-0762-06-15")).status == "CONFIRMED"
    assert EP.verify_eclipse(dict(local, iso_date="-0762-06-14")).status == "MISMATCH"


def test_modern_eclipses_and_a_date_with_none():
    assert EP.verify_eclipse({"iso_date": "2024-04-08", "claimed_eclipse": "total solar"}).status == "CONFIRMED"
    assert EP.verify_eclipse({"iso_date": "2024-03-25", "claimed_eclipse": "penumbral lunar"}).status == "CONFIRMED"
    assert EP.verify_eclipse({"iso_date": "2025-03-14", "claimed_eclipse": "total lunar"}).status == "CONFIRMED"
    miss = EP.verify_eclipse({"iso_date": "2024-04-10", "claimed_eclipse": "solar"})
    assert miss.status == "MISMATCH" and miss.data["counterexample"]
    assert EP.verify_eclipse({"iso_date": "2026-12-12", "claimed_eclipse": "solar"}).status == "MISMATCH"
    # a new moon with no eclipse: the shadow passes Earth by
    none = EP.verify_eclipse({"iso_date": "2024-05-08", "claimed_eclipse": "solar"})
    assert none.status == "MISMATCH" and "passes" in none.detail
    # the nearest real ones are named, to cross a record to its date
    near = [e["greatest_eclipse_ut"][:10] for e in none.data["eclipses_nearest_the_date"]]
    assert near == ["2024-04-08", "2024-10-02"]
    # a caller may narrow the window, never widen it
    wide = EP.verify_eclipse({"iso_date": "2024-04-10", "claimed_eclipse": "solar", "date_tolerance_days": 5})
    assert wide.status == "MISMATCH" and wide.data["window_days"] == 1.25


def test_a_hybrid_holds_as_total_and_an_edge_is_not_decided():
    # 2023-04-20: hybrid; total along part of its track
    assert EP.verify_eclipse({"iso_date": "2023-04-20", "claimed_eclipse": "total solar"}).status == "CONFIRMED"
    assert EP.verify_eclipse({"iso_date": "2023-04-20", "claimed_eclipse": "partial solar"}).status == "MISMATCH"
    # 2027-07-18: a penumbral eclipse of magnitude 0.0014, inside this method's error of none at all
    edge = EP.verify_eclipse({"iso_date": "2027-07-18", "claimed_eclipse": "lunar"})
    assert edge.status == "NOT_APPLICABLE" and "too near to decide" in edge.detail


@pytest.mark.parametrize("spec", [
    {"iso_date": "2024-04-08", "claimed_eclipse": "total"},
    {"iso_date": "2024-04-08", "claimed_eclipse": "penumbral solar"},
    {"iso_date": "2024-04-08", "claimed_eclipse": "solar lunar"},
    {"iso_date": "2024-04-08", "claimed_eclipse": "solar", "tz_offset_hours": 20},
    {"iso_date": "2024-04-08", "claimed_eclipse": "solar", "tz_offset_hours": True},
    {"iso_date": "-2500-04-08", "claimed_eclipse": "solar"},
    {"iso_date": "2024-02-30", "claimed_eclipse": "solar"},
])
def test_a_malformed_claim_is_an_error(spec):
    assert EP.verify_eclipse(spec).status == "ERROR"


def test_the_lunation_number_rounds_as_meeus_writes_it():
    """Meeus ch. 49: the lunation k is a whole number for a new moon and a whole number and a half for a full one,
    the nearest such to the instant: its rounding is the method's own (tests/integer_fields.json)."""
    new0 = EP._K_EPOCH
    assert EP._lunation_near(new0 + 0.4 * EP._K_MONTH, False) == 0
    assert EP._lunation_near(new0 + 0.6 * EP._K_MONTH, False) == 1
    assert EP._lunation_near(new0 + 0.6 * EP._K_MONTH, True) == 0.5
    assert EP._lunation_near(new0 - 0.4 * EP._K_MONTH, True) == -0.5


@pytest.mark.slow
def test_the_canon_reads_through_the_checks():
    """Every eclipse of the fixture claimed by its body and kind, and by every other kind; every new or full moon
    of the windows the canon lists in full that had none. No true claim refuted, no false one held."""
    m = _canon_tool().measure()
    assert m["wrong"] == []
    assert m["worst_gamma_difference"] < EP._GAMMA_ERROR / 2
    assert m["worst_u_difference"] < EP._U_ERROR / 2
    assert m["worst_time_difference_min"] < 10
    assert max(m["mean_moon_worst_days_by_era"].values()) < 0.8
    assert m["verdicts"]["true claim: CONFIRMED"] > 0.9 * (m["verdicts"]["true claim: CONFIRMED"]
                                                            + m["verdicts"]["true claim: NOT_APPLICABLE"])
