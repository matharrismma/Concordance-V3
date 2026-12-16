"""A host's library: what a check has to look up, asked of whoever runs the engine.

How a word sounds, where it came from and what Strong's lexicon says of a number are read somewhere, not worked out, and
the core ships no such text. A host that holds it hands it over once, with use(), and the checks that need it ask here:

    pronunciations(word)   (["S T R EH1 NG K TH", "S T R EH1 NG TH"], "CMU Pronouncing Dictionary"): ARPABET, usual one first
    etymologies(word)      (["L. musculus a muscle, a little mouse"], "Webster's 1913")
    strongs(number)        {"word": "ἀγάπη", "transliteration": "agápē", "definition": "love, i.e. affection ...",
                            "derivation": "from G25 (ἀγαπάω)"} for "G26", all text; and where every word of a text is
                            tagged, "occurrence_count": 2600 and "counted_in": the name of that text. A count of part
                            of a text is not a count of the word, so a library that holds only part leaves it out
    passage(ref)           ("In the beginning was the Word ...", "a named edition"): the words of a passage cited as
                           "Work chapter:verse" ("John 1:1", "Genesis 1:1-3"), in the one edition the library holds,
                           with that edition's name. Optional: a library without it holds no passages

Each answers None for what it does not hold. It raises only when it could not look, and that reads as ERROR, a failure of
ours, never as a word nobody holds. With no library the check declines, as it does for a word no library holds: handing
one over turns a declined answer into a verdict and changes no verdict already given.

Checks run on several threads, so a library is asked from several at once. A check in a cell (cells.py) has no library,
and must not take that for a word nobody holds: current() raises NeedsTheLibrary there, and the front reads the claim
again on its own thread path, where the library is. A cell whose front has none is told so, and declines where it is.

What a library answers is not in the packet and not in this code, so while one is in use no verdict is memoised (bucket.py).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol, Tuple


class Library(Protocol):
    """What a host hands over. Any object with these three methods will do."""

    def pronunciations(self, word: str) -> Optional[Tuple[List[str], str]]: ...

    def etymologies(self, word: str) -> Optional[Tuple[List[str], str]]: ...

    def strongs(self, number: str) -> Optional[Dict[str, Any]]: ...


def passage(ref: str) -> Optional[Tuple[str, str]]:
    """(the words, the edition's name) of a cited passage from the library in use, or None: with no library, with one
    that holds no passages, or for a passage it does not hold."""
    held = current()
    look = getattr(held, "passage", None) if held is not None else None
    return look(ref) if look is not None else None


class NeedsTheLibrary(BaseException):
    """A check in a cell reached for the library, which only the front holds. A BaseException, so no check's
    `except Exception` can read it as a miss: the cell answers with it, and the front reads the claim again."""


_held: Optional[Library] = None
_in_the_front = False


def use(library: Optional[Library]) -> None:
    """Hand the engine a library for the rest of this process; None takes it back."""
    global _held
    _held = library


def current() -> Optional[Library]:
    """The library in use, or None. In a cell whose front holds one, NeedsTheLibrary."""
    if _in_the_front:
        raise NeedsTheLibrary()
    return _held


def is_in_the_front(held: bool) -> None:
    """Said in a cell before each read: does the front that asked hold a library?"""
    global _in_the_front
    _in_the_front = held
