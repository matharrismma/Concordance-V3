"""The scoring of tools/claude_code_arms.py, on runs whose outcome is known: the table is only as good as its judge."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import claude_code_arms as arms  # noqa: E402
from claude_code_tasks import TASKS  # noqa: E402

JACKET = next(t for t in TASKS if t.name == "jacket")                 # 134.2709
GOOD = "```check\n189.95 * (1 - 0.35) * 1.0875 = 134.27\n```\nAnswer: $134.27"
SLIP = "```check\n189.95 * (1 - 0.35) * 1.0875 = 134.72\n```\nAnswer: $134.72"
ROUNDED = "```check\n123.4 * 1.0875 = 134.27\n```\nAnswer: 134.27"      # right, with a line that does not hold


def _row(arm, *said, calls=()):
    return {"task": "jacket", "arm": arm, "said": list(said), "calls": list(calls), "seconds": 1.0, "tokens": 10, "cost": 0.01}


def _true(row):
    return {k for k, v in arms.judge(row).items() if v is True}


def test_every_task_is_answered_by_its_own_numbers_and_named_once():
    assert len(TASKS) == 40 == len({t.name for t in TASKS})
    for t in TASKS:
        assert arms.right(t, "Answer: " + ", ".join(f"{w:.2f}" for w in t.want)), t.name
        assert not arms.right(t, "Answer: " + ", ".join(f"{w * 1.02 + 1:.2f}" for w in t.want)), t.name


@pytest.mark.parametrize("line, got", [("Answer: $1,793.63", [1793.63]), ("so\n**Answer:** 1204 g, 878 ml", [1204, 878]),
                                       ("Answer: 1\nAnswer: 2", [2]), ("134.27", None)])
def test_the_answer_is_read_off_its_own_last_line(line, got):
    assert arms.answered(line) == got


@pytest.mark.parametrize("row, true", [
    (_row("alone", "Answer: 134.27"), {"right"}),
    (_row("alone", "Answer: 134.72"), set()),
    (_row("hook", GOOD), {"right", "recomputed"}),
    (_row("hook", "Answer: 134.72"), set()),                                        # no working: nothing was checked
    (_row("hook", SLIP, GOOD), {"right", "recomputed", "mended"}),
    (_row("hook", SLIP, SLIP), {"told"}),
    (_row("hook", ROUNDED, GOOD), {"right", "recomputed", "false alarm"}),
    (_row("mcp", "Let me check.", "Answer: 134.27", calls=[{"tool": "verify", "input": {"claim": "134.27 = 1"}},
                                                           {"result": '{"verdict": "BROKEN"}'}]), {"right", "recomputed"}),
    (_row("mcp", "Answer: 134.27", calls=[{"tool": "verify", "input": {"claim": "x 134.27"}}, {"result": '{"verdict": "INCOMPLETE"}'}]),
     {"right"}),
])
def test_each_outcome_is_counted_as_what_it_is(row, true):
    assert _true(row) == true


def test_the_record_is_what_the_kept_answers_come_to():
    kept = ROOT / "tests" / "fixtures" / "claude_code_arms_2026-12-11.jsonl"
    rows = [json.loads(line) for line in kept.read_text(encoding="utf-8").splitlines()]
    assert {(r["task"], r["arm"]) for r in rows} == {(t.name, arm) for t in arms.TASKS for arm in arms.ARMS} and len(rows) == 120
    assert arms.table(rows) in (ROOT / "MEASURED.md").read_text(encoding="utf-8")


def test_a_run_is_read_from_what_claude_code_prints_and_the_table_counts_it(monkeypatch):
    events = [{"type": "system"}, {"type": "assistant", "message": {"content": [{"type": "text", "text": SLIP}]}},
              {"type": "user", "message": {"content": "Stop hook feedback: ..."}},
              {"type": "assistant", "message": {"content": [{"type": "text", "text": GOOD}]}},
              {"type": "result", "is_error": False, "usage": {"output_tokens": 90}, "total_cost_usd": 0.02, "modelUsage": {"m": {}}}]
    seen = {}

    def ran(command, **kw):
        seen.update(command=command, **kw)
        return subprocess.CompletedProcess(command, 0, "\n".join(map(json.dumps, events)), "")
    monkeypatch.setattr(arms.subprocess, "run", ran)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "the one this was started from")
    row = arms.ask(JACKET, "hook", "claude", "haiku")
    assert row["said"] == [SLIP, GOOD] and row["tokens"] == 90 and seen["input"].startswith(JACKET.ask)
    assert not [k for k in seen["env"] if k.startswith(("CLAUDE", "ANTHROPIC"))]
    assert "| hook | 1 of 1 | 0 | 0 | 1 | 0 | 1 |" in arms.table([row]) and "Wrong at the end: none." in arms.table([row])
    events[-1]["is_error"] = True
    with pytest.raises(RuntimeError, match="jacket/hook"):
        arms.ask(JACKET, "hook", "claude", "haiku")
