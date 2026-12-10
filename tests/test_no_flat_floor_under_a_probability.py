"""No flat floor under a probability: the nine checks beside probability.bayes (2026-12-06).

Each judged a claim within the larger of a flat floor and a share of the larger of the value and the claim. Under the
floor every value was confirmed as nought, as twice itself and with its sign turned: thirty heads in thirty fair flips
"has a chance of 0", two events of one in a hundred each that never happen together "are independent". The window is
now the share alone.

THE TRUTH HERE IS WORKED APART FROM THE CHECKS. Where the value is a ratio of whole numbers (an expected value, a
variance, a binomial chance, a mean, a conditional chance, a product) it is that ratio, from the figures as written.
Where it is not (a Poisson chance, a share of the normal curve) it is a series summed here to forty figures. Nothing
below calls math.erf, math.erfc or math.exp to say what is true.

Pinned beside it, the second road to the same false confirmation. Doubles lose a value on the way: outcomes that
cancel leave a remainder, a power falls under about 1e-308 and comes out as nought, and nought is then confirmed by a
claim of nought. Each check now works the value exactly or to 50 figures beside its doubles. The double it always
computed stands wherever it holds the value to a billionth of it (so the reply there is the old one); the value's own
double stands in where it does not; and where no double holds the value the check gives an error, never a verdict.
"""
from __future__ import annotations

import collections
import decimal
import math
import random
import sys
from decimal import Decimal
from fractions import Fraction

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import probability as P

PAST = "is past what this check can hold"

# name: the function, the claim's field, the share its window is, the flat floor it had (no test below may need
# it), the name of the value in the reply
CHECKS = {
    "expected_value": (P.verify_expected_value, "claimed_expected_value", Fraction(1, 10 ** 4), 1e-6, "expected_value"),
    "variance": (P.verify_variance, "claimed_variance", Fraction(1, 10 ** 4), 1e-6, "variance"),
    "binomial": (P.verify_binomial_probability, "claimed_binomial_probability", Fraction(1, 1000), 1e-6, "probability"),
    "binomial_mean": (P.verify_binomial_mean, "claimed_binomial_mean", Fraction(1, 10 ** 4), 1e-6, "mean"),
    "normal_cdf": (P.verify_normal_cdf, "claimed_normal_cdf", Fraction(1, 1000), 1e-4, "cdf"),
    "normal_within_std": (P.verify_normal_within_std, "claimed_normal_within_std", Fraction(5, 1000), 5e-3, "fraction"),
    "poisson": (P.verify_poisson_probability, "claimed_poisson_probability", Fraction(1, 1000), 1e-5, "probability"),
    "conditional": (P.verify_conditional_probability, "claimed_p_a_given_b", Fraction(1, 1000), 1e-4, "p_a_given_b"),
}
THROUGH_THE_C_LIBRARY = ("normal_cdf", "normal_within_std")     # their better working is itself a double


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def ask(name, packet, claim):
    fn, key = CHECKS[name][:2]
    return fn(dict(packet, **{key: claim}))


def derive(pv):
    return verify_derivation([{"id": "a", "domain": "probability", "spec": {"PROB_VERIFY": pv}}])["verdict"]


# ── the truth, worked apart ────────────────────────────────────────────────────────────
def expected(xs, ps):
    return sum(x * p for x, p in zip(xs, ps))


def variance(xs, ps):
    centre = expected(xs, ps)
    return sum(p * (x - centre) ** 2 for x, p in zip(xs, ps))


def binomial(n, k, p):
    return math.comb(n, k) * p ** k * (1 - p) ** (n - k)


def poisson(rate, k, places=80):
    """rate**k / k! over e**rate, the last summed in whole numbers scaled by 10**places until a term is under one."""
    if rate == 0:
        return Fraction(1 if k == 0 else 0)
    unit = 10 ** places
    term = total = unit
    j = 0
    while term:
        j += 1
        term = term * rate.numerator // (rate.denominator * j)
        total += term
    return rate ** k / math.factorial(k) * Fraction(unit, total)


_PI = {}


def pi(prec):
    if prec not in _PI:
        with decimal.localcontext() as c:
            c.prec = prec + 12

            def arctan_of_one_over(n):
                x = Decimal(1) / n
                x2, term, total, k = x * x, x, x, 1
                while abs(term) > Decimal(10) ** -(prec + 10):
                    term, k = -term * x2, k + 2
                    total += term / k
                return total
            _PI[prec] = 16 * arctan_of_one_over(5) - 4 * arctan_of_one_over(239)
    return _PI[prec]


def erf(a, digits):
    """erf(a), a >= 0, by the series whose every term is above nought, so nothing cancels:
    2/sqrt(pi) * exp(-a*a) * the sum of 2**n * a**(2n+1) / (1*3*...*(2n+1))."""
    with decimal.localcontext() as c:
        c.prec = digits + 15
        a = Decimal(a.numerator) / Decimal(a.denominator)
        term = total = a
        n = 0
        while term > total * Decimal(10) ** -(digits + 12):
            n += 1
            term = term * 2 * a * a / (2 * n + 1)
            total += term
        return 2 / pi(digits + 15).sqrt() * (-(a * a)).exp() * total


def _over_root_two(z, digits):
    with decimal.localcontext() as c:
        c.prec = digits + 15
        return Fraction(Decimal(z.numerator) / Decimal(z.denominator) / Decimal(2).sqrt())


def below(z):
    """The share of a normal curve below z deviations from its mean, to forty figures of itself."""
    digits = 45 + (int(float(z * z) / 2 * 0.4343) + 5 if z < 0 else 0)    # the figures 1 - erf gives up in the tail
    e = erf(_over_root_two(abs(z), digits), digits)
    with decimal.localcontext() as c:
        c.prec = digits + 15
        return Fraction((1 + e) / 2 if z >= 0 else (1 - e) / 2)


def within(k):
    """The share of a normal curve within k deviations of its mean, to forty figures of itself."""
    return Fraction(erf(_over_root_two(k, 45), 45))


def test_the_series_give_the_figures_every_table_gives():
    assert abs(below(Fraction(0)) - Fraction(1, 2)) < Fraction(1, 10 ** 40)
    assert f"{float(below(Fraction(196, 100))):.6f}" == "0.975002"
    assert f"{float(below(Fraction(-2))):.6f}" == "0.022750"
    assert f"{float(within(Fraction(1))):.6f}" == "0.682689"
    assert f"{float(within(Fraction(2))):.6f}" == "0.954500"
    assert f"{float(poisson(Fraction(3), 2)):.6f}" == "0.224042"
    assert binomial(10, 5, Fraction(1, 2)) == Fraction(63, 256)
    assert sum(poisson(Fraction(5, 2), k) for k in range(60)) > 1 - Fraction(1, 10 ** 30)


# ── the family: figures as a caller writes them, and what is true of them ─────────────
def of(ratio):
    """A ratio with a power of ten under the line, as the double that writes it."""
    places = 0
    while ratio.denominator != 1:
        ratio, places = ratio * 10, places + 1
    return float(f"{ratio.numerator}e-{places}")


def _share(rng):
    places = rng.randint(1, 6)
    roll = rng.random()
    if roll < 0.05:
        return Fraction(0)
    if roll < 0.1:
        return Fraction(1)
    if roll < 0.4:
        return Fraction(rng.randint(1, 10 ** rng.randint(1, places) - 1), 10 ** places)
    if roll < 0.55:
        return 1 - Fraction(rng.randint(1, 10 ** rng.randint(1, places) - 1), 10 ** places)
    return Fraction(rng.randint(0, 10 ** places), 10 ** places)


def _discrete(rng):
    m, d = rng.randint(2, 6), rng.randint(1, 5)
    cuts = sorted(rng.randint(0, 10 ** d) for _ in range(m - 1))
    ps = [Fraction(b - a, 10 ** d) for a, b in zip([0] + cuts, cuts + [10 ** d])]
    span = 10 ** rng.randint(1, 5)
    xs = [Fraction(rng.randint(-span, span), 10 ** rng.randint(0, 4)) for _ in range(m)]
    style = rng.random()
    if style < 0.25:                         # outcomes moved so they balance: a mean of nought exactly
        xs = [x - expected(xs, ps) for x in xs]
    elif style < 0.4:                        # ... and then a small mean left over
        left = Fraction(rng.randint(1, 99), 10 ** rng.randint(4, 11)) * rng.choice((1, -1))
        xs = [x - expected(xs, ps) + left for x in xs]
    elif style < 0.5:                        # one outcome whatever happens: no spread at all
        xs = [xs[0]] * m
    elif style < 0.65:                       # small outcomes: a small mean and a smaller spread
        xs = [x / 10 ** rng.randint(4, 8) for x in xs]
    return {"outcomes": [of(x) for x in xs], "probabilities": [of(p) for p in ps]}, xs, ps


def _case(name, rng):
    if name in ("expected_value", "variance"):
        packet, xs, ps = _discrete(rng)
        return packet, (expected if name == "expected_value" else variance)(xs, ps)
    if name == "binomial":
        roll = rng.random()
        n = rng.randint(1, 60) if roll < 0.6 else rng.randint(61, 400) if roll < 0.85 else rng.randint(401, 1400)
        p = _share(rng)
        roll = rng.random()
        k = (rng.randint(0, n) if roll < 0.4 else rng.choice((0, n)) if roll < 0.6
             else min(n, max(0, round(n * float(p)) + rng.randint(-2, 2))) if roll < 0.8 else rng.randint(0, min(3, n)))
        return {"binomial_n": n, "binomial_k": k, "binomial_p": of(p)}, binomial(n, k, p)
    if name == "binomial_mean":
        n = rng.choice((1, 2, 5, 10, 100, 1000, 10 ** 6, rng.randint(1, 10 ** 9)))
        p = Fraction(rng.randint(1, 999), 10 ** rng.randint(5, 14)) if rng.random() < 0.5 else _share(rng)
        return {"binomial_n": n, "binomial_p": of(p)}, n * p
    if name == "normal_cdf":
        roll = rng.random()
        z = Fraction(rng.randint(-600, 600) if roll < 0.6 else rng.randint(-950, -300) if roll < 0.85
                     else rng.randint(-3900, -950), 100)
        mu, sigma = ((Fraction(0), Fraction(1)) if rng.random() < 0.5
                     else (Fraction(rng.randint(-10000, 10000), 100), Fraction(rng.randint(1, 5000), 100)))
        return {"normal_mu": of(mu), "normal_sigma": of(sigma), "normal_x": of(mu + z * sigma)}, below(z)
    if name == "normal_within_std":
        roll = rng.random()
        k = (Fraction(rng.randint(1, 600), 100) if roll < 0.4
             else Fraction(rng.randint(1, 999), 10 ** rng.randint(3, 13)) if roll < 0.75
             else Fraction(rng.choice((50, 67, 100, 150, 164, 196, 200, 258, 300)), 100))
        return {"k_std": of(k)}, within(k)
    if name == "poisson":
        roll = rng.random()
        rate = (Fraction(rng.randint(1, 2000), 100) if roll < 0.4
                else Fraction(rng.randint(1, 999), 10 ** rng.randint(3, 7)) if roll < 0.6
                else Fraction(rng.randint(200, 1200), 10) if roll < 0.8 else Fraction(0) if roll < 0.85
                else Fraction(rng.randint(200, 800)))
        roll = rng.random()
        k = (rng.randint(0, max(10, int(3 * rate))) if roll < 0.7 else rng.randint(0, 3) if roll < 0.85
             else rng.randint(150, 260))
        return {"poisson_lambda": of(rate), "poisson_k": k}, poisson(rate, k)
    places = rng.randint(1, 9)                                            # conditional
    pb = Fraction(rng.randint(1, 10 ** places), 10 ** places)
    roll = rng.random()
    if roll < 0.35:
        e = rng.randint(4, 12)
        pab = Fraction(rng.randint(0, min(999, int(pb * 10 ** e))), 10 ** e)
    elif roll < 0.45:
        pab = pb
    else:
        e = places + rng.randint(0, 3)
        pab = Fraction(rng.randint(0, int(pb * 10 ** e)), 10 ** e)
    return {"p_a_and_b": of(pab), "p_b": of(pb)}, pab / pb


def family(name, seed, size=120):
    rng = random.Random(seed)
    return [_case(name, rng) for _ in range(size)]


FAMILY = {name: family(name, 61202620 + i) for i, name in enumerate(CHECKS)}


def carried(name, v):
    """Can a double carry this value? For the two normal checks, down to the smallest double that keeps its figures;
    for the rest, wherever its nearest double is right to a billionth."""
    if v == 0:
        return True
    if name in THROUGH_THE_C_LIBRARY:
        return v >= Fraction(sys.float_info.min)
    try:
        nearest = float(v)
    except OverflowError:
        return False
    return abs(Fraction(nearest) - v) * 10 ** 9 <= abs(v)


def judge(v, claim, share):
    """TRUE inside the share of the larger of the value and the claim, FALSE outside, EDGE within a thousandth of the
    window's edge (the check compares in doubles)."""
    if not math.isfinite(claim):
        return "FALSE"
    c = Fraction(claim)
    gap, window = abs(c - v), share * max(abs(v), abs(c))
    if gap == 0:
        return "TRUE"
    if window == 0:
        return "FALSE"
    if abs(gap / window - 1) < Fraction(1, 1000):
        return "EDGE"
    return "TRUE" if gap < window else "FALSE"


def claims(v, share, floor):
    if v == 0:
        return [("the value", 0.0), ("a billionth", 1e-9), ("a billionth under nought", -1e-9),
                ("half the old floor above", floor / 2), ("half the old floor below", -floor / 2)]
    up = share / (1 - share)
    return [("the value", float(v)),
            ("0.9 of the window above", float(v * (1 + up * Fraction(9, 10)))),
            ("0.9 of the window below", float(v * (1 - share * Fraction(9, 10)))),
            ("1.1 of the window above", float(v * (1 + up * Fraction(11, 10)))),
            ("1.1 of the window below", float(v * (1 - share * Fraction(11, 10)))),
            ("nought", 0.0), ("twice the value", float(2 * v)), ("a tenth of it", float(v / 10)),
            ("its sign turned", float(-v)),
            ("half the old floor above", float(v + Fraction(floor) / 2)),
            ("half the old floor below", float(v - Fraction(floor) / 2))]


@pytest.mark.parametrize("name", sorted(CHECKS))
def test_the_family_reaches_under_the_old_floor_and_above_it(name):
    share, floor = CHECKS[name][2], CHECKS[name][3]
    values = [v for _, v in FAMILY[name] if carried(name, v)]
    under = [v for v in values if 0 < share * abs(v) < Fraction(floor)]
    over = [v for v in values if share * abs(v) >= Fraction(floor)]
    assert len(under) >= 20, len(under)
    if name != "normal_within_std":                    # its floor of 0.005 was over every share there is
        assert len(over) >= 20, len(over)


@pytest.mark.parametrize("name", sorted(CHECKS))
def test_every_claim_reads_as_the_truth_says(name):
    fn, key, share, floor, what = CHECKS[name]
    wrong, asked = [], collections.Counter()
    for packet, v in FAMILY[name]:
        for kind, claim in claims(v, share, floor) if carried(name, v) else [("nought", 0.0), ("a half", 0.5)]:
            r = fn(dict(packet, **{key: claim}))
            if not carried(name, v):
                want = "ERROR"
            else:
                verdict = judge(v, claim, share)
                if verdict == "EDGE":
                    continue
                want = "CONFIRMED" if verdict == "TRUE" else "MISMATCH"
            asked[want] += 1
            if r.status != want:
                wrong.append((packet, kind, claim, want, r.status, r.detail))
            elif want == "ERROR":
                if PAST not in r.detail:
                    wrong.append((packet, kind, claim, "the words of the refusal", r.detail))
            else:
                shown = r.data["actual_" + what]                          # the value the reply shows is the value
                if abs(Fraction(shown) - v) * 10 ** 9 > abs(v):
                    wrong.append((packet, kind, claim, "the value shown", shown, float(v)))
    assert not wrong, wrong[:4]
    assert asked["CONFIRMED"] >= 350 and asked["MISMATCH"] >= 700, asked
    if name in ("binomial", "poisson"):                                   # each of these meets values no double holds
        assert asked["ERROR"] >= 10, asked


@pytest.mark.parametrize("name", sorted(CHECKS))
def test_where_the_old_floor_did_not_reach_the_window_is_the_old_one(name):
    """The window the check gave was the larger of its floor and its share; where the share was the larger, the window
    now is that same number, to the bit."""
    fn, key, share, floor, what = CHECKS[name]
    seen = 0
    for packet, v in FAMILY[name]:
        if not carried(name, v):
            continue
        for claim in (float(v), float(v) * 1.5, 0.25, 3.0):
            r = fn(dict(packet, **{key: claim}))
            now = r.data["band"]["tolerance"]
            assert now == float(share) * max(abs(r.data["actual_" + what]), abs(claim))
            seen += now >= floor
    assert seen >= 100, seen


# ── the plain false claims, by name ────────────────────────────────────────────────────
THIRTY_HEADS = {"binomial_n": 30, "binomial_k": 30, "binomial_p": 0.5}
TWELVE_AT_A_RATE_OF_ONE = {"poisson_lambda": 1, "poisson_k": 12}
FOUR_DOWN = {"normal_mu": 0, "normal_sigma": 1, "normal_x": -4}
A_SLIVER = {"k_std": 0.005}
TWO_IN_A_MILLION_OF_A_HALF = {"p_a_and_b": 0.000002, "p_b": 0.5}
A_SMALL_STAKE = {"outcomes": [0.000001, 0.000003], "probabilities": [0.5, 0.5]}
ONE_TRIAL_IN_A_BILLION = {"binomial_n": 1, "binomial_p": 1e-9}

PLAIN = [
    ("binomial", THIRTY_HEADS, Fraction(1, 2 ** 30)),
    ("poisson", TWELVE_AT_A_RATE_OF_ONE, poisson(Fraction(1), 12)),
    ("normal_cdf", FOUR_DOWN, below(Fraction(-4))),
    ("normal_within_std", A_SLIVER, within(Fraction(5, 1000))),
    ("conditional", TWO_IN_A_MILLION_OF_A_HALF, Fraction(4, 10 ** 6)),
    ("expected_value", A_SMALL_STAKE, Fraction(2, 10 ** 6)),
    ("variance", A_SMALL_STAKE, Fraction(1, 10 ** 12)),
    ("binomial_mean", ONE_TRIAL_IN_A_BILLION, Fraction(1, 10 ** 9)),
]


@pytest.mark.parametrize("name,packet,v", PLAIN, ids=[row[0] for row in PLAIN])
def test_a_small_value_is_not_nought_nor_twice_itself_nor_its_negative(name, packet, v):
    value = float(v)
    assert ask(name, packet, value).status == "CONFIRMED"
    for claim in (0, 0.0, 2 * value, -value, value / 10, value * 1000, value * 1.02, value * 0.98):
        r = ask(name, packet, claim)
        assert r.status == "MISMATCH", (claim, r.detail)
        assert r.data["counterexample"]["recomputed"] == pytest.approx(value, rel=1e-9)


def test_the_sentence_shows_a_small_value_in_its_own_figures():
    assert ask("binomial", THIRTY_HEADS, 0).detail == (
        "probability = 9.31323e-10; claimed 0 is outside [9.30391e-10, 9.32254e-10] (off by -9.31323e-10)")
    assert ask("normal_cdf", FOUR_DOWN, 0).detail == (
        "cdf = 3.16712e-05; claimed 0 is outside [3.16396e-05, 3.17029e-05] (off by -3.16712e-05)")
    assert ask("conditional", TWO_IN_A_MILLION_OF_A_HALF, 0).detail == (
        "p_a_given_b = 4e-06; claimed 0 is outside [3.996e-06, 4.004e-06] (off by -4e-06)")
    assert ask("normal_within_std", A_SLIVER, 0).detail == (
        "fraction = 0.003989; claimed 0 is outside [0.003969, 0.004009] (off by -0.00398941)")
    assert ask("binomial_mean", ONE_TRIAL_IN_A_BILLION, 0).detail == (
        "mean = 1e-09; claimed 0.0 is outside [9.999e-10, 1.0001e-09] (off by -1e-09)")


# ── where the floor did not reach, the reply is the one the check always gave ─────────
SIX = [1 / 6] * 6
AS_IT_WAS = [
    ("expected_value", {"outcomes": [1, 2, 3], "probabilities": [0.2, 0.3, 0.5]}, 2.3,
     "CONFIRMED", "expected_value = 2.3; claim inside [2.29977, 2.30023]"),
    ("expected_value", {"outcomes": [1, 2, 3], "probabilities": [0.2, 0.3, 0.5]}, 2.0,
     "MISMATCH", "expected_value = 2.3; claimed 2 is outside [2.29977, 2.30023] (off by -0.3)"),
    ("variance", {"outcomes": [1, 2, 3, 4, 5, 6], "probabilities": SIX}, 2.91666667,
     "CONFIRMED", "variance = 2.91667; claim inside [2.91637, 2.91696]"),
    ("variance", {"outcomes": [1, 2, 3, 4, 5, 6], "probabilities": SIX}, 3.5,
     "MISMATCH", "variance = 2.91667; claimed 3.5 is outside [2.91632, 2.91702] (off by +0.583333)"),
    ("binomial", {"binomial_n": 10, "binomial_k": 5, "binomial_p": 0.5}, 0.24609375,
     "CONFIRMED", "probability = 0.246094; claim inside [0.245848, 0.24634]"),
    ("binomial", {"binomial_n": 10, "binomial_k": 5, "binomial_p": 0.5}, 0.3371484375,
     "MISMATCH", "probability = 0.246094; claimed 0.337148 is outside [0.245757, 0.246431] (off by +0.0910547)"),
    ("binomial_mean", {"binomial_n": 100, "binomial_p": 0.3}, 30,
     "CONFIRMED", "mean = 30.0; claim inside [29.997, 30.003]"),
    ("binomial_mean", {"binomial_n": 100, "binomial_p": 0.3}, 33,
     "MISMATCH", "mean = 30.0; claimed 33.0 is outside [29.9967, 30.0033] (off by +3)"),
    ("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": 1.96}, 0.975002,
     "CONFIRMED", "cdf = 0.975002; claim inside [0.974027, 0.975977]"),
    ("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": 1.96}, 0.95,
     "MISMATCH", "cdf = 0.975002; claimed 0.950000 is outside [0.974027, 0.975977] (off by -0.0250021)"),
    ("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": -1.2816}, 0.1,
     "CONFIRMED", "cdf = 0.099992; claim inside [0.099892, 0.100092]"),
    ("normal_within_std", {"k_std": 2}, 1.307665,
     "MISMATCH", "fraction = 0.9545; claimed 1.3077 is outside [0.9480, 0.9610] (off by +0.353165)"),
    ("poisson", {"poisson_lambda": 3, "poisson_k": 2}, 0.224042,
     "CONFIRMED", "probability = 0.224042; claim inside [0.223818, 0.224266]"),
    ("poisson", {"poisson_lambda": 3, "poisson_k": 2}, 0.3,
     "MISMATCH", "probability = 0.224042; claimed 0.3 is outside [0.223742, 0.224342] (off by +0.0759582)"),
    ("conditional", {"p_a_and_b": 0.2, "p_b": 0.5}, 0.4,
     "CONFIRMED", "p_a_given_b = 0.400000; claim inside [0.399600, 0.400400]"),
    ("conditional", {"p_a_and_b": 0.2, "p_b": 0.5}, 0.1,
     "MISMATCH", "p_a_given_b = 0.400000; claimed 0.100000 is outside [0.399600, 0.400400] (off by -0.3)"),
    ("conditional", {"p_a_and_b": 0.05, "p_b": 0.5}, 0.1,
     "CONFIRMED", "p_a_given_b = 0.100000; claim inside [0.099900, 0.100100]"),
]


@pytest.mark.parametrize("name,packet,claim,status,detail", AS_IT_WAS, ids=[f"{r[0]}-{r[3]}" for r in AS_IT_WAS])
def test_where_the_floor_did_not_reach_the_reply_is_the_one_it_always_was(name, packet, claim, status, detail):
    r = ask(name, packet, claim)
    assert (r.status, r.detail) == (status, detail)


def test_fixed_places_stop_where_they_would_stop_showing_the_window():
    # conditional and normal_cdf: six places down to their old floor exactly, the value's own figures a hair under
    assert ask("conditional", {"p_a_and_b": 0.04999, "p_b": 0.5}, 0.09998).detail == (
        "p_a_given_b = 0.09998; claim inside [0.09988, 0.10008]")
    assert ask("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": -1.29}, 0.0985).detail == (
        "cdf = 0.0985253; claim inside [0.0984268, 0.0986239]")
    # the rule of the deviations: its old floor reached every share, so four places are kept while they show a window
    assert ask("normal_within_std", {"k_std": 0.13}, 0.1034).detail == "fraction = 0.1034; claim inside [0.1029, 0.1040]"
    assert ask("normal_within_std", {"k_std": 0.12}, 0.0955).detail == (
        "fraction = 0.09552; claim inside [0.09504, 0.09599]")


def test_the_rule_of_the_deviations_still_takes_its_three_rounded_figures():
    for k, quoted in ((1, 0.68), (2, 0.95), (3, 0.997), (1, 0.6827), (2, 0.9545), (3, 0.9973)):
        assert ask("normal_within_std", {"k_std": k}, quoted).status == "CONFIRMED", (k, quoted)
    assert ask("normal_within_std", {"k_std": 2}, 0.9545).detail == "fraction = 0.9545; claim inside [0.9497, 0.9593]"
    assert ask("normal_within_std", {"k_std": 1}, 0.68).detail == "fraction = 0.6827; claim inside [0.6793, 0.6861]"
    # five thousandths of the share, and no longer a flat half a point: these were inside the old window
    for k, off in ((1, 0.678), (1, 0.687), (2, 0.9496), (2, 0.9594)):
        assert ask("normal_within_std", {"k_std": k}, off).status == "MISMATCH", (k, off)


def test_a_claim_is_held_to_the_share_and_a_coarse_rounding_of_a_small_value_is_outside_it():
    """What the floors also did: a value rounded to the places a table prints was inside a flat window however small
    the value. It is outside a thousandth of the value, as the same rounding of a larger value always was."""
    two_down = {"normal_mu": 0, "normal_sigma": 1, "normal_x": -2}
    assert ask("normal_cdf", two_down, 0.02275).status == "CONFIRMED"
    assert ask("normal_cdf", two_down, 0.0228).status == "MISMATCH"           # off by two parts in a thousand
    two_up = {"normal_mu": 0, "normal_sigma": 1, "normal_x": 2}
    assert ask("normal_cdf", two_up, 0.9772).status == "CONFIRMED"            # the same table, the larger share
    assert ask("normal_within_std", {"k_std": 0.5}, 0.383).status == "CONFIRMED"
    assert ask("normal_within_std", {"k_std": 0.5}, 0.38).status == "MISMATCH"


# ── the double the check always computed stands where it holds the value ─────────────
def test_a_double_that_holds_the_value_is_the_one_reported_to_the_bit():
    """Each of these doubles is not the exact value's nearest double, and is right to a billionth: the reply keeps it,
    so nothing moves in a record that did not need to."""
    p = 0.3
    kept = math.comb(5, 1) * (p ** 1) * ((1 - p) ** 4)
    assert kept != float(binomial(5, 1, Fraction(3, 10))) and kept == 0.3601499999999999
    assert ask("binomial", {"binomial_n": 5, "binomial_k": 1, "binomial_p": p}, kept).data["actual_probability"] == kept
    assert 0.1 / 0.3 != float(Fraction(1, 3))
    assert ask("conditional", {"p_a_and_b": 0.1, "p_b": 0.3}, 1 / 3).data["actual_p_a_given_b"] == 0.1 / 0.3
    assert 3 * 0.1 != 0.3
    assert ask("binomial_mean", {"binomial_n": 3, "binomial_p": 0.1}, 0.3).data["actual_mean"] == 3 * 0.1
    xs, ps = [0.1, 0.2, 0.7], [0.3, 0.3, 0.4]
    mean = sum(x * q for x, q in zip(xs, ps))
    spread = sum(q * (x - mean) ** 2 for x, q in zip(xs, ps))
    assert spread != 0.0741
    r = ask("variance", {"outcomes": xs, "probabilities": ps}, 0.0741)
    assert (r.status, r.data["actual_variance"], r.data["mean"]) == ("CONFIRMED", spread, mean)
    assert ask("expected_value", {"outcomes": xs, "probabilities": ps}, 0.37).data["actual_expected_value"] == mean
    rate = 2.5
    kept = math.exp(-rate) * (rate ** 4) / math.factorial(4)
    assert ask("poisson", {"poisson_lambda": rate, "poisson_k": 4}, kept).data["actual_probability"] == kept
    kept = 0.5 * (1.0 + math.erf(-1.0 / math.sqrt(2.0)))
    assert ask("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": -1}, kept).data["actual_cdf"] == kept
    kept = 0.5 * (1.0 + math.erf(1.0 / math.sqrt(2.0))) - 0.5 * (1.0 + math.erf(-1.0 / math.sqrt(2.0)))
    assert ask("normal_within_std", {"k_std": 1}, kept).data["actual_fraction"] == kept
    r = P.verify_independence({"p_a": 0.1, "p_b": 0.7, "p_a_and_b": 0.07, "claimed_independent": True})
    assert (r.status, r.data["p_a_times_p_b"]) == ("CONFIRMED", 0.1 * 0.7)


# ── a value the doubles lose: the value's own double stands in ────────────────────────
def test_outcomes_that_cancel_have_a_mean_of_nought_and_not_the_remainder():
    balanced = {"outcomes": [0.3, -0.1], "probabilities": [0.25, 0.75]}
    remainder = 0.3 * 0.25 + -0.1 * 0.75
    assert remainder != 0                                                 # what the doubles leave
    r = ask("expected_value", balanced, 0)
    assert (r.status, r.detail, r.data["actual_expected_value"]) == (
        "CONFIRMED", "expected_value = 0; claim inside [0, 0]", 0.0)
    for claim in (remainder, -remainder, 5e-324, 1e-17, 1e-9, 5e-7):
        assert ask("expected_value", balanced, claim).status == "MISMATCH", claim
    r = ask("variance", balanced, 0.03)                                   # 0.25 * 0.09 + 0.75 * 0.01
    assert (r.status, r.data["mean"]) == ("CONFIRMED", 0.0)


def test_one_outcome_whatever_happens_has_no_spread_at_all():
    certain = {"outcomes": [0.9, 0.9, 0.9], "probabilities": [0.3, 0.3, 0.4]}
    mean = 0.9 * 0.3 + 0.9 * 0.3 + 0.9 * 0.4
    assert sum(q * (0.9 - mean) ** 2 for q in (0.3, 0.3, 0.4)) != 0       # what the doubles leave
    r = ask("variance", certain, 0)
    assert (r.status, r.data["actual_variance"]) == ("CONFIRMED", 0.0)
    assert r.data["mean"] == mean                                         # right to a billionth, so kept
    for claim in (1e-32, 1e-9, 5e-7, -5e-7):
        assert ask("variance", certain, claim).status == "MISMATCH", claim


LOST_AND_FOUND = [
    # the doubles raised or gave nought on the way; the value itself is one a double holds
    ("binomial", {"binomial_n": 1100, "binomial_k": 550, "binomial_p": 0.5}, Fraction(math.comb(1100, 550), 2 ** 1100)),
    ("binomial", {"binomial_n": 3000, "binomial_k": 1500, "binomial_p": 0.5}, Fraction(math.comb(3000, 1500), 2 ** 3000)),
    ("binomial", {"binomial_n": 1100, "binomial_k": 1090, "binomial_p": 0.5}, Fraction(math.comb(1100, 10), 2 ** 1100)),
    ("binomial", {"binomial_n": 1200, "binomial_k": 400, "binomial_p": 0.3}, binomial(1200, 400, Fraction(3, 10))),
    ("poisson", {"poisson_lambda": 200, "poisson_k": 200}, poisson(Fraction(200), 200)),
    ("poisson", {"poisson_lambda": 1, "poisson_k": 171}, poisson(Fraction(1), 171)),
    ("poisson", {"poisson_lambda": 700, "poisson_k": 3}, poisson(Fraction(700), 3)),
    ("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": -9}, below(Fraction(-9))),
    ("normal_cdf", {"normal_mu": 5, "normal_sigma": 0.5, "normal_x": -13.5}, below(Fraction(-37))),
    ("normal_within_std", {"k_std": 1e-9}, within(Fraction(1, 10 ** 9))),
    ("normal_within_std", {"k_std": 1e-17}, within(Fraction(1, 10 ** 17))),
]


@pytest.mark.parametrize("name,packet,v", LOST_AND_FOUND, ids=[f"{r[0]}-{i}" for i, r in enumerate(LOST_AND_FOUND)])
def test_a_value_the_doubles_lost_on_the_way_is_judged_by_its_own_double(name, packet, v):
    value = float(v)
    r = ask(name, packet, value)
    assert r.status == "CONFIRMED", r.detail
    assert abs(Fraction(r.data["actual_" + CHECKS[name][4]]) - v) * 10 ** 9 <= v
    for claim in (0, 2 * value, value * 1.02):
        assert ask(name, packet, claim).status == "MISMATCH", claim


def test_the_value_found_for_a_ratio_is_its_nearest_double():
    for name, packet, v in LOST_AND_FOUND[:6]:
        assert ask(name, packet, 0).data["actual_probability"] == float(v), packet


NO_DOUBLE_HOLDS_IT = [
    ("binomial", {"binomial_n": 1500, "binomial_k": 2, "binomial_p": 0.5}, "the probability"),
    ("binomial", {"binomial_n": 400, "binomial_k": 400, "binomial_p": 0.1}, "the probability"),
    ("poisson", {"poisson_lambda": 800, "poisson_k": 0}, "the probability"),
    ("poisson", {"poisson_lambda": 1e9, "poisson_k": 0}, "the probability"),          # past both workings
    ("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": -40}, "the share below x"),
    ("normal_cdf", {"normal_mu": 1e308, "normal_sigma": 1e-300, "normal_x": -1e308}, "the share below x"),
    ("normal_within_std", {"k_std": 1e-320}, "the fraction"),
    ("binomial_mean", {"binomial_n": 10 ** 400, "binomial_p": 0.5}, "the mean"),
    ("binomial_mean", {"binomial_n": 1, "binomial_p": 5e-324}, "the mean"),
    ("expected_value", {"outcomes": [1e-320, 1e-320], "probabilities": [0.5, 0.5]}, "the expected value"),
    ("variance", {"outcomes": [1e-170, 3e-170], "probabilities": [0.5, 0.5]}, "the variance"),
    ("variance", {"outcomes": [1e-320, 3e-320], "probabilities": [0.5, 0.5]}, "the variance"),
    ("binomial", {"binomial_n": 2000000, "binomial_k": 2000000, "binomial_p": 1e-300}, "the probability"),   # past both
    ("conditional", {"p_a_and_b": 1e-320, "p_b": 0.5}, "the P(A|B)"),
]


@pytest.mark.parametrize("name,packet,what", NO_DOUBLE_HOLDS_IT,
                         ids=[f"{r[0]}-{i}" for i, r in enumerate(NO_DOUBLE_HOLDS_IT)])
def test_a_value_no_double_holds_gets_an_error_and_never_a_verdict(name, packet, what):
    for claim in (0, 0.0, 5e-324, 1e-300, 0.5):
        r = ask(name, packet, claim)
        assert r.status == "ERROR", (claim, r.detail)
        assert r.detail == (f"{what} is past what this check can hold (above nought and under about 1e-308, or over "
                            f"about 1e308), so a claim about it cannot be compared")


def test_the_variance_is_judged_where_its_mean_is_too_small_to_hold():
    """No spread at all is nought exactly, whatever the one outcome is: the mean is shown and never judged, so a mean
    under what a double keeps is shown as the doubles gave it."""
    r = ask("variance", {"outcomes": [1e-320, 1e-320], "probabilities": [0.5, 0.5]}, 0)
    assert (r.status, r.data["actual_variance"], r.data["mean"]) == ("CONFIRMED", 0.0, 1e-320)
    assert ask("variance", {"outcomes": [1e-320, 1e-320], "probabilities": [0.5, 0.5]}, 1e-300).status == "MISMATCH"


def test_a_double_right_to_a_billionth_stands_and_one_that_is_not_gives_way():
    """Within a ten-millionth of a deviation the doubles' difference of two shares near a half is right to ten
    figures: it stands. Within a billionth of one it is right to seven: erf's own value stands in."""
    def by_difference(k):
        return 0.5 * (1.0 + math.erf(k / math.sqrt(2.0))) - 0.5 * (1.0 + math.erf(-k / math.sqrt(2.0)))
    shown = ask("normal_within_std", {"k_std": 1e-7}, 0).data["actual_fraction"]
    assert shown == by_difference(1e-7) != math.erf(1e-7 / math.sqrt(2.0))
    shown = ask("normal_within_std", {"k_std": 1e-9}, 0).data["actual_fraction"]
    assert shown == math.erf(1e-9 / math.sqrt(2.0)) != by_difference(1e-9)
    nan = float("nan")
    assert ask("normal_within_std", {"k_std": nan}, 0.5).detail == (
        "fraction = nan, which is not finite, so the claim cannot be compared")


def test_a_share_so_far_up_the_curve_that_it_is_one_is_still_judged():
    far_up = {"normal_mu": -1e308, "normal_sigma": 1e-300, "normal_x": 1e308}
    assert ask("normal_cdf", far_up, 1).status == "CONFIRMED"
    assert ask("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": 12}, 1).status == "CONFIRMED"
    assert ask("normal_cdf", far_up, 0.99).status == "MISMATCH"


def test_what_cannot_happen_asked_for_no_times_is_certain():
    assert ask("binomial", {"binomial_n": 5, "binomial_k": 0, "binomial_p": 0}, 1).status == "CONFIRMED"
    assert ask("binomial", {"binomial_n": 5, "binomial_k": 5, "binomial_p": 1}, 1).status == "CONFIRMED"
    assert ask("binomial", {"binomial_n": 5, "binomial_k": 2, "binomial_p": 0}, 0).status == "CONFIRMED"
    assert ask("binomial", {"binomial_n": 5, "binomial_k": 2, "binomial_p": 0}, 1e-12).status == "MISMATCH"
    assert ask("poisson", {"poisson_lambda": 0, "poisson_k": 0}, 1).status == "CONFIRMED"
    assert ask("poisson", {"poisson_lambda": 0, "poisson_k": 3}, 0).status == "CONFIRMED"
    assert ask("poisson", {"poisson_lambda": 0, "poisson_k": 3}, 1e-12).status == "MISMATCH"


# ── figures that are not numbers read as they always did ─────────────────────────────
def test_figures_that_are_not_finite_get_the_reply_they_always_got():
    inf, nan = float("inf"), float("nan")
    half = {"probabilities": [0.5, 0.5]}
    assert ask("expected_value", dict(half, outcomes=[inf, 1]), 1).detail == (
        "expected_value = inf, which is not finite, so the claim cannot be compared")
    assert ask("expected_value", dict(half, outcomes=[nan, 1]), 1).detail == (
        "expected_value = nan, which is not finite, so the claim cannot be compared")
    assert ask("variance", dict(half, outcomes=[nan, 1]), 1).status == "ERROR"
    assert ask("poisson", {"poisson_lambda": nan, "poisson_k": 2}, 0).detail == (
        "probability = nan, which is not finite, so the claim cannot be compared")
    assert ask("poisson", {"poisson_lambda": inf, "poisson_k": 2}, 0).status == "ERROR"
    # a p that is no number is no probability: refused by the test binomial has always made (2026-12-06)
    assert ask("binomial_mean", {"binomial_n": 3, "binomial_p": nan}, 0).detail == "p must be in [0,1], got nan"
    assert ask("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": inf}, 1).detail == (
        "cdf = 1.000000; claim inside [0.999000, 1.001000]")
    assert ask("normal_cdf", {"normal_mu": 0, "normal_sigma": 1, "normal_x": nan}, 1).status == "ERROR"
    assert ask("normal_within_std", {"k_std": inf}, 1).detail == "fraction = 1.0000; claim inside [0.9950, 1.0050]"
    for claimed in (True, False):                         # confirmed as not independent until 2026-12-06: an error
        r = P.verify_independence({"p_a": nan, "p_b": 0.5, "p_a_and_b": 0.1, "claimed_independent": claimed})
        assert (r.status, r.detail) == ("ERROR", "probabilities must be in [0,1]")


@pytest.mark.parametrize("name", sorted(CHECKS))
def test_a_claim_that_is_no_number_is_never_inside(name):
    packet, v = next((p, v) for p, v in FAMILY[name] if carried(name, v) and v != 0)
    assert ask(name, packet, float("nan")).status == "MISMATCH"
    assert ask(name, packet, float("inf")).status == "MISMATCH"
    assert ask(name, packet, "about a third").status == "ERROR"


# ── P(A and B) cannot be more than P(B): a billionth of it, and nothing flat ─────────
def test_a_joint_chance_above_the_chance_of_b_is_refused_however_small_they_are():
    # the allowance was a flat billionth: under it, two in ten billion "given" one in ten billion was a chance of 2
    r = ask("conditional", {"p_a_and_b": 2e-10, "p_b": 1e-10}, 2)
    assert (r.status, r.detail) == ("ERROR", "P(A∩B) cannot exceed P(B); got 2e-10 > 1e-10")
    assert ask("conditional", {"p_a_and_b": 1.5e-12, "p_b": 1e-12}, 1.5).status == "ERROR"
    assert ask("conditional", {"p_a_and_b": 0.5000000008, "p_b": 0.5}, 1.0).status == "ERROR"
    # within a billionth of P(B) is the rounding of a sum, and is still judged
    assert ask("conditional", {"p_a_and_b": 0.50000000025, "p_b": 0.5}, 1.0).status == "CONFIRMED"
    assert ask("conditional", {"p_a_and_b": 3e-12, "p_b": 3e-12}, 1.0).status == "CONFIRMED"


# ── independence: a product, a thousandth of the larger, nothing flat ────────────────
def _independent(pa, pb, pab, claimed):
    return P.verify_independence({"p_a": pa, "p_b": pb, "p_a_and_b": pab, "claimed_independent": claimed}).status


def test_two_rare_events_that_never_happen_together_are_not_independent():
    assert _independent(0.01, 0.01, 0, True) == "MISMATCH"
    assert _independent(0.01, 0.01, 0, False) == "CONFIRMED"
    assert _independent(0.001, 0.001, 0.00005, True) == "MISMATCH"       # fifty times the product
    assert _independent(0.001, 0.001, 0.00005, False) == "CONFIRMED"
    assert _independent(0.001, 0.001, 0.000001, True) == "CONFIRMED"     # the product itself
    assert _independent(0.001, 0.001, 0.000001, False) == "MISMATCH"
    assert _independent(0, 0.5, 0, True) == "CONFIRMED"                  # what cannot happen is independent of all
    assert _independent(0, 0.5, 1e-12, True) == "MISMATCH"
    # a thousandth of the LARGER of the joint chance and the product: each of these is inside that and outside a
    # thousandth of the other one alone
    assert _independent(0.5, 0.5, 0.250250125, True) == "CONFIRMED"
    assert _independent(0.5, 0.5, 0.249750125, True) == "CONFIRMED"
    assert _independent(0.5, 0.5, 0.2503, True) == "MISMATCH" and _independent(0.5, 0.5, 0.2497, True) == "MISMATCH"


def test_independence_reads_as_the_truth_says_at_every_size():
    rng = random.Random(61202630)
    share, wrong, asked = Fraction(1, 1000), [], collections.Counter()
    up = share / (1 - share)
    for _ in range(400):
        pa, pb = _share(rng), _share(rng)
        product = pa * pb
        style, pab = rng.choice([
            ("the product", product),
            ("0.9 of the window over", product * (1 + up * Fraction(9, 10))),
            ("0.9 of the window under", product * (1 - share * Fraction(9, 10))),
            ("1.1 of the window over", product * (1 + up * Fraction(11, 10))),
            ("1.1 of the window under", product * (1 - share * Fraction(11, 10))),
            ("never together", Fraction(0)), ("twice the product", 2 * product), ("half the product", product / 2),
            ("half the old floor over", product + Fraction(5, 10 ** 5)),
            ("half the old floor under", max(Fraction(0), product - Fraction(5, 10 ** 5)))])
        verdict = judge(product, float(pab), share)
        if verdict == "EDGE":
            continue
        for claimed in (True, False):
            want = "CONFIRMED" if claimed == (verdict == "TRUE") else "MISMATCH"
            if pab > 1:                                                   # twice a product over a half: no probability
                want = "ERROR"
            got = _independent(of(pa), of(pb), float(pab), claimed)
            asked[f"{want} {'under' if share * product < Fraction(1, 10 ** 4) else 'over'} the old floor"] += 1
            if got != want:
                wrong.append((style, float(pa), float(pb), float(pab), claimed, want, got))
    assert not wrong, wrong[:4]
    assert all(asked[f"{want} {where} the old floor"] >= 40 for want in ("CONFIRMED", "MISMATCH")
               for where in ("under", "over")), asked


def test_independence_where_the_floor_did_not_reach_reads_as_it_always_did():
    r = P.verify_independence({"p_a": 0.3, "p_b": 0.4, "p_a_and_b": 0.12, "claimed_independent": True})
    assert (r.status, r.detail) == ("CONFIRMED", "independence=True (matches claim)")
    r = P.verify_independence({"p_a": 0.3, "p_b": 0.4, "p_a_and_b": 0.12, "claimed_independent": False})
    assert (r.status, r.detail) == ("MISMATCH", "actual independence=True, claimed False")
    r = P.verify_independence({"p_a": 0.5, "p_b": 0.5, "p_a_and_b": 0.3, "claimed_independent": True})
    assert (r.status, r.detail) == ("MISMATCH", "actual independence=False, claimed True")


def test_a_product_no_double_holds_gets_an_error_and_never_a_verdict():
    for pab in (0, 1e-320, 0.5):
        for claimed in (True, False):
            r = P.verify_independence({"p_a": 1e-160, "p_b": 1e-160, "p_a_and_b": pab, "claimed_independent": claimed})
            assert r.status == "ERROR" and r.detail.startswith("the product P(A) P(B) is past what this check")


# ── the pieces ─────────────────────────────────────────────────────────────────────────
def test_held_keeps_the_double_that_is_right_and_finds_the_one_that_is_not():
    third = Fraction(1, 3)
    assert P._held(0.33333333333333337, third) == 0.33333333333333337    # a bit off the nearest: right to a billionth
    assert P._held(0.3333333337, third) == 1 / 3                         # off in the tenth figure: the value's own
    assert P._held(0.0, third) == 1 / 3 and P._held(None, third) == 1 / 3
    assert P._held(1e-17, Fraction(0)) == 0.0 and P._held(0.0, Fraction(0)) == 0.0
    assert P._held(0.0, Fraction(1, 10 ** 320)) is None                  # under what a double keeps its figures at
    assert P._held(None, Fraction(10) ** 400) is None                    # over the largest double
    assert P._held(0.5, Decimal("0.5")) == 0.5
    assert P._held(None, Decimal("0.3")) == 0.3
    assert P._held(0.0, Decimal("1e-400")) is None and P._held(0.0, Decimal("1e-300000000")) is None
    assert P._held(0.0, Decimal(0)) == 0.0 and P._held(None, Decimal("1e-300")) == 1e-300
    assert P._held(1.0000001e-300, Decimal("1e-300")) == 1e-300


def test_lost_reads_a_value_worked_to_fifty_figures_too():
    assert not P._lost(0.3, Decimal("0.3")) and P._lost(0.30000001, Decimal("0.3"))
    assert not P._lost(0.3, Fraction(3, 10)) and P._lost(0.30000001, Fraction(3, 10))
    assert not P._lost(0.3000000001, Decimal("0.3")) and P._lost(0.300000001, Decimal("0.3"))


def test_a_figure_is_the_decimal_it_writes():
    assert P._figure(0.3) == Fraction(3, 10) and P._figure(0.3) != Fraction(0.3)
    assert P._figure(1e-9) == Fraction(1, 10 ** 9) and P._figure(-0.0) == 0
    assert P._figure(float("inf")) is None and P._figure(float("nan")) is None
    assert P._figures([0.1, 2, "0.5"]) == [Fraction(1, 10), Fraction(2), Fraction(1, 2)]
    assert P._figures([0.1, float("inf")]) is None


def test_a_whole_number_of_any_length_keeps_fifty_figures():
    with decimal.localcontext(P._WORKING):
        assert P._whole(0) == 0 and P._whole(1) == 1 and P._whole(10 ** 40 + 7) == Decimal(10 ** 40 + 7)
        for n in (math.comb(60, 30), math.comb(1100, 550), math.comb(4000, 2000), math.factorial(300)):
            assert abs(Fraction(P._whole(n)) - n) * 10 ** 45 < n
        assert P._power(Decimal(0), 0) == 1 and P._power(Decimal(0), 3) == 0
        assert P._power(Decimal("0.5"), 3) == Decimal("0.125")
    assert P._in_working(lambda: Decimal(10) ** -500000000) is None
    assert P._in_working(lambda: Decimal(2) ** 10) == 1024


# ── through the dispatcher and the engine ────────────────────────────────────────────
def test_the_step_is_broken_for_nought_holds_for_the_value_and_is_an_error_where_no_double_holds_it():
    assert derive(dict(THIRTY_HEADS, claimed_binomial_probability=0)) == "BROKEN"
    assert derive(dict(THIRTY_HEADS, claimed_binomial_probability=0.5 ** 30)) == "HOLDS"
    assert derive(dict(FOUR_DOWN, claimed_normal_cdf=0)) == "BROKEN"
    assert derive(dict(A_SLIVER, claimed_normal_within_std=0)) == "BROKEN"
    assert derive({"p_a": 0.01, "p_b": 0.01, "p_a_and_b": 0, "claimed_independent": True}) == "BROKEN"
    assert derive({"p_a": 0.01, "p_b": 0.01, "p_a_and_b": 0, "claimed_independent": False}) == "HOLDS"
    assert derive({"binomial_n": 1500, "binomial_k": 2, "binomial_p": 0.5,
                   "claimed_binomial_probability": 0}) == "SYSTEM_ERROR"
    assert derive({"binomial_n": 1100, "binomial_k": 550, "binomial_p": 0.5,
                   "claimed_binomial_probability": float(Fraction(math.comb(1100, 550), 2 ** 1100))}) == "HOLDS"
    statuses = [r.status for r in P.run({"PROB_VERIFY": dict(A_SMALL_STAKE, claimed_expected_value=0,
                                                              claimed_variance=1e-12)})]
    assert statuses == ["MISMATCH", "CONFIRMED"]
