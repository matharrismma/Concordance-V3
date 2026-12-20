"""Notes and chance in the music domain: the major keys a set of notes leaves, the bits a further note tells about the
key, and the notes that complete a chord inside a key.

The truth here is worked apart from the checks. The checks reckon with a first note and a table of steps above it, and
take a logarithm from a difference of two natural logarithms. This file walks each scale a tone or a semitone at a time
round a circle of twelve, finds the keys that hold a set of notes by asking each of the twelve, stacks a triad from its
two thirds, and takes the bits from the base-ten logarithm of the ratio at sixty figures. What a claim written in
figures earns is worked from its digits: half a unit in the last place stated, twice that after a hedge, and one figure
with no hedge judged exactly.
"""
from __future__ import annotations

import decimal
import itertools
import math
import random
import sys
from decimal import Decimal
from fractions import Fraction

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import music_theory as MU

CIRCLE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
OTHER_NAME = {"B#": "C", "Db": "C#", "Eb": "D#", "Fb": "E", "E#": "F", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B"}
SPELLINGS = {k: (name, *[o for o, same in OTHER_NAME.items() if same == name]) for k, name in enumerate(CIRCLE)}
SHOWN = ["C", "C#/Db", "D", "D#/Eb", "E", "F", "F#/Gb", "G", "G#/Ab", "A", "A#/Bb", "B"]
TONE, SEMITONE = 2, 1
WALK = {"major": (TONE, TONE, SEMITONE, TONE, TONE, TONE, SEMITONE),
        "minor": (TONE, SEMITONE, TONE, TONE, SEMITONE, TONE, TONE)}          # the natural minor
THIRDS = {"major": (4, 3), "minor": (3, 4), "diminished": (3, 3), "augmented": (4, 4)}     # stacked, root upward
EPS = Fraction(sys.float_info.epsilon)
STATED = ("stated_literal", "stated_sigfigs", "stated_window", "rule")
FIGURES = (1, 2, 3, 4, 6, 9, 12, 15, 17)
WANT = {"TRUE": "CONFIRMED", "FAR": "MISMATCH"}
READS = {"CONFIRMED": "HOLDS", "MISMATCH": "BROKEN", "ERROR": "SYSTEM_ERROR"}
rng = random.Random(61202612)


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


# ── the truth, worked apart ───────────────────────────────────────────────────────────────────────────────
def key(note: str) -> int:
    name = note.rstrip("-0123456789")
    return CIRCLE.index(OTHER_NAME.get(name, name))


def scale(first: int, kind: str = "major") -> frozenset:
    at, notes = first, []
    for step in WALK[kind]:
        notes.append(at % 12)
        at += step
    assert at == first + 12                                   # the walk comes back to its first note an octave up
    return frozenset(notes)


MAJOR = {first: scale(first) for first in range(12)}


def holding(keys) -> list:
    """The first notes of the major keys that hold every one of these."""
    return [first for first in range(12) if all(k in MAJOR[first] for k in keys)]


def triad(root: int, kind: str) -> frozenset:
    lower, upper = THIRDS[kind]
    third = (root + lower) % 12
    return frozenset((root, third, (third + upper) % 12))


TRIAD_NAMES: dict = {}
for _kind in THIRDS:
    for _root in range(12):
        TRIAD_NAMES.setdefault(triad(_root, _kind), []).append(f"{SHOWN[_root]} {_kind}")


def completing(given, first: int, kind: str) -> dict:
    """Each note that makes the notes given a triad lying wholly in the key, with the triad's names."""
    home, given = scale(first, kind), frozenset(given)
    return {n: TRIAD_NAMES[given | {n}] for n in range(12)
            if n not in given and given | {n} in TRIAD_NAMES and given | {n} <= home}


def bits(before: int, after: int) -> Fraction:
    """log2(before / after), to sixty figures, by the base-ten logarithm of the ratio."""
    if before == after:
        return Fraction(0)
    with decimal.localcontext() as c:
        c.prec = 60
        return Fraction((Decimal(before) / Decimal(after)).log10() / Decimal(2).log10())


def spelled(keys) -> str:
    return ", ".join(SHOWN[k] for k in sorted(keys)) or "no notes"


def notes_of(keys) -> list:
    """Notes that fall on these keys: any spelling, any octave, any order, and sometimes one of them twice."""
    out = [rng.choice(SPELLINGS[k]) + rng.choice(("", "", "2", "4", "5", "-1")) for k in keys]
    if out and rng.random() < 0.3:
        out.append(rng.choice(SPELLINGS[rng.choice(sorted(keys))]) + "3")
    rng.shuffle(out)
    return out


def plain(keys) -> list:
    return [CIRCLE[k] for k in sorted(keys)]


def through_the_engine(mv: dict) -> str:
    return verify_derivation([{"id": "s", "domain": "music_theory", "spec": {"MUS_VERIFY": mv}}])["verdict"]


def both(fn, mv: dict):
    """A check's own reply, having seen that the engine reads the same packet the same way."""
    r = fn(mv)
    assert through_the_engine(mv) == READS[r.status], (mv, r.status, r.detail)
    return r


EVERY_SET = [frozenset(s) for size in range(13) for s in itertools.combinations(range(12), size)]
REACHED = sorted({(len(holding(s)), len(holding(s | {n}))) for s in EVERY_SET for n in range(12) if holding(s)})


# ── the model itself ──────────────────────────────────────────────────────────────────────────────────
def test_twelve_major_keys_of_seven_notes_each_note_in_seven_of_them():
    assert all(len(notes) == 7 for notes in MAJOR.values()) and len(set(MAJOR.values())) == 12
    assert MAJOR[0] == {key(n) for n in "CDEFGAB"}
    assert all(len(holding([k])) == 7 for k in range(12))
    assert all(scale((first + 9) % 12, "minor") == MAJOR[first] for first in range(12))   # the minor key a third below
    assert len(EVERY_SET) == 2 ** 12 and holding(()) == list(range(12))


def test_how_many_keys_hold_two_notes_goes_by_the_interval_between_them():
    by_interval: dict = {}
    for a, b in itertools.combinations(range(12), 2):
        by_interval.setdefault(min((a - b) % 12, (b - a) % 12), set()).add(len(holding((a, b))))
    assert by_interval == {1: {2}, 2: {5}, 3: {4}, 4: {3}, 5: {6}, 6: {2}}   # the rare intervals are held by fewest
    assert not [pair for pair in itertools.combinations(range(12), 2) if len(holding(pair)) == 1]
    pinned = [s for s in itertools.combinations(sorted(MAJOR[0]), 3) if holding(s) == [0]]
    assert len(pinned) == 5 and all({key("F"), key("B")} <= set(s) for s in pinned)      # each holds the tritone


def test_the_counts_a_note_can_take_the_keys_between():
    assert REACHED == [(1, 0), (1, 1), (2, 0), (2, 1), (2, 2), (3, 0), (3, 1), (3, 2), (3, 3), (4, 0), (4, 1), (4, 2),
                       (4, 3), (4, 4), (5, 0), (5, 1), (5, 2), (5, 3), (5, 4), (5, 5), (6, 1), (6, 2), (6, 3), (6, 4),
                       (6, 5), (6, 6), (7, 2), (7, 3), (7, 4), (7, 5), (7, 6), (7, 7), (12, 7)]
    assert bits(12, 6) == 1 or abs(bits(12, 6) - 1) < Fraction(1, 10 ** 55)
    assert float(bits(3, 2)) == math.log2(1.5) and float(bits(3, 1)) == math.log2(3) and bits(5, 5) == 0
    assert abs(bits(12, 7) - Fraction(7776075786635520, 10 ** 16)) < Fraction(1, 10 ** 15)


def test_in_a_key_a_third_of_the_pairs_have_no_note_a_third_have_one_a_third_have_two():
    for first in range(12):
        for kind in WALK:
            made = [completing(pair, first, kind) for pair in itertools.combinations(sorted(scale(first, kind)), 2)]
            assert sorted(len(m) for m in made) == [0] * 7 + [1] * 7 + [2] * 7
            assert all(len(names) == 1 for m in made for names in m.values())    # no augmented triad lies in a key
    assert completing((key("C"), key("G")), 0, "major") == {key("E"): ["C major"]}
    assert completing((key("C"), key("E")), 0, "major") == {key("G"): ["C major"], key("A"): ["A minor"]}
    assert completing((key("B"), key("F")), 0, "major") == {key("D"): ["B diminished"]}
    assert completing((key("C"), key("D")), 0, "major") == {}


# ── the major keys that hold the notes ────────────────────────────────────────────────────────────────────
KEYS_ROWS = [
    (["C", "E", "G"], ["C", "F", "G"], "CONFIRMED", "the notes C, E, G lie in 3 of the 12 major keys: C, F, G"),
    (["G4", "E2", "C", "C5"], ["G major", "Fmaj", "C"], "CONFIRMED",
     "the notes C, E, G lie in 3 of the 12 major keys: C, F, G"),
    (["C", "E", "G"], ["C", "G"], "MISMATCH",
     "the notes C, E, G lie in 3 of the 12 major keys: C, F, G; the claim is C, G"),
    (["G", "B", "D", "F"], ["C"], "CONFIRMED", "the notes D, F, G, B lie in 1 of the 12 major keys: C"),
    (["B", "F"], ["C", "Gb"], "CONFIRMED", "the notes F, B lie in 2 of the 12 major keys: C, F#/Gb"),
    (["C"], ["C", "Db", "Eb", "F", "G", "Ab", "Bb"], "CONFIRMED",
     "the note C lies in 7 of the 12 major keys: C, C#/Db, D#/Eb, F, G, G#/Ab, A#/Bb"),
    (["C", "C#", "D"], [], "CONFIRMED", "the notes C, C#/Db, D lie in none of the 12 major keys"),
    (["C", "C#", "D"], ["C"], "MISMATCH", "the notes C, C#/Db, D lie in none of the 12 major keys; the claim is C"),
    ([], list(CIRCLE), "CONFIRMED",
     "with no notes given, all 12 major keys are left: C, C#/Db, D, D#/Eb, E, F, F#/Gb, G, G#/Ab, A, A#/Bb, B"),
    ([], [], "MISMATCH",
     "with no notes given, all 12 major keys are left: C, C#/Db, D, D#/Eb, E, F, F#/Gb, G, G#/Ab, A, A#/Bb, B; "
     "the claim is none"),
]


@pytest.mark.parametrize("notes, claimed, status, sentence", KEYS_ROWS, ids=[f"{' '.join(n) or 'none'} in {' '.join(c) or 'none'}" for n, c, _, _ in KEYS_ROWS])
def test_the_keys_that_hold_the_notes_named_rows(notes, claimed, status, sentence):
    r = both(MU.verify_keys_of_notes, {"notes": notes, "claimed_keys": claimed})
    assert (r.status, r.detail) == (status, sentence)
    assert r.data["actual_key_count"] == len(r.data["actual_keys"]) == len(holding({key(n) for n in notes}))
    assert r.data["claimed_keys"] == [SHOWN[k] for k in sorted({key(c.split()[0][:2].rstrip("m")) for c in claimed})]
    assert "three semitones below it" in r.data["rule"] and "twelve" in r.data["rule"]


def test_every_set_of_notes_against_the_keys_that_hold_it_and_every_list_one_key_off():
    confirmed = refused = 0
    for notes in EVERY_SET:
        held = set(holding(notes))
        r = MU.verify_keys_of_notes({"notes": plain(notes), "claimed_keys": plain(held)})
        assert r.status == "CONFIRMED" and r.data["actual_keys"] == [SHOWN[t] for t in sorted(held)], (notes, r.detail)
        confirmed += 1
        for off in range(12):
            r = MU.verify_keys_of_notes({"notes": plain(notes), "claimed_keys": plain(held ^ {off})})
            assert r.status == "MISMATCH", (notes, off, r.detail)
            refused += 1
        for count in (len(held), len(held) - 1, len(held) + 1):
            r = MU.verify_number_of_keys_of_notes({"notes": plain(notes), "claimed_key_count": count})
            assert r.status == ("CONFIRMED" if count == len(held) else "MISMATCH"), (notes, count, r.detail)
            assert r.data["actual_key_count"] == len(held) and r.data["actual_keys"] == [SHOWN[t] for t in sorted(held)]
    assert (confirmed, refused) == (2 ** 12, 12 * 2 ** 12)


def test_spelling_octave_order_and_doubling_do_not_change_the_keys():
    for _ in range(300):
        notes = frozenset(rng.sample(range(12), rng.randint(0, 7)))
        held = holding(notes)
        claimed = [rng.choice(SPELLINGS[t]) + rng.choice(("", " major", "maj", " MAJOR", " Major ")) for t in held]
        rng.shuffle(claimed)
        claimed += claimed[:1] if rng.random() < 0.3 else []
        assert both(MU.verify_keys_of_notes, {"notes": notes_of(notes), "claimed_keys": claimed}).status == "CONFIRMED"
        r = both(MU.verify_number_of_keys_of_notes, {"notes": notes_of(notes), "claimed_key_count": len(held)})
        assert r.status == "CONFIRMED"


def test_the_count_of_keys_says_which_they_are():
    r = both(MU.verify_number_of_keys_of_notes, {"notes": ["C", "E", "G"], "claimed_key_count": 3})
    assert r.detail == "the notes C, E, G lie in 3 of the 12 major keys: C, F, G: key_count = 3; claim inside [3, 3]"
    r = both(MU.verify_number_of_keys_of_notes, {"notes": ["C", "E", "G"], "claimed_key_count": 1})
    assert r.status == "MISMATCH" and r.detail.startswith("the notes C, E, G lie in 3 of the 12 major keys: C, F, G: ")
    assert r.data["counterexample"]["recomputed"] == 3
    assert both(MU.verify_number_of_keys_of_notes, {"notes": ["C", "C#", "D"], "claimed_key_count": 0}).status == "CONFIRMED"


NOT_NOTES = ["C E G", "CEG", {"C": 1}, 3, 0.5, True, ["C", 3], ["H"], ["C", ""], ["c"], [["C"]], ["C", None], "C"]
NOT_KEYS = ["C", "C F G", {"C": 1}, 3, True, ["C", 3], ["H"], ["A minor"], ["Am"], ["C4"], ["C dim"], ["C aug"],
            ["c"], ["C", None], [["C"]], ["C major scale"], ["CM"]]


@pytest.mark.parametrize("notes", NOT_NOTES, ids=repr)
def test_notes_that_are_not_read_get_an_error_and_never_a_verdict(notes):
    for fn, rest, lead in (
            (MU.verify_keys_of_notes, {"claimed_keys": ["C"]}, "notes must be a list of notes such as"),
            (MU.verify_number_of_keys_of_notes, {"claimed_key_count": 1}, "notes must be a list of notes such as"),
            (MU.verify_note_in_keys_of_notes, {"next_note": "C", "claimed_bits": 1},
             "notes must be a list of the notes heard such as")):
        r = both(fn, dict(rest, notes=notes))
        assert r.status == "ERROR" and r.detail.startswith(lead), (fn.__name__, r.detail)
    if notes != "C":                                           # one note in a list is a chord's worth of notes there
        r = both(MU.verify_notes_to_chord_in_key, {"chord_notes": notes, "key": "C", "claimed_completing_notes": []})
        assert r.status == "ERROR" and r.detail.startswith("chord_notes must be a list of one or more notes such as")
        r = both(MU.verify_notes_to_chord_in_key, {"chord_notes": ["C", "G"], "key": "C", "claimed_completing_notes": notes})
        assert r.status == "ERROR" and r.detail.startswith("claimed_completing_notes must be a list of notes such as")


@pytest.mark.parametrize("claimed", NOT_KEYS, ids=repr)
def test_keys_that_are_not_read_get_an_error_and_never_a_verdict(claimed):
    r = both(MU.verify_keys_of_notes, {"notes": ["C", "E", "G"], "claimed_keys": claimed})
    assert r.status == "ERROR" and r.detail.startswith("claimed_keys must be a list, each of them a major key by its first note")
    assert "a minor key has the notes of the major key three semitones above it" in r.detail


def test_no_notes_is_not_a_chord_to_complete():
    r = both(MU.verify_notes_to_chord_in_key, {"chord_notes": [], "key": "C", "claimed_completing_notes": []})
    assert r.status == "ERROR" and r.detail.startswith("chord_notes must be a list of one or more notes")


# ── a claimed count is read by the one rule ────────────────────────────────────────────────────────────────
def test_a_count_of_keys_claimed_as_a_number_a_text_or_a_fraction():
    given, field, truth = {"notes": ["C", "E", "G"]}, "claimed_key_count", 3
    fn = MU.verify_number_of_keys_of_notes
    for claimed in (truth, float(truth), str(truth), f" {truth} ", f"+{truth}"):
        assert both(fn, dict(given, **{field: claimed})).status == "CONFIRMED", claimed
    for claimed in (truth + 0.5, f"{truth}.5", truth - 1, -truth, truth + 1e-9, 1e300, str(truth + 1)):
        assert both(fn, dict(given, **{field: claimed})).status == "MISMATCH", claimed
    for claimed in (True, False, float("nan"), float("inf"), -float("inf"), "three", "", [truth], {"n": truth}, "1e400",
                    f"{truth}.0", f"{truth}e0"):             # a text is a whole number only when it is written as one
        r = both(fn, dict(given, **{field: claimed}))
        assert r.status == "ERROR" and r.detail.startswith(f"{field} is not a whole number: "), claimed


# ── what a further note tells ─────────────────────────────────────────────────────────────────────────
C_E_G = "the notes C, E, G lie in 3 of the 12 major keys: C, F, G"
BITS_ROWS = [
    (["C", "E", "G"], "F#", 1.585, "CONFIRMED",
     C_E_G + "; 1 of them holds F#/Gb as well (G): bits = 1.58496 bits; claim inside [1.58338, 1.58655]"),
    (["C", "E", "G"], "Bb", 1.585, "CONFIRMED",
     C_E_G + "; 1 of them holds A#/Bb as well (F): bits = 1.58496 bits; claim inside [1.58338, 1.58655]"),
    (["C", "E", "G"], "F", 0.585, "CONFIRMED",
     C_E_G + "; 2 of them hold F as well (C, F): bits = 0.584963 bits; claim inside [0.584378, 0.585548]"),
    (["C", "E", "G"], "B", 0.58, "MISMATCH",
     C_E_G + "; 2 of them hold B as well (C, G): bits = 0.584963 bits; claimed 0.58 is outside "
             "[0.584378, 0.585547] (off by -0.0049625)"),
    (["C", "E", "G"], "D", 0, "CONFIRMED", C_E_G + "; 3 of them hold D as well: bits = 0 bits; claim inside [0, 0]"),
    (["C", "E", "G"], "G3", 0.0, "CONFIRMED", C_E_G + "; 3 of them hold G as well: bits = 0 bits; claim inside [0, 0]"),
    (["F", "B"], "C", 1, "CONFIRMED",
     "the notes F, B lie in 2 of the 12 major keys: C, F#/Gb; 1 of them holds C as well (C): bits = 1 bits; "
     "claim inside [0.999, 1.001]"),
    (["C", "G"], "E", 1, "CONFIRMED",
     "the notes C, G lie in 6 of the 12 major keys: C, D#/Eb, F, G, G#/Ab, A#/Bb; 3 of them hold E as well (C, F, G): "
     "bits = 1 bits; claim inside [0.999, 1.001]"),
]


@pytest.mark.parametrize("notes, further, claimed, status, sentence", BITS_ROWS, ids=[f"{' '.join(n)} then {f}: {c}" for n, f, c, _, _ in BITS_ROWS])
def test_what_a_further_note_tells_named_rows(notes, further, claimed, status, sentence):
    r = both(MU.verify_note_in_keys_of_notes, {"notes": notes, "next_note": further, "claimed_bits": claimed})
    assert (r.status, r.detail) == (status, sentence)


def test_the_first_note_of_all_tells_seven_twelfths():
    r = both(MU.verify_note_in_keys_of_notes, {"notes": [], "next_note": "C", "claimed_bits": 0.7776})
    assert r.status == "CONFIRMED" and r.detail == (
        "with no notes given, all 12 major keys are left: C, C#/Db, D, D#/Eb, E, F, F#/Gb, G, G#/Ab, A, A#/Bb, B; "
        "7 of them hold C as well (C, C#/Db, D#/Eb, F, G, G#/Ab, A#/Bb): bits = 0.777608 bits; "
        "claim inside [0.77683, 0.778385]")
    assert r.data["share_of_keys"] == "7/12" and r.data["actual_bits"] == float(bits(12, 7))
    assert r.data["formula"] == "bits = log2(keys before / keys after)" and "equally likely" in r.data["counting_rule"]


def test_a_note_no_key_left_holds_and_notes_no_key_holds_are_errors_and_never_a_verdict():
    r = both(MU.verify_note_in_keys_of_notes, {"notes": ["C", "E", "G"], "next_note": "C#", "claimed_bits": 3})
    assert r.status == "ERROR" and r.detail == (
        C_E_G + ", and C#/Db is in none of them: no major key is left, which no count of bits measures")
    r = both(MU.verify_note_in_keys_of_notes, {"notes": ["C", "C#", "D"], "next_note": "E", "claimed_bits": 0})
    assert r.status == "ERROR" and r.detail == (
        "the notes C, C#/Db, D lie in none of the 12 major keys, so there is no key for a further note to tell of")


@pytest.mark.slow
def test_every_set_of_notes_heard_and_every_further_note():
    told = left_none = held_none = 0
    for heard in EVERY_SET:
        before = holding(heard)
        for note in range(12):
            after = holding(heard | {note})
            mv = {"notes": plain(heard), "next_note": CIRCLE[note], "claimed_bits": 1.0}
            if not before or not after:
                r = MU.verify_note_in_keys_of_notes(mv)
                assert r.status == "ERROR" and ("no major key is left" in r.detail) == bool(before), (heard, note, r.detail)
                left_none, held_none = left_none + bool(before), held_none + (not before)
                continue
            value = float(bits(len(before), len(after)))
            r = MU.verify_note_in_keys_of_notes(dict(mv, claimed_bits=value))
            assert r.status == "CONFIRMED" and r.data["actual_bits"] == value, (heard, note, r.detail)
            assert r.data["keys_before"] == [SHOWN[t] for t in before] and r.data["keys_after"] == [SHOWN[t] for t in after]
            assert r.data["share_of_keys"] == f"{len(after)}/{len(before)}"
            assert r.data["next_note"] == SHOWN[note] and r.data["notes_heard"] == spelled(heard)
            wrong = value + 0.01 if value else 0.01
            assert MU.verify_note_in_keys_of_notes(dict(mv, claimed_bits=wrong)).status == "MISMATCH", (heard, note)
            told += 1
    assert told + left_none + held_none == 12 * 2 ** 12 and told >= 2000 and left_none >= 1000 and held_none >= 30000


def test_a_note_heard_already_or_in_every_key_left_tells_nothing_and_only_nought_is_confirmed():
    for heard, note in ((["C", "E", "G"], "C"), (["C", "E", "G"], "A"), (["G", "B", "D", "F"], "E"), (["F", "B", "C"], "D")):
        mv = {"notes": heard, "next_note": note}
        for claimed in (0, 0.0, -0.0, "0", "0.0"):
            assert both(MU.verify_note_in_keys_of_notes, dict(mv, claimed_bits=claimed)).status == "CONFIRMED", claimed
        for claimed in (5e-324, 1e-300, 1e-12, -1e-12, 0.001, 1):                # nothing flat under the window
            assert both(MU.verify_note_in_keys_of_notes, dict(mv, claimed_bits=claimed)).status == "MISMATCH", claimed


def test_a_bare_number_is_judged_to_a_thousandth_of_the_larger_of_value_and_claim():
    seen = 0
    for before, after in REACHED:
        if after in (0, before):
            continue
        heard, note = next((s, n) for s in EVERY_SET for n in range(12)
                           if (len(holding(s)), len(holding(s | {n}))) == (before, after))
        v = bits(before, after)
        mv = {"notes": plain(heard), "next_note": CIRCLE[note]}
        for part, want in ((Fraction(5, 10 ** 4), "CONFIRMED"), (Fraction(-5, 10 ** 4), "CONFIRMED"),
                           (Fraction(2, 10 ** 3), "MISMATCH"), (Fraction(-2, 10 ** 3), "MISMATCH")):
            r = MU.verify_note_in_keys_of_notes(dict(mv, claimed_bits=float(v * (1 + part))))
            assert r.status == want, (before, after, part, r.detail)
            assert r.data["band"]["tolerance"] == 1e-3 * max(float(v), float(v * (1 + part)))
            assert not [k for k in r.data if k in STATED or k == "hedged"]
            seen += 1
    assert seen == 4 * 21                                      # twenty-one pairs of counts tell something


# ── a claim written in figures is judged to the figures it states ─────────────────────────────────────────────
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


def zone(gap, earned, allowed):
    """TRUE inside the window: must be confirmed. FAR outside it by more than twice the engine's own rounding: must be
    refused. NEAR between the two, where doubles cannot tell and either reply stands."""
    if gap <= earned:
        return "TRUE"
    return "FAR" if gap > (earned + 2 * allowed) * (1 + Fraction(1, 10 ** 9)) else "NEAR"


def told(before, after):
    """Notes heard and a further note that take the keys from one count to the other."""
    heard, note = next((s, n) for s in EVERY_SET for n in range(12)
                       if (len(holding(s)), len(holding(s | {n}))) == (before, after))
    return {"notes": plain(heard), "next_note": CIRCLE[note]}


def ask(mv, literal=None, hedged=None, claim=None, **more):
    spec = dict(mv, claimed_bits=float(literal) if claim is None else claim, **more)
    if literal is not None:
        spec["claimed_literal"] = literal
    if hedged is not None:
        spec["hedged"] = hedged
    return MU.verify_note_in_keys_of_notes(spec)


SOMETHING = [(b, a) for b, a in REACHED if a not in (0, b)]
F_AFTER_C_E_G = {"notes": ["C", "E", "G"], "next_note": "F"}             # three keys to two: 0.58496...
F_SHARP_AFTER = {"notes": ["C", "E", "G"], "next_note": "F#"}            # three keys to one: 1.58496...
LITERAL_ROWS = [
    (F_AFTER_C_E_G, "0.585", None, "CONFIRMED"), (F_AFTER_C_E_G, "0.58", None, "CONFIRMED"),
    (F_AFTER_C_E_G, "0.59", None, "MISMATCH"), (F_AFTER_C_E_G, "0.5850", None, "CONFIRMED"),
    (F_AFTER_C_E_G, "0.5849", None, "MISMATCH"), (F_AFTER_C_E_G, "0.5849", True, "CONFIRMED"),
    (F_AFTER_C_E_G, "0.6", None, "MISMATCH"), (F_AFTER_C_E_G, "0.6", True, "CONFIRMED"),
    (F_AFTER_C_E_G, "0.5", True, "MISMATCH"), (F_AFTER_C_E_G, "0.584962500721156", None, "CONFIRMED"),
    (F_AFTER_C_E_G, "0.584962500722", None, "MISMATCH"),
    (F_SHARP_AFTER, "1.585", None, "CONFIRMED"), (F_SHARP_AFTER, "1.58", None, "CONFIRMED"),
    (F_SHARP_AFTER, "1.59", None, "MISMATCH"), (F_SHARP_AFTER, "1.6", None, "CONFIRMED"),
    (F_SHARP_AFTER, "2", None, "MISMATCH"), (F_SHARP_AFTER, "2", True, "CONFIRMED"),
    (F_SHARP_AFTER, "1", True, "MISMATCH"),
    ({"notes": ["F", "B"], "next_note": "C"}, "1", None, "CONFIRMED"),
    ({"notes": ["F", "B"], "next_note": "C"}, "1.0", None, "CONFIRMED"),
    ({"notes": ["F", "B"], "next_note": "C"}, "1.000000", None, "CONFIRMED"),
    ({"notes": ["F", "B"], "next_note": "C"}, "1.1", None, "MISMATCH"),
    ({"notes": [], "next_note": "C"}, "0.778", None, "CONFIRMED"), ({"notes": [], "next_note": "C"}, "0.78", None, "CONFIRMED"),
    ({"notes": [], "next_note": "C"}, "0.777", None, "MISMATCH"), ({"notes": [], "next_note": "C"}, "0.8", True, "CONFIRMED"),
]


@pytest.mark.parametrize("mv, literal, hedged, want", LITERAL_ROWS, ids=[f"{' '.join(m['notes']) or 'none'} then {m['next_note']}: {'about ' if h else ''}{lit}" for m, lit, h, _ in LITERAL_ROWS])
def test_a_claim_sent_as_written_is_judged_to_the_figures_it_states(mv, literal, hedged, want):
    spec = dict(mv, claimed_bits=float(literal), claimed_literal=literal, **({"hedged": hedged} if hedged else {}))
    r = both(MU.verify_note_in_keys_of_notes, spec)
    assert r.status == want, r.detail
    assert r.data["stated_literal"] == literal and r.data["hedged"] is bool(hedged)
    assert r.data["stated_sigfigs"] == len(literal.replace(".", "").lstrip("0") or "0")


def test_every_claim_stated_in_figures_reads_as_the_truth_says():
    """The value written to 1 .. 17 figures, and that writing moved one and two units in its last place, each with a
    hedge and without. Inside what the figures earn: confirmed. Outside it by more than the engine's own rounding:
    refused."""
    wrong, asked = [], dict.fromkeys(("TRUE", "FAR", "NEAR"), 0)
    for before, after in SOMETHING:
        mv, v = told(before, after), bits(before, after)
        allowed = 8 * EPS * v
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
                    got = ask(mv, text(m, q), True if hedged else None)
                    if kind in WANT and got.status != WANT[kind]:
                        wrong.append((before, after, text(m, q), hedged, kind, got.status, got.detail))
    assert not wrong, (len(wrong), wrong[:4])
    assert asked["TRUE"] >= 300 and asked["FAR"] >= 900, asked


def test_the_value_written_to_any_number_of_figures_is_confirmed():
    count = 0
    for before, after in SOMETHING:
        mv, v = told(before, after), bits(before, after)
        for figures in FIGURES[1:]:
            m, q = written(v, figures)
            for hedged in (None, True):
                r = ask(mv, text(m, q), hedged)
                assert r.status == "CONFIRMED", (before, after, text(m, q), hedged, r.detail)
                count += 1
        m, q = written(v, 1)
        assert ask(mv, text(m, q), True).status == "CONFIRMED", (before, after, text(m, q))
        if abs(m * Fraction(10) ** q - v) * 10 ** 6 > abs(v):            # one figure does not write it
            assert ask(mv, text(m, q)).status == "MISMATCH", (before, after, text(m, q))
    assert count == 21 * 8 * 2


def test_against_nought_bits_only_a_claim_of_nought_is_confirmed_however_it_is_written():
    mv = {"notes": ["C", "E", "G"], "next_note": "D"}
    for literal, hedged, want in (("0", False, "CONFIRMED"), ("0.0", False, "CONFIRMED"), ("0.00", True, "CONFIRMED"),
                                  ("1e-9", False, "MISMATCH"), ("1e-9", True, "MISMATCH"), ("-1e-12", False, "MISMATCH"),
                                  ("5e-324", False, "MISMATCH"), ("5e-324", True, "MISMATCH"),
                                  ("0.1", True, "MISMATCH")):
        assert ask(mv, literal, True if hedged else None).status == want, (literal, hedged)


def test_more_figures_stated_is_a_narrower_window_and_the_record_says_what_was_earned():
    last = None
    for literal in ("0.58", "0.585", "0.5850", "0.584963", "0.584962501"):
        r = ask(F_AFTER_C_E_G, literal)
        assert r.status == "CONFIRMED" and all(k in r.data for k in STATED), literal
        assert r.data["stated_window"] == r.data["band"]["tolerance"] and (last is None or r.data["stated_window"] < last)
        last = r.data["stated_window"]
    r = ask(F_AFTER_C_E_G, "0.58")
    assert r.data["stated_sigfigs"] == 2 and r.data["stated_window"] == 0.005 and r.data["hedged"] is False
    assert r.detail.endswith("bits = 0.584963 bits; claim inside [0.579963, 0.589963]")
    r = ask(F_AFTER_C_E_G, "0.584962501")
    assert r.detail.endswith("bits = 0.584962500721156 bits; claim inside [0.584962500221156, 0.584962501221156]")
    r = ask(F_AFTER_C_E_G, "0.584963")                            # a window under a millionth is shown in every figure
    assert r.detail.endswith("bits = 0.584962500721156 bits; claim inside [0.584962000721156, 0.584963000721156]")
    r = ask(F_AFTER_C_E_G, "0.58496")
    assert r.detail.endswith("bits = 0.584963 bits; claim inside [0.584958, 0.584968]")


def test_a_literal_that_is_not_the_number_claimed_can_only_narrow():
    # Half a thousandth off the value: a bare number, it is confirmed. Beside a literal for some other number it keeps
    # that thousandth where the literal's figures would earn more, and is held to them where they earn less.
    seen = dict.fromkeys(("kept", "narrowed"), 0)
    for before, after in SOMETHING:
        mv, v = told(before, after), bits(before, after)
        claimed = float(v * (1 + Fraction(5, 10 ** 4)))
        c = Fraction(claimed)
        for figures in (2, 12):
            m, q = written(v, figures)
            stated, earned = window(v, m, q, False)
            if abs(stated - c) * 10 ** 6 <= abs(c):
                continue
            kind = zone(abs(c - v), min(Fraction(1, 1000) * max(v, c), earned), 8 * EPS * v)
            got = ask(mv, text(m, q), claim=claimed)
            if kind in WANT:
                assert got.status == WANT[kind], (before, after, text(m, q), got.detail)
                seen["kept" if kind == "TRUE" else "narrowed"] += 1
            assert got.data["literal_not_the_claim"] is True
            assert ask(mv, claim=claimed).status == "CONFIRMED"
    assert seen["kept"] >= 10 and seen["narrowed"] >= 10, seen
    r = ask(F_AFTER_C_E_G, "0.6", True, claim=0.59)             # "about 0.6" earns nothing for a claim of 0.59
    assert r.status == "MISMATCH" and r.data["literal_not_the_claim"] is True
    assert ask(F_AFTER_C_E_G, "0.6", True).status == "CONFIRMED"


def test_a_literal_that_cannot_be_read_holds_the_claim_to_the_value_itself():
    for unread in ("58%", "n/a", "a bit over a half"):
        assert ask(F_AFTER_C_E_G, unread, claim=0.585).status == "MISMATCH", unread       # confirmed as a bare number
        r = ask(F_AFTER_C_E_G, unread, claim=float(bits(3, 2)))
        assert r.status == "CONFIRMED" and r.data["stated_sigfigs"] is None, unread
    assert ask(F_AFTER_C_E_G, claim=0.585).status == "CONFIRMED"


def test_a_hedge_that_is_no_true_or_false_gets_an_error_and_never_a_verdict():
    assert ask(F_AFTER_C_E_G, "0.585").status == "CONFIRMED"
    for hedge in ("maybe", 1, 0, 2.0, [], {"about": True}):
        r = ask(F_AFTER_C_E_G, "0.585", hedge)
        assert r.status == "ERROR" and "hedged must be true or false" in r.detail, (hedge, r.detail)
    for hedge, read in ((True, True), (False, False), ("yes", True), ("no", False), ("true", True), ("False", False)):
        r = ask(F_AFTER_C_E_G, "0.585", hedge)
        assert r.status == "CONFIRMED" and r.data["hedged"] is read, hedge
    assert through_the_engine(dict(F_AFTER_C_E_G, claimed_bits=0.585, claimed_literal="0.585", hedged="maybe")) == "SYSTEM_ERROR"
    assert ask(F_AFTER_C_E_G, claim=0.585, hedged="maybe").status == "CONFIRMED"           # no literal: not read


def test_an_empty_literal_is_no_literal_and_the_reply_is_the_bare_one():
    for before, after in SOMETHING:
        mv, v = told(before, after), bits(before, after)
        for claim in (float(v), float(v * (1 + Fraction(3, 1000))), 0.0):
            bare = ask(mv, claim=claim)
            for same in (ask(mv, claim=claim, claimed_literal=""), ask(mv, claim=claim, claimed_literal=None),
                         ask(mv, claim=claim, hedged=True)):
                assert (same.status, same.detail, same.data) == (bare.status, bare.detail, bare.data)
            assert not [k for k in bare.data if k in STATED or k == "hedged"]


def test_the_bits_are_the_nearest_double_to_the_value_and_not_a_logarithm_of_a_rounded_ratio():
    # Seven keys to six: the ratio 7/6 is rounded before a double's logarithm sees it, and the result is three places
    # out in the last. The check works the logarithm to fifty figures, so a claim to seventeen meets the value.
    mv, v = told(7, 6), bits(7, 6)
    r = ask(mv, claim=float(v))
    assert r.data["actual_bits"] == float(v) == 0.22239242133644793 and math.log2(7 / 6) != float(v)
    assert ask(mv, "0.22239242133644793").status == "CONFIRMED"
    assert ask(mv, "0.2223924213364479").status == "CONFIRMED" and ask(mv, "0.222392421336449").status == "MISMATCH"
    for before, after in SOMETHING:
        assert ask(told(before, after), claim=1.0).data["actual_bits"] == float(bits(before, after)), (before, after)
    # NO STATED WINDOW REFUTES BELOW THE ARITHMETIC THAT CHECKS IT: fifteen figures with the last one wrong lie outside
    # their half unit by less than a double's own rounding, so the claim is held, and the reply says it was.
    r = ask(F_AFTER_C_E_G, "0.584962500721157")
    assert r.status == "CONFIRMED" and "allowed for the engine's own rounding, and not checked more closely" in r.detail
    assert r.data["band"]["rounding"] == r.data["rounding_allowance"] == 8 * sys.float_info.epsilon * float(bits(3, 2))
    r = ask(F_AFTER_C_E_G, "0.584962500721156")
    assert r.status == "CONFIRMED" and "rounding" not in r.detail and "rounding_allowance" not in r.data


NOT_A_NUMBER = [True, False, [1], {"bits": 1}, (1,), "one", "", " ", "1 bit", "0.585 bits", b"1", 10 ** 400, "0x1p0"]


@pytest.mark.parametrize("claimed", NOT_A_NUMBER, ids=lambda c: repr(c)[:20])
def test_bits_that_are_not_a_number_get_an_error_and_never_a_verdict(claimed):
    r = both(MU.verify_note_in_keys_of_notes, dict(F_AFTER_C_E_G, claimed_bits=claimed))
    assert r.status == "ERROR" and r.detail.startswith("claimed_bits must be a number"), r.detail


def test_bits_as_a_number_or_the_text_of_one_and_a_claim_that_is_not_finite_is_refused():
    for claimed in (0.585, "0.585", " 0.585 ", "5.85e-1", 585 / 1000):
        assert both(MU.verify_note_in_keys_of_notes, dict(F_AFTER_C_E_G, claimed_bits=claimed)).status == "CONFIRMED", claimed
    assert both(MU.verify_note_in_keys_of_notes, dict(F_SHARP_AFTER, claimed_bits=2)).status == "MISMATCH"
    for claimed in (float("inf"), -float("inf"), float("nan"), "inf", "nan", "1e400", -0.585, 1e300):
        r = both(MU.verify_note_in_keys_of_notes, dict(F_AFTER_C_E_G, claimed_bits=claimed))
        assert r.status == "MISMATCH", (claimed, r.detail)
        if claimed != "1e400":
            r = MU.verify_note_in_keys_of_notes(dict(F_AFTER_C_E_G, claimed_bits=claimed, claimed_literal=str(claimed)))
            assert r.status == "MISMATCH", (claimed, r.detail)


def test_figures_for_a_number_past_any_double_state_no_window_and_can_only_narrow():
    """The shared reader (base.stated_precision) gives no window to figures whose last place is past 1e308, so the
    claim beside them is judged as beside any literal that is not its own: exactly. The reader once raised on such
    figures, and this check answered with an error of its own."""
    exact = float(bits(3, 2))
    for literal in ("1e309", "1e400", "1.5e310", "0e400", "1e" + "9" * 5000, "1e-" + "9" * 5000):
        # a text of thousands of characters is turned away before any check is asked, so those two are asked here only
        asked = both if len(literal) < 100 else (lambda fn, mv: fn(mv))
        for more in ({}, {"hedged": True}):
            r = asked(MU.verify_note_in_keys_of_notes, dict(F_AFTER_C_E_G, claimed_bits=0.585, claimed_literal=literal, **more))
            assert r.status == "MISMATCH" and r.data["literal_not_the_claim"] is True, (literal, r.detail)
            assert r.data["stated_window"] == 0.0 and r.data["stated_sigfigs"] is None
            r = asked(MU.verify_note_in_keys_of_notes, dict(F_AFTER_C_E_G, claimed_bits=exact, claimed_literal=literal, **more))
            assert r.status == "CONFIRMED", (literal, r.detail)
    for claimed in (float("inf"), "1e400"):                    # a claim past a double beside its own figures: refused
        r = both(MU.verify_note_in_keys_of_notes, dict(F_AFTER_C_E_G, claimed_bits=claimed, claimed_literal="1e400"))
        assert r.status == "MISMATCH"
    r = MU.verify_note_in_keys_of_notes(dict(F_AFTER_C_E_G, claimed_bits=0.585, claimed_literal="9e307"))
    assert r.status == "MISMATCH" and r.data["literal_not_the_claim"] is True


@pytest.mark.parametrize("further", ["F sharp", "H", "", " ", "f", 5, 5.0, True, ["F"], {"note": "F"}, "F major", "F,G"], ids=repr)
def test_a_further_note_that_is_not_one_note_gets_an_error(further):
    r = both(MU.verify_note_in_keys_of_notes, {"notes": ["C", "E", "G"], "next_note": further, "claimed_bits": 1})
    assert r.status == "ERROR" and r.detail.startswith("next_note must be one note such as 'F', 'F#' or 'Bb': ")


# ── the notes that complete a chord inside a key ──────────────────────────────────────────────────────────
COMPLETE_ROWS = [
    (["C", "G"], "C", None, ["E"], "CONFIRMED", "in C major, the notes C, G are completed by E (C major)"),
    (["G3", "C5"], "C major", None, ["E2"], "CONFIRMED", "in C major, the notes C, G are completed by E (C major)"),
    (["C", "G"], "C", None, ["E", "Eb"], "MISMATCH",
     "in C major, the notes C, G are completed by E (C major); the claim is D#/Eb, E"),
    (["C", "G"], "C minor", None, ["Eb"], "CONFIRMED", "in C minor, the notes C, G are completed by D#/Eb (C minor)"),
    (["C", "E"], "C", None, ["G", "A"], "CONFIRMED",
     "in C major, the notes C, E are completed by G (C major), A (A minor)"),
    (["C", "E"], "C", None, ["G"], "MISMATCH",
     "in C major, the notes C, E are completed by G (C major), A (A minor); the claim is G"),
    (["B", "F"], "C", None, ["D"], "CONFIRMED", "in C major, the notes F, B are completed by D (B diminished)"),
    (["B", "D"], "A", "minor", ["G", "F"], "CONFIRMED",
     "in A minor, the notes D, B are completed by F (B diminished), G (G major)"),
    (["C", "D"], "C", None, [], "CONFIRMED",
     "in C major, no one note completes the notes C, D: no triad of the key holds both"),
    (["C", "D"], "C", None, ["G"], "MISMATCH",
     "in C major, no one note completes the notes C, D: no triad of the key holds both; the claim is G"),
    (["C", "Eb"], "C", None, [], "CONFIRMED",
     "in C major, no one note completes the notes C, D#/Eb: D#/Eb is not in C major"),
    (["C", "Eb"], "C", None, ["G"], "MISMATCH",
     "in C major, no one note completes the notes C, D#/Eb: D#/Eb is not in C major; the claim is G"),
    (["C#", "Eb"], "C", None, [], "CONFIRMED",
     "in C major, no one note completes the notes C#/Db, D#/Eb: C#/Db, D#/Eb are not in C major"),
    (["C"], "C", None, [], "CONFIRMED",
     "in C major, no one note completes the note C: a triad is three notes, so one more note completes only two, "
     "and 1 was given"),
    (["C", "E", "G"], "C", None, [], "CONFIRMED",
     "in C major, no one note completes the notes C, E, G: a triad is three notes, so one more note completes only "
     "two, and 3 were given"),
    (["C", "E", "G"], "C", None, ["B"], "MISMATCH",
     "in C major, no one note completes the notes C, E, G: a triad is three notes, so one more note completes only "
     "two, and 3 were given; the claim is B"),
]


@pytest.mark.parametrize("notes, home, mode, claimed, status, sentence", COMPLETE_ROWS, ids=[f"{' '.join(n)} in {k} {m or ''}: {' '.join(c) or 'none'}" for n, k, m, c, _, _ in COMPLETE_ROWS])
def test_the_notes_that_complete_a_chord_named_rows(notes, home, mode, claimed, status, sentence):
    mv = {"chord_notes": notes, "key": home, "claimed_completing_notes": claimed, **({"mode": mode} if mode else {})}
    r = both(MU.verify_notes_to_chord_in_key, mv)
    assert (r.status, r.detail) == (status, sentence)


def test_the_record_names_the_key_its_notes_and_the_chords_made():
    r = MU.verify_notes_to_chord_in_key({"chord_notes": ["E", "C"], "key": "A minor", "claimed_completing_notes": ["A", "G"]})
    assert r.status == "CONFIRMED" and r.data["key"] == "A minor" and r.data["key_notes"] == "A, B, C, D, E, F, G"
    assert r.data["chord_notes"] == "C, E" and r.data["actual_completing_notes"] == "G, A"
    assert r.data["chords_made"] == {"G": "C major", "A": "A minor"} and r.data["claimed_completing_notes"] == "G, A"
    assert "natural minor" in r.data["rule"]
    r = MU.verify_notes_to_chord_in_key({"chord_notes": ["C", "D"], "key": "C", "claimed_completing_notes": []})
    assert r.data["actual_completing_notes"] == "no notes" and r.data["chords_made"] == {}


def test_every_two_notes_in_every_key_against_the_notes_that_complete_them_and_every_list_one_note_off():
    confirmed = refused = 0
    for first in range(12):
        for kind in WALK:
            home = f"{rng.choice(SPELLINGS[first])} {kind}"
            for pair in itertools.combinations(range(12), 2):
                made = completing(pair, first, kind)
                mv = {"chord_notes": plain(pair), "key": home}
                r = MU.verify_notes_to_chord_in_key(dict(mv, claimed_completing_notes=plain(made)))
                assert r.status == "CONFIRMED", (home, pair, r.detail)
                assert r.data["chords_made"] == {SHOWN[n]: made[n][0] for n in sorted(made)}, (home, pair)
                confirmed += 1
                for off in range(12):
                    r = MU.verify_notes_to_chord_in_key(dict(mv, claimed_completing_notes=plain(set(made) ^ {off})))
                    assert r.status == "MISMATCH", (home, pair, off, r.detail)
                    assert r.data["actual_completing_notes"] == spelled(made), (home, pair, off)
                    assert r.data["claimed_completing_notes"] == spelled(set(made) ^ {off}), (home, pair, off)
                    refused += 1
    assert (confirmed, refused) == (24 * 66, 24 * 66 * 12)


def test_one_note_or_three_or_more_are_completed_by_none_in_every_key():
    for first in range(12):
        for kind in WALK:
            for size in (1, 3, 4):
                for given in rng.sample(list(itertools.combinations(range(12), size)), 12):
                    assert completing(given, first, kind) == {}
                    mv = {"chord_notes": notes_of(given), "key": f"{CIRCLE[first]} {kind}"}
                    assert MU.verify_notes_to_chord_in_key(dict(mv, claimed_completing_notes=[])).status == "CONFIRMED"
                    wrong = [CIRCLE[rng.randrange(12)]]
                    assert MU.verify_notes_to_chord_in_key(dict(mv, claimed_completing_notes=wrong)).status == "MISMATCH"


def test_a_minor_key_answers_as_the_major_key_a_third_above_it_does():
    for first in range(12):
        for pair in itertools.combinations(range(12), 2):
            minor = MU.verify_notes_to_chord_in_key({"chord_notes": plain(pair), "key": CIRCLE[(first + 9) % 12],
                                                     "mode": "minor", "claimed_completing_notes": []})
            major = MU.verify_notes_to_chord_in_key({"chord_notes": plain(pair), "key": CIRCLE[first],
                                                     "mode": "major", "claimed_completing_notes": []})
            assert (minor.status, minor.data["chords_made"]) == (major.status, major.data["chords_made"])


def test_spelling_octave_order_and_doubling_do_not_change_the_completing_notes():
    for _ in range(300):
        first, kind = rng.randrange(12), rng.choice(("major", "minor"))
        pair = rng.sample(sorted(scale(first, kind)), 2)
        made = completing(pair, first, kind)
        mv = {"chord_notes": notes_of(pair), "key": f"{rng.choice(SPELLINGS[first])} {kind}",
              "claimed_completing_notes": notes_of(made)}
        assert both(MU.verify_notes_to_chord_in_key, mv).status == "CONFIRMED", mv


KEY_READ = [("C", None, "C major"), ("C major", None, "C major"), ("Cmaj", None, "C major"), (" C MAJOR ", None, "C major"),
            ("A minor", None, "A minor"), ("Am", None, "A minor"), ("A min", None, "A minor"), ("Bb", None, "A#/Bb major"),
            ("F#m", None, "F#/Gb minor"), ("A", "minor", "A minor"), ("A", "natural_minor", "A minor"),
            ("A", " MINOR ", "A minor"), ("A", "major", "A major"), (" Db ", "Major", "C#/Db major")]
KEY_UNREAD = [("C dim", None, "key must be a major or minor key such as"), ("C aug", None, "key must be a major or minor key"),
              ("H", None, "key must be a major or minor key"), ("c", None, "key must be a major or minor key"),
              ("C4", None, "key must be a major or minor key"), ("CM", None, "key must be a major or minor key"),
              (3, None, "key must be a major or minor key"), (["C"], None, "key must be a major or minor key"),
              (True, None, "key must be a major or minor key"), ("", None, "key must be a major or minor key"),
              ("C", "dorian", "mode must be 'major' or 'minor' (the natural minor): 'dorian'"),
              ("C", "", "mode must be 'major' or 'minor'"), ("C", 3, "mode must be 'major' or 'minor'"),
              ("C", True, "mode must be 'major' or 'minor'"), ("C", ["minor"], "mode must be 'major' or 'minor'"),
              ("A minor", "minor", "with a mode, key must be the key's first note such as 'C', 'F#' or 'Bb': 'A minor'"),
              ("C major", "major", "with a mode, key must be the key's first note"),
              ("H", "major", "with a mode, key must be the key's first note"), (3, "major", "with a mode, key must be")]


@pytest.mark.parametrize("home, mode, read", KEY_READ, ids=[f"{k!r} {m!r}" for k, m, _ in KEY_READ])
def test_a_key_is_written_whole_or_as_its_first_note_with_a_mode(home, mode, read):
    mv = {"chord_notes": ["C", "E"], "key": home, "claimed_completing_notes": [], **({"mode": mode} if mode else {})}
    r = both(MU.verify_notes_to_chord_in_key, mv)
    assert r.status in ("CONFIRMED", "MISMATCH") and r.data["key"] == read


@pytest.mark.parametrize("home, mode, lead", KEY_UNREAD, ids=[f"{k!r} {m!r}" for k, m, _ in KEY_UNREAD])
def test_a_key_or_a_mode_that_is_not_read_gets_an_error_and_never_a_verdict(home, mode, lead):
    mv = {"chord_notes": ["C", "E"], "key": home, "claimed_completing_notes": ["G"], **({} if mode is None else {"mode": mode})}
    r = both(MU.verify_notes_to_chord_in_key, mv)
    assert r.status == "ERROR" and r.detail.startswith(lead), r.detail


# ── what is asked, and what is not ────────────────────────────────────────────────────────────────────
WHOLE = {
    MU.verify_keys_of_notes: {"notes": ["C", "E", "G"], "claimed_keys": ["C", "F", "G"]},
    MU.verify_number_of_keys_of_notes: {"notes": ["C", "E", "G"], "claimed_key_count": 3},
    MU.verify_note_in_keys_of_notes: {"notes": ["C", "E", "G"], "next_note": "F", "claimed_bits": 0.585},
    MU.verify_notes_to_chord_in_key: {"chord_notes": ["C", "G"], "key": "C", "claimed_completing_notes": ["E"]},
}


@pytest.mark.parametrize("fn", list(WHOLE), ids=lambda fn: fn.__name__)
def test_a_check_without_one_of_its_fields_does_not_apply(fn):
    whole = WHOLE[fn]
    assert fn(whole).status == "CONFIRMED" and fn(whole).name == "music." + fn.__name__[len("verify_"):]
    for field in whole:
        for gone in ({k: v for k, v in whole.items() if k != field}, dict(whole, **{field: None})):
            assert fn(gone).status == "NOT_APPLICABLE"
            out = MU.run({"MUS_VERIFY": gone})
            assert not any(r.name == fn(whole).name for r in out), (fn.__name__, field, [r.name for r in out])


def test_each_packet_reaches_its_own_check_and_no_other():
    for fn, whole in WHOLE.items():
        out = MU.run({"MUS_VERIFY": whole})
        assert [(r.name, r.status) for r in out] == [(fn(whole).name, "CONFIRMED")]
    every = {k: v for whole in WHOLE.values() for k, v in whole.items()}
    out = MU.run({"MUS_VERIFY": dict(every, note="E", claimed_in_scale=True)})
    assert sorted(r.name for r in out) == sorted(["music.scale_membership", *("music." + fn.__name__[7:] for fn in WHOLE)])
    assert {r.status for r in out} == {"CONFIRMED"}
    assert through_the_engine(every) == "HOLDS"
    assert through_the_engine(dict(every, claimed_key_count=2)) == "BROKEN"
    assert through_the_engine(dict(every, claimed_bits=0.5)) == "BROKEN"
    assert through_the_engine(dict(every, next_note="C#")) == "SYSTEM_ERROR"


def test_the_checks_before_these_are_where_they_were_and_answer_as_they_did():
    fns = [fn for _, fn in MU._RULES]
    assert fns[9:13] == list(WHOLE) and len(set(fns)) == len(fns)
    assert MU.verify_scale_membership({"key": "A", "mode": "minor", "note": "C", "claimed_in_scale": True}).status == "CONFIRMED"
    assert MU.verify_chord_of_notes({"chord_notes": ["C", "E", "G"], "claimed_chord": "C major"}).detail == \
        "the notes fall on C, E, G, which is C major"
    (r,) = MU.run({"MUS_VERIFY": {"notes": ["C"], "key": "C", "claimed_bits": 1}})
    assert r.status == "NOT_APPLICABLE" and r.detail == (
        "MUS_VERIFY is given, but no check here has every field it needs (given: claimed_bits, key, notes)")
