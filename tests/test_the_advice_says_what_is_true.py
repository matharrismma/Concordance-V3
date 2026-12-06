"""THE ADVICE SAYS ONLY WHAT IS TRUE OF THE CLAIM (verifiers/economics.py, verify_rule_of_72, 2026-12-04).

A refused doubling time was told how to say it in one sentence, the same for every claim: that it states one figure
and no hedge and is judged exactly, and that 'about <claimed>' or the value to one decimal would hold. Each statement
of that sentence was checked against the check itself, on the grid below. 1,365 of 1,374 sentences held a false one:
'10.30' states four figures, a hedged claim has a hedge, and 'about 71.4 years' at 1% does not hold.

Now the figures, the hedge and the window are the ones the claim's own band recorded, and a wording is offered only
once the check, asked that wording, confirms it. The verdict, the band and the data are as they were.
"""
from __future__ import annotations

import re

import pytest

from concordance.verifiers import economics as E
from concordance.verifiers.base import stated_precision

RATES = (1, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 7.2, 8, 9, 10, 11, 12, 15, 18, 20, 24, 36, 100, 1000)
OFFSETS = (-3, -1, -0.6, -0.2, -0.04, -0.006, 0, 0.006, 0.04, 0.2, 0.6, 1, 3)
MARK = " — '"


def ask(rate, written, hedged=False, **more):
    spec = {"rate_percent": rate, "claimed_doubling_years": float(written), "claimed_doubling_years_as_written": written,
            **more}
    if hedged:
        spec["hedged"] = True
    return E.verify_rule_of_72(spec)


def grid():
    seen = set()
    for hedged in (False, True):
        for rate in RATES:
            for places in (0, 1, 2, 3):
                for offset in OFFSETS:
                    written = f"{72.0 / rate + offset:.{places}f}"
                    if float(written) > 0 and (hedged, rate, written) not in seen:
                        seen.add((hedged, rate, written))
                        yield rate, written, hedged


def advised():
    for rate, written, hedged in grid():
        r = ask(rate, written, hedged)
        if r.status == "MISMATCH" and MARK in r.detail:
            yield rate, written, hedged, r, r.detail[r.detail.index(MARK):]


ADVISED = list(advised())


def test_the_grid_refuses_enough_claims_to_say_anything():
    assert len(ADVISED) >= 1300
    assert sum(1 for *_, hedged, _r, _a in ADVISED if hedged) >= 500
    assert sum(1 for _rate, written, *_ in ADVISED if stated_precision(written)[0] == 1) >= 60
    assert sum(1 for *_, advice in ADVISED if "'about " in advice) >= 50


def test_the_figures_it_names_are_the_claims():
    for _rate, written, _hedged, _r, advice in ADVISED:
        said = re.search(r"states (one figure|\d+ figures) and", advice).group(1)
        figures = stated_precision(written)[0]
        assert said == ("one figure" if figures == 1 else f"{figures} figures"), advice


def test_the_hedge_it_names_is_the_claims():
    for _rate, _written, hedged, _r, advice in ADVISED:
        assert ("and a hedge, so" in advice) == hedged and ("and no hedge, so" in advice) == (not hedged), advice


def test_the_window_it_names_is_the_one_the_band_drew():
    for rate, written, hedged, r, advice in ADVISED:
        tolerance = r.data["band"]["tolerance"]
        if stated_precision(written)[0] == 1 and not hedged:
            assert "so it is judged exactly" in advice and tolerance < 1e-6 * 72.0 / rate, advice
        else:
            said = float(re.search(r"so it is judged to within ([0-9.e+-]+?)(;|$)", advice).group(1))
            assert said == pytest.approx(tolerance, rel=1e-5) and said >= 0.0005, advice


def test_every_wording_it_offers_holds_when_the_check_is_asked_it():
    offered = 0
    for rate, _written, _hedged, _r, advice in ADVISED:
        about = re.findall(r"'about ([^' ]+) years'", advice)
        plain = re.findall(r"'([0-9.]+) years'", advice)
        assert len(about) <= 1 and len(plain) <= 1
        for wording in about:
            assert ask(rate, wording, hedged=True).status == "CONFIRMED", advice
        for wording in plain:
            assert ask(rate, wording).status == "CONFIRMED", advice
        offered += len(about) + len(plain)
    assert offered >= len(ADVISED)


def test_every_refusal_on_the_grid_is_offered_a_wording():
    assert all(advice.endswith(" would hold") for *_, advice in ADVISED)


def test_a_hedge_is_offered_wherever_it_would_hold_and_nowhere_else():
    for rate, written, hedged, _r, advice in ADVISED:
        holds = ask(rate, written, hedged=True).status == "CONFIRMED"
        assert (f"'about {written} years'" in advice) == holds, advice
        assert not (hedged and holds)                       # a hedged claim that is refused is refused with its hedge


def test_the_value_is_offered_to_the_fewest_decimals_that_hold():
    for rate, _written, _hedged, _r, advice in ADVISED:
        value = re.search(r"'([0-9.]+) years'", advice).group(1)
        places = len(value.partition(".")[2])
        assert value == f"{72.0 / rate:.{places}f}" and 1 <= places <= 3, advice
        for fewer in range(1, places):
            assert ask(rate, f"{72.0 / rate:.{fewer}f}").status != "CONFIRMED", advice


SENTENCES = (
    (7, "10", False, "'10' states one figure and no hedge, so it is judged exactly; 'about 10 years' or '10.3 years' would hold"),
    (7, "7", False, "'7' states one figure and no hedge, so it is judged exactly; '10.3 years' would hold"),
    (7, "10.0", False, "'10.0' states 3 figures and no hedge, so it is judged to within 0.05; '10.3 years' would hold"),
    (7, "10.30", False, "'10.30' states 4 figures and no hedge, so it is judged to within 0.005; '10.3 years' would hold"),
    (7, "10.5", True, "'10.5' states 3 figures and a hedge, so it is judged to within 0.1; '10.3 years' would hold"),
    (1, "71.4", False, "'71.4' states 3 figures and no hedge, so it is judged to within 0.05; '72.0 years' would hold"),
    (100, "0.7", False, "'0.7' states one figure and no hedge, so it is judged exactly; 'about 0.7 years' or '0.72 years' would hold"),
    (100, "0.70", True, "'0.70' states 2 figures and a hedge, so it is judged to within 0.01; '0.72 years' would hold"),
    (1000, "0.1", False, "'0.1' states one figure and no hedge, so it is judged exactly; 'about 0.1 years' or '0.072 years' would hold"),
    # the hedged wording is the claim as it was written, zeros and all: 'about 10 years' would be another claim
    (7.15, "10.0", False, "'10.0' states 3 figures and no hedge, so it is judged to within 0.05; 'about 10.0 years' or '10.1 years' would hold"),
)


@pytest.mark.parametrize("rate,written,hedged,sentence", SENTENCES)
def test_the_sentence_word_for_word(rate, written, hedged, sentence):
    r = ask(rate, written, hedged)
    assert r.status == "MISMATCH" and r.detail.endswith(" — " + sentence) and r.detail.count(" — ") == 1
    # the advice follows the band's own account of the refusal and does not stand in for it
    assert r.detail.startswith(f"doubling_years = {72.0 / rate:.2f} years; claimed {float(written):.2f} is outside [")


def test_a_wording_is_asked_at_its_own_window_where_the_exact_forms_are_silent(monkeypatch):
    """Without the optional math extra the exact forms answer nothing and the verdict in doubles stands. A wording is
    still judged at the window its own figures and its own hedge earn, never at the claim's."""
    from concordance.verifiers import mathematics

    def silent(*args, **kwargs):
        return None

    monkeypatch.setattr(mathematics, "_within_exactly", silent)
    monkeypatch.setattr(mathematics, "_close_exactly", silent)
    for rate, written, hedged, sentence in SENTENCES:
        r = ask(rate, written, hedged)
        assert r.status == "MISMATCH" and r.detail.endswith(" — " + sentence), r.detail
    r = ask(1000, "0.3")                                    # '0.1 years' holds at the claim's window and not at its own
    assert r.detail.endswith("so it is judged exactly; '0.072 years' would hold"), r.detail


@pytest.mark.parametrize("spec", (
    {"rate_percent": 7, "claimed_doubling_years": 12},                                                    # no literal
    {"rate_percent": 7, "claimed_doubling_years": 9, "claimed_doubling_years_as_written": "9", "hedged": True},   # a window of 0.5
    {"rate_percent": 7, "claimed_doubling_years": 10, "claimed_doubling_years_as_written": "ten"},        # no literal read
    {"rate_percent": 7, "claimed_doubling_years": 11, "claimed_doubling_years_as_written": "11.5"},       # another number's
))
def test_a_refusal_that_was_given_no_advice_is_given_none(spec):
    r = E.verify_rule_of_72(spec)
    assert r.status == "MISMATCH" and MARK not in r.detail and "would hold" not in r.detail


def test_a_claim_that_holds_is_told_nothing():
    for rate, written, hedged in grid():
        r = ask(rate, written, hedged)
        if r.status == "CONFIRMED":
            assert MARK not in r.detail


def test_the_verdict_the_band_and_the_data_are_the_claims_own():
    """Asking the wordings builds other readings. None of them reaches what is returned."""
    for rate, written, hedged, r, _advice in ADVISED[::7]:
        claimed = float(written)
        assert r.data["claimed_doubling_years"] == claimed and r.data["stated_literal"] == written
        assert r.data["hedged"] is hedged and "settled_exactly" not in r.data
        low, high = r.data["band"]["low"], r.data["band"]["high"]
        assert not low <= claimed <= high and r.data["shared_law"]["form"] == "product_of_powers"
