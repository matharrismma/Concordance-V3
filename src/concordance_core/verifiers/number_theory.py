"""Number theory verifier (formal-reasoning grid axis sibling to math + logic).

Primality, GCD, factorial, and modular inverse. All deterministic via
stdlib math; no external dependency.

Checks:
  * number_theory.primality       — claimed prime/composite matches
  * number_theory.gcd             — Euclid's algorithm
  * number_theory.factorial       — n! exact
  * number_theory.modular_inverse — a · inv ≡ 1 mod m

NUM_VERIFY shape (any subset):
    {
      "n_prime": 17, "claimed_prime": true,
      "gcd_a": 12, "gcd_b": 18, "claimed_gcd": 6,
      "factorial_n": 5, "claimed_factorial": 120,
      "mod_a": 3, "mod_m": 11, "claimed_inverse": 4,   # 3·4 = 12 ≡ 1 mod 11
    }
"""
from __future__ import annotations
import math
import operator
from functools import lru_cache
from typing import Any, Dict, List, Tuple

from .base import VerifierResult, na, confirm, mismatch, error
from .base import dispatch  # declarative run() driver
from ._integer import _claimed_integer, _exact_integer, _exact_bool  # THE RULE (verifiers/_integer.py)
from . import certificate as _cert  # independently checkable certificates (verifiers/certificate.py)


def _is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n < 4:
        return True
    if n % 2 == 0:
        return False
    r = math.isqrt(n)
    for i in range(3, r + 1, 2):
        if n % i == 0:
            return False
    return True


def verify_primality(spec: Dict[str, Any]) -> VerifierResult:
    name = "number_theory.primality"
    n = spec.get("n_prime")
    claimed = spec.get("claimed_prime")
    if n is None or claimed is None:
        return na(name)
    try:                                   # an input (THE RULE)
        nf = _exact_integer(n, "n_prime")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if nf < 0:
        return error(name, "primality is defined for non-negative integers")
    actual = _is_prime(nf)
    data = {"n": nf, "actual_prime": actual, "claimed_prime": _exact_bool(claimed, "claimed_prime"),
            "rule": "primality via trial division up to √n"}
    if 2 <= nf <= _cert.PRODUCE_MAX_N:       # the verdict's proof, checkable without this verifier (certificate.py)
        cert = _cert.primality(nf)
        if (cert["claim"]["verdict"] == "prime") == actual and _cert.check(cert)[0]:
            data["certificate"] = cert
    if actual == _exact_bool(claimed, "claimed_prime"):
        return confirm(name, f"{nf} is{' ' if actual else ' NOT '}prime (matches claim)", data)
    return mismatch(name, f"{nf} is{' ' if actual else ' NOT '}prime, claimed {_exact_bool(claimed, 'claimed_prime')}", data)


def verify_gcd(spec: Dict[str, Any]) -> VerifierResult:
    name = "number_theory.gcd"
    a = spec.get("gcd_a")
    b = spec.get("gcd_b")
    claimed = spec.get("claimed_gcd")
    if a is None or b is None or claimed is None:
        return na(name)
    try:                                   # a and b are inputs; the gcd is a claimed result (THE RULE)
        af, bf = _exact_integer(a, "gcd_a"), _exact_integer(b, "gcd_b")
        c = _claimed_integer(claimed, "claimed_gcd")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    actual = math.gcd(af, bf)
    data = {"a": af, "b": bf, "actual_gcd": actual, "claimed_gcd": c,
            "rule": "Euclidean algorithm (math.gcd)"}
    if actual == c:
        return confirm(name, f"gcd({af}, {bf}) = {actual} (matches claim)", data)
    return mismatch(name, f"gcd({af}, {bf}) = {actual}, claimed {c}", data)


def verify_factorial(spec: Dict[str, Any]) -> VerifierResult:
    name = "number_theory.factorial"
    n = spec.get("factorial_n")
    claimed = spec.get("claimed_factorial")
    if n is None or claimed is None:
        return na(name)
    try:                                   # n is an input; n! is a claimed result (THE RULE)
        nf = _exact_integer(n, "factorial_n")
        c = _claimed_integer(claimed, "claimed_factorial")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if nf < 0:
        return error(name, f"factorial undefined for negative n, got {nf}")
    if nf > 1000:
        return error(name, f"factorial input {nf} too large for this verifier")
    actual = math.factorial(nf)
    data = {"n": nf, "actual_factorial": actual, "claimed_factorial": c}
    if actual == c:
        return confirm(name, f"{nf}! = {actual} (matches claim)", data)
    return mismatch(name, f"{nf}! = {actual}, claimed {c}", data)


def verify_modular_inverse(spec: Dict[str, Any]) -> VerifierResult:
    """Verify a · claimed ≡ 1 (mod m). Inverse exists iff gcd(a, m) = 1."""
    name = "number_theory.modular_inverse"
    a = spec.get("mod_a")
    m = spec.get("mod_m")
    claimed = spec.get("claimed_inverse")
    if a is None or m is None or claimed is None:
        return na(name)
    try:                                   # a and m are inputs; the inverse is a claimed result (THE RULE)
        af, mf = _exact_integer(a, "mod_a"), _exact_integer(m, "mod_m")
        c = _claimed_integer(claimed, "claimed_inverse", as_number=True)
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if mf <= 1:
        return error(name, f"modulus must be >= 2, got {mf}")
    if math.gcd(af, mf) != 1:
        return mismatch(name,
                        f"gcd({af}, {mf}) = {math.gcd(af, mf)} ≠ 1; modular inverse does not exist",
                        {"a": af, "m": mf, "gcd": math.gcd(af, mf)})
    actual_inverse = pow(af, -1, mf)
    if not isinstance(c, int):             # a claim with a fraction is no residue: 2 · 0.5 is 1, and still no inverse
        return mismatch(name, f"a modular inverse is a whole number; claimed {c}, correct inverse is {actual_inverse}",
                        {"a": af, "m": mf, "claimed_inverse": c, "actual_inverse": actual_inverse,
                         "rule": "a · inv ≡ 1 (mod m)"})
    product_mod = (af * c) % mf
    data = {"a": af, "m": mf, "claimed_inverse": c,
            "actual_inverse": actual_inverse,
            "a_times_claimed_mod_m": product_mod,
            "rule": "a · inv ≡ 1 (mod m)"}
    if product_mod == 1:
        return confirm(name,
                       f"{af}·{c} mod {mf} = 1; {c} is the modular inverse",
                       data)
    return mismatch(name,
                    f"{af}·{c} mod {mf} = {product_mod} ≠ 1; correct inverse is {actual_inverse}",
                    data)


# ── OEIS-style integer sequence checks ─────────────────────────────────
# These are deterministic stdlib computations. Each is keyed to its OEIS
# A-number so the data field carries the canonical reference.

def _fibonacci(n: int) -> int:
    if n < 0:
        raise ValueError("Fibonacci undefined for negative index")
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def _nth_prime(n: int) -> int:
    """The n-th prime, 1-indexed: nth(1)=2, nth(5)=11. Bounded by the sequence cap in the caller."""
    if n < 1:
        raise ValueError("the n-th prime is 1-indexed (n >= 1)")
    count, cand = 0, 1
    while count < n:
        cand += 1
        if _is_prime(cand):
            count += 1
    return cand


def _catalan(n: int) -> int:
    if n < 0:
        raise ValueError("Catalan undefined for negative index")
    # C(n) = (2n)! / (n! * (n+1)!)  — exact via math.comb
    return math.comb(2 * n, n) // (n + 1)


def _triangular(n: int) -> int:
    if n < 0:
        raise ValueError("Triangular undefined for negative index")
    return n * (n + 1) // 2


def _is_perfect_number(n: int) -> bool:
    """Sum of proper divisors equals n. The known perfect numbers are
    6, 28, 496, 8128, 33550336, ... (OEIS A000396)."""
    if n < 2:
        return False
    total = 1
    r = math.isqrt(n)
    for i in range(2, r + 1):
        if n % i == 0:
            total += i
            if i != n // i:
                total += n // i
    return total == n


_SEQUENCES: Dict[str, Dict[str, Any]] = {
    "prime":       {"oeis": "A000040", "fn": _nth_prime, "name": "prime"},        # 1-indexed: 2,3,5,7,11,…
    "fibonacci":   {"oeis": "A000045", "fn": _fibonacci, "name": "Fibonacci"},
    "catalan":     {"oeis": "A000108", "fn": _catalan,   "name": "Catalan"},
    "triangular":  {"oeis": "A000217", "fn": _triangular,"name": "triangular"},
}


def verify_sequence_term(spec: Dict[str, Any]) -> VerifierResult:
    """Check a claim of the form 'the n-th term of <sequence> is X'."""
    name = "number_theory.sequence"
    seq_name = (spec.get("sequence") or "").strip().lower()
    n = spec.get("sequence_index")
    claimed = spec.get("claimed_term")
    if not seq_name or n is None or claimed is None:
        return na(name)
    entry = _SEQUENCES.get(seq_name)
    if not entry:
        return na(name)
    try:                                   # the index is an input; the term is a claimed result (THE RULE)
        ni = _exact_integer(n, "sequence_index"); ct = _claimed_integer(claimed, "claimed_term")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if ni < 0 or ni > 2000:
        return error(name, f"sequence_index out of supported range [0, 2000]: {ni}")
    try:
        actual = entry["fn"](ni)
    except Exception as exc:
        return error(name, f"sequence eval failed: {exc}")
    data = {
        "sequence": seq_name,
        "oeis": entry["oeis"],
        "index": ni,
        "actual_term": actual,
        "claimed_term": ct,
        "source": f"OEIS {entry['oeis']}",
    }
    if actual == ct:
        return confirm(
            name,
            f"{entry['name']}({ni}) = {actual} (matches claim, OEIS {entry['oeis']})",
            data,
        )
    return mismatch(
        name,
        f"{entry['name']}({ni}) = {actual}, claimed {ct}",
        data,
    )


def verify_perfect_number(spec: Dict[str, Any]) -> VerifierResult:
    """Verify a claim that n is (or isn't) a perfect number. OEIS A000396."""
    name = "number_theory.perfect_number"
    n = spec.get("n_perfect")
    claimed = spec.get("claimed_perfect")
    if n is None or claimed is None:
        return na(name)
    try:                                   # an input (THE RULE)
        nf = _exact_integer(n, "n_perfect")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if nf < 1 or nf > 10_000_000:
        return error(name, "n_perfect out of supported range")
    actual = _is_perfect_number(nf)
    cl = _exact_bool(claimed, "claimed_perfect")
    data = {"n": nf, "actual_perfect": actual, "claimed_perfect": cl,
            "source": "OEIS A000396", "rule": "sum of proper divisors equals n"}
    if actual == cl:
        return confirm(name, f"is_perfect({nf}) = {actual} (matches claim)", data)
    return mismatch(name, f"is_perfect({nf}) = {actual}, claimed {cl}", data)


_SIEVE_CAP = 20_000_000            # up to here pi(x) is counted; past it a claim is held to a window
_WINDOW_CHECKED_TO = 1101 * 10 ** 23   # 1.101e26: Johnston (2022), from the zeros checked to height 3e12
_WINDOW_CAP = 10 ** 300            # past this a plain float cannot hold the count a reader is shown


def _prime_count_window(name: str, x: int, claimed: Any, from_float: bool) -> VerifierResult:
    """Past the sieve nothing is counted. A claimed pi(x) is held to the window a true count must lie in,
    |pi(x) - li(x)| < sqrt(x) ln(x) / (8 pi) (Schoenfeld 1976, for every x >= 2657 if the Riemann hypothesis
    holds). Outside it is a counterexample. Inside it has survived one refutation and is NOT shown to be the count, so
    the result carries an incomplete `coverage` and the derivation reads PARTIAL, never HOLDS.

    What the window rests on is named in `data.rests_on`, because the engine re-derives neither: up to 1.101e26 a
    finite computation is enough (the zeros checked to height 3e12); past that it is the 2026 machine-checked proof
    of the hypothesis. li is computed here to 20 digits past the units place, and the edges are whole numbers."""
    if from_float:
        return error(name, "past 2e7, send limit and claimed_prime_count as whole numbers (or their digits as text), "
                           "not as floats: a float's own rounding can be wider than the window")
    if x > _WINDOW_CAP:
        return na(name, "limit exceeds 10^300, the largest this check holds a prime count to")
    try:
        import mpmath as mp
    except ImportError:
        return na(name, "past 2e7 a prime count is held to a window, which needs mpmath (the math extra)")
    with mp.workdps(len(str(x)) + 20):
        li = mp.li(x)
        half = mp.sqrt(x) * mp.log(x) / (8 * mp.pi)
        low, high = int(mp.floor(li - half)) + 1, int(mp.ceil(li + half)) - 1     # whole counts strictly inside
        centre, width = int(mp.nint(li)), int(mp.floor(half))
    checked = x <= _WINDOW_CHECKED_TO
    rests_on = ("Schoenfeld's bound, for x up to 1.101e26 from the zeros of zeta checked to height 3e12 "
                "(D. R. Johnston, Ramanujan J., 2022, arXiv:2109.02249); no proof of the Riemann hypothesis is used"
                if checked else
                "the Riemann hypothesis, by the machine-checked Lean proof of 2026 (L. Alpoge), through Schoenfeld, "
                "Math. Comp. 30 (1976) 337-360; both cited, neither re-run here")
    ground = ("by the zeros of zeta checked to height 3e12" if checked
              else "by the cited 2026 proof of the Riemann hypothesis")       # first: a seal keeps 300 characters
    whole = isinstance(claimed, int)
    inside = whole and low <= claimed <= high
    off = claimed - centre if whole else None
    data = {"limit": x, "claimed": claimed, "li": centre, "method": "window, not a count", "rests_on": rests_on,
            "band": {"what": "prime_count", "low": low, "high": high, "actual": centre, "claimed": claimed,
                     "tolerance": width, "inside": inside, "off_by": off,
                     "used": abs(off) / width if whole else None, "unit": ""}}
    if inside:
        data["coverage"] = {"complete": False, "unread": 1, "unit": "part",
                            "left": [{"what": "the exact count", "why": "too many primes to count here"}]}
        return confirm(name, f"{ground}: pi({x}) claimed {claimed} is inside the window [{low}, {high}] a true count must lie "
                             f"in; not counted, so not shown to be the exact number", data)
    data["counterexample"] = {"what": "prime_count", "claimed": claimed, "recomputed": centre, "band": [low, high],
                              "off_by": off}
    if not whole:
        return mismatch(name, f"claimed pi({x}) = {claimed}, but a count of primes is a whole number", data)
    return mismatch(name, f"{ground}: pi({x}) claimed {claimed} is outside the window [{low}, {high}] every true count lies in", data)


def verify_prime_counting(spec: Dict[str, Any]) -> VerifierResult:
    """The Prime Number Theorem — the bridge from the primes to the logarithm.

    pi(x), the count of primes <= x, is computed EXACTLY by sieve, and the claim is checked against
    it. The worked trail shows the PNT asymptotic pi(x) ~ x/ln(x): the discrete count of the primes
    is governed, in the large, by a continuous logarithm. This is the one calculation that joins
    number theory to the analytic (log) world — the seam analytic number theory lives on, and (by
    the Atlas's own topology) the single connection that closes its one irreducible void.

    Past 2e7 the primes are not counted: the claim is held to a window (_prime_count_window).
    """
    import math
    name = "number_theory.prime_counting"
    given, given_claim = spec.get("limit"), spec.get("claimed_prime_count")
    if given is None or given_claim is None:
        return na(name)
    try:                                   # the limit is an input; the count is a claimed result (THE RULE)
        x = _exact_integer(given, "limit")
        claimed = _claimed_integer(given_claim, "claimed_prime_count")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if x < 2:
        actual = 0
    elif x > _SIEVE_CAP:
        return _prime_count_window(name, x, claimed, isinstance(given, float) or isinstance(given_claim, float))
    else:
        sieve = bytearray([1]) * (x + 1)
        sieve[0] = sieve[1] = 0
        for i in range(2, int(x ** 0.5) + 1):
            if sieve[i]:
                sieve[i * i::i] = bytearray(len(range(i * i, x + 1, i)))
        actual = sum(sieve)
    est = x / math.log(x) if x > 1 else 0.0  # PNT asymptotic pi(x) ~ x/ln(x)
    data = {"pi": actual, "pnt_estimate_x_over_lnx": est, "claimed": claimed,
            "law": "pi(x) ~ x / ln(x)  (Prime Number Theorem)"}
    if actual == claimed:
        return confirm(name, f"pi({x}) = {actual}; PNT estimate x/ln(x) = {est:.1f} (matches claim)", data)
    return mismatch(name, f"pi({x}) = {actual}, claimed {claimed}; PNT estimate x/ln(x) = {est:.1f}", data)


def _divisors(n: int):
    out = []
    d = 1
    while d * d <= n:
        if n % d == 0:
            out.append(d)
            if d != n // d:
                out.append(n // d)
        d += 1
    return sorted(out)


def verify_divisor_count(spec):
    """τ(n): the number of positive divisors of n — "12 has 6 divisors", "the number of divisors of 60 is 12".
    Exact and deterministic (2026-10-03; the reason 12 and 60 organize wholes: the most divisors for their
    size). Optionally the divisors themselves (claimed_divisors) are compared as a set."""
    name = "number_theory.divisor_count"
    try:                                   # an input (THE RULE)
        n = _exact_integer(spec.get("divisors_of"), "divisors_of")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if n < 1 or n > 10**12:
        return error(name, f"divisors_of {n} out of range (1..1e12)")
    actual = _divisors(n)
    data = {"n": n, "divisors": actual if len(actual) <= 64 else actual[:64], "actual_count": len(actual)}
    claimed_count = spec.get("claimed_divisor_count")
    claimed_set = spec.get("claimed_divisors")
    problems = []
    if claimed_count is not None:
        try:                               # a claimed result (THE RULE)
            cc = _claimed_integer(claimed_count, "claimed_divisor_count")
        except (TypeError, ValueError) as e:
            return error(name, str(e))
        data["claimed_divisor_count"] = cc
        if cc != len(actual):
            problems.append(f"{n} has {len(actual)} divisors, not {cc}")
    if claimed_set is not None:
        try:                               # each claimed divisor is a claimed result (THE RULE)
            cs = sorted(_claimed_integer(x, "claimed_divisors", as_number=True) for x in claimed_set)
        except (TypeError, ValueError) as e:
            return error(name, str(e))
        data["claimed_divisors"] = cs
        if cs != actual:
            problems.append(f"divisors of {n} are {actual}, not {cs}")
    if claimed_count is None and claimed_set is None:
        return na(name)
    if problems:
        return mismatch(name, "; ".join(problems), data)
    return confirm(name, f"{n} has {len(actual)} divisors: {actual if len(actual) <= 16 else str(actual[:16]) + '…'}", data)


_TWO_PI = 6.283185307179586
_RS_FLOAT_FROM = 500.0          # below this the first-order Riemann–Siegel error (~ t^-3/4) is too large; mpmath there
_DIP = 0.08                     # |Z| this small at two neighbouring samples without a crossing: look closer, exactly
_MAX_HEIGHT = 1000000.0


def _grid_divisor() -> float:
    """Samples per mean zero spacing on the critical-line scan (default 24). A coarser grid is SOUND — it can only
    FAIL to match Backlund's independent count, never falsely match — so at great heights, where the cost is the
    grid, CONCORDANCE_RIEMANN_GRID may lower it (validated against a known N(T) before it is trusted)."""
    import os as _os
    try:
        d = float(_os.environ.get("CONCORDANCE_RIEMANN_GRID", "") or 24.0)
    except ValueError:
        d = 24.0
    return d if d >= 3.0 else 24.0


def _theta(t: float) -> float:
    import math
    return t / 2 * math.log(t / _TWO_PI) - t / 2 - math.pi / 8 + 1 / (48 * t) + 7 / (5760 * t ** 3)


def _rs_z(t: float) -> float:
    """Hardy's Z(t) by the Riemann–Siegel formula in floats: the main sum and the first correction term
    (error ~ t^(-3/4)). A hundred times faster than mpmath; wherever |Z| is small the exact function decides."""
    import math
    a = math.sqrt(t / _TWO_PI)
    m = int(a)                             # N = floor(sqrt(t / 2 pi)), the formula's own (tests/integer_fields.json)
    th = _theta(t)
    acc = 0.0
    for n in range(1, m + 1):
        acc += math.cos(th - t * math.log(n)) / math.sqrt(n)
    q = a - m
    c0 = math.cos(_TWO_PI * (q * q - q - 1 / 16)) / math.cos(_TWO_PI * q)
    return 2 * acc + (-1) ** (m - 1) * a ** -0.5 * c0


def _z(t: float) -> float:
    """Exact (mpmath) below the seam and one step past it, so no span ever mixes the two methods."""
    import mpmath as mp
    return float(mp.siegelz(t)) if t < _RS_FLOAT_FROM + 1.0 else _rs_z(t)


def _changes(vals) -> int:
    return sum(1 for i in range(1, len(vals)) if (vals[i - 1] < 0) != (vals[i] < 0))


def _exact_changes(a: float, b: float, n: int = 48) -> int:
    import mpmath as mp
    vals = [float(mp.siegelz(a + (b - a) * k / n)) for k in range(n + 1)]
    return _changes(vals)


def _grid(a: float, b: float, h: float):
    """The scan grid from a to b: a quarter apart below the seam, h above — streamed, never stored."""
    t = a
    yield t
    while t < b:
        t = min(t + (0.25 if t < _RS_FLOAT_FROM + 1.0 else h), b)
        yield t


def _above_seam_values(a: float, b: float, h: float, block: int = 1 << 18):
    """Stream (t, Z(t)) across [a, b] with step h, evaluating Z in BLOCKS through the fastest backend present
    (C, then numpy, then pure python — riemann_accel). Every backend computes the same Riemann-Siegel formula;
    near a zero the caller recounts exactly, so the count does not depend on which backend ran."""
    from . import riemann_accel
    buf: list = []
    t = a
    while True:
        buf.append(t)
        if len(buf) >= block or t >= b:
            vals = riemann_accel.z_array(buf)
            for tt, vv in zip(buf, vals):
                yield tt, float(vv)
            buf = []
            if t >= b:
                return
        t = min(t + h, b)


def _dip_crossings(t0: float, t1: float, t2: float, v0: float, v1: float, v2: float):
    """A same-sign triple can hide a CLOSE PAIR the grid stepped over: Z dips toward zero between t0 and t2 but
    no sample landed in the dip. Fit the parabola through the three points; when its vertex is predicted to reach
    below zero (a crossing the grid missed), rescan [t0, t2] EXACTLY and return the true count there — else 0.
    Local and cheap: no argument-principle count. A principled near-miss detector, not a magic threshold; the
    exact recount is the judge, and the strip count downstream is the independent authority."""
    if (v0 < 0) != (v1 < 0) or (v1 < 0) != (v2 < 0):
        return 0                                                   # a crossing already sits in this triple
    s = 1.0 if v1 > 0 else -1.0
    u0, u1, u2 = s * v0, s * v1, s * v2
    if u1 > u0 or u1 > u2:
        return 0                                                   # the middle is not a dip
    curv = u0 - 2.0 * u1 + u2
    if curv <= 0:
        return 0                                                   # concave: no interior minimum to worry about
    vertex_min = u1 - (u2 - u0) ** 2 / (8.0 * curv)
    if vertex_min >= 0.0:
        return 0                                                   # the model stays above zero: no missed pair
    return _exact_changes(t0, t2, 96)


def _count_above_np(start: float, b: float, h: float, carry_t, carry_v, block: int = 1 << 22) -> int:
    """The vectorised twin of the streamed count above the seam: sign changes on the grid, with the SAME tol and
    parabolic-dip exact corrections, but the bulk work in numpy so a half-billion-point sweep needs no
    half-billion-step python loop. Candidate spans (within-error pairs, parabola dips) are merged and recounted
    exactly once each — never twice. Identical counts to the streamed path (pinned); used only when numpy is
    present, above the seam."""
    import math
    from . import riemann_accel
    np = riemann_accel._numpy()
    count = 0
    n_total = math.ceil((b - start) / h) + 1     # the grid's own point count (tests/integer_fields.json)
    done = 0
    while done < n_total:
        k = min(block, n_total - done)
        t_lo = start + done * h
        if t_lo + (k - 1) * h <= b:
            ts, vs = riemann_accel.uniform_grid(t_lo, h, k), riemann_accel.z_uniform(t_lo, h, k)
        else:                                        # the last block ends at b, off the grid
            ts = np.minimum(t_lo + np.arange(k) * h, b)
            vs = np.asarray(riemann_accel.z_array(ts), float)
        if carry_t is not None:
            ts = np.concatenate(([carry_t], ts))
            vs = np.concatenate(([carry_v], vs))
        sb = vs < 0.0
        cross = sb[:-1] != sb[1:]
        count += int(cross.sum())
        tol = 3.0 * np.power(ts[1:], -0.75)
        tolpair = (~cross) & (np.maximum(np.abs(vs[:-1]), np.abs(vs[1:])) < tol)
        v0, v1, v2 = vs[:-2], vs[1:-1], vs[2:]
        same = (sb[:-2] == sb[1:-1]) & (sb[1:-1] == sb[2:])
        s = np.where(v1 > 0, 1.0, -1.0)
        u0, u1, u2 = s * v0, s * v1, s * v2
        curv = u0 - 2 * u1 + u2
        with np.errstate(divide="ignore", invalid="ignore"):
            vmin = u1 - (u2 - u0) ** 2 / (8 * curv)
        dip = same & (u1 <= u0) & (u1 <= u2) & (curv > 0) & (vmin < 0.0)
        spans = [(int(i), int(i) + 1) for i in np.nonzero(tolpair)[0]]
        spans += [(int(j), int(j) + 2) for j in np.nonzero(dip)[0]]  # triple centred at j+1 -> indices j..j+2
        if spans:
            spans.sort()
            merged = []
            for lo, hi in spans:
                if merged and lo <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
                else:
                    merged.append((lo, hi))
            for lo, hi in merged:                                    # a crossing-free span: exact replaces coarse 0
                count += _exact_changes(float(ts[lo]), float(ts[hi]), 32 * (hi - lo) + 32)
        carry_t = float(ts[-1])
        carry_v = float(vs[-1])
        done += k
    return count


def _count_changes(a: float, b: float, h: float) -> int:
    """Sign changes of Z on the grid from a to b. Two local corrections keep the float scan honest, each judged
    by exact mpmath so the formula's error can neither hide nor invent a pair:
      * a span whose two samples both sit within the formula's error without a crossing is recounted exactly;
      * a same-sign triple whose parabola dips below zero (a close pair the grid stepped over) is recounted exactly.
    The triple test fires at most once every two steps (a skip after it fires), so it can never COUNT A CROSSING
    TWICE — the worst it can do is miss a second pair in the same span, which the strip count downstream exposes.
    Below the seam Z is exact (mpmath) a quarter apart; above it the bulk sweep runs through riemann_accel."""
    import mpmath as mp
    seam = _RS_FLOAT_FROM + 1.0
    count = 0
    w_t: list = []
    w_v: list = []
    skip = 0

    def fold(t: float, v: float):
        nonlocal count, skip
        if w_t:
            if (w_v[-1] < 0) != (v < 0):
                count += 1
            else:
                tol = 0.05 if t < seam else 3.0 * t ** -0.75
                if max(abs(w_v[-1]), abs(v)) < tol:
                    count += _exact_changes(w_t[-1], t, 64)
        w_t.append(t)
        w_v.append(v)
        if len(w_t) == 3:
            if skip > 0:
                skip -= 1
            elif w_t[0] >= seam:                                   # the triple test lives above the seam
                extra = _dip_crossings(w_t[0], w_t[1], w_t[2], w_v[0], w_v[1], w_v[2])
                if extra:
                    count += extra
                    skip = 1                                       # don't let the next triple re-scan the same span
            w_t.pop(0)
            w_v.pop(0)

    # below the seam: exact (mpmath), a quarter apart — the small reference region
    t = a
    while t < seam and t < b:
        fold(t, float(mp.siegelz(t)))
        t = min(t + 0.25, b)
        if t >= b and t < seam:                                    # the whole span was below the seam
            fold(t, float(mp.siegelz(t)))
            return count
    # above the seam: vectorised when numpy is present (a half-billion-point grid needs no python loop), else
    # the streamed fold. Both make the same decisions and the same count.
    from . import riemann_accel
    if riemann_accel._numpy() is not False:
        return count + _count_above_np(t, b, h, w_t[-1] if w_t else None, w_v[-1] if w_v else None)
    for tt, vv in _above_seam_values(t, b, h):
        fold(tt, vv)
    return count


def _zeros_on_line(T: float, step: float = 0.25) -> int:
    """Zeros ON the critical line in (0, T]: sign changes of Z on ONE grid — mpmath a quarter apart below the
    seam (t < 501, where the float formula's error is too large), the float Riemann–Siegel formula a
    twenty-fourth of the mean spacing apart above it — with the exact correction of _count_changes. What a pair
    closer than the grid could still hide, Backlund's strip count exposes; the caller then localises by that
    count and rescans exactly."""
    import math
    spacing = _TWO_PI / math.log(max(T, 20.0) / _TWO_PI)
    return _count_changes(1.0, T, min(step, spacing / _grid_divisor()))


_CHECKED_MEMO: dict = {}


def _zeros_on_line_checked(T: float):
    """(zeros on the line, N(T) in the strip, S(T), localised rescans): the scan, then the independent count; where
    the scan is short, bisect by the strip count (cheap) until the deficit sits in a narrow span and rescan it
    exactly. Returns the final on-line count — which may still be short: then nothing is certified.

    Memoised within the process: minting a mark calls this once in tools/tick.py and again inside the verifier
    (the verifier is its own skeptic), and at T = 10^7 a scan is an hour — the deterministic result is the same
    both times, so the second call reuses the first rather than scanning twice."""
    key = round(float(T), 6)
    if key in _CHECKED_MEMO:
        return _CHECKED_MEMO[key]
    import math
    n_strip, S = _zeros_in_strip(T)
    on_line = _zeros_on_line(T)
    want = round(n_strip)                  # N(T) lands on an integer: its own rounding (tests/integer_fields.json)
    rescans = 0
    if on_line < want:
        spacing = _TWO_PI / math.log(max(T, 20.0) / _TWO_PI)
        h = min(0.25, spacing / _grid_divisor())

        def seg(a: float, b: float) -> int:
            return _count_changes(a, b, h)

        def nstrip(t: float) -> float:
            return 0.0 if t <= 14.0 else _zeros_in_strip(t)[0]

        budget = [64]

        def localise(a: float, b: float, na: float, nb: float) -> int:
            have = seg(a, b)
            need = round(nb - na)          # the strip counts' own rounding (tests/integer_fields.json)
            if have >= need or budget[0] <= 0:
                return have
            if b - a <= 6 * h:
                nonlocal_rescans[0] += 1
                return _exact_changes(a, b, 96)
            m = (a + b) / 2
            nm = nstrip(m)
            budget[0] -= 1
            return localise(a, m, na, nm) + localise(m, b, nm, nb)

        nonlocal_rescans = [0]
        on_line = localise(1.0, T, 0.0, n_strip)
        rescans = nonlocal_rescans[0]
    out = (on_line, n_strip, S, rescans)
    if len(_CHECKED_MEMO) < 64:                                   # a small bound: this is a within-process reuse, not a cache
        _CHECKED_MEMO[key] = out
    return out


def _zeros_in_strip(T: float, sigma_steps: int = 0):
    """Backlund's count by the argument principle, independent of the line: N(T) = θ(T)/π + 1 + S(T), with
    S(T) = (1/π)·arg ζ(½ + iT) followed continuously from σ = 2 (where the argument is small) down to σ = ½.
    The step count grows with T; if N(T) does not land on an integer the steps are doubled once."""
    import math
    import mpmath as mp
    steps = sigma_steps or min(2000, 120 + int(T / 400))   # the step schedule's own floor (tests/integer_fields.json)
    th = mp.siegeltheta(T)
    for attempt in range(2):
        prev = mp.arg(mp.zeta(mp.mpc(2.0, T)))
        total = prev
        ds = 1.5 / steps
        for k in range(1, steps + 1):
            a = mp.arg(mp.zeta(mp.mpc(2.0 - k * ds, T)))
            d = a - prev
            while d > math.pi:
                d -= 2 * math.pi
            while d < -math.pi:
                d += 2 * math.pi
            total += d
            prev = a
        S = float(total / math.pi)
        N = float(th / math.pi + 1 + S)
        if abs(N - round(N)) < 0.05:       # N(T) lands on an integer: its own rounding (tests/integer_fields.json)
            break
        steps *= 2
    return N, S


def verify_critical_line(spec):
    """THE FIRST MARK ON THE RIEMANN STICK (tick stick, 2026-10-05): every zero of ζ with 0 < t ≤ T lies on the
    critical line. Two INDEPENDENT counts must agree — the zeros found ON the line (sign changes of Hardy's Z)
    and the zeros IN the strip (Backlund's argument-principle count N(T)) — and both must equal the claim.
    This is Turing's/Backlund's method, the way every published verification is done; ours is small and
    re-checkable. It is a verification up to a height, never a proof of the hypothesis.
      NUM_VERIFY: {"critical_line_height": 100, "claimed_zeros_on_line": 29}      (T ≤ 2000 here)"""
    name = "number_theory.critical_line"
    try:
        T = float(spec.get("critical_line_height"))                 # a real height
    except (TypeError, ValueError):
        return error(name, "critical_line_height (a number) and claimed_zeros_on_line (an integer) are required")
    try:                                   # the count is a claimed result (THE RULE)
        claimed = _claimed_integer(spec.get("claimed_zeros_on_line"), "claimed_zeros_on_line")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    import os as _os
    # The cap protects the public /verify path (which sheds at 8 s but whose worker thread keeps computing):
    # a stranger cannot make the box sweep to T=1e9. The trusted operator's tool (tools/tick.py) lifts it by
    # setting CONCORDANCE_RIEMANN_MAX, because an offline mark is meant to run long. Read live, not at import.
    try:
        max_h = float(_os.environ.get("CONCORDANCE_RIEMANN_MAX", "") or _MAX_HEIGHT)
    except ValueError:
        max_h = _MAX_HEIGHT
    if not (14 < T <= max_h):
        return error(name, f"height {T} out of range: the first zero is at t ≈ 14.13; this check computes up to "
                           f"T = {max_h:g} (CONCORDANCE_RIEMANN_MAX lifts it for an offline mark)")
    try:
        on_line, n_strip, S, rescans = _zeros_on_line_checked(T)
    except Exception as e:  # noqa: BLE001 — a computation that fails is an error, never a verdict
        return error(name, f"computation failed: {type(e).__name__}: {e}")
    if abs(n_strip - round(n_strip)) > 0.05:   # N(T) lands on an integer: its own rounding (tests/integer_fields.json)
        return error(name, f"the strip count did not land on an integer (N(T) = {n_strip:.4f}); refine and retry")
    n_strip_i = round(n_strip)
    data = {"height": T, "zeros_on_line": on_line, "zeros_in_strip": n_strip_i, "S_T": round(S, 4), "claimed": claimed,
            "localised_rescans": rescans,
            "method": ("sign changes of Hardy's Z on the line (Riemann–Siegel in floats above t = 300, exact where |Z| dips, "
                       "deficits localised by the strip count and rescanned exactly) vs Backlund's argument-principle count"),
            "means": "every zero with 0 < Im(s) <= T lies on Re(s) = 1/2 — a verification to this height, not a proof"}
    if on_line != n_strip_i:
        return mismatch(name, f"{on_line} zeros found on the line but N({T:g}) = {n_strip_i} in the strip — the line "
                              f"count is short (a close pair, or a zero off the line); nothing is certified", data)
    if claimed != on_line:
        return mismatch(name, f"up to T = {T:g} there are {on_line} zeros, all on the line; claimed {claimed}", data)
    return confirm(name, f"up to T = {T:g}: {on_line} zeros on the line = N(T) = {n_strip_i} in the strip; "
                         f"every zero to this height is on the critical line", data)


_EULER_GAMMA = 0.5772156649015329


# Each of the four searches below depends on how far it goes and on nothing claimed, so it is made once: a packet's claims
# are judged against it, and judged again with each claim swapped (base.claims_not_read), in one read.
@lru_cache(maxsize=4)
def _robin_scan(robin_to: int) -> Tuple[int, float, Tuple[int, ...]]:
    """(the n in (5040, N] nearest Robin's bound, its ratio to it, up to eight n at or past it)."""
    import numpy as np
    N = _exact_integer(robin_to)
    sigma = np.zeros(N + 1, dtype=np.int64)
    for d in range(1, N + 1):
        sigma[d::d] += d
    n = np.arange(5041, N + 1)
    bound = math.exp(_EULER_GAMMA) * n * np.log(np.log(n))
    ratio = sigma[5041:N + 1] / bound
    viol = n[ratio >= 1.0]
    idx = int(np.argmax(ratio))
    closest_n = int(n[idx]); closest_ratio = float(ratio[idx])
    return closest_n, closest_ratio, tuple(int(v) for v in viol[:8])


def verify_robin(spec):
    """RH BY ELIMINATION, through the divisor sum (Robin 1984: RH <=> sigma(n) < e^gamma * n * ln ln n for every
    n > 5040). This does not confirm RH; it RULES OUT a region where RH could fail. A counterexample would be a
    number n > 5040 whose divisors sum to at least e^gamma * n * ln ln n; the sieve checks every n in (5040, N]
    and finds none, so a first Robin counterexample — and with it any RH failure by this route — must lie beyond N.
    We are looking at what it is NOT: the surviving window for a counterexample is pushed past N.
      NUM_VERIFY: {"robin_to": 1000000, "claimed_robin_holds": true, "claimed_closest_approach_n": 10080}  (N <= 2e7)"""
    name = "number_theory.robin"
    try:                                   # an input (THE RULE)
        N = _exact_integer(spec.get("robin_to"), "robin_to")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if N <= 5040:
        return error(name, "robin_to must exceed 5040 (Robin's inequality is for n > 5040; n <= 5040 has known exceptions)")
    if N > 20_000_000:
        return error(name, f"robin_to {N} exceeds the exact-sieve cap (2e7); the surviving window is charted in bounded steps")
    try:
        closest_n, closest_ratio, found = _robin_scan(N)
        violations = list(found)
    except ImportError:
        return na(name, "the Robin sieve needs numpy")
    except MemoryError:
        return error(name, f"robin_to {N} is too large for memory on this node")
    holds = not violations
    data = {"robin_to": N, "robin_holds": holds, "closest_approach_n": closest_n,
            "closest_approach_ratio": round(closest_ratio, 6), "counterexamples": violations,
            "equivalent": "RH <=> sigma(n) < e^gamma * n * ln ln n for all n > 5040 (Robin 1984)",
            "eliminates": (f"no Robin counterexample in (5040, {N}] — a first RH failure by this route must exceed {N}"
                           if holds else f"a Robin counterexample at or below {N}: RH would be FALSE")}
    claimed_holds = spec.get("claimed_robin_holds")
    claimed_n = spec.get("claimed_closest_approach_n")
    if claimed_holds is None and claimed_n is None:
        return na(name, "claim claimed_robin_holds and/or claimed_closest_approach_n")
    problems = []
    if claimed_holds is not None and _exact_bool(claimed_holds, "claimed_robin_holds") != holds:
        problems.append(f"Robin holds to {N} is {holds}, claimed {_exact_bool(claimed_holds, 'claimed_robin_holds')}")
    if claimed_n is not None:
        try:                               # a claimed result (THE RULE)
            cn = _claimed_integer(claimed_n, "claimed_closest_approach_n")
        except (TypeError, ValueError) as e:
            return error(name, str(e))
        if cn != closest_n:
            problems.append(f"closest approach in (5040,{N}] is n={closest_n}, claimed {cn}")
    if problems:
        return mismatch(name, "; ".join(problems), data)
    return confirm(name, f"Robin holds for every n in (5040, {N}] (closest approach n={closest_n}, "
                         f"sigma/(e^gamma n lnln n)={closest_ratio:.4f} < 1): no RH counterexample by this route below {N}", data)


@lru_cache(maxsize=4)
def _schoenfeld_scan(schoenfeld_to: int) -> Tuple[int, float, Tuple[int, ...]]:
    """(the x in [2657, X] nearest Schoenfeld's bound, its ratio to it, up to eight x at or past it)."""
    import numpy as np
    import mpmath as mp
    X = _exact_integer(schoenfeld_to)
    eight_pi = 8.0 * math.pi
    def rhs(x):   # Schoenfeld's right-hand side, increasing on [2657, inf): least on an interval at its left end
        return math.sqrt(x) * math.log(x) / eight_pi
    sieve = np.ones(X + 2, dtype=bool); sieve[:2] = False
    for i in range(2, int((X + 1) ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i::i] = False
    pref = np.cumsum(sieve, dtype=np.int64)        # pref[x] = pi(x), exact
    worst_ratio = 0.0; worst_n = 2657; counterexamples: List[int] = []
    with mp.workdps(20):                           # li to ~20 digits, then float: ample for the ratio
        L = min(X, 25000)                          # exact per-integer where the margin is thin
        for n in range(2657, L):
            sup = float(mp.li(n + 1)) - int(pref[n])        # sup of |pi - li| on [n, n+1): li up, pi flat
            r = sup / rhs(n)
            if r > worst_ratio:
                worst_ratio, worst_n = r, n
            if sup >= rhs(n) and len(counterexamples) < 8:
                counterexamples.append(n)
        if X > L:                                  # adaptive envelope above: margin wide, span many x per li call
            a = L
            li_a = float(mp.li(a))
            while a < X:
                step = max(2, int(0.1 * math.sqrt(a) * math.log(a) * math.log(a) / eight_pi))
                b = min(X, a + step)
                li_b = float(mp.li(b))
                pa, pb = int(pref[a]), int(pref[b])
                env = max(pb - li_a, li_b - pa, abs(pa - li_a), abs(pb - li_b))  # sup|pi-li| on [a,b], monotone bracket
                if env >= rhs(a) and len(counterexamples) < 8:   # the envelope carries slack, so it is used only to
                    counterexamples.append(a)                    # catch a violation, never to set the closest approach
                a, li_a = b, li_b
    return worst_n, worst_ratio, tuple(counterexamples)


def verify_schoenfeld(spec):
    """RH BY ELIMINATION, through the prime count (Schoenfeld 1976: RH <=> |pi(x) - li(x)| < sqrt(x)*ln(x)/(8*pi)
    for every x >= 2657). A different tool from Robin's divisor sum, pointed at the same window from another side.
    This does not confirm RH; it RULES OUT a region where RH could fail. A counterexample would be some x >= 2657
    where the prime count strays from li(x) by sqrt(x)*ln(x)/(8*pi) or more; we check every x in [2657, X] and find
    none, so a first failure by this route must lie beyond X. We are looking at what it is NOT.

    The check is exact, not a sample. pi(x) is sieved exactly; li(x) is monotone increasing and pi(x) is a step
    function, so on each unit interval [n, n+1) the supremum of |pi - li| is reached at a known endpoint. On the
    thin low window (where the inequality is tightest, which is why Schoenfeld's threshold sits at 2657) we take
    that exact per-integer supremum, li(n+1) - pi(n), and require it below the interval's least right-hand side
    RHS(n). Higher up, where the margin opens wide, an adaptive grid brackets pi and li between monotone envelopes
    and certifies each span at once. Either way the verdict is a bound that holds for ALL real x in [2657, X].
      NUM_VERIFY: {"schoenfeld_to": 1000000, "claimed_schoenfeld_holds": true, "claimed_closest_approach_n": 2658}  (X <= 2e7)"""
    name = "number_theory.schoenfeld"
    try:                                   # an input (THE RULE)
        X = _exact_integer(spec.get("schoenfeld_to"), "schoenfeld_to")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if X <= 2657:
        return error(name, "schoenfeld_to must exceed 2657 (Schoenfeld's inequality is stated for x >= 2657)")
    if X > 20_000_000:
        return error(name, f"schoenfeld_to {X} exceeds the exact-sieve cap (2e7); the surviving window is charted in bounded steps")
    try:
        worst_n, worst_ratio, found = _schoenfeld_scan(X)
        counterexamples = list(found)
    except ImportError:
        return na(name, "the Schoenfeld check needs numpy and mpmath")
    except MemoryError:
        return error(name, f"schoenfeld_to {X} is too large for memory on this node")
    holds = not counterexamples
    data = {"schoenfeld_to": X, "schoenfeld_holds": holds, "closest_approach_n": worst_n,
            "closest_approach_ratio": round(worst_ratio, 6), "counterexamples": counterexamples,
            "equivalent": "RH <=> |pi(x) - li(x)| < sqrt(x)*ln(x)/(8*pi) for all x >= 2657 (Schoenfeld, Math. Comp. 30 (1976) 337-360)",
            "eliminates": (f"no Schoenfeld violation in [2657, {X}] — a first RH failure by this route must exceed {X}"
                           if holds else f"a Schoenfeld violation at or below {X}: RH would be FALSE")}
    claimed_holds = spec.get("claimed_schoenfeld_holds")
    claimed_n = spec.get("claimed_closest_approach_n")
    if claimed_holds is None and claimed_n is None:
        return na(name, "claim claimed_schoenfeld_holds and/or claimed_closest_approach_n")
    problems = []
    if claimed_holds is not None and _exact_bool(claimed_holds, "claimed_schoenfeld_holds") != holds:
        problems.append(f"Schoenfeld holds to {X} is {holds}, claimed {_exact_bool(claimed_holds, 'claimed_schoenfeld_holds')}")
    if claimed_n is not None:
        try:                               # a claimed result (THE RULE)
            cn = _claimed_integer(claimed_n, "claimed_closest_approach_n")
        except (TypeError, ValueError) as e:
            return error(name, str(e))
        if cn != worst_n:
            problems.append(f"closest approach in [2657,{X}] is x={worst_n}, claimed {cn}")
    if problems:
        return mismatch(name, "; ".join(problems), data)
    return confirm(name, f"Schoenfeld's bound holds for every x in [2657, {X}] (closest approach x={worst_n}, "
                         f"|pi-li|/(sqrt(x) ln x/8pi)={worst_ratio:.4f} < 1): no RH counterexample by the prime-count route below {X}", data)


@lru_cache(maxsize=4)
def _lagarias_scan(lagarias_to: int) -> Tuple[int, float, Tuple[int, ...]]:
    """(the n in [2, N] nearest Lagarias' bound, its ratio to it, up to eight n past it)."""
    import numpy as np
    N = _exact_integer(lagarias_to)
    sigma = np.zeros(N + 1, dtype=np.float64)
    for d in range(1, N + 1):
        sigma[d::d] += d
    Hn = np.cumsum(1.0 / np.arange(1, N + 1))        # Hn[i] = H_{i+1}
    with np.errstate(divide="ignore", invalid="ignore"):
        rhs = Hn + np.exp(Hn) * np.log(Hn)
    rhs[0] = Hn[0]                                    # n = 1: ln H_1 = ln 1 = 0, so rhs = H_1 = 1 (equality case)
    s = sigma[1:]
    viol = np.nonzero(s > rhs + 1e-9)[0] + 1          # strict violations (the n=1 equality is not one)
    ratio = s / rhs
    idx2 = int(np.argmax(ratio[1:])) + 1              # tightest approach among n >= 2 (n=1 is the trivial equality)
    closest_n = int(idx2 + 1)                         # array index -> n
    closest_ratio = float(ratio[idx2])
    return closest_n, closest_ratio, tuple(int(v) for v in viol[:8])


def verify_lagarias(spec):
    """RH BY ELIMINATION, through the divisor sum in its elementary form (Lagarias 2002: RH <=> sigma(n) <=
    H_n + exp(H_n)*ln(H_n) for every n >= 1, where H_n = 1 + 1/2 + ... + 1/n, with equality only at n = 1).
    This is Robin's inequality made exception-free and elementary — no e^gamma, no n > 5040 carve-out. It does not
    confirm RH; it RULES OUT a failure by this route. A counterexample would be an n with sigma(n) strictly above
    H_n + exp(H_n) ln H_n; the sieve checks every n in [1, N] and finds none, so a first failure must lie beyond N.
      NUM_VERIFY: {"lagarias_to": 100000, "claimed_lagarias_holds": true, "claimed_closest_approach_n": 3}  (N <= 2e7)"""
    name = "number_theory.lagarias"
    try:                                   # an input (THE RULE)
        N = _exact_integer(spec.get("lagarias_to"), "lagarias_to")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if N < 2:
        return error(name, "lagarias_to must be at least 2")
    if N > 20_000_000:
        return error(name, f"lagarias_to {N} exceeds the exact-sieve cap (2e7); the surviving window is charted in bounded steps")
    try:
        closest_n, closest_ratio, found = _lagarias_scan(N)
        violations = list(found)
    except ImportError:
        return na(name, "the Lagarias sieve needs numpy")
    except MemoryError:
        return error(name, f"lagarias_to {N} is too large for memory on this node")
    holds = not violations
    data = {"lagarias_to": N, "lagarias_holds": holds, "closest_approach_n": closest_n,
            "closest_approach_ratio": round(closest_ratio, 6), "counterexamples": violations,
            "equivalent": "RH <=> sigma(n) <= H_n + exp(H_n) ln H_n for all n >= 1, equality only at n=1 (Lagarias 2002)",
            "eliminates": (f"no Lagarias counterexample in [1, {N}] — a first RH failure by this route must exceed {N}"
                           if holds else f"a Lagarias counterexample at or below {N}: RH would be FALSE")}
    claimed_holds = spec.get("claimed_lagarias_holds")
    claimed_n = spec.get("claimed_closest_approach_n")
    if claimed_holds is None and claimed_n is None:
        return na(name, "claim claimed_lagarias_holds and/or claimed_closest_approach_n")
    problems = []
    if claimed_holds is not None and _exact_bool(claimed_holds, "claimed_lagarias_holds") != holds:
        problems.append(f"Lagarias holds to {N} is {holds}, claimed {_exact_bool(claimed_holds, 'claimed_lagarias_holds')}")
    if claimed_n is not None:
        try:                               # a claimed result (THE RULE)
            cn = _claimed_integer(claimed_n, "claimed_closest_approach_n")
        except (TypeError, ValueError) as e:
            return error(name, str(e))
        if cn != closest_n:
            problems.append(f"closest approach in [2,{N}] is n={closest_n}, claimed {cn}")
    if problems:
        return mismatch(name, "; ".join(problems), data)
    return confirm(name, f"Lagarias holds for every n in [1, {N}] (tightest n>=2 at n={closest_n}, "
                         f"sigma/(H_n+e^H_n ln H_n)={closest_ratio:.4f} < 1): no RH counterexample by this route below {N}", data)


@lru_cache(maxsize=4)
def _nicolas_scan(nicolas_primes_to: int) -> Tuple[int, float, Tuple[int, ...]]:
    """(the prime p <= P whose primorial comes nearest Nicolas' bound, its ratio, up to eight primes at or past it)."""
    import numpy as np
    P = _exact_integer(nicolas_primes_to)
    sieve = np.ones(P + 1, dtype=bool); sieve[:2] = False
    for i in range(2, int(P ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i::i] = False
    primes = np.nonzero(sieve)[0]
    eg = math.exp(_EULER_GAMMA)
    prod = 1.0; theta = 0.0
    min_ratio = float("inf"); min_prime = 0; violations: List[int] = []
    for p in primes:
        p = int(p)
        prod *= p / (p - 1.0)
        theta += math.log(p)
        if theta > 1.0:                                  # ln ln N_k = ln(theta(p_k)) > 0 (needs N_k > e, i.e. p_k >= 3)
            ratio = prod / math.log(theta)
            if ratio < min_ratio:
                min_ratio, min_prime = ratio, p
            if ratio <= eg and len(violations) < 8:
                violations.append(p)
    return min_prime, min_ratio, tuple(violations)


def verify_nicolas(spec):
    """RH BY ELIMINATION, through the primorials (Nicolas 1983: RH <=> for every primorial N_k = 2*3*5*...*p_k,
    N_k / (phi(N_k) * ln ln N_k) > e^gamma). Equivalently prod_{p <= p_k} p/(p-1) > e^gamma * ln(theta(p_k)),
    which is computed in floats without ever forming the astronomically large primorial. A counterexample would be
    a primorial whose ratio drops to e^gamma or below; none is found among the primorials of the primes up to P,
    so a first failure by this route must use a prime beyond P. It does not confirm RH.
      NUM_VERIFY: {"nicolas_primes_to": 100000, "claimed_nicolas_holds": true, "claimed_closest_prime": 99991}  (P <= 1e7)"""
    import math
    name = "number_theory.nicolas"
    try:                                   # an input (THE RULE)
        P = _exact_integer(spec.get("nicolas_primes_to"), "nicolas_primes_to")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if P < 3:
        return error(name, "nicolas_primes_to must be at least 3 (the first meaningful primorial is 6)")
    if P > 10_000_000:
        return error(name, f"nicolas_primes_to {P} exceeds the sieve cap (1e7)")
    try:
        min_prime, min_ratio, found = _nicolas_scan(P)
        violations = list(found)
    except ImportError:
        return na(name, "the Nicolas sieve needs numpy")
    except MemoryError:
        return error(name, f"nicolas_primes_to {P} is too large for memory on this node")
    eg = math.exp(_EULER_GAMMA)
    holds = not violations
    data = {"nicolas_primes_to": P, "nicolas_holds": holds, "closest_prime": min_prime,
            "closest_ratio": round(min_ratio, 6), "e_gamma": round(eg, 6), "counterexamples": violations,
            "equivalent": "RH <=> N_k/(phi(N_k) ln ln N_k) > e^gamma for every primorial N_k (Nicolas 1983)",
            "eliminates": (f"no Nicolas counterexample among primorials of primes <= {P} — a first RH failure by this "
                           f"route must use a prime beyond {P}" if holds else
                           f"a Nicolas counterexample at a prime <= {P}: RH would be FALSE")}
    claimed_holds = spec.get("claimed_nicolas_holds")
    claimed_prime = spec.get("claimed_closest_prime")
    if claimed_holds is None and claimed_prime is None:
        return na(name, "claim claimed_nicolas_holds and/or claimed_closest_prime")
    problems = []
    if claimed_holds is not None and _exact_bool(claimed_holds, "claimed_nicolas_holds") != holds:
        problems.append(f"Nicolas holds to {P} is {holds}, claimed {_exact_bool(claimed_holds, 'claimed_nicolas_holds')}")
    if claimed_prime is not None:
        try:                               # a claimed result (THE RULE)
            cp = _claimed_integer(claimed_prime, "claimed_closest_prime")
        except (TypeError, ValueError) as e:
            return error(name, str(e))
        if cp != min_prime:
            problems.append(f"closest approach among primes <= {P} is p={min_prime}, claimed {cp}")
    if problems:
        return mismatch(name, "; ".join(problems), data)
    return confirm(name, f"Nicolas holds for every primorial of a prime <= {P} (closest at p={min_prime}, "
                         f"ratio={min_ratio:.5f} > e^gamma={eg:.5f}): no RH counterexample by this route below {P}", data)


_MAX_COUNT_HEIGHT = 1.0e13


def _s_bound(T: float) -> float:
    """A rigorous upper bound on |S(T)| (Backlund's inequality in the classical form). N(T) must land within this
    of the smooth term θ(T)/π + 1; a count that strays further is a computation that slipped, not a true count."""
    import math
    return 0.137 * math.log(T) + 0.443 * math.log(math.log(T)) + 1.588



def verify_li_criterion(spec):
    """RH BY ELIMINATION, through Li's criterion (Li 1997: RH <=> lambda_n > 0 for every n >= 1, where
    log xi(1/(1 - z)) = sum_n lambda_n z^n / n, xi the completed zeta). The coefficients are computed here from the
    Taylor expansion of log xi(1/(1 - z)) at z = 0 by mpmath at high precision, and the computation is cross-checked
    against the closed form lambda_1 = 1 + gamma/2 - log(4 pi)/2 (Bombieri-Lagarias 1999) before any verdict: if the
    two disagree the check ERRORS, never confirms. A single lambda_n <= 0 would refute RH; none is found for n <= N, so
    a first RH failure by this route must lie beyond N. The surviving window is pushed past N.
      NUM_VERIFY: {"li_to": 30, "claimed_li_positive": true}      (N <= 60 here; lambda_n are also returned, 12 digits)"""
    name = "number_theory.li_criterion"
    try:                                   # an input (THE RULE)
        N = _exact_integer(spec.get("li_to"), "li_to")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if N < 1:
        return error(name, "li_to must be at least 1")
    if N > 25:
        # measured 2026-10-09: n = 12 in 7 s, n = 20 within a minute on the box, n = 30 at dps 130 in 3943 s locally -
        # the Taylor expansion's cost is steep in n; past 25 the Keiper/Maslanka tables (a want) are the honest reach
        return error(name, f"li_to {N} exceeds the practical cap (25) of the Taylor expansion here (n = 30 took 66 minutes); chart in bounded steps")
    try:
        from mpmath import mp, mpf, zeta, gamma, pi, log, taylor, euler
    except ImportError:
        return na(name, "Li's criterion needs mpmath")
    saved = mp.dps
    try:
        mp.dps = 40 + 3 * N

        def xi(t):
            if t == 1:
                return mpf(1) / 2                      # (s - 1) zeta(s) -> 1, pi^(-1/2) Gamma(1/2) = 1
            return (t * (t - 1) / 2) * pi ** (-t / 2) * gamma(t / 2) * zeta(t)

        c = taylor(lambda z: log(xi(1 / (1 - z))), 0, N)
        lam = [n * c[n] for n in range(1, N + 1)]
        closed_1 = 1 + euler / 2 - log(4 * pi) / 2
        drift = abs(lam[0] - closed_1)
        if drift > mpf(10) ** (-(mp.dps // 2)):
            return error(name, f"the computed lambda_1 disagrees with its closed form by {mp.nstr(drift, 3)} — no verdict")
        values = [float(mp.nstr(v, 12)) for v in lam]
        nonpos = [n for n, v in enumerate(lam, 1) if v <= 0]
        least_n = min(range(1, N + 1), key=lambda n: lam[n - 1])
    finally:
        mp.dps = saved
    holds = not nonpos
    data = {"li_to": N, "li_positive": holds, "lambda": values, "least_lambda_n": least_n,
            "lambda_1_closed_form": "1 + gamma/2 - log(4 pi)/2", "nonpositive": nonpos,
            "equivalent": "RH <=> lambda_n > 0 for all n >= 1 (Li 1997)",
            "eliminates": (f"no lambda_n <= 0 for n <= {N} — a first RH failure by this route must exceed {N}"
                           if holds else f"lambda_n <= 0 at n = {nonpos[0]}: RH would be FALSE")}
    claimed = spec.get("claimed_li_positive")
    if claimed is None:
        return na(name, "claim claimed_li_positive")
    if _exact_bool(claimed, "claimed_li_positive") != holds:
        return mismatch(name, f"lambda_n > 0 for all n <= {N} is {holds}, claimed {_exact_bool(claimed, 'claimed_li_positive')}", data)
    return confirm(name, f"Li's criterion holds for n <= {N}: every lambda_n > 0 (lambda_1 = {values[0]:.12f} = its closed form, "
                         f"lambda_{N} = {values[-1]:.6f}); no RH counterexample by this route below {N}", data)

@lru_cache(maxsize=4)
def _zeros_by_turing(T: float) -> int:
    """How many zeros stand in (0, T], by Turing's method; kept like the searches above, for a second reading."""
    import mpmath as mp
    with mp.workdps(30):
        return operator.index(mp.nzeros(T))


def verify_zero_count(spec):
    """THE ZERO COUNT AT A GREAT HEIGHT (Riemann stick, 2026-10-05). How MANY non-trivial zeros of ζ have
    0 < Im(ρ) <= T — counted, cheaply, far beyond the height any on-line sweep can reach. This is NOT an
    assertion that those zeros lie on the critical line (that is verify_critical_line's slow, per-zero work); it
    is the count in the strip, and the stick records it as exactly that.

    Trustworthy by two independent routes agreeing, the stick's standing discipline: the count comes from Turing's
    method (mpmath.nzeros, which certifies that no zero was skipped), and it is cross-checked against the
    Riemann-von Mangoldt smooth term θ(T)/π + 1 — their difference is S(T), and a true count keeps |S(T)| within
    Backlund's proven bound. A count that violated that bound would be a slip in the computation, and is refused.
    (At T = 10^6 and 10^7 this count equals our own two-count on-line sweeps exactly — 1,747,146 and 21,136,125.)
      NUM_VERIFY: {"zero_count_height": 1000000000, "claimed_zero_count": 2846548032}   (T <= 1e13)"""
    import math
    name = "number_theory.zero_count"
    try:
        T = float(spec.get("zero_count_height"))
    except (TypeError, ValueError):
        return error(name, "zero_count_height must be a number (the height T to count zeros up to)")
    if not (14.0 < T <= _MAX_COUNT_HEIGHT):
        return error(name, f"height {T:g} out of range: the first zero is at t ≈ 14.13; this count goes up to "
                           f"T = {_MAX_COUNT_HEIGHT:g} (Turing's method stays cheap, but a finite range)")
    try:
        n_turing = _zeros_by_turing(T)                         # the certified count in (0, T], exact
        main = float(_theta(T) / math.pi + 1.0)                # Riemann-von Mangoldt smooth term
        S = n_turing - main                                    # the implied S(T)
        bound = _s_bound(T)
    except ImportError:
        return na(name, "the zero count needs mpmath")
    except Exception as e:  # noqa: BLE001 — a computation that fails is an error, never a verdict
        return error(name, f"computation failed: {type(e).__name__}: {e}")
    consistent = abs(S) <= bound
    data = {"height": T, "zero_count": n_turing, "main_term": round(main, 3), "S_T": round(S, 4),
            "s_bound": round(bound, 4), "consistent_with_bound": consistent,
            "method": "Turing's method (mpmath.nzeros), cross-checked against θ(T)/π + 1 within Backlund's bound on S(T)",
            "means": ("the number of non-trivial zeros with 0 < Im(ρ) <= T — a COUNT in the strip, NOT a verification "
                      "that they lie on the critical line")}
    if not consistent:
        return error(name, f"the count N({T:g}) = {n_turing} implies S(T) = {S:.3f}, outside Backlund's bound "
                           f"{bound:.3f} — the computation slipped; nothing is sealed")
    claimed = spec.get("claimed_zero_count")
    if claimed is None:
        return na(name, "claim claimed_zero_count (the integer count of zeros up to the height)", data)
    try:                                   # a claimed result (THE RULE), compared and shown as a number
        claimed_i = _claimed_integer(claimed, "claimed_zero_count", as_number=True)
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if claimed_i != n_turing:
        return mismatch(name, f"N({T:g}) = {n_turing:,} zeros in the strip (Turing's method), claimed {claimed_i:,}", data)
    return confirm(name, f"ζ has exactly {n_turing:,} non-trivial zeros with 0 < Im(ρ) <= {T:g} (Turing's method; "
                         f"S(T) = {S:+.3f} within Backlund's bound {bound:.2f}) — the count to this height, not a "
                         f"claim they lie on the line", data)


def _load_zeta_gammas():
    """The stored imaginary parts of the zeta zeros (data/zeta_zeros.jsonl, Odlyzko's published table)."""
    import os
    from pathlib import Path
    d = Path(os.environ.get("CONCORDANCE_DATA_DIR", "").strip() or "data")
    p = d / "zeta_zeros.jsonl"
    if not p.exists():
        return None
    g: List[float] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("{"):
            continue
        try:
            g.append(float(line))
        except ValueError:
            continue
    return g


def verify_count_residual(spec):
    """THE SIGHT PICTURE on the Riemann stick (2026-10-05). The zero count splits as N(T) = theta(T)/pi + 1 + S(T);
    S(T) is the SIGNED RESIDUAL — where the smooth prediction missed. RH (Selberg) requires S(T) to stay small,
    centered at zero, with a spread of order sqrt((1/2 pi^2) ln ln T), never walking off. We read Odlyzko's zeros,
    sample S(t) across the range, and check: the misses balance (mean ~ 0), the spread is of the Selberg order,
    and |S| stays well under the ln T envelope. A match is EVIDENCE the zeros are distributed as RH requires — it
    is not a proof, and says nothing about whether any zero lies on the line. (The early-warning mark: were S(T)
    ever to drift or its spread to outrun the envelope, the miss would be seen walking toward the edge.)
      NUM_VERIFY: {"residual_check": true, "claimed_residual_consistent": true}"""
    import math
    name = "number_theory.count_residual"
    if not _exact_bool(spec.get("residual_check"), "residual_check", default=False):
        return na(name, "residual_check is false: the residual check was not asked for")
    g = _load_zeta_gammas()
    if not g or len(g) < 1000:
        return na(name, "the residual check needs data/zeta_zeros.jsonl (the zeta zeros table)")
    try:
        import bisect
        import numpy as np
        import mpmath as mp
    except ImportError:
        return na(name, "the residual check needs numpy and mpmath")
    Thi = g[-1]
    ts = np.linspace(50.0, Thi - 5.0, 4000)
    S = np.array([bisect.bisect_right(g, float(t)) - float(mp.siegeltheta(t) / math.pi + 1.0) for t in ts])
    mean = float(S.mean()); sd = float(S.std()); mx = float(np.abs(S).max())
    selberg = math.sqrt((1.0 / (2 * math.pi ** 2)) * math.log(math.log(Thi)))   # RH/Selberg spread at the top height
    envelope = math.log(Thi)
    mean_ok = abs(mean) <= 0.1                        # the misses balance around the bullseye
    spread_ok = 0.5 * selberg <= sd <= 3.0 * selberg  # the spread is of the Selberg order, not growing like ln T
    no_walkoff = mx <= envelope                       # |S| stays well under ln T — no shot walks off the paper
    consistent = bool(mean_ok and spread_ok and no_walkoff)
    data = {"zeros_used": len(g), "height": round(Thi, 3), "samples": len(ts), "mean_S": round(mean, 4),
            "sd_S": round(sd, 4), "max_abs_S": round(mx, 4), "selberg_sd_scale": round(selberg, 4),
            "ln_T_envelope": round(envelope, 3), "mean_centered": mean_ok, "spread_selberg_order": spread_ok,
            "no_walkoff": no_walkoff, "consistent_with_rh": consistent,
            "means": ("the signed residual S(T) = N(T) - (theta(T)/pi + 1) of the zero count is centered at zero "
                      "with spread of the Selberg order sqrt((1/2 pi^2) ln ln T) and stays within the ln T "
                      "envelope — the misses balance and never walk off. EVIDENCE the zeros are distributed as RH "
                      "requires; NOT a proof and NOT a claim about any zero lying on the line")}
    claimed = spec.get("claimed_residual_consistent")
    if claimed is None:
        return na(name, "claim claimed_residual_consistent", data)
    if _exact_bool(claimed, "claimed_residual_consistent") != consistent:
        return mismatch(name, f"residual-consistent-with-RH is {consistent} (mean {mean:+.4f}, sd {sd:.4f} vs "
                              f"Selberg {selberg:.4f}, max|S| {mx:.3f} vs ln T {envelope:.2f}), claimed {_exact_bool(claimed, 'claimed_residual_consistent')}", data)
    return confirm(name, f"the count residual S(T) over [50, {Thi:.0f}]: mean {mean:+.4f} (centered), sd {sd:.4f} "
                         f"(Selberg order {selberg:.4f}), max|S| {mx:.3f} << ln T {envelope:.2f} — the misses balance "
                         f"and never walk off, as RH requires. Evidence, not a proof.", data)


_EF_MAX_X = 1000                    # the largest X read; the clarity rule below is what refuses a verdict before it
_EF_TAPER = 2.0                     # the higher zeros fade as exp(-(1/2)(2 gamma/T)^2): a cut-off sum rings (Gibbs)
_EF_CLEAR_LO = math.log(2) / 3      # |reading| at or below this says "not a prime power"
_EF_CLEAR_HI = 2 * math.log(2) / 3  # at or above this, "a prime power"; anything between is UNCLEAR, and refused


def _ef_lambda(X: int) -> List[float]:
    """von Mangoldt's Lambda(n) for n <= X by sieve: log p when n = p^k, else 0. The independent route."""
    lam = [0.0] * (X + 1)
    s = bytearray([1]) * (X + 1)
    s[0:2] = b"\x00\x00"
    for i in range(2, math.isqrt(X) + 1):
        if s[i]:
            s[i * i::i] = bytearray(len(range(i * i, X + 1, i)))
    for q in range(2, X + 1):
        if s[q]:
            m = q
            while m <= X:
                lam[m] = math.log(q)
                m *= q
    return lam


def _ef_iroot(n: int, k: int) -> int:
    """The largest integer b with b**k <= n, exactly (Newton's method on integers; no float, no rounding)."""
    if k == 1 or n < 2:
        return n
    b = 1 << (n.bit_length() // k + 1)            # an integer above the root
    while True:
        c = ((k - 1) * b + n // b ** (k - 1)) // k
        if c >= b:
            return b
        b = c


def _ef_roots(n: int) -> List[int]:
    """Every integer b >= 2 with b**k == n for some k >= 1 (n itself is always one)."""
    out: List[int] = []
    for k in range(1, n.bit_length() + 1):
        b = _ef_iroot(n, k)
        if b >= 2 and b ** k == n and b not in out:
            out.append(b)
    return out


def _ef_power(n: int, b: int) -> int:
    """The k with b**k == n, by division (b is one of _ef_roots(n))."""
    k = 0
    while n % b == 0 and n > 1:
        n //= b
        k += 1
    return k


def verify_explicit_formula(spec):
    """THE ZEROS GIVE THE PRIMES (ported from concordance-2, 9735558). Riemann's 1859 point: the primes are carried by
    the zeros of zeta. Each zero 1/2 + i*gamma is a wave in log x; summed, the waves cancel everywhere except at the
    prime powers. Here the primes <= X are READ from the stored zeros alone (data/zeta_zeros.jsonl, Odlyzko's table)
    by two transforms, and each reading is checked against the sieve:
      1. the staircase: the Riemann-von Mangoldt explicit formula (von Mangoldt 1895)
         psi(x) = x - sum_rho x^rho/rho - log(2 pi) - 1/2 log(1 - x^-2), summed over the stored zeros. The step at n,
         psi(n + 1/2) - psi(n - 1/2), reads Lambda(n): log p at n = p^k, 0 elsewhere. Its HEIGHT names the prime p
         (the root b of n with log b nearest the step), so the zeros say which n are prime, not only where.
      2. the spectrum: Landau's formula (1912), sum_{0<gamma<=T} x^rho = -(T/2 pi) Lambda(x) + O(log T) for fixed x,
         so with rho = 1/2 + i gamma, -(2 pi sqrt(n)/T) sum cos(gamma log n) reads Lambda(n) too.
    Both readings must equal the sieve's prime powers (and the staircase their primes) for the claim to hold.
    THE WINDOW: a sum cut off at the last stored zero rings (the Gibbs effect), so both sums fade the higher zeros by
    exp(-(1/2)(2 gamma/T)^2), the standard smoothing; the spectrum is normalised by the window's own mass in place of T.
    FAIL-CLOSED where the zeros cannot hear: the ringing grows with x and with fewer zeros, so a reading is CLEAR only
    when |r| <= log(2)/3 (not a prime power) or r >= 2 log(2)/3 (a prime power); any other reading at any n <= X
    means no verdict (lower X, or use more zeros). With all 10,000 stored zeros both readings stay clear to n = 356.
    HONEST LIMITS: the explicit formula and Landau's formula are theorems that hold whether or not RH is true; the
    stored zeros are used as 1/2 + i*gamma because these zeros are verified to lie on the line (far beyond this
    height). So this checks that the stored zeros reproduce the primes. It does NOT bear on RH either way.
      NUM_VERIFY: {"explicit_formula_to": 100, "claimed_zeros_give_primes": true}
                  or "claimed_primes": [2, 3, 5, ...] (the primes <= X the zeros give); optional
                  "explicit_formula_zeros": N (use only the first N stored zeros)"""
    name = "number_theory.explicit_formula"
    claimed = spec.get("claimed_zeros_give_primes")
    claimed_primes = spec.get("claimed_primes")
    try:                                   # inputs (THE RULE)
        X = _exact_integer(spec.get("explicit_formula_to"), "explicit_formula_to")
        n_use = spec.get("explicit_formula_zeros")
        n_use = None if n_use is None else _exact_integer(n_use, "explicit_formula_zeros")
        if claimed_primes is not None:
            if not isinstance(claimed_primes, list):
                raise TypeError("claimed_primes must be a list of whole numbers")
            claimed_primes = [_claimed_integer(v, "claimed_primes") for v in claimed_primes]   # a fraction stands
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    if claimed is not None:
        try:
            claimed = _exact_bool(claimed, "claimed_zeros_give_primes")
        except TypeError as e:
            return error(name, str(e))
    if not (2 <= X <= _EF_MAX_X):
        return error(name, f"explicit_formula_to {X} out of range: 2 .. {_EF_MAX_X} (with the stored zeros the "
                           f"readings stay clear only to about 356)")
    g = _load_zeta_gammas()
    if not g or len(g) < 10:
        return na(name, "the explicit formula needs data/zeta_zeros.jsonl (the zeta zeros table)")
    try:
        import numpy as np
    except ImportError:
        return na(name, "the explicit formula needs numpy")
    if n_use is not None:
        if not (10 <= n_use <= len(g)):
            return error(name, f"explicit_formula_zeros {n_use} out of range: 10 .. {len(g)} (the zeros stored)")
        g = g[:n_use]
    gam = np.asarray(g, dtype=float)
    if not (gam[0] > 14.0 and bool(np.all(np.diff(gam) > 0))):
        return error(name, "the stored zeros are not an increasing list above 14: the table is damaged; nothing is read")
    T = float(gam[-1])
    fade = np.exp(-0.5 * (_EF_TAPER * gam / T) ** 2)
    mass = T * math.sqrt(math.pi / 2) / _EF_TAPER * math.erf(_EF_TAPER / math.sqrt(2))   # integral of the fade, 0..T
    w = fade / (0.25 + gam * gam)

    def psi_rebuilt(xs):
        out = np.empty(len(xs))
        for i in range(0, len(xs), 64):
            x = xs[i:i + 64]
            ph = np.outer(np.log(x), gam)
            re = ((0.5 * np.cos(ph) + gam * np.sin(ph)) * w).sum(axis=1)   # sum of fade * Re(x^(i gamma) / rho)
            out[i:i + 64] = x - 2.0 * np.sqrt(x) * re - math.log(2 * math.pi) - 0.5 * np.log(1.0 - x ** -2.0)
        return out

    ints = list(range(2, X + 1))                    # the numbers read, as integers; ns is the same list as floats
    ns = np.arange(2, X + 1, dtype=float)
    stair = np.diff(psi_rebuilt(np.arange(1.5, X + 1.0, 1.0)))          # the step at n = 2 .. X
    spec_read = np.empty(len(ns))
    for i in range(0, len(ns), 64):
        spec_read[i:i + 64] = (np.cos(np.outer(np.log(ns[i:i + 64]), gam)) * fade).sum(axis=1)
    spec_read = -(2 * math.pi / mass) * np.sqrt(ns) * spec_read
    lam = _ef_lambda(X)
    data: Dict[str, Any] = {
        "x_to": X, "zeros_used": len(gam), "height_T": T,
        "window": f"each zero weighted exp(-(1/2)({_EF_TAPER:g} gamma/T)^2); the spectrum divided by the window's mass",
        "routes": ["the explicit formula (von Mangoldt 1895): the step of the rebuilt psi at n",
                   "Landau's formula (1912): -(2 pi sqrt(n)/T) sum cos(gamma log n)",
                   "the sieve (independent): Lambda(n) = log p at n = p^k"],
        "means": ("the stored zeros of zeta, summed as Riemann's explicit formula and as Landau's formula, "
                  "reproduce the prime powers <= X and nothing else. Both formulas are theorems that hold "
                  "with or without RH; this is NOT evidence for RH and makes no claim about any zero")}

    def _clear(r: float) -> bool:
        return abs(r) <= _EF_CLEAR_LO or r >= _EF_CLEAR_HI

    unclear = [n for n, a, b in zip(ints, stair, spec_read) if not (_clear(a) and _clear(b))]
    if unclear:
        data["unclear_at"] = unclear[:20]
        data["unclear_count"] = len(unclear)
        return na(name, f"with {len(gam):,} zeros the readings are unclear at {len(unclear)} number(s) <= {X} "
                        f"(first n = {unclear[0]}): the zeros cannot hear every number this far. Lower X or use more "
                        f"zeros. No verdict.", data)
    primes_read: List[int] = []
    powers_read: List[List[int]] = []
    wrong: List[int] = []
    for n, a in zip(ints, stair):
        if a >= _EF_CLEAR_HI:
            b = min(_ef_roots(n), key=lambda c: abs(math.log(c) - a))
            if lam[n] == 0.0 or abs(math.log(b) - lam[n]) > 1e-12:
                wrong.append(n)
            if b == n:
                primes_read.append(n)
            else:
                powers_read.append([n, b, _ef_power(n, b)])
        elif lam[n] > 0.0:
            wrong.append(n)
    spec_pp = {n for n, b in zip(ints, spec_read) if b >= _EF_CLEAR_HI}
    sieve_pp = {n for n in ints if lam[n] > 0.0}
    spec_wrong = sorted(spec_pp ^ sieve_pp)
    pp_idx = [n - 2 for n in sorted(sieve_pp)]
    other_idx = [n - 2 for n in ints if lam[n] == 0.0]
    lam_pp = np.array([lam[n] for n in sorted(sieve_pp)])
    holds = not wrong and not spec_wrong
    st_ratio = stair[pp_idx] / lam_pp
    sp_ratio = spec_read[pp_idx] / lam_pp
    data.update({
        "primes_read": primes_read, "prime_count_read": len(primes_read),
        "prime_powers_read": powers_read,
        "staircase_step_over_log_p": [float(st_ratio.min()), float(st_ratio.max())],
        "staircase_max_abs_elsewhere": float(np.abs(stair[other_idx]).max()) if other_idx else 0.0,
        "spectrum_over_log_p": [float(sp_ratio.min()), float(sp_ratio.max())],
        "spectrum_max_abs_elsewhere": float(np.abs(spec_read[other_idx]).max()) if other_idx else 0.0,
        "psi_at_x_plus_half": {"rebuilt_from_zeros": float(psi_rebuilt(np.array([X + 0.5]))[0]),
                               "exact": math.fsum(lam)},
        "clear_band": [_EF_CLEAR_LO, _EF_CLEAR_HI],
        "staircase_disagrees_at": wrong[:20], "spectrum_disagrees_at": spec_wrong[:20],
        "zeros_give_primes": holds,
    })
    if claimed is None and claimed_primes is None:
        return na(name, "claim claimed_zeros_give_primes (true or false) or claimed_primes (the primes <= X)", data)
    if not holds:
        where = (wrong or spec_wrong)[:5]
        msg = (f"the stored zeros do NOT reproduce the primes <= {X}: the readings disagree with the sieve at "
               f"{where} (a damaged table or a broken sum)")
        if claimed is False and claimed_primes is None:
            return confirm(name, msg + "; matches the claim that they do not", data)
        return mismatch(name, msg, data)
    if claimed is False:
        return mismatch(name, f"the {len(gam):,} stored zeros DO give the primes <= {X} ({len(primes_read)} primes, "
                              f"every prime power, nothing else); claimed they do not", data)
    if claimed_primes is not None:
        cp = sorted(set(claimed_primes), key=float)
        if cp != primes_read:
            extra = [v for v in cp if v not in primes_read][:10]
            missing = [v for v in primes_read if v not in cp][:10]
            return mismatch(name, f"the zeros give {len(primes_read)} primes <= {X}; the claimed list differs "
                                  f"(not prime: {extra}; left out: {missing})", data)
    lo, hi = data["staircase_step_over_log_p"]
    return confirm(name, f"from {len(gam):,} stored zeros alone (T = {T:.2f}, windowed): the explicit formula steps by log p at "
                         f"every prime power <= {X} ({lo:.3f}-{hi:.3f} of log p) and nowhere else (max "
                         f"{data['staircase_max_abs_elsewhere']:.3f}); Landau's formula agrees; both equal the sieve: "
                         f"{len(primes_read)} primes. The zeros give the primes. A theorem shown, not evidence for RH.",
                   data)


_RULES = [
    (lambda nv: ("critical_line_height" in nv and "claimed_zeros_on_line" in nv), verify_critical_line),
    (lambda nv: ("residual_check" in nv and "claimed_residual_consistent" in nv), verify_count_residual),
    (lambda nv: ("explicit_formula_to" in nv and ("claimed_zeros_give_primes" in nv or "claimed_primes" in nv)),
     verify_explicit_formula),
    (lambda nv: ("robin_to" in nv and ("claimed_robin_holds" in nv or "claimed_closest_approach_n" in nv)), verify_robin),
    (lambda nv: ("schoenfeld_to" in nv and ("claimed_schoenfeld_holds" in nv or "claimed_closest_approach_n" in nv)), verify_schoenfeld),
    (lambda nv: ("zero_count_height" in nv and "claimed_zero_count" in nv), verify_zero_count),
    (lambda nv: ("lagarias_to" in nv and ("claimed_lagarias_holds" in nv or "claimed_closest_approach_n" in nv)), verify_lagarias),
    (lambda nv: ("li_to" in nv and "claimed_li_positive" in nv), verify_li_criterion),
    (lambda nv: ("nicolas_primes_to" in nv and ("claimed_nicolas_holds" in nv or "claimed_closest_prime" in nv)), verify_nicolas),
    (lambda nv: ("divisors_of" in nv and ("claimed_divisor_count" in nv or "claimed_divisors" in nv)), verify_divisor_count),
    (lambda nv: ("n_prime" in nv and "claimed_prime" in nv), verify_primality),
    (lambda nv: ("limit" in nv and "claimed_prime_count" in nv), verify_prime_counting),
    (lambda nv: (all(k in nv for k in ("gcd_a", "gcd_b", "claimed_gcd"))), verify_gcd),
    (lambda nv: ("factorial_n" in nv and "claimed_factorial" in nv), verify_factorial),
    (lambda nv: (all(k in nv for k in ("mod_a", "mod_m", "claimed_inverse"))), verify_modular_inverse),
    (lambda nv: (all(k in nv for k in ("sequence", "sequence_index", "claimed_term"))), verify_sequence_term),
    (lambda nv: ("n_perfect" in nv and "claimed_perfect" in nv), verify_perfect_number),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'NUM_VERIFY', _RULES, domain='number_theory', none_reason='no NUM_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "prime", "primes", "factor", "factors", "divisible", "remainder", "modulo", "divisor", "divisors",
    "number of divisors", "factorial",
)
