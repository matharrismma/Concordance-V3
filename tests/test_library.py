"""A host's library (src/concordance_core/library.py): the checks that have to look something up ask it, and only it.

Every check that reads one is run three ways: with none it declines, with one it decides a true claim and a false one,
and with none again it declines again. Then the ways that could go wrong: a word nobody holds, a library that cannot be
read, a read in a cell, where the library is not, and the memo, whose key cannot name it.
"""
from __future__ import annotations

import threading
from typing import Any, Dict

import pytest

from concordance_core import bucket, cells, derivation as D, library

SOUNDS = {"light": ["L AY1 T"], "night": ["N AY1 T"], "knight": ["N AY1 T"], "table": ["T EY1 B AH0 L"],
          "break": ["B R EY1 K"], "either": ["IY1 DH ER0", "AY1 DH ER0"]}
ORIGINS = {"muscle": ["F., fr. L. musculus a muscle, a little mouse, dim. of mus a mouse."]}
LEXICON = {
    "G25": {"word": "ἀγαπάω", "transliteration": "agapáō", "derivation": "perhaps from ἄγαν (much) (or compare G5689)",
            "definition": "to love (in a social or moral sense)"},
    "G26": {"word": "ἀγάπη", "transliteration": "agápē", "derivation": "from G25 (ἀγαπάω)",
            "definition": "love, i.e. affection or benevolence; specially (plural) a love-feast"},
    "G2564": {"word": "καλέω", "transliteration": "kaléō", "derivation": "akin to the base of G2753", "definition": "to call"},
    "G2821": {"word": "κλῆσις", "transliteration": "klēsis", "derivation": "from a shorter form of G2564 (καλέω)",
              "definition": "an invitation (figuratively)"},
    "G3850": {"word": "παραβολή", "transliteration": "parabolḗ", "derivation": "from G3846", "definition": "a similitude"},
    "G3875": {"word": "παράκλητος", "transliteration": "paráklētos", "derivation": "", "definition": "an intercessor"},
    "G5689": {"word": "ἐφικνέομαι", "transliteration": "ephiknéomai", "derivation": "", "definition": "to arrive upon"},
    "H430": {"word": "אֱלֹהִים", "transliteration": "ʼĕlôhîym", "derivation": "plural of H433",
             "definition": "gods in the ordinary sense; but specifically used of the supreme God; also the wares of war",
             "occurrence_count": 2600, "counted_in": "the tagged Hebrew text"},
    "G9999": {"occurrence_count": 0},
}

PASSAGES = {"John 1:1": "In the beginning was the Word, and the Word was with God, and the Word was God."}


class Shelf:
    """A library that can never cross to another process: it holds a lock, as a real one's store would."""

    def __init__(self) -> None:
        self.lock, self.asked = threading.Lock(), []

    def _look(self, held: Dict[str, Any], key: str) -> Any:
        with self.lock:
            self.asked.append(key)
        return held.get(key)

    def pronunciations(self, word):
        held = self._look(SOUNDS, word)
        return held and (held, "the sounds")

    def etymologies(self, word):
        held = self._look(ORIGINS, word)
        return held and (held, "the origins")

    def strongs(self, number):
        return self._look(LEXICON, number)

    def passage(self, ref):
        held = self._look(PASSAGES, ref)
        return held and (held, "a test edition")


# what is asked -> (a true claim, a false one), each a packet any caller could send
CLAIMS = {
    "syllables": ({"word": "table", "claimed_syllables": 2}, {"word": "table", "claimed_syllables": 3}),
    "rhyme": ({"word_a": "light", "word_b": "night", "claimed_rhyme": True}, {"word_a": "light", "word_b": "table", "claimed_rhyme": True}),
    "homophone": ({"word_a": "night", "word_b": "knight", "claimed_homophone": True},
                  {"word_a": "night", "word_b": "light", "claimed_homophone": True}),
    "stress": ({"word": "table", "claimed_stress_syllable": 1}, {"word": "table", "claimed_stress_syllable": 2}),
    "silent letter": ({"word": "knight", "letter": "k", "claimed_silent": True}, {"word": "table", "letter": "t", "claimed_silent": True}),
    "vowel sound": ({"word": "light", "claimed_vowel_sound": "long i"}, {"word": "light", "claimed_vowel_sound": "long a"}),
    "edge sound": ({"word": "knight", "claimed_edge_sound": "n", "position": "first"},
                   {"word": "knight", "claimed_edge_sound": "k", "position": "first"}),
    "origin": ({"word": "muscle", "claimed_language": "latin", "claimed_gloss": "little mouse"},
               {"word": "muscle", "claimed_language": "greek"}),
    "a number resolves": ({"strongs": "G26"}, None),
    "word count": ({"strongs": "H430", "claimed_count": 2600}, {"strongs": "H430", "claimed_count": 200}),
    "transliteration": ({"strongs": "G26", "transliteration_claim": "agape"}, {"strongs": "G26", "transliteration_claim": "phileo"}),
    "gloss": ({"strongs": "G26", "gloss_claim": "love"}, {"strongs": "G26", "gloss_claim": "horse"}),
    # neither of these is ever refuted: a derivation the lexicon does not give is no proof that there is none, and a root
    # nobody holds is no proof that it is no word
    "cognate": ({"cognate_pair": ["G25", "G26"]}, None),
    # a quotation that does not match is declined, never refuted: another edition may word the passage as quoted
    "quotation": ({"passage_ref": "John 1:1", "claimed_quotation": "and the Word was with God"}, None),
    "morphology": ({"word": "unbreakable", "claimed_prefixes": ["un"], "claimed_root": "break", "claimed_suffixes": ["able"]}, None),
}


def step(spec: Dict[str, Any]) -> Dict[str, Any]:
    words = "word" in spec or "word_a" in spec
    return {"id": "w", "domain": "wordcraft" if words else "linguistics",
            "spec": {"WORD_VERIFY" if words else "LING_VERIFY": spec}}


def read(spec: Dict[str, Any]) -> Dict[str, Any]:
    r = D.verify_derivation([step(spec)])
    return dict(r["trail"][0], verdict=r["verdict"])


@pytest.fixture(autouse=True)
def no_library_is_left_in_use():
    yield
    library.use(None)


@pytest.fixture
def shelf():
    library.use(Shelf())
    return library.current()


@pytest.mark.parametrize("asked", list(CLAIMS))
def test_a_library_turns_a_declined_answer_into_a_verdict(asked):
    true, false = CLAIMS[asked]
    before = read(true)
    assert before["verdict"] == "INCOMPLETE"
    library.use(Shelf())
    assert read(true)["verdict"] == "HOLDS"
    assert false is None or read(false)["verdict"] == "BROKEN"
    library.use(None)
    after = read(true)
    assert (after["verdict"], after["detail"]) == (before["verdict"], before["detail"])


def test_the_verdict_names_whose_word_it_took(shelf):
    assert "the sounds" in read(CLAIMS["syllables"][0])["detail"]
    assert "the origins" in read(CLAIMS["origin"][0])["detail"]


def test_any_pronunciation_held_counts_and_the_first_is_the_one_syllables_are_counted_on(shelf):
    for sound in ("long e", "long i"):
        assert read({"word": "either", "claimed_vowel_sound": sound})["verdict"] == "HOLDS"
    assert "IY1 DH ER0" in read({"word": "either", "claimed_syllables": 2})["detail"]


def test_what_the_packet_gives_is_read_and_the_library_is_not_asked(shelf):
    assert read({"word": "table", "claimed_syllables": 2, "pronunciation": "T EY1 B AH0 L"})["verdict"] == "HOLDS"
    assert read({"word": "muscle", "claimed_language": "latin", "etymology": "L. musculus"})["verdict"] == "HOLDS"
    assert shelf.asked == []


@pytest.mark.parametrize("spec, says", [
    ({"word": "zyzzyva", "claimed_syllables": 3}, "holds no pronunciation of 'zyzzyva'"),
    ({"word": "zyzzyva", "claimed_language": "latin"}, "holds no etymology of 'zyzzyva'"),
    ({"word": "unzyzzyva", "claimed_prefixes": ["un"], "claimed_root": "zyzzyva"}, "holds no pronunciation of it"),
    ({"strongs": "G4242"}, "says nothing of G4242"), ({"strongs": "G9999", "claimed_count": 0}, "says nothing of G9999")])
def test_a_word_the_library_does_not_hold_is_declined_and_never_called_wrong(shelf, spec, says):
    r = read(spec)
    assert r["verdict"] == "INCOMPLETE" and says in r["detail"] and shelf.asked


# each was a wrong answer of the engine this core was split from, found on its own lexicon the day the library was handed over
@pytest.mark.parametrize("spec, verdict", [
    ({"strongs": "H430", "gloss_claim": "the horse"}, "BROKEN"),                # was HOLDS, on the word "the"
    ({"strongs": "G26", "gloss_claim": "hatred or love"}, "INCOMPLETE"),        # was HOLDS, on half of it
    ({"strongs": "G26", "gloss_claim": "not love"}, "INCOMPLETE"),
    ({"strongs": "H430", "gloss_claim": "ware"}, "HOLDS"), ({"strongs": "G2564", "gloss_claim": "recall"}, "BROKEN"),
    ({"strongs": "G25", "gloss_claim": "loves"}, "HOLDS"), ({"strongs": "G26", "gloss_claim": "loving"}, "HOLDS"),
    ({"strongs": "G2564", "gloss_claim": "calling"}, "HOLDS"), ({"strongs": "G26", "gloss_claim": "the"}, "INCOMPLETE"),
    ({"cognate_pair": ["G25", "G2821"]}, "INCOMPLETE"),                         # was HOLDS: "G25" is inside "G2564"
    ({"cognate_pair": ["G3850", "G3875"]}, "INCOMPLETE"),                       # was HOLDS: both begin with a preposition
    ({"cognate_pair": ["G25", "G5689"]}, "INCOMPLETE"),                         # the lexicon says "compare", and "perhaps"
    ({"cognate_pair": ["g2821", "g2564"]}, "HOLDS"),
    ({"strongs": "H430", "transliteration_claim": "elohim"}, "INCOMPLETE"),     # was BROKEN: another scheme, and the usual one
    ({"strongs": "H430", "transliteration_claim": "elohiym"}, "HOLDS"),
    ({"strongs": "G26", "claimed_count": 36}, "INCOMPLETE"),                    # was HOLDS, on the part of the text it held
])
def test_a_lexicon_entry_proves_what_it_says_and_no_more(shelf, spec, verdict):
    assert read(spec)["verdict"] == verdict


@pytest.mark.parametrize("spec", [
    {"word": "table", "claimed_letters": 5, "claimed_syllables": 9}, {"word": "table", "claimed_letters": 5, "claimed_language": "greek"}])
def test_a_claim_nobody_could_look_up_is_not_confirmed_by_the_one_beside_it(spec):
    """The letters are right, so the step read HOLDS, and the claim beside them was never read."""
    r = read(spec)
    assert r["verdict"] == "INCOMPLETE" and "no library is in use here" in r["detail"]
    assert read(dict(spec, claimed_letters=6))["verdict"] == "BROKEN"


def test_a_count_names_the_text_it_was_counted_in(shelf):
    assert "the tagged Hebrew text" in read(CLAIMS["word count"][1])["detail"]


def test_with_no_library_the_reason_says_so():
    assert "no library is in use here" in read(CLAIMS["syllables"][0])["detail"]


@pytest.mark.parametrize("asked", ["syllables", "origin", "gloss"])
def test_a_library_that_cannot_be_read_is_our_failure_and_not_a_word_nobody_holds(shelf, monkeypatch, asked):
    def broken(self, held, key):
        raise OSError("the store is gone")
    monkeypatch.setattr(Shelf, "_look", broken)
    for spec in CLAIMS[asked]:
        r = read(spec)
        assert (r["verdict"], r["status"]) == ("SYSTEM_ERROR", "ERROR") and "the store is gone" in r["detail"]


# ── in a cell, where the library is not ──────────────────────────────────────────────────────────────
@pytest.fixture
def reads_in_cells(monkeypatch):
    """Every read goes to a cell; what the front then reads for itself is counted."""
    pool = cells.Cells(1, preload=("concordance_core.derivation",))
    in_the_front, submit = [], D._POOL.submit
    monkeypatch.setattr(cells, "active", lambda: pool)
    monkeypatch.setattr(D._POOL, "submit", lambda run: in_the_front.append(run) or submit(run))
    yield in_the_front
    pool.close()


def test_a_read_in_a_cell_gets_the_same_answers_as_one_on_a_thread(reads_in_cells):
    true, false = CLAIMS["rhyme"]
    assert read(true)["verdict"] == "INCOMPLETE" and reads_in_cells == []         # none to ask for: the cell declines
    library.use(Shelf())
    assert (read(true)["verdict"], read(false)["verdict"]) == ("HOLDS", "BROKEN")
    assert read(CLAIMS["gloss"][1])["verdict"] == "BROKEN"
    assert len(reads_in_cells) == 3                                                # and here the front read each again
    assert read({"word": "level", "claimed_letters": 5})["verdict"] == "HOLDS"
    assert len(reads_in_cells) == 3                                                # what needs no library stays in the cell
    library.use(None)
    assert read(true)["verdict"] == "INCOMPLETE" and len(reads_in_cells) == 3      # the same cell, told there is none now


def test_the_signal_passes_every_handler_a_check_has():
    library.is_in_the_front(True)
    try:
        for spec in (CLAIMS[a][0] for a in CLAIMS):
            with pytest.raises(library.NeedsTheLibrary):
                D._read_domain(step(spec)["domain"], step(spec)["spec"])
    finally:
        library.is_in_the_front(False)
    assert not issubclass(library.NeedsTheLibrary, Exception)


# ── the memo ─────────────────────────────────────────────────────────────────────────────────────────
def test_no_verdict_is_memoised_while_a_library_is_in_use(tmp_path, monkeypatch):
    """The key is the packet and the code. Kept, an answer with no library would be served to a host that has one, and
    one library's answer to another."""
    monkeypatch.setenv("CONCORDANCE_MEMO", "1")
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    true = CLAIMS["syllables"][0]
    assert read(true)["memo"]["stored"] and bucket.stats()["buckets"] == 1
    library.use(Shelf())
    r = read(true)
    assert r["verdict"] == "HOLDS" and r["memo"] == {"hit": False, "key": None, "reason": "a library is in use"}
    assert bucket.stats()["buckets"] == 1
    library.use(None)
    assert read(true)["verdict"] == "INCOMPLETE" and read(true)["memo"]["hit"]
