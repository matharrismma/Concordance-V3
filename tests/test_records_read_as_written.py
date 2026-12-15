"""Four checks that refused true records, each read again as its record was written (2026-12-12).

Each case here is an outside record, not a number this engine produced:

  * a span of years across 1 BC / AD 1 counts no year 0 (history_chronology.year_arithmetic had held 44 BC to AD 1453
    at 1497 years and refused 1496, against its own elapsed_years_bce_to_ce and the sealed record of the same span);
  * a weekday or a leap year is read in the calendar its date was written in: Julian to 1582-10-04, Gregorian from
    1582-10-15, or the one "calendar" names (calendar_time read every date as Gregorian, and refused Hastings);
  * a radiocarbon age is the conventional age every laboratory reports (Stuiver & Polach 1977: Libby's 5568-year
    half-life, mean life 8033 years, before AD 1950) or the decay age at 5730 years, and the receipt says which;
  * a physical constant is CODATA 2022 (NIST), and the 2018 value is read when a claim cites it.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from concordance_core.verifiers import archaeology as AR
from concordance_core.verifiers import calendar_time as CT
from concordance_core.verifiers import history_chronology as HC
from concordance_core.verifiers import physical_constants as PC

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _julian_calendar_weekday(y: int, m: int, d: int) -> str:
    """A Julian-calendar date's weekday, counted apart from the check: the Julian Day Number of the date (Meeus
    ch. 7 with no Gregorian term), and JDN 0 was a Monday."""
    if m <= 2:
        y, m = y - 1, m + 12
    jdn = math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1)) + d - 1524
    return WEEKDAYS[jdn % 7]


# ── a span of years: no year 0 ─────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("from_year, to_year, years", [
    (-44, 1453, 1496),        # Caesar's death to the fall of Constantinople: the sealed record says 1496, "not 1497"
    (-1, 1, 1),               # 1 BC to AD 1 are adjacent
    (-753, -44, 709),         # within the era before: the plain difference
    (1776, 1976, 200),        # within the era: the plain difference
    (1453, -44, -1496),       # backwards across the boundary
])
def test_a_span_across_the_boundary_counts_no_year_zero(from_year, to_year, years):
    held = HC.verify_year_arithmetic({"from_year": from_year, "to_year": to_year, "claimed_elapsed_years": years})
    assert held.status == "CONFIRMED", held.detail
    off = HC.verify_year_arithmetic({"from_year": from_year, "to_year": to_year, "claimed_elapsed_years": years + 1})
    assert off.status == "MISMATCH", off.detail


def test_the_two_span_checks_agree_and_year_zero_is_no_year():
    plain = HC.verify_year_arithmetic({"from_year": -44, "to_year": 1453, "claimed_elapsed_years": 1496})
    helper = HC.verify_elapsed_years_bce_to_ce({"from_BCE": 44, "to_CE": 1453, "claimed_elapsed": 1496})
    assert plain.status == helper.status == "CONFIRMED"
    for spec in ({"from_year": 0, "to_year": 10, "claimed_elapsed_years": 10},
                 {"from_year": -10, "to_year": 0, "claimed_elapsed_years": 10}):
        r = HC.verify_year_arithmetic(spec)
        assert r.status == "ERROR" and "no year 0" in r.detail


# ── a weekday, in the calendar of its record ───────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("iso, weekday, what", [
    ("1066-10-14", "Saturday", "the Battle of Hastings"),
    ("1215-06-15", "Monday", "Magna Carta sealed"),
    ("1492-10-12", "Friday", "Columbus's landfall"),
    ("0033-04-03", "Friday", "3 April AD 33"),
    ("0030-04-07", "Friday", "7 April AD 30"),
])
def test_a_record_before_1582_holds_in_the_julian_calendar(iso, weekday, what):
    r = CT.verify_day_of_week({"date_iso": iso, "claimed_day_of_week": weekday})
    assert r.status == "CONFIRMED", (what, r.detail)
    assert r.data["calendar"] == "Julian"
    y, m, d = map(int, iso.split("-"))
    assert _julian_calendar_weekday(y, m, d) == weekday.lower()


def test_every_weekday_agrees_with_a_count_made_apart_from_the_check():
    """Every 97th day from AD 1 to 2100: before 1582-10-15 the Julian count above, after it Python's own calendar."""
    first_gregorian = date(1582, 10, 15)
    day, checked = date(1, 1, 1), 0
    while day.year < 2100:
        y, m, d = day.year, day.month, day.day
        if day >= first_gregorian:
            want = WEEKDAYS[day.weekday()]
        elif (y, m, d) > (1582, 10, 4):
            day += timedelta(days=97)
            continue                          # proleptic Gregorian days that the Julian calendar never had
        else:
            want = _julian_calendar_weekday(y, m, d)
        r = CT.verify_day_of_week({"date_iso": day.isoformat(), "claimed_day_of_week": want})
        assert r.status == "CONFIRMED", r.detail
        checked += 1
        day += timedelta(days=97)
    assert checked > 7500


def test_the_proleptic_gregorian_day_is_not_the_record():
    """A proleptic Gregorian count of a day before 1582 is a different day: python's date(1066, 10, 14) is a Sunday,
    and that is what the check had answered."""
    assert WEEKDAYS[date(1066, 10, 14).weekday()] == "sunday"
    assert CT.verify_day_of_week({"date_iso": "1066-10-14", "claimed_day_of_week": "Sunday"}).status == "MISMATCH"


def test_a_place_that_kept_the_julian_calendar_is_read_by_naming_it():
    """Shakespeare (England, Julian) and Cervantes (Spain, Gregorian) both died on '23 April 1616', ten days apart."""
    plain = CT.verify_day_of_week({"date_iso": "1616-04-23", "claimed_day_of_week": "Tuesday"})
    assert plain.status == "MISMATCH" and plain.data["calendar"] == "Gregorian"
    assert "1752" in plain.data["calendar_note"]                       # the receipt says how to read it
    england = CT.verify_day_of_week({"date_iso": "1616-04-23", "claimed_day_of_week": "Tuesday", "calendar": "julian"})
    assert england.status == "CONFIRMED" and england.data["calendar"] == "Julian"
    spain = CT.verify_day_of_week({"date_iso": "1616-04-23", "claimed_day_of_week": "Saturday"})
    assert spain.status == "CONFIRMED" and spain.data["calendar"] == "Gregorian"
    old_style = CT.verify_day_of_week({"date_iso": "1732-02-11", "claimed_day_of_week": "Friday", "calendar": "Julian"})
    assert old_style.status == "CONFIRMED"                              # Washington's birth, Old Style
    assert "calendar_note" not in CT.verify_day_of_week({"date_iso": "2024-04-08", "claimed_day_of_week": "Monday"}).data


def test_a_day_is_a_day_of_the_calendar_it_is_read_in():
    gap = CT.verify_day_of_week({"date_iso": "1582-10-10", "claimed_day_of_week": "Wednesday"})
    assert gap.status == "ERROR" and "never happened" in gap.detail
    assert CT.verify_day_of_week({"date_iso": "1582-10-10", "claimed_day_of_week": "Wednesday",
                                  "calendar": "julian"}).status == "CONFIRMED"
    leap = CT.verify_day_of_week({"date_iso": "1500-02-29", "claimed_day_of_week": "Saturday", "calendar": "gregorian"})
    assert leap.status == "ERROR" and "Gregorian" in leap.detail
    assert CT.verify_day_of_week({"date_iso": "1500-02-29", "claimed_day_of_week": "Saturday"}).status == "CONFIRMED"
    for bad in ("mayan", 3, ["julian"]):
        r = CT.verify_day_of_week({"date_iso": "2026-05-02", "claimed_day_of_week": "Saturday", "calendar": bad})
        assert r.status == "ERROR" and "calendar is" in r.detail
    assert CT.verify_day_of_week({"date_iso": "-0043-03-15", "claimed_day_of_week": "Tuesday"}).status == "ERROR"


@pytest.mark.parametrize("text", ["2026-05-02", "2026-05-02T15:30:00Z", "2026-05-02T15:30:00+05:00", "2026-05-02 15:30"])
def test_a_time_after_the_date_is_read_as_before(text):
    assert CT.verify_day_of_week({"date_iso": text, "claimed_day_of_week": "Saturday"}).status == "CONFIRMED"


# ── a leap year, in the calendar of its year ───────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("spec, leap, calendar", [
    ({"year": 1500}, True, "Julian"),
    ({"year": 1300}, True, "Julian"),
    ({"year": 1582}, False, "Julian"),
    ({"year": 1600}, True, "Gregorian"),
    ({"year": 1700}, False, "Gregorian"),
    ({"year": 1700, "calendar": "julian"}, True, "Julian"),          # England, which kept the Julian until 1752
    ({"year": 1500, "calendar": "gregorian"}, False, "Gregorian"),
    ({"year": 2024}, True, "Gregorian"),
])
def test_a_leap_year_is_read_in_its_calendar(spec, leap, calendar):
    held = CT.verify_leap_year(dict(spec, claimed_leap=leap))
    assert held.status == "CONFIRMED" and held.data["calendar"] == calendar, held.detail
    assert CT.verify_leap_year(dict(spec, claimed_leap=not leap)).status == "MISMATCH"


def test_a_year_the_calendars_disagree_on_says_so_and_a_year_before_ad_1_is_not_read():
    assert "calendar_note" in CT.verify_leap_year({"year": 1700, "claimed_leap": False}).data
    assert "calendar_note" not in CT.verify_leap_year({"year": 1600, "claimed_leap": True}).data
    for y in (0, -44):
        r = CT.verify_leap_year({"year": y, "claimed_leap": True})
        assert r.status == "ERROR" and "before AD 1" in r.detail


# ── a radiocarbon age, by its convention ───────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("fraction", [0.5, 0.25, 0.8, 0.05])
def test_a_laboratorys_conventional_age_holds_and_is_named(fraction):
    conventional = -8033.0 * math.log(fraction)            # Stuiver & Polach 1977: t = -8033 ln F, years BP
    r = AR.verify_radiocarbon({"fraction_remaining": fraction, "claimed_age_years": round(conventional)})
    assert r.status == "CONFIRMED", r.detail
    assert "conventional radiocarbon age" in r.detail and "Libby" in r.data["reading"]
    assert "calibration" in r.data["not_checked"]
    decay = -(5730.0 / math.log(2.0)) * math.log(fraction)
    d = AR.verify_radiocarbon({"fraction_remaining": fraction, "claimed_age_years": round(decay)})
    assert d.status == "CONFIRMED" and "decay age" in d.detail


def test_a_named_convention_reads_only_itself_and_a_claim_of_neither_is_refused():
    assert AR.verify_radiocarbon({"fraction_remaining": 0.5, "claimed_age_years": 5568,
                                  "convention": "decay"}).status == "MISMATCH"
    assert AR.verify_radiocarbon({"fraction_remaining": 0.5, "claimed_age_years": 5730,
                                  "convention": "conventional"}).status == "MISMATCH"
    assert AR.verify_radiocarbon({"fraction_remaining": 0.5, "claimed_age_years": 5568,
                                  "convention": "conventional"}).status == "CONFIRMED"
    neither = AR.verify_radiocarbon({"fraction_remaining": 0.5, "claimed_age_years": 5650})
    assert neither.status == "MISMATCH" and "5568 BP" in neither.detail and "5730" in neither.detail
    for bad in ("libby", ["decay"], 5568):
        r = AR.verify_radiocarbon({"fraction_remaining": 0.5, "claimed_age_years": 5568, "convention": bad})
        assert r.status == "ERROR"
    given = AR.verify_radiocarbon({"fraction_remaining": 0.5, "claimed_age_years": 5730, "half_life_years": 5730})
    assert given.status == "CONFIRMED"                                   # a half-life sent is read as sent


def test_the_two_readings_never_hold_the_same_claim():
    """5730 / 5568 is 1.029, wider than the two 1% windows together, so a claim matches one reading at most."""
    for fraction in (0.9, 0.5, 0.1, 0.01):
        conv, dec = -8033.0 * math.log(fraction), -(5730.0 / math.log(2.0)) * math.log(fraction)
        assert conv * 1.01 < dec * 0.99


# ── a constant, CODATA 2022 ────────────────────────────────────────────────────────────────────────────────────────
# Read from https://physics.nist.gov/cuu/Constants/Table/allascii.txt ("2022 CODATA adjustment"), value and standard
# uncertainty, and from the 2018 archive (https://physics.nist.gov/cuu/Constants/ArchiveASCII/allascii_2018.txt).
CODATA = {
    "fine_structure_constant": (7.2973525643e-3, 0.0000000011e-3, 7.2973525693e-3),
    "electron_mass": (9.1093837139e-31, 0.0000000028e-31, 9.1093837015e-31),
    "proton_mass": (1.67262192595e-27, 0.00000000052e-27, 1.67262192369e-27),
    "neutron_mass": (1.67492750056e-27, 0.00000000085e-27, 1.67492749804e-27),
    "atomic_mass_unit": (1.66053906892e-27, 0.00000000052e-27, 1.66053906660e-27),
    "vacuum_permittivity": (8.8541878188e-12, 0.0000000014e-12, 8.8541878128e-12),
    "vacuum_permeability": (1.25663706127e-6, 0.00000000020e-6, 1.25663706212e-6),
    "rydberg_constant": (10973731.568157, 0.000012, 10973731.568160),
    "bohr_radius": (5.29177210544e-11, 0.00000000082e-11, 5.29177210903e-11),
}


@pytest.mark.parametrize("constant", sorted(CODATA))
def test_todays_value_holds_at_its_own_precision_and_2018_is_read_when_cited(constant):
    now, u, then = CODATA[constant]
    tight = 3 * u / now                                                  # three standard uncertainties
    r = PC.verify_physical_constant({"constant": constant, "claimed_value": now, "rel_tol": tight})
    assert r.status == "CONFIRMED" and r.data["source"] == "CODATA 2022 / NIST", r.detail
    assert r.data["codata_2018_value"] == then
    cited = PC.verify_physical_constant({"constant": constant, "claimed_value": then, "rel_tol": tight, "codata": 2018})
    assert cited.status == "CONFIRMED" and cited.data["source"] == "CODATA 2018 / NIST"
    if abs(now - then) > tight * now:                                    # moved more than its own window
        assert PC.verify_physical_constant({"constant": constant, "claimed_value": then,
                                            "rel_tol": tight}).status == "MISMATCH"


def test_the_edition_is_2022_or_2018_and_the_relations_still_hold():
    for bad in (2019, "2014", True, "2018a"):
        r = PC.verify_physical_constant({"constant": "alpha", "claimed_value": 7.2973525643e-3, "codata": bad})
        assert r.status == "ERROR" and "codata is" in r.detail
    for relation in ("fine_structure_constant", "bohr_radius", "vacuum_permittivity"):
        r = PC.verify_constant_relation({"relation": relation})
        assert r.status == "CONFIRMED" and "CODATA 2022" in r.data["source"], r.detail


def test_the_molar_volume_note_names_the_pressure_its_value_is_at():
    """R T / p at 273.15 K: 101.325 kPa gives the table's value; 100 kPa (the IUPAC STP since 1982) does not."""
    record = PC._CONSTANTS["molar_volume_stp"]
    at_one_atmosphere = 8.314462618 * 273.15 / 101325.0
    assert abs(record["value"] - at_one_atmosphere) < 1e-11          # CODATA prints it cut to ten figures
    assert "101.325 kPa" in record["note"] and "0.022 710 954 64" in record["note"]
