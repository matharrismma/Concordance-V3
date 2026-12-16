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
  * ephemeris.eclipse             — was there a solar or lunar eclipse on a date, and of what kind
  * ephemeris.separation          — how near two of the Sun, the Moon, the planets or a bright star stood on a date
  * ephemeris.crescent            — whether the new crescent could be seen on an evening at a place
  * ephemeris.equinox_solstice    — UT date of equinox/solstice
  * ephemeris.sunrise_sunset      — local clock time of sunrise/sunset
  * ephemeris.sky_coincidence     — moon phase or equinox/solstice coincidence

A date is YYYY-MM-DD in the calendar of its day: the Julian calendar up to 1582-10-04, the Gregorian from 1582-10-15
(the days between never happened). A year before AD 1 is written astronomically, with a sign: 0000 is 1 BC and
-0762 is 763 BC. julian_day, moon_phase, eclipse, separation and crescent read such years; the others were not
measured there.

EPH_VERIFY shape (any subset):
    {
      "iso_date": "2024-06-20",
      "claimed_julian_day": 2460481,

      "claimed_moon_phase": "full"|"new"|"first_quarter"|"last_quarter",
      "phase_tolerance_days": 1.5,

      "iso_date": "-0762-06-15",
      "claimed_eclipse": "solar"|"lunar", or with its kind: "total solar", "annular solar", "hybrid solar",
                         "partial solar", "total lunar", "partial lunar", "penumbral lunar",
      "tz_offset_hours": 3,              (optional: the clock the date was kept by; without it, any on Earth)
      "date_tolerance_days": 0.625,      (optional: may narrow the window, never widen it)

      "iso_date": "-0567-06-20",
      "bodies": ["mercury", "mars"],     (two of: sun, moon, mercury, venus, mars, jupiter, saturn, uranus,
                                          neptune, alcyone, aldebaran, antares, pollux, regulus, spica, zavijava
                                          (beta Virginis), zubeneschamali (beta Librae))
      "claimed_within_deg": 1,           (or "claimed_separation_deg": [6, 10]: so many degrees apart, at some moment)
      "tz_offset_hours": 3, "date_tolerance_days": 0.625,   (optional, as for an eclipse)
      "clock_hours": [19, 23],           (optional, with tz_offset_hours: only that span of the date's own clock)
      "lat": 32.54, "lon": 44.42,        (optional, with the Moon: the place it was seen from)

      "iso_date": "-0567-04-22", "lat": 32.54, "lon": 44.42,   (the evening's date, at the place: north, east +)
      "claimed_crescent_visible": true,  (seen by the naked eye in a clear sky; "calendar" optional, as for a date)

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
import re
from datetime import datetime, timedelta
from bisect import bisect_left
from fractions import Fraction
from typing import Any, Dict, List, Optional, Tuple

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band, bound, merge_checks, window_for, outside_range
from .probability import _share as _a_share  # one rule for a share from 0 to 1
from .base import dispatch  # declarative run() driver
from . import grav_scale as _grav  # G-anchored orbital period (Kepler's third law)
from ._integer import _exact_integer  # THE RULE (verifiers/_integer.py)


# ── Julian Day ─────────────────────────────────────────────────────────

def _julian_day(year: int, month: int, day: float, calendar: Optional[str] = None) -> float:
    """Meeus §7. Valid for both Julian and Gregorian; the gregorian
    correction kicks in at 1582-10-15, unless `calendar` ("Julian" or "Gregorian") names the one the date
    is written in. Each floor is the algorithm's own (tests/integer_fields.json)."""
    gregorian = (year, month, day) >= (1582, 10, 15) if calendar is None else calendar == "Gregorian"
    if month <= 2:
        year -= 1
        month += 12
    A = math.floor(year / 100)
    if gregorian:
        B = 2 - A + math.floor(A / 4)
    else:
        B = 0
    return math.floor(365.25 * (year + 4716)) + math.floor(30.6001 * (month + 1)) + day + B - 1524.5


_ISO_DATE = re.compile(r"([+-]?)(\d{4})-(\d{1,2})-(\d{1,2})")
_BC_READERS = "ephemeris.julian_day, ephemeris.moon_phase and ephemeris.eclipse"
_JD_FIRST_YEAR = -4712          # Meeus ch. 7: the algorithm holds from Julian Day 0, 4713 BC January 1


def _calendar(y: int, m: int, d: int, calendar: Optional[str] = None) -> str:
    if calendar is not None:
        return calendar
    return "Gregorian" if (y, m, d) >= (1582, 10, 15) else "Julian"


def _days_in_month(y: int, m: int, calendar: Optional[str] = None) -> int:
    if m == 2:
        if _calendar(y, m, 1, calendar) == "Julian":     # Julian: every fourth year, year 0 (1 BC) among them
            return 29 if y % 4 == 0 else 28
        return 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28
    return 30 if m in (4, 6, 9, 11) else 31


def _read_date(s: Any, *, bc: bool = False, calendar: Optional[str] = None) -> Tuple[int, int, int]:
    """(year, month, day) of a date as _julian_day reads it, the year astronomical (0 is 1 BC). A time may follow a T;
    it must be a time, and only the date is read. A year before AD 1 only when `bc`: a check that was not measured
    there refuses it. `calendar` ("Julian" or "Gregorian") reads the date in that calendar whatever its year; without
    it, Julian to 1582-10-04 and Gregorian from 1582-10-15. Raises ValueError with the words to send."""
    if not isinstance(s, str):
        raise ValueError("send the date as text, YYYY-MM-DD")
    date, sep, clock = s.partition("T")
    found = _ISO_DATE.fullmatch(date)
    if not found:
        raise ValueError("send the date as YYYY-MM-DD; a year before AD 1 with a sign, astronomically "
                         "(0000 is 1 BC, -0762 is 763 BC)")
    sign, ys, ms, ds = found.groups()
    y, m, d = _exact_integer(ys), _exact_integer(ms), _exact_integer(ds)   # digits the pattern matched: exact
    if sign == "-":
        y = -y
    if sep:
        try:
            datetime.fromisoformat("2000-01-01T" + clock.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"what follows the T is not a time: {clock!r}") from None
    if not 1 <= m <= 12:
        raise ValueError(f"there is no month {m}")
    if not 1 <= d <= _days_in_month(y, m, calendar):
        raise ValueError(f"{date} is not a day of the {_calendar(y, m, 1, calendar)} calendar")
    if calendar is None and (1582, 10, 4) < (y, m, d) < (1582, 10, 15):
        raise ValueError(f"{date} never happened: the Julian calendar's last day was 1582-10-04 and the "
                         f"Gregorian's first 1582-10-15")
    if y < 1 and not bc:
        raise ValueError(f"a year before AD 1 is read by {_BC_READERS}; this check was not measured there")
    return y, m, d


def _parse_iso_date(s: str, *, bc: bool = False) -> Optional[Tuple[int, int, int]]:
    try:
        return _read_date(s, bc=bc)
    except ValueError:
        return None


def _year_words(y: int) -> str:
    return f"{1 - y} BC" if y < 1 else f"AD {y}"


def verify_julian_day(spec: Dict[str, Any]) -> VerifierResult:
    name = "ephemeris.julian_day"
    iso = spec.get("iso_date", "")
    claimed = spec.get("claimed_julian_day")
    if not iso or claimed is None:
        return na(name)
    try:
        y, m, d = _read_date(iso, bc=True)
    except ValueError as e:
        return error(name, f"could not parse iso_date: {iso!r} ({e})")
    if y < _JD_FIRST_YEAR:
        return error(name, f"{iso} is before Julian Day 0 (4713 BC January 1), where the day count begins")
    actual_jd = _julian_day(y, m, d + 0.5)  # noon UT
    try:
        cj = float(claimed)
    except (TypeError, ValueError):
        return error(name, "claimed_julian_day must be numeric")
    diff = abs(actual_jd - cj)
    data = {"iso_date": iso, "calendar": _calendar(y, m, d), "year": _year_words(y),
            "actual_julian_day": actual_jd, "claimed_julian_day": cj, "diff": diff,
            "source": "Meeus Astronomical Algorithms ch. 7"}
    # we computed at noon; a half-day off the convention is the band
    return band(name, actual_jd, cj, 0.5, "julian_day", data, fmt="{:.2f}")


# ── Moon phase ─────────────────────────────────────────────────────────

# Reference new moon: 2000-01-06 18:14:00 UT, JD = 2451550.26
_REF_NEW_MOON_JD = 2451550.26
_SYNODIC_MONTH = 29.530588853


def _delta_t_days(jd: float) -> float:
    """ΔT = TT − UT, in days, by the long-term parabola of Morrison and Stephenson (2004): −20 + 32 u² seconds, u the
    centuries from 1820. Within 4 minutes of the ΔT NASA's Five Millennium Canon prints, −1999 to 3000 (MEASURED.md):
    the days and hours these checks read, not seconds."""
    u = (2000.0 + (jd - 2451545.0) / 365.25 - 1820.0) / 100.0
    return (-20.0 + 32.0 * u * u) / 86400.0


def _moon_phase_age_days(jd: float) -> float:
    """Days since the most recent mean new moon before the instant jd (UT). Range [0, 29.53). The lunations are
    Meeus's (ch. 49): counted in Terrestrial Time (ΔT added) and slowed by his T² term, so a date thousands of years
    from 2000 reads as near the true moon as a modern one. A true phase still sits up to about 0.75 day off the mean
    one (MEASURED.md); the tolerance of moon_phase holds that."""
    jde = jd + _delta_t_days(jd)
    T = (jde - 2451545.0) / 36525.0
    return (jde - _REF_NEW_MOON_JD - 0.00015437 * T * T) % _SYNODIC_MONTH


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
    try:
        y, m, d = _read_date(iso, bc=True)
    except ValueError as e:
        return error(name, f"could not parse iso_date: {iso!r} ({e})")
    if y < _SKY_FIRST_YEAR:
        return error(name, f"{iso} is before {_SKY_FIRST_YEAR}, the first year the moon here was measured "
                           f"against NASA's Five Millennium Canon")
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
        "calendar": _calendar(y, m, d), "year": _year_words(y),
        "source": "Meeus ch. 49 reference epoch 2000-01-06, mean lunations in TT (ΔT -20 + 32u² s)",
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


# ── Eclipses (Meeus ch. 49 and 54) ─────────────────────────────────────
# A new moon darkens the sun, and a full moon is darkened, only when the moon is near a node of its orbit. Meeus's
# chapter 54 finds, for the lunation k, the time of greatest eclipse and gamma, the least distance of the shadow's
# axis from Earth's centre in Earth radii, with u, the radius of the umbral cone; the kind follows from the two.
# Measured against NASA's Five Millennium Canon (Espenak and Meeus) on 347 eclipses from -1999 to 3000: gamma within
# 0.0073, the time within 5 minutes, and over 1,941 new and full moons in years whose eclipses NASA lists in full, no
# eclipse it does not list and one it does missed, a penumbral one that barely touched the shadow (MEASURED.md).
# Where the measured error could carry a claim across an edge, the check does not decide: _GAMMA_ERROR and _U_ERROR
# are about twice the worst differences measured, and _TIME_ERROR_DAYS keeps two hours clear of the date window's edge.

_K_EPOCH = 2451550.09766          # Meeus (49.1): the mean new moon of lunation 0, JDE
_K_MONTH = 29.530588861           # Meeus (49.1): the mean synodic month of the lunation series
_SKY_FIRST_YEAR, _SKY_LAST_YEAR = -1999, 3000     # the years measured against NASA's canon
_GAMMA_ERROR = 0.015              # worst measured 0.0073 (347 eclipses)
_U_ERROR = 0.001                  # worst 0.0004 against the u NASA's magnitudes imply (131 central eclipses)
_TIME_ERROR_DAYS = 2.0 / 24.0     # Meeus's time within 5 min; ΔT here within 4 min of NASA's; ΔT itself less sure far back
_ECLIPSE_WINDOW_DAYS = 1.25       # no clock sent: the date as kept on any clock on Earth, with the eclipse's own hours
_ECLIPSE_WINDOW_LOCAL_DAYS = 0.625    # the date's own clock sent: its day, with the eclipse's own hours
_ECLIPSE_BODY = {"solar": "solar", "sun": "solar", "lunar": "lunar", "moon": "lunar"}
_ECLIPSE_KINDS = {"solar": ("total", "annular", "hybrid", "partial"), "lunar": ("total", "partial", "penumbral")}
_ECLIPSE_FILLER = ("eclipse", "of", "the", "a", "an")
# A hybrid eclipse is total along part of its path and annular along the rest, so a claim of either holds of it
_KIND_HOLDS = {"total": ("total", "hybrid"), "annular": ("annular", "hybrid"), "hybrid": ("hybrid",),
               "partial": ("partial",), "penumbral": ("penumbral",)}


def _lunation_near(jde: float, full: bool) -> float:
    """The lunation k (Meeus ch. 49) nearest the instant jde: a whole number for a new moon, a whole number and a half
    for a full one."""
    half = 0.5 if full else 0.0
    return round((jde - _K_EPOCH) / _K_MONTH - half) + half


def _syzygy(k: float) -> Dict[str, float]:
    """Meeus ch. 54 for the lunation k: the instant of greatest eclipse (JDE, and UT by _delta_t_days), gamma and u."""
    r = math.radians
    T = k / 1236.85
    jde = 2451550.09766 + 29.530588861 * k + 0.00015437 * T ** 2 - 0.000000150 * T ** 3 + 0.00000000073 * T ** 4
    M = r(2.5534 + 29.10535670 * k - 0.0000014 * T ** 2 - 0.00000011 * T ** 3)
    Mp = r(201.5643 + 385.81693528 * k + 0.0107582 * T ** 2 + 0.00001238 * T ** 3 - 0.000000058 * T ** 4)
    F = r(160.7108 + 390.67050284 * k - 0.0016118 * T ** 2 - 0.00000227 * T ** 3 + 0.000000011 * T ** 4)
    Om = r(124.7746 - 1.56375588 * k + 0.0020672 * T ** 2 + 0.00000215 * T ** 3)
    E = 1 - 0.002516 * T - 0.0000074 * T ** 2
    F1 = F - r(0.02665) * math.sin(Om)
    A1 = r(299.77 + 0.107408 * k - 0.009173 * T ** 2)
    sin, cos = math.sin, math.cos
    if k % 1 == 0:                                       # a new moon
        t = jde - 0.4075 * sin(Mp) + 0.1721 * E * sin(M)
    else:
        t = jde - 0.4065 * sin(Mp) + 0.1727 * E * sin(M)
    t += (0.0161 * sin(2 * Mp) - 0.0097 * sin(2 * F1) + 0.0073 * E * sin(Mp - M) - 0.0050 * E * sin(Mp + M)
          - 0.0023 * sin(Mp - 2 * F1) + 0.0021 * E * sin(2 * M) + 0.0012 * sin(Mp + 2 * F1)
          + 0.0006 * E * sin(2 * Mp + M) - 0.0004 * sin(3 * Mp) - 0.0003 * E * sin(M + 2 * F1) + 0.0003 * sin(A1)
          - 0.0002 * E * sin(M - 2 * F1) - 0.0002 * E * sin(2 * Mp - M) - 0.0002 * sin(Om))
    P = (0.2070 * E * sin(M) + 0.0024 * E * sin(2 * M) - 0.0392 * sin(Mp) + 0.0116 * sin(2 * Mp)
         - 0.0073 * E * sin(Mp + M) + 0.0067 * E * sin(Mp - M) + 0.0118 * sin(2 * F1))
    Q = (5.2207 - 0.0048 * E * cos(M) + 0.0020 * E * cos(2 * M) - 0.3299 * cos(Mp) - 0.0060 * E * cos(Mp + M)
         + 0.0041 * E * cos(Mp - M))
    gamma = (P * cos(F1) + Q * sin(F1)) * (1 - 0.0048 * abs(cos(F1)))
    u = 0.0059 + 0.0046 * E * cos(M) - 0.0182 * cos(Mp) + 0.0004 * cos(2 * Mp) - 0.0005 * cos(M + Mp)
    return {"k": k, "jde": t, "ut": t - _delta_t_days(t), "gamma": gamma, "u": u}


def _eclipse_kind(body: str, gamma: float, u: float) -> Optional[str]:
    """Meeus ch. 54: the kind of eclipse gamma and u make, or None for none."""
    g = abs(gamma)
    if body == "solar":
        if g >= 1.5433 + u:
            return None
        if g < 0.9972:                                   # central
            if u < 0:
                return "total"
            if u > 0.0047:
                return "annular"
            return "hybrid" if u < 0.00464 * math.sqrt(1 - g * g) else "annular"
        if g < 0.9972 + abs(u):                          # total or annular, though not central
            return "total" if u < 0 else "annular"
        return "partial"
    if g >= 1.5573 + u:
        return None
    if g >= 1.0128 - u:
        return "penumbral"
    return "partial" if g > 0.4678 - u else "total"


def _eclipse_claim_holds(body: str, kind: Optional[str], gamma: float, u: float) -> bool:
    found = _eclipse_kind(body, gamma, u)
    return found is not None and (kind is None or found in _KIND_HOLDS[kind])


_ERROR_STEPS = [i / 4.0 for i in range(-4, 5)]           # nine points across each error, edges included


def _eclipse_claim_settled(body: str, kind: Optional[str], gamma: float, u: float) -> Optional[bool]:
    """True or False when the claim reads the same at every point of a grid across the measured error around (gamma,
    u); None when it does not, so the claim sits too near an edge for this method to decide."""
    answers = {_eclipse_claim_holds(body, kind, gamma + a * _GAMMA_ERROR, u + b * _U_ERROR)
               for a in _ERROR_STEPS for b in _ERROR_STEPS}
    return answers.pop() if len(answers) == 1 else None


def _read_eclipse_claim(raw: Any) -> Tuple[str, Optional[str]]:
    words = (raw.strip().lower().replace("_", " ").replace("-", " ").split() if isinstance(raw, str) else [])
    words = [w for w in words if w not in _ECLIPSE_FILLER]
    bodies = {_ECLIPSE_BODY[w] for w in words if w in _ECLIPSE_BODY}
    kinds = [w for w in words if w in _KIND_HOLDS]
    other = [w for w in words if w not in _ECLIPSE_BODY and w not in _KIND_HOLDS]
    send = ('send solar or lunar, with total, annular, hybrid or partial for a solar eclipse or total, partial or '
            'penumbral for a lunar one, as "total solar"')
    if len(bodies) != 1 or len(kinds) > 1 or other:
        raise ValueError(f"claimed_eclipse {raw!r} names no one eclipse: {send}")
    body = bodies.pop()
    kind = kinds[0] if kinds else None
    if kind is not None and kind not in _ECLIPSE_KINDS[body]:
        raise ValueError(f"no {body} eclipse is {kind}: {send}")
    return body, kind


def _jd_to_iso_minute(jd: float) -> str:
    """A Julian Day as its date (the calendar of _julian_day) and its clock time, to the nearest minute."""
    jd += 30.0 / 86400.0                                 # the clock below drops the seconds
    clock = timedelta(days=(jd + 0.5) % 1.0)
    hours, rest = divmod(clock.seconds, 3600)
    return f"{_jd_to_iso_date(jd)} {hours:02d}:{rest // 60:02d}"


def _eclipse_words(body: str, s: Dict[str, float]) -> Dict[str, Any]:
    g, u = s["gamma"], s["u"]
    out: Dict[str, Any] = {"greatest_eclipse_ut": _jd_to_iso_minute(s["ut"]),
                           "kind": _eclipse_kind(body, g, u) or "none", "gamma": g, "u": u}
    if body == "lunar":
        out["penumbral_magnitude"] = (1.5573 + u - abs(g)) / 0.5450
        out["umbral_magnitude"] = (1.0128 - u - abs(g)) / 0.5450
    elif out["kind"] == "partial":
        out["magnitude"] = (1.5433 + u - abs(g)) / (0.5461 + 2 * u)
    return out


def verify_eclipse(spec: Dict[str, Any]) -> VerifierResult:
    """Was there a solar (or lunar) eclipse, of the kind claimed, on the date? The new (or full) moon nearest the
    date is found, and the claim holds when its greatest eclipse falls inside the date's window and its gamma and u
    make an eclipse of that kind (Meeus ch. 54). Where on Earth it was seen is not checked: a solar eclipse is seen
    only along its track, a lunar one from the side of Earth in night."""
    name = "ephemeris.eclipse"
    iso, raw = spec.get("iso_date"), spec.get("claimed_eclipse")
    if not iso or not raw:
        return na(name)
    try:
        body, kind = _read_eclipse_claim(raw)
        y, m, d = _read_date(iso, bc=True)
    except ValueError as e:
        return error(name, str(e))
    if not _SKY_FIRST_YEAR <= y <= _SKY_LAST_YEAR:
        return error(name, f"{iso} is outside {_SKY_FIRST_YEAR} to {_SKY_LAST_YEAR}, the years this check was "
                           f"measured on against NASA's Five Millennium Canon")
    tz_raw = spec.get("tz_offset_hours")
    try:
        if isinstance(tz_raw, bool):
            raise ValueError
        tz = 0.0 if tz_raw is None else float(tz_raw)
    except (TypeError, ValueError, OverflowError):
        return error(name, "tz_offset_hours must be a number of hours from -14 to 14")
    if not math.isfinite(tz) or abs(tz) > 14:
        return error(name, "tz_offset_hours must be a number of hours from -14 to 14")
    window = clamp_tol(spec, "date_tolerance_days",
                       _ECLIPSE_WINDOW_DAYS if tz_raw is None else _ECLIPSE_WINDOW_LOCAL_DAYS)

    noon = _julian_day(y, m, d + 0.5) - tz / 24.0        # noon of the date on its own clock, in UT
    k = _lunation_near(noon + _delta_t_days(noon), body == "lunar")
    s = min((_syzygy(k + i) for i in (-1, 0, 1)), key=lambda c: abs(c["ut"] - noon))
    offset = s["ut"] - noon
    moon = "new moon" if body == "solar" else "full moon"
    said = f"{kind + ' ' if kind else ''}{body} eclipse"
    nearby = [_syzygy(k + i) for i in range(-13, 14)]
    sure = [c for c in nearby if _eclipse_claim_settled(body, None, c["gamma"], c["u"])]
    before = [c for c in sure if c["ut"] < noon]
    after = [c for c in sure if c["ut"] >= noon]
    data: Dict[str, Any] = {
        "iso_date": iso, "calendar": _calendar(y, m, d), "year": _year_words(y), "claimed": said,
        "tz_offset_hours": tz if tz_raw is not None else None, "window_days": window,
        "nearest": dict(_eclipse_words(body, s), syzygy=moon, days_from_noon_of_the_date=offset,
                        delta_t_s=_delta_t_days(s["jde"]) * 86400.0),
        "eclipses_nearest_the_date": [_eclipse_words(body, c) for c in (before[-1:] + after[:1])],
        "method": ("Meeus, Astronomical Algorithms (2nd ed.) ch. 49 and 54; ΔT -20 + 32u² s (Morrison and "
                   "Stephenson 2004); measured against NASA's Five Millennium Canon, -1999 to 3000"),
        "not_checked": ("where on Earth it was seen: a solar eclipse is seen only along its track, a lunar one from "
                        "the side of Earth in night"),
    }
    time = band(name, offset, 0.0, window, "days_from_noon_of_the_date", None, fmt="{:+.2f}", unit="d")
    if time.status == "ERROR":                           # could not compare stays could not compare
        return error(name, time.detail, dict(time.data or {}, **data))
    if abs(abs(offset) - window) < _TIME_ERROR_DAYS:
        return na(name, f"the {moon} nearest {iso} is {offset:+.2f} d from its noon, within {_TIME_ERROR_DAYS * 24:.0f} "
                        f"hours of the window's edge ({window:g} d): too near to decide", data)
    if time.status != "CONFIRMED":
        return mismatch(name, f"no {moon} falls within {window:g} d of {iso}: the nearest is "
                              f"{data['nearest']['greatest_eclipse_ut']} UT, {offset:+.2f} d from its noon, so no "
                              f"{body} eclipse was on that date", dict(time.data or {}, **data))
    settled = _eclipse_claim_settled(body, kind, s["gamma"], s["u"])
    found = data["nearest"]["kind"]
    if settled is None:
        return na(name, f"the {moon} of {iso} gives gamma {s['gamma']:+.4f} and u {s['u']:+.4f}, within this "
                        f"method's measured error of an edge between kinds of eclipse ({found} by the point "
                        f"values): too near to decide", data)
    edge = 1.5433 + s["u"] if body == "solar" else 1.5573 + s["u"]
    reach = bound(name, abs(s["gamma"]), edge, "max", "abs_gamma", None, fmt="{:.4f}")
    if reach.status == "ERROR":
        return error(name, reach.detail, dict(reach.data or {}, **data))
    merged = merge_checks(name, [time, reach], data)
    if merged.status == "ERROR":
        return merged
    if not settled:
        if found != "none":
            merged.data["counterexample"] = {"what": "kind", "claimed": kind, "recomputed": found}
        what = (f"no {body} eclipse: the shadow's axis passes {abs(s['gamma']):.4f} Earth radii from Earth's "
                f"centre, and an eclipse needs less than {edge:.4f}") if found == "none" else f"a {found} {body} eclipse"
        return mismatch(name, f"the {moon} of {data['nearest']['greatest_eclipse_ut']} UT ({_year_words(y)}) made "
                              f"{what}, not a {said}", merged.data)
    return confirm(name, f"a {found} {body} eclipse, greatest at {data['nearest']['greatest_eclipse_ut']} UT "
                         f"({_year_words(y)}, {data['calendar']} calendar), {offset:+.2f} d from noon of {iso}; "
                         f"the claimed {said} holds (where it was seen is not checked)", merged.data)


# ── Planets and bright stars: how near two stood on a date (Standish and Williams 1992) ──────────
# The planets are E. M. Standish's "Keplerian Elements for Approximate Positions of the Major Planets" (Standish and
# Williams 1992), the set JPL gives for 3000 BC to 3000 AD: Table 2a, with the terms of Table 2b added to the mean
# anomaly of Jupiter to Neptune. Read 2026-12-12 at https://ssd.jpl.nasa.gov/planets/approx_pos.html. A position is
# in the J2000 frame (the mean ecliptic and equinox of J2000, then the equator by JPL's obliquity), astrometric: the
# planet where its light left it, seen from the Earth-Moon barycentre. Measured against JPL Horizons (DE441) at 400
# instants from 1999 BC to AD 3000 (tests/fixtures/horizons_planets.csv; MEASURED.md, measurement 7).

_PLANET_ELEMENTS = {   # a (au), e, I, L, longitude of perihelion, longitude of the node (deg); then each one's rate per century
    "mercury": ((0.38709843, 0.20563661, 7.00559432, 252.25166724, 77.45771895, 48.33961819),
                (0.00000000, 0.00002123, -0.00590158, 149472.67486623, 0.15940013, -0.12214182)),
    "venus":   ((0.72332102, 0.00676399, 3.39777545, 181.97970850, 131.76755713, 76.67261496),
                (-0.00000026, -0.00005107, 0.00043494, 58517.81560260, 0.05679648, -0.27274174)),
    "earth":   ((1.00000018, 0.01673163, -0.00054346, 100.46691572, 102.93005885, -5.11260389),
                (-0.00000003, -0.00003661, -0.01337178, 35999.37306329, 0.31795260, -0.24123856)),
    "mars":    ((1.52371243, 0.09336511, 1.85181869, -4.56813164, -23.91744784, 49.71320984),
                (0.00000097, 0.00009149, -0.00724757, 19140.29934243, 0.45223625, -0.26852431)),
    "jupiter": ((5.20248019, 0.04853590, 1.29861416, 34.33479152, 14.27495244, 100.29282654),
                (-0.00002864, 0.00018026, -0.00322699, 3034.90371757, 0.18199196, 0.13024619)),
    "saturn":  ((9.54149883, 0.05550825, 2.49424102, 50.07571329, 92.86136063, 113.63998702),
                (-0.00003065, -0.00032044, 0.00451969, 1222.11494724, 0.54179478, -0.25015002)),
    "uranus":  ((19.18797948, 0.04685740, 0.77298127, 314.20276625, 172.43404441, 73.96250215),
                (-0.00020455, -0.00001550, -0.00180155, 428.49512595, 0.09266985, 0.05739699)),
    "neptune": ((30.06952752, 0.00895439, 1.77005520, 304.22289287, 46.68158724, 131.78635853),
                (0.00006447, 0.00000818, 0.00022400, 218.46515314, 0.01009938, -0.00606302)),
}
_PLANET_EXTRA = {      # Table 2b: b, c, s, f, for M + b T² + c cos(f T) + s sin(f T)
    "jupiter": (-0.00012452, 0.06064060, -0.35635438, 38.35125000),
    "saturn":  (0.00025899, -0.13434469, 0.87320147, 38.35125000),
    "uranus":  (0.00058331, -0.97731848, 0.17689245, 7.67025000),
    "neptune": (-0.00041348, 0.68346318, -0.10162547, 7.67025000),
}
_PLANET_STATED_ERROR = {   # JPL's approximate largest heliocentric errors, 3000 BC to 3000 AD: longitude ("), latitude ("), distance (1000 km)
    "mercury": (20, 15, 1), "venus": (40, 30, 8), "earth": (40, 15, 15), "mars": (100, 40, 30),
    "jupiter": (600, 100, 1000), "saturn": (1000, 100, 4000), "uranus": (2000, 30, 8000), "neptune": (400, 15, 4000),
}
_ERROR_MARGIN = 1.5    # the stated errors held at all 3,200 positions measured (the worst 0.94 of them); half again over that
# Bright stars near the ecliptic: Hipparcos, the new reduction (van Leeuwen 2007; VizieR I/311/hip2), ICRS at epoch
# J1991.25: right ascension and declination (deg), proper motion in each (mas a year, the first times cos dec).
_STARS = {
    "alcyone":   (56.87110081, 24.10524179, 19.34, -43.67),       # HIP 17702, eta Tauri, in the Pleiades
    "aldebaran": (68.98000194, 16.50976158, 63.45, -188.94),      # HIP 21421, alpha Tauri
    "pollux":    (116.33068294, 28.02631022, -626.55, -45.80),    # HIP 37826, beta Geminorum
    "regulus":   (152.09358042, 11.96719519, -248.73, 5.59),      # HIP 49669, alpha Leonis
    "spica":     (201.29835228, -11.16124494, -42.35, -30.67),    # HIP 65474, alpha Virginis
    "antares":   (247.35194829, -26.43194598, -12.11, -23.30),    # HIP 80763, alpha Scorpii
    "zavijava":  (177.67202597, 1.76537702, 740.23, -270.43),     # HIP 57757, beta Virginis
    "zubeneschamali": (229.25196592, -9.38286665, -98.10, -19.65),  # HIP 74785, beta Librae
}
_STAR_ERROR_DEG = 0.01           # the proper motions' own errors over 5,000 years, and the radial motion left out, are a few arcseconds
_HIPPARCOS_EPOCH_JD = 2448349.0625
_JPL_OBLIQUITY = math.radians(23.43928)
_LIGHT_AU_PER_DAY = 173.1446326846693            # 299,792.458 km/s for a day, in au of 149,597,870.7 km
_AU_KM = 149597870.7
_ARCSEC = math.pi / 648000.0
_SEPARATION_STEP_DAYS = 1.0 / 144.0              # ten minutes
_SEPARATION_WINDOW_DAYS = 1.25                   # as an eclipse: the date as kept on any clock on Earth
_SEPARATION_WINDOW_LOCAL_DAYS = 0.625
_SKY_BODIES = ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune") + tuple(sorted(_STARS))


def _heliocentric(body: str, jde: float) -> Tuple[float, float, float]:
    """A planet's place about the Sun (au), in the J2000 ecliptic frame, at Julian Ephemeris Day jde: JPL's six steps."""
    T = (jde - 2451545.0) / 36525.0
    now, rate = _PLANET_ELEMENTS[body]
    a, e, inc, L, peri, node = (v + r * T for v, r in zip(now, rate))
    M = L - peri
    if body in _PLANET_EXTRA:
        b, c, s, f = _PLANET_EXTRA[body]
        M += b * T * T + c * math.cos(math.radians(f * T)) + s * math.sin(math.radians(f * T))
    M = math.radians((M + 180.0) % 360.0 - 180.0)
    E = M + e * math.sin(M)
    for _ in range(50):                                   # Kepler's equation, by Newton's steps
        step = (M - (E - e * math.sin(E))) / (1.0 - e * math.cos(E))
        E += step
        if abs(step) < 1e-12:
            break
    xp, yp = a * (math.cos(E) - e), a * math.sqrt(1.0 - e * e) * math.sin(E)
    w, O, I = math.radians(peri - node), math.radians(node), math.radians(inc)
    cw, sw, cO, sO, cI, sI = math.cos(w), math.sin(w), math.cos(O), math.sin(O), math.cos(I), math.sin(I)
    return ((cw * cO - sw * sO * cI) * xp + (-sw * cO - cw * sO * cI) * yp,
            (cw * sO + sw * cO * cI) * xp + (-sw * sO + cw * cO * cI) * yp,
            (sw * sI) * xp + (cw * sI) * yp)


def _stated_error_au(body: str, at: Tuple[float, float, float]) -> float:
    """How far a planet may sit from its true place by JPL's stated errors (au): the larger angle times its distance
    from the Sun, and the distance's own error, which can lie across the line of sight."""
    lon, lat, dist = _PLANET_STATED_ERROR[body]
    return max(lon, lat) * _ARCSEC * math.sqrt(sum(c * c for c in at)) + dist * 1000.0 / _AU_KM


def _sky_place(name: str, jde: float) -> Tuple[Tuple[float, float, float], float]:
    """Where a body stood on the sky from Earth at the instant jde (Terrestrial Time): a unit vector in the J2000
    equatorial frame, and how far from it, in degrees, the true place may be (the stated errors, with the margin)."""
    if name in _STARS:
        ra, dec, pm_ra, pm_dec = _STARS[name]
        years = (jde - _HIPPARCOS_EPOCH_JD) / 365.25
        a, d = math.radians(ra), math.radians(dec)
        k = years * _ARCSEC / 1000.0
        g = (math.cos(d) * math.cos(a) + (-math.sin(a) * pm_ra - math.sin(d) * math.cos(a) * pm_dec) * k,
             math.cos(d) * math.sin(a) + (math.cos(a) * pm_ra - math.sin(d) * math.sin(a) * pm_dec) * k,
             math.sin(d) + math.cos(d) * pm_dec * k)
        n = math.sqrt(sum(c * c for c in g))
        return (g[0] / n, g[1] / n, g[2] / n), _STAR_ERROR_DEG
    earth = _heliocentric("earth", jde)
    off = _stated_error_au("earth", earth)
    if name == "sun":
        g = (-earth[0], -earth[1], -earth[2])
    else:
        lag = 0.0
        for _ in range(3):                                # light time: the planet where its light left it
            p = _heliocentric(name, jde - lag)
            g = (p[0] - earth[0], p[1] - earth[1], p[2] - earth[2])
            lag = math.sqrt(sum(c * c for c in g)) / _LIGHT_AU_PER_DAY
        off += _stated_error_au(name, p)
    dist = math.sqrt(sum(c * c for c in g))
    ce, se = math.cos(_JPL_OBLIQUITY), math.sin(_JPL_OBLIQUITY)
    q = (g[0], ce * g[1] - se * g[2], se * g[1] + ce * g[2])
    return (q[0] / dist, q[1] / dist, q[2] / dist), math.degrees(off / dist) * _ERROR_MARGIN


def _angle_deg(u: Tuple[float, float, float], v: Tuple[float, float, float]) -> float:
    cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    return math.degrees(math.atan2(math.sqrt(sum(c * c for c in cross)), sum(a * b for a, b in zip(u, v))))


def _sky_separation(a: str, b: str, jd_ut: float) -> Tuple[float, float]:
    """The angle between two bodies on the sky at jd_ut (UT), and how far from it the true angle may be (deg)."""
    jde = jd_ut + _delta_t_days(jd_ut)
    (u, eu), (v, ev) = _sky_place(a, jde), _sky_place(b, jde)
    return _angle_deg(u, v), eu + ev


def _read_sky_bodies(raw: Any) -> Tuple[str, str]:
    names = ", ".join(_SKY_BODIES)
    if not isinstance(raw, (list, tuple)) or len(raw) != 2 or not all(isinstance(x, str) for x in raw):
        raise ValueError(f"bodies is a list of two names, from: {names}")
    a, b = (x.strip().lower() for x in raw)
    for x in (a, b):
        if x not in _SKY_BODIES:
            raise ValueError(f"{x!r} is not a body read here: {names}")
    if a == b:
        raise ValueError("bodies names one body twice: name two")
    return a, b


def _read_degrees(raw: Any, field: str) -> float:
    if isinstance(raw, bool) or isinstance(raw, str):
        raise ValueError(f"{field} must be a number of degrees from 0 to 180")
    try:
        v = float(raw)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{field} must be a number of degrees from 0 to 180") from None
    if not math.isfinite(v) or v < 0.0 or v > 180.0:
        raise ValueError(f"{field} must be a number of degrees from 0 to 180")
    return v


def _read_separation_claim(spec: Dict[str, Any]) -> Tuple[float, float]:
    within, span = spec.get("claimed_within_deg"), spec.get("claimed_separation_deg")
    if (within is None) == (span is None):
        raise ValueError("send one claim: claimed_within_deg (the two came within so many degrees) or "
                         "claimed_separation_deg ([least, most] degrees apart)")
    if within is not None:
        hi = _read_degrees(within, "claimed_within_deg")
        if hi == 0.0:
            raise ValueError("claimed_within_deg must be more than 0: two bodies are never measured at no angle at all")
        return 0.0, hi
    if not isinstance(span, (list, tuple)) or len(span) != 2:
        raise ValueError("claimed_separation_deg is [least, most], in degrees")
    lo, hi = _read_degrees(span[0], "claimed_separation_deg"), _read_degrees(span[1], "claimed_separation_deg")
    if not lo < hi:
        raise ValueError("claimed_separation_deg is [least, most], the least below the most")
    return lo, hi


def _read_clock_hours(raw: Any, tz_raw: Any) -> Optional[Tuple[float, float]]:
    if raw is None:
        return None
    if tz_raw is None:
        raise ValueError("clock_hours needs tz_offset_hours: the hours are read on the date's own clock")
    why = "clock_hours is [from, to], hours on the date's own clock from 0 to 27 (27 is 3 in the morning after)"
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError(why)
    if any(isinstance(h, bool) or not isinstance(h, (int, float)) for h in raw):
        raise ValueError(why)
    h1, h2 = float(raw[0]), float(raw[1])
    if not (math.isfinite(h1) and math.isfinite(h2)) or not 0.0 <= h1 < h2 <= 27.0:
        raise ValueError(why)
    return h1, h2


def _read_observer(spec: Dict[str, Any]) -> Optional[Tuple[float, float]]:
    lat, lon = spec.get("lat"), spec.get("lon")
    if lat is None and lon is None:
        return None
    if lat is None or lon is None:
        raise ValueError("send lat and lon together, the place the Moon was seen from (north and east positive)")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (lat, lon)):
        raise ValueError("lat and lon are numbers of degrees (north and east positive)")
    lat, lon = float(lat), float(lon)
    if not (math.isfinite(lat) and math.isfinite(lon)) or abs(lat) > 90 or abs(lon) > 180:
        raise ValueError(f"lat must be within ±90 and lon within ±180 (got {lat:g}, {lon:g})")
    return lat, lon


def verify_separation(spec: Dict[str, Any]) -> VerifierResult:
    """How near two of the sky's bodies stood on a date: the Sun, the Moon, a planet, or a bright star near the
    ecliptic. The claim is that at some moment of the date they stood within a span of degrees of each other
    (claimed_within_deg is the span from 0). Every ten minutes of the date's window, the angle between them is worked
    out with how far the true angle may be from it; the claim holds when at some moment the whole of that reach is
    inside the span, and is refuted when at no moment any of it is. The Moon is read from the place sent (lat, lon),
    or from Earth's centre with its parallax, up to a degree, in the reach; clock_hours narrows the window to hours on
    the date's own clock. Whether the two could be seen, above the horizon in a dark sky, is not checked."""
    name = "ephemeris.separation"
    iso, raw = spec.get("iso_date"), spec.get("bodies")
    if not iso or raw is None or (spec.get("claimed_within_deg") is None and spec.get("claimed_separation_deg") is None):
        return na(name)
    try:
        a, b = _read_sky_bodies(raw)
        lo, hi = _read_separation_claim(spec)
        y, m, d = _read_date(iso, bc=True)
    except ValueError as e:
        return error(name, str(e))
    if not _SKY_FIRST_YEAR <= y <= _SKY_LAST_YEAR:
        return error(name, f"{iso} is outside {_SKY_FIRST_YEAR} to {_SKY_LAST_YEAR}, the years this check was "
                           f"measured on against JPL Horizons")
    tz_raw = spec.get("tz_offset_hours")
    try:
        if isinstance(tz_raw, bool):
            raise ValueError
        tz = 0.0 if tz_raw is None else float(tz_raw)
    except (TypeError, ValueError, OverflowError):
        return error(name, "tz_offset_hours must be a number of hours from -14 to 14")
    if not math.isfinite(tz) or abs(tz) > 14:
        return error(name, "tz_offset_hours must be a number of hours from -14 to 14")
    window = clamp_tol(spec, "date_tolerance_days",
                       _SEPARATION_WINDOW_DAYS if tz_raw is None else _SEPARATION_WINDOW_LOCAL_DAYS)
    moon = "moon" in (a, b)
    try:
        hours = _read_clock_hours(spec.get("clock_hours"), tz_raw)
        observer = _read_observer(spec) if moon else None
    except ValueError as e:
        return error(name, str(e))
    if moon or hours is not None:
        return _separation_by_readings(name, iso, (y, m, d), (a, b), (lo, hi), tz, tz_raw, window, hours, observer)

    noon = _julian_day(y, m, d + 0.5) - tz / 24.0        # noon of the date on its own clock, in UT
    first, last = noon - window - _TIME_ERROR_DAYS, noon + window + _TIME_ERROR_DAYS
    seen: List[Tuple[float, float, float]] = []
    t = first
    while t <= last:
        s, err = _sky_separation(a, b, t)
        seen.append((t, s, err))
        t += _SEPARATION_STEP_DAYS
    drift = max(abs(q[1] - p[1]) for p, q in zip(seen, seen[1:]))   # how far the angle may move between two readings
    sure = [p for p in seen if abs(p[0] - noon) <= window - _TIME_ERROR_DAYS]
    # an angle is never below 0, so a span from 0 asks only that the angle's whole reach fall under its top
    held = [p for p in sure if (lo == 0.0 or p[1] - p[2] >= lo) and p[1] + p[2] <= hi]
    could = [p for p in seen if p[1] + p[2] + drift >= lo and p[1] - p[2] - drift <= hi]
    nearest, farthest = min(seen, key=lambda p: p[1]), max(seen, key=lambda p: p[1])
    span = f"within {hi:g}°" if lo == 0.0 else f"{lo:g}° to {hi:g}° apart"

    def moment(p: Tuple[float, float, float]) -> Dict[str, Any]:
        return {"ut": _jd_to_iso_minute(p[0]), "separation_deg": p[1], "reach_deg": p[2]}

    data: Dict[str, Any] = {
        "iso_date": iso, "calendar": _calendar(y, m, d), "year": _year_words(y), "bodies": [a, b],
        "claimed": span, "claimed_least_deg": lo, "claimed_most_deg": hi,
        "tz_offset_hours": tz if tz_raw is not None else None, "window_days": window,
        "nearest": moment(nearest), "farthest": moment(farthest),
        "method": ("planets: Standish and Williams (1992), JPL's approximate elements for 3000 BC to 3000 AD, with "
                   "their stated errors taken half again; stars: Hipparcos (van Leeuwen 2007) carried by their proper "
                   "motions; ΔT -20 + 32u² s (Morrison and Stephenson 2004); measured against JPL Horizons (DE441), "
                   "-1999 to 3000"),
        "not_checked": "whether the two could be seen: above the horizon, in a dark sky",
    }
    if held:
        p = min(held, key=lambda q: abs(q[0] - noon))
        data["held_at"] = moment(p)
        return confirm(name, f"{a} and {b} stood {p[1]:.2f}° apart at {data['held_at']['ut']} UT ({_year_words(y)}, "
                             f"{data['calendar']} calendar), true to within {p[2]:.2f}°: the claimed {span} on {iso} "
                             f"holds (whether they could be seen is not checked)", data)
    if not could:
        data["counterexample"] = {"what": "separation_deg", "claimed": [lo, hi],
                                  "recomputed": [nearest[1], farthest[1]]}
        return mismatch(name, f"on {iso} ({_year_words(y)}) {a} and {b} were never {span}: they stood "
                              f"{nearest[1]:.2f}° to {farthest[1]:.2f}° apart, each true to within "
                              f"{max(p[2] for p in seen):.2f}°", data)
    return na(name, f"on {iso} {a} and {b} stood {nearest[1]:.2f}° to {farthest[1]:.2f}° apart, true to within "
                    f"{max(p[2] for p in seen):.2f}°: within this method's error of the claimed {span}, too near "
                    f"to decide", data)


def _pair_angle(a: str, b: str, jd_ut: float, dt: float,
                observer: Optional[Tuple[float, float]]) -> Tuple[float, float]:
    """The angle between two bodies at jd_ut (UT) read with ΔT = dt (days), and how far the true angle may be from
    it. With the Moon, both are carried to the equator of date and the Moon is seen from the observer's place, or,
    with no place, from Earth's centre with its whole parallax added to the reach."""
    jde = jd_ut + dt
    if "moon" not in (a, b):
        (u, eu), (v, ev) = _sky_place(a, jde), _sky_place(b, jde)
        return _angle_deg(u, v), eu + ev
    o, eo = _sky_place(b if a == "moon" else a, jde)
    mu, dist, mreach = _moon_place(jde)
    o_d, m_d = _precess_to_date(o, jde), _precess_to_date(mu, jde)
    if observer is None:
        return _angle_deg(o_d, m_d), eo + mreach + math.degrees(math.asin(_EARTH_RADIUS_KM / dist))
    return _angle_deg(o_d, _topocentric(m_d, dist, jd_ut, *observer)), eo + mreach


def _separation_by_readings(name: str, iso: str, ymd: Tuple[int, int, int], pair: Tuple[str, str],
                            claim: Tuple[float, float], tz: float, tz_raw: Any, window: float,
                            hours: Optional[Tuple[float, float]],
                            observer: Optional[Tuple[float, float]]) -> VerifierResult:
    """ephemeris.separation with the Moon, or within clock hours. The Moon crosses its own width in an hour, so ΔT's
    error is not kept off the window's edges as for the slow bodies: at each moment the angle is read five times across
    ΔT's error, and a moment holds the claim only when every reading's reach lies inside the span."""
    (y, m, d), (a, b), (lo, hi) = ymd, pair, claim
    if hours is not None:
        midnight = _julian_day(y, m, d) - tz / 24.0          # the start of the date on its own clock, in UT
        start, end = midnight + hours[0] / 24.0, midnight + hours[1] / 24.0
    else:
        noon = _julian_day(y, m, d + 0.5) - tz / 24.0
        start, end = noon - window, noon + window
    spread = _CRESCENT_DT_ERROR_DAYS if 1600 <= y <= 2100 else _TIME_ERROR_DAYS
    rows: List[Tuple[float, List[float], float]] = []
    t = start
    while True:
        dt0 = _delta_t_days(t)
        vals = [_pair_angle(a, b, t, dt0 + k * spread, observer) for k in _CRESCENT_STEPS]
        angles = [v[0] for v in vals]
        bend = max(abs(p - q) for p, q in zip(angles, angles[1:]))     # a turn between two readings of ΔT
        rows.append((t, angles, max(v[1] for v in vals) + bend))
        if t >= end:
            break
        t = min(t + _SEPARATION_STEP_DAYS, end)
    drift = max((max(abs(p - q) for p, q in zip(r1[1], r2[1])) for r1, r2 in zip(rows, rows[1:])), default=0.0)
    held = [r for r in rows if (lo == 0.0 or min(r[1]) - r[2] >= lo) and max(r[1]) + r[2] <= hi]
    could = [r for r in rows if max(r[1]) + r[2] + drift >= lo and min(r[1]) - r[2] - drift <= hi]
    mid = len(_CRESCENT_STEPS) // 2
    nearest, farthest = min(rows, key=lambda r: r[1][mid]), max(rows, key=lambda r: r[1][mid])
    span = f"within {hi:g}°" if lo == 0.0 else f"{lo:g}° to {hi:g}° apart"

    def moment(r: Tuple[float, List[float], float]) -> Dict[str, Any]:
        return {"ut": _jd_to_iso_minute(r[0]), "separation_deg": r[1][mid], "reach_deg": r[2] + (max(r[1]) - min(r[1])) / 2}

    data: Dict[str, Any] = {
        "iso_date": iso, "calendar": _calendar(y, m, d), "year": _year_words(y), "bodies": [a, b],
        "claimed": span, "claimed_least_deg": lo, "claimed_most_deg": hi,
        "tz_offset_hours": tz if tz_raw is not None else None, "window_days": window,
        "clock_hours": list(hours) if hours is not None else None,
        "observer": {"lat": observer[0], "lon": observer[1]} if observer is not None else None,
        "delta_t_error_minutes": spread * 1440.0,
        "nearest": moment(nearest), "farthest": moment(farthest),
        "method": ("the Moon: ELP 2000-82B (194 terms, its tidal term fitted to DE441), from the place sent or from "
                   "Earth's centre with its parallax in the reach; planets: Standish and Williams (1992), JPL's "
                   "approximate elements, their stated errors taken half again; stars: Hipparcos (van Leeuwen 2007) "
                   "carried by their proper motions; ΔT -20 + 32u² s (Morrison and Stephenson 2004), read five times "
                   "across its error; measured against JPL Horizons (DE441), -1999 to 3000"),
        "not_checked": "whether the two could be seen: above the horizon, in a dark sky",
    }
    where = "" if observer is None else f" from latitude {observer[0]:g}, longitude {observer[1]:g}"
    when = "" if hours is None else f" between {hours[0]:g}h and {hours[1]:g}h on its own clock"
    if held:
        r = held[0]
        data["held_at"] = moment(r)
        return confirm(name, f"{a} and {b} stood {r[1][mid]:.2f}° apart{where} at {data['held_at']['ut']} UT "
                             f"({_year_words(y)}, {data['calendar']} calendar), true to within "
                             f"{data['held_at']['reach_deg']:.2f}° across ΔT's error: the claimed {span} on "
                             f"{iso}{when} holds (whether they could be seen is not checked)", data)
    lowest = min(min(r[1]) for r in rows)
    highest = max(max(r[1]) for r in rows)
    reach = max(r[2] for r in rows)
    if not could:
        data["counterexample"] = {"what": "separation_deg", "claimed": [lo, hi], "recomputed": [lowest, highest]}
        return mismatch(name, f"on {iso}{when} ({_year_words(y)}) {a} and {b} were never {span}{where}: they stood "
                              f"{lowest:.2f}° to {highest:.2f}° apart across ΔT's error, each true to within "
                              f"{reach:.2f}°", data)
    return na(name, f"on {iso}{when} {a} and {b} stood {lowest:.2f}° to {highest:.2f}° apart{where} across ΔT's "
                    f"error, true to within {reach:.2f}°: within this method's error of the claimed {span}, too near "
                    f"to decide", data)


# ── The Moon (ELP 2000-82B) and the first crescent (Yallop 1997) ─────────────────────────────────────────────────────
# ELP 2000-82B (Chapront-Touzé and Chapront 1983, 1988), the Bureau des Longitudes's lunar theory with its constants
# fitted to DE200 and its arguments from ELP 2000-85 ("adequate for historical times"), VizieR VI/79, read 2026-12-12
# at the CfA mirror (ELP1 to ELP36 together: sha256 bbe480d483e27b56b2151497e7283740b1bcbf2aae65bfaf989f2e7c8253adf5).
# Kept: every line whose amplitude is at least 0.5" (0.93 km in distance), 194 of 37,872, in the files' own fields,
# summed as the Bureau's routine ELP82B sums them: the main problem (files 1-3) as (file, (D, l', l, F), (A, B1..B6));
# the Earth's figure, tides, relativity and the solar eccentricity (4-9, 22-36) as (file, (zeta, D, l', l, F), phase,
# amplitude); the planets (10-21) as (file, the 11 multipliers, phase, amplitude).
_ELP_LINES = (
    (1, (0, 0, 0, 2), (-411.60287, 168.48, -18433.81, -121.62, 0.4, -0.18, 0.0)),
    (1, (0, 0, 1, -2), (39.53393, -395.24, 1788.33, 720.91, -2.6, 0.9, 0.0)),
    (1, (0, 0, 1, 0), (22639.55, 0.0, 0.0, 412529.61, 0.0, 0.0, 0.0)),
    (1, (0, 0, 1, 2), (-45.10032, 17.41, -2019.78, -830.2, 0.09, -0.02, 0.0)),
    (1, (0, 0, 2, -2), (-1.37259, -7.58, -62.49, -50.12, -0.07, 0.0, 0.0)),
    (1, (0, 0, 2, 0), (769.02326, -257.51, -47.39, 28008.99, -6.83, -0.56, 0.0)),
    (1, (0, 0, 2, 2), (-3.99767, 2.4, -178.94, -146.18, 0.05, 0.0, 0.0)),
    (1, (0, 0, 3, 0), (36.12364, -28.42, -5.1, 1972.74, -0.93, -0.08, 0.0)),
    (1, (0, 0, 4, 0), (1.93367, -2.65, -0.44, 140.75, -0.1, 0.0, 0.0)),
    (1, (0, 1, -3, 0), (-0.6694, -15.55, 0.38, -36.53, -40.1, -0.02, 0.0)),
    (1, (0, 1, -2, 0), (-9.67938, -235.29, 4.9, -352.52, -579.94, -0.15, 0.0)),
    (1, (0, 1, -1, 0), (-147.32654, -3778.62, 68.68, -2688.53, -8829.17, -0.76, 0.0)),
    (1, (0, 1, 0, 0), (-666.44186, -5206.84, 258.79, -555.98, -39887.79, 1.73, 0.0)),
    (1, (0, 1, 1, 0), (-109.38419, -2193.78, 51.64, -2018.13, -6556.1, 0.54, 0.0)),
    (1, (0, 1, 2, 0), (-7.63041, -156.07, 4.09, -279.89, -457.41, 0.12, 0.0)),
    (1, (0, 1, 3, 0), (-0.54594, -11.18, 0.34, -29.97, -32.73, 0.01, 0.0)),
    (1, (0, 2, -1, 0), (-2.56813, -81.06, 1.44, -46.94, -307.62, 0.0, 0.0)),
    (1, (0, 2, 0, 0), (-7.44804, -12.64, 2.98, -9.32, -891.27, 0.03, 0.0)),
    (1, (0, 2, 1, 0), (-1.16177, -19.75, 0.43, -21.52, -139.13, 0.0, 0.0)),
    (1, (1, -1, 0, 0), (-0.55694, -40.23, 1.7, -0.01, -33.62, -216.55, 1.14)),
    (1, (1, 0, -2, 0), (-1.75296, -48.87, 1.67, -64.28, -0.51, -681.6, 3.59)),
    (1, (1, 0, -1, 0), (-18.58467, -437.66, 18.91, -346.51, -1.0, -7226.22, 38.1)),
    (1, (1, 0, 0, -2), (-0.58332, -5.89, -25.98, -0.12, 0.0, -226.81, 1.2)),
    (1, (1, 0, 0, 0), (-124.98806, -2831.88, 136.18, -86.6, -2.68, -48598.15, 256.21)),
    (1, (1, 0, 1, 0), (-8.45308, -187.78, 10.1, -158.62, 0.77, -3286.75, 17.33)),
    (1, (1, 0, 2, 0), (-0.58399, -12.36, 0.75, -21.52, 0.13, -227.07, 1.2)),
    (1, (1, 1, -1, 0), (1.07773, 9.38, -1.15, 21.49, 64.24, 418.88, -2.21)),
    (1, (1, 1, 0, 0), (17.95512, 6.59, -11.64, 21.84, 1074.24, 6981.34, -36.8)),
    (1, (1, 1, 1, 0), (1.26186, 1.83, -0.9, 24.5, 75.5, 490.64, -2.59)),
    (1, (2, -2, -1, 0), (7.37173, 165.38, -1.06, 134.79, 881.89, -0.04, 0.0)),
    (1, (2, -2, 0, 0), (8.05076, 289.14, -3.14, 21.09, 962.91, -0.06, 0.0)),
    (1, (2, -2, 1, 0), (0.75173, 29.04, -0.43, 15.47, 89.9, 0.0, 0.0)),
    (1, (2, -1, -2, 0), (8.60582, 187.04, -1.14, 313.85, 515.03, 0.02, 0.0)),
    (1, (2, -1, -1, 0), (205.44315, 4157.78, -32.99, 3751.43, 12284.72, -0.13, 0.0)),
    (1, (2, -1, 0, -2), (2.14619, 18.77, 95.81, -0.84, 128.22, 0.05, 0.0)),
    (1, (2, -1, 0, 0), (164.73458, 5378.28, -77.43, 545.71, 9844.15, -0.18, 0.0)),
    (1, (2, -1, 1, 0), (14.53078, 497.46, -9.38, 307.25, 867.99, 0.0, 0.0)),
    (1, (2, -1, 2, 0), (1.17704, 41.72, -0.96, 46.23, 70.28, 0.0, 0.0)),
    (1, (2, 0, -4, 0), (0.94827, 19.71, -0.3, 69.11, 0.06, 0.0, 0.0)),
    (1, (2, 0, -3, 0), (13.194, 279.87, -3.19, 721.29, 0.65, 0.14, 0.0)),
    (1, (2, 0, -2, -2), (-0.56065, -14.54, -24.99, -20.69, -0.01, 0.0, 0.0)),
    (1, (2, 0, -2, 0), (211.65487, 4685.54, -42.06, 7715.64, 7.86, 2.12, -0.01)),
    (1, (2, 0, -2, 2), (-0.53572, -4.5, -24.12, -19.5, 0.04, -0.01, 0.0)),
    (1, (2, 0, -1, 0), (4586.43061, 87132.46, -842.12, 83586.18, -191.17, 20.31, -0.17)),
    (1, (2, 0, -1, 2), (-9.36601, -173.58, -417.66, -173.7, 0.48, -0.06, 0.0)),
    (1, (2, 0, 0, -2), (55.17801, 530.97, 2463.55, -15.35, -6.96, 1.2, 0.0)),
    (1, (2, 0, 0, 0), (2369.91227, 69551.14, -1472.5, 10817.07, -255.36, 22.07, -0.15)),
    (1, (2, 0, 0, 2), (-5.7417, -155.85, -254.0, -59.77, 0.64, -0.1, 0.0)),
    (1, (2, 0, 1, -2), (-6.38325, -72.7, -288.51, -117.47, 1.16, 0.0, 0.0)),
    (1, (2, 0, 1, 0), (191.95575, 5619.27, -153.09, 4250.55, -30.1, 2.78, -0.02)),
    (1, (2, 0, 1, 2), (-0.99023, -27.73, -43.7, -25.33, 0.16, -0.02, 0.0)),
    (1, (2, 0, 2, 0), (14.37964, 417.8, -13.71, 577.47, -3.08, 0.28, 0.0)),
    (1, (2, 0, 3, 0), (1.05949, 30.46, -1.16, 61.74, -0.3, 0.03, 0.0)),
    (1, (2, 1, -2, 0), (2.48897, 257.3, -3.72, 89.71, 150.19, 0.26, 0.0)),
    (1, (2, 1, -1, 0), (-28.3981, 915.46, -16.7, -528.73, -1693.3, -0.38, 0.0)),
    (1, (2, 1, 0, -2), (-1.43724, -23.32, -64.11, -0.16, -86.03, -0.04, 0.0)),
    (1, (2, 1, 0, 0), (-24.3591, -661.0, 29.13, -128.06, -1457.61, -5.21, 0.03)),
    (1, (2, 1, 1, 0), (-2.91464, -100.96, 4.26, -66.13, -174.49, -0.75, 0.0)),
    (1, (2, 2, -1, 0), (-2.52138, -84.66, 0.74, -46.07, -302.13, 0.07, 0.0)),
    (1, (3, 0, -2, 0), (-1.22412, -28.1, 0.42, -44.73, -0.15, -475.97, 2.51)),
    (1, (3, 0, -1, 0), (-3.20968, -121.62, 3.09, -62.39, 1.61, -1248.01, 6.58)),
    (1, (4, -1, -2, 0), (2.73198, 106.73, -1.04, 99.83, 163.2, 0.11, 0.0)),
    (1, (4, -1, -1, 0), (4.37416, 221.0, -3.71, 93.87, 260.99, -0.05, 0.0)),
    (1, (4, -1, 0, 0), (1.87083, 111.8, -2.35, 25.65, 111.49, 0.16, 0.0)),
    (1, (4, 0, -3, 0), (1.18682, 52.89, -0.5, 64.88, 0.22, 0.25, 0.0)),
    (1, (4, 0, -2, 0), (30.77247, 1164.74, -12.42, 1123.35, -4.25, 1.18, 0.0)),
    (1, (4, 0, -1, 0), (38.42974, 1853.28, -37.86, 849.77, -9.84, 0.08, 0.0)),
    (1, (4, 0, 0, 0), (13.89903, 782.37, -19.88, 215.74, -5.22, 1.37, 0.0)),
    (1, (4, 0, 1, 0), (1.97772, 113.34, -3.31, 59.21, -0.94, 0.18, 0.0)),
    (1, (4, 1, -1, 0), (-0.63523, -17.62, 0.74, -14.32, -38.11, -0.21, 0.0)),
    (1, (6, 0, -2, 0), (0.57156, 38.34, -0.75, 22.97, -0.26, 0.02, 0.0)),
    (2, (0, 0, 0, 1), (18461.4, 0.0, 412529.61, 0.0, 0.0, 0.0, 0.0)),
    (2, (0, 0, 0, 3), (-6.29664, 7.68, -422.65, -13.21, 0.02, -0.02, 0.0)),
    (2, (0, 0, 1, -3), (2.79871, -17.13, 188.68, 50.78, -0.11, 0.04, 0.0)),
    (2, (0, 0, 1, -1), (999.70079, -563.82, 22508.54, 18298.82, -0.92, -0.21, 0.0)),
    (2, (0, 0, 1, 1), (1010.1743, -93.16, 22571.83, 18386.36, -0.76, -0.17, 0.0)),
    (2, (0, 0, 1, 3), (-1.01941, 0.95, -68.42, -19.88, 0.0, 0.0, 0.0)),
    (2, (0, 0, 2, -1), (31.75985, -167.64, 723.95, 1159.97, -1.09, 0.22, 0.0)),
    (2, (0, 0, 2, 1), (61.91229, -23.73, 1382.4, 2253.18, -0.62, -0.06, 0.0)),
    (2, (0, 0, 3, -1), (1.58131, -10.25, 36.06, 86.53, -0.08, 0.0, 0.0)),
    (2, (0, 0, 3, 1), (3.98407, -3.3, 88.86, 217.43, -0.11, -0.01, 0.0)),
    (2, (0, 1, -2, -1), (-0.79322, -18.59, -17.32, -28.86, -47.52, -0.01, 0.0)),
    (2, (0, 1, -1, -1), (-6.73173, -159.36, -146.94, -122.89, -403.36, -0.03, 0.0)),
    (2, (0, 1, -1, 1), (-5.6326, -148.81, -123.96, -102.8, -337.62, -0.04, 0.0)),
    (2, (0, 1, 0, -1), (-4.83983, 70.86, -100.97, -8.74, -289.05, 0.02, 0.0)),
    (2, (0, 1, 0, 1), (-6.46036, 28.14, -136.25, -20.21, -386.09, 0.29, 0.0)),
    (2, (0, 1, 1, -1), (-5.07614, -113.16, -112.23, -93.12, -304.28, 0.0, 0.0)),
    (2, (0, 1, 1, 1), (-5.31151, -99.03, -115.96, -99.19, -318.3, 0.06, 0.0)),
    (2, (0, 1, 2, 1), (-0.63884, -12.56, -13.95, -23.51, -38.29, 0.01, 0.0)),
    (2, (1, 0, 0, -1), (-4.80578, -102.5, -103.39, -3.12, -0.09, -1868.59, 9.85)),
    (2, (1, 0, 0, 1), (-5.36844, -119.82, -113.86, -3.16, -0.08, -2087.37, 11.0)),
    (2, (1, 0, 1, -1), (-0.58893, -7.87, -13.1, -10.9, 0.03, -228.99, 1.21)),
    (2, (1, 0, 1, 1), (-0.66741, -14.68, -14.15, -12.47, 0.07, -259.5, 1.37)),
    (2, (1, 1, 0, -1), (0.80426, 0.22, 17.53, 1.11, 48.12, 312.71, -1.65)),
    (2, (1, 1, 0, 1), (0.80263, 0.34, 17.41, 0.85, 48.02, 312.08, -1.65)),
    (2, (2, -2, 0, -1), (1.08587, 23.51, 24.25, 0.47, 129.87, 0.0, 0.0)),
    (2, (2, -1, -2, -1), (0.65025, 13.75, 14.46, 23.7, 38.91, 0.0, 0.0)),
    (2, (2, -1, -1, -1), (7.43488, 154.99, 165.14, 135.9, 444.61, -0.02, 0.0)),
    (2, (2, -1, -1, 1), (8.86853, 174.25, 196.33, 161.68, 530.29, -0.01, 0.0)),
    (2, (2, -1, 0, -1), (29.57794, 553.39, 661.64, 12.43, 1767.42, 0.16, 0.0)),
    (2, (2, -1, 0, 1), (7.95891, 253.11, 175.21, 44.35, 475.6, 0.0, 0.0)),
    (2, (2, -1, 1, -1), (1.76606, 35.98, 38.73, 33.43, 105.5, 0.02, 0.0)),
    (2, (2, -1, 1, 1), (1.13466, 38.36, 24.88, 25.43, 67.78, 0.0, 0.0)),
    (2, (2, 0, -3, -1), (1.51564, 31.76, 33.59, 82.84, 0.07, 0.0, 0.0)),
    (2, (2, 0, -2, -1), (15.56635, 330.35, 344.99, 567.47, 0.23, 0.03, 0.0)),
    (2, (2, 0, -2, 1), (-1.62443, -20.88, -36.38, -59.2, 0.18, -0.02, 0.0)),
    (2, (2, 0, -1, -1), (166.57528, 3219.29, 3695.9, 3042.8, -5.99, 0.39, 0.0)),
    (2, (2, 0, -1, 1), (199.48515, 3726.28, 4413.25, 3627.39, -8.68, 0.73, 0.0)),
    (2, (2, 0, 0, -3), (2.18637, 23.85, 146.45, -2.38, -0.27, 0.03, 0.0)),
    (2, (2, 0, 0, -1), (623.65783, 9963.62, 13978.19, 245.16, -70.26, 5.0, -0.03)),
    (2, (2, 0, 0, 1), (117.26161, 3313.25, 2575.66, 874.52, -12.65, 1.79, -0.01)),
    (2, (2, 0, 1, -1), (33.35743, 512.77, 735.76, 630.31, -5.21, 0.43, 0.0)),
    (2, (2, 0, 1, 1), (15.12165, 433.44, 331.25, 359.2, -2.4, 0.31, 0.0)),
    (2, (2, 0, 2, -1), (2.14618, 33.22, 46.62, 80.12, -0.45, 0.04, 0.0)),
    (2, (2, 0, 2, 1), (1.51976, 43.48, 33.21, 62.71, -0.33, 0.04, 0.0)),
    (2, (2, 1, -1, -1), (-0.79105, 41.53, -18.4, -14.91, -47.09, -0.01, 0.0)),
    (2, (2, 1, -1, 1), (-1.31788, 39.71, -29.98, -24.58, -78.59, 0.0, 0.0)),
    (2, (2, 1, 0, -1), (-12.0947, -205.76, -271.06, -3.14, -723.84, -0.31, 0.0)),
    (2, (2, 1, 0, 1), (-1.26433, -30.65, -27.38, -10.59, -75.65, -0.41, 0.0)),
    (2, (2, 1, 1, -1), (-0.82275, -17.02, -18.2, -15.41, -49.25, -0.04, 0.0)),
    (2, (4, -1, -1, -1), (0.5958, 21.19, 13.27, 11.16, 35.53, 0.02, 0.0)),
    (2, (4, 0, -2, -1), (0.63371, 23.67, 13.99, 23.16, -0.03, 0.08, 0.0)),
    (2, (4, 0, -2, 1), (2.41389, 90.53, 52.84, 87.95, -0.35, 0.07, 0.0)),
    (2, (4, 0, -1, -1), (6.57962, 223.57, 146.75, 123.07, -1.94, 0.26, 0.0)),
    (2, (4, 0, -1, 1), (2.9985, 142.57, 65.02, 71.12, -0.78, 0.06, 0.0)),
    (2, (4, 0, 0, -1), (3.67449, 157.55, 81.63, 29.57, -1.61, 0.06, 0.0)),
    (2, (4, 0, 0, 1), (1.19188, 65.39, 25.66, 23.11, -0.45, 0.08, 0.0)),
    (3, (0, 0, 0, 0), (385000.52719, -7992.63, -11.06, 21578.08, -4.53, 11.39, -0.06)),
    (3, (0, 0, 0, 2), (-3.14837, -204.48, -138.94, 159.64, -0.39, 0.12, 0.0)),
    (3, (0, 0, 1, -2), (79.66183, -359.45, 3583.79, 1454.02, -2.37, 0.85, 0.0)),
    (3, (0, 0, 1, 0), (-20905.32206, 6888.23, -35.83, -380331.74, 22.31, 1.77, 0.0)),
    (3, (0, 0, 2, -2), (-4.42124, 18.29, -198.91, -161.9, 0.14, -0.04, 0.0)),
    (3, (0, 0, 2, 0), (-569.92332, 374.44, -1.99, -20737.33, 5.79, 0.44, 0.0)),
    (3, (0, 0, 3, 0), (-23.21032, 26.49, -0.14, -1266.64, 0.63, 0.05, 0.0)),
    (3, (0, 0, 4, 0), (-1.11693, 1.98, 0.0, -81.26, 0.06, 0.0, 0.0)),
    (3, (0, 1, -2, 0), (-7.00293, -161.63, 3.29, -254.78, -419.55, -0.12, 0.0)),
    (3, (0, 1, -1, 0), (-129.62476, -3122.77, 61.8, -2362.46, -7767.84, -0.74, 0.0)),
    (3, (0, 1, 0, 0), (48.8901, 1082.4, -25.99, 156.78, 2926.5, -3.76, 0.02)),
    (3, (0, 1, 1, 0), (104.75896, 2165.07, -47.62, 1929.1, 6279.07, -0.6, 0.0)),
    (3, (0, 1, 2, 0), (5.75105, 119.47, -2.62, 210.76, 344.76, -0.09, 0.0)),
    (3, (0, 2, -1, 0), (-2.11728, -59.78, 1.22, -38.7, -253.61, 0.0, 0.0)),
    (3, (0, 2, 0, 0), (1.06575, 16.47, -0.6, 3.28, 127.54, 0.0, 0.0)),
    (3, (0, 2, 1, 0), (1.16562, 22.2, -0.39, 21.49, 139.6, 0.0, 0.0)),
    (3, (1, 0, -2, 0), (-1.73852, -48.13, 1.59, -63.71, -0.5, -675.99, 3.56)),
    (3, (1, 0, -1, 0), (-8.37909, -219.27, 9.53, -156.07, -0.84, -3257.99, 17.18)),
    (3, (1, 0, 0, 0), (108.74265, 2351.06, -120.48, 69.82, 2.01, 42281.56, -222.9)),
    (3, (1, 0, 1, 0), (6.32199, 138.54, -6.74, 118.1, -0.56, 2458.13, -12.96)),
    (3, (1, 1, 0, 0), (-16.67533, -4.78, 10.81, -19.36, -997.67, -6483.73, 34.18)),
    (3, (1, 1, 1, 0), (-0.93335, -1.07, 0.64, -18.08, -55.84, -362.91, 1.91)),
    (3, (2, -2, -1, 0), (-4.95049, -84.9, 0.91, -90.35, -592.24, 0.03, 0.0)),
    (3, (2, -2, 0, 0), (-9.88519, -346.35, 1.99, -14.48, -1182.31, 0.07, 0.0)),
    (3, (2, -1, -2, 0), (10.05654, 188.87, -1.29, 366.36, 601.57, -0.03, 0.0)),
    (3, (2, -1, -1, 0), (-152.14314, -2564.2, 30.4, -2771.74, -9097.84, 0.06, 0.0)),
    (3, (2, -1, 0, 0), (-204.59357, -6583.8, 38.79, -377.95, -12225.82, 0.27, 0.0)),
    (3, (2, -1, 1, 0), (-12.83185, -434.14, 2.98, -260.02, -766.51, 0.02, 0.0)),
    (3, (2, 0, -3, 0), (14.40262, 282.85, -2.35, 786.99, 0.58, 0.14, 0.0)),
    (3, (2, 0, -2, 0), (246.15768, 4806.36, -51.78, 8962.91, -0.43, 1.11, 0.0)),
    (3, (2, 0, -1, -2), (8.7517, 133.45, 390.01, 155.98, -0.28, 0.2, 0.0)),
    (3, (2, 0, -1, 0), (-3699.10468, -63127.05, 818.0, -67236.74, 147.86, -15.95, 0.14)),
    (3, (2, 0, 0, -2), (10.32129, 282.08, 460.16, -60.76, -1.29, 0.06, 0.0)),
    (3, (2, 0, 0, 0), (-2955.96651, -86674.51, 507.99, -7597.69, 323.54, -19.09, 0.14)),
    (3, (2, 0, 1, -2), (4.13118, 20.86, 186.87, 75.09, -0.76, 0.0, 0.0)),
    (3, (2, 0, 1, 0), (-170.73274, -4963.3, 29.72, -3579.16, 26.82, -1.82, 0.0)),
    (3, (2, 0, 2, 0), (-10.44472, -300.48, 1.81, -410.75, 2.24, -0.17, 0.0)),
    (3, (2, 1, -1, 0), (24.20935, -837.26, 13.3, 449.34, 1443.45, 0.26, 0.0)),
    (3, (2, 1, 0, 0), (30.82498, 873.36, -8.4, 94.4, 1844.57, 3.86, -0.02)),
    (3, (2, 1, 1, 0), (2.6165, 90.88, -1.01, 56.02, 156.64, 0.49, 0.0)),
    (3, (2, 2, -1, 0), (2.3538, 79.52, -0.72, 42.86, 282.05, -0.06, 0.0)),
    (3, (3, 0, -1, 0), (3.25823, 117.77, -2.27, 61.91, -1.34, 1266.88, -6.68)),
    (3, (3, 0, 0, 0), (-1.41893, -19.43, -0.69, 10.76, -0.63, -551.71, 2.91)),
    (3, (4, -1, -2, 0), (-1.8971, -73.13, 0.79, -69.17, -113.34, -0.12, 0.0)),
    (3, (4, -1, -1, 0), (-3.95812, -199.78, 1.54, -80.75, -236.16, 0.15, 0.0)),
    (3, (4, -1, 0, 0), (-1.57145, -94.02, 0.59, -18.48, -93.65, -0.26, 0.0)),
    (3, (4, 0, -2, 0), (-21.63627, -808.81, 9.47, -788.01, 2.77, -1.21, 0.0)),
    (3, (4, 0, -1, 0), (-34.78245, -1678.73, 13.5, -725.23, 8.97, 0.88, 0.0)),
    (3, (4, 0, 0, 0), (-11.64993, -657.42, 4.13, -155.6, 4.42, -2.17, 0.0)),
    (3, (4, 0, 1, 0), (-1.42255, -81.3, 0.5, -40.47, 0.68, -0.21, 0.0)),
    (4, (1, 0, 0, 0, -1), 0.00094, 7.06304),
    (5, (1, 0, 0, 0, 0), 180.00071, 8.04508),
    (10, (0, 0, 1, 0, -1, 0, 0, 0, 0, 0, 0), 1.2289, 0.6388),
    (10, (0, 0, 2, 0, -2, 0, 0, 0, 2, -1, 0), 180.11977, 1.14307),
    (10, (0, 0, 4, -8, 3, 0, 0, 0, 0, 0, 0), 285.98707, 0.90114),
    (10, (0, 1, -1, 0, 0, 0, 0, 0, 0, 0, 0), 180.00988, 0.82155),
    (10, (0, 3, -3, 0, 0, 0, 0, 0, 2, -1, 0), 179.98144, 0.64371),
    (10, (0, 10, -3, 0, 0, 0, 0, 0, 0, -1, 0), 333.30551, 0.56341),
    (10, (0, 18, -16, 0, 0, 0, 0, 0, 0, -2, 0), 26.54324, 0.78811),
    (10, (0, 18, -16, 0, 0, 0, 0, 0, 0, -1, 0), 26.54261, 14.24883),
    (10, (0, 18, -16, 0, 0, 0, 0, 0, 0, 0, 0), 26.5456, 0.7393),
    (11, (0, 18, -16, 0, 0, 0, 0, 0, 0, -1, -1), 26.54272, 0.63014),
    (11, (0, 18, -16, 0, 0, 0, 0, 0, 0, -1, 1), 26.54287, 0.63037),
    (12, (0, 0, 2, 0, -2, 0, 0, 0, 2, -1, 0), 90.11969, 1.0587),
    (17, (0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0), 275.13226, 1.37497),
    (19, (0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0), 0.0, 1.6768),
    (19, (0, 0, 0, 0, 0, 0, 0, 2, -1, -1, 0), 180.0, 0.51642),
)
_ELP_DEG, _ELP_RAD = math.pi / 180.0, 648000.0 / math.pi


def _elp_dms(d: float, m: float, s: float) -> float:
    return (d + m / 60.0 + s / 3600.0) * _ELP_DEG


# The routine's constants (elp82b.f): the Moon's mean longitude, perigee and node (W1, W2, W3), the Earth-Moon
# barycentre's mean longitude and perihelion, as polynomials in centuries from J2000; the planets' mean longitudes;
# the fit to DE200/LE200; Laskar's precession to the J2000 ecliptic.
_ELP_W = ((_elp_dms(218, 18, 59.95571), 1732559343.73604 / _ELP_RAD, -5.8883 / _ELP_RAD, 0.6604e-2 / _ELP_RAD,
           -0.3169e-4 / _ELP_RAD),
          (_elp_dms(83, 21, 11.67475), 14643420.2632 / _ELP_RAD, -38.2776 / _ELP_RAD, -0.45047e-1 / _ELP_RAD,
           0.21301e-3 / _ELP_RAD),
          (_elp_dms(125, 2, 40.39816), -6967919.3622 / _ELP_RAD, 6.3622 / _ELP_RAD, 0.7625e-2 / _ELP_RAD,
           -0.3586e-4 / _ELP_RAD))
_ELP_EART = (_elp_dms(100, 27, 59.22059), 129597742.2758 / _ELP_RAD, -0.0202 / _ELP_RAD, 0.9e-5 / _ELP_RAD,
             0.15e-6 / _ELP_RAD)
_ELP_PERI = (_elp_dms(102, 56, 14.42753), 1161.2283 / _ELP_RAD, 0.5327 / _ELP_RAD, -0.138e-3 / _ELP_RAD, 0.0)
_ELP_PLANETS = ((_elp_dms(252, 15, 3.25986), 538101628.68898 / _ELP_RAD),
                (_elp_dms(181, 58, 47.28305), 210664136.43355 / _ELP_RAD),
                (_ELP_EART[0], _ELP_EART[1]),
                (_elp_dms(355, 25, 59.78866), 68905077.59284 / _ELP_RAD),
                (_elp_dms(34, 21, 5.34212), 10925660.42861 / _ELP_RAD),
                (_elp_dms(50, 4, 38.89694), 4399609.65932 / _ELP_RAD),
                (_elp_dms(314, 3, 18.01841), 1542481.19393 / _ELP_RAD),
                (_elp_dms(304, 20, 55.19575), 786550.32074 / _ELP_RAD))
_ELP_ATH, _ELP_A0 = 384747.9806743165, 384747.9806448954
_ELP_AM, _ELP_ALFA = 0.074801329518, 0.002571881335
_ELP_DTASM = 2.0 * _ELP_ALFA / (3.0 * _ELP_AM)
_ELP_DELNU = 0.55604 / _ELP_RAD / _ELP_W[0][1]
_ELP_DELE, _ELP_DELG = 0.01789 / _ELP_RAD, -0.08066 / _ELP_RAD
_ELP_DELNP, _ELP_DELEP = -0.06424 / _ELP_RAD / _ELP_W[0][1], -0.12879 / _ELP_RAD
_ELP_DEL = (tuple(_ELP_W[0][k] - _ELP_EART[k] + (math.pi if k == 0 else 0.0) for k in range(5)),   # D
            tuple(_ELP_EART[k] - _ELP_PERI[k] for k in range(5)),                                  # l'
            tuple(_ELP_W[0][k] - _ELP_W[1][k] for k in range(5)),                                  # l
            tuple(_ELP_W[0][k] - _ELP_W[2][k] for k in range(5)))                                  # F
_ELP_ZETA = (_ELP_W[0][0], _ELP_W[0][1] + 5029.0966 / _ELP_RAD)
_ELP_P = (0.10180391e-4, 0.47020439e-6, -0.5417367e-9, -0.2507948e-11, 0.463486e-14)
_ELP_Q = (-0.113469002e-3, 0.12372674e-6, 0.1265417e-8, -0.1371808e-11, -0.320334e-14)
# Read against JPL Horizons (DE441) at 400 instants from -1999 to 3000 (tests/fixtures/horizons_moon.csv, set "fit"):
# DE441 minus ELP in J2000 longitude is a + bT + cT² arcseconds, the difference of the two theories' tidal
# accelerations; it is added. What is left, with 73 more instants kept apart, is the reach below (MEASURED.md).
_ELP_SECULAR_ARCSEC = (4.30, -1.372, -1.0800)
_MOON_ERROR_ARCSEC = (60.0, 0.25)          # the reach, a + b T² arcseconds, before the margin
_EARTH_RADIUS_KM = 6378.14


def _elp_terms() -> Tuple[Tuple[int, float, int, Tuple[float, ...]], ...]:
    """Each kept line as ELP82B forms it: (coordinate, amplitude, power of T it is multiplied by, the coefficients of
    its argument in T^0 to T^4, radians). Coordinates: 0 longitude and 1 latitude (arcseconds), 2 distance (km)."""
    out = []
    for line in _ELP_LINES:
        f = line[0]
        iv = (f - 1) % 3
        if f <= 3:
            ilu, c = line[1], line[2]
            a = c[0] - 2.0 * c[0] * _ELP_DELNU / 3.0 if f == 3 else c[0]
            tgv = c[1] + _ELP_DTASM * c[5]
            x = a + tgv * (_ELP_DELNP - _ELP_AM * _ELP_DELNU) + c[2] * _ELP_DELG + c[3] * _ELP_DELE + c[4] * _ELP_DELEP
            ys = [sum(ilu[i] * _ELP_DEL[i][k] for i in range(4)) for k in range(5)]
            if iv == 2:
                ys[0] += math.pi / 2.0
            power = 0
        else:
            ints, phase, x = line[1], line[2], line[3]
            power = 1 if f in (7, 8, 9, 13, 14, 15, 19, 20, 21, 25, 26, 27) else 2 if f >= 34 else 0
            ys = [phase * _ELP_DEG, 0.0, 0.0, 0.0, 0.0]
            for k in range(2):
                if f <= 9 or f >= 22:
                    ys[k] += ints[0] * _ELP_ZETA[k] + sum(ints[i + 1] * _ELP_DEL[i][k] for i in range(4))
                elif f < 16:
                    ys[k] += (ints[8] * _ELP_DEL[0][k] + ints[9] * _ELP_DEL[2][k] + ints[10] * _ELP_DEL[3][k]
                              + sum(ints[i] * _ELP_PLANETS[i][k] for i in range(8)))
                else:
                    ys[k] += (sum(ints[i + 7] * _ELP_DEL[i][k] for i in range(4))
                              + sum(ints[i] * _ELP_PLANETS[i][k] for i in range(7)))
        out.append((iv, x, power, tuple(ys)))
    return tuple(out)


_ELP_TERMS = _elp_terms()


def _elp_sums(T: float) -> Tuple[float, float, float]:
    """ELP82B's three series at T centuries from J2000 (TDB): longitude and latitude in arcseconds, distance in km."""
    tk = (1.0, T, T * T, T ** 3, T ** 4)
    r = [0.0, 0.0, 0.0]
    for iv, x, power, ys in _ELP_TERMS:
        y = ys[0] + ys[1] * T + ys[2] * tk[2] + ys[3] * tk[3] + ys[4] * tk[4]
        r[iv] += x * tk[power] * math.sin(math.fmod(y, 2.0 * math.pi))
    return r[0], r[1], r[2]


def _moon_place(jde: float) -> Tuple[Tuple[float, float, float], float, float]:
    """The Moon from Earth's centre at jde (TT): a unit vector in the J2000 equatorial frame, its distance in km, and
    how far from it, in degrees, the true place may be (the measured reach, half again)."""
    T = (jde - 2451545.0) / 36525.0
    s_lon, s_lat, s_dist = _elp_sums(T)
    lon = s_lon / _ELP_RAD + sum(_ELP_W[0][k] * T ** k for k in range(5))
    lat, dist = s_lat / _ELP_RAD, s_dist * _ELP_A0 / _ELP_ATH
    x1 = math.cos(lat) * math.cos(lon)
    x2 = math.cos(lat) * math.sin(lon)
    x3 = math.sin(lat)
    pw = sum(_ELP_P[k] * T ** (k + 1) for k in range(5))
    qw = sum(_ELP_Q[k] * T ** (k + 1) for k in range(5))
    ra = 2.0 * math.sqrt(1.0 - pw * pw - qw * qw)
    pw2, qw2, pwqw = 1.0 - 2.0 * pw * pw, 1.0 - 2.0 * qw * qw, 2.0 * pw * qw
    pw, qw = pw * ra, qw * ra
    ex = (pw2 * x1 + pwqw * x2 + pw * x3, pwqw * x1 + qw2 * x2 - qw * x3, -pw * x1 + qw * x2 + (pw2 + qw2 - 1.0) * x3)
    a, b, c = _ELP_SECULAR_ARCSEC
    turn = (a + b * T + c * T * T) * _ARCSEC                  # DE441's longitude, about the J2000 ecliptic's pole
    ex = (ex[0] * math.cos(turn) - ex[1] * math.sin(turn), ex[0] * math.sin(turn) + ex[1] * math.cos(turn), ex[2])
    ce, se = math.cos(_JPL_OBLIQUITY), math.sin(_JPL_OBLIQUITY)
    q = (ex[0], ce * ex[1] - se * ex[2], se * ex[1] + ce * ex[2])
    n = math.sqrt(sum(v * v for v in q))
    reach = (_MOON_ERROR_ARCSEC[0] + _MOON_ERROR_ARCSEC[1] * T * T) / 3600.0 * _ERROR_MARGIN
    return (q[0] / n, q[1] / n, q[2] / n), dist, reach


def _precess_to_date(v: Tuple[float, float, float], jde: float) -> Tuple[float, float, float]:
    """A J2000 equatorial unit vector carried to the mean equator and equinox of date (IAU 2006 angles; Capitaine,
    Wallace and Chapront 2003). Nutation, under 20", is left in the reach."""
    T = (jde - 2451545.0) / 36525.0
    zeta = (2.650545 + 2306.083227 * T + 0.2988499 * T ** 2 + 0.01801828 * T ** 3 - 0.000005971 * T ** 4) * _ARCSEC
    z = (-2.650545 + 2306.077181 * T + 1.0927348 * T ** 2 + 0.01826837 * T ** 3 - 0.000028596 * T ** 4) * _ARCSEC
    th = (2004.191903 * T - 0.4294934 * T ** 2 - 0.04182264 * T ** 3 - 0.000007089 * T ** 4) * _ARCSEC
    cz, sz, cZ, sZ, ct, st = math.cos(zeta), math.sin(zeta), math.cos(z), math.sin(z), math.cos(th), math.sin(th)
    m = ((cZ * ct * cz - sZ * sz, -cZ * ct * sz - sZ * cz, -cZ * st),
         (sZ * ct * cz + cZ * sz, -sZ * ct * sz + cZ * cz, -sZ * st),
         (st * cz, -st * sz, ct))
    return (sum(m[0][j] * v[j] for j in range(3)), sum(m[1][j] * v[j] for j in range(3)),
            sum(m[2][j] * v[j] for j in range(3)))


def _gmst_deg(jd_ut: float) -> float:
    """Greenwich mean sidereal time at jd_ut (UT), degrees (IAU 1982, Meeus 12.4)."""
    T = (jd_ut - 2451545.0) / 36525.0
    return 280.46061837 + 360.98564736629 * (jd_ut - 2451545.0) + 0.000387933 * T * T - T ** 3 / 38710000.0


def _topocentric(u: Tuple[float, float, float], dist_km: float, jd_ut: float, lat: float,
                 lon: float) -> Tuple[float, float, float]:
    """A body at dist_km in the direction u (equator of date), seen from a place at sea level on Earth's ellipsoid
    (Meeus ch. 11: b/a = 0.99664719) instead of from Earth's centre: a unit vector of date."""
    phi = math.radians(lat)
    red = math.atan(0.99664719 * math.tan(phi))
    rho_sin, rho_cos = 0.99664719 * math.sin(red), math.cos(red)
    theta = math.radians(_gmst_deg(jd_ut) + lon)
    here = (rho_cos * math.cos(theta), rho_cos * math.sin(theta), rho_sin)
    x = [u[i] * dist_km - here[i] * _EARTH_RADIUS_KM for i in range(3)]
    n = math.sqrt(sum(c * c for c in x))
    return x[0] / n, x[1] / n, x[2] / n


def _altitude_azimuth(v: Tuple[float, float, float], jd_ut: float, lat: float, lon: float) -> Tuple[float, float]:
    """Geocentric altitude and azimuth (degrees; azimuth from the south, west positive) of a unit vector of date, by
    the mean sidereal time (IAU 1982, Meeus 12.4), no refraction."""
    gmst = _gmst_deg(jd_ut)
    ra, dec = math.atan2(v[1], v[0]), math.asin(max(-1.0, min(1.0, v[2])))
    h_angle = math.radians(gmst + lon) - ra
    phi = math.radians(lat)
    alt = math.asin(max(-1.0, min(1.0, math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(h_angle))))
    az = math.atan2(math.sin(h_angle), math.cos(h_angle) * math.sin(phi) - math.tan(dec) * math.cos(phi))
    return math.degrees(alt), math.degrees(az)


_SUNSET_ALTITUDE = -0.8333        # the Sun's centre when its upper limb meets the horizon, with 34' of refraction
_CRESCENT_SEEN_Q = 0.6            # above it, every one of Yallop's 271 evening attempts saw the crescent (MEASURED.md)
_CRESCENT_UNSEEN_Q = -0.293       # Yallop's F, below the Danjon limit; no one of the 271 saw it by eye below -0.223
_CRESCENT_DT_ERROR_DAYS = 5.0 / 1440.0    # 1600 to 2100: ΔT known from the telescope's timings, or near enough ahead
_CRESCENT_BEST_TIME_Q = 0.05      # per degree of error: what moving the best time with moonset may add (MEASURED.md)
_CRESCENT_STEPS = (-1.0, -0.5, 0.0, 0.5, 1.0)   # ΔT read at its ends, its middle and between


def _crescent_sky(jd_ut: float, lat: float, lon: float, dt: float) -> Dict[str, Any]:
    jde = jd_ut + dt
    sun, sun_reach = _sky_place("sun", jde)
    moon, dist, moon_reach = _moon_place(jde)
    hs, azs = _altitude_azimuth(_precess_to_date(sun, jde), jd_ut, lat, lon)
    hm, azm = _altitude_azimuth(_precess_to_date(moon, jde), jd_ut, lat, lon)
    return {"sun": sun, "moon": moon, "hs": hs, "hm": hm, "azs": azs, "azm": azm,
            "parallax": math.asin(_EARTH_RADIUS_KM / dist), "reach": sun_reach + moon_reach}


def _going_down(f: Any, t0: float, t1: float) -> Optional[float]:
    """The first moment in [t0, t1] at which f passes from above 0 to 0 or below: half-hour steps, then halving."""
    a, fa = t0, f(t0)
    while a < t1:
        b = min(a + 1.0 / 48.0, t1)
        fb = f(b)
        if fa > 0.0 >= fb:
            for _ in range(16):                       # to within 0.03 s
                mid = (a + b) / 2.0
                if f(mid) > 0.0:
                    a = mid
                else:
                    b = mid
            return (a + b) / 2.0
        a, fa = b, fb
    return None


def _east_of_sun_deg(sun: Tuple[float, float, float], moon: Tuple[float, float, float]) -> float:
    """How far east of the Sun the Moon stands in longitude on the J2000 ecliptic, 0 to 360 degrees."""
    ce, se = math.cos(_JPL_OBLIQUITY), math.sin(_JPL_OBLIQUITY)
    lam = [math.atan2(v[1] * ce + v[2] * se, v[0]) for v in (sun, moon)]
    return math.degrees(lam[1] - lam[0]) % 360.0


def _crescent_q(noon_ut: float, lat: float, lon: float, dt: float) -> Dict[str, Any]:
    """Yallop's q for the evening after noon_ut (UT): sunset, moonset, the best time (5 sunset + 4 moonset) / 9, and
    there q = (ARCV - (11.8371 - 6.3226 W' + 0.7319 W'^2 - 0.1018 W'^3)) / 10. q is None when the Moon is below the
    horizon at sunset; "outside" says why the method does not reach the evening (no sunset, no moonset, no crescent)."""
    sunset = _going_down(lambda t: _crescent_sky(t, lat, lon, dt)["hs"] - _SUNSET_ALTITUDE, noon_ut, noon_ut + 0.6)
    if sunset is None:
        return {"outside": "there is no sunset (the Sun stays up, or stays down)"}

    def moon_up(t: float) -> float:
        s = _crescent_sky(t, lat, lon, dt)
        return s["hm"] - (0.7275 * math.degrees(s["parallax"]) - 0.5667)

    out: Dict[str, Any] = {"sunset_ut": sunset}
    if moon_up(sunset) <= 0.0:                     # down at sunset: no evening crescent, whatever its age
        before = _going_down(moon_up, sunset - 0.5, sunset)
        out.update(q=None, lag_minutes=None if before is None else (before - sunset) * 1440.0)
        return out
    at_sunset = _crescent_sky(sunset, lat, lon, dt)
    east = _east_of_sun_deg(at_sunset["sun"], at_sunset["moon"])
    if east > 90.0:
        out["outside"] = ("the Moon was waning, west of the Sun, not a new crescent" if east > 180.0
                          else "the Moon was past its first quarter, not a crescent")
        return out
    moonset = _going_down(moon_up, sunset, sunset + 0.5)
    if moonset is None:
        out["outside"] = "the Moon does not set that night"
        return out
    out["moonset_ut"] = moonset
    best = (5.0 * sunset + 4.0 * moonset) / 9.0
    s = _crescent_sky(best, lat, lon, dt)
    arcl = _angle_deg(s["sun"], s["moon"])
    arcv = s["hm"] - s["hs"]
    sd = 0.27245 * math.degrees(s["parallax"]) * 60.0
    sd_topo = sd * (1.0 + math.sin(math.radians(s["hm"])) * math.sin(s["parallax"]))
    width = sd_topo * (1.0 - math.cos(math.radians(arcl)))
    q = (arcv - (11.8371 - 6.3226 * width + 0.7319 * width ** 2 - 0.1018 * width ** 3)) / 10.0
    # how far q may move for each degree either body may be off: 0.1 by ARCV, by the width as ARCL moves, and by the
    # best time moving with moonset
    by_width = abs(6.3226 - 1.4638 * width + 0.3054 * width ** 2) / 10.0 * sd_topo * math.sin(math.radians(arcl))
    q_per_deg = 0.1 + by_width * math.pi / 180.0 + _CRESCENT_BEST_TIME_Q
    out.update(best_ut=best, arcl_deg=arcl, arcv_deg=arcv, daz_deg=s["azs"] - s["azm"], width_arcmin=width, q=q,
               lag_minutes=(moonset - sunset) * 1440.0, reach_q=s["reach"] * q_per_deg)
    return out


def _yallop_zone(q: float) -> str:
    for zone, low in (("A", 0.216), ("B", -0.014), ("C", -0.160), ("D", -0.232), ("E", -0.293)):
        if q > low:
            return zone
    return "F"


def verify_crescent(spec: Dict[str, Any]) -> VerifierResult:
    """Whether the new crescent could be seen by the naked eye, in a clear sky, on the evening of a date at a place.
    Yallop's q (NAO Technical Note 69) at the best time, from ELP 2000-82B and the Sun's elements, worked out across
    ΔT's error; the crescent is held seen above q 0.6 and unseen below -0.293 (Yallop's F, the Danjon limit), the
    bounds Yallop's 271 evening records keep with room; between them no verdict is given."""
    name = "ephemeris.crescent"
    iso, claim = spec.get("iso_date"), spec.get("claimed_crescent_visible")
    if not iso or claim is None or spec.get("lat") is None or spec.get("lon") is None:
        return na(name)
    if not isinstance(claim, bool):
        return error(name, f"claimed_crescent_visible is true or false, not {claim!r}")
    try:
        lat, lon = spec.get("lat"), spec.get("lon")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (lat, lon)):
            raise ValueError("lat and lon are numbers of degrees (north and east positive)")
        lat, lon = float(lat), float(lon)
        if not (math.isfinite(lat) and math.isfinite(lon)) or abs(lat) > 90 or abs(lon) > 180:
            raise ValueError(f"lat must be within ±90 and lon within ±180 (got {lat:g}, {lon:g})")
        y, m, d = _read_date(iso, bc=True, calendar=spec.get("calendar"))
    except ValueError as e:
        return error(name, str(e))
    if not _SKY_FIRST_YEAR <= y <= _SKY_LAST_YEAR:
        return error(name, f"{iso} is outside {_SKY_FIRST_YEAR} to {_SKY_LAST_YEAR}, the years this check was "
                           f"measured on against JPL Horizons")
    noon = _julian_day(y, m, d + 0.5, spec.get("calendar")) - lon / 360.0      # the place's mean noon, in UT
    dt0 = _delta_t_days(noon)
    spread = _CRESCENT_DT_ERROR_DAYS if 1600 <= y <= 2100 else _TIME_ERROR_DAYS
    readings = []
    for step in _CRESCENT_STEPS:
        r = _crescent_q(noon, lat, lon, dt0 + step * spread)
        if r.get("outside"):
            data = {"iso_date": iso, "lat": lat, "lon": lon, "delta_t_step": step}
            return outside_range(name, f"{r['outside']} at latitude {lat:g}, longitude {lon:g} on the evening of "
                                       f"{iso}", data, formula="Yallop's q at the best time after sunset")
        readings.append(r)
    mid = readings[len(readings) // 2]
    qs = [r["q"] for r in readings if r["q"] is not None]
    reach_q = max(r.get("reach_q") or 0.0 for r in readings)
    # how far q may move between two readings of ΔT, so that a turn between them is not missed
    reach_q += max((abs(a["q"] - b["q"]) for a, b in zip(readings, readings[1:])
                    if a["q"] is not None and b["q"] is not None), default=0.0)
    lowest = min(qs) - reach_q if len(qs) == len(readings) else None   # None: on some reading the Moon was down
    highest = max(qs) + reach_q if qs else None
    data: Dict[str, Any] = {
        "iso_date": iso, "calendar": _calendar(y, m, d, spec.get("calendar")), "year": _year_words(y),
        "lat": lat, "lon": lon, "claimed_crescent_visible": claim,
        "sunset_ut": _jd_to_iso_minute(mid["sunset_ut"]),
        "q": mid.get("q"), "q_least": lowest, "q_most": highest,
        "zone": None if mid.get("q") is None else _yallop_zone(mid["q"]),
        "lag_minutes": mid.get("lag_minutes"),
        "delta_t_error_minutes": spread * 1440.0,
        "method": ("Yallop's q (NAO Technical Note 69, 1997) at the best time (5 sunset + 4 moonset)/9; the Moon by "
                   "ELP 2000-82B (194 terms, its tidal term fitted to DE441), the Sun by JPL's approximate elements; "
                   "held seen above q 0.6 and unseen below q -0.293 (MEASURED.md)"),
        "not_checked": "the weather, the horizon's haze or hills, and the eye of whoever looked",
    }
    for key in ("arcl_deg", "arcv_deg", "width_arcmin"):
        if mid.get(key) is not None:
            data[key] = mid[key]
    seen = lowest is not None and lowest > _CRESCENT_SEEN_Q
    unseen = highest is None or highest < _CRESCENT_UNSEEN_Q
    at = f"at latitude {lat:g}, longitude {lon:g} on the evening of {iso} ({_year_words(y)}, {data['calendar']} calendar)"
    if highest is None:
        why = "the Moon was below the horizon at sunset"
    elif lowest is None:
        why = (f"across ΔT's error the Moon was below the horizon at sunset on some readings, and q was at most "
               f"{highest:+.3f}")
    else:
        middle = "the Moon was down at sunset" if mid.get("q") is None else f"q is {mid['q']:+.3f}"
        why = f"{middle}, from {lowest:+.3f} to {highest:+.3f} across ΔT's error and the bodies' reach"
    if (claim and seen) or (not claim and unseen):
        return confirm(name, f"{at}: {why}, so the crescent {'could' if claim else 'could not'} be seen by the "
                             f"naked eye, as claimed (the weather is not checked)", data)
    if (claim and unseen) or (not claim and seen):
        data["counterexample"] = {"what": "q", "claimed": "seen" if claim else "not seen",
                                  "recomputed": [lowest, highest]}
        return mismatch(name, f"{at}: {why}, so the crescent {'could not' if claim else 'could'} be seen by the "
                              f"naked eye in a clear sky", data)
    return na(name, f"{at}: {why}; between q -0.293 and 0.6 a crescent may or may not be seen, too near to decide", data)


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
    return f"{'-' if year < 0 else ''}{abs(year):04d}-{month:02d}-{day:02d}"    # astronomical: -0762 is 763 BC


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
    # by the day count, so both dates read in their own calendar (a Julian 1500-02-29 included)
    diff_days = _exact_integer(abs(_julian_day(ay, am, ad + 0.5) - _julian_day(cy, cm, cd + 0.5)))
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
    try:                                   # a date that is not one is an ERROR, never "polar night or day"
        _read_date(iso)
    except ValueError as e:
        return error(name, f"could not parse iso_date: {iso!r} ({e})")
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
    (lambda ev: (ev.get("iso_date") and ev.get("claimed_eclipse")), verify_eclipse),
    (lambda ev: (ev.get("iso_date") and ev.get("bodies") is not None
                 and (ev.get("claimed_within_deg") is not None or ev.get("claimed_separation_deg") is not None)),
     verify_separation),
    (lambda ev: (ev.get("iso_date") and ev.get("claimed_crescent_visible") is not None
                 and ev.get("lat") is not None and ev.get("lon") is not None), verify_crescent),
    (lambda ev: (ev.get("year") is not None and ev.get("event") and ev.get("claimed_event_iso")), verify_equinox_solstice),
    (lambda ev: (ev.get("iso_date") and ev.get("lat") is not None and ev.get("lon") is not None and ev.get("tz_offset_hours") is not None), verify_sunrise_sunset),
    (lambda ev: (ev.get("sky_event") and ev.get("span_from_iso") and ev.get("span_to_iso")), verify_sky_coincidence),
]


GOLDEN_PACKET_KEY = "EPH_VERIFY"
GOLDEN_EXAMPLE = {"orbit_semi_major_m": 1.496e11, "orbit_central_mass_kg": 1.989e30,
                  "claimed_orbital_period_s": 3.156e7}  # Earth's orbit, ~1 year


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'EPH_VERIFY', _RULES, domain='ephemeris', none_reason='no artifact provided')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "full moon", "new moon", "sunrise", "sunset", "moon phase", "solstice", "equinox",
)
