"""calendar_time.utc_offset reads one tz database on every machine - the pinned `tzdata` - and names it.

tools/seal_portability.py's first run on four machines found this check's verdict depending on the machine: HOLDS
where a tz database was present (Linux and macOS ship their own, of any release; a Windows machine with tzdata) and
INCOMPLETE on Windows without one. These pin the cure: zones come from the pinned package only, the record names the
release, and without the package (or for a name that is not a zone) the check declines the same way everywhere.
"""
from __future__ import annotations

import re
import sys
import zoneinfo
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import tzdata  # noqa: E402  - the `time` extra; the suite runs with it, as CI and the box install it

from concordance_core.verifiers import calendar_time as ct  # noqa: E402


def _check(tz, at, claimed):
    return ct.verify_utc_offset({"timezone": tz, "at_iso": at, "claimed_utc_offset_hours": claimed})


@pytest.mark.parametrize("tz,at,claimed,status", [
    ("America/New_York", "2024-07-04T12:00:00", -4, "CONFIRMED"),     # daylight time
    ("America/New_York", "2024-01-04T12:00:00", -5, "CONFIRMED"),     # standard time
    ("America/New_York", "2024-07-04T12:00:00", -5, "MISMATCH"),      # the winter offset claimed in July
    ("Asia/Kolkata", "2024-07-04T12:00:00", 5.5, "CONFIRMED"),        # a half-hour zone
    ("America/Argentina/Buenos_Aires", "2024-07-04T12:00:00", -3, "CONFIRMED"),   # three parts
    ("Etc/GMT+5", "2024-07-04T12:00:00", -5, "CONFIRMED"),            # the sign is POSIX's, inverted
])
def test_offsets_are_read_from_the_pinned_release_and_the_record_names_it(tz, at, claimed, status):
    r = _check(tz, at, claimed)
    assert r.status == status, (r.status, r.detail)
    assert r.data["tz_database"] == tzdata.IANA_VERSION
    assert tzdata.IANA_VERSION in r.data["source"]


def test_the_machines_own_database_is_never_read(monkeypatch):
    """Only ZoneInfo.from_file over the package's own file is allowed: a ZoneInfo(key) lookup would search the
    machine's TZPATH first. A stand-in that refuses every key lookup must change nothing."""
    real = zoneinfo.ZoneInfo

    class KeyLookupRefused(real):
        def __new__(cls, key):
            raise AssertionError(f"the machine's tz path was searched for {key!r}")

    monkeypatch.setattr(zoneinfo, "ZoneInfo", KeyLookupRefused)
    r = _check("America/New_York", "2024-07-04T12:00:00", -4)
    assert r.status == "CONFIRMED", (r.status, r.detail)


def test_without_the_package_it_declines_naming_the_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "tzdata", None)          # import tzdata now raises ImportError
    r = _check("America/New_York", "2024-07-04T12:00:00", -4)
    assert r.status == "NOT_APPLICABLE" and "time" in r.detail and "tzdata" in r.detail, (r.status, r.detail)


@pytest.mark.parametrize("tz", ["Not/AZone", "America", "../../etc/passwd", "/etc/localtime", "C:\\Windows\\win.ini",
                                "America/../Europe/London", "zoneinfo/America/New_York", "America/New_York\x00"])
def test_a_name_that_is_not_a_zone_declines_and_never_reads_outside_the_package(tz):
    r = _check(tz, "2024-07-04T12:00:00", -4)
    assert r.status == "NOT_APPLICABLE", (tz, r.status, r.detail)
    assert tzdata.IANA_VERSION in r.detail


def test_the_extra_pins_exactly_the_release_the_suite_runs():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    pins = re.findall(r'^time = \["tzdata==([0-9.]+)"\]', text, flags=re.M)
    assert len(pins) == 1, "the `time` extra pins one exact tzdata release"
    from importlib.metadata import version
    assert version("tzdata") == pins[0], "the suite must run the pinned release, or its verdicts are another machine's"


def test_the_sealed_record_names_the_release():
    """The seal keeps a step's status and detail, not its data - so the release must ride in the detail, or a receipt
    could not say which tz data its verdict read."""
    from concordance_core import receipts
    from concordance_core.derivation import verify_derivation
    steps = [{"id": "c", "domain": "calendar_time", "spec": {"CAL_VERIFY": {
        "timezone": "America/New_York", "at_iso": "2024-07-04T12:00:00", "claimed_utc_offset_hours": -4}}}]
    res = verify_derivation(steps)
    sealed = receipts.record_from_derivation(res, domain="calendar_time").to_dict()
    assert res["verdict"] == "HOLDS"
    assert f"IANA tz database {tzdata.IANA_VERSION}" in str(sealed["verifier_results"])
