"""Does the automatic check help? Forty everyday number questions, asked of Claude Code three ways:

  alone   Claude by itself
  mcp     with this engine connected as an MCP server, which Claude calls if it chooses to
  hook    with the Claude Code hook (integrations/concordance_integrations/claude_code.py), which always runs

Every run is one `claude -p` in an empty folder, with none of the person's own settings and no other tool (no shell, so no
calculator), on the sign-in Claude Code already has. The questions and their answers are in claude_code_tasks.py, fixed
before the first run, and so is the scoring below.

  python tools/claude_code_arms.py run out.jsonl [--arm hook] [--model haiku] [--task mortgage] [--claude PATH]
  python tools/claude_code_arms.py table out.jsonl

`run` skips what the file already holds, so it can be stopped and started. What the table counts:

  right            every wanted number is on the last "Answer:" line, within the task's tolerance
  wrong            it is not, and the reader is not told. `told` beside it: wrong, and the hook's line says a figure
                   does not hold
  mended           the first answer was wrong and the last is right, after the hook sent it back
  sent back right  the first answer was right and was sent back anyway: a false alarm, whatever came of it
  recomputed       the answer's own numbers were worked out by the engine: on the right of a line that held (hook), or in a
                   claim a tool call settled (mcp). Everything else reached the reader unchecked

The line under the table was added after the first run (2026-12-11), to see what those scores had let through: an answer
is exact where it is right to the last digit it gives, with no tolerance.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
for _p in ("src", "integrations", "tools"):
    sys.path.insert(0, str(ROOT / _p))

from claude_code_tasks import TASKS, Task  # noqa: E402
from concordance_integrations import claude_code as hook  # noqa: E402

ARMS = ("alone", "mcp", "hook")
LAST = "\n\nEnd with one line that starts with `Answer:` and gives only the number, or the numbers in the order asked."
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _command(arm: str, claude: str, model: str) -> List[str]:
    out = [claude, "-p", "--model", model, "--output-format", "stream-json", "--verbose", "--no-session-persistence",
           "--setting-sources", "project", "--tools", "", "--strict-mcp-config"]
    if arm == "mcp":
        server = {"command": sys.executable, "args": ["-m", "concordance_core", "mcp"]}
        out += ["--mcp-config", json.dumps({"mcpServers": {"concordance": server}}), "--allowedTools", "mcp__concordance"]
    if arm == "hook":
        run = [{"hooks": [{"type": "command", "command": f'"{Path(sys.executable).as_posix()}" -m concordance_integrations.claude_code'}]}]
        out += ["--settings", json.dumps({"hooks": {"SessionStart": run, "Stop": run}})]
    return out


def _environment(data: str) -> Dict[str, str]:
    """This process's, without what a Claude Code session it may have been started from has put in it."""
    kept = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "ANTHROPIC"))}
    path = os.pathsep.join(str(ROOT / p) for p in ("src", "integrations"))
    return {**kept, "PYTHONPATH": path, "PYTHONIOENCODING": "utf-8", "CONCORDANCE_DATA_DIR": data}


def ask(task: Task, arm: str, claude: str, model: str) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as data:
        began = time.perf_counter()
        p = subprocess.run(_command(arm, claude, model), input=task.ask + LAST, cwd=folder, env=_environment(data),
                           capture_output=True, text=True, encoding="utf-8", timeout=600)
        seconds = time.perf_counter() - began
    events = [json.loads(line) for line in p.stdout.splitlines() if line.startswith("{")]
    end = next((e for e in events if e.get("type") == "result"), {})
    if end.get("is_error") or not end:
        raise RuntimeError(f"{task.name}/{arm}: {end.get('result') or p.stderr[:300]}")
    said: List[str] = []
    calls: List[Dict[str, Any]] = []
    for e in events:
        for part in (e.get("message") or {}).get("content") or [] if e.get("type") in ("assistant", "user") else []:
            if isinstance(part, dict) and part.get("type") == "text" and e["type"] == "assistant":
                said.append(part["text"])
            elif isinstance(part, dict) and part.get("type") == "tool_use":
                calls.append({"tool": part.get("name"), "input": part.get("input")})
            elif isinstance(part, dict) and part.get("type") == "tool_result":
                calls.append({"result": part.get("content")})
    return {"task": task.name, "arm": arm, "model": sorted(end.get("modelUsage") or {}), "seconds": round(seconds, 1),
            "tokens": (end.get("usage") or {}).get("output_tokens"), "cost": end.get("total_cost_usd"), "said": said, "calls": calls}


def answered(text: str) -> Optional[List[float]]:
    """The numbers on the last `Answer:` line, or None where there is no such line."""
    lines = re.findall(r"^[\s*`>_]*Answer[\s*`_]*:(.*)$", text, re.M | re.I)
    return [float(n) for n in _NUMBER.findall(lines[-1].replace(",", ""))] if lines else None


def right(task: Task, text: str) -> bool:
    got = answered(text) or []
    return all(any(abs(g - w) <= task.within + 1e-9 for g in got) for w in task.want)


def _recomputed(task: Task, row: Dict[str, Any], last: str) -> bool:
    got = answered(last) or []
    if row["arm"] == "hook":
        values = [float(sides[1]) for sides in map(hook.equation, hook.read(last).held) if sides]
    else:
        settled = [c for c in row["calls"] if "result" in c and re.search(r'\\?"verdict\\?": *\\?"(HOLDS|BROKEN)', json.dumps(c["result"]))]
        values = [float(n) for c in row["calls"] if "input" in c and settled for n in _NUMBER.findall(json.dumps(c["input"]).replace(",", ""))]
    return bool(got) and all(any(abs(g - v) <= task.within + 0.0051 for v in values) for g in got)


def judge(row: Dict[str, Any]) -> Dict[str, Any]:
    task = next(t for t in TASKS if t.name == row["task"])
    answers = [t for t in row["said"] if answered(t) is not None] or row["said"][-1:] or [""]
    first, last = answers[0], answers[-1]
    back = row["arm"] == "hook" and bool(hook.read(first).broken)
    return {"kind": task.kind, "right": right(task, last), "told": row["arm"] == "hook" and bool(hook.read(last).broken),
            "mended": back and not right(task, first) and right(task, last), "false alarm": back and right(task, first),
            "recomputed": _recomputed(task, row, last)}


def exact(task: Task, text: str) -> bool:
    """Right to the last digit the answer gives: within half a unit of it."""
    lines = re.findall(r"^[\s*`>_]*Answer[\s*`_]*:(.*)$", text, re.M | re.I)
    given = _NUMBER.findall(lines[-1].replace(",", "")) if lines else []
    return bool(given) and all(any(abs(float(g) - w) <= 0.5 * 10.0 ** -len(g.partition(".")[2]) + 1e-9 for g in given) for w in task.want)


def second_look(rows: List[Dict[str, Any]]) -> str:
    """What the fixed scores do not show, per way of asking."""
    out = []
    for arm in ARMS:
        mine = [(r, next(t for t in TASKS if t.name == r["task"])) for r in rows if r["arm"] == arm]
        if mine:
            first = sum(exact(t, next((s for s in r["said"] if answered(s) is not None), "")) for r, t in mine)
            last = sum(exact(t, r["said"][-1]) for r, t in mine)
            called = sum(any("tool" in c for c in r["calls"]) for r, _t in mine)
            warned = sum(judge(r)["told"] and judge(r)["right"] for r, _t in mine)
            out.append(f"{arm}: exact at first {first}, at the end {last}; called a tool {called}; right and told it does not hold {warned}")
    return "Second look. " + ". ".join(out) + "."


def table(rows: List[Dict[str, Any]]) -> str:
    out = ["| | right | wrong, untold | wrong, told | mended | sent back right | recomputed | seconds (median) | tokens out | cost |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for arm in ARMS:
        mine = [(r, judge(r)) for r in rows if r["arm"] == arm]
        if mine:
            def n(key: str) -> int:
                return sum(bool(j[key]) for _r, j in mine)
            told = sum(j["told"] and not j["right"] for _r, j in mine)
            out.append(f"| {arm} | {n('right')} of {len(mine)} | {len(mine) - n('right') - told} | {told} | {n('mended')} | {n('false alarm')} | "
                       f"{n('recomputed')} | {median(r['seconds'] for r, _j in mine):.1f} | {sum(r['tokens'] or 0 for r, _j in mine):,} | "
                       f"${sum(r['cost'] or 0 for r, _j in mine):.2f} |")
    missed = [f"{r['task']} ({r['arm']}, {j['kind']})" for r in rows for j in (judge(r),) if not j["right"]]
    return "\n".join(out) + "\n\nWrong at the end: " + (", ".join(missed) or "none") + ".\n\n" + second_look(rows)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("run", "table"))
    ap.add_argument("file", type=Path)
    ap.add_argument("--arm", choices=ARMS, action="append")
    ap.add_argument("--task", action="append")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--claude", default="claude")
    ap.add_argument("--at-once", type=int, default=4)
    a = ap.parse_args(argv)
    rows = [json.loads(line) for line in a.file.read_text(encoding="utf-8").splitlines()] if a.file.exists() else []
    if a.what == "run":
        have = {(r["task"], r["arm"]) for r in rows}
        todo = [(t, arm) for arm in a.arm or ARMS for t in TASKS if (t.name, arm) not in have and t.name in (a.task or [t.name])]
        with ThreadPoolExecutor(a.at_once) as pool, a.file.open("a", encoding="utf-8", newline="\n") as out:
            for row in pool.map(lambda job: ask(*job, a.claude, a.model), todo):
                rows.append(row)
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
    print(table(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
