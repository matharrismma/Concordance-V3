"""Calendar / time verifier (cross-cutting like scripture — useful in
many other domains' packets, especially governance which already
relies on epoch math).

Deterministic checks against canonical calendar rules: leap years,
ISO-8601 timestamp validity, day-of-week derivation, and duration
arithmetic. No external dependencies.

A DATE IS READ IN THE CALENDAR IT WAS WRITTEN IN (2026-12-12). The leap
year and the weekday read a date as ephemeris does: Julian to 1582-10-04,
Gregorian from 1582-10-15. They had read every date as Gregorian, so the
records of their own time were refused: Hastings (Saturday 1066-10-14),
Columbus's landfall (Friday 1492-10-12), the Friday 3 April AD 33, and
1500 as a leap year. The Gregorian calendar did not begin everywhere in
1582 (Britain and its colonies kept the Julian until 1752, Russia until
1918), so "calendar": "julian" or "gregorian" reads a date in the one its
place used; ISO 8601 itself is "gregorian". A year before AD 1 is not read
here (history counts 1 BC as -1, astronomy as 0).

Public-domain reference: Gregorian calendar (universally adopted
civil time standard); ISO 8601 (international standard, widely
documented in public-domain summaries).

Checks performed:

  * calendar_time.leap_year
      Julian (to 1582): every fourth year. Gregorian (from 1583): every
      fourth year, except a century not divisible by 400. Matches claim.
  * calendar_time.iso8601_valid
      Timestamp string parses as a valid ISO 8601 datetime.
  * calendar_time.day_of_week
      The weekday from the Julian Day of the date (Meeus ch. 7), in the
      date's calendar; matches claimed weekday name.
  * calendar_time.duration_addition
      start_iso + duration_seconds == claimed_end_iso (exact match
      modulo timezone normalization).

CAL_VERIFY packet shape (any subset of fields):
    {
      "year": 2024,
      "claimed_leap": true,

      "iso8601_string": "2026-05-02T15:30:00Z",
      "claimed_iso8601_valid": true,

      "date_iso": "2026-05-02",
      "claimed_day_of_week": "Saturday",
      "calendar": "julian",            # optional, for leap_year and day_of_week

      "start_iso": "2026-05-02T00:00:00Z",
      "duration_seconds": 86400,
      "claimed_end_iso": "2026-05-03T00:00:00Z",
    }
"""
from __future__ import annotations
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band
from .base import dispatch  # declarative run() driver
from ._integer import _exact_integer, _exact_bool  # THE RULE (verifiers/_integer.py)
from .ephemeris import _calendar, _julian_day, _read_date  # one reading of a date, in its calendar


_WEEKDAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _is_leap_gregorian(year: int) -> bool:
    """Gregorian calendar leap year rule."""
    if year % 400 == 0:
        return True
    if year % 100 == 0:
        return False
    return year % 4 == 0


_CALENDARS = {"julian": "Julian", "gregorian": "Gregorian"}
_DATE_SPACE = re.compile(r"^([+-]?\d{4}-\d{1,2}-\d{1,2}) (?=\d)")
_LAST_SWITCH = (1923, 3, 1)      # Greece, the last to leave the Julian calendar for civil dates
_SWITCH_NOTE = ("the Gregorian calendar began 1582-10-15 in Italy, Spain and Portugal; Britain and its colonies "
                "kept the Julian until 1752-09-02, Russia until 1918: send calendar 'julian' or 'gregorian' to read "
                "a date as its place wrote it")
_LEAP_RULES = {"Julian": "Julian: every fourth year",
               "Gregorian": "Gregorian: divisible by 4, except century not divisible by 400"}


def _read_calendar(spec: Dict[str, Any]) -> Any:
    """The calendar a claim names ("Julian" or "Gregorian"), or None to read by the date. Raises ValueError."""
    raw = spec.get("calendar")
    if raw is None:
        return None
    if not isinstance(raw, str) or raw.strip().lower() not in _CALENDARS:
        raise ValueError(f"calendar is 'julian' or 'gregorian', not {raw!r}")
    return _CALENDARS[raw.strip().lower()]


def verify_leap_year(spec: Dict[str, Any]) -> VerifierResult:
    name = "calendar_time.leap_year"
    year = spec.get("year")
    # Accept both "claimed_leap" and the natural-language alias LLMs often use
    claimed = spec.get("claimed_leap")
    if claimed is None:
        claimed = spec.get("claimed_is_leap_year")
    if year is None or claimed is None:
        return na(name)
    try:                                   # an input (THE RULE)
        y = _exact_integer(year, "year")
        named = _read_calendar(spec)
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if y < 1:
        return error(name, "a year before AD 1 is not read here: history counts 1 BC as -1 and astronomy as 0, "
                           "and the two put the leap years in different places")
    used = named or ("Julian" if y <= 1582 else "Gregorian")
    actual = (y % 4 == 0) if used == "Julian" else _is_leap_gregorian(y)
    data = {"year": y, "actual_leap": actual, "claimed_leap": _exact_bool(claimed, "claimed_is_leap_year"),
            "calendar": used, "rule": _LEAP_RULES[used]}
    if named is None and 1582 < y and (y, 1, 1) < _LAST_SWITCH and (y % 4 == 0) != actual:
        data["calendar_note"] = _SWITCH_NOTE          # a year the two calendars disagree on, in the years both were in use
    if actual == _exact_bool(claimed, "claimed_is_leap_year"):
        return confirm(name, f"{y} leap year = {actual} in the {used} calendar (matches claim)", data)
    return mismatch(name, f"{y} leap year = {actual} in the {used} calendar, "
                          f"claimed {_exact_bool(claimed, 'claimed_is_leap_year')}", data)


def verify_iso8601_valid(spec: Dict[str, Any]) -> VerifierResult:
    name = "calendar_time.iso8601_valid"
    s = spec.get("iso8601_string")
    claimed = spec.get("claimed_iso8601_valid")
    if s is None or claimed is None:
        return na(name)
    try:
        # datetime.fromisoformat handles most ISO 8601 timestamps in 3.11+.
        # For 'Z' suffix (UTC), Python pre-3.11 fails; we replace Z → +00:00.
        normalized = str(s).replace("Z", "+00:00") if isinstance(s, str) else s
        dt = datetime.fromisoformat(normalized)
        actual = True
    except (ValueError, TypeError):
        dt = None
        actual = False
    data = {"input": s, "actual_valid": actual, "claimed_valid": _exact_bool(claimed, "claimed_iso8601_valid"),
            "parsed": dt.isoformat() if dt else None}
    if actual == _exact_bool(claimed, "claimed_iso8601_valid"):
        return confirm(name, f"ISO 8601 valid = {actual} (matches claim)", data)
    return mismatch(name,
                    f"ISO 8601 valid = {actual}, claimed {_exact_bool(claimed, 'claimed_iso8601_valid')} for {s!r}",
                    data)


def verify_day_of_week(spec: Dict[str, Any]) -> VerifierResult:
    name = "calendar_time.day_of_week"
    date_iso = spec.get("date_iso")
    claimed = spec.get("claimed_day_of_week")
    if date_iso is None or claimed is None:
        return na(name)
    try:
        named = _read_calendar(spec)
    except ValueError as e:
        return error(name, str(e))
    try:                                   # a space may stand for the T between the date and a time (RFC 3339)
        text = _DATE_SPACE.sub(r"\1T", date_iso, count=1) if isinstance(date_iso, str) else date_iso
        y, m, d = _read_date(text, calendar=named)
    except ValueError as e:
        return error(name, f"date_iso could not be read: {date_iso!r} ({e})")
    used = _calendar(y, m, d, named)
    # The Julian Day at noon is a whole number, and JD 0 was a Monday (Meeus ch. 7).
    weekday_idx = _exact_integer(_julian_day(y, m, d + 0.5, named)) % 7
    actual_name = _WEEKDAY_NAMES[weekday_idx]
    claimed_norm = str(claimed).lower().strip()
    date = f"{y:04d}-{m:02d}-{d:02d}"
    data = {"date": date, "calendar": used, "actual": actual_name,
            "claimed": claimed_norm, "iso_weekday": weekday_idx + 1}
    if named is None and (1582, 10, 15) <= (y, m, d) < _LAST_SWITCH:
        data["calendar_note"] = _SWITCH_NOTE
    if actual_name == claimed_norm:
        return confirm(name,
                       f"{date} ({used}) is a {actual_name} (matches claim)",
                       data)
    return mismatch(name,
                    f"{date} ({used}) is a {actual_name}, claimed {claimed_norm}",
                    data)


def verify_duration_addition(spec: Dict[str, Any]) -> VerifierResult:
    name = "calendar_time.duration_addition"
    start = spec.get("start_iso")
    duration = spec.get("duration_seconds")
    claimed_end = spec.get("claimed_end_iso")
    if start is None or duration is None or claimed_end is None:
        return na(name)
    try:
        start_norm = str(start).replace("Z", "+00:00") if isinstance(start, str) else start
        dt_start = datetime.fromisoformat(start_norm)
    except (ValueError, TypeError):
        return error(name, f"start_iso parse failure: {start!r}")
    try:
        d = float(duration)
    except (TypeError, ValueError):
        return error(name, f"duration_seconds must be numeric, got {duration!r}")
    try:
        claimed_norm = str(claimed_end).replace("Z", "+00:00") if isinstance(claimed_end, str) else claimed_end
        dt_claimed = datetime.fromisoformat(claimed_norm)
    except (ValueError, TypeError):
        return error(name, f"claimed_end_iso parse failure: {claimed_end!r}")
    actual = dt_start + timedelta(seconds=d)
    # Normalize to UTC for comparison (handle naive vs aware mix).
    if actual.tzinfo is None and dt_claimed.tzinfo is not None:
        actual = actual.replace(tzinfo=dt_claimed.tzinfo)
    elif actual.tzinfo is not None and dt_claimed.tzinfo is None:
        dt_claimed = dt_claimed.replace(tzinfo=actual.tzinfo)
    if actual.tzinfo:
        actual_utc = actual.astimezone(timezone.utc)
        claimed_utc = dt_claimed.astimezone(timezone.utc)
    else:
        actual_utc = actual
        claimed_utc = dt_claimed
    diff_sec = abs((actual_utc - claimed_utc).total_seconds())
    tol = clamp_tol(spec, "tolerance_seconds", 0)
    data = {"start": dt_start.isoformat(), "duration_seconds": d,
            "actual_end": actual.isoformat(), "claimed_end": dt_claimed.isoformat(),
            "diff_seconds": diff_sec, "tolerance_seconds": tol}
    if diff_sec <= tol:
        return confirm(name,
                       f"{dt_start.isoformat()} + {d}s = {actual.isoformat()} (matches claim)",
                       data)
    return mismatch(name,
                    f"{dt_start.isoformat()} + {d}s = {actual.isoformat()}, "
                    f"claimed {dt_claimed.isoformat()} (diff {diff_sec}s)",
                    data)


# ── IANA timezone math (the pinned IANA tz database) ────────────────────────
# Removed: verify_timezone_exists. Whether "America/New_York" is a valid
# IANA tz name is a political/legal authority claim (the IANA committee
# accepted the name) — it doesn't reduce to math. On the build queue at
# data/build_queue/queue.jsonl.
#
# Kept: verify_utc_offset. Given a tz, computing the UTC offset at a
# datetime is mechanical math (DST rules + offset table), so it survives.
#
# ONE TZ DATABASE, NAMED (2026-11-29). The tz database is data that changes - a country moves its clocks and IANA
# ships a new release - so a verdict about an offset is only as fixed as the release it read. Every machine must read
# the same release, and the record must name it. Zones therefore come ONLY from the pinned `tzdata` package (the
# `time` extra in pyproject.toml), never the machine's own database: Linux and macOS ship their own, of whatever
# release the OS last updated to, and Windows ships none. Without the package this check declines, the same way on
# every machine. tools/seal_portability.py found it: this verdict read HOLDS on Linux, macOS and a Windows laptop that
# had tzdata, and INCOMPLETE on Windows without it.
_TZ_KEY = re.compile(r"[A-Za-z0-9_+\-]+(?:/[A-Za-z0-9_+\-]+)*")   # IANA names; no dot, so never a path out


def _pinned_zone(tz: str):
    """(zone, IANA release) read from the pinned tzdata package alone, or (None, release) when it cannot be - the
    release is None when the package is not installed."""
    try:
        import tzdata
        from importlib import resources
        from zoneinfo import ZoneInfo
    except ImportError:
        return None, None
    release = str(getattr(tzdata, "IANA_VERSION", "") or "unknown")
    if not _TZ_KEY.fullmatch(tz):
        return None, release
    path = resources.files("tzdata") / "zoneinfo"
    for part in tz.split("/"):
        path = path / part
    try:
        with path.open("rb") as fh:
            return ZoneInfo.from_file(fh, key=tz), release
    except (OSError, ValueError):            # no such zone, a directory, or not a zone file
        return None, release


def verify_utc_offset(spec: Dict[str, Any]) -> VerifierResult:
    """Check that a claimed UTC offset for a (timezone, datetime) is correct.
    Useful for DST claims and historical-rule claims."""
    name = "calendar_time.utc_offset"
    tz = (spec.get("timezone") or "").strip()
    iso = (spec.get("at_iso") or "").strip()
    claimed_offset = spec.get("claimed_utc_offset_hours")
    if not tz or not iso or claimed_offset is None:
        return na(name)
    zi, release = _pinned_zone(tz)
    if zi is None:
        # A cannot-check, NOT a verdict: our gap must never be sealed as a falsehood about the caller's claim, and it
        # must not depend on which machine ran it. (Was a false BROKEN, then a machine-dependent INCOMPLETE.)
        if release is None:
            return na(name, "the pinned IANA tz database is not installed here (the `time` extra: tzdata)")
        return na(name, f"no zone named {tz!r} in IANA tz database {release}")
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=zi)
        else:
            dt = dt.astimezone(zi)
    except Exception as exc:
        return error(name, f"at_iso parse failure: {exc}")
    actual_offset = dt.utcoffset().total_seconds() / 3600.0
    try:
        co = float(claimed_offset)
    except (TypeError, ValueError):
        return error(name, "claimed_utc_offset_hours must be numeric")
    tol = clamp_tol(spec, "offset_tolerance_hours", 0.001)
    data = {
        "timezone": tz, "at": iso,
        "actual_offset_hours": actual_offset,
        "claimed_offset_hours": co,
        "diff_hours": abs(actual_offset - co),
        "tz_database": release,
        "source": f"IANA tz database {release}, read from the pinned tzdata package",
    }
    r = band(name, actual_offset, co, tol, "offset_hours", data, fmt="{:+.2f}", unit="h")
    # The release goes in the DETAIL, because the detail is what the sealed record keeps (receipts.py seals a step's
    # status, detail and refutations, not its data): the receipt itself names the tz data its verdict read.
    return VerifierResult(name=r.name, status=r.status, detail=f"{r.detail} (IANA tz database {release})", data=r.data)


_RULES = [
    (lambda cv: ("year" in cv and ("claimed_leap" in cv or "claimed_is_leap_year" in cv)), verify_leap_year),
    (lambda cv: ("iso8601_string" in cv and "claimed_iso8601_valid" in cv), verify_iso8601_valid),
    (lambda cv: ("date_iso" in cv and "claimed_day_of_week" in cv), verify_day_of_week),
    (lambda cv: (all(k in cv for k in ("start_iso", "duration_seconds", "claimed_end_iso"))), verify_duration_addition),
    (lambda cv: ("timezone" in cv and "at_iso" in cv and "claimed_utc_offset_hours" in cv), verify_utc_offset),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'CAL_VERIFY', _RULES, domain='calendar_time', none_reason='no CAL_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "days between", "weekday", "leap year", "passover", "pentecost", "easter", "how many days", "date falls",
    "day of the week", "fell on", "what day", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday",
)
