"""Music theory verifier (sits at the acoustics ↔ formal-reasoning seam).

Interval semitones, equal-temperament frequencies, scale membership.
Public-domain conventions (12-tone equal temperament, A4 = 440 Hz, the
canonical Western reference; major / minor scale formulas widely
documented).

Checks:
  * music.interval_semitones      — count of semitones between two notes
  * music.frequency_ratio         — interval ratio matches claimed (octave 2:1 etc.)
  * music.equal_temperament_freq  — f = 440 · 2^((n - 69) / 12) for MIDI note n
  * music.scale_membership        — note belongs to claimed key's major/minor scale
  * music.chord_of_notes          — the notes given are exactly the chord named: a major, minor, diminished
                                    or augmented triad on any of the twelve keys
  * music.notes_in_two_chords     — the notes two chords share, each chord a name or a list of its notes
  * music.number_of_notes_in_two_chords — how many notes two chords share
  * music.chord_plr               — a major or minor triad after the flips P, L and R, in the order written
  * music.chord_to_chord_plr      — the fewest flips P, L, R that take one major or minor triad to another
  * music.keys_of_notes           — the major keys that hold every one of the notes given
  * music.number_of_keys_of_notes — how many of the twelve major keys hold them
  * music.note_in_keys_of_notes   — what a further note tells about the key: log2(keys before / keys after) bits
  * music.notes_to_chord_in_key   — the notes that complete a triad whose every note is in the key

MUS_VERIFY shape (any subset):
    {
      "note_a": "C4", "note_b": "G4",
      "claimed_semitones": 7,

      "freq_a": 440, "freq_b": 880,
      "claimed_interval": "octave",   # octave / fifth / fourth / major_third / minor_third

      "midi_note": 69,
      "claimed_frequency_hz": 440.0,

      "key": "C", "mode": "major",
      "note": "E",
      "claimed_in_scale": true,

      "chord_notes": ["C", "E", "G"], "claimed_chord": "C major",
      "chord_a": "C major", "chord_b": "A minor",
      "claimed_shared_notes": ["C", "E"], "claimed_shared_count": 2,
      "chord": "C major", "flips": "R", "claimed_chord_after": "A minor",
      "chord_from": "C major", "chord_to": "E minor", "claimed_fewest_flips": 1,
      "notes": ["C", "E", "G"], "claimed_keys": ["C", "F", "G"], "claimed_key_count": 3,
      "next_note": "F#", "claimed_bits": 1.585,
      "claimed_completing_notes": ["A", "G"],   # with chord_notes ["C", "E"] and key "C"
    }
"""
from __future__ import annotations
from decimal import Context, Decimal
from typing import Any, Dict, List

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band, window_for
from .base import dispatch  # declarative run() driver
from ._integer import _claimed_integer, _exact_integer, _exact_bool  # THE RULE (verifiers/_integer.py)
from . import log_scale as LS  # the one log-scale law: level = k * log_b(value / reference), and back


# Note name → semitones above C (0..11).
_NOTE_TO_SEMI = {
    "C": 0, "C#": 1, "Db": 1,
    "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "E#": 5,
    "F": 5, "F#": 6, "Gb": 6,
    "G": 7, "G#": 8, "Ab": 8,
    "A": 9, "A#": 10, "Bb": 10,
    "B": 11, "Cb": 11, "B#": 0,
}

# Major scale intervals (semitones from tonic): W W H W W W H = 0,2,4,5,7,9,11
_MAJOR_INTERVALS = (0, 2, 4, 5, 7, 9, 11)
# Natural minor: W H W W H W W = 0,2,3,5,7,8,10
_NATURAL_MINOR_INTERVALS = (0, 2, 3, 5, 7, 8, 10)

# Common interval ratios (just intonation reference; equal temperament
# differs slightly but matches within ~1%).
_INTERVAL_RATIOS = {
    "unison":      1.0,
    "octave":      2.0,
    "fifth":       1.5,           # 3:2
    "fourth":      4.0/3.0,
    "major_third": 5.0/4.0,
    "minor_third": 6.0/5.0,
    "major_sixth": 5.0/3.0,
    "minor_sixth": 8.0/5.0,
    "major_second": 9.0/8.0,
    "minor_second": 16.0/15.0,
    "major_seventh": 15.0/8.0,
    "minor_seventh": 9.0/5.0,
}


def _parse_note(note: str):
    """Parse 'C4', 'F#5', 'Bb3' → (semitone, octave). Plain 'C', 'F#', 'Bb'
    default to octave 4 (the conventional "middle" octave). Returns None
    on failure."""
    if not note or not isinstance(note, str):
        return None
    s = note.strip()
    # Find octave digit (last digit chars).
    octave_idx = None
    for i, c in enumerate(s):
        if c.isdigit() or (c == "-" and i + 1 < len(s) and s[i + 1].isdigit()):
            octave_idx = i
            break
    if octave_idx is None:
        # No octave digit. Treat the whole string as a note name with
        # default octave 4. ("C" → C4, "F#" → F#4, "Bb" → Bb4.)
        if s in _NOTE_TO_SEMI:
            return _NOTE_TO_SEMI[s], 4
        return None
    name = s[:octave_idx]
    try:
        octave = _exact_integer(s[octave_idx:])      # the note's own octave text: as int() reads a text
    except ValueError:
        return None
    if name not in _NOTE_TO_SEMI:
        return None
    return _NOTE_TO_SEMI[name], octave


def verify_interval_semitones(spec: Dict[str, Any]) -> VerifierResult:
    name = "music.interval_semitones"
    a = spec.get("note_a")
    b = spec.get("note_b")
    claimed = spec.get("claimed_semitones")
    if a is None or b is None or claimed is None:
        return na(name)
    pa = _parse_note(str(a))
    pb = _parse_note(str(b))
    if pa is None or pb is None:
        # Unparseable note input — this verifier doesn't apply to this
        # spec shape. NA, not ERROR (the verifier isn't broken; the
        # input just isn't a note).
        return na(name)
    semi_a = pa[0] + pa[1] * 12
    semi_b = pb[0] + pb[1] * 12
    actual = semi_b - semi_a
    try:                                   # a claimed result (THE RULE): a fraction stands as written
        c = _claimed_integer(claimed, "claimed_semitones", as_number=True)
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    data = {"note_a": a, "note_b": b,
            "actual_semitones": actual, "claimed_semitones": c,
            "rule": "12 semitones per octave; signed (b - a)"}
    r = band(name, actual, c, 0, "semitones", data, fmt="{:.15g}")
    if r.status == "ERROR":
        return r
    return (confirm if r.passed else mismatch)(name, f"{a} → {b}: {r.detail}", r.data)


def verify_frequency_ratio(spec: Dict[str, Any]) -> VerifierResult:
    name = "music.frequency_ratio"
    fa = spec.get("freq_a")
    fb = spec.get("freq_b")
    claimed = spec.get("claimed_interval")
    if fa is None or fb is None or claimed is None:
        return na(name)
    try:
        af, bf = float(fa), float(fb)
    except (TypeError, ValueError):
        return error(name, "frequencies must be numeric")
    if af <= 0 or bf <= 0:
        return error(name, "frequencies must be positive")
    cn = str(claimed).lower().strip()
    if cn not in _INTERVAL_RATIOS:
        return na(name, f"unknown interval name {claimed!r}; supported: {sorted(_INTERVAL_RATIOS.keys())}")
    expected = _INTERVAL_RATIOS[cn]
    actual = bf / af
    rel_tol = clamp_tol(spec, "tolerance_relative", 0.02)
    diff = abs(actual - expected)
    threshold = max(1e-3, rel_tol * expected)
    data = {"freq_a": af, "freq_b": bf,
            "claimed_interval": cn, "expected_ratio": expected,
            "diff": diff, "tolerance_relative": rel_tol}
    # the claimed interval names a ratio; the measured ratio must lie in the band around it
    return band(name, actual, expected, threshold, "ratio", data, fmt="{:.4f}")


def verify_equal_temperament_freq(spec: Dict[str, Any]) -> VerifierResult:
    """f = 440 · 2^((n - 69) / 12) for MIDI note n (A4 = MIDI 69 = 440 Hz)."""
    name = "music.equal_temperament_freq"
    n = spec.get("midi_note")
    claimed = spec.get("claimed_frequency_hz")
    if n is None or claimed is None:
        return na(name)
    try:                                   # an input (THE RULE)
        nf = _exact_integer(n, "midi_note")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    try:
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "midi_note int and claimed_frequency_hz numeric required")
    if not (0 <= nf <= 127):
        return error(name, f"MIDI note must be 0-127, got {nf}")
    actual = LS.inverse(nf - 69, 440.0, k=12.0, base=2)
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)
    diff = abs(actual - c)
    threshold = max(0.01, rel_tol * abs(actual))
    data = {"midi_note": nf, "diff_hz": diff,
            "formula": "f = 440·2^((n−69)/12); A4 = 440 Hz",
            "shared_law": LS.law(k=12.0, base=2, reference=440.0, inverse=True)}
    return band(name, actual, c, threshold, "freq_hz", data, fmt="{:.4f}", unit="Hz")


def verify_scale_membership(spec: Dict[str, Any]) -> VerifierResult:
    name = "music.scale_membership"
    key = spec.get("key")
    mode = (spec.get("mode") or "major").lower()
    note = spec.get("note")
    claimed = spec.get("claimed_in_scale")
    if key is None or note is None or claimed is None:
        return na(name)
    if str(key) not in _NOTE_TO_SEMI:
        return error(name, f"unknown key {key!r}")
    if str(note) not in _NOTE_TO_SEMI:
        return error(name, f"unknown note {note!r}")
    intervals = _MAJOR_INTERVALS if mode == "major" else _NATURAL_MINOR_INTERVALS if mode in ("minor", "natural_minor") else None
    if intervals is None:
        return na(name, f"unknown mode {mode!r}; supported: major, minor")
    tonic = _NOTE_TO_SEMI[str(key)]
    note_semi = _NOTE_TO_SEMI[str(note)]
    interval = (note_semi - tonic) % 12
    actual = interval in intervals
    data = {"key": key, "mode": mode, "note": note,
            "interval_from_tonic": interval,
            "actual_in_scale": actual, "claimed_in_scale": _exact_bool(claimed, "claimed_in_scale"),
            "scale_intervals": list(intervals)}
    if actual == _exact_bool(claimed, "claimed_in_scale"):
        return confirm(name,
                       f"{note} is{'  ' if actual else ' NOT '}in {key} {mode} (matches claim)",
                       data)
    return mismatch(name,
                    f"{note} {'in' if actual else 'NOT in'} {key} {mode}, claimed {_exact_bool(claimed, 'claimed_in_scale')}",
                    data)


# Chords. A chord is judged by the keys its notes fall on, twelve to the octave: C# and Db are one key, and octave,
# order and doubling do not change the chord. A triad is three keys a fixed count of semitones above its root.
_TRIADS = {"major": (0, 4, 7), "minor": (0, 3, 7), "diminished": (0, 3, 6), "augmented": (0, 4, 8)}
_KIND_WORDS = {"": "major", "major": "major", "maj": "major", "minor": "minor", "min": "minor",
               "diminished": "diminished", "dim": "diminished", "augmented": "augmented", "aug": "augmented"}
_KEYS = ("C", "C#/Db", "D", "D#/Eb", "E", "F", "F#/Gb", "G", "G#/Ab", "A", "A#/Bb", "B")
_A_NAME = ("a chord's name such as 'C major', 'F# minor', 'Bb dim', 'E aug', 'Am' or 'C' (a capital letter alone is "
           "the major chord)")
_A_CHORD = _A_NAME + ", or a list of its notes such as ['C', 'E', 'G']"
_KEY_RULE = ("judged by the keys the notes fall on, twelve to the octave: octave, order, doubling and spelling "
             "(C# or Db) do not change a chord")
_FLIP_RULE = ("a flip keeps two notes of a major or minor triad and moves the third, and the triad changes kind: "
              "P keeps the root and fifth (C major to C minor), L keeps the minor third (C major to E minor), "
              "R keeps the major third (C major to A minor); flips are taken in the order written")
_MOST_FLIPS = 100            # in one claim: the reply names every chord passed through


def _shown(value: Any) -> str:
    shown = repr(value)
    return shown if len(shown) <= 60 else shown[:57] + "..."


def _named_chord(text: str):
    """'C major', 'F# minor', 'Bb dim', 'Am', 'C' → (root key 0..11, kind), or None. The note is written as
    _parse_note reads it, its letter a capital. A letter alone is the major chord and a small m after it the minor,
    as chord symbols are written; a capital M is not read, since only its case would tell it from the minor."""
    s = text.strip()
    head = s[:2] if s[1:2] in ("#", "b") else s[:1]
    if head not in _NOTE_TO_SEMI:
        return None
    rest = s[len(head):].strip()
    kind = "minor" if rest == "m" else _KIND_WORDS.get(rest.lower())
    return None if kind is None else (_NOTE_TO_SEMI[head], kind)


def _keys_of(notes: Any, none_ok: bool = False):
    """The keys a list of notes falls on, as a set of 0..11; None when it is not a list of notes. An empty list is no
    chord, and stands only where the caller says none may be claimed."""
    if not isinstance(notes, (list, tuple)) or not (notes or none_ok):
        return None
    read = [_parse_note(n) if isinstance(n, str) else None for n in notes]
    return None if None in read else {semitone for semitone, _octave in read}


def _triad_keys(root: int, kind: str) -> set:
    return {(root + step) % 12 for step in _TRIADS[kind]}


def _chord_keys(chord: Any):
    """A chord given by name or by its notes, as the set of keys it falls on; None when it is neither."""
    if isinstance(chord, str):
        named = _named_chord(chord)
        return None if named is None else _triad_keys(*named)
    return _keys_of(chord)


def _triads_on(keys: set) -> list:
    """Every (root, kind) whose keys are exactly these: one for a major, minor or diminished triad, three for an
    augmented one (its keys are evenly spaced, so each of them is a root), none for anything else."""
    return [(root, kind) for kind in _TRIADS for root in range(12) if _triad_keys(root, kind) == keys]


def _major_or_minor(keys: set):
    """The major or minor triad these keys are, as (root, kind), or None: the flips act on those twenty-four."""
    for root, kind in _triads_on(keys):
        if kind in ("major", "minor"):
            return root, kind
    return None


def _said(root: int, kind: str) -> str:
    return f"{_KEYS[root]} {kind}"


def _spelled(keys: set, root: int = 0) -> str:
    """The keys by name, upward from a root (from C when none is given)."""
    return ", ".join(_KEYS[k] for k in sorted(keys, key=lambda k: (k - root) % 12)) or "no notes"


def _what(keys: set) -> str:
    """A set of keys as a reply names it: the triad it is with its notes, or the notes alone."""
    fits = _triads_on(keys)
    if not fits:
        return f"the notes {_spelled(keys)}"
    return " or ".join(_said(*t) for t in fits) + f" ({_spelled(keys, fits[0][0])})"


def _not_a_chord(field: str, value: Any) -> str:
    return f"{field} must be {_A_CHORD}: {_shown(value)}"


def _flip(root: int, kind: str, flip: str):
    """One flip of a major or minor triad: two notes stay, the third moves, and the triad changes kind. Each flip is
    its own undo."""
    major = kind == "major"
    if flip == "P":                                    # the root and fifth stay; the third moves a semitone
        return root, "minor" if major else "major"
    if flip == "L":                                    # the minor third stays; the other note moves a semitone
        return ((root + 4) % 12, "minor") if major else ((root + 8) % 12, "major")
    return ((root + 9) % 12, "minor") if major else ((root + 3) % 12, "major")     # R: the major third stays; a tone


def _flips_read(flips: Any):
    """'PLR', 'p l r' or ['P', 'L', 'R'] → 'PLR'; None when it is not one or more of the three letters."""
    if isinstance(flips, (list, tuple)) and all(isinstance(f, str) for f in flips):
        flips = " ".join(flips)
    if not isinstance(flips, str):
        return None
    letters = "".join(flips.upper().split())
    return letters if letters and not set(letters) - set("PLR") else None


def _passed_through(start, letters: str) -> list:
    """Every triad on the way, the first and the last with them."""
    through = [start]
    for flip in letters:
        through.append(_flip(through[-1][0], through[-1][1], flip))
    return through


def _fewest_flips(start, end) -> str:
    """The fewest flips from one major or minor triad to another, as the letters of one such way. Every way is tried
    a flip longer at a time, P before L before R, so the way given is the first in that order among the shortest."""
    ways, row = {start: ""}, [start]
    while row:
        reached = []
        for at in row:
            for flip in "PLR":
                to = _flip(at[0], at[1], flip)
                if to not in ways:
                    ways[to] = ways[at] + flip
                    reached.append(to)
        row = reached
    return ways[end]


def verify_chord_of_notes(spec: Dict[str, Any]) -> VerifierResult:
    """The notes given are the chord named: every key of that chord and no other. The names known are the major,
    minor, diminished and augmented triads on each of the twelve keys."""
    name = "music.chord_of_notes"
    notes, claimed = spec.get("chord_notes"), spec.get("claimed_chord")
    if notes is None or claimed is None:
        return na(name)
    keys = _keys_of(notes)
    if keys is None:
        return error(name, f"chord_notes must be a list of one or more notes such as ['C', 'E', 'G']: {_shown(notes)}")
    said = _named_chord(claimed) if isinstance(claimed, str) else None
    if said is None:
        return error(name, f"claimed_chord must be {_A_NAME}: {_shown(claimed)}")
    fits = _triads_on(keys)
    said_notes = _spelled(_triad_keys(*said), said[0])
    data = {"notes_fall_on": _spelled(keys), "actual_chord": [_said(*t) for t in fits],
            "claimed_chord": _said(*said), "claimed_chord_notes": said_notes, "rule": _KEY_RULE}
    if said in fits:
        return confirm(name, f"the notes fall on {_spelled(keys, said[0])}, which is {_said(*said)}", data)
    found = _what(keys) if fits else f"{_spelled(keys)}, which is no major, minor, diminished or augmented triad"
    return mismatch(name, f"the notes are {found}; {_said(*said)} is {said_notes}", data)


def verify_notes_in_two_chords(spec: Dict[str, Any]) -> VerifierResult:
    """The notes two chords share: the keys both fall on. Either chord is a name or a list of its notes, so any two
    sets of notes can be asked about. An empty list claims they share none."""
    name = "music.notes_in_two_chords"
    first, second, claimed = spec.get("chord_a"), spec.get("chord_b"), spec.get("claimed_shared_notes")
    if first is None or second is None or claimed is None:
        return na(name)
    one, other = _chord_keys(first), _chord_keys(second)
    if one is None or other is None:
        return error(name, _not_a_chord("chord_a", first) if one is None else _not_a_chord("chord_b", second))
    said = _keys_of(claimed, none_ok=True)
    if said is None:
        return error(name, "claimed_shared_notes must be a list of notes such as ['C', 'E'], or [] for none: "
                           f"{_shown(claimed)}")
    shared = one & other
    data = {"chord_a": _what(one), "chord_b": _what(other), "actual_shared_notes": _spelled(shared),
            "claimed_shared_notes": _spelled(said), "actual_shared_count": len(shared), "rule": _KEY_RULE}
    if said == shared:
        return confirm(name, f"{_what(one)} and {_what(other)} share {_spelled(shared)}", data)
    return mismatch(name, f"{_what(one)} and {_what(other)} share {_spelled(shared)}; the claim is {_spelled(said)}",
                    data)


def verify_number_of_notes_in_two_chords(spec: Dict[str, Any]) -> VerifierResult:
    """How many notes two chords share, each chord a name or a list of its notes."""
    name = "music.number_of_notes_in_two_chords"
    first, second, claimed = spec.get("chord_a"), spec.get("chord_b"), spec.get("claimed_shared_count")
    if first is None or second is None or claimed is None:
        return na(name)
    one, other = _chord_keys(first), _chord_keys(second)
    if one is None or other is None:
        return error(name, _not_a_chord("chord_a", first) if one is None else _not_a_chord("chord_b", second))
    try:                                   # a claimed result (THE RULE): a fraction stands as written
        c = _claimed_integer(claimed, "claimed_shared_count", as_number=True)
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    shared = one & other
    data = {"chord_a": _what(one), "chord_b": _what(other), "actual_shared_notes": _spelled(shared),
            "rule": _KEY_RULE}
    r = band(name, len(shared), c, 0, "shared_count", data, fmt="{:.15g}")
    if r.status == "ERROR":
        return r
    return (confirm if r.passed else mismatch)(
        name, f"{_what(one)} and {_what(other)} share {_spelled(shared)}: {r.detail}", r.data)


def verify_chord_plr(spec: Dict[str, Any]) -> VerifierResult:
    """A major or minor triad after one or more of the three flips P, L and R, taken in the order written. The chord
    and the chord claimed are each a name or a list of notes."""
    name = "music.chord_plr"
    chord, flips, claimed = spec.get("chord"), spec.get("flips"), spec.get("claimed_chord_after")
    if chord is None or flips is None or claimed is None:
        return na(name)
    keys, said = _chord_keys(chord), _chord_keys(claimed)
    if keys is None or said is None:
        return error(name, _not_a_chord("chord", chord) if keys is None else _not_a_chord("claimed_chord_after", claimed))
    start = _major_or_minor(keys)
    if start is None:
        return error(name, f"the flips act on the major and minor triads, and chord is {_what(keys)}")
    letters = _flips_read(flips)
    if letters is None:
        return error(name, f"flips must be one or more of the letters P, L and R, such as 'P' or 'PLR': {_shown(flips)}")
    if len(letters) > _MOST_FLIPS:
        return error(name, f"flips may be at most {_MOST_FLIPS} letters in one claim, and {len(letters)} were given")
    through = _passed_through(start, letters)
    end = _triad_keys(*through[-1])
    data = {"chord": _said(*start), "flips": letters, "through": [_said(*t) for t in through],
            "actual_chord_after": _what(end), "claimed_chord_after": _what(said), "rule": _FLIP_RULE}
    if said == end:
        return confirm(name, f"{_said(*start)} after {letters} is {_what(end)}", data)
    return mismatch(name, f"{_said(*start)} after {letters} is {_what(end)}; the claim is {_what(said)}", data)


def verify_chord_to_chord_plr(spec: Dict[str, Any]) -> VerifierResult:
    """The fewest of the flips P, L and R that take one major or minor triad to another, each a name or a list of
    notes. The reply gives one such way and the chords it passes through."""
    name = "music.chord_to_chord_plr"
    first, second, claimed = spec.get("chord_from"), spec.get("chord_to"), spec.get("claimed_fewest_flips")
    if first is None or second is None or claimed is None:
        return na(name)
    one, other = _chord_keys(first), _chord_keys(second)
    if one is None or other is None:
        return error(name, _not_a_chord("chord_from", first) if one is None else _not_a_chord("chord_to", second))
    start, end = _major_or_minor(one), _major_or_minor(other)
    if start is None or end is None:
        return error(name, "the flips act on the major and minor triads, and "
                           + (f"chord_from is {_what(one)}" if start is None else f"chord_to is {_what(other)}"))
    try:                                   # a claimed result (THE RULE): a fraction stands as written
        c = _claimed_integer(claimed, "claimed_fewest_flips", as_number=True)
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    way = _fewest_flips(start, end)
    through = [_said(*t) for t in _passed_through(start, way)]
    data = {"chord_from": _said(*start), "chord_to": _said(*end), "one_shortest_way": way, "through": through,
            "rule": _FLIP_RULE}
    r = band(name, len(way), c, 0, "fewest_flips", data, fmt="{:.15g}")
    if r.status == "ERROR":
        return r
    shown = f"; one way is {way} ({', '.join(through)})" if way else ""
    return (confirm if r.passed else mismatch)(name, f"{_said(*start)} to {_said(*end)}: {r.detail}{shown}", r.data)


# Keys, in the musician's sense: a major key is the seven notes of its major scale, and there are twelve. (Above, a
# chord's "keys" are the twelve of the keyboard that its notes fall on; a reply here always says "major key".) What a
# set of notes tells of the key is a count: of the twelve major keys, those whose scale holds every one of the notes.
_KEYS_RULE = ("a major key is the seven notes of its major scale, and there are twelve; a key holds the notes given "
              "when every one of them is in its scale. A major key has the same seven notes as the natural minor key "
              "three semitones below it, so the notes alone do not tell those two apart")
_BITS_RULE = ("of the major keys that hold the notes heard, those that hold the further note as well are left; the "
              "note tells log2(keys before / keys after) bits about the key, which is its surprise when every key "
              "still possible is taken as equally likely")
_COMPLETING_RULE = ("a note completes the notes given when, with it, they are exactly a major, minor, diminished or "
                    "augmented triad and every note of that triad is in the key; a minor key is the natural minor")
_A_KEY = ("a major key by its first note, such as 'C', 'F#', 'Bb' or 'C major' (a minor key has the notes of the "
          "major key three semitones above it: name that one)")
_MODES = {"major": "major", "minor": "minor", "natural_minor": "minor"}
_SCALE_STEPS = {"major": _MAJOR_INTERVALS, "minor": _NATURAL_MINOR_INTERVALS}
_BITS_REL = 1e-3             # a bare number: one part in a thousand of the larger of the value and the claim
_FIFTY = Context(prec=50)    # the figures a logarithm is worked to, so the double it becomes is the value's nearest


def _scale(tonic: int, kind: str = "major") -> set:
    return {(tonic + step) % 12 for step in _SCALE_STEPS[kind]}


def _major_keys_holding(keys: set) -> list:
    """The first note of every major key whose scale holds all of these, upward from C."""
    return [tonic for tonic in range(12) if keys <= _scale(tonic)]


def _major_keys_named(names: Any):
    """A list of major keys, each by its first note ('C', 'F#') or in full ('C major'), as the set of those first
    notes; None when it is not such a list. An empty list names no key."""
    if not isinstance(names, (list, tuple)):
        return None
    read = [_named_chord(n) if isinstance(n, str) else None for n in names]
    return None if any(r is None or r[1] != "major" for r in read) else {tonic for tonic, _kind in read}


def _keys_said(tonics) -> str:
    return ", ".join(_KEYS[t] for t in sorted(tonics)) or "none"


def _lie_in(keys: set, held: list) -> str:
    """How a reply says which major keys hold the notes."""
    if not keys:
        return f"with no notes given, all 12 major keys are left: {_keys_said(held)}"
    notes = f"the note {_spelled(keys)} lies" if len(keys) == 1 else f"the notes {_spelled(keys)} lie"
    if not held:
        return f"{notes} in none of the 12 major keys"
    return f"{notes} in {len(held)} of the 12 major keys: {_keys_said(held)}"


def _log2_of(before: int, after: int) -> float:
    """log2(before / after) for two counts above nought, as the nearest double to it: worked to fifty figures, so a
    claim stated to every figure a double holds meets the value and not this check's own rounding."""
    if before == after:
        return 0.0
    return float(_FIFTY.divide(_FIFTY.subtract(_FIFTY.ln(Decimal(before)), _FIFTY.ln(Decimal(after))),
                               _FIFTY.ln(Decimal(2))))


def _key_read(key: Any, mode: Any):
    """The key a claim names, as (first note 0..11, 'major' or 'minor'), or the words that refuse it. With no mode the
    key is written whole ('C', 'C major', 'A minor', 'Am'); with a mode, as music.scale_membership takes it, the key
    is its first note alone."""
    if mode is None:
        named = _named_chord(key) if isinstance(key, str) else None
        if named is None or named[1] not in _SCALE_STEPS:
            return f"key must be a major or minor key such as 'C', 'C major', 'A minor' or 'Am': {_shown(key)}"
        return named
    kind = _MODES.get(mode.strip().lower()) if isinstance(mode, str) else None
    if kind is None:
        return f"mode must be 'major' or 'minor' (the natural minor): {_shown(mode)}"
    tonic = _NOTE_TO_SEMI.get(key.strip()) if isinstance(key, str) else None
    if tonic is None:
        return f"with a mode, key must be the key's first note such as 'C', 'F#' or 'Bb': {_shown(key)}"
    return tonic, kind


def _claimed_real(value: Any, field: str) -> float:
    """A claimed figure that is not a count: a number, or the text of one, as a double. True and false are not
    numbers here."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{field} must be a number: {_shown(value)}")
    try:
        return float(value)
    except (ValueError, OverflowError):
        raise ValueError(f"{field} must be a number a double can hold: {_shown(value)}") from None


def verify_keys_of_notes(spec: Dict[str, Any]) -> VerifierResult:
    """The major keys that hold every one of the notes given, each named by its first note. No notes at all leave all
    twelve, and an empty list claims that no major key holds them."""
    name = "music.keys_of_notes"
    notes, claimed = spec.get("notes"), spec.get("claimed_keys")
    if notes is None or claimed is None:
        return na(name)
    keys = _keys_of(notes, none_ok=True)
    if keys is None:
        return error(name, f"notes must be a list of notes such as ['C', 'E', 'G'], or [] for none: {_shown(notes)}")
    said = _major_keys_named(claimed)
    if said is None:
        return error(name, f"claimed_keys must be a list, each of them {_A_KEY}, or [] for none: {_shown(claimed)}")
    held = _major_keys_holding(keys)
    data = {"notes_fall_on": _spelled(keys), "actual_keys": [_KEYS[t] for t in held], "actual_key_count": len(held),
            "claimed_keys": [_KEYS[t] for t in sorted(said)], "rule": _KEYS_RULE}
    if said == set(held):
        return confirm(name, _lie_in(keys, held), data)
    return mismatch(name, f"{_lie_in(keys, held)}; the claim is {_keys_said(said)}", data)


def verify_number_of_keys_of_notes(spec: Dict[str, Any]) -> VerifierResult:
    """How many of the twelve major keys hold every one of the notes given."""
    name = "music.number_of_keys_of_notes"
    notes, claimed = spec.get("notes"), spec.get("claimed_key_count")
    if notes is None or claimed is None:
        return na(name)
    keys = _keys_of(notes, none_ok=True)
    if keys is None:
        return error(name, f"notes must be a list of notes such as ['C', 'E', 'G'], or [] for none: {_shown(notes)}")
    try:                                   # a claimed result (THE RULE): a fraction stands as written
        c = _claimed_integer(claimed, "claimed_key_count", as_number=True)
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    held = _major_keys_holding(keys)
    data = {"notes_fall_on": _spelled(keys), "actual_keys": [_KEYS[t] for t in held], "rule": _KEYS_RULE}
    r = band(name, len(held), c, 0, "key_count", data, fmt="{:.15g}")
    if r.status == "ERROR":
        return r
    return (confirm if r.passed else mismatch)(name, f"{_lie_in(keys, held)}: {r.detail}", r.data)


def verify_note_in_keys_of_notes(spec: Dict[str, Any]) -> VerifierResult:
    """What a further note tells about the key, in bits. Of the major keys that hold the notes heard, some hold the
    further note as well; the note tells log2(keys before / keys after) bits. A note every one of those keys holds
    tells nothing, and a note only one of them holds settles the key. A note none of them holds leaves no major key at
    all, and that is an error and never a verdict, as it is when no major key holds the notes heard.

      MUS_VERIFY: {"notes": ["C", "E", "G"], "next_note": "F#", "claimed_bits": 1.585}

    A claim sent as a bare number is judged to one part in a thousand of the larger of the value and the claim, with
    nothing flat under it. Sent with the text it was written in (`claimed_literal`, and `hedged` beside it), it is
    judged to the figures it states, by the one rule every check uses (base.window_for)."""
    name = "music.note_in_keys_of_notes"
    notes, further, claimed = spec.get("notes"), spec.get("next_note"), spec.get("claimed_bits")
    if notes is None or further is None or claimed is None:
        return na(name)
    heard = _keys_of(notes, none_ok=True)
    if heard is None:
        return error(name, "notes must be a list of the notes heard such as ['C', 'E', 'G'], or [] for none: "
                           f"{_shown(notes)}")
    read = _parse_note(further)                # None for what is not one note, a text or not
    if read is None:
        return error(name, f"next_note must be one note such as 'F', 'F#' or 'Bb': {_shown(further)}")
    try:
        c = _claimed_real(claimed, "claimed_bits")
    except ValueError as e:
        return error(name, str(e))
    note = read[0]
    before = _major_keys_holding(heard)
    if not before:
        return error(name, f"{_lie_in(heard, before)}, so there is no key for a further note to tell of")
    after = _major_keys_holding(heard | {note})
    if not after:
        return error(name, f"{_lie_in(heard, before)}, and {_KEYS[note]} is in none of them: no major key is left, "
                           "which no count of bits measures")
    bits = _log2_of(len(before), len(after))
    data = {"notes_heard": _spelled(heard), "next_note": _KEYS[note], "keys_before": [_KEYS[t] for t in before],
            "keys_after": [_KEYS[t] for t in after], "share_of_keys": f"{len(after)}/{len(before)}",
            "formula": "bits = log2(keys before / keys after)", "counting_rule": _BITS_RULE}   # "rule" is the window's
    tol, info = _BITS_REL * max(abs(bits), abs(c)), {}
    if spec.get("claimed_literal") not in (None, ""):
        try:
            tol, info = window_for(spec, "claimed_literal", tol, 1.0, bits, claimed=c)
        except TypeError as e:                                        # a `hedged` that is no true or false
            return error(name, str(e))
    r = band(name, bits, c, tol, "bits", dict(data, **info), fmt="{:.6g}" if tol >= 1e-6 else "{:.15g}", unit="bits")
    if r.status == "ERROR":
        return r
    left = f"{len(after)} of them hold{'s' if len(after) == 1 else ''} {_KEYS[note]} as well"
    if len(after) < len(before):
        left += f" ({_keys_said(after)})"
    return (confirm if r.passed else mismatch)(name, f"{_lie_in(heard, before)}; {left}: {r.detail}", r.data)


def verify_notes_to_chord_in_key(spec: Dict[str, Any]) -> VerifierResult:
    """The note or notes that complete a chord inside a key: each note that, with the notes given, makes exactly a
    major, minor, diminished or augmented triad whose every note is in the key. Two notes of a key are completed by
    one note, by two, or by none; any other count of notes is completed by none, since a triad is three. The key is
    written whole ('C', 'C major', 'A minor'), or as its first note with `mode` beside it; a minor key is the natural
    minor. An empty list claims that no note completes them."""
    name = "music.notes_to_chord_in_key"
    notes, key, claimed = spec.get("chord_notes"), spec.get("key"), spec.get("claimed_completing_notes")
    if notes is None or key is None or claimed is None:
        return na(name)
    given = _keys_of(notes)
    if given is None:
        return error(name, f"chord_notes must be a list of one or more notes such as ['C', 'G']: {_shown(notes)}")
    home = _key_read(key, spec.get("mode"))
    if isinstance(home, str):
        return error(name, home)
    said = _keys_of(claimed, none_ok=True)
    if said is None:
        return error(name, "claimed_completing_notes must be a list of notes such as ['E'], or [] for none: "
                           f"{_shown(claimed)}")
    in_key, key_said = _scale(*home), _said(*home)
    made = {}                              # a major or natural minor scale holds no augmented triad: one name each
    for note in range(12):
        fits = _triads_on(given | {note}) if note not in given and given | {note} <= in_key else []
        if fits:
            made[note] = _said(*fits[0])
    if made:                               # only two notes are ever completed by one more
        found = (f"in {key_said}, the notes {_spelled(given)} are completed by "
                 + ", ".join(f"{_KEYS[n]} ({made[n]})" for n in sorted(made)))
    else:
        these = f"the note {_spelled(given)}" if len(given) == 1 else f"the notes {_spelled(given)}"
        outside = given - in_key
        if outside:
            why = f"{_spelled(outside)} {'is' if len(outside) == 1 else 'are'} not in {key_said}"
        elif len(given) != 2:
            why = f"a triad is three notes, so one more note completes only two, and {len(given)} {'was' if len(given) == 1 else 'were'} given"
        else:
            why = "no triad of the key holds both"
        found = f"in {key_said}, no one note completes {these}: {why}"
    data = {"key": key_said, "key_notes": _spelled(in_key, home[0]), "chord_notes": _spelled(given),
            "actual_completing_notes": _spelled(set(made)), "chords_made": {_KEYS[n]: made[n] for n in sorted(made)},
            "claimed_completing_notes": _spelled(said), "rule": _COMPLETING_RULE}
    if said == set(made):
        return confirm(name, found, data)
    return mismatch(name, f"{found}; the claim is {_spelled(said)}", data)


_RULES = [
    (lambda mv: (all(mv.get(k) is not None for k in ("note_a", "note_b", "claimed_semitones"))), verify_interval_semitones),
    (lambda mv: (all(mv.get(k) is not None for k in ("freq_a", "freq_b", "claimed_interval"))), verify_frequency_ratio),
    (lambda mv: (all(mv.get(k) is not None for k in ("midi_note", "claimed_frequency_hz"))), verify_equal_temperament_freq),
    (lambda mv: (all(mv.get(k) is not None for k in ("key", "note", "claimed_in_scale"))), verify_scale_membership),
    (lambda mv: (all(mv.get(k) is not None for k in ("chord_notes", "claimed_chord"))), verify_chord_of_notes),
    (lambda mv: (all(mv.get(k) is not None for k in ("chord_a", "chord_b", "claimed_shared_notes"))), verify_notes_in_two_chords),
    (lambda mv: (all(mv.get(k) is not None for k in ("chord_a", "chord_b", "claimed_shared_count"))), verify_number_of_notes_in_two_chords),
    (lambda mv: (all(mv.get(k) is not None for k in ("chord", "flips", "claimed_chord_after"))), verify_chord_plr),
    (lambda mv: (all(mv.get(k) is not None for k in ("chord_from", "chord_to", "claimed_fewest_flips"))), verify_chord_to_chord_plr),
    (lambda mv: (all(mv.get(k) is not None for k in ("notes", "claimed_keys"))), verify_keys_of_notes),
    (lambda mv: (all(mv.get(k) is not None for k in ("notes", "claimed_key_count"))), verify_number_of_keys_of_notes),
    (lambda mv: (all(mv.get(k) is not None for k in ("notes", "next_note", "claimed_bits"))), verify_note_in_keys_of_notes),
    (lambda mv: (all(mv.get(k) is not None for k in ("chord_notes", "key", "claimed_completing_notes"))), verify_notes_to_chord_in_key),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'MUS_VERIFY', _RULES, domain='music_theory', none_reason='no MUS_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "chord", "chords", "note", "notes", "scale", "interval", "octave", "triad", "key signature", "perfect fifth",
    "perfect fourth", "major third", "minor third", "frequency ratio", "semitone", "semitones", "equal temperament",
    "circle of fifths", "just intonation",
)
