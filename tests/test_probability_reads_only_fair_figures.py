"""The probability checks read only fair figures (2026-12-06).

Three faults in the probability checks, found while the join of music and counting chance was measured.

A WHOLE NUMBER TOO LONG FOR A DOUBLE. Python makes a double of a whole number of more than 308 digits by raising
OverflowError, and each check here made its doubles with nothing to catch that: a 400-digit outcome, chance or claim
was a raised exception, and the caller got SYSTEM_ERROR. Each is now an ERROR that says which field it was. The same
on the way: a variance whose doubles overflow at the square of a distance is answered wherever a double holds the
variance itself.

A COUNT WITH NO LIMIT. The Poisson check takes the factorial of k whole and the binomial check counts the ways of
choosing k from n whole, and the time that takes grows without end: served, the read's cell is killed at its window
and the asking has no answer; used as a library the read is on a thread, which the engine stops waiting for after
its eight seconds and cannot stop. Past a machine's own whole number math.factorial refuses at once, at 2**31
on Windows and at 2**63 on Linux, so one asking was an error here and a working with no end there; math.comb raised
for a k past 2**63. Each check now has one limit, the same on every machine, and says so.

INDEPENDENCE took any three numbers and anything for the claim. Not-a-number in a field made P(A)P(B) unequal to
everything, so "not independent" was confirmed; a chance of 5 with a joint of 2.5 was confirmed independent. Each
figure must now be from 0 to 1 and the claim a true or a false. What is NOT asked is that the three could be the
chances of one pair of events (the joint no larger than either, and no smaller than their sum less one). From 0 to 1
the product always lies within those bounds, so figures no pair of events has are never confirmed independent, and
"not independent" is true of them; and figures honestly rounded break the bounds by the rounding alone: two thirds,
two thirds and one third, written 0.67, 0.67 and 0.33.

THE BINOMIAL MEAN took a chance of 7 and a count of minus three, and answered. The chance must be from 0 to 1 and
the count nought or more, in the words the binomial probability beside it already used for the chance.

Bayes, the fourth, is pinned in tests/test_a_small_chance_is_not_nought.py.
"""
from __future__ import annotations

import decimal
import math
from decimal import Decimal
from fractions import Fraction

import pytest

from concordance_core.verifiers import probability as P

BIG = 10 ** 400
T = "a whole number too long for a double (over about 1.8e308) was sent as "
PAST = "is past what this check can hold"

# the check, a fair asking, and for each of its fields what a 400-digit number there is answered with. One sentence
# stands for both signs; two are for the number above nought and the number below it, where a rule that stood
# before the doubles are made answers first.
CHECKS = {
    "expected_value": (P.verify_expected_value,
                       {"outcomes": [1, 2, 3], "probabilities": [0.2, 0.3, 0.5], "claimed_expected_value": 2.3},
                       {"outcomes": T + "an outcome or a probability", "probabilities": T + "an outcome or a probability",
                        "claimed_expected_value": T + "claimed_expected_value"}),
    "variance": (P.verify_variance,
                 {"outcomes": [1, 2, 3], "probabilities": [0.2, 0.3, 0.5], "claimed_variance": 0.61},
                 {"outcomes": T + "an outcome or a probability", "probabilities": T + "an outcome or a probability",
                  "claimed_variance": T + "claimed_variance"}),
    "binomial": (P.verify_binomial_probability,
                 {"binomial_n": 10, "binomial_p": 0.5, "binomial_k": 5, "claimed_binomial_probability": 0.24609375},
                 {"binomial_n": ("the probability " + PAST, "k=5 must be in [0, n=-1000"),
                  "binomial_p": T + "binomial_p or claimed_binomial_probability",
                  "binomial_k": "0000 must be in [0, n=10]",
                  "claimed_binomial_probability": T + "binomial_p or claimed_binomial_probability"}),
    "binomial_mean": (P.verify_binomial_mean,
                      {"binomial_n": 100, "binomial_p": 0.3, "claimed_binomial_mean": 30},
                      {"binomial_n": ("the mean " + PAST, "n must be non-negative, got -1000"),
                       "binomial_p": T + "binomial_p or claimed_binomial_mean",
                       "claimed_binomial_mean": T + "binomial_p or claimed_binomial_mean"}),
    "normal_cdf": (P.verify_normal_cdf,
                   {"normal_mu": 0, "normal_sigma": 1, "normal_x": 1.96, "claimed_normal_cdf": 0.975},
                   dict.fromkeys(("normal_mu", "normal_sigma", "normal_x", "claimed_normal_cdf"),
                                 T + "one of mu, sigma, x and claimed_normal_cdf")),
    "normal_within_std": (P.verify_normal_within_std,
                          {"k_std": 1, "claimed_normal_within_std": 0.6827},
                          dict.fromkeys(("k_std", "claimed_normal_within_std"), T + "k_std or claimed_normal_within_std")),
    "poisson": (P.verify_poisson_probability,
                {"poisson_lambda": 3, "poisson_k": 2, "claimed_poisson_probability": 0.224},
                {"poisson_lambda": T + "poisson_lambda or claimed_poisson_probability",
                 "poisson_k": ("poisson_k is over 1,000,000; this check takes the factorial of k whole",
                               "k must be non-negative, got -1000"),
                 "claimed_poisson_probability": T + "poisson_lambda or claimed_poisson_probability"}),
    "bayes": (P.verify_bayes,
              {"p_a": 0.01, "p_b_given_a": 0.99, "p_b_given_not_a": 0.05, "claimed_p_a_given_b": 0.1667},
              dict.fromkeys(("p_a", "p_b_given_a", "p_b_given_not_a", "claimed_p_a_given_b"),
                            T + "one of p_a, p_b_given_a, p_b_given_not_a and claimed_p_a_given_b")),
    "predictive_value": (P.verify_predictive_value,
                         {"sensitivity": 0.99, "specificity": 0.95, "prevalence": 0.01, "claimed_predictive_value": 0.1667},
                         {f: f + " must be a number from 0 to 1" for f in
                          ("sensitivity", "specificity", "prevalence", "claimed_predictive_value")}),
    "conditional": (P.verify_conditional_probability,
                    {"p_a_and_b": 0.2, "p_b": 0.5, "claimed_p_a_given_b": 0.4},
                    dict.fromkeys(("p_a_and_b", "p_b", "claimed_p_a_given_b"),
                                  T + "one of p_a_and_b, p_b and claimed_p_a_given_b")),
    "independence": (P.verify_independence,
                     {"p_a": 0.3, "p_b": 0.4, "p_a_and_b": 0.12, "claimed_independent": True},
                     {"p_a": T + "one of p_a, p_b and p_a_and_b", "p_b": T + "one of p_a, p_b and p_a_and_b",
                      "p_a_and_b": T + "one of p_a, p_b and p_a_and_b",
                      "claimed_independent": "claimed_independent must be true or false, not "}),
}
TOO_LONG = [(name, field, sign) for name, (_fn, _fair, says) in CHECKS.items() for field in says for sign in (1, -1)]


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def test_the_table_names_every_field_of_every_check():
    assert sorted(CHECKS) == sorted(name.split(".", 1)[1] if "." in name else name for name in
                                    ("expected_value", "variance", "binomial", "binomial_mean", "normal_cdf",
                                     "normal_within_std", "poisson", "bayes", "predictive_value", "conditional",
                                     "independence"))
    for name, (fn, fair, says) in CHECKS.items():
        assert sorted(fair) == sorted(says), name
        assert fn(dict(fair)).status == "CONFIRMED", name             # a fair asking is judged
    assert len(TOO_LONG) == 2 * 37


@pytest.mark.parametrize("name, field, sign", TOO_LONG, ids=[f"{n}-{f}-{'above' if s > 0 else 'below'}" for n, f, s in TOO_LONG])
def test_a_400_digit_number_in_any_field_is_an_error_that_says_so(name, field, sign):
    fn, fair, says = CHECKS[name]
    asked = dict(fair)
    asked[field] = [sign * BIG] + list(fair[field][1:]) if isinstance(fair[field], list) else sign * BIG
    r = fn(asked)                                                      # it raised: OverflowError, to SYSTEM_ERROR
    words = says[field] if isinstance(says[field], str) else says[field][0 if sign > 0 else 1]
    assert r.status == "ERROR" and words in r.detail, r.detail[:200]


# ── independence ─────────────────────────────────────────────────────────────────────────────────────────────────

FAIR = {"p_a": 0.3, "p_b": 0.4, "p_a_and_b": 0.12}
NO_CHANCE = [math.nan, math.inf, -math.inf, 5, 2, 1.0000001, -1e-9, -0.5]


@pytest.mark.parametrize("field", sorted(FAIR))
def test_independence_asks_that_each_figure_be_from_0_to_1(field):
    for bad in NO_CHANCE:
        for claim in (True, False):
            r = P.verify_independence(dict(FAIR, **{field: bad, "claimed_independent": claim}))
            assert (r.status, r.detail, r.data) == ("ERROR", "probabilities must be in [0,1]", None), (bad, claim)


def test_what_was_confirmed_of_figures_that_are_no_chances():
    """The two confirmations as they stood: a chance of 5, and not-a-number."""
    five = {"p_a": 5, "p_b": 0.5, "p_a_and_b": 2.5, "claimed_independent": True}
    nothing = {"p_a": 0.5, "p_b": 0.5, "p_a_and_b": math.nan, "claimed_independent": False}
    assert 5 * 0.5 == 2.5 and 0.5 * 0.5 != math.nan
    for asked in (five, nothing):
        assert P.verify_independence(asked).status == "ERROR"


@pytest.mark.parametrize("claim", ["maybe", "", "1", 1, 0, 2, 0.5, 1.0, [True], {"yes": True}])
def test_a_claim_that_is_neither_true_nor_false_is_an_error_and_never_a_raise(claim):
    r = P.verify_independence(dict(FAIR, claimed_independent=claim))
    assert r.status == "ERROR" and r.detail.startswith("claimed_independent must be true or false, not ")


# the three figures, and whether P(A)P(B) is P(A and B): the truth here is that product taken in ratios of the
# figures as written, which for every row is either the joint to the last figure or nowhere near it
JUDGED = [
    ((0.5, 0.5, 0.25), True),
    ((0.3, 0.4, 0.12), True),
    ((0, 0.5, 0), True),
    ((1, 1, 1), True),
    ((1, 0.5, 0.5), True),
    ((0.5, 0.5, 0.3), False),
    ((0.2, 0.3, 0.5), False),         # no pair of events has these: the joint is larger than either chance
    ((0.8, 0.8, 0.5), False),         # nor these: the joint is under 0.8 + 0.8 - 1
    ((0.67, 0.67, 0.33), False),      # two thirds, two thirds, one third, rounded: 0.33 is under 0.67 + 0.67 - 1
    ((1, 1, 0), False),
]


def as_written(x) -> Fraction:
    return Fraction(Decimal(repr(x)))


@pytest.mark.parametrize("figures, independent", JUDGED)
def test_figures_from_0_to_1_are_judged_whether_or_not_a_pair_of_events_has_them(figures, independent):
    pa, pb, pab = figures
    assert (as_written(pa) * as_written(pb) == as_written(pab)) is independent
    for claim in (True, False):
        r = P.verify_independence({"p_a": pa, "p_b": pb, "p_a_and_b": pab, "claimed_independent": claim})
        assert r.status == ("CONFIRMED" if claim is independent else "MISMATCH"), (figures, claim)
        assert r.data["actual_independent"] is independent


def test_the_bounds_that_are_not_asked_are_broken_by_the_rows_that_say_so():
    """So the rows above test what they say: three of them are figures no pair of events has."""
    broken = [f for f, _ in JUDGED if not max(0, as_written(f[0]) + as_written(f[1]) - 1) <= as_written(f[2])
              <= min(as_written(f[0]), as_written(f[1]))]
    assert broken == [(0.2, 0.3, 0.5), (0.8, 0.8, 0.5), (0.67, 0.67, 0.33), (1, 1, 0)]


# ── the binomial mean ────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("p", [7, 1.5, -0.5, math.nan, math.inf, -math.inf])
def test_the_binomial_mean_asks_for_a_chance_in_the_words_the_binomial_probability_uses(p):
    words = f"p must be in [0,1], got {float(p)}"
    mean = P.verify_binomial_mean({"binomial_n": 10, "binomial_p": p, "claimed_binomial_mean": 10 * p})
    chance = P.verify_binomial_probability({"binomial_n": 10, "binomial_p": p, "binomial_k": 5,
                                            "claimed_binomial_probability": 0.2})
    assert (mean.status, mean.detail) == ("ERROR", words) == (chance.status, chance.detail)


@pytest.mark.parametrize("n", [-1, -3, -10 ** 6])
def test_the_binomial_mean_asks_for_a_count_of_nought_or_more(n):
    r = P.verify_binomial_mean({"binomial_n": n, "binomial_p": 0.5, "claimed_binomial_mean": n * 0.5})
    assert (r.status, r.detail) == ("ERROR", f"n must be non-negative, got {n}")


@pytest.mark.parametrize("n, p, mean", [(0, 0.5, 0), (10, 0, 0), (10, 1, 10), (10, 0.5, 5), (1, 1, 1), (0, 0, 0)])
def test_the_binomial_mean_still_answers_at_the_ends(n, p, mean):
    assert Fraction(n) * as_written(p) == mean
    assert P.verify_binomial_mean({"binomial_n": n, "binomial_p": p, "claimed_binomial_mean": mean}).status == "CONFIRMED"
    assert P.verify_binomial_mean({"binomial_n": n, "binomial_p": p, "claimed_binomial_mean": mean + 1}).status == "MISMATCH"


# ── on the way ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_a_variance_the_doubles_overflow_on_is_answered_where_a_double_holds_it():
    outcomes, probabilities = [1e155, 0], [1e-13, 0.9999999999999]
    assert as_written(probabilities[0]) + as_written(probabilities[1]) == 1
    with pytest.raises(OverflowError):
        (outcomes[0] - outcomes[0] * probabilities[0]) ** 2            # the square of a distance, as the doubles take it
    x, p = as_written(outcomes[0]), as_written(probabilities[0])
    truth = p * (1 - p) * x * x                                        # the variance of an outcome x of chance p
    assert 1e296 < truth < 1e297                                       # which a double holds
    asked = {"outcomes": outcomes, "probabilities": probabilities}
    for claim, status in ((float(truth), "CONFIRMED"), (float(truth * (1 + Fraction(5, 10 ** 5))), "CONFIRMED"),
                          (float(truth * (1 + Fraction(2, 10 ** 4))), "MISMATCH"), (0.0, "MISMATCH"),
                          (float(truth) / 2, "MISMATCH")):
        r = P.verify_variance(dict(asked, claimed_variance=claim))
        assert r.status == status, claim
        assert abs(Fraction(r.data["actual_variance"]) - truth) <= truth / 10 ** 15


@pytest.mark.parametrize("claim", [0.0, 1.0, 1e308])
def test_a_variance_no_double_holds_is_an_error_and_never_a_verdict(claim):
    r = P.verify_variance({"outcomes": [1e200, 0], "probabilities": [0.5, 0.5], "claimed_variance": claim})
    assert r.status == "ERROR" and "the variance " + PAST in r.detail and r.data is None


# ── a count has a limit ──────────────────────────────────────────────────────────────────────────────────────────

PAST_COUNT = "poisson_k is over 1,000,000; this check takes the factorial of k whole, and of a count that large it is not taken"
PAST_WAYS = ("choosing k from n is more ways than this check counts whole: the smaller of k and n - k, times the bits n "
             "is written in, is over 10,000,000 (for n up to 1,000,000 any k is counted)")


def test_the_two_limits():
    assert (P._MOST_COUNT, P._MOST_WAYS) == (10 ** 6, 10 ** 7)
    assert (P._PAST_COUNT.format(P._MOST_COUNT), P._PAST_WAYS.format(P._MOST_WAYS)) == (PAST_COUNT, PAST_WAYS)


@pytest.mark.parametrize("k", [10 ** 6 + 1, 2 ** 31 - 1, 2 ** 31, 10 ** 12, 2 ** 63 - 1, 2 ** 63, 10 ** 30, BIG])
def test_a_poisson_count_over_the_limit_is_an_error_on_every_machine(k):
    """2**31 and 2**63 are where math.factorial itself refuses, on one platform and the other. Between them the
    asking ran on, on Linux; none of these is now handed to it at all."""
    r = P.verify_poisson_probability({"poisson_lambda": 3, "poisson_k": k, "claimed_poisson_probability": 0.0})
    assert (r.status, r.detail, r.data) == ("ERROR", PAST_COUNT, None)


@pytest.mark.parametrize("count", [10, 1000, 10 ** 5])
def test_a_poisson_count_under_the_limit_is_answered_as_it_was(count):
    """The truth worked apart, through the logarithm of the factorial."""
    truth = math.exp(count * math.log(count) - count - math.lgamma(count + 1))
    asked = {"poisson_lambda": count, "poisson_k": count}
    r = P.verify_poisson_probability(dict(asked, claimed_poisson_probability=truth))
    assert r.status == "CONFIRMED" and r.data["actual_probability"] == pytest.approx(truth, rel=1e-9)
    assert P.verify_poisson_probability(dict(asked, claimed_poisson_probability=truth * 1.01)).status == "MISMATCH"


def test_the_poisson_limit_is_the_last_count_answered(monkeypatch):
    monkeypatch.setattr(P, "_MOST_COUNT", 10)
    asked = {"poisson_lambda": 3, "claimed_poisson_probability": 0.0}
    assert P.verify_poisson_probability(dict(asked, poisson_k=10)).status == "MISMATCH"
    assert P.verify_poisson_probability(dict(asked, poisson_k=11)).status == "ERROR"


# n and k: the smaller of k and n - k, times the bits n is written in, is over ten million
OVER = [
    (10 ** 6 + 2, 500_001),               # the first n past a million with a k that is refused
    (2 * 10 ** 6 + 2, 10 ** 6 + 1),
    (10 ** 20, 10 ** 6),
    (10 ** 400, 10 ** 5),
    (10 ** 4000, 10 ** 4),
    (10 ** 4000, 10 ** 4000 - 10 ** 4),   # and from the far end
    (2 * BIG, BIG),                       # math.comb raised OverflowError for this k
]


@pytest.mark.parametrize("n, k", OVER, ids=[f"n-of-{len(str(n))}-digits-k-of-{len(str(k))}" for n, k in OVER])
def test_more_ways_than_are_counted_whole_is_an_error(n, k):
    assert min(k, n - k) * n.bit_length() > 10 ** 7
    r = P.verify_binomial_probability({"binomial_n": n, "binomial_p": 0.5, "binomial_k": k,
                                       "claimed_binomial_probability": 0.0})
    assert (r.status, r.detail, r.data) == ("ERROR", PAST_WAYS, None)


def test_any_k_is_counted_for_n_up_to_a_million_as_the_error_says():
    assert all((n // 2) * n.bit_length() <= P._MOST_WAYS for n in range(1, 10 ** 6 + 1, 7))
    assert all((n // 2) * n.bit_length() <= P._MOST_WAYS for n in range(10 ** 6 - 5000, 10 ** 6 + 1))
    assert ((10 ** 6 + 2) // 2) * (10 ** 6 + 2).bit_length() > P._MOST_WAYS


def test_the_limit_on_ways_is_the_last_asking_answered(monkeypatch):
    asked = {"binomial_n": 100, "binomial_p": 0.5, "claimed_binomial_probability": 0.0}
    assert (100).bit_length() == 7
    monkeypatch.setattr(P, "_MOST_WAYS", 50 * 7)
    assert P.verify_binomial_probability(dict(asked, binomial_k=50)).status == "MISMATCH"
    monkeypatch.setattr(P, "_MOST_WAYS", 50 * 7 - 1)
    assert P.verify_binomial_probability(dict(asked, binomial_k=50)).status == "ERROR"
    assert P.verify_binomial_probability(dict(asked, binomial_k=49)).status == "MISMATCH"     # 49 x 7 is under it
    assert P.verify_binomial_probability(dict(asked, binomial_k=51)).status == "MISMATCH"     # n - k is 49


# a few from very many: the trials are past any limit on n alone, and the ways are few
FEW_FROM_MANY = [(10 ** 9, 3, 1e-9), (10 ** 18, 5, 1e-18), (10 ** 9, 10 ** 9 - 3, 0.999999999), (10 ** 30, 0, 1e-30),
                 (10 ** 12, 2, 3e-12)]


@pytest.mark.parametrize("n, k, p", FEW_FROM_MANY)
def test_a_few_chosen_from_very_many_is_still_answered(n, k, p):
    """The truth worked apart at sixty figures: the ways as a product of ratios, the chance as written."""
    few = min(k, n - k)
    ways = Fraction(1)
    for i in range(few):
        ways = ways * (n - i) / (i + 1)
    with decimal.localcontext() as ctx:
        ctx.prec = 60
        share = Decimal(repr(p))
        truth = float(Decimal(ways.numerator) / Decimal(ways.denominator) * share ** k * (1 - share) ** (n - k))
    assert 1e-3 < truth < 1
    asked = {"binomial_n": n, "binomial_p": p, "binomial_k": k}
    r = P.verify_binomial_probability(dict(asked, claimed_binomial_probability=truth))
    assert r.status == "CONFIRMED" and r.data["actual_probability"] == pytest.approx(truth, rel=1e-9)
    assert P.verify_binomial_probability(dict(asked, claimed_binomial_probability=truth * 1.01)).status == "MISMATCH"
