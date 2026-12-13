"""A key's strength has a date (2026-12-13): cryptography.key_strength names the years its verdict holds for, and
`as_of` judges one year on NIST's schedule.

RSA with a modulus of 2048 bits or more (112 bits of security or more) is deprecated after 2030 and disallowed after
2035 (NIST IR 8547, October 2026, Tables 2 and 4); below 2048 bits it is disallowed after 2013 (SP 800-131A); AES-128,
-192 and -256 have no transition (IR 8547, Table 6). "RSA-2048 is strong" read CONFIRMED with no date, and a seal of it
would have read the same in 2036.
"""
from __future__ import annotations

import pytest

from concordance_core.verifiers import cryptography
from concordance_core.verifiers.cryptography import verify_key_strength


def _k(**spec):
    return verify_key_strength(spec)


# ---- the undated verdict keeps its reading and says how long it holds ------------------------------------------------

def test_an_undated_rsa_2048_strong_holds_and_names_its_last_year():
    r = _k(cipher="RSA", key_bits=2048, claimed_key_strength="strong")
    assert r.status == "CONFIRMED"
    assert r.data["holds_through"] == 2030
    assert [(p["from"], p["through"], p["status"]) for p in r.data["periods"]] == [
        (2014, 2030, "acceptable"), (2031, 2035, "deprecated"), (2036, None, "disallowed")]
    assert "IR 8547" in r.data["source"] and "October 2026" in r.data["source"]
    assert "acceptable through 2030" in r.detail and "give as_of" in r.detail


def test_an_undated_weak_key_and_an_aes_key_hold_with_no_last_year():
    weak = _k(cipher="RSA", key_bits=1024, claimed_key_strength="weak")
    assert weak.status == "CONFIRMED" and weak.data["holds_through"] is None
    assert "800-131A" in weak.data["source"] and "disallowed after 2013" in weak.detail
    aes = _k(cipher="AES", key_bits=256, claimed_key_strength="strong")
    assert aes.status == "CONFIRMED" and aes.data["holds_through"] is None
    assert "Table 6" in aes.data["source"]


def test_undated_readings_are_unchanged():
    assert _k(cipher="RSA", key_bits=1024, claimed_key_strength="strong").status == "MISMATCH"
    assert _k(cipher="RSA", key_bits=4096, claimed_key_strength="weak").status == "MISMATCH"
    assert _k(cipher="AES", key_bits=100, claimed_key_strength="weak").status == "CONFIRMED"
    assert _k(cipher="AES", key_bits=100, claimed_key_strength="strong").status == "MISMATCH"


@pytest.mark.parametrize("word", ["acceptable", "deprecated", "disallowed"])
def test_nist_words_with_no_year_are_not_decided(word):
    r = _k(cipher="RSA", key_bits=2048, claimed_key_strength=word)
    assert r.status == "NOT_APPLICABLE" and "as_of" in r.detail


# ---- a year judged on the schedule -----------------------------------------------------------------------------------

@pytest.mark.parametrize("bits", [2048, 3072, 4096, 15360])
@pytest.mark.parametrize("year,status", [(2014, "acceptable"), (2030, "acceptable"), (2031, "deprecated"),
                                         (2035, "deprecated"), (2036, "disallowed"), (2100, "disallowed")])
def test_every_rsa_key_of_112_bits_or_more_shares_one_schedule(bits, year, status):
    for word in ("acceptable", "deprecated", "disallowed"):
        r = _k(cipher="RSA", key_bits=bits, claimed_key_strength=word, as_of=year)
        assert r.status == ("CONFIRMED" if word == status else "MISMATCH"), (bits, year, word, r.detail)
        assert r.data["status"] == status and r.data["as_of"] == year


@pytest.mark.parametrize("year,strong,weak", [(2030, "CONFIRMED", "MISMATCH"), (2031, "NOT_APPLICABLE", "NOT_APPLICABLE"),
                                              (2035, "NOT_APPLICABLE", "NOT_APPLICABLE"), (2036, "MISMATCH", "CONFIRMED")])
def test_strong_and_weak_read_as_acceptable_and_disallowed_and_decide_nothing_while_deprecated(year, strong, weak):
    assert _k(cipher="RSA", key_bits=2048, claimed_key_strength="strong", as_of=year).status == strong
    assert _k(cipher="RSA", key_bits=2048, claimed_key_strength="weak", as_of=year).status == weak


def test_a_short_rsa_modulus_is_disallowed_from_2014_and_before_that_is_not_decided():
    for bits in (512, 1024, 2047):
        assert _k(cipher="RSA", key_bits=bits, claimed_key_strength="disallowed", as_of=2014).status == "CONFIRMED"
        assert _k(cipher="RSA", key_bits=bits, claimed_key_strength="strong", as_of=2020).status == "MISMATCH"
        early = _k(cipher="RSA", key_bits=bits, claimed_key_strength="weak", as_of=2013)
        assert early.status == "NOT_APPLICABLE" and "2014" in early.detail
    assert _k(cipher="RSA", key_bits=2048, claimed_key_strength="strong", as_of=2013).status == "NOT_APPLICABLE"


@pytest.mark.parametrize("bits", [128, 192, 256])
def test_aes_has_no_transition(bits):
    for year in (2014, 2031, 2036, 2100):
        assert _k(cipher="AES", key_bits=bits, claimed_key_strength="acceptable", as_of=year).status == "CONFIRMED"
        assert _k(cipher="AES", key_bits=bits, claimed_key_strength="strong", as_of=year).status == "CONFIRMED"
        assert _k(cipher="AES", key_bits=bits, claimed_key_strength="deprecated", as_of=year).status == "MISMATCH"


def test_an_aes_size_that_is_none_of_fips_197s_has_no_status():
    r = _k(cipher="AES", key_bits=100, claimed_key_strength="acceptable", as_of=2030)
    assert r.status == "ERROR" and "FIPS 197" in r.detail


# ---- as_of is read as written ----------------------------------------------------------------------------------------

def test_as_of_is_a_year_or_a_date():
    for given in (2031, "2031", "2031-01-01", "2031-12-31", 2031.0):
        r = _k(cipher="RSA", key_bits=2048, claimed_key_strength="deprecated", as_of=given)
        assert r.status == "CONFIRMED" and r.data["as_of"] == 2031, given
    assert _k(cipher="RSA", key_bits=2048, claimed_key_strength="acceptable", as_of="2030-12-31").status == "CONFIRMED"


@pytest.mark.parametrize("given", [True, 2030.5, "2031-02-30", "next year", "31", [2031], {"year": 2031}])
def test_an_as_of_that_is_no_year_is_an_error(given):
    assert _k(cipher="RSA", key_bits=2048, claimed_key_strength="strong", as_of=given).status == "ERROR"


def test_a_null_as_of_reads_as_no_date():
    assert _k(cipher="RSA", key_bits=2048, claimed_key_strength="strong", as_of=None).status == "CONFIRMED"


# ---- the schedule is the one published, and runs through the packet ----------------------------------------------------

def test_the_schedule_is_nists():
    assert (cryptography._SCHEDULE_FROM, cryptography._RSA_ACCEPTABLE_THROUGH,
            cryptography._RSA_DEPRECATED_THROUGH, cryptography._RSA_MIN_BITS_NIST) == (2014, 2030, 2035, 2048)


def test_a_dated_claim_runs_through_the_packet():
    results = cryptography.run({"CRYPTO_VERIFY": {"cipher": "RSA", "key_bits": 2048, "as_of": "2033-05-01",
                                                  "claimed_key_strength": "deprecated"}})
    assert [(r.name, r.status) for r in results] == [("cryptography.key_strength", "CONFIRMED")]
