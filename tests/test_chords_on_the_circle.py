"""Chords in the music domain: the chord a set of notes is, the notes two chords share, a triad after the three flips
P, L and R, and the fewest flips between two triads.

The truth here is worked apart from the checks. The checks reckon with a root and a table of steps above it. This file
counts keys round a circle of twelve, stacks a triad from its two thirds, and compares sets. A flip is found the long
way: of the twenty-four major and minor triads, the ones that share exactly two keys with a triad are its three flips,
told apart by the interval between the two keys kept (a fifth for P, a minor third for L, a major third for R). The
fewest flips is the shortest walk between two triads on that graph, by the plain all-pairs method, and the way a reply
gives is checked against every way of that length.
"""
from __future__ import annotations

import itertools
import math
import random

import pytest

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import music_theory as MU

CIRCLE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
OTHER_NAME = {"B#": "C", "Db": "C#", "Eb": "D#", "Fb": "E", "E#": "F", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B"}
SPELLINGS = {k: (name, *[o for o, same in OTHER_NAME.items() if same == name]) for k, name in enumerate(CIRCLE)}
SHOWN = ["C", "C#/Db", "D", "D#/Eb", "E", "F", "F#/Gb", "G", "G#/Ab", "A", "A#/Bb", "B"]
KINDS = ("major", "minor", "diminished", "augmented")
WORDS = {"major": ("major", "maj", ""), "minor": ("minor", "min", "m"), "diminished": ("diminished", "dim"),
         "augmented": ("augmented", "aug")}
THIRDS = {"major": (4, 3), "minor": (3, 4), "diminished": (3, 3), "augmented": (4, 4)}     # stacked, root upward
TWENTY_FOUR = [(root, kind) for kind in ("major", "minor") for root in range(12)]
EVERY_TRIAD = [(root, kind) for kind in KINDS for root in range(12)]
LETTER_BY_INTERVAL_KEPT = {5: "P", 3: "L", 4: "R"}          # the two keys kept are a fifth, a minor third, a major third
rng = random.Random(20261206)


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


# ── the truth, worked apart ─────────────────────────────────────────────────────────────────────────────────────
def key(note: str) -> int:
    name = note.rstrip("-0123456789")
    return CIRCLE.index(OTHER_NAME.get(name, name))


def triad(root: int, kind: str) -> frozenset:
    lower, upper = THIRDS[kind]
    third = (root + lower) % 12
    return frozenset((root, third, (third + upper) % 12))


def said(root: int, kind: str) -> str:
    return f"{SHOWN[root]} {kind}"


def apart(x: int, y: int) -> int:
    """Two keys' distance round the circle, the short way."""
    return min((x - y) % 12, (y - x) % 12)


def flips_of(t) -> dict:
    """The three flips of a major or minor triad, by letter: the triads that share exactly two of its keys."""
    mine, found = triad(*t), {}
    for u in TWENTY_FOUR:
        kept = mine & triad(*u)
        if len(kept) == 2:
            found[LETTER_BY_INTERVAL_KEPT[apart(*kept)]] = u
    assert sorted(found) == ["L", "P", "R"], (t, found)
    return found


FLIPS = {t: flips_of(t) for t in TWENTY_FOUR}


def walk(t, letters: str):
    for letter in letters:
        t = FLIPS[t][letter]
    return t


def _all_pairs() -> dict:
    far = {(a, b): 0 if a == b else 1 if b in FLIPS[a].values() else math.inf for a in TWENTY_FOUR for b in TWENTY_FOUR}
    for mid in TWENTY_FOUR:
        for a in TWENTY_FOUR:
            for b in TWENTY_FOUR:
                far[a, b] = min(far[a, b], far[a, mid] + far[mid, b])
    return far


FEWEST = _all_pairs()


def names(root: int, kind: str):
    """Every way this file writes a triad's name: each spelling of the root, each word for the kind, spaced and not."""
    for note in SPELLINGS[root]:
        for word in WORDS[kind]:
            yield note + word
            if word:
                yield f"{note} {word}"
                if word != "m":                       # a capital M is not read: only its case tells it from the minor
                    yield f"{note} {word.upper()}"
                    yield f"  {note} {word.capitalize()} "


def notes_of(keys, shuffle: bool = True) -> list:
    """Notes that fall on these keys: any spelling, any octave, any order, and sometimes one of them twice."""
    out = [rng.choice(SPELLINGS[k]) + rng.choice(("", "", "2", "4", "5", "-1")) for k in keys]
    if out and rng.random() < 0.3:
        out.append(rng.choice(SPELLINGS[rng.choice(sorted(keys))]) + "3")
    if shuffle:
        rng.shuffle(out)
    return out


def name_of(t) -> str:
    return rng.choice(list(names(*t)))


def through_the_engine(mv: dict) -> str:
    return verify_derivation([{"id": "s", "domain": "music_theory", "spec": {"MUS_VERIFY": mv}}])["verdict"]


READS = {"CONFIRMED": "HOLDS", "MISMATCH": "BROKEN", "ERROR": "SYSTEM_ERROR"}


def both(fn, mv: dict):
    """A check's own reply, having seen that the engine reads the same packet the same way."""
    r = fn(mv)
    assert through_the_engine(mv) == READS[r.status], (mv, r.status, r.detail)
    return r


# ── the model itself ────────────────────────────────────────────────────────────────────────────────────────────
def test_a_triad_is_three_keys_and_the_twenty_four_are_all_different():
    assert all(len(triad(*t)) == 3 for t in EVERY_TRIAD)
    assert len({triad(*t) for t in TWENTY_FOUR}) == 24
    assert len({triad(root, "diminished") for root in range(12)}) == 12
    assert len({triad(root, "augmented") for root in range(12)}) == 4          # four keys apart, three roots each
    assert triad(0, "major") == {key("C"), key("E"), key("G")} and triad(9, "minor") == {key("A"), key("C"), key("E")}
    assert triad(11, "diminished") == {key("B"), key("D"), key("F")}
    assert triad(0, "augmented") == {key("C"), key("E"), key("G#")}


@pytest.mark.parametrize("t", TWENTY_FOUR, ids=lambda t: said(*t))
def test_each_flip_keeps_two_keys_moves_one_changes_kind_and_undoes_itself(t):
    for letter, moved_by in (("P", 1), ("L", 1), ("R", 2)):
        u = FLIPS[t][letter]
        assert u[1] != t[1] and FLIPS[u][letter] == t
        (left,), (arrived,) = triad(*t) - triad(*u), triad(*u) - triad(*t)
        assert apart(left, arrived) == moved_by


def test_the_flips_everyone_knows():
    c, a_minor = (0, "major"), (9, "minor")
    assert FLIPS[c] == {"P": (0, "minor"), "L": (4, "minor"), "R": (9, "minor")}             # C minor, E minor, A minor
    assert FLIPS[a_minor] == {"P": (9, "major"), "L": (5, "major"), "R": (0, "major")}       # A major, F major, C major
    assert walk(c, "LR") == (7, "major") and walk(c, "RL") == (5, "major")                   # up a fifth, down a fifth


def test_no_two_triads_are_more_than_five_flips_apart():
    from_c = [sum(1 for t in TWENTY_FOUR if FEWEST[(0, "major"), t] == d) for d in range(7)]
    assert from_c == [1, 3, 6, 8, 5, 1, 0]
    assert max(FEWEST.values()) == 5
    for start in TWENTY_FOUR:
        assert sorted(FEWEST[start, t] for t in TWENTY_FOUR) == sorted(FEWEST[(0, "major"), t] for t in TWENTY_FOUR)


# ── the chord a set of notes is ─────────────────────────────────────────────────────────────────────────────────
NAMED = [
    (["C", "E", "G"], "C major", "CONFIRMED", "the notes fall on C, E, G, which is C major"),
    (["E4", "G4", "C5"], "C", "CONFIRMED", "the notes fall on C, E, G, which is C major"),
    (["G2", "C4", "E4", "G4", "C5"], "C maj", "CONFIRMED", "the notes fall on C, E, G, which is C major"),
    (["B#", "E", "G"], "C major", "CONFIRMED", "the notes fall on C, E, G, which is C major"),
    (["A", "C", "E"], "Am", "CONFIRMED", "the notes fall on A, C, E, which is A minor"),
    (["B", "D", "F"], "B dim", "CONFIRMED", "the notes fall on B, D, F, which is B diminished"),
    (["Db", "F", "Ab"], "C# major", "CONFIRMED", "the notes fall on C#/Db, F, G#/Ab, which is C#/Db major"),
    (["C", "E", "G#"], "C aug", "CONFIRMED", "the notes fall on C, E, G#/Ab, which is C augmented"),
    (["C", "E", "G#"], "E augmented", "CONFIRMED", "the notes fall on E, G#/Ab, C, which is E augmented"),
    (["C", "E", "G#"], "Ab aug", "CONFIRMED", "the notes fall on G#/Ab, C, E, which is G#/Ab augmented"),
    (["C", "E", "G"], "C minor", "MISMATCH", "the notes are C major (C, E, G); C minor is C, D#/Eb, G"),
    (["C", "E", "G"], "E minor", "MISMATCH", "the notes are C major (C, E, G); E minor is E, G, B"),
    (["A", "C", "E"], "C major", "MISMATCH", "the notes are A minor (A, C, E); C major is C, E, G"),
    (["C", "E", "G#"], "C major", "MISMATCH",
     "the notes are C augmented or E augmented or G#/Ab augmented (C, E, G#/Ab); C major is C, E, G"),
    (["C", "E", "G", "Bb"], "C major", "MISMATCH",
     "the notes are C, E, G, A#/Bb, which is no major, minor, diminished or augmented triad; C major is C, E, G"),
    (["C", "G"], "C major", "MISMATCH",
     "the notes are C, G, which is no major, minor, diminished or augmented triad; C major is C, E, G"),
    (["C"], "C", "MISMATCH",
     "the notes are C, which is no major, minor, diminished or augmented triad; C major is C, E, G"),
]


@pytest.mark.parametrize("notes, claimed, status, sentence", NAMED, ids=[f"{' '.join(n)} as {c}" for n, c, _, _ in NAMED])
def test_the_chords_everyone_knows(notes, claimed, status, sentence):
    r = both(MU.verify_chord_of_notes, {"chord_notes": notes, "claimed_chord": claimed})
    assert (r.status, r.detail) == (status, sentence)
    assert r.name == "music.chord_of_notes"


@pytest.mark.slow
def test_every_triad_under_every_name():
    """Each of the forty-eight triads, its notes written any way, against every name of every triad: confirmed when the
    name's keys are the notes' keys and refused otherwise. An augmented triad answers to three names."""
    asked = confirmed = 0
    for t in EVERY_TRIAD:
        for u in EVERY_TRIAD:
            for name in names(*u):
                r = MU.verify_chord_of_notes({"chord_notes": notes_of(triad(*t)), "claimed_chord": name})
                assert r.status == ("CONFIRMED" if triad(*t) == triad(*u) else "MISMATCH"), (t, name, r.detail)
                asked, confirmed = asked + 1, confirmed + (r.status == "CONFIRMED")
    assert asked > 20000 and confirmed > 600
    r = MU.verify_chord_of_notes({"chord_notes": ["C", "E", "G#"], "claimed_chord": "C aug"})
    assert r.data["actual_chord"] == ["C augmented", "E augmented", "G#/Ab augmented"]


def test_every_set_of_one_to_four_keys_against_every_triad():
    """A set of keys is a chord only when it is that chord's keys and no others: a note more or a note fewer is not."""
    asked = confirmed = 0
    for size in (1, 2, 3, 4):
        for keys in itertools.combinations(range(12), size):
            for u in EVERY_TRIAD:
                r = MU.verify_chord_of_notes({"chord_notes": notes_of(keys), "claimed_chord": name_of(u)})
                assert r.status == ("CONFIRMED" if frozenset(keys) == triad(*u) else "MISMATCH"), (keys, u, r.detail)
                asked, confirmed = asked + 1, confirmed + (r.status == "CONFIRMED")
    assert asked == (12 + 66 + 220 + 495) * 48 and confirmed == 48


def test_the_reply_says_what_the_notes_are_and_what_the_name_is():
    r = MU.verify_chord_of_notes({"chord_notes": ["E", "G", "B"], "claimed_chord": "G major"})
    assert r.data == {"notes_fall_on": "E, G, B", "actual_chord": ["E minor"], "claimed_chord": "G major",
                      "claimed_chord_notes": "G, B, D",
                      "rule": "judged by the keys the notes fall on, twelve to the octave: octave, order, doubling and "
                              "spelling (C# or Db) do not change a chord"}
    r = MU.verify_chord_of_notes({"chord_notes": ["C", "D", "E"], "claimed_chord": "C"})
    assert r.data["actual_chord"] == [] and r.data["notes_fall_on"] == "C, D, E"


# ── how a chord's name and its notes are read ───────────────────────────────────────────────────────────────────
def test_every_way_of_writing_a_name_is_read_as_that_triad():
    seen = 0
    for t in EVERY_TRIAD:
        for name in names(*t):
            assert MU._named_chord(name) == t, name
            r = MU.verify_chord_of_notes({"chord_notes": notes_of(triad(*t)), "claimed_chord": name})
            assert r.status == "CONFIRMED" and r.data["claimed_chord"] == said(*t), (name, r.detail)
            seen += 1
    assert seen > 400


UNREAD_NAMES = ["CM", "AM", "c major", "a minor", "am", "H major", "C major 7", "Cm7", "C7", "Csus4", "", "  ", "major",
                "minor", "m", "C#b", "C## major", "Cbb", "C mayor", "C major chord", "C-major", "C_major", "C♯ major",
                "C E G", "C,E,G", "Do major", "C maj.", "Cmi", "C M", "C+", "N", "#", "b"]


@pytest.mark.parametrize("name", UNREAD_NAMES)
def test_a_name_that_is_not_read_is_an_error_never_a_verdict(name):
    assert MU._named_chord(name) is None
    r = both(MU.verify_chord_of_notes, {"chord_notes": ["C", "E", "G"], "claimed_chord": name})
    assert r.status == "ERROR" and r.detail.startswith("claimed_chord must be a chord's name such as 'C major'")
    for fn, mv, field in (
            (MU.verify_notes_in_two_chords, {"chord_a": name, "chord_b": "C", "claimed_shared_notes": ["C"]}, "chord_a"),
            (MU.verify_notes_in_two_chords, {"chord_a": "C", "chord_b": name, "claimed_shared_notes": ["C"]}, "chord_b"),
            (MU.verify_number_of_notes_in_two_chords, {"chord_a": name, "chord_b": "C", "claimed_shared_count": 1}, "chord_a"),
            (MU.verify_number_of_notes_in_two_chords, {"chord_a": "C", "chord_b": name, "claimed_shared_count": 1}, "chord_b"),
            (MU.verify_chord_plr, {"chord": name, "flips": "P", "claimed_chord_after": "C minor"}, "chord"),
            (MU.verify_chord_plr, {"chord": "C", "flips": "P", "claimed_chord_after": name}, "claimed_chord_after"),
            (MU.verify_chord_to_chord_plr, {"chord_from": name, "chord_to": "C", "claimed_fewest_flips": 0}, "chord_from"),
            (MU.verify_chord_to_chord_plr, {"chord_from": "C", "chord_to": name, "claimed_fewest_flips": 0}, "chord_to")):
        r = both(fn, mv)
        assert r.status == "ERROR" and r.detail.startswith(f"{field} must be a chord's name such as 'C major'"), (mv, r.detail)
        assert r.detail.endswith(f"or a list of its notes such as ['C', 'E', 'G']: {name!r}")


NOT_NOTES = [[], "C E G", "C", ["c", "e", "g"], ["C", "E", "H"], ["C", "E", 7], ["C", None, "G"], ["C 4", "E", "G"],
             ["C4x", "E", "G"], ["C", ["E"], "G"], {"C": 1}, 60, 4.0, True, [""], ["C", "E", "G", "major"]]


@pytest.mark.parametrize("notes", NOT_NOTES, ids=repr)
def test_notes_that_are_not_read_are_an_error_never_a_verdict(notes):
    r = both(MU.verify_chord_of_notes, {"chord_notes": notes, "claimed_chord": "C major"})
    assert r.status == "ERROR"
    assert r.detail.startswith("chord_notes must be a list of one or more notes such as ['C', 'E', 'G']: ")
    if not isinstance(notes, str):                            # a text is a name wherever a chord may be named
        for fn, mv in ((MU.verify_number_of_notes_in_two_chords, {"chord_a": notes, "chord_b": "C", "claimed_shared_count": 1}),
                       (MU.verify_chord_plr, {"chord": notes, "flips": "P", "claimed_chord_after": "C minor"}),
                       (MU.verify_chord_to_chord_plr, {"chord_from": "C", "chord_to": notes, "claimed_fewest_flips": 0})):
            assert both(fn, mv).status == "ERROR", mv


def test_a_claimed_name_must_be_a_name():
    for claimed in (["C", "E", "G"], 0, 1.5, True, {"root": "C"}):
        r = both(MU.verify_chord_of_notes, {"chord_notes": ["C", "E", "G"], "claimed_chord": claimed})
        assert r.status == "ERROR" and r.detail.startswith("claimed_chord must be a chord's name"), claimed


def test_a_long_input_is_shown_short():
    r = MU.verify_chord_of_notes({"chord_notes": ["C", "E", "G"], "claimed_chord": "C" + " major" * 40})
    assert r.status == "ERROR" and r.detail.endswith("...") and len(r.detail) < 240
    r = MU.verify_chord_of_notes({"chord_notes": ["C", "E", "H"] * 40, "claimed_chord": "C"})
    assert r.status == "ERROR" and r.detail.endswith("...") and len(r.detail) < 160


def test_a_chord_may_be_a_tuple_of_notes_and_notes_may_carry_octaves():
    assert MU.verify_chord_of_notes({"chord_notes": ("C-1", "E0", "G12"), "claimed_chord": "C"}).status == "CONFIRMED"
    assert MU.verify_number_of_notes_in_two_chords({"chord_a": ("C", "E", "G"), "chord_b": ["A3", "C4", "E4"],
                                         "claimed_shared_count": 2}).status == "CONFIRMED"


# ── the notes two chords share ──────────────────────────────────────────────────────────────────────────────────
SHARED = [
    ("C major", "A minor", ["C", "E"], 2, "C major (C, E, G) and A minor (A, C, E) share C, E"),
    ("C major", "E minor", ["E", "G"], 2, "C major (C, E, G) and E minor (E, G, B) share E, G"),
    ("C major", "C minor", ["C", "G"], 2, "C major (C, E, G) and C minor (C, D#/Eb, G) share C, G"),
    ("C major", "G major", ["G"], 1, "C major (C, E, G) and G major (G, B, D) share G"),
    ("C major", "F major", ["C"], 1, "C major (C, E, G) and F major (F, A, C) share C"),
    ("C major", "E major", ["E"], 1, "C major (C, E, G) and E major (E, G#/Ab, B) share E"),
    ("C major", "D major", [], 0, "C major (C, E, G) and D major (D, F#/Gb, A) share no notes"),
    ("C major", "F# major", [], 0, "C major (C, E, G) and F#/Gb major (F#/Gb, A#/Bb, C#/Db) share no notes"),
    ("C major", "C", ["C", "E", "G"], 3, "C major (C, E, G) and C major (C, E, G) share C, E, G"),
    (["C", "E", "G", "Bb"], "E dim", ["E", "G", "Bb"], 3,
     "the notes C, E, G, A#/Bb and E diminished (E, G, A#/Bb) share E, G, A#/Bb"),
    (["C", "D", "E", "F", "G", "A", "B"], ["F#", "G#", "A#", "C#", "D#"], [], 0,
     "the notes C, D, E, F, G, A, B and the notes C#/Db, D#/Eb, F#/Gb, G#/Ab, A#/Bb share no notes"),
]


@pytest.mark.parametrize("first, second, shared, count, sentence", SHARED, ids=[f"{a} and {b}" for a, b, *_ in SHARED])
def test_the_notes_everyone_knows_two_chords_share(first, second, shared, count, sentence):
    r = both(MU.verify_notes_in_two_chords, {"chord_a": first, "chord_b": second, "claimed_shared_notes": shared})
    assert (r.status, r.detail) == ("CONFIRMED", sentence) and r.data["actual_shared_count"] == count
    r = both(MU.verify_number_of_notes_in_two_chords, {"chord_a": first, "chord_b": second, "claimed_shared_count": count})
    assert (r.status, r.detail) == ("CONFIRMED", f"{sentence}: shared_count = {count}; claim inside [{count}, {count}]")
    for wrong in (count + 1, count - 1):
        r = both(MU.verify_number_of_notes_in_two_chords, {"chord_a": first, "chord_b": second, "claimed_shared_count": wrong})
        assert r.status == "MISMATCH" and r.data["actual_shared_count"] == count
        assert r.detail.startswith(f"{sentence}: shared_count = {count}; claimed {wrong} is outside [{count}, {count}]")
    one_more = shared + [next(n for n in CIRCLE if key(n) not in {key(s) for s in shared})]
    r = both(MU.verify_notes_in_two_chords, {"chord_a": first, "chord_b": second, "claimed_shared_notes": one_more})
    assert r.status == "MISMATCH" and r.detail.startswith(sentence + "; the claim is ")
    assert r.data["actual_shared_count"] == count and r.data["actual_shared_notes"] == sentence.split(" share ")[1]


@pytest.mark.slow
def test_every_pair_of_triads_shares_what_their_keys_share():
    asked = 0
    for t in EVERY_TRIAD:
        for u in EVERY_TRIAD:
            shared = triad(*t) & triad(*u)
            given = {"chord_a": name_of(t) if rng.random() < 0.5 else notes_of(triad(*t)),
                     "chord_b": name_of(u) if rng.random() < 0.5 else notes_of(triad(*u))}
            assert MU.verify_notes_in_two_chords(dict(given, claimed_shared_notes=notes_of(shared))).status == "CONFIRMED"
            for k in range(12):                              # one key more, or one key fewer, is another claim
                wrong = shared ^ {k}
                r = MU.verify_notes_in_two_chords(dict(given, claimed_shared_notes=notes_of(wrong)))
                assert r.status == "MISMATCH", (t, u, wrong, r.detail)
            for count in range(5):
                r = MU.verify_number_of_notes_in_two_chords(dict(given, claimed_shared_count=count))
                assert r.status == ("CONFIRMED" if count == len(shared) else "MISMATCH"), (t, u, count, r.detail)
            asked += 1
    assert asked == 48 * 48


def test_any_two_sets_of_notes_share_what_their_keys_share():
    counts = set()
    for _ in range(1500):
        one = frozenset(rng.sample(range(12), rng.randint(1, 9)))
        other = frozenset(rng.sample(range(12), rng.randint(1, 9)))
        shared = one & other
        given = {"chord_a": notes_of(one), "chord_b": notes_of(other)}
        assert MU.verify_notes_in_two_chords(dict(given, claimed_shared_notes=notes_of(shared))).status == "CONFIRMED"
        assert MU.verify_number_of_notes_in_two_chords(dict(given, claimed_shared_count=len(shared))).status == "CONFIRMED"
        for wrong in (shared ^ {rng.randrange(12)}, one | other if one != other else frozenset(), one - other, other - one):
            if wrong != shared:
                r = MU.verify_notes_in_two_chords(dict(given, claimed_shared_notes=notes_of(wrong)))
                assert r.status == "MISMATCH", (one, other, wrong)
        for count in (len(shared) + 1, len(shared) - 1, len(one | other)):
            if count != len(shared):
                assert MU.verify_number_of_notes_in_two_chords(dict(given, claimed_shared_count=count)).status == "MISMATCH"
        counts.add(len(shared))
    assert counts >= set(range(7))


def test_two_triads_one_flip_apart_share_two_notes_and_no_others_do():
    """What the lattice of notes shows: two of the twenty-four lie side by side exactly when one flip joins them."""
    for t in TWENTY_FOUR:
        for u in TWENTY_FOUR:
            two = MU.verify_number_of_notes_in_two_chords({"chord_a": name_of(t), "chord_b": name_of(u), "claimed_shared_count": 2})
            one = MU.verify_chord_to_chord_plr({"chord_from": name_of(t), "chord_to": name_of(u), "claimed_fewest_flips": 1})
            assert (two.status == "CONFIRMED") == (one.status == "CONFIRMED") == (u in FLIPS[t].values())


def test_claimed_shared_notes_must_be_a_list_of_notes_and_may_be_empty():
    given = {"chord_a": "C major", "chord_b": "D major"}
    assert both(MU.verify_notes_in_two_chords, dict(given, claimed_shared_notes=[])).status == "CONFIRMED"
    assert both(MU.verify_notes_in_two_chords, dict(given, claimed_shared_notes=())).status == "CONFIRMED"
    assert both(MU.verify_notes_in_two_chords, dict(given, claimed_shared_notes=["C"])).status == "MISMATCH"
    for claimed in ("C", "none", "", 0, 2, False, ["H"], ["C", 4], {"C": 1}, "C major"):
        r = both(MU.verify_notes_in_two_chords, dict(given, claimed_shared_notes=claimed))
        assert r.status == "ERROR", claimed
        assert r.detail.startswith("claimed_shared_notes must be a list of notes such as ['C', 'E'], or [] for none: ")
    for empty in ([], ()):                                    # no notes are no chord
        r = both(MU.verify_notes_in_two_chords, {"chord_a": empty, "chord_b": "C", "claimed_shared_notes": []})
        assert r.status == "ERROR" and r.detail.startswith("chord_a must be a chord's name")


# ── a triad after the flips ─────────────────────────────────────────────────────────────────────────────────────
FLIPPED = [
    ("C major", "P", "C minor", "C major after P is C minor (C, D#/Eb, G)"),
    ("C major", "L", "E minor", "C major after L is E minor (E, G, B)"),
    ("C major", "R", "A minor", "C major after R is A minor (A, C, E)"),
    ("A minor", "P", "A major", "A minor after P is A major (A, C#/Db, E)"),
    ("A minor", "L", "F major", "A minor after L is F major (F, A, C)"),
    ("A minor", "R", "C major", "A minor after R is C major (C, E, G)"),
    ("C major", "LR", "G major", "C major after LR is G major (G, B, D)"),
    ("C major", "RL", "F major", "C major after RL is F major (F, A, C)"),
    ("C major", "PL", "Ab major", "C major after PL is G#/Ab major (G#/Ab, C, D#/Eb)"),
    ("C major", "PLP", "Ab minor", "C major after PLP is G#/Ab minor (G#/Ab, B, D#/Eb)"),
    ("C major", "LPL", "G# minor", "C major after LPL is G#/Ab minor (G#/Ab, B, D#/Eb)"),
    ("C major", "PRPR", "F# major", "C major after PRPR is F#/Gb major (F#/Gb, A#/Bb, C#/Db)"),
    ("C major", "LPR", "C# minor", "C major after LPR is C#/Db minor (C#/Db, E, G#/Ab)"),
    ("E minor", "PP", "E minor", "E minor after PP is E minor (E, G, B)"),
]


@pytest.mark.parametrize("chord, flips, after, sentence", FLIPPED, ids=[f"{c} {f}" for c, f, _, _ in FLIPPED])
def test_the_flips_everyone_knows_through_the_check(chord, flips, after, sentence):
    r = both(MU.verify_chord_plr, {"chord": chord, "flips": flips, "claimed_chord_after": after})
    assert (r.status, r.detail) == ("CONFIRMED", sentence) and r.name == "music.chord_plr"
    assert r.data["through"][0] == chord and len(r.data["through"]) == len(flips) + 1
    r = both(MU.verify_chord_plr, {"chord": chord, "flips": flips, "claimed_chord_after": "D major"})
    assert (r.status, r.detail) == ("MISMATCH", sentence + "; the claim is D major (D, F#/Gb, A)")


def test_every_triad_every_flip_against_every_chord():
    asked = confirmed = 0
    for t in TWENTY_FOUR:
        for letter in "PLR":
            for u in EVERY_TRIAD:
                given = {"chord": name_of(t) if rng.random() < 0.5 else notes_of(triad(*t)),
                         "flips": rng.choice((letter, letter.lower(), [letter], f" {letter} ")),
                         "claimed_chord_after": name_of(u) if rng.random() < 0.5 else notes_of(triad(*u))}
                r = MU.verify_chord_plr(given)
                assert r.status == ("CONFIRMED" if u == FLIPS[t][letter] else "MISMATCH"), (t, letter, u, r.detail)
                asked, confirmed = asked + 1, confirmed + (r.status == "CONFIRMED")
    assert asked == 24 * 3 * 48 and confirmed == 24 * 3


def test_flips_are_taken_in_the_order_written():
    order_matters = 0
    for _ in range(1500):
        t, letters = rng.choice(TWENTY_FOUR), "".join(rng.choice("PLR") for _ in range(rng.randint(1, 14)))
        end, backwards = walk(t, letters), walk(t, letters[::-1])
        written = rng.choice((letters, letters.lower(), list(letters), " ".join(letters), [letters[:3], letters[3:]]))
        r = MU.verify_chord_plr({"chord": name_of(t), "flips": written, "claimed_chord_after": name_of(end)})
        assert r.status == "CONFIRMED", (t, letters, r.detail)
        assert r.data["flips"] == letters and r.data["chord"] == said(*t)
        assert r.data["through"] == [said(*walk(t, letters[:n])) for n in range(len(letters) + 1)]
        for other in rng.sample(TWENTY_FOUR, 4) + [backwards]:
            r = MU.verify_chord_plr({"chord": name_of(t), "flips": letters, "claimed_chord_after": name_of(other)})
            assert r.status == ("CONFIRMED" if other == end else "MISMATCH"), (t, letters, other)
        order_matters += backwards != end
    assert order_matters > 300


@pytest.mark.parametrize("pair, times", [("PL", 3), ("PR", 4), ("LR", 12)])
def test_the_three_rounds_come_home_and_no_sooner(pair, times):
    """P and L round and round pass six chords, P and R eight, and L and R all twenty-four."""
    for t in TWENTY_FOUR:
        for n in range(1, times + 1):
            r = MU.verify_chord_plr({"chord": name_of(t), "flips": pair * n, "claimed_chord_after": name_of(t)})
            assert r.status == ("CONFIRMED" if n == times else "MISMATCH"), (t, pair, n)
    r = MU.verify_chord_plr({"chord": "C", "flips": pair * times, "claimed_chord_after": "C"})
    assert len(set(r.data["through"])) == 2 * times


def test_a_claimed_chord_after_may_be_any_chord_and_is_refused_when_it_is_another():
    for claimed in ("C dim", "C aug", ["C", "E", "G", "B"], ["C", "G"], ["C"], ["C", "Eb", "G", "Bb"], ["C", "Eb"]):
        r = both(MU.verify_chord_plr, {"chord": "C major", "flips": "P", "claimed_chord_after": claimed})
        assert r.status == "MISMATCH" and r.detail.startswith("C major after P is C minor (C, D#/Eb, G); the claim is ")
    r = MU.verify_chord_plr({"chord": "C major", "flips": "P", "claimed_chord_after": ["C", "G"]})
    assert r.detail.endswith("the claim is the notes C, G") and r.data["claimed_chord_after"] == "the notes C, G"
    r = MU.verify_chord_plr({"chord": ["G4", "C5", "Eb5"], "flips": "P", "claimed_chord_after": ["E", "C", "G"]})
    assert (r.status, r.detail) == ("CONFIRMED", "C minor after P is C major (C, E, G)")


NOT_MAJOR_OR_MINOR = [("B dim", "B diminished (B, D, F)"), ("C augmented", "C augmented or E augmented or G#/Ab augmented (C, E, G#/Ab)"),
                      (["C", "E", "G", "Bb"], "the notes C, E, G, A#/Bb"), (["C", "G"], "the notes C, G"), (["D"], "the notes D")]


@pytest.mark.parametrize("chord, shown", NOT_MAJOR_OR_MINOR, ids=[s for _, s in NOT_MAJOR_OR_MINOR])
def test_the_flips_act_on_major_and_minor_triads_and_say_so_of_anything_else(chord, shown):
    r = both(MU.verify_chord_plr, {"chord": chord, "flips": "P", "claimed_chord_after": "C minor"})
    assert (r.status, r.detail) == ("ERROR", f"the flips act on the major and minor triads, and chord is {shown}")
    r = both(MU.verify_chord_to_chord_plr, {"chord_from": chord, "chord_to": "C", "claimed_fewest_flips": 1})
    assert (r.status, r.detail) == ("ERROR", f"the flips act on the major and minor triads, and chord_from is {shown}")
    r = both(MU.verify_chord_to_chord_plr, {"chord_from": "C", "chord_to": chord, "claimed_fewest_flips": 1})
    assert (r.status, r.detail) == ("ERROR", f"the flips act on the major and minor triads, and chord_to is {shown}")


@pytest.mark.parametrize("flips", ["", " ", "X", "PLX", "P,L", "P-L", "PL.", "parallel", "1", [], ["P", 1], ["P", "Q"],
                                   ["P", None], 1, 1.0, True, {"P": 1}, "ПЛ"], ids=repr)
def test_flips_that_are_not_the_three_letters_are_an_error(flips):
    r = both(MU.verify_chord_plr, {"chord": "C major", "flips": flips, "claimed_chord_after": "C minor"})
    assert r.status == "ERROR"
    assert r.detail.startswith("flips must be one or more of the letters P, L and R, such as 'P' or 'PLR': ")


def test_a_hundred_flips_in_one_claim_and_no_more():
    assert MU._MOST_FLIPS == 100
    hundred = "".join(rng.choice("PLR") for _ in range(100))
    r = both(MU.verify_chord_plr, {"chord": "C", "flips": hundred, "claimed_chord_after": name_of(walk((0, "major"), hundred))})
    assert r.status == "CONFIRMED" and len(r.data["through"]) == 101
    for more in (hundred + "P", hundred * 30):
        r = both(MU.verify_chord_plr, {"chord": "C", "flips": more, "claimed_chord_after": "C"})
        assert (r.status, r.detail) == ("ERROR", f"flips may be at most 100 letters in one claim, and {len(more)} were given")


# ── the fewest flips between two triads ─────────────────────────────────────────────────────────────────────────
FAR = [
    ("C major", "C major", 0, "C major to C major: fewest_flips = 0; claim inside [0, 0]"),
    ("C major", "C minor", 1, "C major to C minor: fewest_flips = 1; claim inside [1, 1]; one way is P (C major, C minor)"),
    ("C major", "E minor", 1, "C major to E minor: fewest_flips = 1; claim inside [1, 1]; one way is L (C major, E minor)"),
    ("C major", "A minor", 1, "C major to A minor: fewest_flips = 1; claim inside [1, 1]; one way is R (C major, A minor)"),
    ("C major", "G major", 2,
     "C major to G major: fewest_flips = 2; claim inside [2, 2]; one way is LR (C major, E minor, G major)"),
    ("C major", "F major", 2,
     "C major to F major: fewest_flips = 2; claim inside [2, 2]; one way is RL (C major, A minor, F major)"),
    ("C major", "Ab minor", 3, "C major to G#/Ab minor: fewest_flips = 3; claim inside [3, 3]; one way is PLP "
                               "(C major, C minor, G#/Ab major, G#/Ab minor)"),
    ("C major", "F# major", 4, "C major to F#/Gb major: fewest_flips = 4; claim inside [4, 4]; one way is PRPR "
                               "(C major, C minor, D#/Eb major, D#/Eb minor, F#/Gb major)"),
    ("C major", "D major", 4, "C major to D major: fewest_flips = 4; claim inside [4, 4]; one way is LRLR "
                              "(C major, E minor, G major, B minor, D major)"),
]


@pytest.mark.parametrize("first, second, fewest, sentence", FAR, ids=[f"{a} to {b}" for a, b, _, _ in FAR])
def test_the_distances_everyone_knows(first, second, fewest, sentence):
    r = both(MU.verify_chord_to_chord_plr, {"chord_from": first, "chord_to": second, "claimed_fewest_flips": fewest})
    assert (r.status, r.detail) == ("CONFIRMED", sentence) and r.name == "music.chord_to_chord_plr"
    assert r.data["actual_fewest_flips"] == fewest == len(r.data["one_shortest_way"])
    for wrong in (fewest + 1, fewest - 1, fewest + 2):
        r = both(MU.verify_chord_to_chord_plr, {"chord_from": first, "chord_to": second, "claimed_fewest_flips": wrong})
        assert r.status == "MISMATCH" and f"claimed {wrong} is outside [{fewest}, {fewest}]" in r.detail


def test_the_one_chord_five_flips_from_c_major():
    """B flat minor, which shares no note with C major, is the only chord five flips off."""
    (furthest,) = [t for t in TWENTY_FOUR if FEWEST[(0, "major"), t] == 5]
    assert furthest == (key("Bb"), "minor") and not triad(*furthest) & triad(0, "major")
    r = both(MU.verify_chord_to_chord_plr, {"chord_from": "C major", "chord_to": "Bb minor", "claimed_fewest_flips": 5})
    assert r.status == "CONFIRMED" and r.data["chord_to"] == "A#/Bb minor" and len(r.data["through"]) == 6
    assert r.data["one_shortest_way"] == "PLRLR"
    assert both(MU.verify_chord_to_chord_plr, {"chord_from": "C major", "chord_to": ["Bb", "Db", "F"],
                                               "claimed_fewest_flips": 4}).status == "MISMATCH"


def test_every_pair_of_the_twenty_four():
    """The fewest flips is the shortest walk, the way given is one of that length that arrives, and of all such ways it
    is the first with P before L before R."""
    for t in TWENTY_FOUR:
        for u in TWENTY_FOUR:
            fewest = FEWEST[t, u]
            given = {"chord_from": name_of(t) if rng.random() < 0.5 else notes_of(triad(*t)),
                     "chord_to": name_of(u) if rng.random() < 0.5 else notes_of(triad(*u))}
            for claimed in range(8):
                r = MU.verify_chord_to_chord_plr(dict(given, claimed_fewest_flips=claimed))
                assert r.status == ("CONFIRMED" if claimed == fewest else "MISMATCH"), (t, u, claimed, r.detail)
            way = r.data["one_shortest_way"]
            arrive = ["".join(w) for w in itertools.product("PLR", repeat=fewest) if walk(t, "".join(w)) == u]
            assert way == arrive[0] and len(way) == fewest and walk(t, way) == u
            assert r.data["through"] == [said(*walk(t, way[:n])) for n in range(fewest + 1)]
            assert (r.data["chord_from"], r.data["chord_to"]) == (said(*t), said(*u))
            assert not any(walk(t, "".join(w)) == u for n in range(fewest) for w in itertools.product("PLR", repeat=n))


def test_the_way_given_passes_the_flip_check():
    for _ in range(300):
        t, u = rng.choice(TWENTY_FOUR), rng.choice(TWENTY_FOUR)
        r = MU.verify_chord_to_chord_plr({"chord_from": notes_of(triad(*t)), "chord_to": name_of(u),
                                          "claimed_fewest_flips": FEWEST[t, u]})
        assert r.status == "CONFIRMED"
        if t != u:
            again = MU.verify_chord_plr({"chord": name_of(t), "flips": r.data["one_shortest_way"],
                                          "claimed_chord_after": notes_of(triad(*u))})
            assert again.status == "CONFIRMED" and again.data["through"] == r.data["through"]
        else:
            assert r.data["one_shortest_way"] == "" and r.data["through"] == [said(*t)]


# ── a claimed count is read by the one rule ─────────────────────────────────────────────────────────────────────
COUNTS = [(MU.verify_number_of_notes_in_two_chords, {"chord_a": "C major", "chord_b": "A minor"}, "claimed_shared_count", 2),
          (MU.verify_chord_to_chord_plr, {"chord_from": "C major", "chord_to": "G major"}, "claimed_fewest_flips", 2)]


@pytest.mark.parametrize("fn, given, field, truth", COUNTS, ids=["shared_count", "fewest_flips"])
def test_a_count_claimed_as_a_number_a_text_or_a_fraction(fn, given, field, truth):
    for claimed in (truth, float(truth), str(truth), f" {truth} ", f"+{truth}"):
        assert both(fn, dict(given, **{field: claimed})).status == "CONFIRMED", claimed
    for claimed in (truth + 0.5, f"{truth}.5", truth - 1, -truth, truth + 1e-9, 1e300, str(truth + 1)):
        assert both(fn, dict(given, **{field: claimed})).status == "MISMATCH", claimed
    for claimed in (True, False, float("nan"), float("inf"), -float("inf"), "two", "", [truth], {"n": truth}, "1e400",
                    f"{truth}.0", f"{truth}e0"):             # a text is a whole number only when it is written as one
        r = both(fn, dict(given, **{field: claimed}))
        assert r.status == "ERROR" and r.detail.startswith(f"{field} is not a whole number: "), claimed


# ── what is asked, and what is not ──────────────────────────────────────────────────────────────────────────────
WHOLE = {
    MU.verify_chord_of_notes: {"chord_notes": ["C", "E", "G"], "claimed_chord": "C major"},
    MU.verify_notes_in_two_chords: {"chord_a": "C major", "chord_b": "A minor", "claimed_shared_notes": ["C", "E"]},
    MU.verify_number_of_notes_in_two_chords: {"chord_a": "C major", "chord_b": "A minor", "claimed_shared_count": 2},
    MU.verify_chord_plr: {"chord": "C major", "flips": "R", "claimed_chord_after": "A minor"},
    MU.verify_chord_to_chord_plr: {"chord_from": "C major", "chord_to": "A minor", "claimed_fewest_flips": 1},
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
    out = MU.run({"MUS_VERIFY": dict(every, note_a="C4", note_b="G4", claimed_semitones=7)})
    assert sorted(r.name for r in out) == sorted(["music.interval_semitones", *("music." + fn.__name__[7:] for fn in WHOLE)])
    assert {r.status for r in out} == {"CONFIRMED"}
    assert through_the_engine(every) == "HOLDS"
    assert through_the_engine(dict(every, claimed_fewest_flips=2)) == "BROKEN"


def test_fields_no_check_has_whole_are_declined_by_name():
    (r,) = MU.run({"MUS_VERIFY": {"chord": "C major", "flips": "P", "claimed_chord": "C minor"}})
    assert r.status == "NOT_APPLICABLE"
    assert r.detail == ("MUS_VERIFY is given, but no check here has every field it needs "
                        "(given: chord, claimed_chord, flips)")


def test_the_four_older_checks_answer_as_they_did():
    assert MU.verify_interval_semitones({"note_a": "C4", "note_b": "G4", "claimed_semitones": 7}).detail == \
        "C4 → G4: semitones = 7; claim inside [7, 7]"
    assert MU.verify_scale_membership({"key": "C", "note": "E", "claimed_in_scale": True}).status == "CONFIRMED"
    assert MU.verify_frequency_ratio({"freq_a": 440, "freq_b": 880, "claimed_interval": "octave"}).status == "CONFIRMED"
    assert MU.verify_equal_temperament_freq({"midi_note": 69, "claimed_frequency_hz": 440.0}).status == "CONFIRMED"
    assert [fn for _, fn in MU._RULES][4:9] == list(WHOLE)        # the five chord checks, after the four older
