"""The proof of equal zeros reads a side that holds a call (2026-12-04).

mathematics._domain_mismatch compares pole bases as written, and its one lift, _same_zeros, reads two sides written out
with no call on either. So a true identity with a call on a side and one denominator written two ways read BROKEN, and
was told it had a removable singularity: sin(x)/a/a = sin(x)/a**2 did, and diff(s/a, s)**2 = 1/a**2. Every row of
LIFTED read BROKEN before this.

_same_singular_set is asked only once _same_zeros has declined, and only where a side holds a call. Like _same_zeros
it can only lift: anything it cannot prove keeps the guard's BROKEN, the true with the false, and KEPT holds both
kinds. The guard itself is as it was, and so is every row of tests/test_poles.py. What the list takes: a call that is
defined at every value of its argument (sin, cos, exp, sinh, cosh, and outside a diff or an integrate sqrt and Abs),
and diff and integrate over what has every derivative. What it reads: every denominator written anywhere in a side,
those inside what a diff or an integrate was handed too, since such a call runs and what cancels in it is gone from the
read of the whole side.
"""
from __future__ import annotations

import pytest
import sympy

from concordance_core.verifiers import mathematics as M
from test_bound_values import equality, read, renamed

pytestmark = pytest.mark.filterwarnings("ignore")
H, B = "HOLDS", "BROKEN"
ZERO = "(sin(1)**2 + cos(1)**2 - 1)"            # an exact zero no read of the text sees
EIGHT = " + ".join(["diff(s/a, s)/a"] * 8)
NINE = " + ".join(["diff(s/a, s)/a"] * 9)
TERMS_257 = "(" + "*".join(f"({name} + 1)" for name in "abcdefgh") + " + 1)"          # by the estimate read without expanding
TERMS_513 = "(" + "*".join(f"({name} + 1)" for name in "abcdefghi") + " + 1)"


@pytest.fixture(autouse=True)
def _tables():
    M._ensure_sympy()


# True, the same poles on both sides, a call on a side. Each was BROKEN.
LIFTED = (
    "sin(x)/a/a = sin(x)/a**2", "sin(x)/a*(1/a) = sin(x)/a**2", "(sin(x)/a)**2 = sin(x)**2/a**2",
    "cos(t)/R/R = cos(t)/R**2", "cos(x)/x/x = cos(x)/x**2", "exp(x)/a*exp(-x)/a = 1/a**2",
    "cosh(x)**2/a/a - sinh(x)**2/a/a = 1/a**2", "sqrt(x)/a/a = sqrt(x)/a**2", "Abs(x)/a/a = Abs(x)/a**2",
    "sqrt((h/a)**2*s**2 + s**2) = sqrt(s**2*(1 + h**2/a**2))", "sin(x)/(a*(a + 1)) = sin(x)/(a**2 + a)",
    "-sin(x)/a/a = -sin(x)/a**2", "pi*sin(x)/a/a = pi*sin(x)/a**2", "exp(1/x)/x/x = exp(1/x)/x**2",
    "sin(x)/2/a/a = sin(x)/(2*a**2)", "sin(x) - sin(x) + 1/(y + x) = 1/(x + y)",
    "diff(s/a, s)**2 = 1/a**2", "diff(s**2/a, s)/a = 2*s/a**2", "diff(x**3/a, x)/(3*a) = x**2/a**2",
    "diff(sin(x)/a, x)/a = cos(x)/a**2", "diff(cos(x)/a, x)/a = -sin(x)/a**2", "diff(s/a, s, 2)/a/a = 0/a**3",
    "diff(1/x, x) = -1/x**2", "diff(sin(x)/x, x)/a/a = (cos(x)/x - sin(x)/x**2)/a**2",
    "integrate(s/a, (s, 0, 1))/a = 1/(2*a**2)", "integrate(s, (s, 0, 1))/a/a = 1/(2*a**2)",
    "integrate(s/a, s)/a = s**2/(2*a**2)", "integrate(cos(s)/a, (s, 0, t))/a = sin(t)/a**2",
    "integrate(s, (s, 0, 1/a))/a = 1/(2*a**3)", "integrate(2*s/(s**2 + 1)**2, s)/a/a = -1/((s**2 + 1)*a**2)",
    "sqrt(diff(s**2/a, s)**2)/a = sqrt(4*s**2/a**2)/a",
    "diff(a*cos(t), t)**2/a/a + diff(a*sin(t), t)**2/a/a = 1 + 0/a**2",
    f"{EIGHT} = 8/a**2",
    "sin(x)/(a*b*c*d*e*f*g*h*i*j*k) = sin(x)/a/b/c/d/e/f/g/h/i/j/k",          # twelve symbols
    "sin(x)/(a**64 + 1)/b/b = sin(x)/((a**64 + 1)*b**2)",                     # a factor that weighs 64
    f"sin(x)/{TERMS_257}/z/z = sin(x)/({TERMS_257}*z**2)",                    # inside the term bound
    # c stands only inside what the diff was handed, and cancels there: both sides are undefined at c = 0 all the same
    "diff(s/c - s/c + s/a, s)/a/a = diff(s/c - s/c + s/a**2, s)/a",
)
# A pole one side has and the other has not. BROKEN is the true reading.
REMOVABLE = (
    # outside any call
    "sin(x)*a/a = sin(x)", "diff(x**2, x)/x = 2", "sin(x)*(a + 1)/(a**2 + a) = sin(x)/a", "exp(x)/a/b*b = exp(x)/a",
    "sin(x)/a/a = sin(x)/(a**2*(b/b))",
    # inside the argument of a call that keeps it as written
    *(f"{name}(x*a/a)/b/b = {name}(x)/b**2" for name in ("sin", "cos", "exp", "sinh", "cosh", "sqrt", "Abs")),
    "-sin(x*a/a)/b/b = -sin(x)/b**2",
    # inside what a diff or an integrate was handed, where it cancels as the call runs
    "diff(a*s/a, s)/b/b = 1/b**2", "integrate(s*a/a, (s, 0, 1))/b/b = 1/(2*b**2)",
    "diff(sin(s*a/a), s)/b/b = cos(s)/b**2", "diff(diff(a*s**2/a, s), s)/b/b = 2/b**2",
    "integrate(s*(c/c), (s, 0, 1))/b/b = 1/(2*b**2)", "integrate(s, (s, 0, a/a))/b/b = 1/(2*b**2)",
    # a function with singular points of its own, which the denominators do not show
    "tan(x)*cos(x)/a/a = sin(x)/a**2", "tan(x) - tan(x) + 1/(y + x) = 1/(x + y)",
    "log(x) - log(x) + 1/(y + x) = 1/(x + y)", "tanh(x) - tanh(x) + 1/(y + x) = 1/(x + y)",
    "atan(x) - atan(x) + 1/(y + x) = 1/(x + y)",
    # a denominator that is no polynomial
    "sin(x)/sin(x)/b/b = 1/b**2", "sqrt(x)/sqrt(x)/b/b = 1/b**2", "Abs(x)/Abs(x)/b/b = 1/b**2",
    # a number in a denominator that is zero, and holds no symbol for the guard to see
    f"1/{ZERO} - 1/{ZERO} + sin(x)/a/a = sin(x)/a**2",
    # a sign on a sum, which sympy adds back up
    "sin(-(1/x - 1/x))/a/a = 0/a**2", "-(sin(x)/a - sin(x)/a) + 1/(y + x) = 1/(x + y)",
    # the name an integral binds is no place the side is undefined: the right is undefined at s = -2, the left nowhere
    "integrate(1/(s + 2)**2, (s, 0, 1))/a/a = 1/(6*a**2) + 0/(s + 2)",
    "integrate(diff(s/s, s), (s, 0, 1)) + 1/a/a = 1/a**2 + 0/s",
    # a denominator sympy wrote and the integral was not handed: at a = 0 the integral is x/b**2
    "integrate(1/(a*x + b)**2, x)/c/c = -1/((a**2*x + a*b)*c**2) + 0/(a*x + b)",
    # a root has no derivative at zero, and the derivative sympy hands back has no denominator to say so
    "diff(sqrt(x)**2, x)/a/a = 1/a**2", "diff(sqrt(x)*sqrt(x), x)/a/a = 1/a**2",
)
# True, and kept BROKEN all the same: what the proof does not read. Each is a miss this names.
MISSED = (
    "log(x)/(a*b) = log(x)/a/b", "(tan(x)/a)*(2/a) = 2*tan(x)/a**2",                    # a call off the list
    "sin(x)**-1/a/a = 1/(sin(x)*a**2)",                                                  # a denominator no polynomial
    "sin(x)/pi/a/a = sin(x)/(pi*a**2)",                                                  # a number no rational
    "sin(x)/((1 - 1 + 2)*a)/a = sin(x)/(2*a**2)",                                        # a number written as a sum
    "integrate(1/(s + 2)**2, (s, 0, 1))/a/a = 1/(6*a**2)",                               # a pole in the bound name
    "integrate(1/s, (s, 1, 2))/a/a = log(2)/a**2", "Sum(1/k, (k, 1, 3))/a/a = 11/(6*a**2)",
    "integrate(1/s, s)/a/a = integrate(1/s, s)/a**2",                                    # a logarithm handed back
    "diff(Abs(x)**2, x)/a/a = diff(Abs(x)**2, x)/a**2",                                  # a root, an absolute value
    "integrate(Abs(s), (s, 0, 1))/a/a = 1/(2*a**2)", "diff(sqrt(a)*x, x)/b/b = sqrt(a)/b**2",   # inside the call
    "integrate(cos(s), (s, 0, pi/4))/a/a = sqrt(2)/(2*a**2)",                            # a root handed back
    "diff(s/a, (s, 2))/a/a = 0/a**3", "integrate(I*s/a, (s, 0, 1))/a = I/(2*a**2)",      # a form, a name off the list
    f"{NINE} = 9/a**2",                                                                  # nine calls
    "sin(x)/(a*b*c*d*e*f*g*h*i*j*k*l) = sin(x)/a/b/c/d/e/f/g/h/i/j/k/l",                 # thirteen symbols
    "sin(x)/(a**65 + 1)/b/b = sin(x)/((a**65 + 1)*b**2)",                                # a factor that weighs 65
    f"sin(x)/{TERMS_513}/z/z = sin(x)/({TERMS_513}*z**2)",                               # past the term bound
)
FALSE = ("sin(x)/a/a = sin(x)/a**3", "diff(s/a, s)**2 = 2/a**2", "sqrt(x)/a/a = sqrt(x)/b**2", "cos(t)/R/R = sin(t)/R**2",
         "sin(x)/(a*(a + 1)) = sin(x)/(a**2 - a)")
ROWS = tuple((c, H) for c in LIFTED) + tuple((c, B) for c in REMOVABLE + MISSED + FALSE)


def verdict_of(claim):
    return read(*equality(claim))


def sides(claim):
    return claim.split(" = ")


@pytest.mark.parametrize("claim,want", ROWS)
def test_each_reading(claim, want):
    assert verdict_of(claim) == want


def test_the_rows_are_not_thin():
    assert len(LIFTED) >= 37 and len(REMOVABLE) >= 31 and len(MISSED) >= 18 and len(set(c for c, _ in ROWS)) == len(ROWS)


@pytest.mark.parametrize("claim", LIFTED + REMOVABLE + MISSED)
def test_the_guard_names_a_difference_in_every_row_so_the_proof_is_what_is_read(claim):
    """Without a named difference nothing is asked, and a row would say nothing of the proof."""
    assert M._domain_mismatch(*sides(claim), [])
    assert M._same_zeros(*sides(claim), []) is False


@pytest.mark.parametrize("claim", LIFTED)
def test_a_lifted_row_is_lifted_by_the_proof_and_nothing_else(claim, monkeypatch):
    assert M._same_singular_set(*sides(claim), []) is True
    monkeypatch.setattr(M, "_same_singular_set", lambda *_args: False)
    assert verdict_of(claim) == B


@pytest.mark.parametrize("claim", REMOVABLE + MISSED)
def test_what_is_kept_is_kept_by_the_proof(claim):
    assert M._same_singular_set(*sides(claim), []) is False


RENAMES = ({"a": "z", "x": "q", "s": "w", "b": "a", "c": "x", "t": "s", "R": "b", "h": "c", "y": "t"},
           {"a": "x", "x": "a", "s": "y", "y": "s", "b": "zz", "t": "u"})


@pytest.mark.parametrize("claim,want", [row for row in ROWS if len(row[0]) < 90
                                        and not row[0].startswith(("sin(x)/(a*b*c", "tan(x)*cos(x)"))])
@pytest.mark.parametrize("mapping", RENAMES)
def test_a_reading_does_not_move_with_the_names(claim, want, mapping):
    """The proof compares polynomials, so no name can move it. Left out: the two rows that spend every letter, and
    tan(x)*cos(x), whose difference sympy reduces under one naming and not under another."""
    moved = renamed(claim, mapping)
    assert moved != claim and verdict_of(moved) == want


# ── when it is asked ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("claim", ("x/x = 1", "1/(x**2 - 2*x*y + y**2) = 1/(x - y)**2",      # no call: _same_zeros alone
                                   "1/(y + x) = 1/(x + y)",                                  # _same_zeros lifts
                                   "sin(x)/a = sin(x)/a",                                    # no difference named
                                   "sin(x)/a/a = sin(x)/a**3"))                              # a non-zero difference
def test_the_proof_is_not_asked(claim, monkeypatch):
    monkeypatch.setattr(M, "_same_singular_set", lambda *_args: pytest.fail("nothing asks it here"))
    monkeypatch.setattr(M, "_denominators", lambda *_args: pytest.fail("nothing reads for it here"))
    verdict_of(claim)


@pytest.mark.parametrize("claim", ("sin(x)/a/a = sin(x)/a**2", "sin(x)*a/a = sin(x)"))
def test_the_proof_is_asked_once_and_after_the_first(claim, monkeypatch):
    order, first, second = [], M._same_zeros, M._same_singular_set
    monkeypatch.setattr(M, "_same_zeros", lambda *args: order.append("zeros") or first(*args))
    monkeypatch.setattr(M, "_same_singular_set", lambda *args: order.append("singular") or second(*args))
    verdict_of(claim)
    assert order == ["zeros", "singular"]


def test_the_guard_reads_as_it_did():
    assert M._domain_mismatch("sin(x)/a/a", "sin(x)/a**2", []) == "a, a**2"
    assert M._same_zeros("sin(x)/a/a", "sin(x)/a**2", []) is False       # a call ends the first proof before any read


# ── the sentence ────────────────────────────────────────────────────────────────────────────────────────────────────
def detail_of(claim):
    a, b = sides(claim)
    return M.verify_equality({"expr_a": a, "expr_b": b}).detail


@pytest.mark.parametrize("claim", MISSED[:4] + REMOVABLE[:2])
def test_a_side_with_a_call_is_not_told_its_singularity_is_removable(claim):
    """Nothing has shown it to be. The sentence says what is known: the denominators differ as written, and are not
    proved to vanish together."""
    detail = detail_of(claim)
    assert "holds only off the singular set (denominator vanishes at: " in detail
    assert detail.endswith(M._NOT_PROVED) and "removable" not in detail


def test_two_sides_written_out_are_told_what_they_were():
    assert detail_of("x/x = 1") == f"x/x == 1 holds only off the singular set (denominator vanishes at: x); {M._REMOVABLE}"


def test_the_expand_path_keeps_its_own_sentence(monkeypatch):
    real = M.simplify
    monkeypatch.setattr(M, "simplify", lambda value: sympy.Symbol("unreduced") if value == 0 else real(value))
    assert detail_of("log(x)/(a*b) = log(x)/a/b").endswith("; not an unconditional identity")
    assert verdict_of("sin(x)/a/a = sin(x)/a**2") == H                   # and the proof lifts there too


def test_a_lifted_claim_says_the_difference_is_zero_and_no_more():
    assert detail_of("sin(x)/a/a = sin(x)/a**2") == "sin(x)/a/a = sin(x)/a**2; the difference simplifies to 0"


# ── the list ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_call_on_the_list_keeps_its_argument_as_written():
    """The proof sees a denominator inside such a call only because the unevaluated read builds the call unevaluated."""
    assert M._ENTIRE | M._TOTAL <= M._UNEVALUATED_FUNCS
    assert not (M._ENTIRE | M._TOTAL) & M._CALCULUS and not M._CALCULUS & M._UNEVALUATED_FUNCS


@pytest.mark.parametrize("text,parts,binds", (
    ("diff(f, x)", ["f"], None), ("diff(f, x, 2)", ["f"], None), ("diff(f, x, y)", ["f"], None),
    ("integrate(f, x)", ["f"], None), ("integrate(f, (x, low, high))", ["f", "low", "high"], "x")))
def test_the_forms_of_a_diff_and_an_integrate_on_the_list(text, parts, binds):
    import ast
    got = M._calculus_parts(ast.parse(text, mode="eval").body)
    assert ([part.id for part in got[0]], got[1]) == (parts, binds)


@pytest.mark.parametrize("text", ("diff(f)", "diff(f, 2)", "diff(f, (x, 2))", "diff(f, x, 0)", "diff(f, x, -1)",
                                  "diff(f, x, 1.5)", "integrate(f)", "integrate(f, x, y)", "integrate(f, (x, low))",
                                  "integrate(f, (x, low, high), (y, low, high))", "integrate(f, (2, low, high))",
                                  "integrate(f, (x, low, high, more))",
                                  "integrate(f, 2)"))
def test_the_forms_off_it(text):
    import ast
    assert M._calculus_parts(ast.parse(text, mode="eval").body) is None


@pytest.mark.parametrize("text", ("sin(x)/a", "-sin(x)", "+sin(x)", "sqrt(Abs(x))", "sin(x)**2", "sin(x)**-2", "pi*E*x",
                                  "diff(sin(x)/a, x)", "sin(integrate(s, (s, 0, x)))"))
def test_what_the_tree_takes(text):
    import ast
    assert M._listed_with_calls(ast.parse(text, mode="eval").body, {})


@pytest.mark.parametrize("text", ("tan(x)", "log(x)", "sin(x, x)", "sin()", "sin(x=1)", "sin(x, y=1)", "f.sin(x)", "sin(x)**y", "sin(x)**2.0",
                                  "-(sin(x) + 1)", "~sin(x)", "sin(x) % 2", "sin(1.5)", "I*sin(x)", "oo", "inf", "zoo",
                                  "nan", "EulerGamma", "sin(tan(x))", "diff(tan(x), x)", "diff(sin(x))",
                                  "tan(x)**2", "sin(x) + tan(x)", "tan(x) + sin(x)", "sin(x)/tan(x)", "-tan(x)"))
def test_what_it_does_not(text):
    import ast
    assert not M._listed_with_calls(ast.parse(text, mode="eval").body, {})


def test_a_name_the_claim_binds_is_a_symbol_whatever_it_spells():
    import ast
    assert M._listed_with_calls(ast.parse("I*sin(x)", mode="eval").body, {"I": sympy.Symbol("I")})
    a, b = "sin(x)/(I*a)/a", "sin(x)/(I*a**2)"
    assert M.verify_equality({"expr_a": a, "expr_b": b, "variables": ["I", "a", "x"]}).status == "CONFIRMED"
    assert M.verify_equality({"expr_a": a, "expr_b": b}).status == "MISMATCH"        # there I is the number, and no rational


def test_the_whole_side_is_read_as_a_value_too(monkeypatch):
    """The tree is one read and the value another, as in _same_zeros: a side whose value is off the list ends the proof."""
    real = M._value_listed
    monkeypatch.setattr(M, "_value_listed", lambda value, smooth: smooth and real(value, smooth))
    assert M._same_singular_set("sin(x)/a/a", "sin(x)/a**2", []) is False


@pytest.mark.parametrize("value,smooth,want", (
    ("sin(x)/a", True, True), ("sqrt(x)", False, True), ("sqrt(x)", True, False), ("Abs(x)", False, True),
    ("Abs(x)", True, False), ("log(x)", False, False), ("tan(x)", False, False), ("x**y", False, False),
    ("x**Rational(1, 3)", False, False), ("Piecewise((x, x > 0), (0, True))", False, False),
    ("Integral(x, x)", False, False), ("Derivative(sin(x), x)", False, False), ("pi*E", True, True), ("I", False, False),
    ("1.5*x", False, False), ("sin(log(x))", False, False), ("sin(sqrt(x))", True, False), ("sin(sqrt(x))", False, True),
    ("log(x)**2", False, False), ("log(x)**-1", True, False), ("sqrt(log(x))", False, False), ("sqrt(x)**3", False, True)))
def test_the_list_on_a_value(value, smooth, want):
    assert M._value_listed(sympy.sympify(value, evaluate=False), smooth) is want


def test_a_denominator_is_read_whether_or_not_it_holds_a_symbol():
    x = sympy.Symbol("x")
    zero = M._parse(f"1/{ZERO} + 1/x", [], evaluate=False)
    assert M._pole_bases(zero) == {x}
    assert {str(factor) for factor in M._denominator_factors(zero)} == {"x", "-1*1 + cos(1)**2 + sin(1)**2"}


def test_what_a_side_is_read_as():
    factors, bound, symbols, handed = M._denominators("integrate(1/(a*x + b)**2, (x, 0, 1/c))/d/d", [])
    assert {str(f) for f in factors} >= {"a*x + b", "c", "d"} and bound == {"x"}
    assert {str(s) for s in symbols} >= {"a", "b", "c", "d", "x"} and len(handed) == 1
    assert {str(f) for f in handed[0][1]} == {"a*x + b", "c"}
    assert M._denominators("tan(x)/a", []) is None and M._denominators(NINE, []) is None
    assert M._denominators(EIGHT, []) is not None


def test_a_denominator_that_is_zero_everywhere_has_no_zeros_to_compare():
    """Through a claim the parser refuses it first; the proof refuses it on its own too."""
    assert M._same_singular_set("sin(x)/(a - a)/b/b", "sin(x)/((a - a)*b**2)", []) is False
    assert M._same_singular_set("sin(x)/(a - a + c)/b/b", "sin(x)/((a - a + c)*b**2)", []) is True


def test_any_failure_keeps_the_guards_reading(monkeypatch):
    monkeypatch.setattr(M, "_denominators", lambda *_args: 1 / 0)
    assert M._same_singular_set("sin(x)/a/a", "sin(x)/a**2", []) is False
    assert verdict_of("sin(x)/a/a = sin(x)/a**2") == B


# -- the cost: the proof reads each diff and integrate again, and runs none again ------------------------------------

def runs(monkeypatch):
    """Every run of sympy's own diff and integrate, as (name, arguments)."""
    seen = []
    for name in ("diff", "integrate"):
        real = M._FUNCTIONS[name]
        monkeypatch.setitem(M._FUNCTIONS, name, lambda *args, _name=name, _real=real: seen.append((_name, args)) or _real(*args))
    return seen


WITH_CALCULUS = tuple(claim for claim in LIFTED if "diff(" in claim or "integrate(" in claim)


def test_rows_with_a_diff_or_an_integrate_are_there_to_count():
    assert len(WITH_CALCULUS) >= 15


@pytest.mark.parametrize("claim", WITH_CALCULUS)
def test_the_proof_runs_no_call_again(claim, monkeypatch):
    """With the proof and with the proof left out, a claim runs its calls the same number of times, and never twice on
    the same arguments."""
    seen = runs(monkeypatch)
    assert verdict_of(claim) == H
    with_proof = [(name, M._structure(args)) for name, args in seen]
    del seen[:]
    monkeypatch.setattr(M, "_same_singular_set", lambda *_args: False)
    assert verdict_of(claim) == B
    assert len(with_proof) == len(seen) > 0 and len(set(with_proof)) == len(with_proof)


def test_without_the_record_the_proof_runs_each_call_again(monkeypatch):
    """What the record is for, and that the count above can see a second run."""
    claim = "integrate(2*s/(s**2 + 1)**2, s)/a/a = -1/((s**2 + 1)*a**2)"
    seen = runs(monkeypatch)
    assert verdict_of(claim) == H
    kept = len(seen)
    del seen[:]
    monkeypatch.setattr(M, "_once_a_claim", lambda name, function, args: function(*args))
    assert verdict_of(claim) == H and len(seen) >= kept + 2


def test_the_record_stands_while_the_claim_is_read_and_is_dropped_after(monkeypatch):
    during, real = [], M._pole_answer
    monkeypatch.setattr(M, "_pole_answer", lambda *args, **kw: during.append(dict(M._CLAIM.record)) or real(*args, **kw))
    assert getattr(M._CLAIM, "record", None) is None
    assert verdict_of("diff(s/a, s)**2 = 1/a**2") == H
    assert during and all(during) and M._CLAIM.record is None


def test_the_record_lives_for_one_check_and_an_inner_check_keeps_the_outer_one():
    inside = []

    @M._one_claim
    def check(spec):
        inside.append(M._CLAIM.record)
        if spec == "inner":
            return "read"
        assert check("inner") == "read"
        inside.append(M._CLAIM.record)
        if spec == "raises":
            raise ZeroDivisionError
        return spec

    assert check("plain") == "plain" and check.__name__ == "check"
    assert inside[0] == {} and inside[0] is inside[1] is inside[2] and M._CLAIM.record is None
    with pytest.raises(ZeroDivisionError):
        check("raises")
    assert M._CLAIM.record is None and inside[3] is not inside[0]


def test_another_thread_has_no_record():
    import threading
    seen = []

    @M._one_claim
    def check(_spec):
        thread = threading.Thread(target=lambda: seen.append(getattr(M._CLAIM, "record", None)))
        thread.start()
        thread.join()
        return M._CLAIM.record

    assert check(None) == {} and seen == [None]


def counted():
    seen = []

    def function(*args):
        seen.append(args)
        return sympy.Integer(len(seen))
    return function


def test_a_call_runs_once_for_each_exact_structure_of_its_arguments():
    x, function = sympy.Symbol("x"), counted()
    written, summed = sympy.Add(x, 1, evaluate=False), x + 1
    assert sympy.srepr(written) == sympy.srepr(summed) and written.args != summed.args      # why srepr is no key
    assert [M._once_a_claim("diff", function, [written, x]) for _ in range(2)] == [1, 2]    # no record: it runs

    @M._one_claim
    def check(_spec):
        return [M._once_a_claim(name, function, args) for name, args in (
            ("diff", [written, x]), ("diff", [written, x]), ("diff", [summed, x]), ("integrate", [written, x]),
            ("diff", [written, sympy.Symbol("x", real=True)]), ("diff", [written, (x, 2)]), ("diff", [written, [x, 2]]),
            ("diff", [written, (x, 2)]), ("diff", [written, (x, sympy.Float(2))]), ("diff", [written, (x, "2")]))]

    assert check(None) == [3, 3, 4, 5, 6, 7, 8, 7, 9, 10]


def test_arguments_too_deep_to_key_just_run():
    function, deep = counted(), sympy.Symbol("x")
    for _ in range(3000):
        deep = sympy.Add(deep, 1, evaluate=False)

    @M._one_claim
    def check(_spec):
        return [M._once_a_claim("diff", function, [deep]) for _ in range(2)]

    assert check(None) == [1, 2] and M._CLAIM.record is None


def test_only_a_diff_and_an_integrate_are_kept_and_only_verify_equality_keeps(monkeypatch):
    kept = []
    monkeypatch.setattr(M, "_once_a_claim", lambda name, function, args: kept.append(name) or function(*args))
    assert verdict_of("sin(x)/a/a + simplify(x) + diff(x, x) + integrate(1, (x, 0, 1)) = sin(x)/a**2 + x + 2") == B
    assert set(kept) == {"diff", "integrate"}
    assert M.verify_equality.__wrapped__.__name__ == "verify_equality"
    wrapped = [name for name in dir(M) if name.startswith("verify_") and hasattr(getattr(M, name), "__wrapped__")]
    assert wrapped == ["verify_equality"]
