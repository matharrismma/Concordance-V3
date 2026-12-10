"""How often the sky lines up by chance: ephemeris.sky_coincidence (2026-12-07).

A claimed coincidence ("it happened at a full moon") is a test, and a test has a false-alarm rate: the share of days
that would have matched anyway. The check counts it over a span of days, by the same mean moon and season dates that
ephemeris.moon_phase and ephemeris.equinox_solstice judge one date by. The truth here is those two checks, run on
every day of the span: the share is the days they confirm over the days in the span.
"""
from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction

import pytest

from concordance_core import domain_resolver, schema
from concordance_core.verifiers import ephemeris as EP
from concordance_core.verifiers import probability as P

NAME = "ephemeris.sky_coincidence"
MOON = ["new", "first_quarter", "full", "last_quarter"]
SEASONS = ["vernal_equinox", "summer_solstice", "autumnal_equinox", "winter_solstice"]


def sky(**spec):
    return EP.verify_sky_coincidence(spec)


def days(first: str, last: str):
    d, end = date.fromisoformat(first), date.fromisoformat(last)
    while d <= end:
        yield d
        d += timedelta(days=1)


@pytest.mark.parametrize("event", MOON)
@pytest.mark.parametrize("within", [0.25, 0.5, 1.0, 1.5])
def test_the_share_is_the_days_the_moon_phase_check_confirms(event, within):
    span = ("2023-01-01", "2024-12-31")
    truth = sum(EP.verify_moon_phase({"iso_date": d.isoformat(), "claimed_moon_phase": event,
                                      "phase_tolerance_days": within}).status == "CONFIRMED" for d in days(*span))
    r = sky(sky_event=event, span_from_iso=span[0], span_to_iso=span[1], within_days=within)
    assert r.data["days_in_span"] == 731 and r.data["days_near_event"] == truth
    assert Fraction(r.data["share_exact"]) == Fraction(truth, 731)
    assert r.data["actual_share"] == float(Fraction(truth, 731))


@pytest.mark.parametrize("event", SEASONS)
@pytest.mark.parametrize("within", [0, 1, 2])
def test_the_share_is_the_days_the_season_check_confirms(event, within):
    span = ("1996-01-01", "2004-12-31")
    truth = sum(EP.verify_equinox_solstice({"year": d.year, "event": event, "claimed_event_iso": d.isoformat(),
                                            "tolerance_days": within}).status == "CONFIRMED" for d in days(*span))
    r = sky(sky_event=event, span_from_iso=span[0], span_to_iso=span[1], within_days=within)
    assert r.data["days_near_event"] == truth == 9 * (2 * within + 1)


def test_a_span_before_the_gregorian_reform_counts_by_the_julian_calendar():
    # one hundred Julian years are 36,525 days; the solstice and three days either side: 7 days a year
    r = sky(sky_event="winter_solstice", span_from_iso="1000-01-01", span_to_iso="1099-12-31", within_days=3)
    assert (r.data["days_in_span"], r.data["days_near_event"]) == (36525, 700)
    # October 1582 lost ten days: the 1st to the 4th, then the 15th to the 31st
    assert sky(sky_event="full", span_from_iso="1582-10-01", span_to_iso="1582-10-31",
               within_days=1).data["days_in_span"] == 21


def test_a_season_event_near_the_new_year_is_counted_from_the_year_beside_it():
    # the winter solstice of the year before is within 15 days of 1 January: every day to the 5th counts
    r = sky(sky_event="winter_solstice", span_from_iso="2024-01-01", span_to_iso="2024-01-10", within_days=15)
    near = [d for d in days("2024-01-01", "2024-01-10")
            if any(abs((d - date.fromisoformat(EP._jd_to_iso_date(EP._equinox_jd(y, "winter_solstice")))).days) <= 15
                   for y in (2023, 2024))]
    assert r.data["days_near_event"] == len(near) > 0


def test_from_half_a_year_every_day_is_near_a_season_event():
    r = sky(sky_event="summer_solstice", span_from_iso="2000-01-01", span_to_iso="2000-12-31", within_days=183)
    assert r.data["days_near_event"] == r.data["days_in_span"] == 366


def test_a_true_claim_holds_and_a_wrong_one_is_refused_with_the_count():
    base = dict(sky_event="full", span_from_iso="2000-01-01", span_to_iso="2024-12-31", within_days=1)
    actual = sky(**base).data["actual_share"]
    assert sky(**base, claimed_share=actual).status == "CONFIRMED"
    wrong = sky(**base, claimed_share=0.1)
    assert wrong.status == "MISMATCH" and wrong.data["days_near_event"] == 618 and wrong.data["days_in_span"] == 9132
    # the window is the scale of the share, never a flat floor
    assert sky(**base, claimed_share=actual * (1 + 2e-3)).status == "MISMATCH"
    assert sky(**base, claimed_share=actual * (1 + 5e-4)).status == "CONFIRMED"
    assert sky(**base, claimed_share=actual, tolerance_relative=1.0).status == "CONFIRMED"     # only ever tightens
    assert sky(**base, claimed_share=actual * 1.01, tolerance_relative=1.0).status == "MISMATCH"


def test_a_share_of_nought_holds_only_against_a_claim_of_nought():
    base = dict(sky_event="new", span_from_iso="2024-01-01", span_to_iso="2024-01-31", within_days=0)
    assert sky(**base).data["days_near_event"] == 0
    assert sky(**base, claimed_share=0).status == "CONFIRMED"
    assert sky(**base, claimed_share=1e-9).status == "MISMATCH"


def test_a_claim_stated_to_its_precision_reads_its_own_window():
    base = dict(sky_event="full", span_from_iso="2000-01-01", span_to_iso="2024-12-31", within_days=1)
    assert sky(**base, claimed_share=0.068, claimed_literal="0.068").status == "CONFIRMED"    # 0.0675 to 0.0685
    assert sky(**base, claimed_share=0.068).status == "MISMATCH"
    assert sky(**base, claimed_share=0.069, claimed_literal="0.069").status == "MISMATCH"


def test_the_share_hands_its_specificity_to_predictive_value():
    r = sky(sky_event="full", span_from_iso="2000-01-01", span_to_iso="2024-12-31", within_days=1)
    spec = r.data["specificity_for_predictive_value"]
    assert spec == float(1 - Fraction(618, 9132))
    # a reading that always fires on what it looks for, weighed at 1 true link in 100 dates
    ppv = P.verify_predictive_value({"sensitivity": 1, "specificity": spec, "prevalence": 0.01,
                                     "test_result": "positive"})
    assert ppv.status == "NOT_APPLICABLE" and 0.1 < ppv.data["actual_predictive_value"] < 0.2


def test_with_no_claim_the_count_is_answered_and_nothing_is_judged():
    r = sky(sky_event="Full Moon", span_from_iso="2000-01-01", span_to_iso="2024-12-31", within_days=1)
    assert r.status == "NOT_APPLICABLE" and r.data["need"] == "claimed_share"
    assert r.detail.startswith("no claimed_share was sent") and "618 of 9,132 days" in r.detail
    assert "within 1 day of a full moon" in r.detail
    open_ = sky(sky_event="full", span_from_iso="2000-01-01", span_to_iso="2024-12-31")
    assert open_.status == "NOT_APPLICABLE" and open_.data["need"] == "within_days"


@pytest.mark.parametrize("spec,words", [
    (dict(sky_event="comet", within_days=1), "unknown sky_event"),
    (dict(sky_event=7, within_days=1), "unknown sky_event"),
    (dict(sky_event="full", span_to_iso="2023-12-31", within_days=1), "span_to_iso is before span_from_iso"),
    (dict(sky_event="full", span_from_iso="0999-12-31", within_days=1), "outside the supported years"),
    (dict(sky_event="full", span_from_iso="2024-13-01", within_days=1), "could not parse span_from_iso"),
    (dict(sky_event="full", span_from_iso="1600-01-01", within_days=1), "counts at most 146,097"),
    (dict(sky_event="full", within_days=True), "within_days must be a number"),
    (dict(sky_event="full", within_days=-1), "within_days must be a number"),
    (dict(sky_event="full", within_days=float("nan")), "within_days must be a number"),
    (dict(sky_event="full", within_days=184), "within_days must be a number"),
    (dict(sky_event="full", within_days="a day"), "within_days must be a number"),
    (dict(sky_event="full", within_days=1, claimed_share=7), "send 0.07 for 7%"),
    (dict(sky_event="full", within_days=1, claimed_share=True), "claimed_share must be a number"),
])
def test_what_cannot_be_counted_is_an_error_that_says_what_to_send(spec, words):
    full = dict(span_from_iso="2024-01-01", span_to_iso="2024-12-31")
    full.update(spec)
    r = sky(**full)
    assert r.status == "ERROR" and words in r.detail


def test_the_packet_fires_it_only_with_an_event_and_a_span():
    fired = EP.run({"EPH_VERIFY": {"sky_event": "full", "span_from_iso": "2024-01-01", "span_to_iso": "2024-12-31",
                                   "within_days": 1, "claimed_share": 0.2}})
    assert [r.name for r in fired] == [NAME] and fired[0].status == "MISMATCH"
    alone = EP.run({"EPH_VERIFY": {"iso_date": "2024-04-23", "claimed_moon_phase": "full"}})
    assert [r.name for r in alone] == ["ephemeris.moon_phase"]


def test_the_schema_lists_the_check_and_the_fields_a_claim_fills():
    s = schema.schema_for("ephemeris")
    assert NAME in s["named_checks"] and "sky_coincidence" in s["checks"]
    fields = s["packet"]["properties"]
    fields = fields.get("EPH_VERIFY", {}).get("properties", fields)
    assert {"sky_event", "span_from_iso", "span_to_iso", "within_days", "claimed_share"} <= set(fields)
    assert not {"days_in_span", "days_near_event", "share_exact", "in_words"} & set(fields)     # what it hands back


@pytest.mark.parametrize("text", [
    "how often does a full moon fall within a day of a given date",
    "is it a coincidence that it happened on a full moon",
    "sky coincidence with a moon phase",
    "equinox coincidence: how many days fall within two days of the vernal equinox",
])
def test_a_question_in_the_checks_own_words_is_routed_to_it(text):
    assert domain_resolver.resolve_domain(text)["decision"] == "ephemeris"


@pytest.mark.parametrize("text,where", [
    ("chance of rolling a six twice", "probability"),
    ("positive predictive value of a screening test", "probability"),
    ("what day of the week was 1969-07-20", "calendar_time"),
    ("the season for planting tomatoes", "agriculture"),
    ("coincidence counting in a particle detector", None),
    ("the sky is blue because of Rayleigh scattering", None),
])
def test_a_question_that_only_shares_a_word_with_it_stays_where_it_was(text, where):
    assert domain_resolver.resolve_domain(text)["decision"] == where
