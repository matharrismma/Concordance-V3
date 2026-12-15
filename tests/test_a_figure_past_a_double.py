"""A stated figure past a double states no window, and the record's yes or no is a plain one (2026-12-06).

Two faults in the code every check shares, found while four music checks were measured.

ONE. A claim may ride with the text of its number as the person wrote it ("claimed_literal": "9.81"), and the window
it is judged in is read from that text: half a unit in the last stated place. For a place past 1e308 that half unit is
no double. `10.0 ** 309` raises OverflowError, and an exponent of thousands of digits raises ValueError before that, so
every check that reads a stated literal raised with it and the caller got SYSTEM_ERROR over a literal the check had no
need of. Measured over the 23 readers in tests/test_stated_window.py, nine literals, hedged and not: 202 of 414 replies
were a raised exception. Such a literal now states no window, as a literal that is not read states none, and so it can
only narrow: the claim is judged exactly. Handing back half a unit of infinity was the other way to stop the raise,
and it is refused below: "about 0e400" is nought with a hedge, a hedge grants a one-figure claim half a unit in its
last place, and half a unit in the 400th place holds every number there is.

TWO. band() and bound() recorded `inside` as whatever the comparison gave. A check that works in numpy (statistics,
through scipy) hands in numpy's numbers, the comparison is then numpy's own yes or no, and the record of a verdict is
written as JSON, which has no such thing. 84 of the benchmark's 1,796 cases, each a p-value check, could not be sealed
at all. `inside` is now a plain true or false. The stand-in number below answers as numpy's does, so nothing here asks
that numpy be installed; tests/test_seal_portability.py seals the statistics cases themselves.
"""
from __future__ import annotations

import json

import pytest

from concordance_core.verifiers import base as B
from concordance_core.verifiers import mathematics, run_for_domain
from concordance_core.verifiers import probability as P
from test_stated_window import CALLERS, IDS, verdict

LONG = "9" * 5000                         # an exponent of 5,000 digits: a whole number is read to 4,300 and no further

# the literal; its figures and the power of ten of its last stated place; its figures and half a unit in that place
PLACES = [
    ("1e308", (1, 308), (1, 5e307)),
    ("1.5e309", (2, 308), (2, 5e307)),
    ("1e-400", (1, -400), (1, 0.0)),
    ("1e309", (1, 309), None),
    ("1.5e310", (2, 309), None),
    ("1e400", (1, 400), None),
    ("0e400", (1, 400), None),
    ("0.0e400", (1, 399), None),
    ("1" + "0" * 400, (1, 400), None),
    ("1e" + LONG, None, None),
    ("1.5e+" + LONG, None, None),
    ("1e-" + LONG, None, None),
]
PAST = [lit for lit, _place, half in PLACES if half is None]
NOT_READ = "abc"                          # the control: a literal that is no number at all


def short(lit):
    return lit if len(lit) < 24 else f"{lit[:6]}... of {len(lit)} characters"


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


@pytest.mark.parametrize("lit, place, half", PLACES, ids=[short(row[0]) for row in PLACES])
def test_the_place_is_read_from_the_text_and_half_a_unit_only_where_a_double_holds_it(lit, place, half):
    assert B.stated_place(lit) == place
    assert B.stated_precision(lit) == half


@pytest.mark.parametrize("lit", PAST, ids=[short(lit) for lit in PAST])
def test_a_figure_past_a_double_states_no_window_and_can_only_narrow(lit):
    assert B.stated_tolerance_abs(lit) is None and B.stated_tolerance_abs(lit, 1000.0) is None
    for hedged in (False, True):
        assert B.stated_window(lit, hedged) is None and B.stated_window(lit, hedged, 1000.0) is None
        threshold, info = B.window_for({"as_written": lit, "hedged": hedged}, "as_written", 0.5, 1.0, 1.5, claimed=1.5)
        assert threshold == 1e-9 * 1.5                       # a billionth of the value, where the check's own was 0.5
        assert info["literal_not_the_claim"] is True and info["hedged"] is False
        assert info["stated_window"] == 0.0 and info["stated_sigfigs"] is None
        assert info == B.window_for({"as_written": NOT_READ, "hedged": hedged}, "as_written", 0.5, 1.0, 1.5,
                                    claimed=1.5)[1] | {"stated_literal": lit}


@pytest.mark.parametrize("lit", ["0e400", "0.0e400", "0e" + LONG])
def test_a_hedged_nought_past_a_double_earns_no_window(lit):
    threshold, info = B.window_for({"as_written": lit, "hedged": True}, "as_written", 0.5, 1.0, 1.5, claimed=0.0)
    assert threshold == 1e-9 * 1.5 and info["stated_window"] == 0.0
    ask = {"probabilities": [0.5, 0.5], "claimed_expected_value": 0, "claimed_literal": lit, "hedged": True}
    assert P.verify_expected_value(dict(ask, outcomes=[1, 2])).status == "MISMATCH"       # the value is 1.5
    assert P.verify_expected_value(dict(ask, outcomes=[1, -1])).status == "CONFIRMED"     # the value is nought


def replies(make, claim, key, lit, **more):
    """What a reader replies, asked as the engine asks it and with no limit on how long a text may be (the engine
    turns a text of thousands of characters away before any check sees it). The reply is compared and not what is
    recorded beside it, which is each reader's own: finance and labor read the leading number of a sum of money and
    never saw the exponent, and the reader of a number with a unit records nothing about a text with neither."""
    domain, spec = make(claim, **{key: lit, **more})
    if domain == "mathematics":
        results = [getattr(mathematics, "verify_" + spec["mode"])(spec["params"])]
    else:
        results = run_for_domain(domain, spec)
    return [r.status for r in results]


@pytest.mark.parametrize("name, make, key, good, false, foreign", CALLERS, ids=IDS)
def test_every_reader_takes_it_as_it_takes_a_literal_that_is_not_read(name, make, key, good, false, foreign):
    for claim in (good[0], false[0]):
        for more in ({}, {"hedged": True}):
            want = replies(make, claim, key, NOT_READ, **more)
            assert want and "ERROR" not in want
            for lit in PAST:
                assert replies(make, claim, key, lit, **more) == want, short(lit)


@pytest.mark.parametrize("name, make, key, good, false, foreign", CALLERS, ids=IDS)
def test_and_through_the_engine_the_verdict_is_the_one_that_literal_gets(name, make, key, good, false, foreign):
    for more in ({}, {"hedged": True}):
        want = verdict(*make(good[0], **{key: NOT_READ, **more}))
        # never SYSTEM_ERROR, which is what a raise became. The rule's row is at 8% (test_stated_window.rule72_at_8):
        # judged exactly, 9.0 is the rule's value and not the doubling time compounding once a period, 9.006, so since
        # 2026-12-06 there is no verdict (verifiers.base.held_in_range)
        assert want in ("HOLDS", "BROKEN") or (name == "economics" and want == "INCOMPLETE"), want
        for lit in ("1e309", "0e400"):
            assert verdict(*make(good[0], **{key: lit, **more})) == want, lit


class Answer:
    """A yes or no that is not Python's own, as numpy's is not."""

    def __init__(self, yes):
        self.yes = bool(yes)

    def __bool__(self):
        return self.yes


class Number(float):
    """A number that answers a comparison with its own kind of yes or no and hands its own kind back from a sum or a
    difference, as numpy's float64 does."""

    def __le__(self, other):
        return Answer(float(self) <= float(other))

    def __ge__(self, other):
        return Answer(float(self) >= float(other))

    def __add__(self, other):
        return Number(float(self) + float(other))

    __radd__ = __add__

    def __sub__(self, other):
        return Number(float(self) - float(other))

    def __rsub__(self, other):
        return Number(float(other) - float(self))


def test_the_stand_in_answers_as_numpy_does():
    low, high = Number(1.5) - 0.25, Number(1.5) + 0.25
    assert type(low) is Number and type(high) is Number
    assert type(low <= 1.5) is Answer and type(1.5 <= high) is Answer and type(low <= 1.5 <= high) is Answer
    with pytest.raises(TypeError):
        json.dumps({"inside": low <= 1.5 <= high})


@pytest.mark.parametrize("claimed, status", [(1.5, "CONFIRMED"), (1.75, "CONFIRMED"), (2.5, "MISMATCH")])
def test_band_records_a_plain_yes_or_no(claimed, status):
    for actual, claim in ((Number(1.5), claimed), (1.5, Number(claimed)), (Number(1.5), Number(claimed))):
        r = B.band("t", actual, claim, 0.25)
        assert r.status == status
        assert r.data["band"]["inside"] is (status == "CONFIRMED")
        assert json.loads(json.dumps(r.data))["band"]["inside"] is (status == "CONFIRMED")


@pytest.mark.parametrize("kind, value, status", [("min", 3.0, "CONFIRMED"), ("min", 1.0, "MISMATCH"),
                                                 ("max", 1.0, "CONFIRMED"), ("max", 3.0, "MISMATCH")])
def test_bound_records_a_plain_yes_or_no(kind, value, status):
    for v, limit in ((Number(value), 2.0), (value, Number(2.0)), (Number(value), Number(2.0))):
        r = B.bound("t", v, limit, kind)
        assert r.status == status
        assert r.data["band"]["inside"] is (status == "CONFIRMED")
        assert json.loads(json.dumps(r.data))["band"]["inside"] is (status == "CONFIRMED")
