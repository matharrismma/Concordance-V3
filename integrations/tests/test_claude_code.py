"""The Claude Code hook, run as Claude Code runs it: a process that reads an event on stdin and answers in JSON."""
import json
import os
import subprocess
import sys

import pytest

from concordance_integrations import claude_code as hook

GOOD = "129.99 * (1 - 0.35) * 1.0825 = 91.46"
SWAPPED = "129.99 * (1 - 0.35) * 1.0825 = 91.64"


def _answer(*lines):
    return "You pay about **$91.46**.\n\n```check\n" + "\n".join(lines) + "\n```"


def _stop(text, **more):
    return hook.answer_to({"hook_event_name": "Stop", "last_assistant_message": text, **more})


@pytest.mark.parametrize("line", [
    GOOD,
    "245,000 * (0.05875/12) / (1 - (1 + 0.05875/12)^-180) = 2,050.94",
    "$350 × ((1 + 0.042/12)^96 − 1) ÷ (0.042/12) ≈ $39,852",
    "188 * 703 / 70^2 = 27.0",
    "(1585 - 1465) / 1465 = 8.2%",
    "15% * 740 = 111",
    "412 / 13.8 = 29.9 mpg",
    "40 - 45 = -5",
])
def test_a_line_that_holds_is_counted_and_the_answer_stands(line):
    assert hook.read(_answer(line)) == ([line], [], [])
    assert _stop(_answer(line)) == {"systemMessage": "Concordance: 1 calculation recomputed and held."}


@pytest.mark.parametrize("line", [
    SWAPPED,
    "245000 * (0.05875/12) / (1 - (1 + 0.05875/12)^-180) = 2050.87",        # what a small model really answered
    "(1585 - 1465) / 1465 = 8.9%",
    "12 * 15 = 181",
])
def test_a_line_that_does_not_hold_sends_the_answer_back_once(line):
    said = _stop(_answer(GOOD, line))
    assert said["decision"] == "block" and line in said["reason"] and GOOD not in said["reason"]
    again = _stop(_answer(GOOD, line), stop_hook_active=True)
    assert "decision" not in again and f"does not hold: {line}" in again["systemMessage"]


@pytest.mark.parametrize("line", [
    "ceil(8.33) = 9", "boxes = 9", "2 + 2", "2 * 3 = 6 * 7 = 42", "3 * 4 = 12 million", "2 + = 5", "1/0 = 5", "x * 2 = 4",
    "1,5 * 2 = 3", "2(3) = 6", "9**9**9**9 = 1",
])
def test_a_line_that_cannot_be_read_is_named_and_never_held_against_the_answer(line):
    found = hook.read(_answer(line))
    assert found.broken == [] and found.held == [] and found.unread == [line]
    assert _stop(_answer(line)) == {"systemMessage": f"Concordance: not checked: {line}."}


def test_a_claim_in_the_sentence_itself_is_read_too():
    assert _stop("A 15% tip on $64 is $9.60.") == {"systemMessage": "Concordance: 1 calculation recomputed and held."}
    assert _stop("A 15% tip on $64 is $9.90.")["decision"] == "block"


@pytest.mark.parametrize("text", ["", "I renamed the function and the tests pass.", "Version 3.12 fixed 4 of the 9 issues.",
                                  "```python\nx = 2 + 2\n```", "```\n2 + 2 = 5 is what the old code printed\n```"])
def test_where_nothing_was_checked_nothing_is_said(text):
    assert _stop(text) == {}


def test_the_session_opens_with_the_request_and_its_own_example_holds():
    said = hook.answer_to({"hook_event_name": "SessionStart", "source": "startup"})["hookSpecificOutput"]
    assert said["hookEventName"] == "SessionStart" and GOOD in said["additionalContext"]


def _run(stdin: bytes):
    p = subprocess.run([sys.executable, "-m", "concordance_integrations.claude_code"], input=stdin, capture_output=True,
                       env={**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}, timeout=120)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_the_command_answers_an_event_and_a_failure_of_ours_lets_the_answer_stand():
    event = {"hook_event_name": "Stop", "stop_hook_active": False, "last_assistant_message": _answer("7 × 8 = 54")}
    assert _run(json.dumps(event, ensure_ascii=False).encode("utf-8"))["decision"] == "block"
    for broken in (b"", b"not json", b"[]"):
        assert "could not check" in _run(broken)["systemMessage"]
