"""THE TIME IS STATED (2026-12-04).

A reply that gives a judgement says when it was given: `judged_at`, read from the one clock (concordance_core/clock.py)
as text and as a whole second, with whose clock it is. Before this no reply said when it was given (measured on
main: 0 of 20 verify replies carried a time).

What is pinned here:
  * every judging reply states the instant, in every shape verify answers in, and over the wire and the HTTP route;
  * the instant is put on after the answer is finished and changes nothing else in it;
  * it is in no sealed record, so the same packet sealed at two instants has one hash;
  * a reply that judges nothing states no time and reads no clock, and each tool is declared one or the other.
"""
from __future__ import annotations

import calendar
import json
import sys
import time
from pathlib import Path

import pytest

from concordance_core import cas, clock, http_api, ledger, tool_registry
from concordance_core.config import EngineConfig
from concordance_core.mcp import server as S

C = EngineConfig()
STEP = {"id": "a", "domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": "2 + 2", "expr_b": "4"}}}

# Instants written out by hand. The whole second each one names is known apart from the code under test.
KNOWN = [
    ("1970-01-01T00:00:00Z", 0),
    ("2000-01-01T00:00:00Z", 946684800),
    ("2024-02-29T12:00:00Z", 1709208000),          # a leap day
    ("2038-01-19T03:14:08Z", 2147483648),          # 2**31: one past what a signed 32-bit count holds
]
TEXT = "2026-12-04T19:07:31Z"
EPOCH = calendar.timegm(time.strptime(TEXT, "%Y-%m-%dT%H:%M:%SZ"))
LATER_TEXT = "2026-12-05T19:46:40Z"
LATER = calendar.timegm(time.strptime(LATER_TEXT, "%Y-%m-%dT%H:%M:%SZ"))

JUDGING = [
    ("verify", {"claim": "7 * 6 = 42"}, "HOLDS"),
    ("verify", {"claim": "7 * 6 = 41"}, "BROKEN"),
    ("verify", {"claim": "Today is Friday."}, "INCOMPLETE"),
    ("verify", {"steps": [STEP]}, "HOLDS"),
    ("verify", {"mode": "equality", "params": {"expr_a": "1 + 1", "expr_b": "2"}}, "HOLDS"),
    ("verify", {"document": {"title": "t", "steps": [STEP]}}, "HOLDS"),
    ("verify", {"steps": [{"id": "a", "domain": "units", "spec": {"nope": 1}}]}, "SCHEMA_ERROR"),
    ("audit", {"text": "7 * 6 = 42 and 2 + 2 = 5."}, "BROKEN"),
    ("scribe", {"drafts": []}, None),
    ("ledger_verify", {}, None),
]
IDS = ["plain-holds", "plain-broken", "plain-nothing-read", "steps", "mode", "document", "schema-error", "audit",
       "scribe", "ledger_verify"]
NOT_JUDGING = [
    ("discern", {"text": "7 * 6 = 42"}),
    ("find_verifier", {"query": "area of a circle"}),
    ("capabilities", {}),
]


@pytest.fixture(autouse=True)
def _own_stores(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))


def _at(monkeypatch, seconds):
    """Set the one clock's reading; returns its setter."""
    now = [seconds]
    monkeypatch.setattr(clock, "_read", lambda: now[0])
    return now


def _no_clock(monkeypatch):
    def read():
        raise AssertionError("the clock was read")
    monkeypatch.setattr(clock, "_read", read)


def _unsealed(name, args):
    return dict(args) if name in ("scribe", "ledger_verify") else dict(args, seal=False)


def _walk(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k, v
            yield from _walk(v)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _sealed_hashes(reply):
    return sorted({v for k, v in _walk(reply) if isinstance(v, str) and "hash" in str(k) and len(v) == 64
                   and cas.fetch(v) is not None})


# ── the clock's own text ───────────────────────────────────────────────────────

@pytest.mark.parametrize("text,second", KNOWN + [(TEXT, EPOCH), (LATER_TEXT, LATER)])
def test_the_text_names_the_second(text, second):
    assert clock.utc(second) == text
    assert clock.stated(second) == {"utc": text, "epoch": second, "clock": "host"}


def test_a_reading_between_two_seconds_is_stated_as_the_one_that_has_passed(monkeypatch):
    for part in (0.0, 0.25, 0.5, 0.999999):
        _at(monkeypatch, EPOCH + part)
        assert clock.stated() == {"utc": TEXT, "epoch": EPOCH, "clock": "host"}
        assert clock.now() == EPOCH + part                      # the reading itself is not rounded
    assert clock.stated(EPOCH + 0.999999) == {"utc": TEXT, "epoch": EPOCH, "clock": "host"}


def test_a_given_instant_is_stated_without_reading_the_clock(monkeypatch):
    _no_clock(monkeypatch)
    assert clock.stated(EPOCH)["utc"] == TEXT and clock.utc(EPOCH) == TEXT
    with pytest.raises(AssertionError):
        clock.stated()
    with pytest.raises(AssertionError):
        clock.now()


def _conftest():
    """tests/conftest.py as pytest loaded it (importing it again would install its hooks a second time)."""
    want = (Path(__file__).resolve().parent / "conftest.py")
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if f and Path(f).resolve() == want:
            return m
    pytest.fail("tests/conftest.py is not loaded in this process")


def test_the_clock_says_whose_it_is():
    assert clock.SOURCE == "host" and clock.stated(0)["clock"] == clock.SOURCE
    assert _conftest().HOST_CLOCK is time.time                 # outside the suite, the host's own clock and no other


def test_in_the_suite_the_clock_ticks_a_second_on_every_read():
    """tests/conftest.py, rule 4: two replies to one call never state one instant, so a test that compares two
    replies whole fails every time and not only when a second happens to tick between them."""
    first, second, third = clock.now(), clock.now(), clock.now()
    assert (second - first, third - second) == (1.0, 1.0) and first >= _conftest().TICKS_FROM
    one = S._call_tool("verify", {"claim": "7 * 6 = 42", "seal": False}, C)
    two = S._call_tool("verify", {"claim": "7 * 6 = 42", "seal": False}, C)
    assert two["judged_at"]["epoch"] == one["judged_at"]["epoch"] + 1 and one != two
    assert {k: v for k, v in one.items() if k != "judged_at"} == {k: v for k, v in two.items() if k != "judged_at"}


# ── every judging reply states the instant ─────────────────────────────────────

@pytest.mark.parametrize("name,args,verdict", JUDGING, ids=IDS)
def test_a_judging_reply_states_the_instant(name, args, verdict, monkeypatch):
    _at(monkeypatch, EPOCH + 0.75)
    r = S._call_tool(name, _unsealed(name, args), C)
    assert r["judged_at"] == {"utc": TEXT, "epoch": EPOCH, "clock": "host"}
    if verdict is not None:
        assert r["verdict"] == verdict


@pytest.mark.parametrize("name,args,verdict", JUDGING, ids=IDS)
def test_two_instants_two_statements_and_the_same_answer(name, args, verdict, monkeypatch):
    now = _at(monkeypatch, EPOCH + 0.75)
    first = S._call_tool(name, _unsealed(name, args), C)
    now[0] = LATER + 0.25
    second = S._call_tool(name, _unsealed(name, args), C)
    assert first["judged_at"]["utc"] == TEXT and second["judged_at"] == {"utc": LATER_TEXT, "epoch": LATER, "clock": "host"}
    assert {k: v for k, v in first.items() if k != "judged_at"} == {k: v for k, v in second.items() if k != "judged_at"}


@pytest.mark.parametrize("name,args,verdict", JUDGING, ids=IDS)
def test_the_instant_is_all_that_is_added_to_the_answer(name, args, verdict, monkeypatch):
    _at(monkeypatch, EPOCH)
    answer, given = S._answer, []

    def kept(n, a, c):
        out = answer(n, a, c)
        given.append((out, json.dumps(out, sort_keys=True, default=str)))
        return out

    monkeypatch.setattr(S, "_answer", kept)
    r = S._call_tool(name, _unsealed(name, args), C)
    (out, as_given), = given
    assert "judged_at" not in out and r is not out             # the answer itself is not written on
    assert json.dumps(out, sort_keys=True, default=str) == as_given
    assert {k: v for k, v in r.items() if k != "judged_at"} == out
    assert list(r)[-1] == "judged_at"                          # stated last, after everything the answer holds


@pytest.mark.parametrize("name,args,verdict", [j for j in JUDGING if j[0] == "verify"], ids=IDS[:7])
def test_an_unsealed_verdict_is_worked_out_without_the_clock(name, args, verdict, monkeypatch):
    """The clock is read once, and only after the answer is finished."""
    order, answer = [], S._answer

    def answered(n, a, c):
        out = answer(n, a, c)
        order.append("answered")
        return out

    def read():
        order.append("clock")
        return EPOCH + 0.5

    monkeypatch.setattr(S, "_answer", answered)
    monkeypatch.setattr(clock, "_read", read)
    r = S._call_tool(name, dict(args, seal=False), C)
    assert order == ["answered", "clock"] and r["judged_at"]["epoch"] == EPOCH


def test_a_sealed_verdict_reads_the_clock_for_its_statement_after_the_seal_is_made(monkeypatch):
    order, answer = [], S._answer

    def answered(n, a, c):
        out = answer(n, a, c)
        order.append("answered")
        return out

    def read():
        order.append("clock")
        return EPOCH + 0.5

    monkeypatch.setattr(S, "_answer", answered)
    monkeypatch.setattr(clock, "_read", read)
    r = S._call_tool("verify", {"steps": [STEP]}, C)
    assert r["seal"]["content_hash"] and order[-2:] == ["answered", "clock"]
    assert order.count("answered") == 1 and "clock" in order[:-2]     # the link's stamp was read before, inside


# ── the wire and the HTTP route ────────────────────────────────────────────────

def test_the_wire_reply_states_the_instant(monkeypatch):
    _at(monkeypatch, EPOCH + 0.75)
    for name, args, verdict in JUDGING:
        w = S.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                      "params": {"name": name, "arguments": _unsealed(name, args)}}, C)
        assert w["result"]["isError"] is False
        body = json.loads(w["result"]["content"][0]["text"])
        assert body["judged_at"] == {"utc": TEXT, "epoch": EPOCH, "clock": "host"}, name


def test_the_http_route_states_the_instant(monkeypatch):
    _at(monkeypatch, EPOCH + 0.75)
    for path, body in (("/verify", {"claim": "7 * 6 = 42"}), ("/audit", {"text": "7 * 6 = 42"}), ("/scribe", {"drafts": []})):
        status, _h, out = http_api.route("POST", path, {"seal": ["0"]}, body, {}, b"")
        assert status == 200 and json.loads(out)["judged_at"] == {"utc": TEXT, "epoch": EPOCH, "clock": "host"}, path
    status, _h, out = http_api.route("GET", "/ledger/verify", {}, {}, {}, b"")
    assert status == 200 and json.loads(out)["judged_at"]["utc"] == TEXT
    for path, query in (("/capabilities", {}), ("/find", {"q": ["area of a circle"]})):
        status, _h, out = http_api.route("GET", path, query, {}, {}, b"")
        assert status == 200 and "judged_at" not in json.loads(out), path
    status, _h, out = http_api.route("POST", "/discern", {}, {"text": "7 * 6 = 42"}, {}, b"")
    assert status == 200 and "judged_at" not in json.loads(out)


# ── it is in no sealed record ──────────────────────────────────────────────────

@pytest.mark.parametrize("name,args,verdict", JUDGING[:8], ids=IDS[:8])
def test_no_sealed_record_holds_the_stated_time(name, args, verdict, monkeypatch):
    _at(monkeypatch, EPOCH + 0.75)
    r = S._call_tool(name, dict(args), C)                       # sealing on
    assert r["judged_at"]["utc"] == TEXT
    for h in _sealed_hashes(r):
        rec = cas.fetch(h)
        assert not [k for k, _v in _walk(rec) if k == "judged_at"]
        assert cas.verify(h)[0] is True and cas.content_hash_of(rec) == h
    if isinstance(r.get("seal"), dict):
        assert "judged_at" not in r["seal"]


def test_something_was_sealed_in_the_test_above(monkeypatch):
    """The test above passes on a reply that names no seal, so count the ones that do."""
    _at(monkeypatch, EPOCH)
    sealed = [i for i, (name, args, _v) in zip(IDS, JUDGING[:8]) if _sealed_hashes(S._call_tool(name, dict(args), C))]
    assert sealed == ["plain-holds", "plain-broken", "steps", "mode", "document", "audit"]


@pytest.mark.parametrize("args", [{"steps": [STEP]}, {"claim": "7 * 6 = 42"}, {"document": {"title": "t", "steps": [STEP]}}],
                         ids=["steps", "plain", "document"])
@pytest.mark.parametrize("memo", ["0", "1"], ids=["memo-off", "memo-on"])
def test_the_same_packet_sealed_at_two_instants_has_one_hash(args, memo, monkeypatch):
    """With the memo off or on. The second seal of a packet is served from the memo when it is on, and the memo's
    own time is on the reply and in no record: tests/test_one_verdict_one_seal.py holds that side of it."""
    monkeypatch.setenv("CONCORDANCE_MEMO", memo)
    now = _at(monkeypatch, EPOCH + 0.75)
    first = S._call_tool("verify", dict(args), C)
    now[0] = LATER + 0.25
    second = S._call_tool("verify", dict(args), C)
    one, two = _sealed_hashes(first), _sealed_hashes(second)
    assert one and one == two
    assert first["judged_at"]["epoch"] == EPOCH and second["judged_at"]["epoch"] == LATER


def test_the_sealed_record_comes_back_as_it_is_and_states_no_time(monkeypatch):
    now = _at(monkeypatch, EPOCH + 0.75)
    h = S._call_tool("verify", {"steps": [STEP]}, C)["seal"]["content_hash"]
    now[0] = LATER
    _no_clock(monkeypatch)
    back = S._call_tool("seal_fetch", {"hash": h}, C)
    assert back == cas.fetch(h) and "judged_at" not in back and cas.content_hash_of(back) == h
    assert S._call_tool("seal_fetch", {"hash": "0" * 64}, C) == {"error": "seal not found"}
    link = ledger.precedent_for_record(h)
    assert link["sealed_at"] == EPOCH + 0.75                    # the link's stamp is the same clock's reading


# ── a reply that judges nothing ────────────────────────────────────────────────

@pytest.mark.parametrize("name,args", NOT_JUDGING, ids=[n for n, _a in NOT_JUDGING])
def test_a_reply_that_judges_nothing_states_no_time_and_reads_no_clock(name, args, monkeypatch):
    _no_clock(monkeypatch)
    r = S._call_tool(name, dict(args), C)
    assert isinstance(r, dict) and r and "judged_at" not in r
    assert "verdict" not in r


def test_each_tool_is_declared_one_or_the_other():
    judges, silent = set(S._JUDGES), set(S._STATES_NO_TIME)
    assert judges | silent == set(tool_registry.BY_NAME) and not judges & silent
    assert judges == {"verify", "audit", "scribe", "ledger_verify"}
    for name, why in S._STATES_NO_TIME.items():
        assert isinstance(why, str) and len(why.split()) >= 5, name
    assert {n for n, _a, _v in JUDGING} == judges               # this file calls every one of them
    assert {n for n, _a in NOT_JUDGING} | {"seal_fetch"} == silent


def test_an_error_reply_judged_nothing_and_is_still_typed_on_the_wire(monkeypatch):
    _at(monkeypatch, EPOCH)
    monkeypatch.setattr(S, "_answer", lambda n, a, c: {"error": "seal not found", "detail": "x"})
    for name in sorted(S._JUDGES):
        assert S._call_tool(name, {}, C) == {"error": "seal not found", "detail": "x"}
        w = S.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": {}}}, C)
        body = json.loads(w["result"]["content"][0]["text"])
        assert w["result"]["isError"] is True and body["code"] == "SEAL_NOT_FOUND" and "judged_at" not in body
    # an answer that has a field of that name beside its judgement is a judgement, and states the time
    monkeypatch.setattr(S, "_answer", lambda n, a, c: {"error": "one step failed", "verdict": "BROKEN"})
    assert S._call_tool("verify", {}, C)["judged_at"]["epoch"] == EPOCH


def test_an_answer_that_is_not_a_record_is_passed_on_as_it_is(monkeypatch):
    _no_clock(monkeypatch)
    for answer in (["a", "b"], "text", None, 5):
        monkeypatch.setattr(S, "_answer", lambda n, a, c, answer=answer: answer)
        assert S._call_tool("verify", {}, C) is answer


def test_only_a_judging_tool_states_the_time_whatever_the_answer_holds(monkeypatch):
    _no_clock(monkeypatch)
    monkeypatch.setattr(S, "_answer", lambda n, a, c: {"verdict": "HOLDS"})
    for name in sorted(S._STATES_NO_TIME):
        assert S._call_tool(name, {}, C) == {"verdict": "HOLDS"}


def test_an_unknown_tool_is_still_refused(monkeypatch):
    _no_clock(monkeypatch)
    with pytest.raises(KeyError):
        S._call_tool("no_such_tool", {}, C)
    w = S.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}}, C)
    assert w["error"]["code"] == -32602
