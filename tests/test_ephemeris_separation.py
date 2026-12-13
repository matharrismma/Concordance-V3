"""ephemeris.separation: how near two of the sky's bodies stood on a date, read against JPL Horizons
(tests/fixtures/horizons_planets.csv, read by tools/planet_positions.py) and against the planet lines of the
Babylonian diary VAT 4956 (year 37 of Nebuchadnezzar II), which fit 568/567 BC and not 588/587 BC."""
from __future__ import annotations

import importlib.util
import os

import pytest

from concordance_core.verifiers import ephemeris as EP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tool():
    spec = importlib.util.spec_from_file_location("planet_positions", os.path.join(ROOT, "tools", "planet_positions.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sep(iso, bodies, **claim):
    return EP.verify_separation(dict(iso_date=iso, bodies=bodies, **claim))


def test_every_horizons_place_is_within_the_stated_error():
    """At all 400 instants every body sits within JPL's stated error of Horizons, and every one of the 11,200 angles
    between two bodies within the reach the check gives it."""
    m = _tool().measure()
    assert m["instants"] == 400
    assert set(m["bodies"]) == {"sun", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune"}
    for body, row in m["bodies"].items():
        assert row["positions"] == 400
        assert row["worst_share_of_stated"] < 1.0, body
    assert m["pairs"]["pairs"] == 11200
    assert m["pairs"]["outside_reach"] == 0
    assert m["pairs"]["worst_share_of_reach"] < 0.67           # measured 0.60: the margin is not spent


@pytest.mark.parametrize("iso,bodies,claim", [
    # 1/III/37: Mercury passed below Mars in the evening
    ("-0567-06-20", ["mercury", "mars"], {"claimed_within_deg": 1}),
    # 1/III/37: Mars 4 cubits in front of the King (Regulus); a cubit taken from 1.5 to 2.5 degrees
    ("-0567-06-20", ["mars", "regulus"], {"claimed_separation_deg": [6, 10]}),
    # 1/III/37: Jupiter above Lisi (Antares)
    ("-0567-06-20", ["jupiter", "antares"], {"claimed_within_deg": 8}),
    # 18/II/37: Venus 1 cubit 4 fingers above the King (Regulus); the angle across, at least what is above
    ("-0567-06-08", ["venus", "regulus"], {"claimed_separation_deg": [1, 3.5]}),
    # about 21/XII/37: Mercury 1/2 cubit below Venus
    ("-0566-03-27", ["venus", "mercury"], {"claimed_within_deg": 1.5}),
])
def test_the_planet_lines_of_vat_4956_fit_568_bc_and_not_588_bc(iso, bodies, claim):
    """The Julian dates are those the diary's days fall on in 568/567 BC (Sachs and Hunger's reading, as matched in
    jacob-pro/astro-tablets, documents/vat4956.md). Twenty years earlier the same planets stood 60 to 140 degrees
    from where the diary puts them."""
    assert _sep(iso, bodies, **claim).status == "CONFIRMED"
    earlier = f"-{int(iso[1:5]) + 20:04d}{iso[5:]}"
    miss = _sep(earlier, bodies, **claim)
    assert miss.status == "MISMATCH", miss.detail
    assert miss.data["counterexample"]["what"] == "separation_deg"
    assert miss.data["nearest"]["separation_deg"] > 50


def test_conjunctions_of_record():
    # 2020-12-21: the great conjunction, Jupiter and Saturn about 0.1 degree apart
    great = _sep("2020-12-21", ["jupiter", "saturn"], claimed_within_deg=1.5)
    assert great.status == "CONFIRMED", great.detail
    assert great.data["nearest"]["separation_deg"] < 0.15
    # inside the method's reach of the two outer planets (about 0.9 degree): not decided either way
    assert _sep("2020-12-21", ["jupiter", "saturn"], claimed_within_deg=1).status == "NOT_APPLICABLE"
    assert _sep("2020-12-21", ["jupiter", "saturn"], claimed_separation_deg=[3, 5]).status == "MISMATCH"
    # six months before, they stood far apart
    assert _sep("2020-06-21", ["jupiter", "saturn"], claimed_within_deg=1.5).status == "MISMATCH"
    # 2 BC June 17 (Julian): Venus and Jupiter all but touching
    close = _sep("-0001-06-17", ["venus", "jupiter"], claimed_within_deg=0.5)
    assert close.status == "CONFIRMED", close.detail
    # 7 BC: the first of the three conjunctions of Jupiter and Saturn in Pisces, about a degree apart
    assert _sep("-0006-05-29", ["jupiter", "saturn"], claimed_within_deg=2.5).status == "CONFIRMED"
    assert _sep("-0006-05-29", ["jupiter", "saturn"], claimed_within_deg=1.5).status == "NOT_APPLICABLE"


def test_the_sun_and_the_window():
    # Jupiter was at opposition in early 2026, half the sky from the Sun at the year's end
    assert _sep("2026-12-12", ["sun", "jupiter"], claimed_within_deg=10).status == "MISMATCH"
    r = _sep("2026-12-12", ["Sun", " Jupiter "], claimed_separation_deg=[100, 130])
    assert r.status == "CONFIRMED", r.detail
    assert r.data["bodies"] == ["sun", "jupiter"]
    assert r.data["window_days"] == 1.25
    local = _sep("2026-12-12", ["sun", "jupiter"], claimed_separation_deg=[100, 130], tz_offset_hours=3)
    assert local.data["window_days"] == 0.625 and local.data["tz_offset_hours"] == 3
    # a caller may narrow the window, never widen it
    assert _sep("2026-12-12", ["sun", "jupiter"], claimed_separation_deg=[100, 130],
                date_tolerance_days=9).data["window_days"] == 1.25
    assert "not_checked" in r.data and "dark sky" in r.data["not_checked"]


@pytest.mark.parametrize("bodies,claim,why", [
    (["jupiter"], {"claimed_within_deg": 1}, "two names"),
    (["jupiter", "jupiter"], {"claimed_within_deg": 1}, "twice"),
    (["jupiter", "pluto"], {"claimed_within_deg": 1}, "not a body"),
    (["jupiter", "earth"], {"claimed_within_deg": 1}, "not a body"),
    ("jupiter, saturn", {"claimed_within_deg": 1}, "two names"),
    (["jupiter", 5], {"claimed_within_deg": 1}, "two names"),
    (["jupiter", "saturn"], {"claimed_within_deg": 0}, "more than 0"),
    (["jupiter", "saturn"], {"claimed_within_deg": -1}, "0 to 180"),
    (["jupiter", "saturn"], {"claimed_within_deg": 181}, "0 to 180"),
    (["jupiter", "saturn"], {"claimed_within_deg": True}, "0 to 180"),
    (["jupiter", "saturn"], {"claimed_within_deg": "1"}, "0 to 180"),
    (["jupiter", "saturn"], {"claimed_within_deg": float("nan")}, "0 to 180"),
    (["jupiter", "saturn"], {"claimed_separation_deg": [3, 2]}, "least below the most"),
    (["jupiter", "saturn"], {"claimed_separation_deg": [3]}, "[least, most]"),
    (["jupiter", "saturn"], {"claimed_separation_deg": 3}, "[least, most]"),
    (["jupiter", "saturn"], {"claimed_within_deg": 1, "claimed_separation_deg": [0, 1]}, "send one claim"),
])
def test_what_cannot_be_read_is_an_error(bodies, claim, why):
    r = _sep("2020-12-21", bodies, **claim)
    assert r.status == "ERROR", r.detail
    assert why in r.detail


def test_dates_outside_the_measured_years_and_bad_clocks():
    assert "outside" in _sep("-2000-01-01", ["sun", "mars"], claimed_within_deg=90).detail
    assert _sep("3001-01-01", ["sun", "mars"], claimed_within_deg=90).status == "ERROR"
    assert _sep("2020-02-30", ["sun", "mars"], claimed_within_deg=90).status == "ERROR"
    for tz in (15, True, "x", float("inf")):
        assert _sep("2020-12-21", ["jupiter", "saturn"], claimed_within_deg=1.5,
                    tz_offset_hours=tz).status == "ERROR", tz


def test_it_runs_through_the_packet():
    out = EP.run({"EPH_VERIFY": {"iso_date": "-0567-06-20", "bodies": ["mercury", "mars"], "claimed_within_deg": 1}})
    assert [r.name for r in out] == ["ephemeris.separation"]
    assert out[0].status == "CONFIRMED"
    # no claim: not this check
    assert EP.verify_separation({"iso_date": "2020-12-21", "bodies": ["jupiter", "saturn"]}).status == "NOT_APPLICABLE"


def test_a_star_moves_by_its_proper_motion():
    """Pollux, the fastest of the six (627 mas a year in right ascension), stood about 0.45 degree from its J2000
    place in 568 BC; Antares, the slowest, a few arcseconds."""
    jde_then = EP._julian_day(-567, 6, 20.5)
    jde_now = EP._julian_day(2000, 1, 1.5)
    for star, lo, hi in (("pollux", 0.4, 0.5), ("antares", 0.0, 0.03)):
        then, _ = EP._sky_place(star, jde_then)
        now, _ = EP._sky_place(star, jde_now)
        assert lo <= EP._angle_deg(then, now) <= hi, star
