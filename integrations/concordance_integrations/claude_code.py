"""Claude Code: every calculation in an answer is worked out again before the answer is left to stand.

Two hooks, one command. Claude Code runs it at two moments and hands it what happened on stdin:

  SessionStart  Claude is asked to write its working as plain equations, in a block marked `check`. An everyday answer
                says "about $91.46" and leaves the price, the discount and the tax in the question, so without this
                there is nothing in it to check.
  Stop          the answer is finished. The engine recomputes each equation, and reads the rest of the text for claims
                of its own. One that does not hold sends the answer back once, with the counterexample. Then the
                answer stands either way, and the reader is told what held, what did not and what was not read.

Nothing is stored or sent anywhere, and no model is asked. What cannot be read is never held against the answer. Where
nothing was checked nothing is said, so silence means exactly that. A failure here is ours: it is reported, and the answer
stands. A right equation that answers the wrong question holds; this checks the arithmetic, not the choice of it.

In .claude/settings.json:

  {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "python -m concordance_integrations.claude_code"}]}],
             "Stop": [{"hooks": [{"type": "command", "command": "python -m concordance_integrations.claude_code"}]}]}}
"""
from __future__ import annotations

import json
import re
import sys
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

ASK = ("When an answer rests on numbers you worked out, end it with the working in a fenced code block marked `check`: one "
       "equation to a line, only digits, + - * / ^ and brackets on the left, one number on the right, for example "
       "`129.99 * (1 - 0.35) * 1.0825 = 91.46`. Put the figures you were given into the equation, not rounded ones. Each line "
       "is recomputed when you finish. Leave the block out when there is nothing to work out.")

_BLOCK = re.compile(r"^[ \t]*```[ \t]*check[ \t]*\n(.*?)^[ \t]*```[ \t]*$", re.M | re.S)
_FENCED = re.compile(r"^[ \t]*```.*?^[ \t]*```[ \t]*$", re.M | re.S)
_SIGNS = str.maketrans({"×": "*", "÷": "/", "−": "-", "–": "-", "≈": "=", "$": "", "`": ""})
_GROUPED = re.compile(r"(?<![\d.])\d{1,3}(?:,\d{3})+(?!\d)")
_SIDE = re.compile(r"[\d.+\-*/() ]+")
_VALUE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(%?)\s*([A-Za-z][A-Za-z/. ]*)?")
_SCALE = re.compile(r"\b(?:hundred|thousand|million|billion|trillion|dozen|[kKmMbB])\b")


class Read(NamedTuple):
    """What an answer's equations came to, each in the words it was written in."""
    held: List[str]
    broken: List[Tuple[str, str]]      # the equation, and what the engine found
    unread: List[str]


def equation(line: str) -> Optional[Tuple[str, str]]:
    """(left side, the value claimed) as the engine reads them, or None where the line is anything but one equation: a
    piece of it is not it."""
    plain = _GROUPED.sub(lambda m: m.group().replace(",", ""), line.translate(_SIGNS)).replace("^", "**")
    left, *rest = (side.strip() for side in plain.split("="))
    value = _VALUE.fullmatch(rest[0]) if len(rest) == 1 else None
    if value is None or _SCALE.search(value.group(3) or ""):
        return None
    left = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", left)
    if not _SIDE.fullmatch(left) or not re.search(r"\d", left):
        return None
    return (f"({left})*100" if value.group(2) else left), value.group(1)


def read(answer: str) -> Read:
    """Every equation in the answer's `check` blocks, recomputed, and every claim the engine finds in the rest. Other
    fenced code is not read: code is not what the answer says."""
    from concordance_core.audit import audit
    from concordance_core.config import EngineConfig

    from . import engine
    out = Read([], [], [])
    lines = [ln.strip(" \t`-*") for block in _BLOCK.findall(answer) for ln in block.splitlines()]
    steps: List[Dict[str, Any]] = []
    for line in filter(None, lines):
        sides = equation(line)
        if sides is None:
            out.unread.append(line)
        else:
            steps.append({"id": str(len(steps)), "domain": "mathematics", "claim": line, "spec": {
                "mode": "equality", "params": {"expr_a": sides[0], "expr_b": sides[1], "claimed_literal": sides[1]}}})
    checked = list(engine.verify(steps=steps, seal=False)["trail"]) if steps else []
    checked += audit(_FENCED.sub("", answer), EngineConfig(), seal=False)["results"]
    for step in checked:
        if step["status"] == "CONFIRMED":
            out.held.append(step["claim"])
        elif step["status"] == "MISMATCH":
            out.broken.append((step["claim"], step["detail"]))
        else:
            out.unread.append(step["claim"])
    return out


def _count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def report(found: Read) -> str:
    """One line for the reader, or nothing where nothing was checked."""
    said = []
    if found.held:
        said.append(f"{_count(len(found.held), 'calculation')} recomputed and held")
    if found.broken:
        said.append("does not hold: " + "; ".join(claim for claim, _why in found.broken))
    if found.unread:
        said.append("not checked: " + "; ".join(found.unread))
    return "Concordance: " + ". ".join(said) + "." if said else ""


def answer_to(event: Dict[str, Any]) -> Dict[str, Any]:
    """What Claude Code is told, for one event."""
    if event.get("hook_event_name") == "SessionStart":
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ASK}}
    found = read(str(event.get("last_assistant_message") or ""))
    if found.broken and not event.get("stop_hook_active"):      # once: an answer is never held in a loop
        wrong = "\n".join(f"- {claim}\n  {why}" for claim, why in found.broken)
        return {"decision": "block", "reason": (
            f"Recomputed, these do not hold:\n{wrong}\nGive the answer again with the right figures. If a line was only "
            "rounded along the way, write it with the full figures.")}
    said = report(found)
    return {"systemMessage": said} if said else {}


def main() -> int:
    sys.stdin.reconfigure(encoding="utf-8")
    try:
        out = answer_to(json.load(sys.stdin))
    except Exception as e:      # ours, whatever it is: the answer stands and the reader is told it was not checked
        out = {"systemMessage": f"Concordance could not check this answer ({type(e).__name__}: {e})."}
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
