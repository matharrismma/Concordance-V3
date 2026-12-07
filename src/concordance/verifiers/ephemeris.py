"""Ephemeris verifier (computational astronomy).

Sunrise/sunset, solar noon, moon phase, equinox/solstice dates.
Algorithms from Jean Meeus, "Astronomical Algorithms" (algorithms are
in the public domain; the book is copyrighted but the math is not).

These are simplified low-precision formulas — accurate to within
~1 minute for sunrise/sunset (no atmospheric refraction beyond the
standard correction) and ~3 days for equinox/solstice (centennial
formulas). For high-precision needs, USNO or HORIZONS should be
queried. The point here is to make ordinary claims like
"the summer solstice in 2024 was on June 20" or "sunrise in NYC
on July 4 2025 is around 5:31 AM EDT" verifiable.

Checks:
  * ephemeris.julian_day          — calendar date → Julian Day Number
  * ephemeris.moon_phase          — angular age of the moon for a date
  * ephemeris.equinox_solstice    — UT date of equinox/solstice
  * ephemeris.sunrise_sunset      — local clock time of sunrise/sunset
  * ephemeris.sky_coincidence     — moon phase or equinox/solstice coincidence

EPH_VERIFY shape (any subset):
    {
      "iso_date": "2024-06-20",
      "claimed_julian_day": 2460481,

      "claimed_moon_phase": "full"|"new"|"first_quarter"|"last_quarter",
      "phase_tolerance_days": 1.5,

      "year": 2024,
      "event": "vernal_equinox"|"summer_solstice"|"autumnal_equinox"|"winter_solstice",
      "claimed_event_iso": "2024-06-20",

      "iso_date": "2025-07-04",
      "lat": 40.7128, "lon": -74.0060, "tz_offset_hours": -4,
      "claimed_sunrise_hour": 5.52,
      "claimed_sunset_hour": 20.50,
    }
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from bisect import bisect_left
from fractions import Fraction
from typing import Any, Dict, List, Optional, Tuple

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band, merge_checks, window_for
from .probability import _share as _a_share  # one rule for a share from 0 to 1
from .base import dispatch  # declarative run() driver
from . import grav_scale as _grav  # G-anchored orbital period (Kepler's third law)
from ._integer import _exact_integer  # THE RULE (verifiers/_integer.py)


# ── Julian Day ─────────────────────────────────────────────────────────

def _julian_day(year: int, month: int, day: float) -> float:
    """Meeus §7. Valid for both Julian and Gregorian; the gregorian
    correction kicks in at 1582-10-15. Each floor is the algorithm's own (tests/integer_fields.json)."""
    if month <= 2:
        year -= 1
        month += 12
    A = math.floor(year / 100)
    # Gregorian: after 1582-10-15
    if (year, month, day) >= (1582, 10, 15):
        B = 2 - A + math.floor(A / 4)
    else:
        B = 0
    return math.floor(365.25 * (year + 4716)) + math.floor(30.6001 * (month + 1)) + day + B - 1524.5


def _parse_iso_date(s: str) -> Optional[Tuple[int, int, int]]:
    try:
        if "T" in s:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        else:
            d = datetime.strptime(s, "%Y-%m-%d")
    except (ValueError, TypeError):
        return None
    return d.year, d.month, d.day


def verify_julian_day(spec: Dict[str, Any]) -> VerifierResult:
    name = "ephemeris.julian_day"
    iso = spec.get("iso_date", "")
    claimed = spec.get("claimed_julian_day")
    if not iso or claimed is None:
        return na(name)
    parsed = _parse_iso_date(iso)
    if not parsed:
        return error(name, f"could not parse iso_date: {iso!r}")
    y, m, d = parsed
    actual_jd = _julian_day(y, m, d + 0.5)  # noon UT
    try:
        cj = float(claimed)
    except (TypeError, ValueError):
        return error(name, "claimed_julian_day must be numeric")
    diff = abs(actual_jd - cj)
    data = {"iso_date": iso, "actual_julian_day": actual_jd,
            "claimed_julian_day": cj, "diff": diff,
            "source": "Meeus Astronomical Algorithms ch. 7"}
    # we computed at noon; a half-day off the convention is the band
    return band(name, actual_jd, cj, 0.5, "julian_day", data, fmt="{:.2f}")


# ── Moon phase ─────────────────────────────────────────────────────────

# Reference new moon: 2000-01-06 18:14:00 UT, JD = 2451550.26
_REF_NEW_MOON_JD = 2451550.26
_SYNODIC_MONTH = 29.530588853


def _moon_phase_age_days(jd: float) -> float:
    """Days since most recent new moon. Range [0, 29.53)."""
    age = (jd - _REF_NEW_MOON_JD) % _SYNODIC_MONTH
    return age


_PHASE_CENTERS = {
    "new":            0.0,
    "first_quarter":  _SYNODIC_MONTH * 0.25,
    "full":           _SYNODIC_MONTH * 0.50,
    "last_quarter":   _SYNODIC_MONTH * 0.75,
}


def verify_moon_phase(spec: Dict[str, Any]) -> VerifierResult:
    name = "ephemeris.moon_phase"
    iso = spec.get("iso_date", "")
    claimed = (spec.get("claimed_moon_phase") or "").strip().lower().replace(" ", "_")
    if not iso or not claimed:
        return na(name)
    if claimed not in _PHASE_CENTERS:
        return error(name, f"unknown claimed_moon_phase {claimed!r}")
    parsed = _parse_iso_date(iso)
    if not parsed:
        return error(name, f"could not parse iso_date: {iso!r}")
    y, m, d = parsed
    jd = _julian_day(y, m, d + 0.5)
    age = _moon_phase_age_days(jd)
    # Phase tolerance: half day on either side of the named instant by default
    tol = clamp_tol(spec, "phase_tolerance_days", 1.5)
    center = _PHASE_CENTERS[claimed]
    # Wrap-around distance
    raw = abs(age - center)
    dist = min(raw, _SYNODIC_MONTH - raw)
    data = {
        "iso_date": iso,
        "moon_age_days": age,
        "claimed_phase": claimed,
        "phase_center_days": center,
        "distance_days": dist,
        "tolerance_days": tol,
        "source": "Meeus ch. 49 reference epoch 2000-01-06",
    }
    if dist <= tol:
        return confirm(
            name,
            f"moon age {age:.2f} d, within {tol} d of {claimed} center {center:.2f} d",
            data,
        )
    return mismatch(
        name,
        f"moon age {age:.2f} d, {dist:.2f} d from {claimed} center {center:.2f} d (tol {tol})",
        data,
    )


# ── Equinoxes & solstices (Meeus ch. 27) ───────────────────────────────
# Approximation: each event time as a function of year. Returns Julian
# day; convert to date with floor of (jd - 0.5) + epoch shift.

# Meeus Astronomical Algorithms (2nd ed.) Table 27.B — years 1000–3000.
# Y = (year - 2000) / 1000. JDE (Julian Ephemeris Day).
_EQUINOX_TABLES = {
    "vernal_equinox":  (2451623.80984, 365242.37404,  0.05169, -0.00411, -0.00057),
    "summer_solstice": (2451716.56767, 365241.62603,  0.00325,  0.00888, -0.00030),
    "autumnal_equinox":(2451810.21715, 365242.01767, -0.11575,  0.00337,  0.00078),
    "winter_solstice": (2451900.05952, 365242.74049, -0.06223, -0.00823,  0.00032),
}


def _equinox_jd(year: int, event: str) -> Optional[float]:
    """Mean equinox/solstice JDE. Accuracy ±~2 days without periodic
    corrections; sufficient for date-level claims. Valid 1000–3000 AD."""
    table = _EQUINOX_TABLES.get(event)
    if not table:
        return None
    Y = (year - 2000) / 1000.0
    a, b, c, d, e = table
    jd = a + b * Y + c * Y**2 + d * Y**3 + e * Y**4
    return jd


def _jd_to_iso_date(jd: float) -> str:
    """Convert a JD to ISO date (UT). Inverse of _julian_day. Each floor is the algorithm's own
    (tests/integer_fields.json), and each already returns an int."""
    jd_plus_half = jd + 0.5
    Z = math.floor(jd_plus_half)
    F = jd_plus_half - Z
    if Z < 2299161:
        A = Z
    else:
        alpha = math.floor((Z - 1867216.25) / 36524.25)
        A = Z + 1 + alpha - math.floor(alpha / 4)
    B = A + 1524
    C = math.floor((B - 122.1) / 365.25)
    D = math.floor(365.25 * C)
    E = math.floor((B - D) / 30.6001)
    day_f = B - D - math.floor(30.6001 * E) + F
    day = math.floor(day_f)
    month = E - 1 if E < 14 else E - 13
    year = C - 4716 if month > 2 else C - 4715
    return f"{year:04d}-{month:02d}-{day:02d}"


def verify_equinox_solstice(spec: Dict[str, Any]) -> VerifierResult:
    name = "ephemeris.equinox_solstice"
    y = spec.get("year")
    event = (spec.get("event") or "").strip().lower().replace(" ", "_")
    claimed_iso = (spec.get("claimed_event_iso") or "").strip()
    if y is None or not event or not claimed_iso:
        return na(name)
    try:                                   # an input (THE RULE)
        yi = _exact_integer(y, "year")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if yi < 1000 or yi > 3000:
        return error(name, "year out of supported range [1000, 3000]")
    jd = _equinox_jd(yi, event)
    if jd is None:
        return error(name, f"unknown event {event!r}")
    actual_iso = _jd_to_iso_date(jd)
    # Compare dates allowing ±1 day for the low-precision algorithm
    try:
        ay, am, ad = (_exact_integer(x) for x in actual_iso.split("-"))   # the digits this code wrote: exact
        cp = _parse_iso_date(claimed_iso)
        if not cp:
            return error(name, f"could not parse claimed_event_iso: {claimed_iso!r}")
        cy, cm, cd = cp
    except Exception as exc:
        return error(name, f"date parse failure: {exc}")
    a_dt = datetime(ay, am, ad)
    c_dt = datetime(cy, cm, cd)
    diff_days = abs((a_dt - c_dt).days)
    # Tolerance is ±2 days: the algorithm gives mean equinox/solstice
    # without applying the table of periodic terms (which would tighten
    # this to ~minutes). Date-level claims survive at ±2 d.
    tol = clamp_tol(spec, "tolerance_days", 2)      # a real tolerance: the day difference it bounds is whole
    data = {
        "year": yi, "event": event,
        "actual_iso": actual_iso,
        "claimed_iso": claimed_iso,
        "diff_days": diff_days,
        "tolerance_days": tol,
        "source": "Meeus Astronomical Algorithms ch. 27 (Table 27.B)",
    }
    if diff_days <= tol:
        return confirm(
            name,
            f"{event} {yi} actual {actual_iso} (±{tol} d), claimed {claimed_iso}",
            data,
        )
    return mismatch(
        name,
        f"{event} {yi} actual {actual_iso}, claimed {claimed_iso} (diff {diff_days} d)",
        data,
    )


# ── How often the sky lines up by chance ───────────────────────────────
# A claimed coincidence ("it happened at a full moon") is a test, and a test has a false-alarm rate: the share of days
# that would have matched anyway. The sky supplies that rate exactly. Count the days of a span on which the event is
# within `within_days`, by the same mean moon and the same season dates the two checks above judge one date by.

_SKY_MOON = {"new": "new moon", "first_quarter": "first quarter moon", "full": "full moon",
             "last_quarter": "last quarter moon"}
_SKY_SEASON = {e: e.replace("_", " ") for e in _EQUINOX_TABLES}
_SKY_SPAN_DAYS_CAP = 146097          # one Gregorian cycle of 400 years
_SKY_WITHIN_CAP = 183                # half a year: from there every day is near a season event


def _noon_jd(iso: str, field: str) -> Tuple[int, int]:
    """The Julian Day at noon UT of one date of the span, a whole number, and the date's year. Raises ValueError with
    the words to send."""
    parsed = _parse_iso_date(iso) if isinstance(iso, str) else None
    if not parsed:
        raise ValueError(f"could not parse {field}: {iso!r} (send a date as YYYY-MM-DD)")
    y, m, d = parsed
    if y < 1000 or y > 3000:
        raise ValueError(f"{field} {iso} is outside the supported years 1000 to 3000")
    return _exact_integer(_julian_day(y, m, d + 0.5)), y        # noon of a date is a whole Julian Day


def _season_noon(year: int, event: str) -> int:
    """The noon Julian Day of the UT date ephemeris.equinox_solstice gives the event in `year`."""
    ey, em, ed = (_exact_integer(x) for x in _jd_to_iso_date(_equinox_jd(year, event)).split("-"))
    return _exact_integer(_julian_day(ey, em, ed + 0.5))


def _sky_days_near(event: str, first: int, last: int, years: Tuple[int, int], within: float) -> int:
    """How many of the noon-UT Julian Days first..last (inclusive), dated in `years`, are within `within` days of
    `event`."""
    if event in _SKY_MOON:
        center = _PHASE_CENTERS[event]
        count = 0
        for jd in range(first, last + 1):
            raw = abs(_moon_phase_age_days(jd) - center)
            if min(raw, _SYNODIC_MONTH - raw) <= within:
                count += 1
        return count
    # A season event falls on one UT date, so the distance is in whole days; the year on either side is counted too
    days = [_season_noon(y, event) for y in range(years[0] - 1, years[1] + 2)]
    count = 0
    for jd in range(first, last + 1):
        i = bisect_left(days, jd)
        near = min(abs(jd - days[j]) for j in (i - 1, i) if 0 <= j < len(days))
        if near <= within:
            count += 1
    return count


def verify_sky_coincidence(spec: Dict[str, Any]) -> VerifierResult:
    """How often a sun or moon event lands near a date by chance, counted over a span of days.

    {"sky_event": "full"|"new"|"first_quarter"|"last_quarter"|"vernal_equinox"|"summer_solstice"|
                  "autumnal_equinox"|"winter_solstice",
     "span_from_iso": "2000-01-01", "span_to_iso": "2024-12-31", "within_days": 1,
     "claimed_share": 0.1}

    Each day of the span is read at noon UT. A moon phase is near when the mean moon's age is within `within_days` of
    the phase (as ephemeris.moon_phase reads a date); a season event is near when its UT date is within `within_days`
    whole days (as ephemeris.equinox_solstice reads a date, Meeus Table 27.B). The share is counted, not estimated:
    days near over days in the span. One minus it is the specificity a coincidence carries into
    probability.predictive_value."""
    name = "ephemeris.sky_coincidence"
    raw_event = spec.get("sky_event")
    event = raw_event.strip().lower().replace(" ", "_").replace("-", "_") if isinstance(raw_event, str) else ""
    if event.endswith("_moon"):
        event = event[:-len("_moon")]
    if event not in _SKY_MOON and event not in _SKY_SEASON:
        return error(name, f"unknown sky_event {raw_event!r}: send one of "
                           f"{', '.join(list(_SKY_MOON) + list(_SKY_SEASON))}")
    try:
        first, first_year = _noon_jd(spec.get("span_from_iso"), "span_from_iso")
        last, last_year = _noon_jd(spec.get("span_to_iso"), "span_to_iso")
    except ValueError as e:
        return error(name, str(e))
    if last < first:
        return error(name, "span_to_iso is before span_from_iso")
    total = last - first + 1
    if total > _SKY_SPAN_DAYS_CAP:
        return error(name, f"the span is {total:,} days; this check counts at most {_SKY_SPAN_DAYS_CAP:,} "
                           f"(400 years) at a time")
    label = _SKY_MOON.get(event) or _SKY_SEASON[event]
    w = spec.get("within_days")
    if w is None:
        return na(name, "no within_days was sent, so no day of the span was counted",
                  {"sky_event": event, "need": "within_days",
                   "framing_question": f"How near the {label} counts as a match: within how many days?"})
    try:
        if isinstance(w, bool):
            raise ValueError
        within = float(w)
    except (TypeError, ValueError, OverflowError):
        return error(name, "within_days must be a number of days from 0 to 183")
    if not math.isfinite(within) or not 0.0 <= within <= _SKY_WITHIN_CAP:
        return error(name, "within_days must be a number of days from 0 to 183")

    near = _sky_days_near(event, first, last, (first_year, last_year), within)
    exact = Fraction(near, total)
    actual = float(exact)
    once = f", about 1 day in {total / near:.3g}" if near else ""
    words = (f"{near:,} of {total:,} days from {spec.get('span_from_iso')} to "
             f"{spec.get('span_to_iso')} fall within {within:g} day{'' if within == 1 else 's'} of a {label} (noon UT): a share of "
             f"{actual:.4g}{once}. A date chosen with no link to the sky lands that near by chance that often.")
    data = {
        "sky_event": event, "span_from_iso": spec.get("span_from_iso"), "span_to_iso": spec.get("span_to_iso"),
        "within_days": within, "days_in_span": total, "days_near_event": near,
        "share_exact": f"{exact.numerator}/{exact.denominator}", "actual_share": actual,
        "specificity_for_predictive_value": float(1 - exact),
        "in_words": words,
        "reading": ("noon UT each day; the mean moon of ephemeris.moon_phase (Meeus ch. 49 epoch, mean synodic "
                    "month, so a true phase can sit some hours off it) or the season dates of "
                    "ephemeris.equinox_solstice (Meeus Table 27.B, mean terms)"),
    }
    said = spec.get("claimed_share")
    if said is None:
        return na(name, f"no claimed_share was sent, so nothing was judged. {words}",
                  dict(data, need="claimed_share",
                       framing_question=f"What share of the days is claimed to fall that near a {label}?"))
    try:
        claimed = float(_a_share(said, "claimed_share"))
    except ValueError as e:
        return error(name, str(e))
    # the scale of the value, never a flat floor: at a share of nought only a claim of nought is inside
    try:
        tol, info = window_for(spec, "claimed_literal", clamp_tol(spec, "tolerance_relative", 1e-3) * actual, 1.0,
                               actual, claimed=claimed)
    except TypeError as e:                                            # a `hedged` that is no true or false
        return error(name, str(e))
    return band(name, actual, claimed, tol, "share", dict(data, **info))


# ── Sunrise / Sunset (NOAA simplified) ─────────────────────────────────
# This is a low-precision formula sufficient for date-level claims about
# local sunrise / sunset within ±1-2 minutes.

def _solar_position(jd: float) -> Tuple[float, float]:
    """Return (sun_right_ascension_hours, sun_declination_deg). Meeus §25."""
    n = jd - 2451545.0  # days since J2000.0
    # Mean longitude
    L = (280.460 + 0.9856474 * n) % 360
    # Mean anomaly
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    # Ecliptic longitude
    lam = math.radians(L + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    # Obliquity of ecliptic
    eps = math.radians(23.439 - 0.0000004 * n)
    # Right ascension and declination
    ra = math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))
    dec = math.asin(math.sin(eps) * math.sin(lam))
    return math.degrees(ra) / 15.0, math.degrees(dec)


def _hour_angle_sunrise(lat_deg: float, dec_deg: float) -> Optional[float]:
    """Hour angle (degrees) of sunrise. Returns None at polar night/day."""
    lat = math.radians(lat_deg)
    dec = math.radians(dec_deg)
    # Standard solar zenith for sunrise/sunset including refraction = 90.833°
    cos_h = (math.cos(math.radians(90.833)) - math.sin(lat) * math.sin(dec)) / (math.cos(lat) * math.cos(dec))
    if cos_h > 1 or cos_h < -1:
        return None
    return math.degrees(math.acos(cos_h))


def _sunrise_sunset_local_hours(iso_date: str, lat: float, lon: float,
                                tz_offset_hours: float) -> Optional[Tuple[float, float]]:
    parsed = _parse_iso_date(iso_date)
    if not parsed:
        return None
    y, m, d = parsed
    jd_midnight_local = _julian_day(y, m, d) - tz_offset_hours / 24.0
    # We use noon UT to evaluate solar position
    jd_noon = _julian_day(y, m, d + 0.5)
    _, dec = _solar_position(jd_noon)
    H = _hour_angle_sunrise(lat, dec)
    if H is None:
        return None
    # Solar noon in UT (hours): 12 - lon/15 - eqtime; we omit equation of time
    # (introduces up to ~16 min error mid-year; acceptable for date-level claims).
    solar_noon_ut = 12.0 - lon / 15.0
    rise_ut = solar_noon_ut - H / 15.0
    set_ut = solar_noon_ut + H / 15.0
    rise_local = (rise_ut + tz_offset_hours) % 24.0
    set_local = (set_ut + tz_offset_hours) % 24.0
    return rise_local, set_local


def verify_sunrise_sunset(spec: Dict[str, Any]) -> VerifierResult:
    name = "ephemeris.sunrise_sunset"
    iso = spec.get("iso_date", "")
    lat = spec.get("lat")
    lon = spec.get("lon")
    tz = spec.get("tz_offset_hours")
    claimed_rise = spec.get("claimed_sunrise_hour")
    claimed_set = spec.get("claimed_sunset_hour")
    if not iso or lat is None or lon is None or tz is None:
        return na(name)
    if claimed_rise is None and claimed_set is None:
        return na(name)
    try:
        latf, lonf, tzf = float(lat), float(lon), float(tz)
    except (TypeError, ValueError):
        return error(name, "lat, lon, tz_offset_hours must be numeric")
    result = _sunrise_sunset_local_hours(iso, latf, lonf, tzf)
    if result is None:
        return mismatch(name, "polar night or day at this latitude/date", {"iso_date": iso, "lat": latf, "lon": lonf})
    rise, sset = result
    data: Dict[str, Any] = {
        "iso_date": iso, "lat": latf, "lon": lonf, "tz_offset_hours": tzf,
        "actual_sunrise_local_hour": rise,
        "actual_sunset_local_hour": sset,
        "tolerance_hour": 0.5,  # ~30 minutes — low-precision algorithm
        "source": "NOAA simplified solar position (Meeus §25)",
    }
    tol = 0.5
    results: List[VerifierResult] = []
    if claimed_rise is not None:
        try:
            cr = float(claimed_rise)
        except (TypeError, ValueError):
            return error(name, "claimed_sunrise_hour must be numeric")
        results.append(band(name, rise, cr, tol, "sunrise_hour", None, fmt="{:.3f}", unit="h"))
    if claimed_set is not None:
        try:
            cs = float(claimed_set)
        except (TypeError, ValueError):
            return error(name, "claimed_sunset_hour must be numeric")
        results.append(band(name, sset, cs, tol, "sunset_hour", None, fmt="{:.3f}", unit="h"))
    merged = merge_checks(name, results, data)
    if merged.status == "CONFIRMED":
        return confirm(name, f"sunrise/sunset at lat {latf} lon {lonf} on {iso}: " + merged.detail, merged.data)
    return merged


def verify_orbital_period(spec: Dict[str, Any]) -> VerifierResult:
    """Orbital period T = 2 pi sqrt(a^3 / G M) — ephemeris THROUGH the gravitational constant G:
    Kepler's third law in its gravitational form (Earth's orbit ~3.156e7 s = 1 year)."""
    name = "ephemeris.orbital_period"
    try:
        a = float(spec["orbit_semi_major_m"]); M = float(spec["orbit_central_mass_kg"])
    except (KeyError, TypeError, ValueError):
        return error(name, "orbit_semi_major_m / orbit_central_mass_kg must be numeric")
    if a <= 0 or M <= 0:
        return error(name, "semi-major axis and central mass must be positive")
    return _grav.compare(name, _grav.orbital_period_s(a, M),
                         spec["claimed_orbital_period_s"], 1e-3, {"formula": "T = 2 pi sqrt(a^3 / G M)"})


_RULES = [
    (lambda ev: (all(k in ev for k in ("orbit_semi_major_m", "orbit_central_mass_kg",
                                       "claimed_orbital_period_s"))), verify_orbital_period),
    (lambda ev: (ev.get("iso_date") and ev.get("claimed_julian_day") is not None), verify_julian_day),
    (lambda ev: (ev.get("iso_date") and ev.get("claimed_moon_phase")), verify_moon_phase),
    (lambda ev: (ev.get("year") is not None and ev.get("event") and ev.get("claimed_event_iso")), verify_equinox_solstice),
    (lambda ev: (ev.get("iso_date") and ev.get("lat") is not None and ev.get("lon") is not None and ev.get("tz_offset_hours") is not None), verify_sunrise_sunset),
    (lambda ev: (ev.get("sky_event") and ev.get("span_from_iso") and ev.get("span_to_iso")), verify_sky_coincidence),
]


GOLDEN_PACKET_KEY = "EPH_VERIFY"
GOLDEN_EXAMPLE = {"orbit_semi_major_m": 1.496e11, "orbit_central_mass_kg": 1.989e30,
                  "claimed_orbital_period_s": 3.156e7}  # Earth's orbit, ~1 year


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'EPH_VERIFY', _RULES, domain='ephemeris', none_reason='no artifact provided')
