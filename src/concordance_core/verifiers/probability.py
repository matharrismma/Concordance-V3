"""Probability verifier.

Common probability and distribution claims, all computed
deterministically. The engine doesn't take anyone's word on what a
probability "should" be — it runs the math.

Checks:
  * probability.expected_value         — E[X] = Σ pᵢ xᵢ  (discrete)
  * probability.variance               — Var(X) = E[X²] - (E[X])²
  * probability.binomial               — P(X=k) for X ~ Binom(n,p)
  * probability.binomial_mean          — E[Binom(n,p)] = n p
  * probability.normal_cdf             — P(X ≤ x) for X ~ N(μ,σ)
  * probability.normal_within_std      — P(|X-μ| ≤ k σ) ≈ {68.27, 95.45, 99.73}%
  * probability.poisson                — P(X=k) for X ~ Poisson(λ)
  * probability.bayes                  — P(A|B) = P(B|A) P(A) / P(B)
  * probability.predictive_value       — PPV / NPV of a screening test: sensitivity, specificity, prevalence
  * probability.conditional            — P(A|B) = P(A∩B) / P(B)
  * probability.independence           — verify independence: P(A∩B) = P(A) P(B)

PROB_VERIFY shape (each check fires when its keys are present):

    # Discrete distributions
    {"outcomes": [1,2,3,4,5,6],
     "probabilities": [1/6]*6,
     "claimed_expected_value": 3.5}

    {"outcomes": [1,2,3,4,5,6],
     "probabilities": [1/6]*6,
     "claimed_variance": 2.91666667}

    # Binomial
    {"binomial_n": 10, "binomial_p": 0.5, "binomial_k": 5,
     "claimed_binomial_probability": 0.24609375}
    {"binomial_n": 100, "binomial_p": 0.3, "claimed_binomial_mean": 30}

    # Normal
    {"normal_mu": 0, "normal_sigma": 1, "normal_x": 1.96,
     "claimed_normal_cdf": 0.975}
    {"k_std": 1, "claimed_normal_within_std": 0.6827}

    # Poisson
    {"poisson_lambda": 3, "poisson_k": 2,
     "claimed_poisson_probability": 0.224}

    # Bayes
    {"p_a": 0.01, "p_b_given_a": 0.99, "p_b_given_not_a": 0.05,
     "claimed_p_a_given_b": 0.167}

    # Screening test (PPV; NPV with test_result)
    {"sensitivity": 0.99, "specificity": 0.95, "prevalence": 0.01,
     "claimed_predictive_value": 0.1667}

    # Conditional probability
    {"p_a_and_b": 0.2, "p_b": 0.5,
     "claimed_p_a_given_b": 0.4}

    # Independence check
    {"p_a": 0.3, "p_b": 0.4, "p_a_and_b": 0.12,
     "claimed_independent": true}
"""
from __future__ import annotations

import decimal
import math
import sys
from decimal import Decimal
from fractions import Fraction
from typing import Any, Callable, Dict, List, Optional

from .base import ROUNDING_EPS, VerifierResult, na, confirm, mismatch, error, band, clamp_tol, window_for
from ._integer import _exact_integer, _exact_bool  # THE RULE (verifiers/_integer.py)


def _close(a: float, b: float, rel: float = 1e-4, abs_: float = 1e-6) -> bool:
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))


def _band(name: str, spec: Dict[str, Any], actual: float, claimed: float, what: str, data: Dict[str, Any],
          rel: float = 1e-4, fmt: str = "{:.6g}", fixed_to: float = 0.0, under: str = "{:.6g}",
          best: Optional[float] = None, rounding: Optional[float] = None) -> VerifierResult:
    """The window a check here judges in: `rel` of the larger of the value and the claim, and nothing flat under it.
    Each check once had a flat floor under that window, and a value smaller than its floor was confirmed as nought,
    as twice itself and with its sign turned. Where the floor did not reach, the window is the one the check always
    gave. A sentence in fixed decimal places (`fmt`) is kept while the window is `fixed_to` or more: for
    normal_cdf and conditional that is their old floor, so where it did not reach, the whole reply is the old one.
    Under it, fixed places would print the value and its window as noughts, so the sentence shows them in their own
    figures (`under`).

    A claim sent as written (`claimed_literal` in the spec, and `hedged` beside it) is judged to the figures it
    states, by the one rule every check uses (base.window_for): half a unit in the last stated place, twice that
    after a hedge word, and one figure with no hedge judged exactly. The literal sets the window only where it states
    the number claimed; any other literal can only narrow the window. Such a claim can state more figures than the
    double a check has always computed is right to (that double is kept wherever it is right to a billionth), so it
    is judged against `best`, the value's own nearest double, and the reply shows that one. `rounding` is what `best`
    itself may be off by, where that is more than the few parts in 2**52 the rule already allows. A value above
    nought and under the smallest double that keeps its figures (about 2.2e-308) cannot be judged to stated figures
    at all: doubles down there are 5e-324 apart whatever their size, so the reply is an error. With no literal none
    of this applies: the value, the window and the reply are the ones described above."""
    stated = spec.get("claimed_literal") not in (None, "")
    value = best if stated and best is not None else actual
    tol, info = rel * max(abs(value), abs(claimed)), {}
    if stated:
        if 0.0 < abs(value) < sys.float_info.min:
            return error(name, _FINER)
        try:
            tol, info = window_for(spec, "claimed_literal", tol, 1.0, value, claimed=claimed, rounding=rounding)
        except TypeError as e:                                        # a `hedged` that is no true or false
            return error(name, str(e))
    return band(name, value, claimed, tol, what, dict(data, **info), fmt=fmt if tol >= fixed_to else under)


def _lost(actual: float, exact: Any) -> bool:
    """True when the double does not hold the exact value to a billionth of it. That happens to a quantity above
    nought and under what a double can carry (about 1e-308): it comes out as nought, or with a figure or two. A
    claim of nought would then match it, so a check gives no verdict on such a value."""
    return abs(type(exact)(actual) - exact) * 10 ** 9 > abs(exact)


# The working behind a value the doubles can lose: 50 figures, and powers of ten far past a double's. Where even
# this runs out it raises, and the check gives an error.
_WORKING = decimal.Context(prec=50, Emax=400_000_000, Emin=-400_000_000,
                           traps=[decimal.InvalidOperation, decimal.DivisionByZero, decimal.Overflow,
                                  decimal.Underflow])
_PAST = ("the {} is past what this check can hold (above nought and under about 1e-308, or over about 1e308), so a "
         "claim about it cannot be compared")
_FINER = ("the value is above nought and under the smallest double that keeps its figures (about 2.2e-308), so a claim "
          "stated in figures cannot be judged to them; sent without claimed_literal it is judged to this check's share")
# float() raises OverflowError for a whole number of more than about 308 digits. Each check here caught only what
# is not a number, so such a number left it with no reply of its own.
_TOO_LONG = ("a whole number too long for a double (over about 1.8e308) was sent as {}; this check works in doubles "
             "and cannot read it")
# A COUNT HAS A LIMIT (2026-12-06). The factorial of k, and the ways of choosing k from n, are counted whole, and the
# time that takes grows without end. Served, the read's cell is killed at its window, so the asking holds a cell
# that long and has no answer; used as a library the read is on a thread, which the engine's limit stops waiting
# for and cannot stop. Measured on one laptop: the factorial of a million takes 5.7 seconds and of three million
# over 40; the ways of choosing, where the smaller of k and n - k times the bits n is written in comes to ten
# million, take 5.6 seconds, and at twenty-one million 17. Past a machine's own whole number math.factorial refuses
# at once, at 2**31 on Windows and at 2**63 on Linux, so the same asking was an error on one and a working with no
# end on the other; and math.comb refuses a k past 2**63 by raising. The two limits below are the same on every
# machine, and an asking under them is answered as it always was.
_MOST_COUNT = 10 ** 6                     # poisson_k
_MOST_WAYS = 10 ** 7                      # the smaller of k and n - k, times the bits n is written in
_PAST_COUNT = ("poisson_k is over {:,}; this check takes the factorial of k whole, and of a count that large it is not "
               "taken")
_PAST_WAYS = ("choosing k from n is more ways than this check counts whole: the smaller of k and n - k, times the bits "
              "n is written in, is over {:,} (for n up to 1,000,000 any k is counted)")


def _figure(x: float) -> Optional[Fraction]:
    """A figure as the caller wrote it: a double is the number its shortest decimal writes, so 0.3 is three tenths.
    None for one that is not finite."""
    return Fraction(repr(x)) if math.isfinite(x) else None


def _figures(values: List[Any]) -> Optional[List[Fraction]]:
    """Each figure of a list as written, or None where one of them is not finite."""
    out = [_figure(float(v)) for v in values]
    return None if any(f is None for f in out) else out


def _in_working(work: Callable[[], Decimal]) -> Optional[Decimal]:
    """A value worked to 50 figures, or None where that working runs out too."""
    with decimal.localcontext(_WORKING):
        try:
            return work()
        except decimal.DecimalException:
            return None


def _whole(n: int) -> Decimal:
    """A whole number of any length in the working's figures: its leading 256 bits, and the power of two dropped.
    (The plain conversion of a number a million digits long takes seconds.)"""
    drop = max(0, n.bit_length() - 256)
    return Decimal(n >> drop) * Decimal(2) ** drop


def _power(base: Decimal, n: int) -> Decimal:
    """`base` to a whole power, nought to the nought read as one: what cannot happen, asked for no times."""
    return Decimal(1) if n == 0 else base ** n


def _held(actual: Optional[float], exact: Any) -> Optional[float]:
    """The double a check judges, given the value worked exactly (a Fraction) or to 50 figures (a Decimal).

    The double the check has always computed stands wherever it holds that value to a billionth of it, so the reply
    there is the one the check always gave. Where it does not (figures that cancel, or a factor under about 1e-308
    or over about 1e308 on the way), the value's own nearest double stands in its place. None where no double holds
    the value to a billionth: above nought and under about 1e-308, or over about 1e308. A check then gives an error
    and never a verdict, because a value that came out as nought would be matched by a claim of nought."""
    with decimal.localcontext(_WORKING):
        try:
            if actual is not None and not _lost(actual, exact):
                return actual
            value = float(exact)
            return None if _lost(value, exact) else value
        except (OverflowError, decimal.DecimalException):
            return None


def _own(exact: Any) -> Optional[float]:
    """The exact value's own nearest double, or None where no double holds it: what a claim stated in figures is
    judged against (_band)."""
    return _held(None, exact)


# ── Discrete distribution checks ────────────────────────────────────────

def _validate_discrete(outcomes: Any, probs: Any) -> Optional[str]:
    """Return None if the (outcomes, probabilities) pair is valid,
    else a human-readable error."""
    if not isinstance(outcomes, list) or not isinstance(probs, list):
        return "outcomes and probabilities must be lists"
    if len(outcomes) != len(probs):
        return f"outcomes and probabilities must have same length ({len(outcomes)} vs {len(probs)})"
    try:
        p = [float(x) for x in probs]
        _ = [float(x) for x in outcomes]
    except (TypeError, ValueError):
        return "outcomes and probabilities must be numeric"
    except OverflowError:
        return _TOO_LONG.format("an outcome or a probability")
    if any(pi < 0 for pi in p):
        return "negative probability"
    total = sum(p)
    if not _close(total, 1.0, rel=1e-3, abs_=1e-6):
        return f"probabilities sum to {total}, not 1"
    return None


def verify_expected_value(spec: Dict[str, Any]) -> VerifierResult:
    name = "probability.expected_value"
    outcomes = spec.get("outcomes")
    probs = spec.get("probabilities")
    claimed = spec.get("claimed_expected_value")
    if outcomes is None or probs is None or claimed is None:
        return na(name)
    err = _validate_discrete(outcomes, probs)
    if err:
        return error(name, err)
    try:
        cl = float(claimed)
    except (TypeError, ValueError):
        return error(name, "claimed_expected_value must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("claimed_expected_value"))
    actual = sum(float(x) * float(p) for x, p in zip(outcomes, probs))
    xs, ps = _figures(outcomes), _figures(probs)
    best = None
    if xs is not None and ps is not None:
        # outcomes that cancel leave the doubles a remainder that is not the value: 0.3 * 0.25 - 0.1 * 0.75 is nought
        exact = sum(x * p for x, p in zip(xs, ps))
        actual, best = _held(actual, exact), _own(exact)
    if actual is None:
        return error(name, _PAST.format("expected value"))
    data = {"outcomes": outcomes, "probabilities": probs,
            "actual_expected_value": actual, "claimed_expected_value": cl,
            "formula": "E[X] = Σ pᵢ xᵢ"}
    return _band(name, spec, actual, cl, "expected_value", data, fmt="{:.6g}", best=best)


def verify_variance(spec: Dict[str, Any]) -> VerifierResult:
    name = "probability.variance"
    outcomes = spec.get("outcomes")
    probs = spec.get("probabilities")
    claimed = spec.get("claimed_variance")
    if outcomes is None or probs is None or claimed is None:
        return na(name)
    err = _validate_discrete(outcomes, probs)
    if err:
        return error(name, err)
    try:
        cl = float(claimed)
    except (TypeError, ValueError):
        return error(name, "claimed_variance must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("claimed_variance"))
    mean = sum(float(x) * float(p) for x, p in zip(outcomes, probs))
    try:
        actual: Optional[float] = sum(float(p) * (float(x) - mean) ** 2 for x, p in zip(outcomes, probs))
    except OverflowError:                                             # a distance whose square is past a double
        actual = None
    xs, ps = _figures(outcomes), _figures(probs)
    best = None
    if xs is not None and ps is not None:
        centre = sum(x * p for x, p in zip(xs, ps))
        shown = _held(mean, centre)
        mean = mean if shown is None else shown                       # the mean is shown here, and never judged
        spread = sum(p * (x - centre) ** 2 for x, p in zip(xs, ps))
        actual, best = _held(actual, spread), _own(spread)
    if actual is None:
        return error(name, _PAST.format("variance"))
    data = {"outcomes": outcomes, "probabilities": probs,
            "mean": mean,
            "actual_variance": actual, "claimed_variance": cl,
            "formula": "Var(X) = Σ pᵢ (xᵢ - μ)²"}
    return _band(name, spec, actual, cl, "variance", data, fmt="{:.6g}", best=best)


# ── Binomial ────────────────────────────────────────────────────────────

def verify_binomial_probability(spec: Dict[str, Any]) -> VerifierResult:
    name = "probability.binomial"
    n = spec.get("binomial_n")
    p = spec.get("binomial_p")
    k = spec.get("binomial_k")
    claimed = spec.get("claimed_binomial_probability")
    if n is None or p is None or k is None or claimed is None:
        return na(name)
    try:                                   # n and k are inputs (THE RULE)
        nf, kf = _exact_integer(n, "binomial_n"), _exact_integer(k, "binomial_k")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    try:
        pf, cl = float(p), float(claimed)
    except (TypeError, ValueError):
        return error(name, "binomial inputs must be numeric (n,k int; p,claimed float)")
    except OverflowError:
        return error(name, _TOO_LONG.format("binomial_p or claimed_binomial_probability"))
    if not (0 <= pf <= 1):
        return error(name, f"p must be in [0,1], got {pf}")
    if not (0 <= kf <= nf):
        return error(name, f"k={kf} must be in [0, n={nf}]")
    if min(kf, nf - kf) * nf.bit_length() > _MOST_WAYS:
        return error(name, _PAST_WAYS.format(_MOST_WAYS))
    ways = math.comb(nf, kf)
    try:
        actual: Optional[float] = ways * (pf ** kf) * ((1 - pf) ** (nf - kf))
    except OverflowError:                                             # more ways than a double counts
        actual = None
    share = Decimal(repr(pf))
    exact = _in_working(lambda: _whole(ways) * _power(share, kf) * _power(1 - share, nf - kf))
    actual = None if exact is None else _held(actual, exact)
    if actual is None:
        return error(name, _PAST.format("probability"))
    data = {"n": nf, "p": pf, "k": kf,
            "actual_probability": actual, "claimed_probability": cl,
            "formula": "P(X=k) = C(n,k) pᵏ (1-p)ⁿ⁻ᵏ"}
    return _band(name, spec, actual, cl, "probability", data, rel=1e-3, fmt="{:.6g}", best=_own(exact))


def verify_binomial_mean(spec: Dict[str, Any]) -> VerifierResult:
    name = "probability.binomial_mean"
    n = spec.get("binomial_n")
    p = spec.get("binomial_p")
    claimed = spec.get("claimed_binomial_mean")
    if n is None or p is None or claimed is None:
        return na(name)
    try:                                   # n is an input (THE RULE)
        nf = _exact_integer(n, "binomial_n")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    try:
        pf = float(p); cl = float(claimed)
    except (TypeError, ValueError):
        return error(name, "n, p, claimed_binomial_mean must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("binomial_p or claimed_binomial_mean"))
    # the two tests binomial has always made: a mean of 70 from a p of 7, and of -1.5 from -3 trials, was confirmed
    if not (0 <= pf <= 1):
        return error(name, f"p must be in [0,1], got {pf}")
    if nf < 0:
        return error(name, f"n must be non-negative, got {nf}")
    try:
        actual: Optional[float] = nf * pf
    except OverflowError:                                             # more trials than a double counts
        actual = None
    exact = nf * _figure(pf)
    actual, best = _held(actual, exact), _own(exact)
    if actual is None:
        return error(name, _PAST.format("mean"))
    data = {"n": nf, "p": pf,
            "actual_mean": actual, "claimed_mean": cl,
            "formula": "E[Binom(n,p)] = n p"}
    return _band(name, spec, actual, cl, "mean", data, fmt="{}", best=best)


# ── Normal distribution ────────────────────────────────────────────────

def _normal_cdf(x: float, mu: float = 0.0, sigma: float = 1.0) -> float:
    """Φ via the error function (stdlib)."""
    if sigma <= 0:
        raise ValueError("sigma must be positive")
    z = (x - mu) / sigma
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _deviations(x: float, mu: float, sigma: float) -> Optional[float]:
    """(x - mu) / sigma from the figures as written, to the nearest double; None where one of them is not finite."""
    fx, fm, fs = _figure(x), _figure(mu), _figure(sigma)
    if fx is None or fm is None or fs is None:
        return None
    z = (fx - fm) / fs
    try:
        return float(z)
    except OverflowError:
        return math.inf if z > 0 else -math.inf


def _below(z: float) -> float:
    """Φ(z), with the share below the mean taken through erfc. 0.5 * (1 + erf) subtracts two numbers close to one
    there: four deviations down it keeps twelve figures, eight down one, and nine down it is nought."""
    return 0.5 * math.erfc(-z / math.sqrt(2.0)) if z < 0 else 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _held_to(actual: float, better: float) -> Optional[float]:
    """As _held, where the better working is itself a double: it stands in for a double that is not within a
    billionth of it, and one under the smallest double that keeps its figures (about 2.2e-308) holds nothing."""
    return _held(actual, Fraction(better)) if better >= sys.float_info.min else None


def verify_normal_cdf(spec: Dict[str, Any]) -> VerifierResult:
    name = "probability.normal_cdf"
    mu = spec.get("normal_mu")
    sigma = spec.get("normal_sigma")
    x = spec.get("normal_x")
    claimed = spec.get("claimed_normal_cdf")
    if mu is None or sigma is None or x is None or claimed is None:
        return na(name)
    try:
        muf, sf, xf, cl = float(mu), float(sigma), float(x), float(claimed)
    except (TypeError, ValueError):
        return error(name, "mu, sigma, x, claimed_normal_cdf must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("one of mu, sigma, x and claimed_normal_cdf"))
    if sf <= 0:
        return error(name, f"sigma must be positive, got {sf}")
    actual: Optional[float] = _normal_cdf(xf, muf, sf)
    z = _deviations(xf, muf, sf)
    best = rounding = None
    if z is not None:
        best = _below(z)
        actual = _held_to(actual, best)
    if actual is None:
        return error(name, _PAST.format("share below x"))
    if z is not None and z < 0:
        # Below the mean the share falls so fast that the rounding of z itself counts: one part in 2**52 of z moves
        # the share by about z squared parts. Measured against 40 figures, the worst was 0.55 of this allowance.
        rounding = (ROUNDING_EPS + 2.0 * z * z) * sys.float_info.epsilon * best
    data = {"mu": muf, "sigma": sf, "x": xf,
            "actual_cdf": actual, "claimed_cdf": cl,
            "formula": "Φ((x-μ)/σ) — standard normal CDF via erf"}
    return _band(name, spec, actual, cl, "cdf", data, rel=1e-3, fmt="{:.6f}", fixed_to=1e-4, best=best,
                 rounding=rounding)


def verify_normal_within_std(spec: Dict[str, Any]) -> VerifierResult:
    """68-95-99.7 rule: fraction of normal distribution within k σ of mean."""
    name = "probability.normal_within_std"
    k = spec.get("k_std")
    claimed = spec.get("claimed_normal_within_std")
    if k is None or claimed is None:
        return na(name)
    try:
        kf = float(k); cl = float(claimed)
    except (TypeError, ValueError):
        return error(name, "k_std and claimed_normal_within_std must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("k_std or claimed_normal_within_std"))
    if kf <= 0:
        return error(name, f"k_std must be positive, got {kf}")
    actual: Optional[float] = _normal_cdf(kf) - _normal_cdf(-kf)
    best = None
    if math.isfinite(kf):
        # the difference of two numbers close to a half keeps no figures of a small share: erf has them
        best = math.erf(kf / math.sqrt(2.0))
        actual = _held_to(actual, best)
    if actual is None:
        return error(name, _PAST.format("fraction"))
    data = {"k_std": kf,
            "actual_fraction": actual, "claimed_fraction": cl,
            "formula": "P(|Z| ≤ k) = Φ(k) - Φ(-k)"}
    # A looser share than the other checks, because the rule is quoted rounded: 0.68, 0.95 and 0.997 are inside it.
    # The old floor of 0.005 reached every share, so every window here is new; four places show it down to 0.0005.
    return _band(name, spec, actual, cl, "fraction", data, rel=5e-3, fmt="{:.4f}", fixed_to=5e-4, under="{:.4g}",
                 best=best)


# ── Poisson ─────────────────────────────────────────────────────────────

def verify_poisson_probability(spec: Dict[str, Any]) -> VerifierResult:
    name = "probability.poisson"
    lam = spec.get("poisson_lambda")
    k = spec.get("poisson_k")
    claimed = spec.get("claimed_poisson_probability")
    if lam is None or k is None or claimed is None:
        return na(name)
    try:                                   # k is an input (THE RULE)
        kf = _exact_integer(k, "poisson_k")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    try:
        lf = float(lam); cl = float(claimed)
    except (TypeError, ValueError):
        return error(name, "lambda, k, claimed_poisson_probability must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("poisson_lambda or claimed_poisson_probability"))
    if lf < 0:
        return error(name, f"lambda must be non-negative, got {lf}")
    if kf < 0:
        return error(name, f"k must be non-negative, got {kf}")
    if kf > _MOST_COUNT:
        return error(name, _PAST_COUNT.format(_MOST_COUNT))
    orders = math.factorial(kf)
    try:
        actual: Optional[float] = math.exp(-lf) * (lf ** kf) / orders
    except OverflowError:                                             # λᵏ or k! past a double
        actual = None
    best = None
    if math.isfinite(lf):
        rate = Decimal(repr(lf))
        exact = _in_working(lambda: (-rate).exp() * _power(rate, kf) / _whole(orders))
        actual, best = (None, None) if exact is None else (_held(actual, exact), _own(exact))
    if actual is None:
        return error(name, _PAST.format("probability"))
    data = {"lambda": lf, "k": kf,
            "actual_probability": actual, "claimed_probability": cl,
            "formula": "P(X=k) = e^(-λ) λᵏ / k!"}
    return _band(name, spec, actual, cl, "probability", data, rel=1e-3, fmt="{:.6g}", best=best)


# ── Bayes ───────────────────────────────────────────────────────────────

def verify_bayes(spec: Dict[str, Any]) -> VerifierResult:
    """P(A|B) = P(B|A) P(A) / P(B), where P(B) = P(B|A) P(A) + P(B|¬A) P(¬A).

    The claim is judged within one part in a thousand of the larger of the value and the claim, with no flat floor
    under that window. There was one, of 0.0001: every P(A|B) under it was confirmed as nought, as twice itself and
    with its sign turned. Where the floor did not reach (a value or a claim of 0.1 or more) the reply is what it was.
    Figures so small that the doubles lose the value on the way (a product of them under about 1e-308) are worked
    in ratios of the figures as written, as the other checks here work theirs, and the value's own nearest double
    is judged. Only a P(A|B) no double holds (above nought and under about 1e-308) gets an error, never a verdict:
    a lost value comes out as nought and a claim of nought would match it. P(B) is nought only where the figures
    make it so; a P(B) the doubles merely lost is not."""
    name = "probability.bayes"
    pa = spec.get("p_a")
    pba = spec.get("p_b_given_a")
    pbna = spec.get("p_b_given_not_a")
    claimed = spec.get("claimed_p_a_given_b")
    if pa is None or pba is None or pbna is None or claimed is None:
        return na(name)
    try:
        pa_, pba_, pbna_, cl = float(pa), float(pba), float(pbna), float(claimed)
    except (TypeError, ValueError):
        return error(name, "all Bayes inputs must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("one of p_a, p_b_given_a, p_b_given_not_a and claimed_p_a_given_b"))
    if not (0 <= pa_ <= 1 and 0 <= pba_ <= 1 and 0 <= pbna_ <= 1):
        return error(name, "all probabilities must be in [0,1]")
    fa, fba, fbna = _figure(pa_), _figure(pba_), _figure(pbna_)       # as written: 0.3 is three tenths
    evidence = fba * fa + fbna * (1 - fa)
    if evidence == 0:
        return error(name, "P(B) = 0, conditional undefined")
    best = _own(fba * fa / evidence)
    p_b: Optional[float] = pba_ * pa_ + pbna_ * (1 - pa_)
    actual = pba_ * pa_ / p_b if p_b else None
    a, ba, bna = Fraction(pa_), Fraction(pba_), Fraction(pbna_)
    if actual is None or _lost(actual, ba * a / (ba * a + bna * (1 - a))):
        # The doubles lost it on the way. This was an error for every such value; the value worked in ratios
        # stands in wherever a double holds it, and P(B) is shown the same way (None where no double holds it).
        actual, p_b = best, _own(evidence)
    if actual is None:
        return error(name, _PAST.format("P(A|B)"))
    data = {"p_a": pa_, "p_b_given_a": pba_, "p_b_given_not_a": pbna_,
            "p_b": p_b,
            "actual_p_a_given_b": actual, "claimed_p_a_given_b": cl,
            "formula": "P(A|B) = P(B|A) P(A) / (P(B|A) P(A) + P(B|¬A) P(¬A))"}
    # A share of the larger of the value and the claim, and nothing flat under it. Where the old floor of 0.0001 did
    # not bind, this window and this sentence are the ones the check always gave. A claim sent as written is judged
    # to the figures it states, against the value worked in ratios of the figures as written (_band).
    return _band(name, spec, actual, cl, "p_a_given_b", data, rel=1e-3, fmt="{:.6f}", fixed_to=1e-4, best=best)


# ── What a test result means ───────────────────────────────────────────

_PREDICTIVE_EXAMPLE = {"sensitivity": 0.99, "specificity": 0.95, "prevalence": 0.01, "claimed_predictive_value": 0.1667}
_PREDICTIVE_ASKS = {"sensitivity": "what share of those with the condition does the test find",
                    "specificity": "what share of those without the condition does the test clear",
                    "prevalence": "what share of the people being tested have the condition"}


def _share(value: Any, field: str) -> Fraction:
    """One figure of a test as the caller wrote it: a share from 0 to 1, exactly (a double is the number its shortest
    decimal writes, so 0.807 is 807/1000). Raises ValueError with the words to send back."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{field} must be a number from 0 to 1 (0.71 for 71%)")
    try:
        number = float(value)
    except (ValueError, OverflowError):
        raise ValueError(f"{field} must be a number from 0 to 1 (0.71 for 71%)") from None
    if not math.isfinite(number):
        raise ValueError(f"{field} must be a number from 0 to 1 (0.71 for 71%)")
    if not 0.0 <= number <= 1.0:
        percent = f": send {number / 100:.12g} for {number:.12g}%" if 1.0 < number <= 100.0 else ""
        raise ValueError(f"{field} must be a share from 0 to 1, and {number:.12g} is outside that{percent}")
    return Fraction(repr(number))


def _people(count: Fraction) -> str:
    """A number of people for a sentence: to the nearest whole from a hundred up, to three figures below it."""
    return f"{float(count):,.0f}" if count >= 100 else f"{float(count):.3g}"


def verify_predictive_value(spec: Dict[str, Any]) -> VerifierResult:
    """What a test result means for the person tested. A test is published by two figures: its sensitivity, the share
    of those WITH the condition it finds, and its specificity, the share of those WITHOUT it that it clears. Neither
    says what a result means. That takes a third fact, the prevalence: the share of the people being tested who have
    the condition. Of those tested,

        with the condition and positive      sensitivity * prevalence
        without it and positive              (1 - specificity) * (1 - prevalence)
        with it and negative                 (1 - sensitivity) * prevalence
        without it and negative              specificity * (1 - prevalence)

    and the value of a positive result is the first over the first two, the value of a negative result the last over
    the last two (Bayes' rule, written out for a test). The same test reads differently in a clinic where half have the
    condition and in a population where three in a hundred do, so a predictive value carried from one group to
    another is refuted here. One claimed without one of the three figures is not settled: it stays open, neither
    confirmed nor refuted, the missing fact is asked for (`need`), and beside another check's confirmation it keeps
    the step from CONFIRMED (`limit`: all that is proved of it is that it lies from 0 to 1).

      PROB_VERIFY: {"sensitivity": 0.99, "specificity": 0.95, "prevalence": 0.01, "claimed_predictive_value": 0.1667}
      test_result: "positive" (the default) or "negative" picks which result the claim is about.

    Every figure is a share from 0 to 1, never a percentage: 71 is refused with the number to send. The arithmetic is
    exact (ratios of whole numbers), so a specificity close to 1 loses nothing, and the claim is judged against the
    value itself: within one part in a thousand of it, a tolerance a caller may tighten (tolerance_relative) and never
    loosen, or, where the claim is sent as written (claimed_literal), to the figures it states. No flat floor: a value
    of one in a million is not confirmed by a claim of nought. With no claim sent nothing is judged: the reply says
    what the result means and asks for the claim. Where nobody would get the result asked about (no one tests positive,
    or no one tests negative) there is no value to give, and that is an error, never a verdict."""
    name = "probability.predictive_value"
    sensitivity, specificity = spec.get("sensitivity"), spec.get("specificity")
    prevalence, claimed = spec.get("prevalence"), spec.get("claimed_predictive_value")
    result = spec.get("test_result")
    given = (("sensitivity", sensitivity), ("specificity", specificity), ("prevalence", prevalence))
    missing = [field for field, value in given if value is None]
    if missing and claimed is None:
        return na(name)
    try:
        sens, spcf, prev = (None if value is None else _share(value, field) for field, value in given)
        said = None if claimed is None else float(_share(claimed, "claimed_predictive_value"))
    except ValueError as e:
        return error(name, str(e))
    result = "positive" if result is None else result.strip().lower() if isinstance(result, str) else result
    if result not in ("positive", "negative"):
        return error(name, 'test_result must be "positive" or "negative"')
    if missing:
        # A claim was read and the facts sent do not settle it: it stays open, with the one limit that is proved.
        need, ask = " with ".join(missing), "; ".join(_PREDICTIVE_ASKS[field] for field in missing)
        return na(name, f"a predictive value is not settled without the {' and the '.join(missing)}: claimed "
                        f"{said:g} is neither confirmed nor refuted. Missing: {need}",
                  {"test_result": result, "claimed_predictive_value": said, "need": need,
                   "framing_question": ask[0].upper() + ask[1:] + "?", "example": dict(_PREDICTIVE_EXAMPLE),
                   "limit": {"what": "predictive_value", "at_least": 0.0, "at_most": 1.0,
                             "holds_for": "every test and every prevalence"}})

    found, false_alarms = sens * prev, (1 - spcf) * (1 - prev)        # with the condition, and without it: positive
    missed, cleared = (1 - sens) * prev, spcf * (1 - prev)            # with the condition, and without it: negative
    positives, negatives = found + false_alarms, missed + cleared
    ppv = found / positives if positives else None
    npv = cleared / negatives if negatives else None
    exact = ppv if result == "positive" else npv
    if exact is None:
        return error(name, f"with these figures nobody tests {result}, so a {result} result has no meaning to give")

    rare = min(prev, 1 - prev)
    people = 1000
    while rare and rare * people < 10 and people < 10 ** 9:           # enough people that the rarer group is ten
        people *= 10
    have, clear_of = prev * people, (1 - prev) * people
    actual = float(exact)
    if _lost(actual, exact):
        return error(name, f"the value of a {result} result is above nought and smaller than this check can hold "
                           f"(below about 1e-308), so a claim about it cannot be compared")
    share = f"{100 * actual:.3g}%"
    if result == "positive":
        words = (f"Of {people:,} people tested, {_people(have)} have the condition and {_people(found * people)} of "
                 f"them test positive; {_people(clear_of)} do not have it and {_people(false_alarms * people)} of them "
                 f"test positive as well. So {_people(found * people)} of the {_people(positives * people)} who test "
                 f"positive have the condition: {share}")
    else:
        words = (f"Of {people:,} people tested, {_people(clear_of)} do not have the condition and "
                 f"{_people(cleared * people)} of them test negative; {_people(have)} have it and "
                 f"{_people(missed * people)} of them test negative as well. So {_people(cleared * people)} of the "
                 f"{_people(negatives * people)} who test negative do not have the condition: {share}")
    data: Dict[str, Any] = {
        "test_result": result, "sensitivity": float(sens), "specificity": float(spcf), "prevalence": float(prev),
        "positive_predictive_value": None if ppv is None else float(ppv),
        "negative_predictive_value": None if npv is None else float(npv),
        "share_testing_positive": float(positives),
        "of_people": {"tested": people, "with_condition": float(have), "without_condition": float(clear_of),
                      "true_positives": float(found * people), "false_positives": float(false_alarms * people),
                      "false_negatives": float(missed * people), "true_negatives": float(cleared * people)},
        "in_words": words,
        "formula": ("positive: sensitivity * prevalence / (sensitivity * prevalence + (1 - specificity) * "
                    "(1 - prevalence)); negative: specificity * (1 - prevalence) / (specificity * (1 - prevalence) "
                    "+ (1 - sensitivity) * prevalence)"),
    }
    if said is None:
        holds = "have" if result == "positive" else "do not have"
        return na(name, f"no claimed_predictive_value was sent, so nothing was judged. Of those who test {result}, "
                        f"{share} {holds} the condition",
                  dict(data, actual_predictive_value=actual, need="claimed_predictive_value",
                       framing_question=f"What is a {result} result claimed to mean: what share of those who test "
                                        f"{result} {holds} the condition?",
                       example=dict(_PREDICTIVE_EXAMPLE)))
    # the scale of the value, never a flat floor: at a value of nought only a claim of nought is inside
    try:
        tol, info = window_for(spec, "claimed_literal", clamp_tol(spec, "tolerance_relative", 1e-3) * actual, 1.0,
                               actual, claimed=said)
    except TypeError as e:                                            # a `hedged` that is no true or false
        return error(name, str(e))
    return band(name, actual, said, tol, "predictive_value", dict(data, **info))


def verify_conditional_probability(spec: Dict[str, Any]) -> VerifierResult:
    name = "probability.conditional"
    p_ab = spec.get("p_a_and_b")
    p_b = spec.get("p_b")
    claimed = spec.get("claimed_p_a_given_b")
    if p_ab is None or p_b is None or claimed is None:
        return na(name)
    try:
        pab, pb, cl = float(p_ab), float(p_b), float(claimed)
    except (TypeError, ValueError):
        return error(name, "p_a_and_b, p_b, claimed_p_a_given_b must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("one of p_a_and_b, p_b and claimed_p_a_given_b"))
    if pb == 0:
        return error(name, "P(B) = 0, conditional undefined")
    if not (0 <= pab <= 1 and 0 <= pb <= 1):
        return error(name, "probabilities must be in [0,1]")
    if pab > pb * (1 + 1e-9):                                         # a billionth of P(B), and nothing flat
        return error(name, f"P(A∩B) cannot exceed P(B); got {pab} > {pb}")
    ratio = _figure(pab) / _figure(pb)
    actual = _held(pab / pb, ratio)
    if actual is None:
        return error(name, _PAST.format("P(A|B)"))
    data = {"p_a_and_b": pab, "p_b": pb,
            "actual_p_a_given_b": actual, "claimed_p_a_given_b": cl,
            "formula": "P(A|B) = P(A∩B) / P(B)"}
    return _band(name, spec, actual, cl, "p_a_given_b", data, rel=1e-3, fmt="{:.6f}", fixed_to=1e-4, best=_own(ratio))


def verify_independence(spec: Dict[str, Any]) -> VerifierResult:
    """A and B are independent iff P(A∩B) = P(A) P(B).

    Each of the three figures is a probability, so each is from 0 to 1, and one that is not gets an error. They
    once got a verdict: a P(A) of 5, and one that is not a number, were confirmed as not independent, and an
    infinite one as independent. Nothing more is asked of the three together (that P(A∩B) is no more than P(A)
    or P(B), and no less than P(A) + P(B) - 1). Within 0 to 1 the product always lies inside those bounds, so
    figures outside them are never confirmed independent, and not independent is true of them; and figures
    honestly rounded (2/3, 2/3 and 1/3 written 0.67, 0.67 and 0.33) fall a hundredth outside."""
    name = "probability.independence"
    pa = spec.get("p_a")
    pb = spec.get("p_b")
    pab = spec.get("p_a_and_b")
    claimed = spec.get("claimed_independent")
    if pa is None or pb is None or pab is None or claimed is None:
        return na(name)
    try:
        pa_, pb_, pab_ = float(pa), float(pb), float(pab)
    except (TypeError, ValueError):
        return error(name, "p_a, p_b, p_a_and_b must be numeric")
    except OverflowError:
        return error(name, _TOO_LONG.format("one of p_a, p_b and p_a_and_b"))
    try:
        cl = _exact_bool(claimed, "claimed_independent")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if not (0 <= pa_ <= 1 and 0 <= pb_ <= 1 and 0 <= pab_ <= 1):      # what is not a number fails this too
        return error(name, "probabilities must be in [0,1]")
    product = _held(pa_ * pb_, _figure(pa_) * _figure(pb_))
    if product is None:
        return error(name, _PAST.format("product P(A) P(B)"))
    # within a thousandth of the larger of the two, and nothing flat: two events of one in a hundred each that never
    # happen together are not independent, and a flat 0.0001 said they were
    is_indep = abs(pab_ - product) <= 1e-3 * max(abs(pab_), abs(product))
    data = {"p_a": pa_, "p_b": pb_, "p_a_and_b": pab_,
            "p_a_times_p_b": product,
            "actual_independent": is_indep, "claimed_independent": cl,
            "formula": "A ⊥ B ⟺ P(A∩B) = P(A) P(B)"}
    if is_indep == cl:
        return confirm(name, f"independence={is_indep} (matches claim)", data)
    return mismatch(name, f"actual independence={is_indep}, claimed {cl}", data)


# ── Dispatcher ─────────────────────────────────────────────────────────

def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    results: List[VerifierResult] = []
    pv = packet.get("PROB_VERIFY") or {}
    # Discrete
    if pv.get("outcomes") is not None and pv.get("probabilities") is not None:
        if pv.get("claimed_expected_value") is not None:
            results.append(verify_expected_value(pv))
        if pv.get("claimed_variance") is not None:
            results.append(verify_variance(pv))
    # Binomial
    if pv.get("binomial_n") is not None and pv.get("binomial_p") is not None:
        if pv.get("binomial_k") is not None and pv.get("claimed_binomial_probability") is not None:
            results.append(verify_binomial_probability(pv))
        if pv.get("claimed_binomial_mean") is not None:
            results.append(verify_binomial_mean(pv))
    # Normal
    if all(pv.get(k) is not None for k in ("normal_mu", "normal_sigma", "normal_x", "claimed_normal_cdf")):
        results.append(verify_normal_cdf(pv))
    if pv.get("k_std") is not None and pv.get("claimed_normal_within_std") is not None:
        results.append(verify_normal_within_std(pv))
    # Poisson
    if all(pv.get(k) is not None for k in ("poisson_lambda", "poisson_k", "claimed_poisson_probability")):
        results.append(verify_poisson_probability(pv))
    # Bayes
    if all(pv.get(k) is not None for k in ("p_a", "p_b_given_a", "p_b_given_not_a", "claimed_p_a_given_b")):
        results.append(verify_bayes(pv))
    # What a test result means: a claim, or the three figures alone (then it answers and judges nothing)
    if (pv.get("claimed_predictive_value") is not None
            or all(pv.get(k) is not None for k in ("sensitivity", "specificity", "prevalence"))):
        results.append(verify_predictive_value(pv))
    # Conditional
    if pv.get("p_a_and_b") is not None and pv.get("p_b") is not None and pv.get("claimed_p_a_given_b") is not None and pv.get("p_b_given_a") is None:
        # Only fire if Bayes path isn't fired (would have p_b_given_a)
        results.append(verify_conditional_probability(pv))
    # Independence
    if all(pv.get(k) is not None for k in ("p_a", "p_b", "p_a_and_b", "claimed_independent")):
        results.append(verify_independence(pv))
    if not results:
        results.append(na("probability", "no PROB_VERIFY artifacts present"))
    return results


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "odds", "chance", "chances", "likelihood", "dice", "roll", "rolling", "coin", "flip", "probability", "lottery",
)
