"""THE WHOLE CLAUSE (audit.py). The plain-text logic reader takes the longest run of tokens it knows beside a
verdict or relation word. Where the clause held a connective it does not know, that run was only a piece of the
clause, and the piece was checked as if it were the whole: "P xor Q is equivalent to Q" was read as 'q' === 'q'
and held. These tests pin the rule that a claim is kept only when the piece that was read IS the clause.

The generated sentences come from formulas whose answers an oracle written in this file computes (its own
parser and truth table, standard precedence), so no expected value here is the engine's own. Runs with no corpus."""
from __future__ import annotations

import itertools
import os
import re
import tempfile

import pytest

TMP = tempfile.mkdtemp(prefix="nh-clause-")
os.environ.setdefault("CONCORDANCE_DATA_DIR", TMP)

from concordance_core.audit import audit, extract  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402

CFG = EngineConfig(skip_schema_validation=True)


def _audit(text: str) -> dict:
    return audit(text, CFG, seal=False, index=False, card=False)


def _v(text: str) -> str:
    return _audit(text)["verdict"]


def _logic_claims(text: str) -> list:
    return [s["claim"] for s in extract(text) if s["domain"] == "formal_logic"]


# ── the oracle: standard notation, standard precedence (not > and > or, xor > implies, to the right > iff) ──────
_TOK = re.compile(r"\s*([()¬∧∨→↔⊕]|[a-z])")


def _parse(s):
    toks, pos = _TOK.findall(s), 0
    assert "".join(toks) == re.sub(r"\s+", "", s), s

    def peek():
        return toks[pos] if pos < len(toks) else None

    def eat():
        nonlocal pos
        pos += 1
        return toks[pos - 1]

    def atom():
        t = eat()
        if t == "(":
            e = iff()
            assert eat() == ")"
            return e
        return ("v", t)

    def neg():
        if peek() == "¬":
            eat()
            return ("not", neg())
        return atom()

    def conj():
        left = neg()
        while peek() == "∧":
            eat()
            left = ("and", left, neg())
        return left

    def disj():
        left = conj()
        while peek() in ("∨", "⊕"):
            left = ("or" if eat() == "∨" else "xor", left, conj())
        return left

    def imp():
        left = disj()
        if peek() == "→":
            eat()
            return ("imp", left, imp())
        return left

    def iff():
        left = imp()
        while peek() == "↔":
            eat()
            left = ("iff", left, imp())
        return left

    e = iff()
    assert pos == len(toks), s
    return e


def _ev(e, env):
    if e[0] == "v":
        return env[e[1]]
    if e[0] == "not":
        return not _ev(e[1], env)
    a, b = _ev(e[1], env), _ev(e[2], env)
    return {"and": a and b, "or": a or b, "xor": a != b, "imp": (not a) or b, "iff": a == b}[e[0]]


def _names(e):
    return {e[1]} if e[0] == "v" else set().union(*(_names(x) for x in e[1:]))


def _kinds(e):
    return set() if e[0] == "v" else {e[0]}.union(*(_kinds(x) for x in e[1:]))


def _truth(kind, es):
    vs = sorted(set().union(*(_names(e) for e in es)))
    rows = [dict(zip(vs, c)) for c in itertools.product((False, True), repeat=len(vs))]
    if kind == "taut":
        return all(_ev(es[0], r) for r in rows)
    if kind == "contra":
        return not any(_ev(es[0], r) for r in rows)
    if kind == "sat":
        return any(_ev(es[0], r) for r in rows)
    if kind == "equiv":
        return all(_ev(es[0], r) == _ev(es[1], r) for r in rows)
    return all(_ev(es[1], r) or not _ev(es[0], r) for r in rows)                      # entail


def _render(e, style, top=True):
    """Every compound part below the top is parenthesised, so the sentence has one reading."""
    if e[0] == "v":
        return e[1].upper()
    if e[0] == "not":
        return style["not"] + _render(e[1], style, False)
    s = f"{_render(e[1], style, False)} {style[e[0]]} {_render(e[2], style, False)}"
    return s if top else f"({s})"


_WORDS = {"not": "not ", "and": "and", "or": "or", "imp": "implies", "iff": "if and only if", "xor": "xor"}
_STYLES = [
    _WORDS,
    dict(_WORDS, iff="iff"),
    {"not": "¬", "and": "∧", "or": "∨", "imp": "→", "iff": "↔", "xor": "⊕"},
    {"not": "~", "and": "&", "or": "|", "imp": "->", "iff": "<->", "xor": "^"},
    dict(_WORDS, **{"and": "∧"}),
    dict(_WORDS, **{"or": "∨"}),
    dict(_WORDS, **{"imp": "→"}),
]
_KNOWN = {"not", "and", "or", "imp"}
_FORMULAS = ["m∨¬m", "m∧¬m", "(m→n)∧m→n", "m→(n→m)", "(m∨n)∧¬m→n", "m∧n", "m⊕m", "m↔m", "(m↔n)∧m∧¬n", "m⊕n",
             "¬(m∧n)↔(¬m∨¬n)", "(m→n)↔(¬n→¬m)", "m∨n→m", "(m⊕n)↔(m↔n)"]
_EQUIV = [("m→n", "¬m∨n"), ("m↔n", "(m→n)∧(n→m)"), ("m⊕n", "¬(m↔n)"), ("m⊕n", "m∨n"), ("m↔n", "n"), ("m∧n", "n∧m"),
          ("m∨n", "n"), ("¬(m∨n)", "¬m∧¬n"), ("m→n", "n→m"), ("m", "m∧(n∨¬n)"), ("m", "m⊕n"), ("m", "m∧n")]
_ENTAIL = [("m∧n", "m"), ("m", "m∧n"), ("m↔n", "m→n"), ("m→n", "m↔n"), ("m⊕n", "m∨n"), ("m∨n", "m⊕n"), ("m", "m∨n"),
           ("m→n", "n")]
_FRAMES = {"taut": "{} is a tautology.", "contra": "{} is a contradiction.", "sat": "{} is satisfiable."}


def _generated():
    """text -> (is the sentence right, is every connective in it one the reader knows)."""
    out = {}
    for style in _STYLES:
        plain = all(style[k] == _WORDS[k] for k in _KNOWN)
        for f in _FORMULAS:
            e = _parse(f)
            for kind, frame in _FRAMES.items():
                out.setdefault(frame.format(_render(e, style)), (_truth(kind, [e]), plain and _kinds(e) <= _KNOWN))
        for kind, pairs, word in (("equiv", _EQUIV, "is equivalent to"), ("entail", _ENTAIL, "entails")):
            for a, b in pairs:
                ea, eb = _parse(a), _parse(b)
                out.setdefault(f"{_render(ea, style)} {word} {_render(eb, style)}.",
                               (_truth(kind, [ea, eb]), plain and (_kinds(ea) | _kinds(eb)) <= _KNOWN))
    return out


GENERATED = _generated()
READABLE = sorted(t for t, (_, plain) in GENERATED.items() if plain)
UNREADABLE = sorted(t for t, (_, plain) in GENERATED.items() if not plain)


def test_the_generated_set_is_the_size_the_changelog_states():
    assert (len(READABLE), len(UNREADABLE)) == (32, 226)
    assert {GENERATED[t][0] for t in READABLE} == {True, False}                       # right and wrong sentences both
    assert {GENERATED[t][0] for t in UNREADABLE} == {True, False}


@pytest.mark.parametrize("text", READABLE)
def test_a_clause_in_known_words_is_read_and_answered_rightly(text):
    assert _v(text) == ("HOLDS" if GENERATED[text][0] else "BROKEN")


@pytest.mark.parametrize("text", UNREADABLE)
def test_a_clause_with_an_unknown_connective_yields_no_logic_claim(text):
    assert _logic_claims(text) == []
    assert _v(text) == "NOTHING_TO_CHECK"


# ── the sentences the fault was found on (2026-12-03), each a piece once checked as the whole ────────────────
@pytest.mark.parametrize("text", [
    "P iff Q is equivalent to Q.",                       # each of these false sentences once read HOLDS
    "P xor Q is equivalent to Q.",
    "P ∨ Q is equivalent to Q.",
    "P → Q is equivalent to Q.",
    "P nor Q is equivalent to Q.",
    "Q xor (P or not P) is a tautology.",
    "P ∧ (Q or not Q) is a tautology.",
    "P ↔ not P is satisfiable.",
    "P nand P entails P.",
    "P → Q entails Q.",
    "P is equivalent to P xor Q.",
    "P is equivalent to P ∧ Q.",
    "P entails P ∧ Q.",
    "P if and only if Q is equivalent to Q.",
    "P ∨ ¬P is a tautology.",                            # each of these true sentences once read BROKEN
    "P xor P is a contradiction.",
    "P iff P is a tautology.",
    "P and Q is equivalent to Q ∧ P.",
    "Q is equivalent to Queens.",                        # the head once stopped inside a word: 'q' === 'q'
    "Plan B is a contradiction in terms.",               # an ordinary sentence once read as 'b' and BROKEN
])
def test_a_piece_is_never_checked_as_the_whole(text):
    assert _logic_claims(text) == []
    assert _v(text) == "NOTHING_TO_CHECK"


# ── left of the piece: nothing, or a lead-in from the closed list ────────────────────────────────────────────
@pytest.mark.parametrize("text,verdict", [
    ("P or not P is a tautology.", "HOLDS"),
    ("The formula P or not P is a tautology.", "HOLDS"),
    ("This statement P and not P is a contradiction.", "HOLDS"),
    ("Clearly, P and not P is a contradiction.", "HOLDS"),
    ("In classical logic, P or not P is a tautology.", "HOLDS"),
    ("Note that P implies Q is equivalent to not P or Q.", "HOLDS"),
    ("Claim: P implies Q is equivalent to not P or Q.", "HOLDS"),
    ("Therefore P or Q entails Q or P.", "HOLDS"),
    ("So P and not P is a tautology.", "BROKEN"),                                     # read, and it is false
    ("Thus P entails P and Q.", "BROKEN"),
])
def test_a_lead_in_from_the_list_does_not_stop_the_reading(text, verdict):
    assert _v(text) == verdict


@pytest.mark.parametrize("text", [
    "Necessarily P is equivalent to P.",                 # a word that changes the claim, and is not on the list
    "Possibly P is a tautology.",
    "Sometimes P or not P is a tautology.",
    "Whenever it rains P or not P is a tautology.",
])
def test_a_word_that_is_not_on_the_list_does(text):
    assert _logic_claims(text) == []


# ── right of a piece that ends in a formula ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text", [
    "P and Q is equivalent to Q and P.",
    "P and Q is equivalent to Q and P",
    "P and Q is equivalent to Q and P, as expected.",
    "P and Q is equivalent to Q and P in classical logic.",
    "P and Q entails P: the rule of simplification.",
])
def test_a_formula_may_be_followed_by_the_end_a_comma_a_colon_or_the_logic_named(text):
    assert _v(text) in ("HOLDS", "PARTIAL") and len(_logic_claims(text)) == 1


@pytest.mark.parametrize("text", [
    "P and Q is equivalent to Q and P as expected.",     # a word straight after the formula: it may be a connective
    "P and Q is equivalent to Q and P unless it rains.",
    "P entails P or Q, R.",                              # more of a formula after the comma
    "P or not P is a tautology and so is Q.",            # a second formula the piece does not hold
    "P or not P is a tautology (see Theorem B).",        # a letter that could be one: the price of the rule
    "P or not P is a tautology, and p ∧ q is not.",      # a symbol is formula material with no capital beside it
    "P or not P is a tautology, unlike p -> q.",
])
def test_anything_else_after_it_leaves_the_sentence_unread(text):
    assert _logic_claims(text) == []


# ── where a sentence ends ───────────────────────────────────────────────────────────────────────────────────
def test_two_sentences_are_two_claims():
    r = _audit("P or not P is a tautology. P and not P is a tautology.")
    assert (r["verdict"], r["held"], r["broken"]) == ("BROKEN", 1, 1)
    r = _audit("P and Q is equivalent to Q and P. P or not P is a tautology.")
    assert (r["verdict"], r["held"], r["broken"]) == ("HOLDS", 2, 0)


def test_a_new_list_item_and_a_blank_line_begin_a_sentence():
    r = _audit("1. P or not P is a tautology\n2. P and not P is a tautology")
    assert (r["held"], r["broken"]) == (1, 1)
    assert len(_logic_claims("- P or Q is satisfiable\n- P and Q is satisfiable")) == 2
    assert len(_logic_claims("Two facts\r\n\r\nP or Q is satisfiable\r\n\r\nP and Q is satisfiable")) == 2


@pytest.mark.parametrize("text", [
    "P xor\nQ is equivalent to Q.",                      # pasted text wraps: a line break alone ends nothing
    "P is equivalent to P\nxor Q.",
    "P or not P is a tautology\nand so is Q.",
    "P . Q is equivalent to Q.",                         # a full stop beside a bare formula is a connective
    "P is equivalent to P . Q",
    "P ; Q is equivalent to Q.",
    "P : Q is equivalent to Q.",
])
def test_a_line_break_or_a_stop_beside_a_bare_formula_ends_nothing(text):
    assert _logic_claims(text) == []


def test_two_logic_claims_in_one_sentence_are_both_left_unread():
    assert _logic_claims("P or not P is a tautology, but Q and not Q is a contradiction.") == []
    assert _logic_claims("P and Q entails P, while P entails P or Q.") == []


# ── a governed claim is still declined, not dropped ──────────────────────────────────────────────────────────
def test_a_governed_claim_is_still_declined_as_governed():
    r = _audit("It is not the case that P or not P is a tautology.")
    assert r["verdict"] == "INCOMPLETE"
    assert [(x["status"], x["governed_by"]) for x in r["results"]] == [("DECLINED", "not")]
    assert _logic_claims("It is not the case that P xor Q is equivalent to Q.") == []   # governed AND cut: unread


# ── the caller is told what was not read ─────────────────────────────────────────────────────────────────────
def test_the_note_names_the_sentence_and_the_way_in():
    r = _audit("P xor Q is equivalent to Q.")
    assert r["verdict"] == "NOTHING_TO_CHECK"
    assert "not read as logic: 'P xor Q is equivalent to Q'" in r["note"]
    assert "formal_logic" in r["note"] and "find_verifier" in r["note"]


def test_the_note_rides_beside_a_claim_that_was_checked():
    r = _audit("2 + 2 = 4. P xor Q is equivalent to Q.")
    assert r["verdict"] == "PARTIAL" and r["held"] == 1
    assert "not read as logic: 'P xor Q is equivalent to Q'" in r["note"]


@pytest.mark.parametrize("text", [
    "Plan B is a contradiction in terms.",
    "Q is equivalent to Queens.",
    "The total is 4; therefore the claim is valid",
    "P or not P is a tautology.",
    "It is not the case that P or not P is a tautology.",
])
def test_no_logic_note_where_nothing_of_a_formula_was_left_out(text):
    assert "not read as logic" not in _audit(text)["note"]
