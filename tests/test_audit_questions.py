"""The questions a report puts back to the writer (audit.questions): templates keyed to findings, never the answer."""
import re

from concordance_core.audit import MAX_QUESTIONS, audit, questions
from concordance_core.http_api import _CONFIG

TEXT = ("Studies show remote workers are 40% more productive. A $200,000 loan at 6% for 30 years costs $1,500 a "
        "month. The team has five members: Ann, Bob and Cy. 12 + 15 = 28, so 28 * 2 = 56. It was founded in 1998 "
        "and is the largest firm in the county. Experts say we should expand. It is not true that 2 + 2 = 5. "
        "Revenue may reach $4 million.")


def _r(text):
    return audit(text, _CONFIG, seal=False)


def test_every_finding_gets_one_question_most_pressing_first():
    qs = _r(TEXT)["questions"]
    kinds = [q["kind"] for q in qs]
    assert kinds[:3] == ["broken"] * 3
    assert kinds.index("rests_on_broken") < kinds.index("declined") < kinds.index("unnamed_authority")
    for k in ("superlative", "dated_event", "opinion", "hedge"):
        assert k in kinds
    assert kinds.count("unnamed_authority") == 2
    for q in qs:
        assert set(q) == {"kind", "about", "question", "settles"} and "?" in q["question"]


def test_a_question_never_gives_the_recomputed_answer():
    r = _r("A $200,000 loan at 6% for 30 years costs $1,500 a month. 12 + 15 = 28.")
    assert r["verdict"] == "BROKEN"
    text = " ".join(q["question"] for q in r["questions"])
    assert "1,199" not in text and "27" not in text
    assert any("1,199" in x["detail"] for x in r["results"])       # the answer stays in the results


def test_list_count_asks_which_is_right_with_the_writers_numbers():
    q = _r("The team has five members: Ann, Bob and Cy.")["questions"]
    assert [x["kind"] for x in q] == ["broken"]                      # the count flag is not asked twice
    assert "You say 5, and the list that follows names 3" in q[0]["question"]


def test_quote_loses_the_comma_it_ended_on():
    q = _r("12 + 15 = 28, so 28 * 2 = 56.")["questions"]
    assert q[0]["about"] == "12 + 15 = 28" and "'12 + 15 = 28'" in q[0]["question"]


def test_holding_text_asks_nothing():
    r = _r("12 + 15 = 27.")
    assert r["verdict"] == "HOLDS" and r["questions"] == []


def test_nothing_checkable_still_asks_about_flags():
    r = _r("Experts say the plant is the oldest mill in the state.")
    assert r["verdict"] == "NOTHING_TO_CHECK"
    assert {q["kind"] for q in r["questions"]} == {"unnamed_authority", "superlative"}
    assert _r("Nothing here.")["questions"] == []


def test_capped_and_deterministic():
    text = " ".join(f"{a} + {a} = {2 * a + 1}." for a in range(1, 30))
    a, b = _r(text)["questions"], _r(text)["questions"]
    assert a == b and len(a) == MAX_QUESTIONS


def test_pure_on_its_inputs():
    flags = [{"kind": "hedge", "phrase": "might", "sentence": "It might rain.", "status": "UNCHECKABLE", "reason": ""}]
    q = questions([], flags, [], [])
    assert q == [{"kind": "hedge", "about": "It might rain.", "settles": "whether this is a claim at all",
                  "question": "Are you saying it or not? 'It might rain' says 'might', which leaves it open. If you "
                              "mean it as fact, what makes you sure? If not, what would settle it?"}]
    assert questions([{"claim": "x", "status": "ERROR"}], [], [], [
        {"claim": "x", "need": ["rate"]}]) == [{"kind": "missing_fact", "about": "x",
                                                "question": "What is the rate behind 'x'?",
                                                "settles": "the missing fact, which lets the check run"}]


def test_front_page_shows_questions_and_hides_the_working():
    from concordance_core.http_api import _front_html
    page = _front_html()[2].decode()
    assert "Questions for you" in page and re.search(r"Try the question first", page)
    # an answer box under each question rewrites the sentence it is about and checks the whole text again
    assert "Check my answer" in page and "Before your answer: " in page and 'id="sampletext"' in page


def test_front_page_seal_link_opens_the_readable_page():
    # a person who clicks the seal gets the receipt page, not raw JSON; the hash in the link is unchanged
    from concordance_core.http_api import _front_html
    page = _front_html()[2].decode()
    assert "r.seal.content_hash))+'?html=1'" in page


def test_front_page_sample_opens_as_a_guess():
    # the visitor picks the sentence they think breaks; the answer comes from the same sample report, then it shows
    from concordance_core.http_api import _front_html
    page = _front_html()[2].decode()
    assert 'id="guess"' in page and "Which sentence? Tap it." in page and "Just show me" in page
    assert "x.status==='MISMATCH'" in page and "That is a different finding from wrong." in page
