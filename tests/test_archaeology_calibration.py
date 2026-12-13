"""archaeology.calibration: a radiocarbon age read as calendar years on IntCal20 (Reimer et al. 2020), the file's
bytes pinned by their hash, and read against currycarbon's worked example (4990 ± 30 BP on IntCal20, its README):
every range end it prints is recomputed here to within a year, and the share each range holds to within a third of
a percentage point."""
from __future__ import annotations

import hashlib

import pytest

from concordance_core.verifiers import archaeology as A

R, S = 4990, 30
CC_95 = [["3936 BC", "3874 BC"], ["3804 BC", "3697 BC"], ["3684 BC", "3654 BC"]]   # currycarbon 2-sigma
CC_68 = [["3794 BC", "3707 BC"], ["3666 BC", "3662 BC"]]                           # currycarbon 1-sigma


def _cal(claimed_range, r=R, s=S, **claim):
    return A.verify_calibration(dict(radiocarbon_age_bp=r, radiocarbon_sigma_years=s, claimed_range=claimed_range,
                                     **claim))


def test_the_curve_is_the_file_measured():
    """The packaged file is IntCal20 as three independent copies keep it, every whole year from 0 to 55,000 cal BP."""
    t0, mu, sg = A._intcal20()
    assert (t0, len(mu), len(sg)) == (0, 55001, 55001)
    rows = [ln for ln in A.resources.files("concordance_core").joinpath("data", "intcal20.14c").read_text("utf-8")
            .splitlines() if ln.strip() and not ln.startswith("#")]
    assert len(rows) == 9501
    assert rows[0] == "55000,50100,1024,528.5,193.9"
    raw = A.resources.files("concordance_core").joinpath("data", "intcal20.14c").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == A._INTCAL20_SHA256


def test_a_changed_curve_is_an_error_not_a_verdict(monkeypatch):
    monkeypatch.setattr(A, "_curve", None)
    monkeypatch.setattr(A, "_INTCAL20_SHA256", "0" * 64)
    r = _cal(CC_95, claimed_percent=95.4)
    assert r.status == "ERROR" and "bytes have changed" in r.detail


def test_currycarbons_ranges_are_recomputed_to_within_a_year():
    t0, mu, sg = A._intcal20()
    r = _cal(CC_95, claimed_percent=95.4)
    assert r.status == "CONFIRMED"
    assert abs(r.data["share_percent"] - 95.4) < 0.3
    ours = r.data["recomputed_ranges"]["ranges"]
    assert ours == ["3936 BC to 3875 BC", "3805 BC to 3698 BC", "3685 BC to 3655 BC"]   # theirs: 3874, 3697, 3654
    one = _cal(CC_68, claimed_percent=68.3)
    assert one.status == "CONFIRMED" and abs(one.data["share_percent"] - 68.3) < 0.3
    assert one.data["recomputed_ranges"]["ranges"] == ["3795 BC to 3708 BC", "3667 BC to 3662 BC"]


def test_a_range_a_century_late_is_refuted():
    r = _cal([["3836 BC", "3554 BC"]], claimed_percent=95.4)
    assert r.status == "MISMATCH"
    assert r.data["counterexample"]["what"] == "share_percent"
    assert r.data["share_percent"] < 85


def test_a_range_far_too_wide_is_not_the_reported_range_but_does_hold_at_least():
    assert _cal(["4500 BC", "3000 BC"], claimed_percent=95.4).status == "MISMATCH"
    assert _cal(["4500 BC", "3000 BC"], claimed_at_least_percent=95).status == "CONFIRMED"


def test_at_least_and_at_most():
    assert _cal(["AD 1", "AD 100"], claimed_at_most_percent=1).status == "CONFIRMED"
    assert _cal(["AD 1", "AD 100"], claimed_at_least_percent=5).status == "MISMATCH"
    assert _cal(["AD 1", "AD 100"], claimed_at_least_percent=1).status == "NOT_APPLICABLE"   # 0% is within 1 point
    r = _cal(["3800 BC", "3700 BC"], claimed_at_least_percent=50)
    assert r.status == "CONFIRMED" and 69 < r.data["share_percent"] < 70
    assert _cal(["3800 BC", "3700 BC"], claimed_at_least_percent=90).status == "MISMATCH"
    assert _cal(["3800 BC", "3700 BC"], claimed_at_least_percent=69.5).status == "NOT_APPLICABLE"   # within the margin
    assert _cal(["3800 BC", "3700 BC"], claimed_at_most_percent=69.5).status == "NOT_APPLICABLE"


def test_rounding_may_be_tightened_and_never_loosened():
    loose = _cal([["3940 BC", "3870 BC"], ["3800 BC", "3700 BC"], ["3690 BC", "3650 BC"]], claimed_percent=95.4)
    assert loose.status == "CONFIRMED" and loose.data["rounding_years"] == 10
    assert _cal(CC_95, claimed_percent=95.4, rounding_years=1000).data["rounding_years"] == 10
    tight = _cal(CC_68, claimed_percent=60, rounding_years=0)
    assert tight.status == "MISMATCH" and tight.data["rounding_years"] == 0


def test_another_curve_is_declined():
    r = _cal(CC_95, claimed_percent=95.4, curve="IntCal13")
    assert r.status == "NOT_APPLICABLE" and "not_settled" in r.data
    assert _cal(CC_95, claimed_percent=95.4, curve="IntCal 20").status == "CONFIRMED"


@pytest.mark.parametrize("age, sigma", [(60000, 500), (100, 20)])
def test_a_date_off_the_end_of_the_curve_gets_no_verdict(age, sigma):
    r = _cal(["60000 cal BP", "0 cal BP"], r=age, s=sigma, claimed_percent=95.4)
    assert r.status == "NOT_APPLICABLE" and "outside_range" in r.data


@pytest.mark.parametrize("text, bp", [("3936 BC", 5885), ("3936 BCE", 5885), ("BC 3936", 5885), ("5885 cal BP", 5885),
                                      ("AD 1", 1949), ("1 BC", 1950), ("AD 1260", 690), ("1260 CE", 690),
                                      ("cal AD 1260", 690), ("1260 cal AD", 690)])
def test_years_are_read_with_their_era(text, bp):
    assert A._cal_bp(text)[0] == bp


@pytest.mark.parametrize("text", [3936, "3936", "AD 0", "0 BC", "AD 1260 BC", "1260.5 AD", True, "AD twelve"])
def test_a_year_without_one_era_is_refused(text):
    with pytest.raises(ValueError):
        A._cal_bp(text)


@pytest.mark.parametrize("spec", [
    dict(radiocarbon_age_bp=R, radiocarbon_sigma_years=0, claimed_range=CC_95, claimed_percent=95.4),
    dict(radiocarbon_age_bp="4990", radiocarbon_sigma_years=S, claimed_range=CC_95, claimed_percent=95.4),
    dict(radiocarbon_age_bp=True, radiocarbon_sigma_years=S, claimed_range=CC_95, claimed_percent=95.4),
    dict(radiocarbon_age_bp=R, radiocarbon_sigma_years=S, claimed_range=CC_95),
    dict(radiocarbon_age_bp=R, radiocarbon_sigma_years=S, claimed_range=CC_95, claimed_percent=95.4,
         claimed_at_least_percent=90),
    dict(radiocarbon_age_bp=R, radiocarbon_sigma_years=S, claimed_range=CC_95, claimed_percent=0),
    dict(radiocarbon_age_bp=R, radiocarbon_sigma_years=S, claimed_range=CC_95, claimed_percent=101),
    dict(radiocarbon_age_bp=R, radiocarbon_sigma_years=S, claimed_range=[3936, 3654], claimed_percent=95.4),
    dict(radiocarbon_age_bp=R, radiocarbon_sigma_years=S, claimed_range=[], claimed_percent=95.4),
    dict(radiocarbon_age_bp=R, radiocarbon_sigma_years=S, claimed_range=CC_95, claimed_percent=95.4, curve=20),
])
def test_a_malformed_asking_is_an_error(spec):
    assert A.verify_calibration(spec).status == "ERROR"


def test_the_packet_reaches_it():
    out = A.run({"ARCH_VERIFY": {"radiocarbon_age_bp": R, "radiocarbon_sigma_years": S, "claimed_range": CC_95,
                                 "claimed_percent": 95.4}})
    assert [(r.name, r.status) for r in out] == [("archaeology.calibration", "CONFIRMED")]
    assert out[0].data["curve_sha256"] == A._INTCAL20_SHA256
