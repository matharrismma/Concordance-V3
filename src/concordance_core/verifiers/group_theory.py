"""Group theory verifier: chains of symmetry moves in the cyclic and dihedral groups (pure stdlib).

  * group_theory.composition  the product of a word of moves equals the claimed element
  * group_theory.order        the order of an element (the least k > 0 with x^k = e)
  * group_theory.inverse      the claimed inverse y satisfies x·y = e
  * group_theory.commute      whether two elements commute (a·b = b·a)

GROUP_VERIFY shape (any subset; `group` is always required):
    {"group": "D4", "word": "r s r r", "claimed_product": "r s",
     "element": "r", "claimed_order": 4, "claimed_inverse": "r^3",
     "word_a": "r", "word_b": "s", "claimed_commute": false}

Groups (case ignored):
  * Z<n> or C<n>: the cyclic group of order n, written additively. An element is an integer (read mod n), or a
    word over the generator g: "g", "g^3", "g g g", "e". A list mixes both: [1, 0, 1, 1] in Z2 is a parity.
  * D<n>: the symmetries of a regular n-gon, order 2n (so D4 is the square's group, order 8). r is the turn by
    360/n degrees, s a flip; the one relation used is s·r = r^-1·s. A word is a string or list of moves:
    "r", "r^2", "r2", "r^-1", "s", "e". Every element has one normal form, r^k or r^k s with 0 <= k < n.

A word is read left to right as a product: "r s" is r·s. That is a statement about the group, not about
how the moves act on a picture, so it does not depend on a left/right action convention.

Every check is exact: the claim and the recomputed element are compared as elements, and a mismatch carries
the recomputed normal form, which is the counterexample.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Tuple

from .base import VerifierResult, confirm, dispatch, error, mismatch, na
from ._integer import _claimed_integer, _exact_bool, _exact_integer

MAX_N = 1_000_000          # the largest n accepted for Z<n> / D<n>
MAX_MOVES = 100_000        # the longest word read

_GROUP_RE = re.compile(r"^\s*([ZCD])\s*_?\s*(\d+)\s*$", re.IGNORECASE)
_TOKEN_RE = re.compile(r"([ersg]|-?\d+)(?:\^?(-?\d+))?", re.IGNORECASE)
_SEP_RE = re.compile(r"[\s,*·.∘]+")
_FORMS = "Z<n> or C<n> (cyclic, order n) or D<n> (dihedral, the n-gon's symmetries, order 2n), e.g. D4, Z2"

Element = Tuple[int, int]   # (k, j): r^k s^j in D<n>; (k, 0) is the residue k in Z<n>


class _Group:
    def __init__(self, kind: str, n: int) -> None:
        self.kind, self.n = kind, n

    @property
    def name(self) -> str:
        return f"{self.kind}{self.n}"

    @property
    def size(self) -> int:
        return self.n * (2 if self.kind == "D" else 1)

    def mul(self, a: Element, b: Element) -> Element:
        (ka, ja), (kb, jb) = a, b
        if self.kind == "Z":
            return ((ka + kb) % self.n, 0)
        # (r^a s^b)(r^c s^d) = r^(a + (-1)^b c) s^(b+d), from s r = r^-1 s
        return ((ka + (-kb if ja else kb)) % self.n, (ja + jb) % 2)

    def order(self, x: Element) -> int:
        k, j = x
        if j:
            return 2
        return self.n // math.gcd(self.n, k)

    def show(self, x: Element) -> str:
        k, j = x
        if self.kind == "Z":
            return str(k)
        r = "" if k == 0 else ("r" if k == 1 else f"r^{k}")
        if not j:
            return r or "e"
        return f"{r} s" if r else "s"

    def _move(self, tok: str, exp: int) -> Element:
        t = tok.lower()
        if t == "e":
            return (0, 0)
        if self.kind == "Z":
            if t == "g":
                return (exp % self.n, 0)
            if re.fullmatch(r"-?\d+", t):
                return (_exact_integer(t, tok) % self.n, 0)
        else:
            if t == "r":
                return (exp % self.n, 0)
            if t == "s":
                return (0, exp % 2)
        allowed = "g, an integer or e" if self.kind == "Z" else "r, s or e"
        raise ValueError(f"'{tok}' is not a move in {self.name} (use {allowed})")

    def read(self, word: Any, field: str) -> Element:
        """A word (string, integer or list of those) as one element."""
        items = word if isinstance(word, list) else [word]
        if len(items) > MAX_MOVES:
            raise ValueError(f"{field} has more than {MAX_MOVES} moves")
        x: Element = (0, 0)
        count = 0
        for item in items:
            if isinstance(item, bool) or item is None:
                raise ValueError(f"{field} holds {item!r}, which is not a move")
            if isinstance(item, int):
                if self.kind != "Z":
                    raise ValueError(f"{field} holds the integer {item}; a move in {self.name} is r, s or e")
                x = self.mul(x, (item % self.n, 0))
                count += 1
                continue
            if not isinstance(item, str):
                raise ValueError(f"{field} holds {item!r}, which is not a move")
            for part in _SEP_RE.split(item.strip()):
                if not part:
                    continue
                pos = 0
                while pos < len(part):
                    m = _TOKEN_RE.match(part, pos)
                    if not m or m.end() == pos:
                        raise ValueError(f"cannot read '{part[pos:]}' in {field} as a move of {self.name}")
                    tok, exp = m.group(1), m.group(2)
                    if exp is not None and re.fullmatch(r"-?\d+", tok):
                        raise ValueError(f"'{m.group(0)}' in {field}: an integer move takes no exponent")
                    x = self.mul(x, self._move(tok, 1 if exp is None else _exact_integer(exp, field)))
                    count += 1
                    if count > MAX_MOVES:
                        raise ValueError(f"{field} has more than {MAX_MOVES} moves")
                    pos = m.end()
        return x


def _group(spec: Dict[str, Any]) -> _Group:
    raw = spec.get("group")
    m = _GROUP_RE.match(raw) if isinstance(raw, str) else None
    if not m:
        raise ValueError(f"group {raw!r} is not one this check knows: use {_FORMS}")
    kind = "Z" if m.group(1).upper() in ("Z", "C") else "D"
    n = _exact_integer(m.group(2), "group")
    if n < 1 or n > MAX_N:
        raise ValueError(f"group {raw!r}: n must be between 1 and {MAX_N}")
    return _Group(kind, n)


def _rule(g: _Group) -> str:
    if g.kind == "Z":
        return f"{g.name}: integers mod {g.n} under addition"
    return f"{g.name}: r^{g.n} = s^2 = e, s r = r^-1 s; order {g.size}"


def verify_composition(spec: Dict[str, Any]) -> VerifierResult:
    name = "group_theory.composition"
    if spec.get("word") is None or spec.get("claimed_product") is None:
        return na(name)
    try:
        g = _group(spec)
        actual = g.read(spec.get("word"), "word")
        claimed = g.read(spec.get("claimed_product"), "claimed_product")
    except ValueError as e:
        return error(name, str(e))
    data = {"group": g.name, "actual": g.show(actual), "claimed": g.show(claimed), "rule": _rule(g)}
    if actual == claimed:
        return confirm(name, f"in {g.name} the word multiplies out to {g.show(actual)} (matches claim)", data)
    return mismatch(name, f"in {g.name} the word multiplies out to {g.show(actual)}, claimed {g.show(claimed)}", data)


def verify_order(spec: Dict[str, Any]) -> VerifierResult:
    name = "group_theory.order"
    if spec.get("element") is None or spec.get("claimed_order") is None:
        return na(name)
    try:
        g = _group(spec)
        x = g.read(spec.get("element"), "element")
        c = _claimed_integer(spec.get("claimed_order"), "claimed_order")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    actual = g.order(x)
    data = {"group": g.name, "element": g.show(x), "actual": actual, "claimed": c,
            "rule": "the least k > 0 with x^k = e; " + _rule(g)}
    if actual == c:
        return confirm(name, f"{g.show(x)} has order {actual} in {g.name} (matches claim)", data)
    return mismatch(name, f"{g.show(x)} has order {actual} in {g.name}, claimed {c}", data)


def verify_inverse(spec: Dict[str, Any]) -> VerifierResult:
    name = "group_theory.inverse"
    if spec.get("element") is None or spec.get("claimed_inverse") is None:
        return na(name)
    try:
        g = _group(spec)
        x = g.read(spec.get("element"), "element")
        y = g.read(spec.get("claimed_inverse"), "claimed_inverse")
    except ValueError as e:
        return error(name, str(e))
    xy = g.mul(x, y)
    actual = ((-x[0]) % g.n, 0) if not x[1] else x
    data = {"group": g.name, "element": g.show(x), "actual": g.show(actual), "claimed": g.show(y),
            "product": g.show(xy), "rule": "y is the inverse of x when x·y = e; " + _rule(g)}
    if xy == (0, 0):
        return confirm(name, f"{g.show(x)} · {g.show(y)} = e in {g.name} (matches claim)", data)
    return mismatch(name, f"{g.show(x)} · {g.show(y)} = {g.show(xy)} in {g.name}, not e; "
                          f"the inverse is {g.show(actual)}", data)


def verify_commute(spec: Dict[str, Any]) -> VerifierResult:
    name = "group_theory.commute"
    if spec.get("word_a") is None or spec.get("word_b") is None or spec.get("claimed_commute") is None:
        return na(name)
    try:
        g = _group(spec)
        a = g.read(spec.get("word_a"), "word_a")
        b = g.read(spec.get("word_b"), "word_b")
        c = _exact_bool(spec.get("claimed_commute"), "claimed_commute")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    ab, ba = g.mul(a, b), g.mul(b, a)
    actual = ab == ba
    data = {"group": g.name, "a": g.show(a), "b": g.show(b), "ab": g.show(ab), "ba": g.show(ba),
            "actual": actual, "claimed": c, "rule": "a and b commute when a·b = b·a; " + _rule(g)}
    said = "commute" if actual else "do not commute"
    if actual == c:
        return confirm(name, f"{g.show(a)} and {g.show(b)} {said} in {g.name} (matches claim)", data)
    return mismatch(name, f"{g.show(a)} and {g.show(b)} {said} in {g.name}: a·b = {g.show(ab)}, "
                          f"b·a = {g.show(ba)}; claimed {'they commute' if c else 'they do not'}", data)


_RULES = [
    (lambda cv: "group" in cv and "word" in cv and "claimed_product" in cv, verify_composition),
    (lambda cv: "group" in cv and "element" in cv and "claimed_order" in cv, verify_order),
    (lambda cv: "group" in cv and "element" in cv and "claimed_inverse" in cv, verify_inverse),
    (lambda cv: "group" in cv and all(k in cv for k in ("word_a", "word_b", "claimed_commute")), verify_commute),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, "GROUP_VERIFY", _RULES, domain="group_theory",
                    none_reason="no GROUP_VERIFY artifacts present")


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "dihedral", "dihedral group", "cyclic group", "symmetry group", "group element", "square symmetries",
    "rotation and reflection", "rotations and reflections", "reflection then rotation", "rotation then reflection",
    "commute", "commutes", "non-commuting", "element order", "inverse element", "group composition",
)
