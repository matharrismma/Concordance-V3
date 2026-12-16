"""Mathematics verifier — symbolic checks via sympy.

  * equality   : simplify(a - b) == 0, with a removable-singularity / pole GUARD
                 so x/x == 1 is NOT sealed as an unconditional identity
  * derivative : d/dx f == g symbolically
  * inequality : L op R symbolically, with a sampling fallback
  * integral / limit / solve / series / matrix / ode

sympy (~4s import) loads on first use via _ensure_sympy, so the engine cold start
stays fast. Ported as-is from 1.0 — the derivation moat, the 0-false-positive crown.
"""
from __future__ import annotations

import ast as _ast
import bisect as _bisect
import builtins as _builtins
import decimal as _decimal
import fractions as _fractions
import functools as _functools
import itertools as _itertools
import math as _math
import operator as _operator
import re as _re
import threading as _threading
import types as _types
import unicodedata as _unicodedata
from typing import Any, Dict, List, Optional, Tuple

from .base import VerifierResult, band, clamp_tol, confirm, error, mismatch, na
from .base import held_to_rounding, literal_is_claim, stated_place, stated_precision, stated_window, window_for
from .base import dispatch  # declarative run() driver
from ._integer import _claimed_integer, _exact_integer, _exact_bool  # THE RULE's two readers (verifiers/_integer.py)

simplify = diff = integrate = limit = solve = None
Symbol = oo = S = expand = _SympifyError = None
_PARSE_ERRORS = (SyntaxError, TypeError, ValueError, NotImplementedError)
_sympy_loaded = False
_sympy_ok = None  # None = untried; True/False after first attempt
# The parser's tables, built once from sympy in _ensure_sympy.
_sp = None                  # the sympy module
_SYMPY_VALUES = ()          # what counts as a sympy value: Basic, and MatrixBase, since a mutable Matrix is no Basic
_FUNCTIONS: Dict[str, Any] = {}     # each name on _ALLOWED_FUNCS that sympy binds to a callable
_CONSTANTS: Dict[str, Any] = {}     # the only names that read as a value without the caller supplying them
_NOT_SYMBOLS = frozenset()  # every other name sympy would read as something other than a symbol


def _ensure_sympy() -> bool:
    """Import sympy on first use. Idempotent. Returns True if sympy is available, False on a
    stdlib-only box (the optional `math` extra is not installed). Callers degrade to a clean
    NOT_APPLICABLE — the symbolic checks genuinely need sympy — rather than crash, so the engine
    keeps running offline. (set_algebra does not need sympy; it uses the pure-stdlib engine.)"""
    global simplify, diff, integrate, limit, solve
    global Symbol, oo, S, expand, _SympifyError, _PARSE_ERRORS, _sympy_loaded, _sympy_ok
    global _sp, _SYMPY_VALUES, _FUNCTIONS, _CONSTANTS, _NOT_SYMBOLS
    if _sympy_loaded:
        return _sympy_ok
    try:
        import sympy as _sympy
        from sympy import (
            simplify as _s, diff as _d, integrate as _i, limit as _l, solve as _so,
            Symbol as _Sy, oo as _oo, S as _S, expand as _e, SympifyError as _SE,
        )
        simplify, diff, integrate = _s, _d, _i
        limit, solve, Symbol, oo, S, expand = _l, _so, _Sy, _oo, _S, _e
        _SympifyError = _SE
        _PARSE_ERRORS = (_SE, SyntaxError, TypeError, ValueError, NotImplementedError)
        bound = {n: getattr(_sympy, n, None) for n in _sympy.__all__}
        _FUNCTIONS = {n: bound[n] for n in _ALLOWED_FUNCS if callable(bound.get(n))}
        _FUNCTIONS.update(abs=abs, round=round)    # the two builtin spellings on the list
        _CONSTANTS = {n: bound[n] for n in _CONSTANT_NAMES}
        # What sympy's own auto_symbol reads as an object and not a symbol: anything `from sympy import *`
        # binds to a Basic, a class or a callable, Q, and every real builtin function.
        _NOT_SYMBOLS = frozenset(
            {n for n, v in bound.items() if isinstance(v, (_sympy.Basic, type)) or callable(v) or v is _sympy.Q}
            | {n for n, v in vars(_builtins).items() if isinstance(v, _types.BuiltinFunctionType)})
        _SYMPY_VALUES = (_sympy.Basic, _sympy.MatrixBase)
        _sp = _sympy
        _sympy_ok = True
    except ModuleNotFoundError:
        _sympy_ok = False
    _sympy_loaded = True
    return _sympy_ok


# Characters that are NOT part of any valid math expression string. ast.parse treats '#' as a
# comment and silently drops the rest, so the text after it would never be read — reject such
# inputs early.
#
# `%` WAS ON THIS LIST AND DID NOT BELONG THERE (removed 2026-08-02): SymPy evaluates `16 % 9`
# as Mod natively, and blacklisting it left the fleet unable to check MODULAR ARITHMETIC at all
# — every "n mod m = k" claim returned INCOMPLETE, found when the vortex-math assay tried to
# seal the doubling cycle (16→7, 32→5, 64→1 ... mod 9) and could not. Casting out nines is the
# oldest integrity check in bookkeeping — the ancestor of this project's own hashes — and the
# fleet could not perform it.
_INVALID_EXPR_RE = _re.compile(r"[#@!$&\[\]\{\}\\|`]")

# The word form people actually write: "16 mod 9". Normalized to the operator before parsing so
# every mode (equality, equation, solve, limit) reads it. Word-boundary only, and NEVER before a
# parenthesis: the first draft's IGNORECASE happily rewrote the function form `Mod(16, 9)` into
# `%(16, 9)` — the exact thing its own comment promised it would not touch, caught by the test
# minutes after it was written. The lookahead is the promise, made structural.
_MOD_WORD_RE = _re.compile(r"\bmod\b(?!\s*\()", _re.IGNORECASE)

# Compute-DoS guards: a short input like 9**9**9 expands to a ~369M-digit bignum.
_MAX_POW_EXP = 10000
_MAX_POW_BITS = 2 ** 20     # the size of an integer or rational power, however its base was built
_MAX_AST_NODES = 2000
_MAX_AST_DEPTH = 60
_MAX_EXPR_CHARS = 4000

# What the pole proof may spend, set by measurement with sympy 1.14.0 (MEASURED.md, "Poles, as written"). Past any limit the
# proof ends and the guard's reading stands, so a limit can never move a verdict but back to what it was.
_MAX_POLE_TERMS = 500       # every written factor of one claim, each side's product, and what a worked detail expands
_MAX_POLE_WEIGHT = 64       # one written factor's degree and coefficient bits, read without expanding: see _weight
_MAX_POLE_SYMBOLS = 12      # the symbols of one claim, which every Poly is dense in

# What a limit claim can state, and what may stand in a form whose sides are read at a finite point: see _on_the_list.
_UNSTATED = "unstated"      # what prose writes where it read no side: see verify_limit
_DIRECTIONS = ("+", "-", "+-", _UNSTATED)
_LISTED_CALLS = frozenset({"sin", "cos", "tan", "sinh", "cosh", "tanh", "exp", "log", "atan", "asin", "acos", "Abs", "sign"})
# How far a number on the list may reach: see _plain. What a value must read to count as settled: see _reads_above_the_margin.
# What a read must keep, and how far a form may cancel at the point: see _kept_its_digits and _digits_cancelled.
_MAX_PLAIN = 10**6
_MARGIN = 10**30            # a value at the point reads above 1/_MARGIN, or it is no value to rest on
_KEPT_BITS = 100
_AGREEING = 10**10          # the reads at 40 digits and at 80 agree to 10 digits
_MAX_CANCELLED = 10
# The numeric reads at runtime: see _inner_reads. Past this bound on any argument they stop, measured with sympy 1.14.0: an
# exp of 10**21 reads at once, and 10**100000 did not finish in 35 s.
_READ_DIGITS = 40
_READ_BOUND = 10**21

# SECURITY (red team 2026-08-06, CRITICAL; replaced 2026-11-04): sympy.sympify() EVALUATES arbitrary
# Python, and an expr that named its way out of it was an unauthenticated RCE reachable from public
# POST /verify. A guard in front of it was tried and is withdrawn: a check on a text that something
# else then evaluates cannot be made sufficient, because the text checked and the text evaluated
# differ. So no text from a request reaches sympify, parse_expr or any sympy entry that parses a
# string. parse_expression reads a text by walking Python's ast itself and builds sympy objects
# directly. What is not on its allowlist cannot run, because nothing runs. A missing function name
# yields INCOMPLETE (an honest gap), never a false verdict — add names here as real math needs them.
# Never add a function that parses a text built from what a request names: nsimplify did, with a
# name the request chose, and came off this list for that.
_ALLOWED_FUNCS = frozenset({
    # trig / inverse / hyperbolic
    "sin", "cos", "tan", "cot", "sec", "csc", "sinc", "asin", "acos", "atan", "acot", "asec",
    "acsc", "atan2", "sinh", "cosh", "tanh", "coth", "sech", "csch", "asinh", "acosh", "atanh",
    "acoth", "deg", "rad",
    # exp / log / roots / powers
    "exp", "log", "ln", "sqrt", "cbrt", "root", "Pow",
    # abs / sign / rounding
    "Abs", "abs", "sign", "floor", "ceiling", "frac", "round",
    # number theory / combinatorics
    "Mod", "gcd", "lcm", "igcd", "ilcm", "factorial", "factorial2", "binomial", "totient",
    "isprime", "factorint", "primerange", "nextprime", "prevprime",
    # special functions
    "gamma", "loggamma", "polygamma", "digamma", "beta", "erf", "erfc", "erfi", "zeta",
    "Ei", "li", "Si", "Ci",
    # min / max / complex
    "Min", "Max", "re", "im", "conjugate", "arg",
    # numbers / symbols
    "Rational", "Integer", "Float", "Number", "Symbol", "symbols", "Dummy",
    # relations / logic
    "Eq", "Ne", "Lt", "Le", "Gt", "Ge", "Equality", "Unequality", "StrictLessThan", "LessThan",
    "StrictGreaterThan", "GreaterThan", "Relational", "And", "Or", "Not", "Xor", "Nand", "Nor",
    "Implies", "Equivalent", "ITE", "Piecewise",
    # calculus
    "diff", "Derivative", "integrate", "Integral", "limit", "Limit", "Sum", "summation",
    "Product", "product", "Subs",
    # algebra / manipulation
    "simplify", "expand", "factor", "cancel", "together", "apart", "collect", "trigsimp",
    "radsimp", "N", "evalf", "Poly", "degree", "solve", "solveset", "roots",
    # matrices
    "Matrix", "ImmutableMatrix", "eye", "zeros", "ones", "diag", "Transpose", "det", "trace",
    "Determinant", "Trace", "Inverse", "transpose",
    # containers sympy constructors sometimes need
    "Tuple", "Interval", "FiniteSet", "S",
})

# The names that read as a value without a caller supplying them. Nothing else can: a Name is a
# caller's name, one of these, or a Symbol, so no Name yields a Python object from outside these.
_CONSTANT_NAMES = ("pi", "E", "I", "oo", "zoo", "nan", "EulerGamma", "GoldenRatio", "Catalan",
                   "TribonacciConstant", "true", "false")

# The functions that hand back a plain int or bool, not a sympy value.
_PLAIN_RESULT_FUNCS = frozenset({"igcd", "ilcm", "nextprime", "prevprime", "isprime"})

# The functions sympy's evaluate=False leaves unevaluated; every other call in an unevaluated read
# still evaluates, as it does there.
_UNEVALUATED_FUNCS = frozenset({
    "Abs", "im", "re", "sign", "arg", "conjugate", "acos", "acot", "acsc", "asec", "asin", "atan",
    "acosh", "acoth", "asinh", "atanh", "cos", "cot", "csc", "sec", "sin", "tan", "cosh", "coth",
    "csch", "sech", "sinh", "tanh", "exp", "ln", "log", "sqrt", "cbrt",
})

# The calls whose value is read only once the claim has bound it: see _gcd_or_lcm and _require_generators.
_GCD_LCM = frozenset({"gcd", "lcm"})
_GENERATOR_READERS = frozenset({"Poly", "degree"})
# The calls that substitute a value into what they are given. A degree or a Poly evaluates as it is read, so inside
# one of these it answers for the symbol and never for the value. diff and an indefinite integrate substitute nothing.
_BINDERS = frozenset({"Sum", "summation", "Product", "product", "Subs", "limit", "Limit", "solve", "solveset"})
_BINDERS_BY_LIMITS = frozenset({"integrate", "Integral"})
# What a refusal under _never_confirms says, true of every form it reaches.
_WHERE_INFINITY_CONFIRMS = "An infinite reading confirms only in a rational function with rational coefficients at a rational point"
# The two spellings of a limit, which answer through _limit_answer. Each call here reads its arguments by value: see _call.
_LIMIT_CALLS = frozenset({"limit", "Limit"})
_READ_BY_VALUE = _GCD_LCM | _GENERATOR_READERS | _LIMIT_CALLS

_ARITHMETIC = {_ast.Add: _operator.add, _ast.Sub: _operator.sub, _ast.Mult: _operator.mul,
               _ast.Div: _operator.truediv}
_TERMS, _FACTORS = (_ast.Add, _ast.Sub), (_ast.Mult, _ast.Div)

_WRITTEN_EXPONENT_RE = _re.compile(r"[eE]([+-]?[0-9_]+)$")


class ExpressionRefused(ValueError):
    """A text parse_expression will not read. A ValueError, so it is a member of _PARSE_ERRORS whether
    or not sympy has loaded yet, and each mode keeps its reading of a refused text."""


class NoMeaningRefused(ExpressionRefused):
    """A value the rule refuses. Its own kind, because a text refused this way is arithmetic with no
    meaning, never prose and never a claim that can be set aside: see _refuse_no_meaning."""


class UnboundRefused(NoMeaningRefused):
    """A value the claim never bound, refused before the call runs: see _gcd_or_lcm, _require_generators and _limit_answer.
    Its own kind, because every mode reads it as not checkable, where some read other refusals as errors."""


class PowerRefused(ExpressionRefused):
    """A text the power limits refuse. Its own kind, so an unevaluated read can say so: there a refusal
    is a pole that could not be looked for, and it must never read as no pole."""


class BoundRefused(ExpressionRefused):
    """A text past a bound on what a read may cost: its length, the nodes or the depth of its tree, the size of a
    power. Its own kind, because every mode reads it as not checkable, as it reads UnboundRefused. Nothing failed
    and nothing was found wrong with the claim: it was not read. Until 2026-12-05 numeric, system and inequality
    mode read it as an error, which the composite calls a failure on our side, and a worked chain read a true step
    past a bound as a false one."""


class PowerBoundRefused(PowerRefused, BoundRefused):
    """A power past the exponent bound or the bit bound: a PowerRefused to the unevaluated read, and a
    BoundRefused to every mode."""


def _normalise_expression(expr, word_mod: bool) -> str:
    """The one normal form, and the only text anything reads: no surrounding whitespace (ast.parse
    rejects it as an IndentationError), one spelling of a power, and, for mathematics alone, the word
    form of mod. Physics never read that word: there mod is a name a symbol may have, and reading the
    word would turn a claim that never parsed into one that reads."""
    expr = _MOD_WORD_RE.sub("%", str(expr)).strip() if word_mod else str(expr).strip()
    return expr.replace("^", "**")


# What a tree of written numbers is made of, beside the numbers: see _only_numbers.
_NUMBER_ARITHMETIC = (_ast.Expression, _ast.BinOp, _ast.UnaryOp, _ast.Add, _ast.Sub, _ast.Mult, _ast.Div, _ast.USub,
                      _ast.UAdd)


def _only_numbers(tree) -> bool:
    """Whether a tree is arithmetic on written numbers and nothing else: +, -, *, / and a sign, on integers and
    decimals. No name, no call, no power and no %, so what it costs to read is its arithmetic."""
    return all(isinstance(node, _NUMBER_ARITHMETIC)
               or (isinstance(node, _ast.Constant) and type(node.value) in (int, float))
               for node in _ast.walk(tree))


def _continues(node, child) -> bool:
    """Whether `child` is the left side of `node` and carries its sum, or its product, on. "a + b - c" is one sum
    to its writer, and to Python a tree that goes down its left side one level for every term."""
    return (isinstance(node, _ast.BinOp) and child is node.left and isinstance(child, _ast.BinOp)
            and any(isinstance(node.op, ops) and isinstance(child.op, ops) for ops in (_TERMS, _FACTORS)))


def _bound_tree(tree) -> None:
    """Today's node and depth limits, on the tree itself. Iterative, so a long chain is refused here
    and cannot overflow the stack; it is what keeps _Reader's recursion shallow.

    A LONG SUM IS NOT A DEEP ONE (2026-12-04). A sum written flat is one level to its writer and a level for
    every term to Python, so a column of sixty numbers added up was refused as too deeply nested. Where the tree
    is arithmetic on written numbers and nothing else (_only_numbers), a step down the left side that carries
    the same sum or product on (_continues) is no deeper. Nothing is nested there: every walker of the tree goes
    along it in a loop, and what it costs to read is its arithmetic. A tree that holds a name, a call, a power
    or a % is counted as it always was, because there the depth also bounds what sympy is handed: a hundred
    fractions in x added up is a long sum too, and no small thing to simplify."""
    flat = _only_numbers(tree)
    nodes = 0
    todo = [(tree, 1)]
    while todo:
        node, depth = todo.pop()
        nodes += 1
        if nodes > _MAX_AST_NODES:
            raise BoundRefused("expression too large")
        if depth > _MAX_AST_DEPTH:
            raise BoundRefused("expression too deeply nested")
        todo.extend((child, depth if flat and _continues(node, child) else depth + 1)
                    for child in _ast.iter_child_nodes(node))


def _ceiling(value) -> int:
    return -(-value.p // value.q)


def _settled(value):
    """The value of arithmetic an unevaluated read left written out, as 5000*2 for 10000. It rebuilds
    sums, products and powers and nothing else, so a Sum in an exponent is not run by bounding it. What
    will not rebuild, as an exponent holding a matrix, is no number to bound, and never fails a read."""
    if isinstance(value, (_sp.Add, _sp.Mul, _sp.Pow)):
        try:
            return value.func(*[_settled(arg) for arg in value.args])
        except Exception:
            return value
    return value


def _power_bits(base, exponent) -> int:
    """An upper bound on the bits of the integers base**exponent multiplies out, for a Rational
    exponent. It reads what it knows sympy carries a power through: a power's own base and exponent,
    the pieces of a Piecewise and the entries of a matrix. Everything else is default-deny: what
    carries a power cannot be known by name (a constant Poly is an integer, a matrix expression
    multiplies out when done), so a base it does not read counts every Rational inside it. So a root
    of an integer, which shows no integer at all, is bounded by the integer under it. Each step
    rounds up: a fraction never rounds the bound down. It binds a power and only a power: another
    spelling of one, such as exp of a multiple of a log, has only the timeout."""
    if isinstance(base, _sp.MatrixBase):
        # An entry of M**n is at most (rows * largest entry)**n for n >= 0. A negative power goes through
        # the determinant, whose size grows with the rows, so this is no upper bound for one.
        largest = max((_power_bits(entry, exponent) for entry in base), default=0)
        return largest + _ceiling(abs(exponent)) * base.rows.bit_length()
    if not isinstance(base, _sp.Basic):
        raise PowerRefused("a power is on a mathematical value")
    if base.is_Rational:
        return max(_operator.index(base.p).bit_length(), _operator.index(base.q).bit_length()) * _ceiling(abs(exponent))
    if isinstance(base, _sp.Piecewise):
        return max(_power_bits(piece, exponent) for piece, _condition in base.args)
    if isinstance(base, _sp.Pow):
        root, power = base.as_base_exp()
        power = _settled(power)
        if power.is_Rational:
            return _power_bits(root, abs(power * exponent))
    return sum(_power_bits(arg, exponent) for arg in base.args)


def _bound_power(base, exponent) -> None:
    """The exponent limit, and the cap on the bits of an integer or rational power. Both read the
    values already built, so they hold however the base or the exponent was written: an operator, the
    Pow function, a power nested on the base side. They bind an unevaluated read too. A call in that
    read still multiplies, and a base that collapsed in the evaluated read stands whole there, so this
    can refuse what the evaluated read took; _domain_mismatch fails closed on that."""
    exponent = _settled(exponent)
    if not getattr(exponent, "is_Number", False) or not exponent.is_finite:
        return
    if abs(exponent) > _MAX_POW_EXP:
        raise PowerBoundRefused("exponent too large")
    if exponent.is_Rational and _power_bits(base, exponent) > _MAX_POW_BITS:
        raise PowerBoundRefused("power too large")


def _require_sympy_values(value) -> None:
    """A value a call returned: a sympy value, or a list, tuple or dict of them at every depth. An
    iterator, a str or anything else is refused. This runs after the call, so it is a second line.
    What keeps a request's own text out of a parse is that no str and no callable can reach a call.
    A call can still parse a text sympy builds itself: a decimal in solve reaches sympy's string
    parser with numeric text made from that number, as it did before this parser existed."""
    if isinstance(value, _SYMPY_VALUES):
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _require_sympy_values(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            _require_sympy_values(key)
            _require_sympy_values(item)
    else:
        raise ExpressionRefused(f"a call returned a {type(value).__name__}, not a mathematical value")


def _holds(value, *wanted) -> bool:
    """Whether a built value is or contains any of these, through every container."""
    if isinstance(value, dict):
        return any(_holds(key, *wanted) or _holds(item, *wanted) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return any(_holds(item, *wanted) for item in value)
    return isinstance(value, _SYMPY_VALUES) and bool(value.has(*wanted))


def _refuse_no_meaning(value, written: bool, carried: bool) -> bool:
    """THE RULE: a value with no meaning never leaves the node that built it. sympy answers a division by
    zero and some poles with zoo, nan, AccumBounds or an oo of its own and carries on, and a later node can
    collapse that into an ordinary number: 1/zoo is 0. So each built value is tested here, at its own node,
    before anything can build on it. A value that is or contains zoo, nan or AccumBounds is refused. So is
    one that contains oo or -oo, unless it is itself written (a name that read as one) or was carried in by
    a value it was built from. It tests the value and never a name: a variable called oo is a symbol and
    earns nothing, and a written oo that reduced to a finite number carries nothing further. Returns whether
    the value holds an infinity, for the node that builds on it."""
    if _holds(value, _sp.zoo, _sp.nan, _sp.AccumBounds):
        raise NoMeaningRefused("a value with no meaning is not read")
    infinite = _holds(value, _sp.oo, -_sp.oo)
    if infinite and not (written or carried):
        raise NoMeaningRefused("an infinity nobody wrote is not read")
    return infinite


def _brief(value) -> str:
    """A value as a reason quotes it: short, so what the reason asks for is never cut off."""
    return str(value)[:40]


def _walk(values):
    """Each element of these values through every sequence, by sympy's own test for one. A dict is no sequence of
    numbers, so it stands as one element."""
    for value in values:
        if hasattr(value, "__iter__") and not isinstance(value, (dict, _sp.Dict)):
            yield from _walk(value)
        else:
            yield value


def _elements(values):
    """_walk, stopped one past what a text can write: a set can have no end. Lazy, so a first answer ends the walk."""
    return _itertools.islice(_walk(values), _MAX_AST_NODES + 1)


def _gcd_or_lcm(function, name: str, args: list):
    """THE RULE for gcd and lcm: they are read over exact rationals and nothing else. sympy reads anything else as
    polynomials, before a binder can substitute, and takes a unit it picks by the symbols' order; given a third
    number it reads that as a generator, and given a float it answers 1. So an element that is not an exact rational
    leaves the value unbound, and a bound call is the fold of sympy's two-argument function, where no number can be
    read as a generator. One element is its absolute value, so no fold keeps a sign."""
    elements = []
    for element in _elements(args):
        if not getattr(element, "is_Rational", False):
            raise UnboundRefused(f"{name} reads exact rational numbers and {_brief(element)} is not one: its value would "
                                 f"rest on a polynomial reading the claim never stated, whose unit sympy picks by the "
                                 f"symbols' order. Write exact numbers, or use mode polynomial with ring and generators")
        elements.append(element)
    if len(args) < 2 and not any(hasattr(arg, "__iter__") for arg in args):
        return function(*args)      # no sequence and no second number: sympy refuses it, and it stays refused
    if not 0 < len(elements) <= _MAX_AST_NODES:
        raise UnboundRefused(f"{name} of {'more numbers than a text can write' if elements else 'an empty sequence'} "
                             f"has no value to read. State the numbers")
    if len(elements) == 1:
        return abs(elements[0])
    return _functools.reduce(function, elements)


def _generators(value) -> tuple:
    """The generators sympy's own discovery finds in a value, in sympy's order. None where it reads none: what it
    cannot read, the call itself then answers as sympy does."""
    from sympy.polys.polytools import poly_from_expr
    try:
        return poly_from_expr(value)[0].gens
    except Exception:
        return ()


def _require_generators(name: str, args: list, binders: int) -> None:
    """THE RULE for Poly and degree: a value resting on generators nobody named is unbound. sympy discovers them and
    orders them by their names, so with two or more the value moves with what the symbols are called. A generator is
    named by a symbol, or by an expression discovery finds in the argument. Anything else in a generator's place, a
    number, a boolean, a sequence, a set or another expression, names none. sympy reads an integer there as a generator's
    index, so degree(x**2 + 1, 0) is 2, and most of the rest as a generator it does not find, where it answers 0. So each
    leaves the value unbound wherever there is a generator to miss: a constant has none. Poly reads a sequence of those
    as its generators, and a Poly carries the generators the claim gave it. Inside a binder, a
    value with a free symbol is unbound however it was written, since it evaluates before the binder substitutes: the
    reader counts binders and does not work out which symbol each one binds, so this refuses a value whose symbol
    nothing substitutes too."""
    from sympy.utilities.iterables import is_sequence
    if binders and any(getattr(element, "free_symbols", None) for element in _elements(args)):
        raise UnboundRefused(f"{name} of {_brief(args[0])} evaluates before the binder around it substitutes a value, so "
                             f"it would rest on the symbol and never on the value. Write the number it should be, or "
                             f"read it outside the binder")
    offered = args[1:]
    if name == "Poly" and len(offered) == 1 and is_sequence(offered[0]):
        offered = list(offered[0])
    if not args or (offered and all(isinstance(gen, _sp.Symbol) for gen in offered)):
        return
    carried = isinstance(args[0], _sp.Poly)
    found = args[0].gens if carried else _generators(args[0])
    stray = [gen for gen in offered if not isinstance(gen, _sp.Symbol) and gen not in found]
    if stray and found:
        raise UnboundRefused(f"{name} of {_brief(args[0])} takes {_brief(stray[0])} as a generator, which names none: only "
                             f"a symbol or a generator found in it does. Name the generators in the call, or use mode "
                             f"polynomial with ring and generators")
    if not offered and not carried and len(found) > 1:
        raise UnboundRefused(f"{name} of {_brief(args[0])} rests on the generators sympy discovers, {_brief(found)}, in an "
                             f"order their names set. Name the generators in the call, or use mode polynomial with ring "
                             f"and generators")


def _diverges(value) -> bool:
    """Whether a value read at a limit's point holds an infinity, zoo or nan."""
    return _holds(value, oo, -oo, _sp.zoo, _sp.nan)


def _fraction(value) -> bool:
    return bool(value.is_Rational) and abs(value.p) <= _MAX_PLAIN and value.q <= _MAX_PLAIN


def _root(value) -> bool:
    """A rational power of a positive fraction, in the form sympy leaves one: (2/3)**(1/3) is 2**(1/3)*3**(2/3)/3."""
    if value.is_Mul:
        return all(map(_root, value.args))
    return bool(value.is_Pow and _fraction(value.base) and value.base > 0 and _fraction(value.exp))


def _plain(value) -> bool:
    """PLAIN: a real number no zero or one can hide in. A flat sum of fractions, each alone or times pi, E or a root. A product
    of sums and a root of a sum are not plain, since (1 + sqrt(2))*(1 - sqrt(2)) + 1 is 0, and I is not, so the list reads a
    real function of a real variable at a real point."""
    for term in _sp.Add.make_args(value):
        number, rest = term.as_coeff_Mul()
        if not (_fraction(number) and (rest in (_sp.S.One, _sp.pi, _sp.E) or _root(rest))):
            return False
    return True


def _hold_to_the_power_bound(function, values: dict) -> None:
    """An exact read works a power out in full, and ((x**1000 + 1)**1000 + 1)**1000 at 7 has no symbol left to stop it, so each
    power is held to the parser's own bound before anything reads it, inner ones first. exp of a multiple of a log is another
    spelling of one, and sympy works it out the same way. Raises PowerRefused."""
    for node in _sp.postorder_traversal(function):
        if node.is_Pow:
            _bound_power(node.base.subs(values), node.exp)
        elif isinstance(node, _sp.exp):
            argument = node.args[0].subs(values)
            logs = [part for part in _sp.Mul.make_args(argument) if isinstance(part, _sp.log)]
            if len(logs) == 1:
                _bound_power(logs[0].args[0], argument / logs[0])


def _with_symbols_fixed(value, variable, point) -> tuple:
    """A value and a point with every symbol but the variable the one fixed irrational, the same for each, for one read alone:
    no renaming can move what it reads."""
    fixed = dict.fromkeys((value.free_symbols | point.free_symbols) - {variable}, _sp.sqrt(3))
    if fixed:
        _hold_to_the_power_bound(value, fixed)
    return value.subs(fixed), point.subs(fixed)


def _reads_above_the_margin(value, variable, point) -> bool:
    """SETTLED, for a value not exactly 0: it reads above the margin at 40 digits, inner values first and inside the read's
    bound. sympy's is_zero and is_finite decide nothing here: is_zero answers False for sin(cosh(1)**2 - sinh(1)**2 - 1), which
    is sin(0), and its answer on a disguised 1 moved with the hash seed. Whether a sum kept its digits is _no_zero_hides's."""
    value, point = _with_symbols_fixed(value, variable, point)
    _hold_to_the_power_bound(value, {variable: point})
    if _inner_reads(value, variable, point)[1]:
        return False
    read = value.subs(variable, point).evalf(_READ_DIGITS)
    return bool(read.is_number and abs(read) * _MARGIN > 1)


def _vanishes(value, variable, point) -> bool:
    """Whether a value is exactly 0 at the point. A zero subs does not reduce is no exact 0, and reads under the margin."""
    value, point = _with_symbols_fixed(value, variable, point)
    return value.subs(variable, point) == 0


def _settled_beside_a_zero(value, variable, point) -> bool:
    """A value that may be exactly 0 at the point: there it must also read above the margin at the read's distance, so one that
    is 0 everywhere is off the list. Elsewhere it reads above the margin at the point."""
    if _vanishes(value, variable, point):
        return _reads_above_the_margin(value, variable, point + _sp.sqrt(2) / 10**7)
    return _reads_above_the_margin(value, variable, point)


def _power_stands(power, variable, point) -> bool:
    """The base of a negative or non-integer power, settled, and a non-integer power over a zero stands only over x - p."""
    base = power.base
    if _diverges(base.subs(variable, point)):
        return power.exp.is_Integer     # the 1/(number + exp) _on_the_list places
    if not power.exp.is_Integer and base != variable - point and _vanishes(base, variable, point):
        return False
    return _settled_beside_a_zero(base, variable, point)


def _built_from_the_list(value, variable, point) -> bool:
    """The list's first sentence and its numbers, node by node: a symbol, a sum, a product, a rational power of these, and a
    call on _LISTED_CALLS whose argument is all of this and finite at the point, the function finite there too. Every part free
    of all symbols is plain. An exp with a pole passes here for _on_the_list to place, and nothing else takes an argument that
    diverges, so a function of one is off the list. Each value a pole or a jump turns on must be settled."""
    if not value.free_symbols:
        return _plain(value)
    if value.is_Symbol:
        return True
    if value.is_Add or value.is_Mul:
        free, held = value.as_independent(*value.free_symbols, as_Add=value.is_Add)
        return _plain(free) and all(_built_from_the_list(part, variable, point) for part in value.func.make_args(held))
    if value.is_Pow:
        if not _fraction(value.exp) or not _built_from_the_list(value.base, variable, point):
            return False
        return (value.exp.is_Integer and value.exp >= 0) or _power_stands(value, variable, point)
    if value.func.__name__ not in _LISTED_CALLS or not _built_from_the_list(value.args[0], variable, point):
        return False
    inner = value.args[0]
    argument = inner.subs(variable, point)
    if _diverges(argument):
        return isinstance(value, _sp.exp)
    if isinstance(value, _sp.log) and _vanishes(inner, variable, point):
        return inner == variable - point
    if isinstance(value, _sp.log):
        return _reads_above_the_margin(inner, variable, point)
    if isinstance(value, (_sp.Abs, _sp.sign)):
        return _settled_beside_a_zero(inner, variable, point)
    if isinstance(value, _sp.tan):
        return _reads_above_the_margin(_sp.cos(inner), variable, point)
    if isinstance(value, (_sp.asin, _sp.acos)):
        return all(_reads_above_the_margin(inner + edge, variable, point) for edge in (-1, 1))
    return not _diverges(value.func(argument))


def _is_cut(node) -> bool:
    return (node.is_Pow and not node.exp.is_Integer) or isinstance(node, (_sp.log, _sp.asin, _sp.acos))


def _exact(function, variable, point) -> bool:
    """EXACT: a form with a pole at the point, any part holding the variable with no finite value there, has every other part
    holding the variable rational at the point, the variable alone aside. A part is a sum, a product, a power or a call. A
    pole's reading rests on coefficients at the point: sympy decides their signs from a 2-digit read and cannot test them for
    zero, and where they are irrational a sum can cancel past what it reads and a coefficient can be 0 everywhere at any order,
    so no test of the form's parts reaches them. Where those values are rational the coefficients are exact. This reads
    nothing numeric: it is sympy's own evaluation at the point."""
    function, point = _with_symbols_fixed(function, variable, point)
    pole = inexact = False
    for node in _sp.preorder_traversal(function):
        if node.is_Atom or not node.has(variable):
            continue
        value = node.subs(variable, point)
        if _diverges(value):
            pole = True
        elif not value.is_Rational:
            inexact = True
    return not (pole and inexact)


def _kept_its_digits(value) -> bool:
    """Whether a number kept its digits: non-zero at 40 digits and at 80, the two reads agreeing to 10 digits, and the read at 40
    returning at least 100 bits. Neither test is enough alone: sympy's log and tan claim digits they lost, so
    log(cosh(54)**2 - sinh(54)**2) reads noise at full claimed precision, and its retry can land on one working precision, so
    tan(pi*(cosh(x) - sinh(x))*exp(x)) at 133 reads the same noise at both, at 1 bit."""
    once, twice = value.evalf(_READ_DIGITS), value.evalf(2 * _READ_DIGITS)
    if once == 0 or twice == 0 or not (once.is_number and twice.is_number):
        return False
    if not all(part == 0 or part._prec >= _KEPT_BITS for part in once.as_real_imag()):
        return False
    return bool(abs(once - twice) * _AGREEING <= abs(twice))


def _past_the_bound(node, variable, point) -> bool:
    """Whether a power or a call, its parts read, stands past the read's bound at the point: the power by its size, the call by
    its argument, as _inner_reads measures them. No value at the point is no read here."""
    if node.is_Pow:
        base = node.base.subs(variable, point)
        if _diverges(base):
            return False
        read = base.evalf(_READ_DIGITS)
        return bool(read != 0 and abs((node.exp * _sp.log(abs(read))).evalf(_READ_DIGITS)) > _READ_BOUND)
    if isinstance(node, _sp.Function):
        argument = node.args[0].subs(variable, point)
        return bool(not _diverges(argument) and abs(argument.evalf(_READ_DIGITS)) > _READ_BOUND)
    return False


def _no_zero_hides(function, variable, point) -> bool:
    """NO ZERO HIDES: sympy's reading rests on a zero test it cannot make, so the list makes that test first, and only by whether
    a read kept its digits. Every sum, every call and every non-integer power, with every other symbol the fixed irrational, is
    read once, bottom-up: at the point where it has a finite value, and at the read's distance where it is exactly 0 there or
    is a sum with no finite value there. So a zero that is 0 everywhere is off the list wherever it stands, and so is a disguised
    1 read through a call. Only exp stands past the read's bound, since an exp is never 0: a product or a power past it is
    unread and marks nothing, but a sum or any other call past it, or holding a part past it, settles nothing, and so does a
    part that needs the distance and stands past the bound there. Each read is bound before it runs, so none can hang."""
    function, point = _with_symbols_fixed(function, variable, point)
    near = point + _sp.sqrt(2) / 10**7
    past, seen = set(), set()
    for node in _sp.postorder_traversal(function):
        if node in seen:
            continue
        seen.add(node)
        if past.intersection(node.args) or _past_the_bound(node, variable, point):
            if node.is_Add or (isinstance(node, _sp.Function) and not isinstance(node, _sp.exp)):
                return False
            past.add(node)
            continue
        if not (node.is_Add or isinstance(node, _sp.Function) or (node.is_Pow and not node.exp.is_Integer)):
            continue
        value, at = node.subs(variable, point), point
        if _diverges(value):
            if not node.is_Add:
                continue
            at = near
        elif value == 0:
            at = near
        if at is near:
            _hold_to_the_power_bound(node, {variable: near})
            if _inner_reads(node, variable, near)[1]:
                return False
        if not _kept_its_digits(node.subs(variable, at)):
            return False
    return True


def _digits_cancelled(node, variable, point, power=1):
    """How far a form cancels at the point: for every sum with a finite non-zero value there, the digits between its largest
    term and the sum, read at 40 digits, times the powers it stands under, added across the whole form. A finite reading can
    still come from a number sympy derives and misreads, as 1 - x0**2 for acos and subs moving a log to another branch:
    acos((cosh(2*x/3) - 2*sinh(x/3)**2)/2) at 363 reads -pi/3 for a function that is pi/3. A sum exactly 0 at the point, or with
    no finite value there, counts nothing, so no margin applies and x**5 + x**7 at 0 stays on the list."""
    if node.is_Atom or not node.free_symbols:
        return 0
    digits = 0
    if node.is_Add:
        value = node.subs(variable, point)
        if value != 0 and not _diverges(value):
            whole = abs(value.evalf(_READ_DIGITS))
            largest = max(abs(term.subs(variable, point).evalf(_READ_DIGITS)) for term in node.args)
            digits = power * max(0, float(_sp.log(largest / whole, 10).evalf(10)))
    if node.is_Pow:
        return digits + _digits_cancelled(node.base, variable, point, power * abs(node.exp))
    return digits + sum(_digits_cancelled(part, variable, point, power) for part in node.args)


def _on_the_list(function, variable, point) -> bool:
    """THE LIST: the forms whose sides sympy is trusted for at a finite point, decided before any limit runs. Past it sympy's
    sides can agree and be wrong, as they are for 1/(exp(acot(x)) - exp(pi/2))**2 at 0, and no sample reaches every such form:
    each numeric test tried at runtime was beaten by a form built for it. So the trust is in what the function is built from,
    the list is measured by a slow sweep and not proved, and HOLDS on it means the claim survived. Each rule answers a false
    reading review or that sweep found. The point is plain or a bare symbol other than the variable. sympy loses the jump of an
    exp with a pole under an Add, so one stands only as the whole function times a number or as 1/(number + that), and holds no
    log and no non-integer power, where the modulus can grow while the phase spins. It reads Abs and sign at the point and not
    beside it, so each stands only as a factor of the whole product, with no other symbol inside, and that is counted by place
    and never by value: a factor does not license the same Abs elsewhere, as in Abs(x)/(Abs(x) + x). CUTS: log, a non-integer
    power, asin and acos hold no symbol but the variable, so a symbol nobody bound never decides which side of a cut it reads,
    and none of them, nor Abs nor sign, holds a cut, so no side goes complex under one. A non-integer power of a power is off,
    since sympy's leading term folds (g**n)**r to g**(n*r) and loses the branch: sqrt(x**2) - 1 at -1 reads -2. And each cut that
    holds the variable must still stand once each other symbol is the one fixed irrational, as it does not in (a - b)*log(x), so
    the read's one value never hides a side. Then _exact, _no_zero_hides and the digits a form may cancel. Every read is bound before it runs, an
    exact one by _hold_to_the_power_bound. Anything that fails to answer here is off the list."""
    try:
        if not (_plain(point) if not point.free_symbols else point.is_Symbol and point != variable):
            return False
        fixed, fixed_point = _with_symbols_fixed(function, variable, point)
        _hold_to_the_power_bound(fixed, {variable: fixed_point})
        if not _built_from_the_list(function, variable, point):
            return False
        kept = set(_sp.preorder_traversal(fixed))
        whole = function
        if function.is_Pow and function.exp == -1 and function.base.is_Add and len(function.base.args) == 2:
            whole = function.base.as_coeff_Add()[1]
        whole = whole.as_coeff_Mul()[1]
        unplaced = sum(isinstance(factor, (_sp.Abs, _sp.sign)) for factor in _sp.Mul.make_args(function))
        for node in _sp.preorder_traversal(function):
            if isinstance(node, _sp.exp) and _diverges(node.args[0].subs(variable, point)) and (node != whole or any(
                    isinstance(part, _sp.log) or (part.is_Pow and not part.exp.is_Integer)
                    for part in _sp.preorder_traversal(node.args[0]))):
                return False
            if isinstance(node, (_sp.Abs, _sp.sign)):
                unplaced -= 1
                if unplaced < 0 or node.free_symbols - {variable}:
                    return False
            if _is_cut(node) and (node.free_symbols - {variable} or (node.has(variable) and node not in kept)):
                return False
            if node.is_Pow and not node.exp.is_Integer and node.base.is_Pow:
                return False
            if (_is_cut(node) or isinstance(node, (_sp.Abs, _sp.sign))) and any(map(_is_cut, _sp.preorder_traversal(node.args[0]))):
                return False
        if not (_exact(function, variable, point) and _no_zero_hides(function, variable, point)):
            return False
        return _digits_cancelled(fixed, variable, fixed_point) <= _MAX_CANCELLED
    except Exception:
        return False


def _imaginary(value) -> bool:
    """Whether a read value is a finite number with a non-zero imaginary part."""
    return bool(value.is_number and value.is_finite and value.as_real_imag()[1] != 0)


def _inner_reads(function, variable, at) -> tuple:
    """Reads a function at a number, inner values first, so nothing past the bound reaches a call that would run without end
    on it. Returns whether any call or power argument, a power's base, or the value of a call or power inside the bound has
    a non-zero imaginary part, and whether the whole stands past the bound. What holds a value past the bound is unread and
    marks nothing, and the imaginary part is read before the bound: a function that has left the reals has left them however
    large it is, and a branch past the bound hides no other branch."""
    past, left = set(), False
    for node in _sp.postorder_traversal(function):
        if past.intersection(node.args):
            past.add(node)
            continue
        if isinstance(node, _sp.Pow):
            read = node.base.subs(variable, at).evalf(_READ_DIGITS)
            size = 0 if read == 0 else (node.exp * _sp.log(abs(read))).evalf(_READ_DIGITS)
        elif isinstance(node, _sp.Function):
            read = size = node.args[0].subs(variable, at).evalf(_READ_DIGITS)
        else:
            continue
        left = left or _imaginary(read)
        if abs(size) > _READ_BOUND:
            past.add(node)
        else:
            left = left or _imaginary(node.subs(variable, at).evalf(_READ_DIGITS))
    return left, function in past


def _off_the_reals(function, variable, at) -> bool:
    """Whether the function has left the reals at a number. What cannot be read marks nothing, so a failure here is a no."""
    try:
        left, unread = _inner_reads(function, variable, at)
        if left or unread:
            return left
        return _imaginary(function.subs(variable, at).evalf(_READ_DIGITS))
    except Exception:
        return False


def _leaves_the_reals(function, variable, point, sides):
    """The side of these, if any, where the function has left the reals: one read at sqrt(2)/10**7 from the point, irrational
    so no exponent lands on an integer. For the read alone every other symbol is one fixed irrational, the same for each, in
    the function and the point alike, so no rename can move it. It only ever refuses: it never confirms a claim and never
    breaks one. Apart from SETTLED and NO ZERO HIDES, no other numeric test runs. The distance is a number and no exact value,
    since sympy turns exp(n*log(d)) into d**n with n as large as the bound, and works that out in full."""
    function, point = _with_symbols_fixed(function, variable, point)
    near = _sp.sqrt(2) / 10**7
    for side in sides:
        if _off_the_reals(function, variable, (point + near if side == "+" else point - near).evalf(2 * _READ_DIGITS)):
            return side
    return None


def _limit_answer(function, variable, point, direction: str = "+-"):
    """THE RULE for a limit, for limit mode and for the functions limit and Limit. sympy reads one side and calls it the
    limit, and its sides can agree and be wrong, so a verdict rests on what is read here, in this order. Anything that gives
    no reading raises UnboundRefused. Otherwise it returns the value, an AccumBounds that only encloses one, or None where
    the sides disagree, and the sides themselves.
    (1) At a finite point sympy's sides are read only for a form on the list. (2) At oo or -oo direction changes nothing,
    nothing is sampled and no form is listed. What an infinite reading confirms, here or anywhere, is _never_confirms's. (3)
    '+-' reads both sides and a stated direction one, and a failure, an unevaluated Limit, a nan and a zoo give no reading. (4) A function
    that leaves the reals on a side, where a direction is stated or the sides disagree, gives none. Where sympy's sides agree
    that refuses nothing, so sqrt(x) at 0 = 0 stands. (5) An AccumBounds is an enclosure, and one held inside a call encloses
    nothing that can be read. (6) Sides that agree give the value, compared by equality before any subtraction at a finite
    point, since oo less oo is nan."""
    infinite = point in (oo, -oo)
    if not infinite and not _on_the_list(function, variable, point):
        raise UnboundRefused(f"{_brief(function)} at {_brief(point)} is off the list of forms whose sides are read at a finite "
                             f"point, where sympy's sides can agree and be wrong. Write it from plain numbers, sums, products, "
                             f"rational powers and sin, cos, tan, sinh, cosh, tanh, exp, log, atan, asin, acos, Abs and sign")
    sides = {}
    for side in "+" if infinite else direction:
        try:
            sides[side] = limit(function, variable, point, side)
        except Exception as e:
            raise UnboundRefused(f"sympy could not read the {side} side of {_brief(function)} at {_brief(point)}: "
                                 f"{type(e).__name__}. A verdict needs that side") from None
        if sides[side].has(_sp.Limit, _sp.nan, _sp.zoo):
            raise UnboundRefused(f"sympy's {side} side of {_brief(function)} at {_brief(point)} reads {_brief(sides[side])}, "
                                 f"which is no value. A verdict needs that side")
    first, last = list(sides.values())[0], list(sides.values())[-1]
    enclosed = _holds([first, last], _sp.AccumBounds)
    agree = first == last or (not enclosed and simplify(first - last) == 0)
    if not infinite and (direction != "+-" or not agree):
        left = _leaves_the_reals(function, variable, point, sides)
        if left:
            raise UnboundRefused(f"{_brief(function)} leaves the reals on the {left} side of {_brief(point)}, so sympy's side "
                                 f"is a branch the claim never named. State a direction on a side where it stays real")
    if enclosed and not (agree and isinstance(first, _sp.AccumBounds)):
        raise UnboundRefused(f"sympy's reading of {_brief(function)} at {_brief(point)} holds an enclosure inside a call, "
                             f"{_brief(first)}, so it gives no value to compare")
    return (first if agree else None), sides


def _rational_function(form, variable) -> bool:
    """Whether a form is built from the variable, rational numbers, sums, products and integer powers, and nothing else."""
    if form.is_Add or form.is_Mul:
        return all(_rational_function(part, variable) for part in form.args)
    if form.is_Pow:
        return bool(form.exp.is_Integer) and _rational_function(form.base, variable)
    return form == variable or bool(form.is_Rational)


def _never_confirms(value, function, variable, point) -> bool:
    """DECIDED: an infinite reading confirms only where zero is decidable, in a rational function of the variable at a rational
    point. There every coefficient is an exact rational, no digit is read and no branch is taken, so sympy's order and sign are
    facts. Anywhere else a claim equal to one reads not checkable, true ones with the false: oo and -oo fall outside it, where
    sympy answers oo for (cosh(x)**2 - sinh(x)**2 - 2)*x, which is -x, and so does a reading holding a symbol, since
    sign((a + 1)**2 - a**2 - 2*a - 1) is sign(0). Past that place zero is undecidable in general, by Richardson's theorem, and
    every test of a form's parts tried here was beaten by a form built for it: (sqrt(x**2) - 2)**2/(x + 2)**2 at -2 reads oo
    for a function that is 1. This reads nothing numeric and only ever refuses."""
    return _diverges(value) and not (point.is_Rational and _rational_function(function, variable))


def _limit_call(name: str, args: list):
    """The functions limit and Limit: the value when _limit_answer has one, and for anything else UnboundRefused, so neither
    ever answers from one side. A fourth argument, the only way these could state a side, stays refused: limit mode states
    one. Limit reads the function simplified at oo and -oo, as the base's compare did, so a finite reading there stands as at
    the base in every spelling."""
    if len(args) != 3:
        raise ExpressionRefused(f"{name} takes a function, a variable and a point. Limit mode states a side")
    if name == "Limit" and args[2] in (oo, -oo):
        args = [simplify(args[0]), *args[1:]]
    value, sides = _limit_answer(*args)
    if value is None:
        raise UnboundRefused(f"{name} of {_brief(args[0])} at {_brief(args[2])} has no one value: sympy reads "
                             f"{', '.join(map(_brief, sides.values()))}. Use limit mode, where direction states a side")
    if isinstance(value, _sp.AccumBounds):
        raise UnboundRefused(f"{name} of {_brief(args[0])} at {_brief(args[2])} has no one value to rest on: sympy reads it "
                             f"only as enclosed by {_brief(value)}")
    if _never_confirms(value, *args):
        raise UnboundRefused(f"{name} of {_brief(args[0])} at {_brief(args[2])} reads {_brief(value)}. {_WHERE_INFINITY_CONFIRMS}")
    return value


_CLAIM = _threading.local()      # .record: what each diff and integrate handed back, for the one claim being read


def _structure(value):
    """A value's exact structure, as a key: the class of every node and its arguments in the order they stand. srepr is
    no such key, because it sorts a sum's terms and a product's factors, and so reads s/a as written and s/a evaluated
    alike. A leaf is keyed by its class and its srepr, which holds a symbol's assumptions and a float's precision."""
    if isinstance(value, (list, tuple)):
        return (type(value), *map(_structure, value))
    args = getattr(value, "args", None) if isinstance(value, _sp.Basic) else None
    if not args:
        return type(value), (_sp.srepr(value) if isinstance(value, _sp.Basic) else repr(value))
    return (type(value), *map(_structure, args))


def _once_a_claim(name, function, args):
    """What a diff or an integrate hands back, run once for each way one claim writes it. verify_equality reads a side
    more than once: evaluated, as written for the pole guard, and again in the proof that reads a call. Each read ran
    the call again, so an integral that took 2.0 s on the base took 4.1 s once that proof read it, and a refusal near a
    verify's time limit would have become a timeout. The record is keyed on the exact structure of the arguments, so
    a read is handed back only what that same call on those same arguments returned. It lives for one verify_equality
    in one thread and is dropped when that returns: nothing one claim computed reaches another. Outside
    verify_equality there is no record, and the call runs as it always did, as it does for arguments too deep to key."""
    record = getattr(_CLAIM, "record", None)
    if record is None:
        return function(*args)
    try:
        key = (name, _structure(args))
    except RecursionError:
        return function(*args)
    if key not in record:
        record[key] = function(*args)
    return record[key]


def _one_claim(check):
    """Give a check one record for _once_a_claim for as long as it runs. A check called inside another keeps the outer
    record, and leaves it standing."""
    @_functools.wraps(check)
    def run(spec):
        if getattr(_CLAIM, "record", None) is not None:
            return check(spec)
        _CLAIM.record = {}
        try:
            return check(spec)
        finally:
            _CLAIM.record = None
    return run


class _Reader:
    """Builds sympy objects from a bounded tree. A node it does not name is refused."""

    def __init__(self, source: str, names: Dict[str, Any], rational: bool, evaluate: bool, binders: int = 0):
        self.source, self.names, self.rational, self.evaluate = source, names, rational, evaluate
        self.carried = False    # whether a value the node being built was built from held an infinity
        self.binders = binders  # how many calls that substitute a value the node being built sits inside

    def read(self, node, in_call: bool = False):
        """Every node passes through here, so each built value meets the rule at its own node. Only a read
        that evaluates is tested: the unevaluated read is how a pole is seen, and a refusal there would
        read as no pole."""
        if not self.evaluate:
            return self._build(node, in_call)
        outer, self.carried = self.carried, False
        value = self._build(node, in_call)
        infinite = _refuse_no_meaning(value, isinstance(node, _ast.Name), self.carried)
        self.carried = outer or infinite
        return value

    def _build(self, node, in_call: bool):
        if isinstance(node, _ast.Constant):
            return self._number(node)
        if isinstance(node, _ast.Name):
            return self._name(node.id)
        if isinstance(node, _ast.BinOp):
            return self._binop(node)
        if isinstance(node, _ast.UnaryOp):
            return self._unary(node)
        if isinstance(node, _ast.Compare):
            return self._compare(node)
        if isinstance(node, _ast.Call):
            return self._call(node)
        if isinstance(node, _ast.Tuple) and in_call:   # so a matrix or a Sum limit can be written
            return tuple(self.read(item, in_call=True) for item in node.elts)
        raise ExpressionRefused(f"a {type(node).__name__} is not read as mathematics")

    def _number(self, node):
        if type(node.value) is int:
            return _sp.Integer(node.value)
        if type(node.value) is float:
            written = _ast.get_source_segment(self.source, node)
            exponent = _WRITTEN_EXPONENT_RE.search(written)    # a written 1eN is the power 10**N,
            if exponent and abs(_exact_integer(exponent.group(1))) > _MAX_POW_EXP:    # and sympy expands it whole
                raise BoundRefused("exponent too large")
            return _sp.Rational(written) if self.rational else _sp.Float(written)
        raise ExpressionRefused(f"a {type(node.value).__name__} literal is not a number here")

    def _name(self, name: str):
        if name.startswith("_"):
            raise ExpressionRefused("names beginning with underscore are not allowed")
        if name in self.names:
            return self.names[name]
        if name in _CONSTANTS:
            return _CONSTANTS[name]
        if name in _ALLOWED_FUNCS or name in _NOT_SYMBOLS:
            raise ExpressionRefused(f"{name} is not a value")
        return Symbol(name)

    def _evaluating(self):
        """The reader of what an unevaluated read still evaluates."""
        return self if self.evaluate else _Reader(self.source, self.names, self.rational, True, self.binders)

    def _operand(self, node):
        return self._arithmetic_value(self.read(node))

    @staticmethod
    def _arithmetic_value(value):
        if not isinstance(value, _SYMPY_VALUES) or isinstance(value, _sp.Tuple):
            raise ExpressionRefused("arithmetic is on sympy values only, never a tuple or list")
        return value

    def _binop(self, node):
        op = type(node.op)
        if op is _ast.Mod:
            # sympy's evaluate=False leaves % and everything under it evaluated.
            reader = self._evaluating()
            return reader._operand(node.left) % reader._operand(node.right)
        if op is not _ast.Pow and op not in _ARITHMETIC:
            raise ExpressionRefused(f"the operator {op.__name__} is not read as mathematics")
        if op is _ast.Pow and any(isinstance(n, _ast.BinOp) and isinstance(n.op, _ast.Pow)
                                  for n in _ast.walk(node.right)):
            raise ExpressionRefused("nested power tower not allowed")
        if op is not _ast.Pow and not self.evaluate:
            kind = _sp.Add if op in _TERMS else _sp.Mul
            return kind(*self._unevaluated_args(node), evaluate=False)
        if op is _ast.Pow:
            left, right = self._operand(node.left), self._operand(node.right)
            _bound_power(left, right)
            return left ** right if self.evaluate else _sp.Pow(left, right, evaluate=False)
        return self._folded(node)

    def _folded(self, node):
        """Arithmetic written flat, folded from its first operand in a loop. Python nests "a + b - c" down its left
        side, a level for every term, and a read that went down after it would be as deep as the sum is long. Each
        value built on the way is treated as the value of a node of its own (see read and _operand): it meets the
        rule with what the value before it and the operand just read carried, and what it carries is for the value
        built on it. The last value is this node's own: read tests it once more, and changes nothing by that."""
        chain = [node]
        while isinstance(chain[-1].left, _ast.BinOp) and type(chain[-1].left.op) in _ARITHMETIC:
            chain.append(chain[-1].left)
        value = self._operand(chain[-1].left)
        for link in reversed(chain):
            value = _ARITHMETIC[type(link.op)](value, self._operand(link.right))
            self.carried = _refuse_no_meaning(value, False, self.carried)
            self._arithmetic_value(value)
        return value

    def _unevaluated_args(self, node) -> list:
        """The arguments sympy's evaluate=False gives one Add or Mul. It flattens a sum written in a
        sum and a product written in a product, so x+(y+z) and x+y+z have one pole base. It does that
        to the tree, before anything is built: by the value built, a sum a call returned would be
        flattened too, and a product holding a matrix, which is a matrix by then, would not be. The left
        side, where Python nests a sum written flat, is gone along in a loop (see _folded)."""
        ops = _TERMS if type(node.op) in _TERMS else _FACTORS
        chain = [node]
        while isinstance(chain[-1].left, _ast.BinOp) and type(chain[-1].left.op) in ops:
            chain.append(chain[-1].left)
        args = [self._operand(chain[-1].left)]
        for link in reversed(chain):
            if isinstance(link.op, _ast.Sub):
                args.append(_sp.Mul(-1, self._operand(link.right), evaluate=False))
            elif isinstance(link.op, _ast.Div):
                args.append(_sp.Pow(self._operand(link.right), -1, evaluate=False))
            else:
                args.extend(self._flattened(link.right, ops))
        return args

    def _flattened(self, node, ops) -> list:
        if isinstance(node, _ast.BinOp) and type(node.op) in ops:
            return self._unevaluated_args(node)
        return [self._operand(node)]

    def _unary(self, node):
        if isinstance(node.op, _ast.USub):
            return -self._operand(node.operand)
        if isinstance(node.op, _ast.UAdd):
            return +self._operand(node.operand)
        raise ExpressionRefused(f"the operator {type(node.op).__name__} is not read as mathematics")

    def _compare(self, node):
        relation = {_ast.Lt: _sp.Lt, _ast.LtE: _sp.Le, _ast.Gt: _sp.Gt,
                    _ast.GtE: _sp.Ge}.get(type(node.ops[0]))
        if relation is None or len(node.ops) != 1:
            raise ExpressionRefused("one comparison by <, <=, > or >= is all that is read")
        left, right = self._operand(node.left), self._operand(node.comparators[0])
        return relation(left, right) if self.evaluate else relation(left, right, evaluate=False)

    def _call(self, node):
        func = node.func
        if not isinstance(func, _ast.Name) or func.id not in _ALLOWED_FUNCS:
            raise ExpressionRefused("call to a non-mathematical function is not allowed")
        name = func.id
        if name in self.names:
            raise ExpressionRefused(f"{name} is a value here, not a function")
        if name not in _FUNCTIONS:
            raise ExpressionRefused(f"{name} is not bound to a function")
        if node.keywords:
            raise ExpressionRefused("a call takes no keywords")
        # What follows the integrand and is no bare symbol is read as limits, in whatever form it was written.
        binds = name in _BINDERS or (name in _BINDERS_BY_LIMITS
                                     and not all(isinstance(arg, _ast.Name) for arg in node.args[1:]))
        self.binders += binds
        # A limit reads a decimal as what it writes: a float's rounding moves a jump or a pole off the point.
        rational, self.rational = self.rational, self.rational or name in _LIMIT_CALLS
        # The rule reads values, so it reads evaluated arguments even here in an unevaluated read, as % does: there
        # 2*3 is a product written out, and it is still the number 6.
        reader = self._evaluating() if name in _READ_BY_VALUE else self
        args = [reader.read(arg, in_call=True) for arg in node.args]
        self.rational = rational
        self.binders -= binds
        if name == "Pow" and len(args) >= 2:
            _bound_power(args[0], args[1])
        if name in _GENERATOR_READERS:
            _require_generators(name, args, self.binders)
        # sympy's rational read rewrites the name Float as well as the numbers.
        function = _sp.Rational if self.rational and name == "Float" else _FUNCTIONS[name]
        if name in _GCD_LCM:
            value = _gcd_or_lcm(function, name, args)
        elif name in _LIMIT_CALLS:
            value = _limit_call(name, args)
        elif not self.evaluate and name in _UNEVALUATED_FUNCS:
            value = function(*args, evaluate=False)
        elif name in _CALCULUS:
            value = _once_a_claim(name, function, args)
        else:
            value = function(*args)
        if name in _PLAIN_RESULT_FUNCS:
            if value is True or value is False:
                return _sp.true if value else _sp.false
            if type(value) is int:
                return _sp.Integer(value)
        _require_sympy_values(value)
        return value


_PYTHON_NESTING = "too many nested parentheses"     # Python's tokenizer, past 200 open brackets: 3.12 and 3.14 measured


def _python_tree(source: str):
    """The tree Python's parser builds from a text. Where that parser gives out on the nesting, before _bound_tree
    can count it, the text is past a bound like any other. Past 200 open brackets it says so in a SyntaxError. A
    long run of signs ends in a RecursionError on some versions: 3,900 of them did on 3.12 and were read on 3.14,
    where _bound_tree then refused them. Any other failure is the caller's to read, as it was."""
    try:
        return _ast.parse(source, mode="eval")
    except RecursionError:
        raise BoundRefused("expression too deeply nested") from None
    except SyntaxError as e:
        if _PYTHON_NESTING in str(e):
            raise BoundRefused("expression too deeply nested") from None
        raise


def parse_expression(text, names: Dict[str, Any] = None, rational: bool = False, evaluate: bool = True,
                     word_mod: bool = False, binders: int = 0):
    """Read an expression text into sympy objects. The one way any text reaches sympy.

    It normalises the text once, and everything after reads exactly that text: the limits apply to
    the tree ast.parse builds from it, and nothing re-reads the input. Nothing is evaluated. The
    tree is walked and each node on the allowlist is built directly; every other node is refused.

    names maps the caller's names to sympy values and wins over the constants. rational=True reads
    decimals as exact rationals, as sympify's rational=True does. evaluate=False builds what sympify's
    evaluate=False builds, for reading pole bases. word_mod=True reads the word form of mod, which
    mathematics has and physics does not. binders=1 reads a text the caller will substitute a value
    into, as if inside a call that does. A text the parser will not read, and any failure while
    reading it, raises ExpressionRefused."""
    if not _ensure_sympy():
        # stdlib-only box: the symbolic-math checks need sympy. Raise a _PARSE_ERRORS member so
        # every verify_* wrapper degrades to NOT_APPLICABLE with this reason, never a crash.
        raise ValueError("requires the optional math extra (sympy); not installed on this box")
    try:
        names = names or {}
        source = _normalise_expression(text, word_mod)
        if len(source) > _MAX_EXPR_CHARS:
            raise BoundRefused("expression too long")
        if _INVALID_EXPR_RE.search(source):
            raise ExpressionRefused(f"invalid characters in expression: {source!r}")
        # ast normalises identifiers, so a name NFKC would change would become two symbols: one as the
        # caller wrote it, one as the text was read.
        for word in (source, *names):
            if _unicodedata.normalize("NFKC", word) != word:
                raise ExpressionRefused("a text or name Unicode normalisation would change")
        tree = _python_tree(source)
        _bound_tree(tree)
        return _Reader(source, names, rational, evaluate, binders).read(tree.body)
    except ExpressionRefused:
        raise
    except Exception as e:  # a syntax error, RecursionError, or sympy refusing what it was handed
        raise ExpressionRefused(f"expression is not read as mathematics: {type(e).__name__}") from None


def _parse(expr: str, var_names: List[str] = None, rational: bool = False, evaluate: bool = True, binders: int = 0):
    if not _ensure_sympy():
        raise ValueError("requires the optional math extra (sympy); not installed on this box")
    locals_ = {n: Symbol(n) for n in (var_names or [])}
    locals_.setdefault("oo", oo)
    locals_.setdefault("inf", oo)
    # rational=True parses decimals as EXACT rationals (0.1 -> 1/10), so a chain like 520/1.04 = 500
    # or 6*0.1 = 0.60 is TRUE by exact arithmetic rather than tripping on the last IEEE-754 bit. This
    # TIGHTENS exactness (no float wobble); it never loosens it. Default off to leave every symbolic
    # caller (equality/derivative/limit/series) unchanged.
    return parse_expression(expr, locals_, rational, evaluate, word_mod=True, binders=binders)


def _pole_bases(expr):
    """Bases of NEGATIVE powers in a RAW (un-cancelled) sympy expression — the
    sub-expressions whose vanishing makes expr undefined. Detects removable
    singularities that simplify() would otherwise silently cancel."""
    from sympy import Pow
    poles = set()
    try:
        for sub in expr.atoms(Pow):
            base, exp_ = sub.as_base_exp()
            if exp_.is_number and exp_.is_negative and getattr(base, "free_symbols", set()):
                poles.add(base)
    except Exception:
        pass
    return poles


def _domain_mismatch(a_str, b_str, var_names):
    """If expr_a and expr_b have DIFFERENT poles, an equality that simplifies to zero
    is true only OFF that singular set — NOT an unconditional identity, and must not be
    sealed as a clean HOLDS. Returns a description of the differing poles, or None when
    the domains match. Re-reads the same normalised text unevaluated, so x/x is not auto-reduced
    to 1 before its pole can be seen. A read the power limits or the rule refuse raises, as a member of
    _PARSE_ERRORS, so verify_equality reads the claim as not checkable: a pole that could not be
    looked for is never no pole. Any other failed read is no mismatch, as it has always been."""
    try:
        ra = _parse(a_str, var_names, evaluate=False)
        rb = _parse(b_str, var_names, evaluate=False)
    except (PowerRefused, NoMeaningRefused):
        raise
    except Exception:
        return None
    pa, pb = _pole_bases(ra), _pole_bases(rb)
    if pa == pb:
        return None
    diff_ = pa.symmetric_difference(pb)
    return ", ".join(sorted(str(p) for p in diff_)) if diff_ else None


def _term_estimate(value) -> int:
    """At most how many terms expanding a value writes, read without expanding it, and one past the bound for anything
    that count is not true of. It is true only of a rational function of the free symbols, built here from what the count
    can see: atoms, sums, which add, products, which multiply, and integer powers, which count the terms of their
    multinomial, an inverse too, since expand multiplies out a denominator. A number may also take a rational power. Past
    those, expand reaches what no count sees: it splits a**(60 + t) into a**60*a**t and multiplies that out, and
    exp(60*log(a) + t) is the same power. The count stops one past the bound, so no nesting can make the estimate the cost."""
    over = _MAX_POLE_TERMS + 1
    if getattr(value, "is_Atom", False):
        return 1
    if isinstance(value, _sp.Pow) and (value.exp.is_Integer or (value.exp.is_Rational and not value.base.free_symbols)):
        terms = _term_estimate(value.base)
        return min(_math.comb(min(_ceiling(abs(value.exp)), over) + terms - 1, terms - 1), over)
    product = isinstance(value, _sp.Mul)
    if not product and not isinstance(value, _sp.Add):
        return over
    total = 1 if product else 0
    for part in value.args:
        terms = _term_estimate(part)
        total = min(total * terms if product else total + terms, over)
    return total


def _written_out(node) -> bool:
    """THE LIST, on the text's syntax tree: a name, an integer, a sign on one of those, and +, -, *, / and ** with an
    integer exponent. It is a list of what may stand, so anything else ends the proof. A call and a % have already run in
    the unevaluated read, so what sat under them was never read for a pole. A decimal reads as a float, where two zeros can
    become one. A sign stands on a name or an integer alone: sympy adds a negated sum's terms back up, so -(1/x - 1/x) is 0
    in the unevaluated read and its pole is gone with no call in the text."""
    while isinstance(node, _ast.BinOp) and type(node.op) in _ARITHMETIC:     # along a flat chain, never down it
        if not _written_out(node.right):
            return False
        node = node.left
    if isinstance(node, _ast.BinOp):
        exponent = node.right.operand if isinstance(node.right, _ast.UnaryOp) else node.right
        return (isinstance(node.op, _ast.Pow) and _written_out(node.left) and isinstance(exponent, _ast.Constant)
                and _written_out(node.right))
    if isinstance(node, _ast.UnaryOp):
        return (isinstance(node.op, (_ast.USub, _ast.UAdd)) and isinstance(node.operand, (_ast.Name, _ast.Constant))
                and _written_out(node.operand))
    return isinstance(node, _ast.Name) or (isinstance(node, _ast.Constant) and type(node.value) is int)


def _rational_value(value) -> bool:
    """The same list on the unevaluated value: a sum, a product, an integer power, a symbol or a rational, and nothing else.
    The syntax tree cannot say this alone, since pi, E and I are names there and only the value knows they are no symbols."""
    if isinstance(value, _sp.Pow):
        return value.exp.is_Integer and _rational_value(value.base)
    if isinstance(value, (_sp.Add, _sp.Mul)):
        return all(map(_rational_value, value.args))
    return value.is_Symbol or value.is_Rational


def _weight(value) -> int:
    """What a value of the list weighs, read without expanding: its degree at most, and about its coefficients' bits, which
    the factors of a term add to and a power multiplies. A term count cannot see either, and each is a cost of its own. Poly
    is dense, so twelve terms near degree 9000 in each of twelve symbols took 19.9 s to build, and eight binomials with
    coefficients of 500,000 bits did not multiply out in 25 s, in a ring or anywhere."""
    if isinstance(value, _sp.Pow):
        return _weight(value.base) * abs(_operator.index(value.exp))     # an integer power: _rational_value's list
    if isinstance(value, _sp.Mul):
        return sum(map(_weight, value.args))
    if isinstance(value, _sp.Add):
        return max(map(_weight, value.args))
    return 1 if value.is_Symbol else _operator.index(max(abs(value.p), value.q)).bit_length()


def _written_factors(base) -> list:
    """A pole base's factors as written: a product's arguments and the base of a positive integer power, nothing expanded.
    Each one's zeros are zeros of the base, and every zero of the base is a zero of one of them."""
    if isinstance(base, _sp.Mul):
        return [factor for arg in base.args for factor in _written_factors(arg)]
    if isinstance(base, _sp.Pow) and base.exp.is_Integer and base.exp > 0:
        return _written_factors(base.base)
    return [base]


def _unit_free(poly):
    """A polynomial's primitive part with its sign fixed, so two that differ by a nonzero constant are one. Which sign is
    any fixed choice, since it is only ever compared, so sympy's order of the symbols cannot move an answer."""
    part = poly.primitive()[1]
    return -part if part.LC() < 0 else part


def _product(polys, ring):
    """Polynomials multiplied out in sympy's sparse ring, whose cost is their terms. A Poly's own product is dense, so it walks
    every power of every symbol: a claim of 161 characters, inside every limit here, took 4.8 s that way and 0.06 s this way."""
    return _functools.reduce(_operator.mul, (ring.from_dict(poly.as_dict(native=True)) for poly in polys))


def _same_products(left, right, symbols) -> bool:
    """Whether two sets of polynomials, each with its units taken out, have the same zeros between them. What matches
    leaves, and what is left on both sides is multiplied out: a product has exactly the zeros of its factors."""
    left, right = left - right, right - left
    if not left or not right:
        return not left and not right
    if max(_math.prod(len(poly.terms()) for poly in side) for side in (left, right)) > _MAX_POLE_TERMS:
        return False
    ring = _sp.ring(symbols, _sp.QQ)[0]
    return _product(left, ring).monic() == _product(right, ring).monic()


def _same_zeros(a_str, b_str, var_names) -> bool:
    """Whether the two sides' denominators are proved to vanish together. Asked before a confirm, once _domain_mismatch has
    named a difference, so a claim with a non-zero difference reaches it on the stated-precision path alone. It can only
    lift: True reads as if no difference were named, and anything else, every failure included, keeps the guard's reading.
    So its worst case is what the guard did alone, and there is no third answer. Each side must be a rational function with
    rational coefficients, written out, read twice before anything is evaluated, because _pole_bases reads only what stands
    in that read: a term that cancels takes its pole with it, and the proof must see every denominator or none. Then the
    written factors of every pole base compare as polynomials over QQ, and what matches leaves. What is left on both sides
    is multiplied out, since a product has exactly the zeros of its factors, so equal products prove the zeros equal. That
    is a check and not a search, so nothing here factors: no limit read beforehand bounds what factoring costs."""
    try:
        if not all(_written_out(_ast.parse(_normalise_expression(text, True), mode="eval").body) for text in (a_str, b_str)):
            return False
        sides = [_parse(text, var_names, evaluate=False) for text in (a_str, b_str)]
        if not all(map(_rational_value, sides)):
            return False
        left, right = ({factor for base in _pole_bases(side) for factor in _written_factors(base)} for side in sides)
        factors = left | right
        numbers = {factor for factor in factors if factor.is_number}
        if not all(number.is_Rational and number != 0 for number in numbers):
            return False
        symbols = sorted(sides[0].free_symbols | sides[1].free_symbols, key=str)
        if (len(symbols) > _MAX_POLE_SYMBOLS or sum(map(_term_estimate, factors)) > _MAX_POLE_TERMS
                or max(map(_weight, factors)) > _MAX_POLE_WEIGHT):
            return False
        polys = {factor: _sp.Poly(factor, *symbols, domain="QQ") for factor in factors - numbers}
        if any(poly.is_zero for poly in polys.values()):
            return False        # a denominator that is zero everywhere has no zeros to compare
        left, right = ({_unit_free(poly) for factor, poly in polys.items() if factor in side} for side in (left, right))
        return _same_products(left, right, symbols)
    except Exception:
        return False


# What the proof of equal zeros reads past the written-out list: see _same_singular_set. A function on the first list is
# defined at every value of its argument and has every derivative there. One on the second is defined at every value and
# has no derivative at some. A call on the third runs in the unevaluated read, so what it was handed is read again.
_ENTIRE = frozenset({"sin", "cos", "exp", "sinh", "cosh"})
_TOTAL = frozenset({"sqrt", "Abs"})
_CALCULUS = frozenset({"diff", "integrate"})
_NAMED_NUMBERS = frozenset({"pi", "E"})
_MAX_POLE_CALLS = 8         # the diff and integrate calls of one side, each of which is read once more here


def _calculus_parts(node):
    """What a diff or an integrate on the list was handed, as (the expressions it reads, the name a definite integral
    binds), or None for a form off the list. On it: diff(f, x), diff(f, x, 2), diff(f, x, y), integrate(f, x) and
    integrate(f, (x, low, high))."""
    args = node.args
    if len(args) < 2 or not isinstance(args[1], (_ast.Name, _ast.Tuple)):
        return None
    if node.func.id == "diff":
        orders = all(isinstance(arg, _ast.Name) or (isinstance(arg, _ast.Constant) and type(arg.value) is int
                                                     and arg.value > 0) for arg in args[2:])
        return ([args[0]], None) if isinstance(args[1], _ast.Name) and orders else None
    if len(args) != 2:
        return None
    if isinstance(args[1], _ast.Name):
        return [args[0]], None
    limits = args[1].elts
    if len(limits) != 3 or not isinstance(limits[0], _ast.Name):
        return None
    return [args[0], limits[1], limits[2]], limits[0].id


def _listed_with_calls(node, names) -> bool:
    """THE LIST of _written_out with three kinds of call added, on the text's syntax tree. A sign may stand on a call as
    well: a call is one value there, and sympy has no sum to add back up. What may stand inside a diff or an integrate
    is narrower, and is read on the value: see _denominators."""
    while isinstance(node, _ast.BinOp) and type(node.op) in _ARITHMETIC:     # along a flat chain, never down it
        if not _listed_with_calls(node.right, names):
            return False
        node = node.left
    if isinstance(node, _ast.Call):
        if not isinstance(node.func, _ast.Name) or node.keywords:
            return False
        if node.func.id in _ENTIRE | _TOTAL:
            return len(node.args) == 1 and _listed_with_calls(node.args[0], names)
        parts = _calculus_parts(node) if node.func.id in _CALCULUS else None
        return parts is not None and all(_listed_with_calls(part, names) for part in parts[0])
    if isinstance(node, _ast.BinOp):
        exponent = node.right.operand if isinstance(node.right, _ast.UnaryOp) else node.right
        return (isinstance(node.op, _ast.Pow) and _listed_with_calls(node.left, names)
                and isinstance(exponent, _ast.Constant) and _written_out(node.right))
    if isinstance(node, _ast.UnaryOp):
        return (isinstance(node.op, (_ast.USub, _ast.UAdd))
                and isinstance(node.operand, (_ast.Name, _ast.Constant, _ast.Call))
                and _listed_with_calls(node.operand, names))
    if isinstance(node, _ast.Name):
        return node.id in names or node.id in _NAMED_NUMBERS or node.id not in (*_CONSTANT_NAMES, "inf")
    return isinstance(node, _ast.Constant) and type(node.value) is int


def _value_listed(value, smooth: bool) -> bool:
    """The same list on a value, which alone can say what a diff or an integrate handed back: a logarithm, a Piecewise
    or an integral left standing is off it. `smooth` is the list for what such a call reads and hands back, where only
    what has every derivative may stand: a root and an absolute value have none at zero, so a derivative of one is
    undefined where no denominator says so."""
    if isinstance(value, _sp.Pow):
        return bool(value.exp.is_Integer or (not smooth and value.exp == _sp.S.Half)) and _value_listed(value.base, smooth)
    if isinstance(value, (_sp.Add, _sp.Mul)):
        return all(_value_listed(arg, smooth) for arg in value.args)
    if isinstance(value, (_sp.sin, _sp.cos, _sp.exp, _sp.sinh, _sp.cosh)) or (not smooth and isinstance(value, _sp.Abs)):
        return _value_listed(value.args[0], smooth)
    return bool(value.is_Symbol or value.is_Rational or value is _sp.pi or value is _sp.E)


def _denominator_factors(value) -> set:
    """The written factors of every base under a negative power, a number's too. _pole_bases passes by a base that holds
    no symbol, and sin(1)**2 + cos(1)**2 - 1 is such a base and is zero."""
    return {factor for power in value.atoms(_sp.Pow) for base, exponent in (power.as_base_exp(),)
            if exponent.is_number and exponent.is_negative for factor in _written_factors(base)}


def _denominators(text, var_names):
    """One side's denominators, every one written anywhere in it, or None where the side is off the list. They are read
    in the unevaluated read of the whole side, where an _ENTIRE or a _TOTAL call keeps its argument as written, and once
    more in each thing a diff or an integrate was handed, read on its own: such a call runs, and what cancels inside it
    takes its pole out of the whole read. Returned as (the written factors, the names definite integrals bind, the
    symbols, and for each diff or integrate the factors it handed back beside the factors it was handed)."""
    source = _normalise_expression(text, True)
    tree = _ast.parse(source, mode="eval").body
    names = {name: Symbol(name) for name in (var_names or [])}
    if not _listed_with_calls(tree, names):
        return None
    value = _parse(text, var_names, evaluate=False)
    if not _value_listed(value, False):
        return None
    calls = [node for node in _ast.walk(tree) if isinstance(node, _ast.Call) and node.func.id in _CALCULUS]
    if len(calls) > _MAX_POLE_CALLS:
        return None
    factors, symbols, bound, handed = _denominator_factors(value), set(value.free_symbols), set(), []
    for call in calls:
        parts, binds = _calculus_parts(call)
        back, given = _Reader(source, names, False, False, 0).read(call), set()
        for part in parts:
            read = _Reader(source, names, False, False, 0).read(part)
            if not _value_listed(read, True):
                return None
            given |= _denominator_factors(read)
            symbols |= read.free_symbols
        if not _value_listed(back, True):
            return None
        handed.append((_denominator_factors(back), given))
        factors |= given
        bound |= {binds} if binds else set()
    return factors, bound, symbols, handed


def _same_singular_set(a_str, b_str, var_names) -> bool:
    """_same_zeros for two sides that hold a call. Asked only once _same_zeros has declined, and like it can only lift:
    True reads as if no difference were named, and anything else, every failure included, keeps the guard's reading.
    A side on this list is undefined exactly where one of its written denominators is zero. An _ENTIRE or a _TOTAL call
    is defined wherever its argument is. A diff or an integrate of what has every derivative is defined wherever what
    it reads is, and a definite integral whose denominators are free of the name it binds has nothing to cross. So
    every denominator must be seen (_denominators); each must be a polynomial over QQ, and a number among them a
    rational; none may hold a name its own side binds; and a diff or an integrate may hand back no denominator it was
    not handed, since sympy writing integrate(sin(a*x), (x, 0, 1)) over a would be a pole of the answer and none of
    the integral. Then the written factors compare as _same_zeros compares them, under the same limits."""
    try:
        sides = [_denominators(text, var_names) for text in (a_str, b_str)]
        if None in sides:
            return False
        every = set().union(*(factors.union(*(back for back, _ in handed)) for factors, _, _, handed in sides))
        if not all(map(_rational_value, every)):
            return False
        numbers = {factor for factor in every if factor.is_number}
        if not all(number.is_Rational and number != 0 for number in numbers):
            return False
        symbols = sorted(set().union(*(side[2] for side in sides)), key=str)
        if (len(symbols) > _MAX_POLE_SYMBOLS or sum(map(_term_estimate, every)) > _MAX_POLE_TERMS
                or max(map(_weight, every)) > _MAX_POLE_WEIGHT):
            return False
        polys = {factor: _sp.Poly(factor, *symbols, domain="QQ") for factor in every - numbers}
        if any(poly.is_zero for poly in polys.values()):
            return False        # a denominator that is zero everywhere has no zeros to compare
        polys = {factor: _unit_free(poly) for factor, poly in polys.items()}
        for factors, bound, _, handed in sides:
            if any(symbol.name in bound for factor in factors for symbol in factor.free_symbols):
                return False
            for back, given in handed:
                if not {polys[factor] for factor in back - numbers} <= {polys[factor] for factor in given - numbers}:
                    return False
        left, right = ({polys[factor] for factor in side[0] - numbers} for side in sides)
        return _same_products(left, right, symbols)
    except Exception:
        return False


def _holds_a_call(*texts) -> bool:
    try:
        return any(isinstance(node, _ast.Call) for text in texts
                   for node in _ast.walk(_ast.parse(_normalise_expression(text, True), mode="eval")))
    except Exception:
        return False


_REFUSAL = "cannot parse "


def _refused(name: str, reason, what: str = "expression") -> VerifierResult:
    """A mode's reading of a text it could not read. run() tells this from any other NOT_APPLICABLE."""
    return na(name, f"{_REFUSAL}{what}: {reason}")


_REMOVABLE = "a removable singularity makes this NOT an unconditional identity (e.g. x/x is undefined at x=0)"
_NOT_PROVED = ("the denominators differ as written between the two sides and are not proved to vanish at the same "
               "places, so this is NOT confirmed as an unconditional identity")


def _pole_answer(a, b, dm, var_names, consequence: str = _REMOVABLE):
    """What the poles answer before a confirm, or None when they raise nothing. Every confirm in verify_equality reads this
    first, however the two sides came to agree: a side that cancelled to a number still has the pole it was written with,
    so arithmetic and a stated window can no more lift a removable singularity than simplify can. Only the proof lifts:
    _same_zeros for two sides written out, and where it declines and a side holds a call, _same_singular_set. Where a
    side holds a call and neither lifts, nothing has shown a singularity to be removable, and the sentence says that."""
    if dm and not _same_zeros(a, b, var_names):
        called = _holds_a_call(a, b)
        if called and _same_singular_set(a, b, var_names):
            return None
        if called and consequence is _REMOVABLE:
            consequence = _NOT_PROVED
        return mismatch("mathematics.equality",
                        f"{a} == {b} holds only off the singular set (denominator vanishes at: {dm}); {consequence}")
    return None


def _worked_equality(a, b, ea, eb, lifted=None):
    """Human-readable detail SHOWING the work behind a confirmed equality (the canonical
    form both sides reduce to). Every form is computed by sympy, never fabricated. A value that
    is no rational function of its free symbols, or is past the term bound, is not worked, and the
    plain detail stands. Nor is a claim the proof lifted: the guard used to answer before this
    ran, and simplify on one side has no bound a term count can give: ten fractions in ten
    symbols estimate 22 terms, and it did not finish in 30 s."""
    if lifted or max(_term_estimate(ea), _term_estimate(eb)) > _MAX_POLE_TERMS:
        return f"{a} = {b}; the difference simplifies to 0"
    try:
        ca, cb = expand(ea), expand(eb)
        if ca == cb:
            return f"{a} = {b}; both sides reduce to {ca}"
    except Exception:
        pass
    try:
        sa = simplify(ea)
        return (f"{a} = {b}; the two sides are equal -- each reduces to {sa}, "
                f"so their difference simplifies to 0")
    except Exception:
        return f"{a} = {b}; the difference simplifies to 0"


# THE EXPRESSION RIDES THE BIND (2026-12-04). A step of a derivation binds an input to another step's confirmed
# output, and an equality, a derivative and an antiderivative handed none: a chain had to type the confirmed expression
# again in the next step, and nothing held the two texts to be one. Now each hands on what it read, under the field it
# read it by, and only once it is confirmed. It is the text as given, never an expression printed back from a value: a
# printed float is cut to 15 digits, and the next step would refute a claim on our own rounding. The step that takes
# the text reads each name in it by its own variables. An equality held only to a stated precision hands on the
# numbers it compared, as it always did, and no expression: its two sides were never shown to be one.
def _sides(a, b) -> Dict[str, Any]:
    return {"expr_a": a, "expr_b": b}


@_one_claim
def verify_equality(spec: Dict[str, Any]) -> VerifierResult:
    _ensure_sympy()
    a = spec.get("expr_a")
    b = spec.get("expr_b")
    var_names = spec.get("variables", [])
    if a is None or b is None:
        return na("mathematics.equality")
    try:
        ea = _parse(a, var_names)
        eb = _parse(b, var_names)
        diff_ = simplify(ea - eb)
        _dm = _domain_mismatch(a, b, var_names)
        # TWO NUMBERS THE DOUBLES CALL EQUAL (2026-12-04). With a decimal on either side the difference above is
        # taken in doubles, and "10000000000000000 + 1.5 - 10000000000000000 = 2" came to zero, as did
        # "0.1 + 0.2 = 0.30000000000000004". So where both sides are plain numbers and a double took part, the
        # exact forms are asked before the claim is confirmed (_differ_exactly). It refutes only what they show to
        # be false; every other answer is the one given before.
        doubles = (not getattr(ea, "free_symbols", set()) and not getattr(eb, "free_symbols", set())
                   and _has_float(ea, eb))
        if doubles and (diff_ == 0 or expand(ea - eb) == 0):
            refuted = _differ_exactly(a, b, var_names, spec.get("claimed_literal"), spec.get("hedged"))
            if refuted is not None:
                return refuted
        if diff_ == 0:
            return (_pole_answer(a, b, _dm, var_names)
                    or confirm("mathematics.equality", _worked_equality(a, b, ea, eb, _dm), _sides(a, b)))
        if expand(ea - eb) == 0:
            return (_pole_answer(a, b, _dm, var_names, "not an unconditional identity")
                    or confirm("mathematics.equality", _worked_equality(a, b, ea, eb, _dm), _sides(a, b)))
        # EXACT DECIMALS (2026-10-08, the failure report C3): "0.1 + 0.2 = 0.3" is TRUE, and IEEE-754 left
        # 5.55e-17 behind, which read as a mismatch. When both sides are plain numbers, re-read every decimal
        # as the exact rational it writes (0.1 = 1/10) and compare exactly — the same arithmetic that already
        # made 1/3 + 1/3 + 1/3 = 1 hold. Then, and only then, the claim's own precision: a claimed literal
        # stated to two or more figures earns half a unit in its last place (stated_tolerance_abs); a
        # one-figure literal earns nothing, and a structured call with no literal stays exact. Only a literal that
        # is the number on the claimed side earns that: any other can only narrow, and exact is already the narrowest.
        if not getattr(ea, "free_symbols", set()) and not getattr(eb, "free_symbols", set()):
            try:
                ra, rb = _parse(a, var_names, rational=True), _parse(b, var_names, rational=True)
                if simplify(ra - rb) == 0:
                    return (_pole_answer(a, b, _dm, var_names)
                            or confirm("mathematics.equality",
                                       f"{a} = {b}; by exact rational arithmetic both sides reduce to {ra}",
                                       {"exact_rational": str(ra), **_sides(a, b)}))
            except NoMeaningRefused:
                raise       # undefined by exact arithmetic: the float read's window must not certify it
            except _PARSE_ERRORS:
                pass
            lit = spec.get("claimed_literal")
            hedged = _exact_bool(spec.get("hedged"), "hedged", default=False)
            tol = stated_window(lit, hedged) if lit not in (None, "") else None
            foreign: Dict[str, Any] = {}
            if tol is not None:
                try:
                    fa, fb = float(ea.evalf()), float(eb.evalf())
                except Exception:
                    fa = fb = None
                if fb is not None and not literal_is_claim(lit, fb):
                    foreign = {"stated_literal": str(lit), "literal_not_the_claim": True}
                elif fa is not None and _math.isfinite(fa) and _math.isfinite(fb):
                    sig = (stated_precision(lit) or (0, 0.0))[0]
                    # the stated-precision band: b must lie within ±tol of a's value
                    # Where the doubles would refute it, the exact forms are asked first (_within_exactly): right
                    # to its figures, the band is widened to admit it; wrong, it is refuted as before. Only where
                    # they cannot be asked is it held by the doubles' own rounding (base.held_to_rounding).
                    wide, held = tol, {}
                    if not fa - tol <= fb <= fa + tol:
                        settled = _within_exactly(str(a), var_names, lit, hedged)
                        if settled:
                            wide, held = max(tol, abs(fa - fb)), {"settled_exactly": True}
                        elif settled is None:
                            wide, held = held_to_rounding(tol, {}, fa, fb)
                    bd = band("mathematics.equality", fa, fb, wide, "value",
                              {"actual": fa, "claimed": fb, "stated_sigfigs": sig, "stated_tolerance_abs": tol, **held},
                              fmt="{:.10g}")
                    if bd.status == "ERROR":
                        return bd
                    if bd.passed:
                        # Inside the doubles' own band (nothing held it there): the exact forms are asked before
                        # it is confirmed, as above. A product a hair past the edge of its window was confirmed
                        # in 235 of 300 cases.
                        refuted = None if held else _differ_exactly(a, b, var_names, lit, hedged)
                        if refuted is not None:
                            return refuted
                        value = (_exact_text(str(a), var_names) if held.get("settled_exactly") else None) or f"{fa:.10g}"
                        return (_pole_answer(a, b, _dm, var_names)
                                or confirm("mathematics.equality",
                                           f"{a} = {value} agrees with {b} at the stated precision of {sig} significant "
                                           f"figure(s) (half a unit in the last place = ±{tol:g})"
                                           + ("; the doubles could not tell at the window's edge, so it was settled on "
                                              "the exact forms, at 60 digits" if held.get("settled_exactly") else
                                              f"; held by ±{held['rounding_allowance']:.3g} allowed for the engine's "
                                              f"own rounding, and not checked more closely" if held else ""), bd.data))
            if foreign:
                return mismatch("mathematics.equality", f"{a} - ({b}) simplifies to {diff_}", foreign)
        return mismatch("mathematics.equality", f"{a} - ({b}) simplifies to {diff_}")
    except _PARSE_ERRORS as e:
        return _refused("mathematics.equality", e)
    except Exception as e:
        return error("mathematics.equality", f"computation failure: {e}")


def verify_derivative(spec: Dict[str, Any]) -> VerifierResult:
    _ensure_sympy()
    f = spec.get("function")
    var = spec.get("variable", "x")
    claimed = spec.get("claimed_derivative")
    if f is None or claimed is None:
        return na("mathematics.derivative")
    try:
        x = Symbol(var)
        ef = _parse(f, [var])
        ec = _parse(claimed, [var])
        actual = diff(ef, x)
        if simplify(actual - ec) == 0:
            return confirm("mathematics.derivative", f"d/d{var} of {f} = {actual}, matches {claimed}",
                           {"function": f, "claimed_derivative": claimed})
        return mismatch("mathematics.derivative",
                        f"d/d{var} of {f} = {actual}, but claimed {claimed}",
                        {"computed": str(actual), "claimed": str(ec)})
    except _PARSE_ERRORS as e:
        return _refused("mathematics.derivative", e)
    except Exception as e:
        return error("mathematics.derivative", f"computation failure: {e}")


def verify_integral(spec: Dict[str, Any]) -> VerifierResult:
    _ensure_sympy()
    f = spec.get("integrand")
    var = spec.get("variable", "x")
    claimed = spec.get("claimed_antiderivative")
    if f is None or claimed is None:
        return na("mathematics.integral")
    try:
        x = Symbol(var)
        ef = _parse(f, [var])
        ec = _parse(claimed, [var])
        derivative = diff(ec, x)
        if simplify(derivative - ef) == 0:
            return confirm("mathematics.integral", f"d/d{var} of claimed antiderivative {claimed} = {ef}",
                           {"integrand": f, "claimed_antiderivative": claimed})
        return mismatch("mathematics.integral",
                        f"d/d{var} of {claimed} = {derivative}, expected {ef}",
                        {"derivative_of_claim": str(derivative), "integrand": str(ef)})
    except _PARSE_ERRORS as e:
        return _refused("mathematics.integral", e)
    except Exception as e:
        return error("mathematics.integral", f"computation failure: {e}")


def _equals(reading, claimed) -> bool:
    """Whether a reading is the claimed value, by equality before any subtraction, since oo less oo is nan."""
    return reading == claimed or simplify(reading - claimed) == 0


def verify_limit(spec: Dict[str, Any]) -> VerifierResult:
    """UNREAD SIDE: prose can state a side in words no list reaches, and a side nobody read matters only where the sides
    disagree. direction 'unstated' reads as both sides, and there a claim equal to one side reads not checkable, naming direction
    as what would bind it, while a claim equal to neither reads BROKEN, since no side can save it. Past DECIDED an infinite side
    takes DECIDED's reason instead, since a stated side could not confirm it. '+-' and an absent direction read BROKEN for every
    claimed value."""
    _ensure_sympy()
    f = spec.get("function")
    var = spec.get("variable", "x")
    point = spec.get("point")
    claimed = spec.get("claimed_limit")
    direction = spec.get("direction", "+-")
    if f is None or point is None or claimed is None:
        return na("mathematics.limit")
    if direction not in _DIRECTIONS:
        return _refused("mathematics.limit", f"{_brief(direction)} names no side: state '+', '-' or '+-'", "direction")
    try:
        x = Symbol(var)
        ef = _parse(f, [var], rational=True, binders=1)     # exactly, as equality reads a decimal: a float's rounding moves
        ep = _parse(str(point), [var], rational=True, binders=1)    # a jump or a pole off the point
        ec = _parse(str(claimed), [var], rational=True, binders=1)
        reads = "+-" if direction == _UNSTATED else direction
        actual, sides = _limit_answer(ef, x, ep, reads)
        written = f"lim_{{{var}->{point}{'' if reads == '+-' else reads}}} {f}"
        if actual is None:
            one_side = [side for side in sides.values() if _equals(side, ec)] if direction == _UNSTATED else []
            if one_side and _never_confirms(one_side[0], ef, x, ep):
                raise UnboundRefused(f"sympy reads {_brief(f)} as {_brief(one_side[0])} on one side, so a claim equal to it is not "
                                     f"read. {_WHERE_INFINITY_CONFIRMS}")
            if one_side:
                raise UnboundRefused(f"{written} has no one value, left {sides['-']} and right {sides['+']}, and {_brief(claimed)} "
                                     f"is one side, which nothing here read. State a direction")
            return mismatch("mathematics.limit", f"{written} has no one value: left {sides['-']}, right {sides['+']}, "
                                                 f"claimed {claimed}",
                            {"left": str(sides["-"]), "right": str(sides["+"]), "claimed": str(ec)})
        if isinstance(actual, _sp.AccumBounds):
            if (ec < actual.min) is _sp.true or (ec > actual.max) is _sp.true:
                return mismatch("mathematics.limit", f"{written} lies in {actual}, claimed {claimed}",
                                {"computed": str(actual), "claimed": str(ec)})
            raise UnboundRefused(f"sympy reads {_brief(f)} only as enclosed by {actual}, and {_brief(claimed)} is not outside "
                                 f"it, so a value inside proves nothing. State a function sympy can reduce")
        if _equals(actual, ec):
            if _never_confirms(actual, ef, x, ep):
                raise UnboundRefused(f"sympy reads {_brief(f)} as {_brief(actual)}, so a claim equal to it is not read. "
                                     f"{_WHERE_INFINITY_CONFIRMS}")
            return confirm("mathematics.limit", f"{written} = {actual}, matches {claimed}")
        return mismatch("mathematics.limit", f"{written} = {actual}, claimed {claimed}",
                        {"computed": str(actual), "claimed": str(ec)})
    except _PARSE_ERRORS as e:
        return _refused("mathematics.limit", e)
    except Exception as e:
        return error("mathematics.limit", f"computation failure: {e}")


def verify_solve(spec: Dict[str, Any]) -> VerifierResult:
    _ensure_sympy()
    eq = spec.get("equation")
    var = spec.get("variable", "x")
    claimed = spec.get("claimed_solutions")
    if eq is None or claimed is None:
        return na("mathematics.solve")
    try:
        x = Symbol(var)
        if "=" in eq and "==" not in eq:
            lhs, rhs = eq.split("=", 1)
            eq_expr = _parse(lhs, [var], binders=1) - _parse(rhs, [var], binders=1)
        else:
            eq_expr = _parse(eq, [var], binders=1)
        actual = sorted(solve(eq_expr, x), key=lambda s: str(s))
        claimed_set = sorted([_parse(str(c), [var], binders=1) for c in claimed], key=lambda s: str(s))
        if len(actual) != len(claimed_set):
            return mismatch("mathematics.solve",
                            f"solutions count mismatch: actual {actual} vs claimed {claimed_set}")
        for a, c in zip(actual, claimed_set):
            if simplify(a - c) != 0:
                return mismatch("mathematics.solve", f"solution {a} != claimed {c}",
                                {"computed": [str(s) for s in actual],
                                 "claimed": [str(s) for s in claimed_set]})
        return confirm("mathematics.solve", f"solutions {[str(s) for s in actual]} match claim")
    except _PARSE_ERRORS as e:
        return _refused("mathematics.solve", e)
    except Exception as e:
        return error("mathematics.solve", f"computation failure: {e}")


def verify_inequality(spec):
    """Verify a claimed inequality by SYMBOLIC DECISION only.

    Sampling is used solely to DISPROVE — a violation at any point makes a universal claim
    false (sound). It is NEVER used to confirm, because finite sampling can miss a violation
    between points: (x-3)**2 > 0 is false only at x=3; sin(x) <= 0.9999 only near x=pi/2.
    A truth we cannot decide symbolically is returned INCONCLUSIVE (a safe false-negative),
    never sealed as HOLDS — the 0-false-positive guarantee comes before coverage."""
    _ensure_sympy()
    import sympy as sp
    lhs, rhs = spec.get("lhs"), spec.get("rhs")
    op = spec.get("op", "<=")
    var = spec.get("variable", "x")
    if lhs is None or rhs is None:
        return na("mathematics.inequality")
    if op not in ("<", "<=", ">", ">="):
        return error("mathematics.inequality", f"bad op {op!r}")
    try:
        # SAME guards as equality (rejects '#'-truncation, giant exponents, oversized ASTs)
        L, R = _parse(lhs, [var]), _parse(rhs, [var])
    except (UnboundRefused, BoundRefused) as e:
        return _refused("mathematics.inequality", e)
    except _PARSE_ERRORS as e:
        return error("mathematics.inequality", f"parse error: {e}")
    x = sp.Symbol(var, real=True)
    L, R = L.subs(sp.Symbol(var), x), R.subs(sp.Symbol(var), x)
    diff_ = sp.simplify(L - R)
    rel = {"<=": diff_ <= 0, ">=": diff_ >= 0, "<": diff_ < 0, ">": diff_ > 0}[op]

    # 1) direct symbolic decision — settles every constant comparison and many universals
    try:
        truth = sp.simplify(rel)
        if (truth is sp.true or truth is sp.false) and not diff_.free_symbols and _has_float(L, R):
            # TWO NUMBERS COMPARED IN DOUBLES (2026-12-04). 0.1 + 0.2 is 0.3, and in doubles it is
            # 0.30000000000000004, so "0.1 + 0.2 > 0.3" held and "0.1 + 0.2 <= 0.3" was refuted (measured: 651 of
            # 3,000 false comparisons of a decimal sum confirmed, and 651 of 3,000 true ones refuted). Where a
            # double took part the exact forms are asked, and where they can tell, they decide.
            exact = _decided_exactly(lhs, op, rhs, var)
            if exact is not None and exact != (truth is sp.true):
                said = "holds" if exact else "is false"
                return (confirm if exact else mismatch)(
                    "mathematics.inequality", f"{lhs} {op} {rhs} {said}, settled on the exact forms at 60 digits; "
                                              f"the doubles round the two sides and say otherwise")
        if truth is sp.true:
            return confirm("mathematics.inequality", f"{lhs} {op} {rhs} holds (symbolic)")
        if truth is sp.false:
            return mismatch("mathematics.inequality", f"{lhs} {op} {rhs} is false (symbolic)")
    except Exception:
        pass

    # 2) solution-set decision for a univariate claim over the stated domain
    dom_name = spec.get("domain", "Reals")
    dom = {"Positive": sp.Interval.open(0, sp.oo),
           "Nonneg": sp.Interval(0, sp.oo)}.get(dom_name, sp.S.Reals)
    if diff_.free_symbols <= {x}:
        try:
            sol = sp.solve_univariate_inequality(rel, x, relational=False, domain=dom)
            if dom.is_subset(sol):
                return confirm("mathematics.inequality",
                               f"{lhs} {op} {rhs} holds on {dom_name} (solved)")
            return mismatch("mathematics.inequality",
                            f"{lhs} {op} {rhs} does not hold on all of {dom_name} (solved)")
        except Exception:
            pass

    # 3) counterexample search — SOUND for disproof only (a violation => genuinely false)
    for s in (-1000, -10, -1, -0.5, 0, 0.5, 1, 10, 1000):
        try:
            if dom is not sp.S.Reals and s not in dom:
                continue
            d = float(diff_.subs(x, s))
        except Exception:
            continue
        if ((op == "<=" and d > 1e-9) or (op == "<" and d >= 0)
                or (op == ">=" and d < -1e-9) or (op == ">" and d <= 0)):
            return mismatch("mathematics.inequality", f"{lhs} {op} {rhs} fails at {var}={s}")

    # 4) genuinely inconclusive — NEVER confirm from finite sampling
    return na("mathematics.inequality",
              f"{lhs} {op} {rhs}: symbolic decision inconclusive — not sealed")


def verify_set_algebra(spec: Dict[str, Any]) -> VerifierResult:
    """Set-algebra identity — the Boole/Stone bridge (the algebra of sets IS a Boolean algebra).

    Under the correspondence union -> |, intersection -> &, complement -> ~, an identity between
    set expressions holds for ALL sets exactly when the matching propositional formula is a
    tautology (Stone's representation theorem: every Boolean algebra embeds in a field of sets).
    De Morgan, distributivity and absorption for sets are decided here by exact truth-table
    enumeration over element membership (pure standard library) — the third form of one Boolean
    algebra (logic / circuits / sets), and runnable on the sovereign stdlib-only box.

    Spec:
      variables: set names, e.g. ["A", "B", "C"] (membership of an arbitrary element)
      set_a, set_b: set expressions (& intersection, | union, ~ complement, ^ symmetric difference)
      claimed_equal: bool — are the two sets equal for every choice of A, B, C?
    """
    name = "mathematics.set_algebra"
    a = spec.get("set_a")
    b = spec.get("set_b")
    claimed = spec.get("claimed_equal")
    if a is None or b is None or claimed is None:
        return na(name)
    var_names = spec.get("variables") or []
    from ._boolean import boolean_equivalent, BooleanParseError
    try:
        # sets equal for all elements iff no membership pattern separates them
        equal = boolean_equivalent(a, b, var_names)
    except BooleanParseError as e:
        return _refused(name, e, "set expression")
    except Exception as e:  # noqa: BLE001
        return error(name, f"computation failure: {e}")
    claimed_b = _exact_bool(claimed, "claimed_equal")
    if equal == claimed_b:
        return confirm(name, f"sets {a!r} and {b!r} equal-for-all={equal}, matches claim",
                       {"set_a": a, "set_b": b, "actual": equal, "claimed": claimed_b})
    return mismatch(name, f"sets {a!r} and {b!r} equal-for-all={equal}, claimed {claimed_b}",
                    {"set_a": a, "set_b": b, "actual": equal, "claimed": claimed_b})


# <<lhs=rhs>> calculator annotations and the final '#### N', for grading GSM8K-style worked solutions.
_CALC_ANNOTATION = _re.compile(r"<<\s*(.+?)\s*=\s*(.+?)\s*>>")
_FINAL_ANSWER = _re.compile(r"####\s*([\-\d.,/]+)")

# Inline arithmetic written in prose, e.g. the final step GSM8K leaves un-bracketed:
# "99 + 5 = $104", "12/20 x 100% = 60%". The LHS must carry >=1 operator so a plain "x = 5"
# variable definition is not mistaken for a computation. Currency, percent, thousands commas and
# an 'x'/'×' multiplication sign are normalized away before parsing.
# The left side is read whole (2026-12-05): numbers and bracketed groups joined by + - * / ^ and the 'x'/'×'
# sign, with a minus sign written onto a term. Until then it was numbers joined by + - * / x and nothing else,
# found wherever such a run ended at an "=", so a line that opened with a power or a group was graded by its
# tail: "2^3 + 5 = 13" was read as "3 + 5 = 13" and called false, and "2^3 + 5 = 8" as "3 + 5 = 8" and confirmed.
_INLINE_NUMBER = _re.compile(r"\$?\d[\d.,]*")
# blanks, never a line break: a left side is read on one line (2026-12-05). Read across a line break,
# "Total 12" and then "- 12 - 4 = 8" were one expression that nothing could parse, and the second line was lost.
_INLINE_SPACE = _re.compile(r"[^\S\n]*")
_INLINE_GAP = _re.compile(r"\s*")
# the signs that open an item of a list where a blank follows them, and a term after such a sign
_INLINE_BULLETS = "-*+–·"
_INLINE_TERM = _re.compile(r"[^\S\n]*-?\$?[\d(]")
_INLINE_STARS = _re.compile(r"\*+")
_INLINE_LINE = _re.compile(r"[^\n]+")
# where a left side may start: at a number or an opening bracket written onto nothing before it, or at a minus
# sign written onto a term, with nothing before it that it could be taken from
_INLINE_START = _re.compile(r"(?<![\w.)])(?:\$?\d|\()|(?<![\w.)\]}%!|$+\-*/^×÷−–·⋅])-(?=\$?[\d(])")
_INLINE_RESULT = _re.compile(r"\s*=\s*(\$?(\d[\d.,]*))")
# "A = B op C = D" on one line: B is the result of one equation and opens the left side of the next. Not where
# the line ends after the operator, and not where B ends in a point: there a sentence ended.
_INLINE_CHAINED = _re.compile(r"(?<=\d)[ \t]*(?:\*\*|[-+*/^x×])[ \t]*-?\$?[\d(]")
# what, standing before a left side on its line, may join it to something further left: the operators, the
# multiplication, division and minus signs, a multiplication dot, an en dash
_INLINE_JOINS = "+-*/^×÷−–·⋅"
# what an operator can take as the end of its left operand, besides a letter, a digit and another operator
_INLINE_OPERAND_END = ")]}|%!"
# A word that, standing just before a left side on its line, joins it to something further left (2026-12-05).
# This reader reads none of them, and graded by its tail "3 times 4 + 5 = 17" was "4 + 5 = 17" and called false,
# and "3 times 4 + 5 = 9" was confirmed. "of", "over" and "by" join where a number, a closing bracket or a percent
# sign stands before them, and "of" after a fraction, a multiple, a root or a power too: "a total of 4 + 5 = 9"
# is prose. "and" joins after a number that a word stands before ("the product of 3 and 4 + 5 = 17"), never
# after a result: "6 / 3 = 2 and 8 - 3 = 5" is two equations, and so is "<<2^3=8>>8 and 2^3 + 5 = 13". The
# list is closed. A word that is not on it is read as prose, as every word was.
_INLINE_WORD_JOINS = _re.compile(
    r"(?:\b(?:times|plus|minus|twice|thrice|double|triple|than|mod|modulo)"
    r"|\b(?:divided|multiplied)[^\S\n]+by"
    r"|[\d)%][^\S\n]*(?:of|over|by)"
    r"|[A-Za-z][^\S\n]*\$?\d[\d.,]*[^\S\n]+and"
    r"|\b(?:half|thirds?|quarters?|fourths?|fifths?|sixths?|sevenths?|eighths?|ninths?|tenths?|percent|twice|double"
    r"|triple|root|square|cube|power)[^\S\n]+of)$", _re.I)
# The same after a result, where a term follows the word, or a power said in a word: "4 + 5 = 9 times 2". With
# no term after it "9 times" counts something and is the result.
_CARRIED_WORD = _re.compile(
    r"[^\S\n]+(?:(?:times|plus|minus|over|mod|modulo|(?:divided|multiplied)[^\S\n]+by)[^\S\n]+-?\$?[\d(]"
    r"|(?:squared|cubed)\b)", _re.I)
# the number written just after an annotation, and what reads as one number
_ECHO_RESULT = _re.compile(r"[-−]?\$?\d[\d.,]*(?:/\d+)?")
_PLAIN_NUMBER = _re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:/\d+)?")
_INLINE_X = _re.compile(r"(?<=[\d)])\s*[x×]\s*(?=[\d(-])")
_THOUSANDS = _re.compile(r"(?<=\d),(?=\d\d\d(?:\D|$))")
# A matched result followed by '/n' (a fraction) or ' n/n' (a mixed number) means the true value is
# longer than the integer captured — prose arithmetic is ambiguous there, so the step is SKIPPED
# rather than graded on a truncated number. Declining beats guessing.
# On the result's own line (2026-12-05): a line that opened with a fraction made the result above it a mixed number.
_FRACTION_TAIL = _re.compile(r"[^\S\n]*/\s*\d|[^\S\n]+\d+\s*/\s*\d")
# A matched result immediately followed by an operator is not a result but the next expression in a
# chained equality "A = B = C" (GSM8K: "4 * 60 / 5 = 4 * 12 = <<4*60/5=48>>48", where our regex
# grabs "4 * 60 / 5 = 4"). Skip it — the bracketed step still carries the real check. A result
# followed by prose ("= $300 left") is a genuine final step and stays graded.
# A power, a division sign, a minus sign, or an en dash or a multiplication dot before a term, is the same
# (2026-12-05): "3 + 5 = 8^2" was graded as "3 + 5 = 8".
_CHAINED_TAIL = _re.compile(r"\s*(?:[-+*/^x×÷−⋅]|[–·]\s*[$\d(])")
# Prose algebra — a coefficient-variable ("2x"), a variable in an operation ("X + 3", "X*4") or a
# parenthesized variable ("(X+80)"). A segment carrying any of these is NOT graded inline: the
# equations are symbolic and the numeric fragments ("4x - 4" -> "4 - 4") would be mis-read. Single
# trailing-letter only, so ordinals/units ("7th", "5km") do not trip it into over-matching symbols.
_ALGEBRA = _re.compile(r"\d[a-zA-Z](?![a-zA-Z])|\b[a-zA-Z]\s*[-+*/=]\s*\d|\b[a-zA-Z]\s*\*|\([a-zA-Z]")


def _norm_inline(tok: str) -> str:
    """Normalize a prose arithmetic token to something _parse accepts: drop $, 'x'->*, drop
    thousands commas. Percent signs are stripped by the caller (both sides, symmetrically)."""
    t = tok.replace("$", "").replace("×", "*")
    t = _INLINE_X.sub("*", t)
    t = _THOUSANDS.sub("", t)
    return t.strip()


def _inline_result(tok: str) -> str:
    """The result of a line as a number. A comma after it, and a full stop after its decimals, belong to the
    sentence: "5 + 1 = 6, so ...", "= 12.5.". Read with them it was no number, so the line was skipped as
    prose, and "5 + 1 = 7, so 7 + 1 = 8" was confirmed by its second half (2026-12-05). One full stop after
    a whole number is kept as it was written: "= 8." reads as 8."""
    t = _norm_inline(tok)
    core = t.rstrip(".,")
    return t if t == core + "." and "." not in core else core


def _inline_key(seg: str, p: int) -> int:
    """Where the term at p has its first digit or its bracket: past a minus sign and a currency sign."""
    if seg.startswith("-", p):
        p += 1
    return p + 1 if seg.startswith("$", p) else p


def _star_runs(seg: str) -> Dict[int, Tuple[bool, bool]]:
    """For each run of stars in a text, by where it starts: whether a run of the same length stands earlier on
    its line, and whether one stands later on it."""
    runs: Dict[int, Tuple[bool, bool]] = {}
    for line in _INLINE_LINE.finditer(seg):
        found = [(m.start(), m.end() - m.start()) for m in _INLINE_STARS.finditer(seg, line.start(), line.end())]
        total: Dict[int, int] = {}
        for _pos, n in found:
            total[n] = total.get(n, 0) + 1
        seen: Dict[int, int] = {}
        for pos, n in found:
            runs[pos] = (seen.get(n, 0) > 0, total[n] - seen.get(n, 0) > 1)
            seen[n] = seen.get(n, 0) + 1
    return runs


class _Inline:
    """A stretch of a worked solution's text, read for the equations written in it."""

    def __init__(self, seg: str):
        self.seg = seg
        self._runs: Optional[Dict[int, Tuple[bool, bool]]] = None

    def _skip(self, i: int) -> int:
        return _INLINE_SPACE.match(self.seg, i).end()

    def _emphasis(self, j: int, n: int) -> bool:
        """Whether the n stars at j mark emphasis and are no arithmetic: they are written onto what is before
        them and not onto what is after, and a like run stands earlier on the line; or the other way round, and
        a like run stands later on it. "**Step 2** 3 + 5 = 8" is no power of 2."""
        seg = self.seg
        left, right = seg[j - 1:j].strip() if j else "", seg[j + n:j + n + 1].strip()
        if bool(left) == bool(right):
            return False
        if self._runs is None:
            self._runs = _star_runs(seg)
        earlier, later = self._runs.get(j, (False, False))
        return earlier if left else later

    def _op(self, j: int) -> int:
        """Where the operator at j ends, or -1 where none stands."""
        seg = self.seg
        ch = seg[j:j + 1]
        if ch == "*":
            n = _INLINE_STARS.match(seg, j).end() - j
            if n > 2 or self._emphasis(j, n):
                return -1
            if n == 2 and bool(seg[j - 1:j].strip()) != bool(seg[j + 2:j + 3].strip()):
                return -1       # a power is written onto both its sides or onto neither: "2** 3" holds a stray mark
            return j + n
        return j + 1 if ch and ch in "-+/^x×" else -1

    def _term(self, i: int, depth: int) -> Tuple[int, int]:
        """(end, operators inside) of the term at i, or (-1, 0): a number or a bracketed group, with a minus
        sign written onto it or none. A group nested deeper than the parser reads is no term."""
        seg = self.seg
        if seg.startswith("-", i):
            i += 1
        m = _INLINE_NUMBER.match(seg, i)
        if m:
            return m.end(), 0
        if seg.startswith("(", i) and depth < _MAX_AST_DEPTH:
            end, ops = self._expr(self._skip(i + 1), depth + 1, None)
            if end >= 0:
                end = self._skip(end)
                if seg.startswith(")", end):
                    return end + 1, ops
        return -1, 0

    def _expr(self, i: int, depth: int, keys: Optional[List[int]]) -> Tuple[int, int]:
        """(end, operators) of the longest expression at i, or (-1, 0): terms joined by operators. An operator
        with no term after it is left out. keys, where given, takes the key of each term."""
        end, ops = self._term(i, depth)
        if end < 0:
            return -1, 0
        if keys is not None:
            keys.append(_inline_key(self.seg, i))
        while True:
            j = self._op(self._skip(end))
            if j < 0:
                break
            k = self._skip(j)
            t, inner = self._term(k, depth)
            if t < 0:
                break
            if keys is not None:
                keys.append(_inline_key(self.seg, k))
            end, ops = t, ops + inner + 1
        return end, ops

    def equations(self):
        """(start, end, left side, result) of each equation written in the text, left to right: the longest
        left side that starts at the leftmost place one can, holds an operator and ends at "= number". The read
        goes on after the result, or at it where the line goes on with an operator ("A = B = C")."""
        seg = self.seg
        dead: set = set()     # terms of a run that ended at no "=": a left side from any of them ends there too
        i = 0
        while True:
            m = _INLINE_START.search(seg, i)
            if m is None:
                return
            p = m.start()
            i = p + 1
            if _inline_key(seg, p) in dead:
                continue
            keys: List[int] = []
            end, ops = self._expr(p, 0, keys)
            r = _INLINE_RESULT.match(seg, end) if end >= 0 and ops else None
            if r is None:
                dead.update(keys)
                continue
            yield p, r.end(), seg[p:end], r.group(2)
            i = r.start(1) if _INLINE_CHAINED.match(seg, r.end()) else r.end()

    def _carried(self, mark: int) -> bool:
        """Whether the sign at mark, the first thing on its line, carries on the arithmetic of the line before
        and opens no line of its own: a term follows it, the line just before ends in an operand, and the two
        are not items of one list. Items of a list open with the same sign and a blank after it: this line, and
        the line before it or the line after it. A blank line, a word or a full stop before it ends any
        arithmetic. The one answer serves the line before (is its result a result?) and this line (is its left
        side a tail?), so the two never disagree."""
        seg = self.seg
        if not _INLINE_TERM.match(seg, mark + 1):
            return False
        base = seg.rfind("\n", 0, mark) + 1
        if not base:
            return False
        prev = seg[seg.rfind("\n", 0, base - 1) + 1:base - 1].rstrip()
        if not prev or not (prev[-1].isdigit() or prev[-1] in ")]}%"):
            return False        # an exclamation mark that ends a line is punctuation, and a bar a table's border
        c = seg[mark]
        if seg[mark + 1:mark + 2] in (" ", "\t"):       # every caller asks about a sign that may open an item
            def item(line: str) -> bool:
                return line[:1] == c and line[1:2] in (" ", "\t")
            after = seg.find("\n", mark)
            nxt = _INLINE_LINE.match(seg, after + 1) if after >= 0 else None
            if item(prev.lstrip()) or (nxt is not None and item(nxt.group().lstrip())):
                return False
        return True

    def carries_on(self, end: int) -> bool:
        """Whether the result that ends here is no result, because more arithmetic follows it: an operator on
        its own line ("A = B = C", "3 + 5 = 8^2"), or one that opens the line just after it and carries it on
        (_carried). A bullet of a list and a mark with words after it carry nothing on, and past a blank line
        nothing does. Until 2026-12-05 any operator after any run of line breaks did, so of the items of a
        bulleted list only the last was graded. An operator said in a word, with a term after it, carries on
        as a sign does: "4 + 5 = 9 times 2"."""
        seg = self.seg
        if _CARRIED_WORD.match(seg, end):
            return True
        if not _CHAINED_TAIL.match(seg, end):
            return False
        p = _INLINE_GAP.match(seg, end).end()
        breaks = seg.count("\n", end, p)
        if not breaks:
            return True
        if breaks > 1:
            return False
        return seg[p] not in _INLINE_BULLETS or self._carried(p)

    def joined(self, start: int) -> bool:
        """Whether a left side that starts here is the tail of something longer that was not read: an operator
        stands before it on its line, and what that operator joins it to is no arithmetic this reader reads (a
        word, a call, another kind of bracket, a sign it does not know). Such a line is not graded. Graded by
        its tail, "sqrt(4)*3 + 1 = 4" was confirmed. A bullet, an emphasis mark and a dash after a word are no
        operators. Where the left side opens its line, what ends the line just before it is asked the same
        way: "10 -" and then "3 + 5 = 8" is one expression on two lines. A word that says an operator joins as
        a sign does (_INLINE_WORD_JOINS): "3 times 4 + 5 = 17" is not "4 + 5 = 17"."""
        seg = self.seg
        base = seg.rfind("\n", 0, start) + 1
        before = seg[base:start]
        held = before.rstrip()
        gap = len(held) < len(before)
        if not held:
            if not base:
                return False
            if seg.startswith("-", start) and self._carried(start):
                return True     # a sign to one reader, a minus that carries on the line before to another
            end = base - 1
            base = seg.rfind("\n", 0, end) + 1
            before = seg[base:end]
            held = before.rstrip()
            if not held:
                return False
            gap = True
        c = held[-1]
        if c.isalpha() and _INLINE_WORD_JOINS.search(held):
            return True     # a word this reader knows to be arithmetic, and does not read
        if c == "x" and held[-2:-1].isalpha():      # the last letter of a word, no multiplication sign
            return False
        if c != "x" and c not in _INLINE_JOINS:
            return False
        lead = held.rstrip(c)
        if c == "*" and self._emphasis(base + len(lead), len(held) - len(lead)):
            return False
        b = lead.rstrip()[-1:]      # what the operator would join the left side to
        if not b:       # first on its line: a bullet where a blank follows it, a mark or a plus sign where none does
            if c not in (_INLINE_BULLETS if gap else "*+"):
                return True
            return self._carried(base + len(lead))      # unless it carries on the line before
        if not gap and c in "-−–":      # a sign written onto the first number, and not one that was read with it
            return True
        if c in "-–·" and gap and lead[-1].isspace():       # "Total - 3 + 5 = 8": a dash after a word
            word = lead.split()[-1]
            if len(word) > 1 and word[-1].isalpha():
                return False
        if b in "(=":       # nothing to join to: a sign, with a blank after it
            return c in "-−–"
        return b.isalnum() or b in _INLINE_OPERAND_END or b in _INLINE_JOINS

    def tail(self, start: int) -> bool:
        """Whether a left side that starts here is a piece of something longer: a number or a closing bracket
        stands just before it on its line (a mixed number, a coefficient), or it is joined to what is before."""
        seg = self.seg
        pre = seg[seg.rfind("\n", 0, start) + 1:start].rstrip()
        return bool(pre) and (pre[-1].isdigit() or pre[-1] == ")") or self.joined(start)

    def left_before(self, eq: int) -> Optional[Tuple[int, str]]:
        """(start, text) of the left side that ends at the equals sign at eq: on that sign's line, the leftmost
        place one can start from which the arithmetic runs up to the sign. None where nothing readable does.
        A single number is a left side here: this reads what is written, and grades nothing."""
        seg = self.seg
        dead: set = set()     # terms of a run that ended short of the sign: one from any of them ends there too
        for m in _INLINE_START.finditer(seg, seg.rfind("\n", 0, eq) + 1, eq):
            p = m.start()
            if _inline_key(seg, p) in dead:
                continue
            keys: List[int] = []
            end, _ops = self._expr(p, 0, keys)
            if end >= 0 and self._skip(end) == eq:
                return p, seg[p:end]
            dead.update(keys)
        return None


def _echo_sign(seg: str) -> int:
    """Where the equals sign stands that an annotation written just after this text would own: the last thing
    in it, a currency sign after it or none. -1 where the text ends otherwise."""
    held = seg.rstrip()
    if held.endswith("$"):
        held = held[:-1].rstrip()
    eq = len(held) - 1
    return eq if eq >= 0 and _COVERAGE_EQUALS.match(seg, eq) else -1


def _same_left_side(written: str, said: str, var_names) -> bool:
    """Whether what is written before an annotation is the annotation's left side: the same text once blanks,
    currency signs and thousands commas are dropped, or plain arithmetic of the same value. Of one value, the
    line as written holds where the annotation does and fails where it fails, so nothing on it is unread."""
    a, b = _norm_inline(written), _norm_inline(said)
    if _re.sub(r"\s+", "", a) == _re.sub(r"\s+", "", b):
        return True
    try:
        L, R = _parse(a, var_names, rational=True), _parse(b, var_names, rational=True)
        return bool(getattr(L, "is_number", False) and getattr(R, "is_number", False)) and simplify(L - R) == 0
    except (*_PARSE_ERRORS, ArithmeticError):
        return False


def _shown_number(tok: str) -> str:
    return _re.sub(r"\s+", "", _norm_inline(tok.replace("−", "-"))).rstrip(".,")


def _same_number(shown: str, said: str) -> bool:
    """Whether the number written just after an annotation is the annotation's result: the same text once the
    currency sign, thousands commas and the sentence's own point or comma are dropped, or one value."""
    a, b = _shown_number(shown), _shown_number(said)
    if a == b:
        return True
    if not (_PLAIN_NUMBER.fullmatch(a) and _PLAIN_NUMBER.fullmatch(b)):
        return False
    try:
        return _fractions.Fraction(a) == _fractions.Fraction(b)
    except (ValueError, ZeroDivisionError):
        return False


def _inline_is_prose(lhs: str, rhs: str, var_names) -> bool:
    """Whether an inline equation is prose to skip, not arithmetic to grade. A refusal by the rule is not
    prose: it is arithmetic with no meaning, and dropping it would let a chain certify over a false step.
    So it is kept, and _ok reads it as unparseable. Nor is a text past a bound prose (2026-12-05): it is
    arithmetic nobody read. Skipped, a sum of 668 terms with a wrong total stood in a chain that was confirmed.
    It is kept too, and the chain reads not checkable."""
    try:
        L = _parse(lhs, var_names, rational=True)
        R = _parse(rhs, var_names, rational=True)
    except (NoMeaningRefused, BoundRefused):
        return False
    except _PARSE_ERRORS:
        return True  # not a parseable computation -> prose, skip (never a silent confirm)
    if getattr(L, "free_symbols", None) or getattr(R, "free_symbols", None):
        return True  # contains variables -> not a pure numeric step, skip
    return not (getattr(L, "is_number", False) and getattr(R, "is_number", False))


def _calc_chain_framing(spec: Dict[str, Any]) -> VerifierResult:
    """Kind B: when there is nothing gradeable, do not just decline — EXPLAIN why and ASK for the
    structure needed to calculate, so the caller (a person, or a proposer model) can supply the work
    and we verify it. This NEVER guesses the answer; it asks for the computation. The framing lives in
    data so a surface can render the question; the status stays NOT_APPLICABLE (nothing was verified).
    Deterministic routing by what the input looks like."""
    name = "mathematics.calc_chain"
    text = spec.get("solution_text")
    if isinstance(text, str) and _ALGEBRA.search(text):
        return na(name, "reads as an equation to SOLVE, not a worked chain to CHECK — I verify "
                  "provided work, I do not solve the problem",
                  data={"need": "equation(s), the unknown(s), and a claimed solution",
                        "framing_question": "What is the equation, and the claimed value for each "
                        "unknown? Give me equations + variables + a claimed solution and I will "
                        "verify it by substitution.",
                        "example": {"equations": ["2*x = 10"], "variables": ["x"],
                                    "claimed_solution": {"x": 5}},
                        "route": "mathematics mode=system"})
    if isinstance(text, str) and text.strip():
        return na(name, "the answer is stated in prose, not as checkable arithmetic — I grade written "
                  "steps, I do not infer the computation",
                  data={"need": "the arithmetic written as steps",
                        "framing_question": "Which quantities combine to reach the answer? Write the "
                        "arithmetic as steps (e.g. '16-3-4=9', '9*2=18') and I will check every one.",
                        "example": {"calc_steps": ["16-3-4=9", "9*2=18"], "claimed_answer": 18},
                        "route": "mathematics mode=calc_chain"})
    return na(name, "no worked solution provided to grade",
              data={"need": "calc_steps or a solution_text with the arithmetic written out",
                    "framing_question": "Give me the worked steps and I will verify each one. What "
                    "calculation reaches the answer?",
                    "example": {"calc_steps": ["16-3-4=9", "9*2=18"], "claimed_answer": 18},
                    "route": "mathematics mode=calc_chain"})


def _not_a_list() -> VerifierResult:
    """calc_steps given as something other than a list (2026-12-05). A dict was read by its keys and what it
    held was dropped without a count, a text was read letter by letter and a true step called false, and a
    number raised. None of them is a list of steps, and what else was meant is not guessed."""
    return na("mathematics.calc_chain", "calc_steps is not a list of steps: I grade each item of a list, and I "
              "do not guess what else was meant",
              data={"need": "calc_steps as a list with one step an item, or the worked text as solution_text",
                    "framing_question": "Which steps reach the answer? Send them as a list (e.g. ['16-3-4=9', "
                    "'9*2=18']), or send the worked text as solution_text, and I will check every one.",
                    "example": {"calc_steps": ["16-3-4=9", "9*2=18"], "claimed_answer": 18},
                    "route": "mathematics mode=calc_chain"})


# What a worked chain read and what it left alone (2026-12-05). A chain is confirmed when every step it GRADED
# holds, and a line it could not read was skipped without a word: a confirmed solution could hold a line nobody
# checked, and the reply did not say so. Now every reply counts. Of a solution text, the lines that hold an equals
# sign: such a line is graded when a step was read from it and no equation found on it was left alone. Of
# calc_steps, the steps given: one is graded when it is "lhs = rhs". The rest are counted, each with where it
# stands and why. A line with no equals sign is prose and is not counted. The count changes no status: a chain
# is CONFIRMED when every step it graded holds. What the count changes is the verdict over it: a derivation that
# would hold over a chain whose count is not complete reads PARTIAL, never HOLDS (derivation.py, `_left`).
# Every equals sign on a counted line is part of something read, or the line was read in part (2026-12-05).
# Until then a line was graded where a step was read from it, whatever else it said: "12 = 3 + 5 = 8" and
# "3 + 5 = 8 = 9" were graded in full, and so was a line whose annotation says one thing and whose words say
# another ("4 + 5 = <<3+5=8>>8", "3 + 5 = <<3+5=8>>9"). The sign just before an annotation is the annotation's
# own where what is written before it is the annotation's left side, and the number just after an annotation
# is its result or the line was read in part.
_COVERAGE_EQUALS = _re.compile(r"(?<![<>!=])=(?![=>])")        # an equals sign, and no part of <= >= != == =>
_COVERAGE_SHOWN = 20        # how many of the lines left alone a reply lists; it counts them all
_WHY_PERCENT = "a percent sign"
_WHY_FRACTION = "the result is a fraction or a mixed number"
_WHY_CARRIED = "more arithmetic follows the result"
_WHY_MIXED = "a number or a closing bracket stands just before the left side"
_WHY_JOINED = "the left side is the tail of something that was not read"
_WHY_PROSE = "a side is no plain number"
_WHY_ALGEBRA = "reads as algebra, which a chain does not grade"
_WHY_NOTHING = "no step could be read from it"
_WHY_NO_EQUALS = "no equals sign"
_WHY_NO_SIDE = "no left side"
_WHY_NOT_A_STEP = "neither a text nor a pair of sides"
_WHY_NAME = "a name before an equals sign was not checked"
_WHY_OUTSIDE = "an equals sign stands outside what was read"
_WHY_BESIDE = "what is written beside an annotation is not what the annotation says"


def _coverage(unit: str, found: int, unread: List) -> Dict[str, Any]:
    """The count a reply carries: of `found` lines or steps, how many were graded, and which were not and why.
    Complete says that something was graded and nothing was left: where nothing was found it is not complete."""
    graded = found - len(unread)
    return {"complete": graded > 0 and not unread, "unit": unit, "found": found, "graded": graded,
            "unread": len(unread), "unread_at": unread[:_COVERAGE_SHOWN]}


def _text_coverage(text: str, spans: List, alone: List, algebra: List, own=(), notes=()) -> Dict[str, Any]:
    """Which lines of a solution text were graded. `spans` holds (start, end) of every equation graded, `alone`
    (start, end, why) of everything found and left alone, `algebra` (start, end) of every segment left alone
    whole, `own` where the equals signs stand that are an annotation's own, `notes` (start, end) of every
    annotation. A line counts when it holds an equals sign. It is graded when a step was read from it, nothing
    found on it was left alone and every equals sign on it is part of something read, so a line read in part
    is not graded. The equals sign just before an annotation is the annotation's own where what is written
    before it is the annotation's left side ("5 + 3 = <<5+3=8>>8")."""
    starts = [0] + [m.end() for m in _re.finditer(r"\n", text)]

    def lines(a: int, b: int):
        return range(_bisect.bisect_right(starts, a) - 1, _bisect.bisect_right(starts, max(a, b - 1)))

    graded = {n for a, b in spans for n in lines(a, b)}
    why: Dict[int, str] = {}
    for a, b, reason in alone:      # in the order found: the first reason on a line is the one it is given
        for n in lines(a, b):
            why.setdefault(n, reason)
    opens = [a for a, _b in algebra]
    read: List = []     # what was read, as stretches that do not touch: an equals sign inside one was read
    for a, b in sorted(spans):
        if read and a <= read[-1][1]:
            read[-1][1] = max(read[-1][1], b)
        else:
            read.append([a, b])
    begins = [a for a, _b in read]
    marks = text
    if notes:       # the marks of an annotation are no comparison: the sign in "<<3+5=8>>= 9" is an equals sign
        chars = list(text)
        for a, b in notes:
            chars[a:a + 2] = chars[b - 2:b] = "  "
        marks = "".join(chars)
    held: Dict[int, List[int]] = {}
    for m in _COVERAGE_EQUALS.finditer(marks):
        held.setdefault(_bisect.bisect_right(starts, m.start()) - 1, []).append(m.start())
    unread: List = []
    for n in sorted(held):
        reason = why.get(n)
        if reason is None:
            for p in held[n]:
                i = _bisect.bisect_right(opens, p) - 1
                if i >= 0 and p < algebra[i][1] and p not in own:
                    reason = _WHY_ALGEBRA
                    break
        if reason is None and n not in graded:
            reason = _WHY_NOTHING
        if reason is None:       # a step was read from it: is every equals sign on it part of something read?
            for k, p in enumerate(held[n]):
                i = _bisect.bisect_right(begins, p) - 1
                if p in own or (i >= 0 and p < read[i][1]):
                    continue
                before = text[starts[n]:p]      # a name: the line's first sign, letters before it and no digit
                named = not k and any(c.isalpha() for c in before) and not any(c.isdigit() for c in before)
                reason = _WHY_NAME if named else _WHY_OUTSIDE
                break
        if reason is not None:       # a line a step was read from, and something else on it left alone: in part
            unread.append({"line": n + 1, "why": reason, **({"in_part": True} if n in graded else {})})
    return _coverage("line", len(held), unread)


def _coverage_note(coverage: Dict[str, Any]) -> str:
    """The count in words, for the reply's detail. Nothing where every line or step was graded and nothing
    else that was given was left."""
    n = coverage["unread"]
    beside = "; the solution text given beside the steps was not read" if coverage.get("not_read") else ""
    if not n:
        return beside
    unit = coverage["unit"]
    at = [str(e[unit]) for e in coverage["unread_at"][:5]]
    what, how = ("lines with an equals sign", " in full") if unit == "line" else ("steps given", "")
    return (f"; {n} of {coverage['found']} {what} {'was' if n == 1 else 'were'} not graded{how} "
            f"({unit}{'' if n == 1 else 's'} {', '.join(at)}{', ...' if n > len(at) else ''})") + beside


def _framing_with(spec: Dict[str, Any], coverage: Optional[Dict[str, Any]]) -> VerifierResult:
    """The question a chain with nothing gradeable asks, with the count of what was given and not graded."""
    r = _calc_chain_framing(spec)
    if coverage is None:
        return r
    return na(r.name, r.detail, data=dict(r.data or {}, coverage=coverage))


def verify_calc_chain(spec: Dict[str, Any]) -> VerifierResult:
    """Grade a worked arithmetic/algebra SOLUTION: a chain of 'lhs = rhs' steps reaching a final
    answer. Each step is checked with the SAME equality engine (simplify(lhs - rhs) == 0), so a
    single wrong step is caught; the final answer, if given, must equal the last step. Accepts
    explicit steps (calc_steps = ['16-3-4=9', '9*2=18'] or [{'lhs':.., 'rhs':..}]) OR a GSM8K-style
    solution_text with <<lhs=rhs>> calculator annotations and a '#### N' final answer. In
    solution_text, inline prose equations ("99 + 5 = $104", "12/20 x 100% = 60%") are graded too —
    not just the bracketed ones — so a solution whose final step is written in prose is still
    certified; a prose fragment that is not a pure numeric computation is skipped, never silently
    confirmed. A prose equation is read by its whole left side: numbers and bracketed groups joined by
    + - * / ^ and a multiplication sign, with a minus sign written onto a term. Where what can be read
    is the tail of something this reader does not read (a call, a word, another kind of bracket, a
    typeset sign), the line is skipped and never graded by that tail. Every line is read so: a left
    side stands on one line, a result is the number and a comma after it the sentence's, and a line
    break with an operator beside it lies between two items of one list or inside one expression.
    Where that cannot be told, neither line is graded.
    The reply says what was graded. data['coverage'] counts the lines of a solution_text that hold an
    equals sign, or the calc_steps given: how many were found and graded, and for each one left, where
    it stands and why. A line is graded when a step was read from it and nothing found on it was left
    alone, so a line read in part is not. Where anything was left the detail ends with the count in
    words, inside the 300 characters a seal keeps. The count changes no status: the chain is CONFIRMED
    when every step graded holds. A derivation over a chain that left something reads PARTIAL, not HOLDS.
    Every equals sign on a counted line is part of something read, or the line was read in part: a name
    before the arithmetic ("Total = 3 + 5 = 8"), an equality nobody read ("3 + 5 = 8 = 9"), and what is
    written beside an annotation where it is not what the annotation says ("4 + 5 = <<3+5=8>>8",
    "3 + 5 = <<3+5=8>>9"). An operator said in a word joins as a sign does, and this reader reads none:
    "3 times 4 + 5 = 17" and "4 + 5 = 9 times 2" are left alone, never graded as "4 + 5 = ...".
    calc_steps is a list (or a tuple) of steps: anything else is refused, and a solution_text given
    beside the steps is not read, which the count says (`not_read`).
    Decimals are parsed as exact rationals, so 520/1.04 = 500 and 6*0.1 = 0.60 hold by
    exact arithmetic instead of tripping on a float's last bit. Deterministic, no NL understanding —
    it grades a worked chain, it does not solve the word problem. An opt-in step_rel_tol (clamped to
    <= 1e-2) additionally accepts steps rounded to display precision (e.g. 2/3 -> 0.67); the default
    is 0 (exact), preserving the zero-false-positive guarantee."""
    name = "mathematics.calc_chain"
    if not _ensure_sympy():
        return na(name, "requires the optional math extra (sympy)")
    var_names = spec.get("variables") or []
    # Exact by default (preserving the zero-false-positive guarantee); a caller may opt into a display
    # tolerance, but clamp_tol caps it at 1e-2 and lets it only TIGHTEN — never widen the FP window.
    tol = clamp_tol(spec, "step_rel_tol", 1e-2) if spec.get("step_rel_tol") is not None else 0.0
    claimed_answer = spec.get("claimed_answer")
    pairs: List = []
    raw = spec.get("calc_steps")
    text = spec.get("solution_text")
    coverage: Optional[Dict[str, Any]] = None       # what was graded and what was left alone
    if raw:
        if not isinstance(raw, (list, tuple)):
            return _not_a_list()
        dropped: List = []
        for n, s in enumerate(raw, 1):
            if isinstance(s, dict) and (s.get("lhs") is not None or s.get("expr") is not None):
                pairs.append((str(s.get("lhs", s.get("expr"))), str(s.get("rhs", s.get("result")))))
            elif isinstance(s, str) and "=" in s:
                lhs, rhs = s.split("=", 1)
                pairs.append((lhs, rhs))
            else:       # dropped without a word until 2026-12-05
                dropped.append({"step": n, "why": _WHY_NO_SIDE if isinstance(s, dict) else
                                _WHY_NO_EQUALS if isinstance(s, str) else _WHY_NOT_A_STEP})
        coverage = _coverage("step", len(raw), dropped)
        if isinstance(text, str) and text.strip():      # the steps are what is graded: the text is not read
            coverage.update(complete=False, not_read=["solution_text"])
    elif isinstance(text, str):
        # Collect <<lhs=rhs>> annotations (authoritative) in text order, then add any inline
        # prose equations that are NOT just an echo of a bracketed step (deduped by value), so the
        # final un-bracketed step GSM8K-style solutions end on is graded too. Each entry carries its
        # text position so the merged chain stays in reading order (the final-answer check compares
        # against the LAST step).
        positioned: List = []
        seen = set()

        def _key(a: str, b: str) -> str:
            return _re.sub(r"\s+", "", a) + "=" + _re.sub(r"\s+", "", b)

        # Bracketed <<lhs=rhs>> steps are authoritative. Record them AND the text segments BETWEEN
        # them: an inline scan runs per segment, never across a bracket, so an echo
        # ("a op b = <<a op b=c>>c") splits at the boundary and matches neither side — no cross-
        # binding of an LHS before a bracket to the result after it.
        segments: List = []
        spans: List = []        # where each equation graded stands in the text: (start, end)
        alone: List = []        # each equation found and left alone: (start, end, why)
        algebra: List = []      # each segment left alone whole: (start, end)
        notes: List = []        # each annotation: (start, end, its left side, its result)
        own: set = set()        # where the equals signs stand that are an annotation's own
        beside: List = []       # what is written beside an annotation and is not what it says: (start, end, why)
        last = 0
        for m in _CALC_ANNOTATION.finditer(text):
            positioned.append((m.start(), m.group(1), m.group(2)))
            seen.add(_key(m.group(1), m.group(2)))
            spans.append((m.start(), m.end()))
            notes.append((m.start(), m.end(), m.group(1), m.group(2)))
            segments.append((last, text[last:m.start()]))
            last = m.end()
        segments.append((last, text[last:]))
        for (off, seg), note in zip(segments, notes + [None]):
            inline = _Inline(seg)
            if note is not None:
                # What is written around the annotation that follows this segment: before its equals sign
                # the annotation's left side, after it the annotation's result. Written otherwise it is
                # something nobody read, and the line is read in part. Nothing is graded here.
                eq = _echo_sign(seg)
                written = inline.left_before(eq) if eq >= 0 else None
                if written is not None:
                    if _same_left_side(written[1], note[2], var_names) and not inline.tail(written[0]):
                        own.add(off + eq)
                    else:
                        beside.append((off + written[0], off + eq + 1, _WHY_BESIDE))
                shown = _ECHO_RESULT.match(text, note[1])
                if shown and not _same_number(shown.group(), note[3]):
                    beside.append((shown.start(), shown.end(), _WHY_BESIDE))
            if _ALGEBRA.search(seg):
                algebra.append((off, off + len(seg)))
                continue  # prose algebra: variables/coefficients get mis-read -> decline the segment
            for start, end, left, result in inline.equations():
                at = (off + start, off + end)
                if "%" in seg[start:end + 1]:
                    alone.append((*at, _WHY_PERCENT))
                    continue  # percent is an ambiguous operand/label ("100 * 20%", "= 50%") -> decline
                if _FRACTION_TAIL.match(seg, end):
                    alone.append((*at, _WHY_FRACTION))
                    continue  # result is a fraction/mixed number ("= 2/5", "= 3 1/2") -> decline
                if inline.carries_on(end):
                    alone.append((*at, _WHY_CARRIED))
                    continue  # "A = B = C": the RHS is the next expression, not a result -> decline
                pre = seg[seg.rfind("\n", 0, start) + 1:start].rstrip()      # on its own line (2026-12-05)
                if pre and (pre[-1].isdigit() or pre[-1] == ")"):
                    alone.append((*at, _WHY_MIXED))
                    continue  # LHS is a fragment of a mixed number ("1 1/2") or a coefficient ("(1/2) 278")
                if inline.joined(start):
                    alone.append((*at, _WHY_JOINED))
                    continue  # the left side is the tail of something that was not read -> decline
                lhs, rhs = _norm_inline(left), _inline_result(result)
                if _key(lhs, rhs) in seen:
                    spans.append(at)
                    continue  # already counted as a bracketed step
                if _inline_is_prose(lhs, rhs, var_names):
                    alone.append((*at, _WHY_PROSE))
                    continue
                seen.add(_key(lhs, rhs))
                spans.append(at)
                positioned.append((off + start, lhs, rhs))
        coverage = _text_coverage(text, spans, alone + beside, algebra, own, [n[:2] for n in notes])
        positioned.sort(key=lambda t: t[0])
        pairs = [(a, b) for _p, a, b in positioned]
        if claimed_answer is None:
            fm = _FINAL_ANSWER.search(text)
            if fm:
                claimed_answer = fm.group(1).replace(",", "")
    else:
        return _calc_chain_framing(spec)
    if not pairs:
        return _framing_with(spec, coverage)

    def _ok(lhs: str, rhs: str) -> bool:
        L, R = _parse(lhs, var_names, rational=True), _parse(rhs, var_names, rational=True)
        if simplify(L - R) == 0:
            return True
        if tol > 0:
            try:
                lf, rf = float(L), float(R)
                # the same scale-of-the-quantity rule as numeric mode (2026-11-27); simplify(L - R) == 0
                # above already settles an exact step, so this only grades a step that is close but not equal
                return (_math.isfinite(lf) and _math.isfinite(rf)
                        and abs(lf - rf) <= tol * max(abs(lf), abs(rf)))
            except (TypeError, ValueError):
                return False
        return False

    step_failures: List[str] = []
    unread = None       # read last: a chain is false on any false step, and a refusal must not hide one
    for i, (lhs, rhs) in enumerate(pairs):
        try:
            if not _ok(lhs, rhs):
                step_failures.append(f"step {i + 1}: {lhs.strip()} != {rhs.strip()}")
        except UnboundRefused as e:
            unread = e
        except BoundRefused as e:       # a step nobody read is not a false step: until 2026-12-05 it was counted one
            unread = f"step {i + 1}: {e}"
        except _PARSE_ERRORS:
            step_failures.append(f"step {i + 1}: unparseable ({lhs.strip()}={rhs.strip()})")
    final_failure = None
    if claimed_answer is not None:
        try:
            if not _ok(str(claimed_answer), pairs[-1][1]):
                final_failure = f"final answer {claimed_answer} != last step {pairs[-1][1].strip()}"
        except UnboundRefused as e:
            unread = e
        except BoundRefused as e:
            unread = f"final answer: {e}"
        except _PARSE_ERRORS:
            final_failure = f"final answer {claimed_answer} not comparable"
    failures = step_failures + ([final_failure] if final_failure else [])
    data = {"steps": len(pairs), "final_answer": claimed_answer, "step_rel_tol": tol,
            "chain": [f"{l.strip()}={r.strip()}" for l, r in pairs][:50]}
    note = ""       # the count in words: the detail is what a seal keeps, so the sealed record says it too
    if coverage is not None:
        data["coverage"] = coverage
        note = _coverage_note(coverage)
    # Kind B: every written step checked out, but the stated answer isn't linked to the last verified
    # value — the final step was left in prose. Don't imply the math is wrong; explain and ask for the
    # missing step so we can finish the check. (Status stays MISMATCH: nothing was certified.)
    if final_failure and not step_failures:
        data["framing_question"] = (
            f"All {len(pairs)} written steps check out, but I can't connect your answer "
            f"{claimed_answer} to the last verified value ({pairs[-1][1].strip()}) — the final step "
            f"isn't written out. Show it as 'a op b = {claimed_answer}' and I'll verify it.")
        data["need"] = "the final computation, written as a step"
    if failures:
        return mismatch(name, "; ".join(failures)[:300 - len(note)] + note, data)
    if unread is not None:
        return _refused(name, unread)
    tail = f"; final answer {claimed_answer}" if claimed_answer is not None else ""
    said = f"all {len(pairs)} steps verified{tail}"
    return confirm(name, said[:300 - len(note)] + note if note else said, data)       # the count is not cut off


def _exactly_zero(expr: str, var_names: List[str]) -> bool:
    """Is this expression zero as MATHEMATICS, rather than as floats? Asked with the rational parse the calc
    chain already uses (rational=True reads decimals as exact rationals, which only ever tightens), so a
    decimal that ought to cancel does: 0.1*(5/6) - 0.5*(1/6) is zero, though its float is 1.39e-17.

    sympy's own is_zero answers first and answers nearly always (measured 2026-11-27: every seal expression and
    every true zero tried, in well under a millisecond); simplify is the fallback for the None it returns when it
    cannot tell. Anything that cannot be parsed, or that neither can settle, is NOT a proof of zero - this
    function may only ever say yes when the expression IS zero."""
    try:
        parsed = _parse(expr, var_names, rational=True)
        settled = parsed.is_zero
        if settled is not None:
            return bool(settled)
        return bool(simplify(parsed) == 0)
    except Exception:       # noqa: BLE001 - never a false "it is zero"
        return False


def _literal_is_nonzero(literal: Any) -> bool:
    """Is the claim's own literal a number that is provably NOT zero? Only a clean parse that sympy settles as
    non-zero says yes: "1e-400" does, though its float is 0.0. Anything else - no literal, "0", a unit, a percent,
    a parse failure - says no, and the claim is read by its float exactly as before."""
    if literal in (None, ""):
        return False
    try:
        return _parse(str(literal), [], rational=True).is_zero is False
    except Exception:       # noqa: BLE001 - not a proof of non-zero; the float decides, as it always has
        return False


def _exact_decision(expr: str, var_names: List[str], literal: Any, rel_tol: float):
    """Decide a comparison the floats cannot: the quantity is below the smallest double, so it evaluated to 0.0
    and the window around it is 0.0 too. Returns True (the claim holds), False (it does not), or None - the
    engine cannot settle it and will not guess.

    The claim is read from its own LITERAL, because a number below the double range arrives as 0.0 and carries
    nothing: float("1e-400") and float("2e-400") are both 0.0. A claim sent as text is its own literal (the
    caller passes it). With no literal - a JSON number, which the decoder has already rounded to 0.0 - the claim
    really is zero, and an expression sympy proves non-zero is then refused, whatever its float says."""
    try:
        ex = _parse(expr, var_names, rational=True)
        cl = _parse(str(literal), [], rational=True) if literal not in (None, "") else _parse("0", [], rational=True)
        if (ex - cl).is_zero:
            return True
        d = abs(ex - cl).evalf(60)
        a, b = abs(ex).evalf(60), abs(cl).evalf(60)
        scale = a if a >= b else b
        if scale == 0:          # neither side is zero and yet the larger is: nothing here can be trusted
            return None
        return bool(d / scale <= rel_tol)
    except Exception:           # noqa: BLE001 - an undecidable comparison is declined, never confirmed
        return None


def _within_exactly(expr: str, var_names: List[str], literal: Any, hedged: bool):
    """THE DOUBLES COULD NOT TELL, SO THE EXACT FORMS DO (2026-12-03). Whether the claim, read from its own literal,
    lies within the window its stated figures earn (half a unit in the last stated place; a hedge doubles it for two or
    more figures and grants it to one, as base.stated_window has it) of
    the expression's value: every decimal re-read as the exact rational it writes, and the difference taken at sixty
    digits. Returns True, False, or None when it cannot be settled this way (a literal that is not a plain number,
    a one-figure claim with no hedge, a power the parser refuses), and the caller then keeps what the doubles gave.

    It is asked only where the doubles' own band would refute a stated claim. That band is half a unit wide in the
    last stated place, and past about 15 figures, or with the claim exactly at its edge, the doubles' own rounding
    decides which side the claim falls: "0.15*8.3 is 1.25" (the product is 1.245, exactly half a unit away) and a
    root written out in full were refuted by it. Settled here, a true one holds and a false one is still refuted,
    at any number of figures."""
    sp, place = stated_precision(literal), stated_place(literal)
    if sp is None or place is None or not _math.isfinite(sp[1]) or sp[1] <= 0 or (sp[0] < 2 and not hedged):
        return None             # no window, or one a double cannot hold: its place is then past any power worth raising
    if not _ensure_sympy():     # asked first by a check that has parsed nothing yet (verifiers/product_law.py): the
        return None             # exact forms load here, and without the math extra the doubles' verdict stands
    try:
        half = _sp.Rational(10) ** place[1] / 2     # the place as the text states it: an exact integer, never a rounded float
        window = 2 * half if hedged and sp[0] >= 2 else half    # one hedged figure is granted the half unit, no more
        ex = _parse(expr, var_names, rational=True)
        cl = _parse(str(literal), [], rational=True)
        sign = _sign_exactly(abs(ex - cl) - window)
        return None if sign is None else sign <= 0
    except Exception:           # noqa: BLE001 - an undecidable comparison is left to the caller, never confirmed here
        return None


def _sign_exactly(gap):
    """The sign of an exact difference: -1, 0 or 1, or None when sixty digits do not show it. A rational answers
    for itself. Anything else is evaluated twice, at forty digits and at sixty, and is given a sign only when the two
    agree: a difference sympy cannot prove zero, and cannot tell from zero either, comes back as noise that changes
    with the precision, and noise is never a sign."""
    if gap.is_zero:
        return 0
    if gap.is_Rational:
        return 1 if gap.is_positive else -1
    low, high = gap.evalf(40), gap.evalf(60)
    for value in (low, high):
        if not (value.is_Number and value.is_real and value.is_finite) or value == 0:
            return None
    if (low > 0) != (high > 0) or abs(low - high) > abs(high) * _sp.Rational(1, 10 ** 20):
        return None
    return 1 if high > 0 else -1


def _has_float(*values) -> bool:
    """Did a double take part? A decimal the float parse read (0.1, 1e16) is a sympy Float, and so is anything
    computed from one; integers, fractions, roots and constants are held exactly."""
    return any(bool(value.atoms(_sp.Float)) for value in values if hasattr(value, "atoms"))


def _close_exactly(expr: str, var_names: List[str], text: Any, rel: float, of_actual: bool = False):
    """Whether the claim, read from its own text, lies within `rel` of the expression's value: relative to the larger
    of the two (PEP 485's weak form, verify_numeric's flat window) or, with of_actual, to the value itself (the
    float-noise window of a one-figure claim). Every decimal is re-read as the exact rational it writes and the
    difference is taken at sixty digits. Returns True, False, or None when it cannot be settled this way (a text that
    is not a plain number, a claim of zero, which no relative window can judge, a power the parser refuses)."""
    try:
        ex = _parse(expr, var_names, rational=True)
        cl = _parse(str(text), [], rational=True)
        if (ex - cl).is_zero:
            return True
        if cl.is_zero is not False:
            return None
        scale = abs(ex) if of_actual else _sp.Max(abs(ex), abs(cl))
        sign = _sign_exactly(abs(ex - cl) - _sp.Rational(repr(float(rel))) * scale)
        return None if sign is None else sign <= 0
    except Exception:           # noqa: BLE001 - an undecidable comparison is left to the caller
        return None


def _opened_again(expr: str, var_names: List[str], mode: Any, text: Any, hedged: bool, rel_tol: float):
    """A VERDICT THE DOUBLES GAVE IS OPENED AGAIN ON THE EXACT FORMS (2026-12-04). verify_numeric evaluates in
    doubles, and a double's verdict is only as good as its rounding. Past about 15 figures it cannot tell a claim
    from its neighbour ("0.1 + 0.2 is 0.30000000000000004" was called exact to 17 figures), and where a sum cancels
    it loses the value at any number of figures ("10000000000000000 + 5.455 - 10000000000000000 is 6.00000" was
    confirmed, and the true 5.455 refuted). So the claim is asked again at the window the doubles used, on the
    exact forms: `mode` is "stated" (half a unit in the last stated place, _within_exactly), "one figure" (the
    float-noise window a one-figure claim gets) or "relative" (the flat window of a claim sent with no literal).
    Returns True (it holds), False (it does not), or None (it cannot be settled this way, and the doubles'
    verdict stands as it was)."""
    if mode == "stated":
        return _within_exactly(expr, var_names, text, hedged)
    if mode == "one figure":
        return _close_exactly(expr, var_names, text, 1e-9, of_actual=True)
    if mode == "relative":
        return _close_exactly(expr, var_names, text, rel_tol)
    return None


def _exact_text(expr: str, var_names: List[str], figures: int = 20):
    """The expression's value on the exact forms, rounded once to twenty figures (to `figures`, at most fifty, where a
    claim states more than twenty can show), as text with no trailing zeros; None when it has no finite real value
    to show. evalf(n) is accurate to about n figures and is not rounded at the n-th, so its own last figure can be one
    off: sixty are read and the decimal text is rounded, half to even."""
    try:
        figures = max(20, min(figures, 50))
        value = _parse(expr, var_names, rational=True).evalf(60)
        if not (value.is_Number and value.is_real and value.is_finite):
            return None
        value = _sp.Float(str(_decimal.Context(prec=figures).create_decimal(str(value))), figures)
        digits, e, power = str(value).partition("e")
        if "." in digits:
            digits = digits.rstrip("0").rstrip(".")
        return digits + e + power
    except Exception:           # noqa: BLE001 - a value that cannot be shown is left out of the sentence
        return None


def _figures_right(expr: str, var_names: List[str], literal: Any):
    """How many of the figures a refuted literal states are right: the most n, fewer than it states, for which the
    literal lies within half a unit of its own n-th figure of the exact value. None when that cannot be told, or
    when none of the last twenty-four figures is."""
    try:
        place = stated_place(literal)
        if place is None:
            return None
        gap = abs(_parse(expr, var_names, rational=True) - _parse(str(literal), [], rational=True))
        for n in range(place[0] - 1, max(0, place[0] - 25), -1):
            sign = _sign_exactly(gap - _sp.Rational(10) ** (place[1] + place[0] - n) / 2)
            if sign is None:
                return None
            if sign <= 0:
                return n
    except Exception:           # noqa: BLE001 - a count that cannot be made is left out
        return None
    return None


def _earned(sig: Any, hedged: Any) -> str:
    """The window a stated claim earns, in words: half a unit in its last stated place, the whole unit a hedge
    gives two or more figures, or the half unit a hedge grants one."""
    if not hedged:
        return f"the half unit its {sig} stated figure(s) earn"
    if sig == 1:
        return "the half unit a hedge grants its 1 stated figure"
    return f"the whole unit its {sig} stated figure(s) earn with a hedge"


def _refuted_exactly(name: str, expr: Any, var_names: List[str], mode: Any, said: Any, sig: Any, fv: float,
                     rel_tol: float, data: Dict[str, Any]) -> VerifierResult:
    """The refutation of a claim the doubles confirm and the exact forms do not: the value on the exact forms, why
    the claim is outside what it earns, and what the doubles gave."""
    shown = _exact_text(str(expr), var_names)
    more: Dict[str, Any] = {"settled_exactly": True, "doubles_agree": True}
    if shown is not None:
        more["exact_value"] = shown
    lead = (f"{expr} = {shown} on the exact forms, at 60 digits" if shown is not None
            else f"{expr} was settled on the exact forms, at 60 digits")
    if mode == "stated":
        right = _figures_right(str(expr), var_names, said)
        if right is not None:
            more["figures_right"] = right
        why = (f"the claim {said} is outside {_earned(sig, data.get('hedged'))}"
               + (f" (it is right to {right})" if right is not None else ""))
    elif mode == "one figure":
        why = f"the claim {said} is not that value, and one stated figure earns no window"
    else:
        why = f"the claim {said} is not within {rel_tol:.0e} of that"
    return mismatch(name, f"{lead}; {why}. The doubles give {fv!r} and agree with the claim only through their own "
                          f"rounding.", dict(data, **more))


def _differ_exactly(a: Any, b: Any, var_names: List[str], lit: Any, hedged: Any):
    """THE DOUBLES CALL TWO NUMBERS EQUAL, SO THE EXACT FORMS ARE ASKED (2026-12-04). Every decimal on both sides is
    re-read as the exact rational it writes. Returns None, and the confirmation stands, when the two sides are
    equal, when b's own literal states its figures and b lies within the half unit they earn (_within_exactly), or
    when sixty digits cannot tell. Otherwise the two differ and nothing stated allows the difference, and this
    returns the refutation. `lit` and `hedged` are the claim's literal and hedge as verify_equality read them; the
    literal counts only when it is the number on the claimed side (literal_is_claim).

    Measured before it (2026-12-04, 300 sums that cancel, truth from 60-digit decimals): of the values the doubles
    gave, written to six figures, 235 were false and all 235 were confirmed."""
    name = "mathematics.equality"
    try:
        differ = _sign_exactly(_parse(str(a), var_names, rational=True) - _parse(str(b), var_names, rational=True))
        hedged = _exact_bool(hedged, "hedged", default=False)
        tol = stated_window(lit, hedged) if lit not in (None, "") else None
        stated = tol is not None and literal_is_claim(lit, float(_parse(str(b), var_names).evalf()))
    except Exception:           # noqa: BLE001 - what cannot be read exactly is left as the doubles gave it
        return None
    if not differ:              # equal, or not shown to differ
        return None
    more: Dict[str, Any] = {"settled_exactly": True, "doubles_agree": True}
    shown = _exact_text(str(a), var_names)
    if shown is not None:
        more["exact_value"] = shown
    lead = (f"{a} = {shown} on the exact forms, at 60 digits" if shown is not None
            else f"{a} was settled on the exact forms, at 60 digits")
    if not stated:
        return mismatch(name, f"{lead}, and that is not {b}; the doubles call the two equal only through their own "
                              f"rounding", more)
    if _within_exactly(str(a), var_names, lit, hedged) is not False:
        return None
    sig = (stated_precision(lit) or (0, 0.0))[0]
    right = _figures_right(str(a), var_names, lit)
    if right is not None:
        more["figures_right"] = right
    return mismatch(name, f"{lead}, and {b} is outside {_earned(sig, hedged)} (±{tol:g})"
                          + (f": it is right to {right}" if right is not None else "")
                          + "; the doubles agree with it only through their own rounding",
                    dict(more, stated_sigfigs=sig, stated_tolerance_abs=tol))


def _decided_exactly(lhs: Any, op: str, rhs: Any, var: str):
    """Is `lhs op rhs` true of two plain numbers, on the exact forms? True, False, or None when sixty digits do not
    show which side is the larger."""
    try:
        sign = _sign_exactly(_parse(str(lhs), [var], rational=True) - _parse(str(rhs), [var], rational=True))
    except Exception:           # noqa: BLE001 - what cannot be read exactly is left as the doubles gave it
        return None
    if sign is None:
        return None
    return {"<": sign < 0, "<=": sign <= 0, ">": sign > 0, ">=": sign >= 0}[op]


def verify_numeric(spec: Dict[str, Any]) -> VerifierResult:
    """Evaluate an arithmetic/numeric expression and check a claimed value — the engine as the
    verifier behind any solver (the solver proposes a number, the engine disposes). Exact via sympy,
    compared to the claim within rel_tol (default 1e-6 to accept display rounding, clamped <= 1e-2).
    Spec: {"numeric_expr": "sqrt(2) + 1", "claimed_value": 2.414214, "rel_tol": 1e-6}."""
    name = "mathematics.numeric"
    if not _ensure_sympy():
        return na(name, "requires the optional math extra (sympy)")
    expr = spec.get("numeric_expr")
    claimed = spec.get("claimed_value")
    if expr is None or claimed is None:
        return na(name)
    # clamp_tol: default 1e-6 and a caller may only TIGHTEN below it, never loosen — the earlier
    # min(..., 1e-2) let a caller widen the match window to 1e-2 (the FP-widening hole clamp_tol closes).
    rel_tol = clamp_tol(spec, "rel_tol", 1e-6)
    try:
        val = _parse(str(expr), spec.get("variables") or [])
        fv = float(val.evalf() if hasattr(val, "evalf") else val)
        cv = float(claimed)
    except (UnboundRefused, BoundRefused) as e:
        return _refused(name, e)
    except _PARSE_ERRORS as e:
        return error(name, f"could not evaluate {expr!r}: {type(e).__name__}")
    except (TypeError, ValueError):
        return mismatch(name, f"{expr} is not a pure number (has free symbols?)", {"expr": str(expr)})
    if not _math.isfinite(fv):      # past a float, or infinite: no window around it can mean anything
        if _math.isfinite(cv):      # and no finite claim equals it, which does prove this one false
            return mismatch(name, f"{expr} is not finite as a float, so no finite claim equals it", {"expr": str(expr)})
        return error(name, f"{expr} is not finite as a float, so it cannot be compared with {cv}")
    if not _math.isfinite(cv):      # before any window: at the top of the float range a window's own edge is infinite
        return mismatch(name, f"{expr} is finite, and the claim {cv} is not", {"expr": str(expr)})
    diff = abs(fv - cv)
    # THE WINDOW IS THE SCALE OF THE QUANTITY, NEVER A FLAT FLOOR (2026-11-27). This was
    # `rel_tol * max(1.0, abs(fv))` - relative above 1 and a flat ABSOLUTE 1e-9 below it, so for a quantity
    # far under the tolerance the window swallowed every claim. Measured on the live public door: it
    # confirmed "the Planck constant is 0", "is 7e-34", "is 1e-20" and "is 1e-9" alike - twenty-five orders
    # of magnitude of wrong, inside the 0-FP spine. The window is now PEP 485's weak form, which is what
    # math.isclose computes with abs_tol=0: relative to the LARGER of the two, with no floor at all. PEP 485
    # weighed a non-zero default absolute tolerance of about 1e-8 and refused it for this very reason - such
    # a floor "would be far too large if expected values are on order of 1e-9 or smaller". Ours was 1e-9;
    # the smallest seal in the keeping is 2.08e-43.
    threshold = rel_tol * max(abs(fv), abs(cv))
    strict_threshold = threshold   # the exact-match window, before any stated-precision widening below
    data = {"expr": str(expr), "computed": fv, "claimed": cv, "rel_tol": rel_tol, "abs_diff": diff}
    # A CLAIM OF ZERO CANNOT BE JUDGED BY A RELATIVE WINDOW AT ALL. PEP 485 again: "by definition, no value
    # is small relative to zero". So when the expression is PROVABLY zero the window is widened to admit the
    # claim and the ordinary path below reports it; everything else is left to the window as it stands. This
    # branch may only ever ADD a verdict of exact, never take one away, which is what keeps it from calling a
    # true thing false. It is what keeps a DECIMAL true zero holding: 0.1+0.2-0.3 is zero though its float is
    # 5.55e-17, and the minted seal change_of_domain.markov_detailed_balance_lambda_1_eigenvector
    # (0.1*(5/6) - 0.5*(1/6), float 1.39e-17) is exactly that case. hbar is not zero, so the window stands as
    # computed and refuses it.
    # THE CLAIM'S OWN DIGITS (2026-11-28). A number below the double range arrives as 0.0 and carries nothing,
    # but a claim in TEXT still carries every digit: float("1e-400") is 0.0, while "1e-400" is not zero. So the
    # claim's literal is claimed_literal when one is given, else the claim's own text; only a JSON NUMBER this
    # small (rounded by the decoder before anything here sees it) is read as the zero it became. The digits are
    # read only where that 0.0 would otherwise decide: the claim of zero just below, which they keep from
    # confirming "x - x is 1e-400", and the underflow branch after it, which they let confirm "10**-400 is
    # 1e-400" (it was refused). Both had held or failed only by the accident 0.0 == 0.0.
    literal = spec.get("claimed_literal")
    if literal in (None, "") and isinstance(claimed, str):
        literal = claimed.strip()
    claim_not_zero = cv == 0.0 and _literal_is_nonzero(literal)
    if cv == 0.0 and not claim_not_zero and _exactly_zero(str(expr), spec.get("variables") or []):
        # The exact answer IS zero, so admit the claim and let the ORDINARY path below report it, exactly as it
        # always has. Nothing is added to `data` and no sentence of its own is written here, because a seal's
        # content hash is computed over this result: ten minted seals are provably-zero expressions
        # (bombelli, change_of_domain, dirichlet, fourier, game_theory, imaginary_numbers, lebesgue,
        # navier_stokes, smith_chart, tesseract), and a new field or a new wording would change all ten hashes
        # and break receipts that are already live. Measured 2026-11-27: a first attempt returned its own
        # confirm() here and every one of those ten stopped reproducing its golden.
        threshold = strict_threshold = max(threshold, diff)
    # A FLOAT THAT UNDERFLOWED IS NOT A ZERO (2026-11-27). A quantity below the smallest double evaluates to
    # 0.0, so the relative window around it is 0.0 as well and a claim of 0 matched it EXACTLY: 10**-400,
    # exp(-1000) (really 5.08e-435) and 2**-1100 were all confirmed as zero. That is the same false positive as
    # the flat floor, reached by another road - "the chance of 1100 heads in a row is 0" is a family-sized case
    # of it. This is an `elif`, so a PROVEN zero never reaches it and is reported by the ordinary path; what
    # arrives here is a float that is a placeholder standing in for a number the double range cannot hold, and
    # a placeholder may not decide the question. It is settled on the exact forms instead, at sixty digits.
    # (Subnormals need no such care: 10**-320 keeps a real float, and the relative window above - this same
    # change - refuses a claim of zero on it. Before this change it was confirmed, like everything else.)
    elif fv == 0.0 and cv == 0.0:
        data["below_double_range"] = True
        held = _exact_decision(str(expr), spec.get("variables") or [], literal, rel_tol)
        if held is None:
            return error(name, f"{expr} is below the smallest double and the engine cannot settle it exactly; "
                               f"it will not guess a verdict")
        if held:
            data["exact"] = True
            return confirm(name, f"{expr} and the claim agree exactly, below the double range.", data)
        if claim_not_zero:
            return mismatch(name, f"{expr} and the claim {literal} are not equal: below the smallest double both read "
                                  f"as 0.0, and settled exactly they differ.", data)
        return mismatch(name, f"{expr} is NOT zero - it is smaller than the smallest double, so it reads as 0.0, "
                              f"and a float that underflowed is no evidence of a zero. State a claim this small "
                              f"as a literal to have it judged at that scale.", data)
    # STATED PRECISION (2026-10-07), as physical_constants keeps it: the literal as the person wrote it
    # ("1.41421") earns half a unit in its last stated place — two or more significant figures only, so a
    # one-figure "1" never passes as sqrt(2). Only the claim's own literal can widen the window; a structured
    # caller that sends no literal keeps the strict default unchanged (clamp_tol still only tightens).
    stated_used = False
    lit = spec.get("claimed_literal")
    # WHAT THE EXACT FORMS ARE ASKED (2026-12-04, _opened_again): `mode` is the window the doubles judge at, and
    # `said` the claim's own text. With no literal that is the flat relative window; a claim of zero is settled
    # above, on a proof of zero, and is not asked. A literal that is not the claim's own can only narrow, and is
    # not asked either.
    names = spec.get("variables") or []
    said = (claimed.strip() if isinstance(claimed, str)
            else str(claimed) if isinstance(claimed, int) and not isinstance(claimed, bool) else repr(cv))
    mode = "relative" if cv != 0.0 else None
    inside = fv - threshold <= cv <= fv + threshold     # the doubles' own verdict, before anything below widens
    if lit is not None:
        # THE ONE RULE (2026-10-08, H6): the stated window replaces the flat default; a hedge doubles it; a
        # one-figure claim is exact without a hedge (window_for).
        threshold, info = window_for(spec, "claimed_literal", threshold, 1.0, fv, claimed=cv, rounding=0.0)
        stated_used = not info.get("literal_not_the_claim")
        said = lit
        mode = (None if not stated_used else "stated" if info.get("stated_window")
                else "one figure" if cv != 0.0 else None)
        inside = fv - threshold <= cv <= fv + threshold
        if not inside:
            # THE DOUBLES WOULD REFUTE IT (2026-12-03). The claim's own figures are settled on the exact forms first
            # (_within_exactly): right to them, the window is widened to admit the claim and the ordinary path
            # below reports it, as it does for a provable zero; wrong, it is refuted exactly as before. Only where
            # the exact forms cannot be asked is the claim held by the doubles' own rounding (base.held_to_rounding).
            # A one-figure claim has no figures to settle, and is asked at its own window (2026-12-04).
            settled = (_within_exactly(str(expr), spec.get("variables") or [], lit, bool(info.get("hedged")))
                       if stated_used and info.get("stated_window")
                       else _opened_again(str(expr), names, mode, said, False, rel_tol) if mode == "one figure"
                       else None)
            if settled:
                threshold, info = max(threshold, diff), dict(info, settled_exactly=True)
            elif settled is None:
                threshold, info = held_to_rounding(threshold, info, fv, cv)
        data.update(info)
        data["stated_tolerance"] = threshold
    # THE DOUBLES' VERDICT IS OPENED AGAIN (2026-12-04). A claim with a literal that they would refute was asked just
    # above. Every other verdict is asked here: a claim they confirm, at any window, and a claim sent with no
    # literal that they refute. True of one they refute, the window is widened to admit it, as above; False of one
    # they confirm, it is refuted below, in place of the confirmation. None, and nothing changes.
    again = (_opened_again(str(expr), names, mode, said, bool(data.get("hedged")), rel_tol)
             if mode is not None and (inside or mode == "relative") else None)
    if again and not inside:
        threshold = max(threshold, diff)
        data["settled_exactly"] = True
        if "stated_tolerance" in data:
            data["stated_tolerance"] = threshold
    asked = dict(data)
    # the band: the claim must lie in [computed − threshold, computed + threshold]
    bd = band(name, fv, cv, threshold, "value", data, fmt="{:.10g}")
    data = bd.data
    if bd.status == "ERROR":
        return bd
    if bd.passed and again is False:
        return _refuted_exactly(name, expr, names, mode, said, asked.get("stated_sigfigs"), fv, rel_tol, asked)
    if bd.passed:
        # EXPLAIN WHY IT IS WHAT IT IS (2026-10-09): a certification must say whether the claim is EXACT or only
        # correct to the precision stated. A bare "holds" on "sqrt(150) is 12" reads as an equality; it is not
        # (sqrt(150) = 12.2474). So when the claim holds only through the stated-precision window, the verdict names
        # it an APPROXIMATION and gives the exact value, so no reader mistakes "to 2 s.f." for "equals".
        exact = diff <= strict_threshold
        value = f"{fv:.10g}"
        if data.get("settled_exactly"):
            # Settled on the exact forms: the value shown is theirs (the doubles' may be the rounding of a sum that
            # cancels), and whether the claim is that value or an approximation to it is asked of them too.
            shown, same = _exact_text(str(expr), names), _close_exactly(str(expr), names, said, rel_tol)
            if shown is not None:
                value = data["exact_value"] = shown
            if same is not None:
                exact = same
        data["exact"] = bool(exact)
        if stated_used and not exact:
            sig = data.get("stated_sigfigs")
            data["approximation"] = True
            return confirm(name, f"{expr} = {value}, and your '{lit}' is correct to the {sig} significant "
                                 f"figure(s) you wrote — but it is an APPROXIMATION, not exact: the exact value is "
                                 f"{value}, not {cv}.", data)
        if stated_used and data.get("settled_exactly"):
            return confirm(name, f"{expr} = {value}; the claim {lit} is right to the "
                                 f"{data.get('stated_sigfigs')} significant figure(s) it states. The doubles could "
                                 f"not tell at that depth, so it was settled on the exact forms, at 60 digits.", data)
        if data.get("settled_exactly"):
            return confirm(name, f"{expr} = {value} on the exact forms, at 60 digits, and the claim {said} is "
                                 f"within {rel_tol:.0e} of that. The doubles give {fv!r}, which loses the value to "
                                 f"their own rounding.", data)
        if stated_used and data.get("rounding_allowance"):
            # Held only by the engine's own rounding (base.held_to_rounding): it is not called exact, and it is
            # not said to be right to every figure stated, because the doubles here cannot tell.
            data["exact"] = False
            data["within_rounding"] = True
            return confirm(name, f"{expr} = {fv:.10g}; the claim {cv} is outside the window its "
                                 f"{data.get('stated_sigfigs')} stated figure(s) earn by less than the engine's own "
                                 f"rounding (±{data['rounding_allowance']:.3g}), so it is held, and not checked "
                                 f"more closely than that.", data)
        if stated_used:
            return confirm(name, f"{expr} = {fv:.10g} — the claim {cv} is exact (to the "
                                 f"{data.get('stated_sigfigs')} significant figure(s) stated).", data)
        if not exact:
            data["approximation"] = True
            return confirm(name, f"{expr} = {fv:.10g}, which the claim {cv} matches within {rel_tol:.0e} "
                                 f"(display rounding; the exact value is {fv:.10g}).", data)
        return confirm(name, f"{expr} = {fv:.10g} — the claim {cv} is exact.", data)
    return mismatch(name, f"{expr} = {fv:.10g}, claimed {cv} — off by {diff:.4g}; {bd.detail}", data)


# The claims a number-theory spec can hold, each a value and its claimed answer. A spec holds one.
_NUMBER_CLAIMS = (("gcd", "claimed_gcd"), ("lcm", "claimed_lcm"), ("is_prime", "claimed_prime"),
                  ("factorial", "claimed_factorial"), ("binomial", "claimed_binomial"), ("modulo", "claimed_modulo"))
_MALFORMED_NUMBER = "malformed number-theory input"


def _claims_held(spec: Dict[str, Any]) -> list:
    """The claims a spec states: a value and its claimed answer, both there. A key alone claims nothing."""
    return [claim for claim in _NUMBER_CLAIMS if all(key in spec for key in claim)]


def _more_than_one_claim(name: str, held: list) -> VerifierResult:
    return error(name, f"{_MALFORMED_NUMBER}: a spec holds one claim, and this one holds {' and '.join(key for key, _ in held)}")


# _exact_integer and _claimed_integer, the one way a number-theory value is read, live in verifiers/_integer.py
# (THE RULE, run 2026-11-11-exact-integers), imported above unchanged: called with no field, as here, each refusal
# reads exactly as it read when they were defined in this module.


def _exact_integers(value, count: int = None) -> list:
    """A list of integers, of exactly count where the claim reads a pair. Iterating a text would read it digit by digit, a
    dict by its keys, and indexing a longer list would drop the rest, so none of them reaches _exact_integer."""
    if not isinstance(value, list) or count not in (None, len(value)):
        raise TypeError(f"expected a list{f' of exactly {count}' if count else ''}, got {_brief(value)}")
    return [_exact_integer(item) for item in value]


def verify_number_theory(spec: Dict[str, Any]) -> VerifierResult:
    """Number-theory claims — gcd, lcm, primality, factorial, binomial, modulo — checked exactly.
    Spec (any one): {"gcd": [12, 18], "claimed_gcd": 6} · {"lcm": [4, 6], "claimed_lcm": 12} ·
    {"is_prime": 17, "claimed_prime": true} · {"factorial": 5, "claimed_factorial": 120} ·
    {"binomial": [5, 2], "claimed_binomial": 10} · {"modulo": [17, 5], "claimed_modulo": 2}.
    Every value reads as the exact integer it writes, and a spec holds one claim. A spec holding generators or ring is a
    polynomial claim: see polynomial_claim."""
    name = "mathematics.number_theory"
    if "generators" in spec or "ring" in spec:
        return polynomial_claim(spec)
    if not _ensure_sympy():
        return na(name, "requires the optional math extra (sympy)")
    held = _claims_held(spec)
    if len(held) > 1:
        return _more_than_one_claim(name, held)
    from sympy import igcd, ilcm, isprime, factorial as _fact, binomial as _binom
    try:
        if "gcd" in spec and "claimed_gcd" in spec:
            a = _exact_integers(spec["gcd"])
            actual, claimed, label = igcd(*a), _claimed_integer(spec["claimed_gcd"]), f"gcd{tuple(a)}"
        elif "lcm" in spec and "claimed_lcm" in spec:
            a = _exact_integers(spec["lcm"])
            actual, claimed, label = ilcm(*a), _claimed_integer(spec["claimed_lcm"]), f"lcm{tuple(a)}"
        elif "is_prime" in spec and "claimed_prime" in spec:
            n, claimed = _exact_integer(spec["is_prime"]), spec["claimed_prime"]
            if not isinstance(claimed, bool):
                raise TypeError(f"claimed_prime must be a real boolean, got {_brief(claimed)}")
            actual, label = bool(isprime(n)), f"isprime({n})"
        elif "factorial" in spec and "claimed_factorial" in spec:
            n = _exact_integer(spec["factorial"])
            actual, claimed, label = _operator.index(_fact(n)), _claimed_integer(spec["claimed_factorial"]), f"{n}!"
        elif "binomial" in spec and "claimed_binomial" in spec:
            n, k = _exact_integers(spec["binomial"], 2)
            actual, claimed, label = _operator.index(_binom(n, k)), _claimed_integer(spec["claimed_binomial"]), f"C({n},{k})"
        elif "modulo" in spec and "claimed_modulo" in spec:
            a, m = _exact_integers(spec["modulo"], 2)
            actual, claimed, label = a % m, _claimed_integer(spec["claimed_modulo"]), f"{a} mod {m}"
        else:
            return na(name)
    except (TypeError, ValueError, IndexError) as e:
        return error(name, f"{_MALFORMED_NUMBER}: {e}")
    data = {"claim": label, "actual": actual, "claimed": claimed}
    if actual == claimed:
        return confirm(name, f"{label} = {actual}", data)
    return mismatch(name, f"{label} = {actual}, claimed {claimed}", data)


_POLYNOMIAL_RINGS = ("ZZ", "QQ")


def _polynomial_form(node, names) -> bool:
    """THE LIST of a polynomial text, on its syntax tree: a named generator, a number, a sign on what is here, a sum and a
    product of what is here, a division by what holds no generator, and a power to a whole number as written. It is a list
    of what may stand, because Poly takes what is no polynomial and hands back one, and the value cannot say so afterwards.
    A call is gone by then: Tuple(1, 2) would read as the coefficients of x + 2, Eq(x, 1) as x - 1, a matrix by its entries, and
    N(sqrt(2)) as a nearby rational. A division that cancels is gone too, so x/x would read as 1 and take its pole with it."""
    while isinstance(node, _ast.BinOp) and type(node.op) in _ARITHMETIC:     # along a flat chain, never down it
        if not _polynomial_form(node.right, () if isinstance(node.op, _ast.Div) else names):
            return False
        node = node.left
    if isinstance(node, _ast.BinOp):
        return (isinstance(node.op, _ast.Pow) and type(getattr(node.right, "value", None)) is int
                and _polynomial_form(node.left, names))
    if isinstance(node, _ast.UnaryOp):
        return isinstance(node.op, (_ast.USub, _ast.UAdd)) and _polynomial_form(node.operand, names)
    if isinstance(node, _ast.Name):
        return node.id in names
    return isinstance(node, _ast.Constant) and type(node.value) in (int, float)


def _polynomial_in(text, names: list, ring: str):
    """A text as a polynomial of the claim's ring in the claim's generators, or None where it is not one. The list is read
    before the text is, so nothing off it ever runs, and a call that would outlast the window is refused at once. Every name
    is a generator by then, so no symbol reaches a coefficient domain, and a fraction in ZZ is what Poly itself refuses."""
    if not isinstance(text, str):
        return None
    source = _normalise_expression(text, True)
    if len(source) > _MAX_EXPR_CHARS:
        return None
    try:
        tree = _ast.parse(source, mode="eval")
        _bound_tree(tree)
        if not _polynomial_form(tree.body, names):
            return None
        return _sp.Poly(_parse(text, names, rational=True), *map(Symbol, names), domain=ring)
    except Exception:       # a text no read could finish is no polynomial, whatever refused it
        return None


def _polynomial_fold(word: str, polys: list):
    """The gcd or lcm of polynomials of one ring, by Poly's own two-argument function. sympy reaches an lcm by dividing by the
    gcd, so an lcm with a zero polynomial is answered here, and it is zero."""
    if word == "lcm":
        for poly in polys:
            if poly.is_zero:
                return poly
    return _functools.reduce(getattr(_sp.Poly, word), polys)


def _one_answer(one, other, ring: str) -> bool:
    """Whether two polynomials of one ring are the same answer: they differ by a unit, plus or minus one over ZZ and any
    nonzero rational over QQ. Zero is no unit's multiple of anything else, so zero equals only zero. No term order or
    generator order can move this, since both sides are read in the one order the claim stated."""
    if one.is_zero or other.is_zero:
        return one.is_zero and other.is_zero
    return one.monic() == other.monic() if ring == "QQ" else one == other or one == -other


def _all_generators(names: list) -> bool:
    """Whether every name is an identifier the parser reads as that symbol and as nothing else, each once. So pi, I, oo, a
    function's name and x + 1 name no generator, no claim can read a constant as an indeterminate, and no call runs here."""
    try:
        return (all(isinstance(n, str) and n.isidentifier() and _parse(n) == Symbol(n) for n in names)
                and len(set(names)) == len(names))
    except _PARSE_ERRORS:
        return False


def polynomial_claim(spec: Dict[str, Any]) -> VerifierResult:
    """A gcd or lcm of polynomials, read only in the ring and generators the claim states, so no answer rests on a generator
    order or a unit sympy picked. Spec: {"gcd": ["x**2 - 1", "x - 1"], "claimed_gcd": "x - 1", "generators": ["x"], "ring":
    "QQ"}, or lcm and claimed_lcm the same way, where ring is ZZ or QQ. Named so tools/unreached.py does not count it: no
    benchmark case reaches this mode. Everything it returns is plain data, so a cell sends no sympy value to the front."""
    name = "mathematics.polynomial"

    def refused(reason):
        return _refused(name, reason, "polynomial claim")

    if not _ensure_sympy():
        return refused("requires the optional math extra (sympy)")
    held = _claims_held(spec)
    if len(held) > 1:
        return _more_than_one_claim(name, held)
    word = held[0][0] if held else None
    if word not in ("gcd", "lcm"):
        return refused("state gcd or lcm as a list of two or more polynomial texts, with claimed_gcd or claimed_lcm as a text")
    texts, claimed = spec[word], spec[f"claimed_{word}"]
    if not isinstance(texts, list) or len(texts) < 2:
        return refused(f"state {word} as a list of two or more polynomial texts")
    names, ring = spec.get("generators"), spec.get("ring")
    if not isinstance(names, list) or not names or not _all_generators(names):
        return refused("state generators as a list of names, each once, each read as a symbol and nothing else")
    if not isinstance(ring, str) or ring not in _POLYNOMIAL_RINGS:
        return refused(f"state ring as 'ZZ' or 'QQ', the two this mode reads{f', not {_brief(ring)}' if ring is not None else ''}")
    over = f"{_brief(', '.join(names))} over {ring}"
    polys = []
    for text in (*texts, claimed):
        poly = _polynomial_in(text, names, ring)
        if poly is None:
            return refused(f"{_brief(text)} is no polynomial in {over}. Write it with coefficients in the ring by sums, products, "
                           f"powers to a whole number and division by a number, and name every symbol in generators")
        polys.append(poly)
    actual = _polynomial_fold(word, polys[:-1])
    label = f"{word} in {ring}[{', '.join(names)}] of {'; '.join(texts)}"
    data = {"claim": label, "actual": str(actual.as_expr()), "claimed": claimed, "ring": ring, "generators": list(names)}
    if _one_answer(actual, polys[-1], ring):
        return confirm(name, f"{label} = {data['actual']}, which the claim {claimed} is up to a unit of {ring}", data)
    return mismatch(name, f"{label} = {data['actual']}, and the claim {claimed} differs from it by no unit of {ring}", data)


def verify_system(spec: Dict[str, Any]) -> VerifierResult:
    """A claimed solution to a SYSTEM of equations — verified by substitution (each equation must
    hold), so no solver ambiguity and no false positive. Spec: {"equations": ["x + y = 3",
    "x - y = 1"], "variables": ["x", "y"], "claimed_solution": {"x": 2, "y": 1}}."""
    name = "mathematics.system"
    if not _ensure_sympy():
        return na(name, "requires the optional math extra (sympy)")
    eqs = spec.get("equations")
    claimed = spec.get("claimed_solution")
    var_names = spec.get("variables") or (list(claimed.keys()) if isinstance(claimed, dict) else [])
    if not eqs or not isinstance(claimed, dict):
        return na(name)
    try:
        subs = {Symbol(k): _parse(str(v), var_names, binders=1) for k, v in claimed.items()}
    except (UnboundRefused, BoundRefused) as e:
        return _refused(name, e)
    except _PARSE_ERRORS as e:
        return error(name, f"unparseable claimed value: {type(e).__name__}")
    failures = []
    unread = None       # read last: a system is false on any false equation, and a refusal must not hide one
    for eq in eqs:
        if "=" not in str(eq):
            return error(name, f"equation has no '=': {eq!r}")
        lhs, rhs = str(eq).split("=", 1)
        try:
            if simplify((_parse(lhs, var_names, binders=1) - _parse(rhs, var_names, binders=1)).subs(subs)) != 0:
                failures.append(str(eq).strip())
        except (UnboundRefused, BoundRefused) as e:
            unread = e
        except _PARSE_ERRORS:
            return error(name, f"unparseable equation: {eq!r}")
    data = {"equations": [str(e).strip() for e in eqs], "claimed_solution": claimed}
    if failures:
        return mismatch(name, "solution fails: " + "; ".join(failures)[:200], data)
    if unread is not None:
        return _refused(name, unread)
    return confirm(name, f"claimed solution satisfies all {len(eqs)} equations", data)


_RULES = [
    (lambda mv: ("calc_steps" in mv or "solution_text" in mv), verify_calc_chain),
    (lambda mv: ("numeric_expr" in mv and "claimed_value" in mv), verify_numeric),
    (lambda mv: any(k in mv for k in ("gcd", "lcm", "is_prime", "factorial", "binomial", "modulo")), verify_number_theory),
    (lambda mv: ("equations" in mv and "claimed_solution" in mv), verify_system),
    (lambda mv: ("expr_a" in mv and "expr_b" in mv), verify_equality),
    (lambda mv: ("set_a" in mv and "set_b" in mv and "claimed_equal" in mv), verify_set_algebra),
    (lambda mv: ("function" in mv and "claimed_derivative" in mv), verify_derivative),
    (lambda mv: ("integrand" in mv and "claimed_antiderivative" in mv), verify_integral),
    (lambda mv: ("function" in mv and "point" in mv and "claimed_limit" in mv), verify_limit),
    (lambda mv: ("equation" in mv and "claimed_solutions" in mv), verify_solve),
    (lambda mv: ("lhs" in mv and "rhs" in mv and "op" in mv), verify_inequality),
]


GOLDEN_PACKET_KEY = "MATH_VERIFY"  # dispatch()-routed, so the auto-detector needs this named
GOLDEN_EXAMPLE = {"function": "x**2", "variable": "x", "claimed_derivative": "2*x"}  # d/dx x^2 = 2x


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    results = dispatch(packet, 'MATH_VERIFY', _RULES, domain='mathematics', none_reason='no MATH_VERIFY artifacts present')
    if any(r.status == "NOT_APPLICABLE" and r.detail.startswith(_REFUSAL) for r in results):
        # As in physics: a step's status drops NOT_APPLICABLE, so a passing check beside a refused text would read
        # the whole packet as HOLDS, and it goes. A MISMATCH or an error stands, so a refused text hides no false claim.
        return [r for r in results if r.status != "CONFIRMED"]
    return results


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "prove", "proof", "equation", "simplify", "identity", "expression", "derivative", "integral", "algebra",
    "fibonacci", "golden ratio", "square root", "to the power", "power of", "squared", "cubed", "percent",
    "percentage",
)
