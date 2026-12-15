"""THE ONE CLOCK (2026-12-04).

Every part of the core that needs the instant reads concordance_core/clock.py. Before this the host's clock was read
separately in eight modules. Two things are pinned here:

  * no module of the package but clock.py reads the host's clock for itself (every source file is parsed);
  * READERS is every place that reads the one clock, by file, function and what it reads. A new reader fails the
    test until it is listed with what it is for, and each listed reader is shown to take the clock's reading.

A span (a timeout, a rate) is not the instant: time.monotonic, time.perf_counter and time.sleep are not the clock,
and neither is working on an instant that was given (time.gmtime(seconds), datetime.fromisoformat(text)).
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from concordance_core import clock, engine, ledger, notary, telemetry
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify_derivation
from concordance_core.mcp import server as S
from concordance_core.verifiers import spec as registered

PKG = Path(clock.__file__).resolve().parent
T0 = 1796411251                                   # 2026-12-04T19:07:31Z
LATER = 1796500000                                # 2026-12-05T19:46:40Z

# file, function, what it reads: what the reading is for
READERS = {
    ("mcp/server.py", "_call_tool", "stated"): "the instant a judging reply states (judged_at)",
    ("ledger.py", "seal_to_ledger", "now"): "the stamp on a ledger link",
    ("bucket.py", "store", "now"): "when a memo entry was first worked out",
    ("notary.py", "<module>", "now"): "the notary's receipt time: its `clock` is the one clock's `now`",
    ("transparency.py", "envelope", "now"): "the issuance time in a signed envelope",
    ("telemetry.py", "record", "now"): "the time on an activity line",
    ("verifiers/spec.py", "admit", "now"): "when a registered check was admitted (the operator's path, not a check)",
    ("engine.py", "_run_validation", "now"): "the wait gate, when its caller gives no instant",
}

_HOST = {"time", "time_ns", "clock_gettime", "clock_gettime_ns"}      # time.<these> are the host's clock
_NOW_IF_NOT_GIVEN = {"gmtime", "localtime", "ctime", "asctime"}       # read the clock when given no instant
_NOW = {"now", "utcnow", "today"}                                      # on datetime and date


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    return ".".join([node.id] + parts[::-1])


def host_clock_reads(source: str):
    """Every place `source` reads the host's clock for itself: [(line, what)]."""
    tree = ast.parse(source)
    time_mods, dt_names, direct = set(), set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "time":
                    time_mods.add(a.asname or "time")
                if a.name == "datetime":
                    dt_names.add(a.asname or "datetime")
        elif isinstance(node, ast.ImportFrom) and not node.level:
            if node.module == "time":
                for a in node.names:
                    direct[a.asname or a.name] = a.name
            if node.module == "datetime":
                for a in node.names:
                    if a.name in ("datetime", "date", "*"):
                        dt_names.add(a.asname or a.name)
    found = [(0, f"from time import {real}") for real in sorted(set(direct.values())) if real in _HOST or real == "*"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            base = _dotted(node.value)
            if base in time_mods and node.attr in _HOST:
                found.append((node.lineno, f"{base}.{node.attr}"))
            if node.attr in _NOW and base and base.split(".")[0] in dt_names:
                found.append((node.lineno, f"{base}.{node.attr}"))
        if isinstance(node, ast.Call):
            f, name = node.func, None
            if isinstance(f, ast.Attribute) and _dotted(f.value) in time_mods:
                name = f.attr
            elif isinstance(f, ast.Name) and f.id in direct:
                name = direct[f.id]
            given = len(node.args) + len(node.keywords)
            none_given = given == 1 and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value is None
            if name in _NOW_IF_NOT_GIVEN and (given == 0 or none_given):
                found.append((node.lineno, f"{name}() with no instant given"))
            if name == "strftime" and given < 2:
                found.append((node.lineno, "strftime() with no instant given"))
    return sorted(found)


def one_clock_reads(source: str, rel: str):
    """Every place `source` reads concordance_core/clock.py: {(file, function, what it reads)}."""
    tree = ast.parse(source)
    names, out = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            for a in node.names:
                if a.name == "clock" and ((node.level and not mod) or (not node.level and mod == "concordance_core")):
                    names.add(a.asname or "clock")
                elif mod.split(".")[-1] == "clock" and (node.level or mod.startswith("concordance_core")):
                    out.add((rel, "<import>", a.name))          # from .clock import now: a reader by another road
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "concordance_core.clock":
                    out.add((rel, "<import>", a.asname or a.name))

    def visit(node, func):
        for child in ast.iter_child_nodes(node):
            inside = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else func
            if isinstance(child, ast.Attribute) and isinstance(child.value, ast.Name) and child.value.id in names:
                out.add((rel, func, child.attr))
            visit(child, inside)

    visit(tree, "<module>")
    return out


def _sources():
    return [(p.relative_to(PKG).as_posix(), p.read_text(encoding="utf-8")) for p in sorted(PKG.rglob("*.py"))]


# ── the reader of the source reads what it should ──────────────────────────────

READS_THE_HOST = [
    "import time\nx = time.time()\n",
    "import time\nclock = time.time\n",                       # a reference kept for later is a read
    "import time as t\nx = int(t.time())\n",
    "import time\nx = time.time_ns()\n",
    "import time\nx = time.clock_gettime(0)\n",
    "from time import time\nx = time()\n",
    "from time import time as now\n",
    "from time import *\n",
    "import time\nx = time.gmtime()\n",
    "import time\nx = time.localtime()\n",
    "import time\nx = time.gmtime(None)\n",
    "import time\nx = time.ctime()\n",
    "import time\nx = time.asctime()\n",
    "import time\nx = time.strftime('%Y')\n",
    "from time import gmtime\nx = gmtime()\n",
    "from time import strftime\nx = strftime('%Y')\n",
    "from datetime import datetime\nx = datetime.now()\n",
    "from datetime import datetime, timezone\nx = datetime.now(timezone.utc)\n",
    "from datetime import datetime\nx = datetime.utcnow()\n",
    "from datetime import datetime\nx = datetime.today()\n",
    "from datetime import date\nx = date.today()\n",
    "from datetime import datetime as dt\nx = dt.now()\n",
    "import datetime\nx = datetime.datetime.now()\n",
    "import datetime\nx = datetime.date.today()\n",
    "import datetime as d\nx = d.datetime.utcnow()\n",
    "def f():\n    import time\n    return time.time()\n",
]
DOES_NOT = [
    "import time\nx = time.monotonic()\n",
    "import time\nx = time.perf_counter()\n",
    "import time\ntime.sleep(0.02)\n",
    "import time\nx = time.strftime('%Y', time.gmtime(5))\n",
    "import time\nx = time.gmtime(5)\n",
    "from datetime import datetime, timezone\nx = datetime(2026, 12, 4, tzinfo=timezone.utc)\n",
    "from datetime import datetime\nx = datetime.fromisoformat('2026-12-04')\n",
    "from datetime import datetime\nx = datetime.strptime('2026-12-04', '%Y-%m-%d')\n",
    "from datetime import timedelta\nx = timedelta(days=1)\n",
    "from . import clock as _clock\nx = _clock.now()\n",
    "x = {'time': 1}\ny = x['time']\n",
    "class A:\n    time = 0\nx = A().time\n",
]


@pytest.mark.parametrize("source", READS_THE_HOST)
def test_a_read_of_the_hosts_clock_is_seen(source):
    assert host_clock_reads(source), source


@pytest.mark.parametrize("source", DOES_NOT)
def test_a_span_or_a_given_instant_is_not_taken_for_the_clock(source):
    assert host_clock_reads(source) == [], source


def test_a_read_of_the_one_clock_is_seen_by_every_road():
    assert one_clock_reads("from . import cas, clock as _clock\ndef f():\n    return _clock.now()\n", "a.py") == {("a.py", "f", "now")}
    assert one_clock_reads("from .. import clock\nx = clock.stated\n", "v/a.py") == {("v/a.py", "<module>", "stated")}
    assert one_clock_reads("from concordance_core import clock\nclass A:\n    def g(self):\n        return clock.utc(5)\n",
                           "a.py") == {("a.py", "g", "utc")}
    assert one_clock_reads("from .clock import now\n", "a.py") == {("a.py", "<import>", "now")}
    assert one_clock_reads("from concordance_core.clock import stated as s\n", "a.py") == {("a.py", "<import>", "stated")}
    assert one_clock_reads("import concordance_core.clock\n", "a.py") == {("a.py", "<import>", "concordance_core.clock")}
    assert one_clock_reads("from .chess import clock\nx = clock.now\n", "a.py") == set()       # another module's name
    assert one_clock_reads("import time\nx = time.monotonic()\n", "a.py") == set()


# ── the package ────────────────────────────────────────────────────────────────

def test_no_module_but_the_clock_reads_the_hosts_clock():
    sources = _sources()
    names = {rel for rel, _s in sources}
    assert len(sources) >= 60 and {"clock.py", "mcp/server.py", "verifiers/spec.py", "notary.py", "ledger.py"} <= names
    reads = {rel: host_clock_reads(src) for rel, src in sources}
    assert {rel: found for rel, found in reads.items() if found and rel != "clock.py"} == {}
    assert [what for _line, what in reads["clock.py"]] == ["_time.time"]      # and the clock reads it in one place
    own = dict(sources)["clock.py"]
    assert "localtime" not in own and "mktime" not in own      # its text is UTC on every host, whatever its zone


def test_every_reader_of_the_one_clock_is_listed():
    found = set()
    for rel, src in _sources():
        if rel != "clock.py":
            found |= one_clock_reads(src, rel)
    assert found == set(READERS)
    for reader, what_for in READERS.items():
        assert len(what_for.split()) >= 5, reader


def test_no_check_reads_the_clock():
    """Nothing under verifiers/ reads it but the operator's admission of a registered check, which judges nothing."""
    in_checks = set()
    for rel, src in _sources():
        if rel.startswith("verifiers/"):
            in_checks |= one_clock_reads(src, rel)
    assert in_checks == {("verifiers/spec.py", "admit", "now")}


# ── each listed reader takes the clock's reading ───────────────────────────────

STEP = {"id": "a", "domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": "2 + 2", "expr_b": "4"}}}
OTHER = {"id": "a", "domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": "3 + 3", "expr_b": "6"}}}
THIRD = {"id": "a", "domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": "4 + 4", "expr_b": "8"}}}
C = EngineConfig()


@pytest.fixture(autouse=True)
def _own_stores(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))


def _at(monkeypatch, seconds):
    now = [seconds]
    monkeypatch.setattr(clock, "_read", lambda: now[0])
    return now


def _no_clock(monkeypatch):
    def read():
        raise AssertionError("the clock was read")
    monkeypatch.setattr(clock, "_read", read)


def test_a_reply_states_the_clocks_reading(monkeypatch):
    _at(monkeypatch, T0 + 0.75)
    assert S._call_tool("verify", {"claim": "7 * 6 = 42", "seal": False}, C)["judged_at"] == {
        "utc": "2026-12-04T19:07:31Z", "epoch": T0, "clock": "host"}


def test_a_ledger_link_is_stamped_with_the_clocks_reading(monkeypatch):
    now = _at(monkeypatch, T0 + 0.75)
    first = S._call_tool("verify", {"steps": [STEP]}, C)["seal"]["content_hash"]
    now[0] = LATER + 0.5
    second = S._call_tool("verify", {"steps": [OTHER]}, C)["seal"]["content_hash"]
    assert ledger.precedent_for_record(first)["sealed_at"] == T0 + 0.75
    assert ledger.precedent_for_record(second)["sealed_at"] == LATER + 0.5
    now[0] = T0                                              # the host's clock is set back
    third = S._call_tool("verify", {"steps": [THIRD]}, C)["seal"]["content_hash"]
    stamp = ledger.precedent_for_record(third)["sealed_at"]
    assert LATER + 0.5 < stamp < LATER + 0.51                # a link is never stamped before the one it follows
    assert ledger.verify_chain()["ok"] is True


def test_a_memo_entry_keeps_the_reading_it_was_first_worked_out_at(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "1")
    now = _at(monkeypatch, T0 + 0.5)
    first = verify_derivation([STEP])
    now[0] = LATER
    second = verify_derivation([STEP])
    assert first["trail"][0]["memo"]["hit"] is False and first["trail"][0]["memo"]["stored"] is True
    assert second["trail"][0]["memo"]["hit"] is True and second["trail"][0]["memo"]["verified_at"] == T0 + 0.5


def test_the_notarys_clock_is_the_one_clock(monkeypatch):
    assert notary.clock is clock.now
    _at(monkeypatch, T0 + 0.9)
    assert notary.clock() == T0 + 0.9


def test_an_activity_line_carries_the_clocks_reading(monkeypatch):
    _at(monkeypatch, T0 + 0.9)
    telemetry.record("probe", "test")
    assert telemetry.recent(1)[0] == {"t": T0, "action": "probe", "surface": "test"}


RECT = {"id": "one-clock-rect", "domain": "one_clock_test", "packet_key": "RECT", "checks": [{
    "check": "area", "inputs": {"w": "width", "h": "height"}, "claimed": "claimed_area", "compute": "w * h",
    "goldens": {"true": {"width": 3, "height": 4, "claimed_area": 12},
                "false": {"width": 3, "height": 4, "claimed_area": 13}}}]}


def test_a_registered_check_is_admitted_at_the_clocks_reading(tmp_path, monkeypatch):
    _at(monkeypatch, T0 + 0.9)
    out = registered.admit(dict(RECT), data_dir=tmp_path, seal=False)
    assert out["ok"] is True, out
    kept = [json.loads(line) for line in Path(out["file"]).read_text(encoding="utf-8").splitlines()]
    assert [(k["id"], k["status"], k["admitted_at"]) for k in kept] == [("one-clock-rect", "admitted", T0)]


def _plan(created):
    return {"domain": "governance", "created_epoch": created, "DECISION_PACKET": {
        "title": "A plan", "scope": "local", "red_items": ["x"], "floor_items": ["y"],
        "way_path": "serve the neighbours fairly", "execution_steps": ["do it"], "witnesses": ["Alice", "Bob"]}}


def _wait(packet, now_epoch):
    gates, _v, overall = engine._run_validation(
        packet, now_epoch=now_epoch, config=EngineConfig(run_verifiers=False, skip_schema_validation=True))
    last = gates[-1]
    return overall, last.gate, last.status, last.reasons, last.details


def test_the_wait_gate_reads_the_one_clock_when_its_caller_gives_no_instant(monkeypatch):
    window = engine.WAIT_WINDOWS["local"]
    now = _at(monkeypatch, T0 + 0.9)
    assert _wait(_plan(T0 - 10), None) == ("QUARANTINE", "WAIT", "QUARANTINE", [f"wait 10/{window} seconds"], None)
    now[0] = T0 - 10 + window - 1 + 0.9
    assert _wait(_plan(T0 - 10), None)[3] == [f"wait {window - 1}/{window} seconds"]
    now[0] = T0 - 10 + window
    assert _wait(_plan(T0 - 10), None) == ("PASS", "WAIT", "PASS", [], {"elapsed": window, "required": window})


def test_an_instant_given_to_the_wait_gate_is_used_and_the_clock_is_not_read(monkeypatch):
    window = engine.WAIT_WINDOWS["local"]
    _no_clock(monkeypatch)
    assert _wait(_plan(T0), T0 + 5)[3] == [f"wait 5/{window} seconds"]
    assert _wait(_plan(T0), T0 + window)[0] == "PASS"
    with pytest.raises(AssertionError):
        _wait(_plan(T0), None)
