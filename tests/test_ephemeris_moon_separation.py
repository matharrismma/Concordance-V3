"""ephemeris.separation with the Moon: seen from a place (its parallax worked out, checked against JPL Horizons from
Babylon and Cape Town, tests/fixtures/horizons_moon_topocentric.csv) or from Earth's centre (the parallax in the
reach), within clock hours, and read against the lunar lines of the Babylonian diary VAT 4956."""
from __future__ import annotations

import pytest

from concordance_core.verifiers import ephemeris as EP

BABYLON = {"lat": 32.54, "lon": 44.42, "tz_offset_hours": 3}


def _sep(iso, star, span, hours, **kw):
    return EP.verify_separation(dict(iso_date=iso, bodies=["moon", star], claimed_separation_deg=span,
                                     clock_hours=hours, **{**BABYLON, **kw}))


def _earlier(iso):
    return f"-{int(iso[1:5]) + 20:04d}{iso[5:]}"


@pytest.mark.parametrize("iso, star, span, hours, line", [
    ("-0567-06-27", "zubeneschamali", [3.75, 6.25], [19, 23], "8/III, evening watch: 2 1/2 cubits below beta Librae"),
    ("-0566-03-15", "alcyone", [6, 10], [18, 22], "2/XII, evening watch: 4 cubits below the Stars (the Pleiades)"),
])
def test_the_lunar_lines_of_vat_4956_fit_568_bc_and_not_588_bc(iso, star, span, hours, line):
    """The Julian dates are those the diary's nights begin on in 568/567 BC (Sachs and Hunger's reading, as matched
    in jacob-pro/astro-tablets, documents/vat4956.md); a cubit taken from 1.5 to 2.5 degrees, as for the planets; the
    evening watch as the hours after sunset at Babylon, on its mean solar clock (3 hours from UT)."""
    held = _sep(iso, star, span, hours)
    assert held.status == "CONFIRMED", (line, held.detail)
    assert held.data["observer"] == {"lat": 32.54, "lon": 44.42} and held.data["delta_t_error_minutes"] == 120
    miss = _sep(_earlier(iso), star, span, hours)
    assert miss.status == "MISMATCH", (line, miss.detail)
    assert miss.data["counterexample"]["what"] == "separation_deg"


def test_the_lines_too_near_to_decide_and_the_one_that_fits_neither():
    """10/III: 3 1/2 cubits above Antares; the Moon stood 8.2 to 9.4 degrees from it, across the top of the span.
    9/I, beginning of the night: 1 cubit in front of beta Virginis; on 30 April 568 BC the Moon stood far from it, as
    the matching cited marks it (an inaccurate observation), and 20 years earlier too: the line fits neither."""
    antares = _sep("-0567-06-29", "antares", [5.25, 8.75], [19, 23])
    assert antares.status == "NOT_APPLICABLE", antares.detail
    assert _sep(_earlier("-0567-06-29"), "antares", [5.25, 8.75], [19, 23]).status == "MISMATCH"
    for iso in ("-0567-04-30", _earlier("-0567-04-30")):
        assert _sep(iso, "zavijava", [1.5, 2.5], [18.5, 21]).status == "MISMATCH", iso


def test_from_earths_centre_the_parallax_is_in_the_reach():
    """No place sent: the Moon from Earth's centre, up to a degree from where any watcher saw it, so the reach holds
    that degree and the line on 8/III is too near to decide on the whole day."""
    r = EP.verify_separation({"iso_date": "-0567-06-27", "bodies": ["zubeneschamali", "moon"],
                              "claimed_separation_deg": [3.75, 6.25]})
    assert r.status == "NOT_APPLICABLE" and r.data["observer"] is None
    assert r.data["nearest"]["reach_deg"] > 0.9
    # and a span the Moon was nowhere near that day is still refuted
    far = EP.verify_separation({"iso_date": "-0567-06-27", "bodies": ["moon", "zubeneschamali"],
                                "claimed_separation_deg": [90, 120]})
    assert far.status == "MISMATCH", far.detail


def test_the_place_turns_the_parallax_the_right_way():
    """The Moon seen from Babylon and from Cape Town against Horizons's places from there, 120 of them from 1950 to
    2050: each within 29 arcseconds, as from Earth's centre in those years, while leaving the parallax out misses by
    up to a degree (tools/moon_positions.py, set "topocentric")."""
    import importlib.util
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "moon_positions.py")
    spec = importlib.util.spec_from_file_location("moon_positions", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    m = tool.measure()["sets"]["topocentric"]
    assert m["positions"] == 120 and m["outside_reach"] == 0 and m["worst_arcsec"] < 35
    # one instant: the two places see the Moon a degree apart, and neither more than its parallax from the centre
    jde = 2451545.0 + 0.3
    u, dist, _ = EP._moon_place(jde)
    ud = EP._precess_to_date(u, jde)
    a = EP._topocentric(ud, dist, jde - EP._delta_t_days(jde), 32.54, 44.42)
    b = EP._topocentric(ud, dist, jde - EP._delta_t_days(jde), -33.92, 18.42)
    parallax = EP.math.degrees(EP.math.asin(EP._EARTH_RADIUS_KM / dist))
    assert EP._angle_deg(a, ud) <= parallax and EP._angle_deg(b, ud) <= parallax
    assert EP._angle_deg(a, b) > 0.9


def test_clock_hours_narrow_the_window_for_any_pair():
    """The planet lines hold within the evening hours as on the whole date."""
    r = EP.verify_separation({"iso_date": "-0567-06-20", "bodies": ["mercury", "mars"], "claimed_within_deg": 1,
                              "tz_offset_hours": 3, "clock_hours": [19, 23]})
    assert r.status == "CONFIRMED", r.detail
    assert r.data["clock_hours"] == [19.0, 23.0]


def test_this_months_moon_and_regulus():
    """The Moon passes Regulus once a month: this month on the 1st (1.0 degree at the nearest, by this check's Moon,
    within half a minute of arc of Horizons in these years); twelve days later it stood far from it."""
    near = EP.verify_separation({"iso_date": "2026-12-01", "bodies": ["moon", "regulus"], "claimed_within_deg": 6})
    assert near.status == "CONFIRMED", near.detail
    assert near.data["delta_t_error_minutes"] == 5
    assert EP.verify_separation({"iso_date": "2026-12-13", "bodies": ["moon", "regulus"],
                                 "claimed_within_deg": 6}).status == "MISMATCH"


@pytest.mark.parametrize("extra, why", [
    ({"clock_hours": [19, 23], "tz_offset_hours": None}, "needs tz_offset_hours"),
    ({"clock_hours": [23, 19]}, "[from, to]"),
    ({"clock_hours": [0, 28]}, "[from, to]"),
    ({"clock_hours": [-1, 5]}, "[from, to]"),
    ({"clock_hours": [True, 5]}, "[from, to]"),
    ({"clock_hours": ["19", "23"]}, "[from, to]"),
    ({"clock_hours": 19}, "[from, to]"),
    ({"lon": None}, "together"),
    ({"lat": 91}, "within ±90"),
    ({"lat": True}, "numbers of degrees"),
])
def test_what_cannot_be_read_is_an_error(extra, why):
    spec = {"iso_date": "-0567-06-27", "bodies": ["moon", "zubeneschamali"], "claimed_separation_deg": [3.75, 6.25],
            "clock_hours": [19, 23], **BABYLON}
    spec.update(extra)
    spec = {k: v for k, v in spec.items() if v is not None}
    r = EP.verify_separation(spec)
    assert r.status == "ERROR", r.detail
    assert why in r.detail


def test_it_runs_through_the_packet():
    out = EP.run({"EPH_VERIFY": {"iso_date": "-0567-06-27", "bodies": ["moon", "zubeneschamali"],
                                 "claimed_separation_deg": [3.75, 6.25], "clock_hours": [19, 23], **BABYLON}})
    assert [r.name for r in out if r.status != "NOT_APPLICABLE"] == ["ephemeris.separation"]
    assert [r.status for r in out if r.name == "ephemeris.separation"] == ["CONFIRMED"]
