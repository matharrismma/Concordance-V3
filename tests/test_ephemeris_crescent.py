"""ephemeris.crescent: whether the new crescent could be seen by the naked eye on an evening at a place. Its Moon read
against JPL Horizons (tests/fixtures/horizons_moon.csv, read by tools/moon_positions.py); its q against the q Yallop
prints (NAO Technical Note 69, Table 4); its verdicts against the 271 evening attempts of that table
(tests/fixtures/crescent_records.csv), which say whether the crescent was seen by eye."""
from __future__ import annotations

import csv
import importlib.util
import math
import os

import pytest

from concordance_core.verifiers import ephemeris as EP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORDS = os.path.join(ROOT, "tests", "fixtures", "crescent_records.csv")


def _tool():
    spec = importlib.util.spec_from_file_location("moon_positions", os.path.join(ROOT, "tools", "moon_positions.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _records():
    with open(RECORDS, encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def _cres(iso, lat, lon, claim, **kw):
    return EP.verify_crescent(dict(iso_date=iso, lat=lat, lon=lon, claimed_crescent_visible=claim, **kw))


def _q(iso, lat, lon):
    y, m, d = EP._read_date(iso, bc=True)
    noon = EP._julian_day(y, m, d + 0.5) - lon / 360.0
    return EP._crescent_q(noon, lat, lon, EP._delta_t_days(noon))


def test_the_kept_terms_of_elp_2000_82b():
    """194 of the theory's 37,872 lines, every one of at least 0.5 arcsecond (0.93 km in distance)."""
    assert len(EP._ELP_LINES) == 194 == len(EP._ELP_TERMS)
    assert [sum(1 for t in EP._ELP_TERMS if t[0] == c) for c in range(3)] == [83, 60, 51]
    assert min(abs(t[1]) for t in EP._ELP_TERMS if t[0] < 2) >= 0.5 - 1e-9
    # the largest: the equation of the centre, 22639.55" in longitude
    assert max(EP._ELP_LINES, key=lambda line: abs(line[2][0]) if line[0] == 1 else 0)[1] == (0, 0, 1, 0)


def test_every_horizons_moon_is_within_the_reach():
    """At the 400 instants the tidal term was fitted on, and at 73 more read only afterwards, the Moon sits inside the
    reach the check gives it (-1999 to 3000)."""
    m = _tool().measure()
    assert {k: s["positions"] for k, s in m["sets"].items()} == {"fit": 400, "held": 73, "topocentric": 120}
    for name, s in m["sets"].items():
        assert s["outside_reach"] == 0, name
        assert s["worst_share_of_reach"] < 0.6, name           # measured 0.53, 0.50 and 0.32: the margin is not spent
        assert s["worst_distance_km"] < 300, name              # measured 269 and 217 km (not read from a place)


@pytest.mark.parametrize("no, iso, lat, lon, printed", [
    # Yallop's own q for seven of the records (Table 4)
    (1, "1859-07-01", 38.0, 23.7, 0.442), (2, "1859-10-27", 38.0, 23.7, 0.109), (3, "1860-01-23", 38.0, 23.7, -0.482),
    (100, "1922-01-29", -33.9, 18.5, 0.191), (200, "1987-06-26", 33.5, -112.1, 0.043),
    (273, "1984-10-25", 15.6, 35.6, 0.553), (278, "1990-02-25", 35.6, -83.5, -0.222),
])
def test_q_is_yallops_q(no, iso, lat, lon, printed):
    """Over all 271 evenings the q here is within 0.0026 of the printed q, the median 0.0006 (MEASURED.md)."""
    assert abs(_q(iso, lat, lon)["q"] - printed) < 0.004, no


@pytest.mark.slow
def test_no_record_of_the_271_is_wrongly_decided():
    """Every evening attempt of the table, its claim the record's own (seen or not seen by eye): none is refuted, 67
    sightings and 13 failures are confirmed, and the rest, where a crescent may or may not be seen, are left open."""
    rows = _records()
    assert len(rows) == 271
    tally = {}
    for r in rows:
        claim = r["naked_eye"] == "seen"
        out = _cres(r["date"], float(r["lat"]), float(r["lon"]), claim)
        tally[(claim, out.status)] = tally.get((claim, out.status), 0) + 1
    assert tally == {(True, "CONFIRMED"): 67, (True, "NOT_APPLICABLE"): 123,
                     (False, "CONFIRMED"): 13, (False, "NOT_APPLICABLE"): 68}


def test_the_bounds_keep_room_from_the_records():
    """The lowest q at which a crescent was seen by eye is -0.223 (record 278), above the bound for 'not seen' by
    0.07; the highest at which one was missed, 0.553 (record 273, a clear-sky miss or the weather), below the bound
    for 'seen' by 0.047. These bounds were chosen from these same records: they are the records' bounds, not a test
    of them."""
    seen, missed = [], []
    for r in _records():
        q = _q(r["date"], float(r["lat"]), float(r["lon"]))["q"]
        (seen if r["naked_eye"] == "seen" else missed).append(q)
    assert min(seen) > EP._CRESCENT_UNSEEN_Q + 0.06
    assert max(missed) < EP._CRESCENT_SEEN_Q - 0.04


def test_the_allowance_for_a_body_out_of_place_holds():
    """Shift the Moon, then the Sun, 0.2 degree in four directions on every seventh record: q moves less than the
    allowance the check gives for it (over all 271, the worst used 0.76 of it)."""
    orig_moon, orig_sky = EP._moon_place, EP._sky_place

    def shifted(v, direction):
        ra, dec = math.atan2(v[1], v[0]), math.asin(v[2])
        d = math.radians(0.2)
        ra, dec = [(ra, dec + d), (ra, dec - d), (ra + d / math.cos(dec), dec), (ra - d / math.cos(dec), dec)][direction]
        return math.cos(dec) * math.cos(ra), math.cos(dec) * math.sin(ra), math.sin(dec)

    worst = 0.0
    for r in _records()[::7]:
        lat, lon = float(r["lat"]), float(r["lon"])
        base = _q(r["date"], lat, lon)
        if base.get("q") is None:
            continue
        jde = base["best_ut"] + EP._delta_t_days(base["best_ut"])
        per_deg = base["reach_q"] / (orig_moon(jde)[2] + orig_sky("sun", jde)[1])
        for body in ("moon", "sun"):
            for k in range(4):
                if body == "moon":
                    EP._moon_place = lambda t, k=k: (lambda u, dist, reach: (shifted(u, k), dist, reach))(*orig_moon(t))
                else:
                    EP._sky_place = lambda b, t, k=k: ((lambda u, reach: (shifted(u, k), reach))(*orig_sky(b, t))
                                                       if b == "sun" else orig_sky(b, t))
                try:
                    moved = _q(r["date"], lat, lon)
                finally:
                    EP._moon_place, EP._sky_place = orig_moon, orig_sky
                if moved.get("q") is not None:
                    worst = max(worst, abs(moved["q"] - base["q"]) / 0.2 / per_deg)
    assert 0.3 < worst < 1.0


def test_the_evenings_after_the_eclipse_of_585_bc():
    """At Miletus. On 28 May 585 BC (Julian) the Sun was eclipsed, so the Moon was new that day: that evening and the
    one before, no crescent; two evenings later, one easily seen, across ΔT's two hours of doubt."""
    assert EP.verify_eclipse({"iso_date": "-0584-05-28", "claimed_eclipse": "total solar"}).status == "CONFIRMED"
    before = _cres("-0584-05-27", 37.53, 27.28, False)
    assert before.status == "CONFIRMED" and "below the horizon" in before.detail
    assert _cres("-0584-05-27", 37.53, 27.28, True).status == "MISMATCH"
    same = _cres("-0584-05-28", 37.53, 27.28, True)
    assert same.status == "MISMATCH" and same.data["counterexample"]["what"] == "q"
    assert _cres("-0584-05-28", 37.53, 27.28, False).status == "CONFIRMED"
    later = _cres("-0584-05-30", 37.53, 27.28, True)
    assert later.status == "CONFIRMED", later.detail
    assert later.data["delta_t_error_minutes"] == 120 and later.data["calendar"] == "Julian"
    assert later.data["q_least"] > 2


def test_this_months_crescent_at_jerusalem():
    lat, lon = 31.78, 35.22
    down = _cres("2026-12-08", lat, lon, False)
    assert down.status == "CONFIRMED" and down.data["q"] is None and down.data["lag_minutes"] < 0
    low = _cres("2026-12-09", lat, lon, False)
    assert low.status == "CONFIRMED" and low.data["zone"] == "F"
    mid = _cres("2026-12-10", lat, lon, True)
    assert mid.status == "NOT_APPLICABLE" and -0.293 < mid.data["q"] < 0.6
    high = _cres("2026-12-11", lat, lon, False)
    assert high.status == "MISMATCH" and high.data["q_least"] > 0.6
    assert high.data["delta_t_error_minutes"] == 5
    assert "weather" in high.data["not_checked"]


@pytest.mark.parametrize("iso, lat, lon, why", [
    ("2026-06-21", 78.2, 15.6, "no sunset"),               # the midnight sun
    ("2026-12-21", 78.2, 15.6, "no sunset"),               # the polar night
    ("2026-12-18", 31.78, 35.22, "first quarter"),
    ("2026-12-21", 31.78, 35.22, "first quarter"),         # waxing gibbous
])
def test_evenings_the_method_does_not_reach(iso, lat, lon, why):
    r = _cres(iso, lat, lon, True)
    assert r.status == "NOT_APPLICABLE" and r.data.get("outside_range"), r.detail
    assert why in r.detail


def test_a_waning_moon_is_not_a_new_crescent():
    """Some evenings a Moon just past full is already up at sunset; it is no crescent, and the check says so. A few
    evenings later the waning Moon rises after sunset, and no crescent stands in the evening sky."""
    assert "below the horizon" in _cres("2026-12-28", 31.78, 35.22, True).detail
    found = None
    for day in range(1, 29):
        r = _q(f"2026-12-{day:02d}", 31.78, 35.22)
        if "waning" in (r.get("outside") or ""):
            found = day
            break
    if found is None:                                          # not this month at Jerusalem: further north
        for day in range(1, 29):
            r = _q(f"2026-12-{day:02d}", 60.0, 10.0)
            if "waning" in (r.get("outside") or ""):
                found = day
                break
    assert found is not None


@pytest.mark.parametrize("spec, why", [
    ({"claimed_crescent_visible": "yes"}, "true or false"),
    ({"claimed_crescent_visible": 1}, "true or false"),
    ({"lat": 91}, "within ±90"),
    ({"lon": 181}, "within ±90"),
    ({"lat": True}, "numbers of degrees"),
    ({"lon": "35"}, "numbers of degrees"),
    ({"lat": float("nan")}, "within ±90"),
    ({"iso_date": "2026-02-30"}, ""),
    ({"iso_date": "-2000-12-11"}, "outside"),
    ({"iso_date": "3001-12-11"}, "outside"),
])
def test_what_cannot_be_read_is_an_error(spec, why):
    base = {"iso_date": "2026-12-11", "lat": 31.78, "lon": 35.22, "claimed_crescent_visible": True}
    r = EP.verify_crescent({**base, **spec})
    assert r.status == "ERROR", r.detail
    assert why in r.detail


def test_it_runs_through_the_packet():
    out = EP.run({"EPH_VERIFY": {"iso_date": "1860-01-23", "lat": 38.0, "lon": 23.7, "claimed_crescent_visible": False}})
    assert [r.name for r in out] == ["ephemeris.crescent"]
    assert out[0].status == "CONFIRMED"
    # no claim, or no place: not this check
    assert EP.verify_crescent({"iso_date": "1860-01-23", "lat": 38.0, "lon": 23.7}).status == "NOT_APPLICABLE"
    assert EP.verify_crescent({"iso_date": "1860-01-23", "lat": 38.0,
                               "claimed_crescent_visible": False}).status == "NOT_APPLICABLE"
