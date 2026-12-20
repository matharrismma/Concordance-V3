"""A probability sent as it was written is judged to the figures it states (2026-12-06).

Closing the flat floors under the probability checks took away a rounding allowance with them: the share of a normal
curve two deviations below its mean is 0.02275, and a table's 0.0228 fell outside a thousandth of it. The engine
already has one rule for a rounded claim (base.window_for): the claim arrives with the text it was written in
(`claimed_literal`, and `hedged` beside it) and earns half a unit in its last stated place, twice that after a hedge
word, and nothing at all for one figure with no hedge. The nine probability checks that take a number now read it:
expected_value, variance, binomial, binomial_mean, normal_cdf, normal_within_std, poisson, conditional and bayes.

What is pinned here:
  * a rounded value sent as written is confirmed, and the same figures one unit off are refused;
  * more figures stated is a narrower window ("0.6830" is refused where "0.683" is confirmed);
  * a literal that is not the number claimed, or that cannot be read, never widens a window and can narrow it;
  * a bare number, with no literal, is judged to the check's share exactly as before, and its reply does not move;
  * a claim stated in figures is judged against the value's own nearest double, since it can state more figures than
    the double a check has always computed is right to;
  * low on a normal curve the check allows for its own rounding, says so in the reply, and still refuses a claim
    that is plainly off;
  * under the smallest double that keeps its figures a claim in figures gets an error and never a verdict;
  * against a value of nought only a claim of nought is confirmed.

THE TRUTH IS WORKED APART FROM THE CHECKS, as in test_no_flat_floor_under_a_probability.py, whose cases and series
this file borrows: ratios of whole numbers from the figures as written, and series summed to forty figures. The
window a literal earns is worked here from its digits, and never asked of the rule under test.
"""
from __future__ import annotations

import decimal
import math
import random
import sys
from decimal import Decimal
from fractions import Fraction

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import probability as P
from test_no_flat_floor_under_a_probability import CHECKS as EIGHT, FAMILY as EIGHT_FAMILIES
from test_no_flat_floor_under_a_probability import below, carried, of, poisson, within

EPS = Fraction(sys.float_info.epsilon)
SMALLEST_NORMAL = Fraction(sys.float_info.min)          # under it, doubles are 5e-324 apart whatever their size
FINER = "under the smallest double that keeps its figures"
STATED = ("stated_literal", "stated_sigfigs", "stated_window", "rule")

# name: the function, the claim's field, the share a bare number is judged to, the name of the value in the reply
CHECKS = {name: (row[0], row[1], row[2], row[4]) for name, row in EIGHT.items()}
CHECKS["bayes"] = (P.verify_bayes, "claimed_p_a_given_b", Fraction(1, 1000), "p_a_given_b")
NINE = sorted(CHECKS)


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def _bayes(rng):
    if rng.random() < 0.6:                                # a screening test: a rare condition, a fair test
        q = rng.randint(2, 6)
        pa = Fraction(rng.randint(1, 99), 10 ** (q + 1))
        pba, pbna = Fraction(rng.randint(500, 1000), 1000), Fraction(rng.randint(1, 200), 1000)
    else:
        pa, pba, pbna = (Fraction(rng.randint(0, 10 ** p), 10 ** p)
                         for p in (rng.randint(1, 4), rng.randint(1, 3), rng.randint(1, 3)))
    under = pba * pa + pbna * (1 - pa)
    if under == 0:
        return _bayes(rng)
    return {"p_a": of(pa), "p_b_given_a": of(pba), "p_b_given_not_a": of(pbna)}, pba * pa / under


def _bayes_family(seed, size=120):
    rng = random.Random(seed)
    return [_bayes(rng) for _ in range(size)]


FAMILY = dict(EIGHT_FAMILIES, bayes=_bayes_family(61202629))


def ask(name, packet, literal=None, hedged=None, claim=None, **more):
    """The check's reply to a claim. With a literal the number claimed is the literal's own, unless `claim` says
    otherwise; with none, `claim` is a bare number."""
    fn, key = CHECKS[name][:2]
    spec = dict(packet, **{key: float(literal) if claim is None else claim}, **more)
    if literal is not None:
        spec["claimed_literal"] = literal
    if hedged is not None:
        spec["hedged"] = hedged
    return fn(spec)


def whole(r):
    return r.status, r.detail, r.data


def derive(pv):
    return verify_derivation([{"id": "a", "domain": "probability", "spec": {"PROB_VERIFY": pv}}])["verdict"]


# ── what a literal states, worked from its digits ─────────────────────────────────────
def written(v, figures):
    """v to so many significant figures, ties to even: the whole number its digits write, and the power of ten of
    the last of them."""
    with decimal.localcontext() as c:
        c.prec = 120
        d = Decimal(v.numerator) / Decimal(v.denominator)
        c.prec, c.rounding = figures, decimal.ROUND_HALF_EVEN
        r = +d
        q = r.adjusted() - (figures - 1)
        c.prec = 120
        return int(r.scaleb(-q)), q


def text(m, q):
    digits = str(abs(m))
    point = "." + digits[1:] if len(digits) > 1 else ""
    return ("-" if m < 0 else "") + digits[0] + point + "e" + str(q + len(digits) - 1)


def window(v, m, q, hedged):
    """What the digits m with the last at 10**q earn: (the number they state, the window around the value). Two
    or more figures: half a unit in the last place. A hedge: twice that, and half a unit for one figure. One figure
    with no hedge: the value itself, to a billionth of it."""
    unit, figures = Fraction(10) ** q, len(str(abs(m)))
    if figures >= 2:
        return m * unit, unit if hedged else unit / 2
    return m * unit, unit / 2 if hedged else abs(v) / 10 ** 9


def allowance(name, packet, v):
    """What the check's own doubles can put between the value and the one it judges: eight parts in 2**52 of it;
    and below the mean of a normal curve, 2 z squared parts more (the curve falls that steeply, so the last place of
    z moves the share by that much)."""
    parts = Fraction(8)
    if name == "normal_cdf":
        z = ((Fraction(repr(packet["normal_x"])) - Fraction(repr(packet["normal_mu"])))
             / Fraction(repr(packet["normal_sigma"])))
        if z < 0:
            parts += 2 * z * z
    return parts * EPS * abs(v)


def zone(gap, earned, allowed):
    """TRUE inside the window: must be confirmed. FAR outside it by more than twice the check's own rounding: must be
    refused. NEAR between the two, where doubles cannot tell and either reply stands."""
    if gap <= earned:
        return "TRUE"
    return "FAR" if gap > (earned + 2 * allowed) * (1 + Fraction(1, 10 ** 9)) else "NEAR"


WANT = {"TRUE": "CONFIRMED", "FAR": "MISMATCH"}
FIGURES = (1, 2, 3, 4, 6, 9, 12, 15, 17)


def test_the_digits_are_read_as_written():
    assert written(Fraction(22750131948, 10 ** 12), 3) == (228, -4)
    assert text(228, -4) == "2.28e-2" and float(text(228, -4)) == 0.0228
    assert written(Fraction(1, 6), 4) == (1667, -4) and written(Fraction(5, 2), 1) == (2, 0)      # ties to even
    assert text(7, -5) == "7e-5" and text(-1000, -6) == "-1.000e-3"
    assert window(Fraction(1, 6), 167, -3, False) == (Fraction(167, 1000), Fraction(1, 2000))
    assert window(Fraction(1, 6), 167, -3, True) == (Fraction(167, 1000), Fraction(1, 1000))
    assert window(Fraction(1, 6), 2, -1, True) == (Fraction(1, 5), Fraction(1, 20))
    assert window(Fraction(1, 6), 2, -1, False) == (Fraction(1, 5), Fraction(1, 6 * 10 ** 9))


# ── the rows a reader would try ───────────────────────────────────────────────────────
TWO_DOWN = {"normal_mu": 0, "normal_sigma": 1, "normal_x": -2}
FIVE_FLIPS = {"binomial_n": 5, "binomial_k": 1, "binomial_p": 0.3}
A_SCREEN = {"p_a": 0.01, "p_b_given_a": 0.99, "p_b_given_not_a": 0.05}
NO_EVENTS = {"poisson_lambda": 2, "poisson_k": 0}
A_THIRD = {"p_a_and_b": 0.1, "p_b": 0.3}
THREE_OUTCOMES = {"outcomes": [1, 2, 3], "probabilities": [0.2, 0.3, 0.5]}
SEVEN_TRIALS = {"binomial_n": 7, "binomial_p": 0.3}

TRUTH = {
    "two down": ("normal_cdf", TWO_DOWN, below(Fraction(-2))),
    "one deviation": ("normal_within_std", {"k_std": 1}, within(Fraction(1))),
    "half a deviation": ("normal_within_std", {"k_std": 0.5}, within(Fraction(1, 2))),
    "two deviations": ("normal_within_std", {"k_std": 2}, within(Fraction(2))),
    "three deviations": ("normal_within_std", {"k_std": 3}, within(Fraction(3))),
    "five flips": ("binomial", FIVE_FLIPS, Fraction(36015, 100000)),
    "a screen": ("bayes", A_SCREEN, Fraction(1, 6)),
    "no events": ("poisson", NO_EVENTS, poisson(Fraction(2), 0)),
    "a third": ("conditional", A_THIRD, Fraction(1, 3)),
    "the mean": ("expected_value", THREE_OUTCOMES, Fraction(23, 10)),
    "the spread": ("variance", THREE_OUTCOMES, Fraction(61, 100)),
    "seven trials": ("binomial_mean", SEVEN_TRIALS, Fraction(21, 10)),
}

# which case, the claim as written, a hedge word before it, the reply
ROWS = [
    ("two down", "0.0228", False, "CONFIRMED"), ("two down", "0.0227", False, "MISMATCH"),
    ("two down", "0.023", False, "CONFIRMED"), ("two down", "0.02275", False, "CONFIRMED"),
    ("two down", "0.022750", False, "CONFIRMED"), ("two down", "0.02", False, "MISMATCH"),
    ("two down", "0.02", True, "CONFIRMED"), ("two down", "0.0228", True, "CONFIRMED"),
    ("two down", "0.03", True, "MISMATCH"),
    ("one deviation", "0.68", False, "CONFIRMED"), ("one deviation", "0.683", False, "CONFIRMED"),
    ("one deviation", "0.6827", False, "CONFIRMED"), ("one deviation", "0.6830", False, "MISMATCH"),
    ("one deviation", "0.7", False, "MISMATCH"), ("one deviation", "0.7", True, "CONFIRMED"),
    ("half a deviation", "0.38", False, "CONFIRMED"), ("half a deviation", "0.383", False, "CONFIRMED"),
    ("half a deviation", "0.39", False, "MISMATCH"),
    ("two deviations", "0.95", False, "CONFIRMED"), ("two deviations", "0.954", False, "CONFIRMED"),
    ("two deviations", "0.96", False, "MISMATCH"),
    ("three deviations", "0.997", False, "CONFIRMED"), ("three deviations", "0.9973", False, "CONFIRMED"),
    ("three deviations", "0.998", False, "MISMATCH"),
    ("five flips", "0.36015", False, "CONFIRMED"), ("five flips", "0.360150000000000", False, "CONFIRMED"),
    ("five flips", "0.36", False, "CONFIRMED"), ("five flips", "0.37", False, "MISMATCH"),
    ("five flips", "0.4", False, "MISMATCH"), ("five flips", "0.4", True, "CONFIRMED"),
    ("a screen", "0.167", False, "CONFIRMED"), ("a screen", "0.17", False, "CONFIRMED"),
    ("a screen", "0.1667", False, "CONFIRMED"), ("a screen", "0.166", False, "MISMATCH"),
    ("a screen", "0.2", False, "MISMATCH"), ("a screen", "0.2", True, "CONFIRMED"),
    ("no events", "0.135", False, "CONFIRMED"), ("no events", "0.14", False, "CONFIRMED"),
    ("no events", "0.1353", False, "CONFIRMED"), ("no events", "0.136", False, "MISMATCH"),
    ("a third", "0.33", False, "CONFIRMED"), ("a third", "0.333", False, "CONFIRMED"),
    ("a third", "0.34", False, "MISMATCH"), ("a third", "0.3", False, "MISMATCH"),
    ("a third", "0.3", True, "CONFIRMED"),
    ("the mean", "2.3", False, "CONFIRMED"), ("the mean", "2.30", False, "CONFIRMED"),
    ("the mean", "2.4", False, "MISMATCH"), ("the mean", "2", False, "MISMATCH"), ("the mean", "2", True, "CONFIRMED"),
    ("the spread", "0.61", False, "CONFIRMED"), ("the spread", "0.610", False, "CONFIRMED"),
    ("the spread", "0.62", False, "MISMATCH"), ("the spread", "0.6", False, "MISMATCH"),
    ("the spread", "0.6", True, "CONFIRMED"),
    ("seven trials", "2.1", False, "CONFIRMED"), ("seven trials", "2.10", False, "CONFIRMED"),
    ("seven trials", "2.2", False, "MISMATCH"),
]


def _digits(literal):
    """A plain decimal as (the whole number its significant digits write, the power of ten of the last)."""
    whole_part, _, decimals = literal.partition(".")
    return int(whole_part + decimals), -len(decimals)


@pytest.mark.parametrize("case,literal,hedged,want", ROWS, ids=[f"{r[0]}-{r[1]}{'-hedged' if r[2] else ''}" for r in ROWS])
def test_a_claim_sent_as_written_is_judged_to_the_figures_it_states(case, literal, hedged, want):
    name, packet, v = TRUTH[case]
    m, q = _digits(literal)
    stated, earned = window(v, m, q, hedged)
    assert WANT[zone(abs(stated - v), earned, allowance(name, packet, v))] == want          # the truth, worked apart
    r = ask(name, packet, literal, True if hedged else None)
    assert r.status == want, r.detail
    assert r.data["stated_literal"] == literal and r.data["hedged"] is hedged
    assert r.data["stated_sigfigs"] == len(str(m).rstrip("0") if "." not in literal else str(m))
    assert derive(r_spec(name, packet, literal, hedged)) == {"CONFIRMED": "HOLDS", "MISMATCH": "BROKEN"}[want]


def r_spec(name, packet, literal, hedged):
    spec = dict(packet, **{CHECKS[name][1]: float(literal)}, claimed_literal=literal)
    return dict(spec, hedged=True) if hedged else spec


def test_a_bare_number_is_still_judged_to_the_share_of_the_check():
    """No literal: the claim is a number and nothing says how it was written, so the check's own share stands."""
    for case, bare, with_none, as_written in (("two down", 0.0228, "MISMATCH", "CONFIRMED"),
                                              ("half a deviation", 0.38, "MISMATCH", "CONFIRMED"),
                                              ("a screen", 0.167, "MISMATCH", "CONFIRMED"),
                                              ("no events", 0.135, "MISMATCH", "CONFIRMED"),
                                              ("a third", 0.33, "MISMATCH", "CONFIRMED"),
                                              ("five flips", 0.36, "CONFIRMED", "CONFIRMED"),
                                              ("the mean", 2.3, "CONFIRMED", "CONFIRMED")):
        name, packet, v = TRUTH[case]
        inside = abs(Fraction(repr(bare)) - v) <= CHECKS[name][2] * max(abs(v), Fraction(repr(bare)))
        assert inside is (with_none == "CONFIRMED"), case
        r = ask(name, packet, claim=bare)
        assert r.status == with_none, (case, r.detail)
        assert not [k for k in r.data if k in STATED or k == "hedged"], case
        assert ask(name, packet, repr(bare)).status == as_written, case
        assert derive(dict(packet, **{CHECKS[name][1]: bare})) == ("HOLDS" if inside else "BROKEN"), case


def test_more_figures_stated_is_a_narrower_window():
    one = {"k_std": 1}
    assert ask("normal_within_std", one, claim=0.683).status == "CONFIRMED"         # a bare number: the share
    assert ask("normal_within_std", one, "0.683").status == "CONFIRMED"             # three figures: half a thousandth
    r = ask("normal_within_std", one, "0.6830")                                     # four: it says more than is so
    assert r.status == "MISMATCH" and r.data["stated_window"] == 5e-05
    assert r.detail == "fraction = 0.6827; claimed 0.683 is outside [0.6826, 0.6827] (off by +0.000310508)"
    assert ask("normal_cdf", TWO_DOWN, "0.02275").status == "CONFIRMED"
    assert ask("normal_cdf", TWO_DOWN, "0.022751").status == "MISMATCH"             # 0.0227501 to five figures is 0.022750
    assert ask("normal_cdf", TWO_DOWN, claim=0.022751).status == "CONFIRMED"


def test_the_sentence_keeps_fixed_places_while_they_show_the_window():
    assert ask("normal_cdf", TWO_DOWN, "0.023").detail == "cdf = 0.022750; claim inside [0.022250, 0.023250]"
    assert ask("normal_cdf", TWO_DOWN, "0.0228").detail == "cdf = 0.0227501; claim inside [0.0227001, 0.0228001]"
    assert ask("normal_cdf", TWO_DOWN, "0.0227").detail == (
        "cdf = 0.0227501; claimed 0.0227 is outside [0.0227001, 0.0228001] (off by -5.01319e-05)")
    assert ask("bayes", A_SCREEN, "0.17").detail == "p_a_given_b = 0.166667; claim inside [0.161667, 0.171667]"
    assert ask("conditional", A_THIRD, "0.3", True).detail == "p_a_given_b = 0.333333; claim inside [0.283333, 0.383333]"
    assert ask("normal_within_std", {"k_std": 0.5}, "0.38").detail == "fraction = 0.3829; claim inside [0.3779, 0.3879]"


def test_what_the_claim_earned_is_in_the_record():
    r = ask("normal_cdf", TWO_DOWN, "0.0228")
    assert (r.data["stated_literal"], r.data["stated_sigfigs"], r.data["hedged"], r.data["stated_window"]) == (
        "0.0228", 3, False, 5e-05)
    assert r.data["rule"].startswith("half a unit in the last stated place")
    assert r.data["claimed_cdf"] == 0.0228 and "literal_not_the_claim" not in r.data
    hedged = ask("normal_cdf", TWO_DOWN, "0.0228", True)
    assert (hedged.data["hedged"], hedged.data["stated_window"]) == (True, 0.0001)
    one = ask("normal_cdf", TWO_DOWN, "0.02")
    assert (one.status, one.data["stated_sigfigs"], one.data["stated_window"]) == ("MISMATCH", 1, 0.0)


# ── a seeded family for each check ────────────────────────────────────────────────────
def _usable(name, tiny=False):
    """The cases whose value a double carries. Those above nought and under the smallest normal double are apart:
    a claim in figures about one gets an error (pinned below), so they are left out unless asked for."""
    return [(packet, v) for packet, v in FAMILY[name]
            if carried(name, v) and (tiny or not 0 < abs(v) < SMALLEST_NORMAL)]


@pytest.mark.slow
@pytest.mark.parametrize("name", NINE)
def test_every_claim_stated_in_figures_reads_as_the_truth_says(name):
    """The value written to 1 .. 17 figures, and that writing moved one and two units in its last place, each with a
    hedge and without. Inside what the figures earn: confirmed. Outside it by more than the check's own rounding:
    refused."""
    wrong, asked = [], dict.fromkeys(("TRUE", "FAR", "NEAR"), 0)
    for packet, v in _usable(name, tiny=True):
        if 0 < abs(v) < SMALLEST_NORMAL:
            for figures in FIGURES:
                m, q = written(v, figures)
                for hedged in (None, True):
                    got = ask(name, packet, text(m, q), hedged)
                    if got.status != "ERROR" or FINER not in got.detail:
                        wrong.append((packet, text(m, q), hedged, "under the smallest normal double", got.status))
            continue
        allowed = allowance(name, packet, v)
        if v == 0:
            for literal, hedged, want in (("0", False, "CONFIRMED"), ("0.0", False, "CONFIRMED"),
                                          ("0.00", True, "CONFIRMED"), ("1e-9", False, "MISMATCH"),
                                          ("1e-9", True, "MISMATCH"), ("-1e-12", False, "MISMATCH"),
                                          ("5e-324", False, "MISMATCH"), ("5e-324", True, "MISMATCH"),
                                          ("7e-324", True, "MISMATCH"), ("1.0e-323", True, "MISMATCH")):
                got = ask(name, packet, literal, True if hedged else None)
                asked["TRUE" if want == "CONFIRMED" else "FAR"] += 1
                if got.status != want:
                    wrong.append((packet, literal, hedged, want, got.status, got.detail))
            continue
        for figures in FIGURES:
            m0, q = written(v, figures)
            for step in (0, 1, -1, 2, -2):
                m = m0 + step
                if m == 0:
                    continue
                for hedged in (False, True):
                    stated, earned = window(v, m, q, hedged)
                    kind = zone(abs(stated - v), earned, allowed)
                    asked[kind] += 1
                    got = ask(name, packet, text(m, q), True if hedged else None)
                    if kind in WANT and got.status != WANT[kind]:
                        wrong.append((packet, text(m, q), hedged, kind, got.status, got.detail))
    assert not wrong, (len(wrong), wrong[:4])
    assert asked["TRUE"] >= 1500 and asked["FAR"] >= 3000, asked           # the family asks both ways, at length


@pytest.mark.parametrize("name", NINE)
def test_the_value_written_to_any_number_of_figures_is_confirmed(name):
    """Two figures or seventeen, hedged or not: the value correctly rounded is inside its own half unit. (One figure
    with no hedge earns no window, so it is confirmed only where one figure writes the value whole.)"""
    count = 0
    for packet, v in _usable(name):
        if v == 0:
            continue
        for figures in FIGURES[1:]:
            m, q = written(v, figures)
            for hedged in (None, True):
                r = ask(name, packet, text(m, q), hedged)
                assert r.status == "CONFIRMED", (packet, text(m, q), hedged, r.detail)
                count += 1
        m, q = written(v, 1)
        assert ask(name, packet, text(m, q), True).status == "CONFIRMED", (packet, text(m, q))
        if abs(m * Fraction(10) ** q - v) * 10 ** 6 > abs(v):            # one figure does not write it
            assert ask(name, packet, text(m, q)).status == "MISMATCH", (packet, text(m, q))
    assert count >= 800, count


@pytest.mark.parametrize("name", NINE)
def test_a_literal_that_is_not_the_number_claimed_can_only_narrow(name):
    """The claim is half the check's share off the value: a bare number, it is confirmed. Sent beside a literal that
    states some other number, it keeps the share where the literal's figures would earn more, and is held to the
    literal's figures where they earn less. Nothing but the claim's own writing widens its window."""
    share, seen = CHECKS[name][2], dict.fromkeys(("kept", "narrowed"), 0)
    for packet, v in _usable(name):
        if v == 0:
            continue
        claimed = float(v * (1 + share / 2))
        c = Fraction(claimed)
        allowed = allowance(name, packet, v)
        for figures in (2, 12):
            m, q = written(v, figures)
            stated, earned = window(v, m, q, False)
            if abs(stated - c) * 10 ** 6 <= abs(c):                       # it is the number claimed after all
                continue
            kind = zone(abs(c - v), min(share * max(abs(v), abs(c)), earned), allowed)
            got = ask(name, packet, text(m, q), claim=claimed)
            if kind in WANT:
                assert got.status == WANT[kind], (packet, text(m, q), claimed, got.detail)
                seen["kept" if kind == "TRUE" else "narrowed"] += 1
            assert got.data["literal_not_the_claim"] is True
            assert ask(name, packet, claim=claimed).status == "CONFIRMED", (packet, claimed)
    assert seen["kept"] >= 60 and seen["narrowed"] >= 60, seen


def test_a_hedged_literal_for_some_other_number_does_not_widen_the_window():
    # "about 0.02" would earn half a hundredth if 0.02 were the claim. The claim is 0.0228, and stays outside its share.
    r = ask("normal_cdf", TWO_DOWN, "0.02", True, claim=0.0228)
    assert r.status == "MISMATCH" and r.data["literal_not_the_claim"] is True and r.data["literal_asked"] == 0.005
    assert ask("normal_cdf", TWO_DOWN, "0.02", True).status == "CONFIRMED"
    r = ask("bayes", A_SCREEN, "0.2", True, claim=0.18)
    assert r.status == "MISMATCH" and r.data["literal_not_the_claim"] is True
    assert ask("bayes", A_SCREEN, "0.2", True).status == "CONFIRMED"


def test_a_literal_that_cannot_be_read_holds_the_claim_to_the_value_itself():
    for unread in ("2.28%", "n/a", "about a fortieth"):
        assert ask("normal_cdf", TWO_DOWN, unread, claim=0.0228).status == "MISMATCH", unread
        r = ask("normal_cdf", TWO_DOWN, unread, claim=0.022751)           # inside the share, and confirmed bare
        assert r.status == "MISMATCH" and r.data["stated_sigfigs"] is None, unread
        assert ask("normal_cdf", TWO_DOWN, unread, claim=float(below(Fraction(-2)))).status == "CONFIRMED", unread
    assert ask("normal_cdf", TWO_DOWN, claim=0.022751).status == "CONFIRMED"


@pytest.mark.parametrize("name", NINE)
def test_a_hedge_that_is_no_true_or_false_gets_an_error_and_never_a_verdict(name):
    packet, v = next((p, v) for p, v in _usable(name) if v != 0)
    literal = text(*written(v, 3))
    assert ask(name, packet, literal).status == "CONFIRMED"
    for hedge in ("maybe", 1, 0, 2.0, [], {"about": True}):
        r = ask(name, packet, literal, hedge)
        assert r.status == "ERROR" and "hedged must be true or false" in r.detail, (hedge, r.detail)
    for hedge, read in ((True, True), (False, False), ("yes", True), ("no", False), ("true", True), ("False", False)):
        r = ask(name, packet, literal, hedge)
        assert r.status == "CONFIRMED" and r.data["hedged"] is read, hedge
    spec = dict(packet, **{CHECKS[name][1]: float(literal)}, claimed_literal=literal, hedged="maybe")
    assert derive(spec) == "SYSTEM_ERROR"
    assert ask(name, packet, claim=float(v), hedged="maybe").status == "CONFIRMED"           # no literal: not read


@pytest.mark.parametrize("name", NINE)
def test_an_empty_literal_is_no_literal_and_the_reply_is_the_bare_one(name):
    for packet, v in _usable(name)[:40]:
        for claim in (float(v), float(v * (1 + CHECKS[name][2] * 3)), 0.0):
            bare = whole(ask(name, packet, claim=claim))
            assert whole(ask(name, packet, claim=claim, claimed_literal="")) == bare
            assert whole(ask(name, packet, claim=claim, claimed_literal=None)) == bare
            assert whole(ask(name, packet, claim=claim, hedged=True)) == bare
            assert not [k for k in bare[2] or {} if k in STATED or k == "hedged"]


# ── what a claim stated in figures is judged against ──────────────────────────────────
def test_a_claim_stated_in_figures_is_judged_against_the_values_own_double():
    """Five flips, one head, a chance of 0.3 each: 0.36015 exactly. The doubles make it 0.3601499999999999, right to
    a billionth and so kept for a bare number, whose reply does not move. A claim in figures can state sixteen of
    them, so it meets the exact value's nearest double."""
    exact = Fraction(36015, 100000)
    bare = ask("binomial", FIVE_FLIPS, claim=0.36015)
    assert bare.data["actual_probability"] == 0.3601499999999999 != float(exact)
    assert bare.detail == "probability = 0.36015; claim inside [0.35979, 0.36051]"
    r = ask("binomial", FIVE_FLIPS, "0.36015")
    assert r.data["actual_probability"] == float(exact) == 0.36015
    assert r.detail == "probability = 0.36015; claim inside [0.360145, 0.360155]"
    assert ask("conditional", A_THIRD, "0.333").data["actual_p_a_given_b"] == float(Fraction(1, 3)) != 0.1 / 0.3
    assert ask("conditional", A_THIRD, claim=0.333).data["actual_p_a_given_b"] == 0.1 / 0.3
    assert ask("binomial_mean", {"binomial_n": 3, "binomial_p": 0.1}, "0.3").data["actual_mean"] == 0.3 != 3 * 0.1
    assert ask("binomial_mean", {"binomial_n": 3, "binomial_p": 0.1}, claim=0.3).data["actual_mean"] == 3 * 0.1
    xs, ps = [0.1, 0.2, 0.7], [0.3, 0.3, 0.4]
    mean = sum(x * q for x, q in zip(xs, ps))
    assert ask("expected_value", {"outcomes": xs, "probabilities": ps}, "0.37").data["actual_expected_value"] == 0.37
    spread = sum(q * (x - mean) ** 2 for x, q in zip(xs, ps))
    assert spread != 0.0741
    assert ask("variance", {"outcomes": xs, "probabilities": ps}, "0.0741").data["actual_variance"] == 0.0741
    assert ask("variance", {"outcomes": xs, "probabilities": ps}, claim=0.0741).data["actual_variance"] == spread
    assert ask("bayes", A_SCREEN, "0.167").data["actual_p_a_given_b"] == float(Fraction(1, 6))
    stake = {"outcomes": [3, 0.1], "probabilities": [0.1, 0.9]}                       # 0.39 exactly
    assert 3 * 0.1 + 0.1 * 0.9 == 0.39000000000000007 != 0.39
    assert ask("expected_value", stake, "0.39").data["actual_expected_value"] == 0.39
    assert ask("expected_value", stake, claim=0.39).data["actual_expected_value"] == 0.39000000000000007
    three_events = {"poisson_lambda": 1.5, "poisson_k": 3}
    kept = math.exp(-1.5) * (1.5 ** 3) / math.factorial(3)
    assert ask("poisson", three_events, "0.1255").data["actual_probability"] == float(poisson(Fraction(3, 2), 3))
    assert ask("poisson", three_events, claim=0.1255).data["actual_probability"] == kept
    one = ask("normal_within_std", {"k_std": 1}, "0.683").data["actual_fraction"]
    assert one == math.erf(1 / math.sqrt(2.0)) and abs(Fraction(one) - within(Fraction(1))) < 4 * EPS


def test_where_the_kept_double_has_lost_figures_a_claim_in_figures_is_not_refused_for_it():
    """Three to five deviations down, half of one plus the error function subtracts two numbers close to one and
    keeps twelve figures or so: right to a billionth, so it is the double a bare number meets. A claim true to
    fifteen figures would be refused against it."""
    lost = 0
    for hundredths in range(-560, -340, 7):
        z = Fraction(hundredths, 100)
        packet = {"normal_mu": 0, "normal_sigma": 1, "normal_x": float(z)}
        v = below(z)
        kept = ask("normal_cdf", packet, claim=float(v)).data["actual_cdf"]
        assert abs(Fraction(kept) - v) * 10 ** 9 < v
        lost += abs(Fraction(kept) - v) > 100 * EPS * v
        for figures in (12, 15, 17):
            m, q = written(v, figures)
            r = ask("normal_cdf", packet, text(m, q))
            assert r.status == "CONFIRMED", (float(z), figures, r.detail)
            assert abs(Fraction(r.data["actual_cdf"]) - v) <= (8 + 2 * z * z) * EPS * v
        m, q = written(v, 12)
        assert ask("normal_cdf", packet, text(m + 2, q)).status == "MISMATCH", float(z)
        assert ask("normal_cdf", packet, text(m - 2, q)).status == "MISMATCH", float(z)
    assert lost >= 8, lost                      # the kept double is off by more than a hundred parts in 2**52 in most


FAR_DOWN = [Fraction(n, 100) for n in (-600, -850, -1203, -1777, -2291, -2646, -3158, -3731)]


@pytest.mark.parametrize("z", FAR_DOWN, ids=[str(float(z)) for z in FAR_DOWN])
def test_far_down_a_normal_curve_true_figures_are_confirmed_and_a_wrong_one_is_refused(z):
    """The curve falls so steeply out here that the last place of z moves the share by z squared parts in 2**52, and
    the check allows itself that. A claim true to fifteen and seventeen figures is confirmed; one wrong in its ninth
    figure is refused."""
    packet = {"normal_mu": 0, "normal_sigma": 1, "normal_x": float(z)}
    v = below(z)
    for figures in (2, 6, 12, 15, 17):
        m, q = written(v, figures)
        for hedged in (None, True):
            r = ask("normal_cdf", packet, text(m, q), hedged)
            assert r.status == "CONFIRMED", (figures, hedged, r.detail)
    m, q = written(v, 9)
    for step in (2, -2, 5, -5):
        assert ask("normal_cdf", packet, text(m + step, q)).status == "MISMATCH", step
    assert ask("normal_cdf", packet, claim=float(v)).status == "CONFIRMED"


def test_above_the_mean_the_check_allows_itself_eight_parts_and_no_more():
    """Up there the share is close to one and nothing is steep: sixteen figures of it are confirmed, and the same
    figures moved by 85 in the last place (about forty parts in 2**52) are refused."""
    for z in (Fraction(1, 2), Fraction(3), Fraction(6), Fraction(8)):
        packet = {"normal_mu": 0, "normal_sigma": 1, "normal_x": float(z)}
        v = below(z)
        m, q = written(v, 16)
        assert ask("normal_cdf", packet, text(m, q)).status == "CONFIRMED", float(z)
        assert ask("normal_cdf", packet, text(m + 85, q)).status == "MISMATCH", float(z)
        assert ask("normal_cdf", packet, text(m - 85, q)).status == "MISMATCH", float(z)


def test_the_allowance_far_down_the_curve_is_said_in_the_reply():
    """Where a claim is held by the check's own rounding and not by its figures, the reply says so."""
    said = 0
    for z in FAR_DOWN:
        packet = {"normal_mu": 0, "normal_sigma": 1, "normal_x": float(z)}
        v = below(z)
        r = ask("normal_cdf", packet, text(*written(v, 17)))
        assert r.status == "CONFIRMED"
        if "rounding_allowance" in r.data:
            said += 1
            assert "allowed for the engine's own rounding" in r.detail
            assert r.data["rounding_allowance"] <= float((8 + 2 * z * z) * EPS * v) * 1.001
    assert said >= 1


# ── under the smallest double that keeps its figures, and at nought ───────────────────
A_LONG_WAIT = {"poisson_lambda": 2.35, "poisson_k": 206}                # about 4.69e-314
SIXTEEN_STEPS = {"binomial_n": 1070, "binomial_k": 1070, "binomial_p": 0.5}         # 2 ** -1070, sixteen times 5e-324


def test_under_the_smallest_normal_double_a_claim_in_figures_gets_an_error_and_never_a_verdict():
    """Doubles this small are 5e-324 apart whatever their size: they keep ten figures here and one or two further
    down. A claim true to twelve figures names a double a step from the value's own, and a false one can name the
    value's own, so no allowance for the doubles sorts them. The check gives no verdict on a claim in figures. A bare
    number is judged to the share, as it always was."""
    v = poisson(Fraction(235, 100), 206)
    assert 0 < v < SMALLEST_NORMAL
    assert ask("poisson", A_LONG_WAIT, claim=float(v)).status == "CONFIRMED"
    assert ask("poisson", A_LONG_WAIT, claim=float(2 * v)).status == "MISMATCH"
    for figures in (1, 2, 4, 8, 12, 15):
        m, q = written(v, figures)
        for step in (0, 1, -2):
            for hedged in (None, True):
                r = ask("poisson", A_LONG_WAIT, text(m + step, q), hedged)
                assert r.status == "ERROR" and FINER in r.detail, (figures, step, hedged, r.detail)
    assert derive(dict(A_LONG_WAIT, claimed_poisson_probability=4.69e-314, claimed_literal="4.69e-314")) == "SYSTEM_ERROR"
    assert derive(dict(A_LONG_WAIT, claimed_poisson_probability=float(v))) == "HOLDS"
    # sixteen steps exactly: "8.9e-323" is eighteen, an eighth too many, and two steps were once allowed for
    assert ask("binomial", SIXTEEN_STEPS, claim=2.0 ** -1070).status == "CONFIRMED"
    assert ask("binomial", SIXTEEN_STEPS, claim=8.9e-323).status == "MISMATCH"
    for literal in ("8.9e-323", "7.9e-323", "8e-323"):
        for hedged in (None, True):
            r = ask("binomial", SIXTEEN_STEPS, literal, hedged)
            assert r.status == "ERROR" and FINER in r.detail, (literal, hedged, r.detail)


def test_the_line_is_the_smallest_normal_double_itself():
    """2 ** -1022 is the smallest double that keeps all its figures, and a claim in figures about it is judged.
    Half of it is the first that does not, and a claim in figures about that gets the error."""
    at = {"binomial_n": 1022, "binomial_k": 1022, "binomial_p": 0.5}
    assert Fraction(1, 2 ** 1022) == SMALLEST_NORMAL
    assert ask("binomial", at, "2.2e-308").status == "CONFIRMED"
    assert ask("binomial", at, "2.225073858507e-308").status == "CONFIRMED"
    assert ask("binomial", at, "2.3e-308").status == "MISMATCH"
    assert ask("binomial", at, "2.225073858509e-308").status == "MISMATCH"
    under = {"binomial_n": 1023, "binomial_k": 1023, "binomial_p": 0.5}
    assert ask("binomial", under, claim=2.0 ** -1023).status == "CONFIRMED"
    for literal in ("1.1e-308", "1.11253692925e-308", "1.2e-308"):
        r = ask("binomial", under, literal)
        assert r.status == "ERROR" and FINER in r.detail, (literal, r.detail)


def test_just_above_the_smallest_normal_double_a_claim_in_figures_is_judged():
    packet = {"binomial_n": 1000, "binomial_k": 1000, "binomial_p": 0.5}             # 0.5 ** 1000, about 9.33e-302
    v = Fraction(1, 2 ** 1000)
    assert v > SMALLEST_NORMAL
    for figures in (2, 6, 12, 15):
        m, q = written(v, figures)
        assert ask("binomial", packet, text(m, q)).status == "CONFIRMED", figures
    m, q = written(v, 12)
    assert ask("binomial", packet, text(m + 2, q)).status == "MISMATCH"
    assert ask("binomial", packet, text(m - 2, q)).status == "MISMATCH"


CANNOT_HAPPEN = {"binomial_n": 5, "binomial_k": 1, "binomial_p": 0}     # one head in five flips of a coin with none


def test_against_a_value_of_nought_only_a_claim_of_nought_is_confirmed():
    """Nothing a claim states reaches from itself to nought: "about 1" is 0.5 to 1.5, and what a literal earns is
    never more than half the number it states. Pinned down to the last doubles, where half a unit is no double."""
    for literal, hedged in (("0", None), ("0.0", None), ("0.000", None), ("0", True), ("0.00", True)):
        assert ask("binomial", CANNOT_HAPPEN, literal, hedged).status == "CONFIRMED", (literal, hedged)
    for literal in ("5e-324", "7e-324", "1e-323", "1.0e-323", "3e-310", "1e-300", "1e-9", "0.01", "1", "-5e-324"):
        for hedged in (None, True):
            r = ask("binomial", CANNOT_HAPPEN, literal, hedged)
            assert r.status == "MISMATCH", (literal, hedged, r.detail)
    assert ask("binomial", CANNOT_HAPPEN, "0.00", True).detail == "probability = 0; claim inside [-0.005, 0.005]"
    for name, packet in (("expected_value", {"outcomes": [0.3, -0.1], "probabilities": [0.25, 0.75]}),
                         ("poisson", {"poisson_lambda": 0, "poisson_k": 3}),
                         ("conditional", {"p_a_and_b": 0, "p_b": 0.5}),
                         ("bayes", {"p_a": 0, "p_b_given_a": 0.5, "p_b_given_not_a": 0.5})):
        assert ask(name, packet, "0").status == "CONFIRMED", name
        assert ask(name, packet, "5e-324", True).status == "MISMATCH", name
        assert ask(name, packet, "1e-12", True).status == "MISMATCH", name


# ── the checks this does not reach ────────────────────────────────────────────────────
def test_the_check_that_takes_a_yes_or_no_does_not_read_a_literal():
    for pab, claimed in ((0.2, True), (0.2, False), (0.21, True), (0.21, False)):
        spec = {"p_a": 0.5, "p_b": 0.4, "p_a_and_b": pab, "claimed_independent": claimed}
        assert whole(P.verify_independence(dict(spec, claimed_literal="0.2", hedged=True))) == whole(
            P.verify_independence(spec))


def test_through_the_dispatcher_each_claim_is_judged_by_its_own_figures():
    """One packet, two claims, one literal: the literal is the mean's own writing, so it sets the mean's window; it is
    not the variance's number, so there it can only narrow."""
    spec = dict(THREE_OUTCOMES, claimed_expected_value=2.3, claimed_variance=0.61, claimed_literal="2.3")
    mean, spread = P.run({"PROB_VERIFY": spec})
    assert (mean.status, mean.data["stated_window"]) == ("CONFIRMED", 0.05)
    assert (spread.status, spread.data["literal_not_the_claim"]) == ("CONFIRMED", True)
    spec = dict(THREE_OUTCOMES, claimed_expected_value=2.3, claimed_variance=0.61003, claimed_literal="2.300000")
    mean, spread = P.run({"PROB_VERIFY": spec})
    assert mean.status == "CONFIRMED"
    assert spread.status == "MISMATCH"                                    # inside its share, outside the literal's figures
    assert P.verify_variance(dict(THREE_OUTCOMES, claimed_variance=0.61003)).status == "CONFIRMED"
    assert derive(dict(TWO_DOWN, claimed_normal_cdf=0.0228, claimed_literal="0.0228")) == "HOLDS"
    assert derive(dict(TWO_DOWN, claimed_normal_cdf=0.0228)) == "BROKEN"
    assert derive(dict(TWO_DOWN, claimed_normal_cdf=0.0227, claimed_literal="0.0227")) == "BROKEN"
    assert derive(dict(TWO_DOWN, claimed_normal_cdf=0.02, claimed_literal="0.02")) == "BROKEN"
    assert derive(dict(TWO_DOWN, claimed_normal_cdf=0.02, claimed_literal="0.02", hedged=True)) == "HOLDS"
