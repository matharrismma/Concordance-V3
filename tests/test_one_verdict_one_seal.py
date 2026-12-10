"""ONE VERDICT, ONE SEAL (2026-12-04, the owner's decision).

A verdict has one sealed record and one hash, whenever it is sealed and however the reply came by it: worked out
now, or served from the memo (bucket.py). Whether a reply was served from the memo, and when the memo was filled,
is a fact about that reply, and the reply says it. The record does not.

Before this, measured on main with the memo on (its default): a packet's first seal and its later seals had two
hashes in 6 of 7 shapes, and in none of the 7 was the hash the one the memo-off engine gives. Two things in the
record did it: each step's `data.bucket {hit, verified_at, engine}`, which held a reading of the host's clock, and
`bucket_hits` in the sealed budget.

A record sealed before the change may hold both. It keeps its hash, comes back as it is, and its page still says
it was served from the bucket.
"""
from __future__ import annotations

import json

import pytest

from concordance_core import bucket, cas, clock, http_api, ledger, receipts
from concordance_core.config import EngineConfig
from concordance_core.mcp import server as S

C = EngineConfig()
T0 = 1796411251                                   # 2026-12-04T19:07:31Z
STEP = {"id": "a", "domain": "mathematics", "spec": {"mode": "equality", "params": {"expr_a": "2 + 2", "expr_b": "4"}}}
PUBFIN = {"id": "m", "domain": "public_finance", "spec": {"PUBFIN_VERIFY": {
    "par": 12_000_000, "annual_rate": 0.045, "term_months": 240, "claimed_monthly_pi": 75917.93}}}
SHAPES = [
    ("verify", {"steps": [STEP]}),
    ("verify", {"steps": [STEP, PUBFIN]}),
    ("verify", {"claim": "7 * 6 = 42"}),
    ("verify", {"claim": "7 * 6 = 41"}),
    ("verify", {"mode": "equality", "params": {"expr_a": "1 + 1", "expr_b": "2"}}),
    ("verify", {"document": {"title": "t", "steps": [STEP]}}),
    ("audit", {"text": "7 * 6 = 42 and 2 + 2 = 5."}),
]
IDS = ["steps", "two-domains", "plain-holds", "plain-broken", "mode", "document", "audit"]
OF_ONE_REPLY = {"bucket", "bucket_hits", "memo", "verified_at", "judged_at", "hits"}


def _walk(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k, v
            yield from _walk(v)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _sealed(reply):
    """Every sealed record a reply names, in the order it names them."""
    out = []
    for k, v in _walk(reply):
        if isinstance(v, str) and "hash" in str(k) and len(v) == 64 and v not in out and cas.fetch(v) is not None:
            out.append(v)
    return out


def _seal_three_times(name, args, monkeypatch, store, memo):
    """Three seals of one thing, a day apart, in a store of their own."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(store))
    monkeypatch.setenv("CONCORDANCE_MEMO", "1" if memo else "0")
    replies = []
    for day in range(3):
        monkeypatch.setattr(clock, "_read", lambda day=day: T0 + 86400 * day + 0.625)
        replies.append(S._call_tool(name, json.loads(json.dumps(args)), C))
    return replies


@pytest.mark.parametrize("name,args", SHAPES, ids=IDS)
def test_one_hash_whether_worked_out_or_served_and_whenever_it_is_sealed(name, args, tmp_path, monkeypatch):
    plain = _seal_three_times(name, args, monkeypatch, tmp_path / "off", memo=False)
    assert bucket.stats()["buckets"] == 0                      # with the memo off nothing is kept, so nothing served
    served = _seal_three_times(name, args, monkeypatch, tmp_path / "on", memo=True)
    kept = bucket.stats()
    assert kept["buckets"] >= 1 and kept["hits"] == 2 * kept["buckets"]   # worked out once, then served twice
    want = _sealed(plain[0])
    assert want, "this shape seals nothing, so the test would say nothing"
    assert [_sealed(r) for r in plain] == [want] * 3
    assert [_sealed(r) for r in served] == [want] * 3


@pytest.mark.parametrize("name,args", SHAPES, ids=IDS)
def test_no_sealed_record_holds_what_is_true_of_one_reply(name, args, tmp_path, monkeypatch):
    served = _seal_three_times(name, args, monkeypatch, tmp_path, memo=True)
    readings = {T0 + 86400 * day + 0.625 for day in range(3)} | {T0 + 86400 * day for day in range(3)}
    for h in _sealed(served[2]):
        rec = cas.fetch(h)
        assert cas.verify(h)[0] is True and cas.content_hash_of(rec) == h
        assert not [k for k, _v in _walk(rec) if k in OF_ONE_REPLY], h
        assert not [v for _k, v in _walk(rec) if isinstance(v, (int, float)) and not isinstance(v, bool) and v in readings], h


def test_the_reply_still_says_it_was_served_and_when_the_memo_was_filled(tmp_path, monkeypatch):
    first, second, third = _seal_three_times("verify", {"steps": [STEP, PUBFIN]}, monkeypatch, tmp_path, memo=True)
    assert [t["memo"]["hit"] for t in first["trail"]] == [False, False]
    for later in (second, third):
        for t in later["trail"]:
            assert t["memo"]["hit"] is True and t["memo"]["verified_at"] == T0 + 0.625 and t["memo"]["engine"]
        assert [e["bucket"] for e in later["trace"]["events"]] == ["hit", "hit"]
        assert later["trace"]["budget"]["bucket_hits"] == 2
    assert first["trace"]["budget"]["bucket_hits"] == 0 and [e["bucket"] for e in first["trace"]["events"]] == ["miss", "miss"]
    assert second["judged_at"]["epoch"] == T0 + 86400 and third["judged_at"]["epoch"] == T0 + 2 * 86400


def test_the_sealed_budget_is_the_replys_without_the_hit_count(tmp_path, monkeypatch):
    first, second, _third = _seal_three_times("verify", {"steps": [STEP, PUBFIN]}, monkeypatch, tmp_path, memo=True)
    sealed = cas.fetch(second["seal"]["content_hash"])["gate_results"][0]["details"]["budget"]
    replied = second["trace"]["budget"]
    assert set(replied) - set(sealed) == {"bucket_hits"} and set(sealed) <= set(replied)
    assert sealed == {k: v for k, v in replied.items() if k != "bucket_hits"}
    assert sealed == {k: v for k, v in first["trace"]["budget"].items() if k != "bucket_hits"}
    assert sealed["events"] == 2                               # the rest of the budget is still sealed


def test_a_budget_that_is_not_a_record_is_sealed_as_it_is():
    assert receipts._sealed_budget(None) is None
    assert receipts._sealed_budget({"events": 1, "bucket_hits": 1, "energy": 0.0}) == {"events": 1, "energy": 0.0}
    given = {"events": 1, "bucket_hits": 1}
    receipts._sealed_budget(given)
    assert given == {"events": 1, "bucket_hits": 1}            # the reply's own budget is not written on


def test_one_link_in_the_ledger_for_the_one_record(tmp_path, monkeypatch):
    """Three seals of a verdict that holds are one record. The chain stays whole whichever way they came."""
    served = _seal_three_times("verify", {"steps": [STEP]}, monkeypatch, tmp_path, memo=True)
    h = served[0]["seal"]["content_hash"]
    assert [r["seal"]["content_hash"] for r in served] == [h] * 3
    assert ledger.verify_chain()["ok"] is True
    assert ledger.precedent_for_record(h)["record_hash"] == h


def test_a_record_sealed_before_keeps_its_hash_and_its_page(tmp_path, monkeypatch):
    """The shape main sealed on a memo hit: `data.bucket` on the step and `bucket_hits` in the budget."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")
    now = S._call_tool("verify", {"steps": [STEP]}, C)["seal"]["content_hash"]
    before = json.loads(json.dumps(cas.fetch(now)))
    before.pop("content_hash", None)
    before["verifier_results"][0]["data"]["bucket"] = {"hit": True, "verified_at": 1796414620.3277464, "engine": "3.0.0a1"}
    before["gate_results"][0]["details"]["budget"]["bucket_hits"] = 1
    old = cas.store(before)
    assert old != now and cas.verify(old)[0] is True
    back = S._call_tool("seal_fetch", {"hash": old}, C)
    assert back["verifier_results"][0]["data"]["bucket"]["verified_at"] == 1796414620.3277464
    assert back["gate_results"][0]["details"]["budget"]["bucket_hits"] == 1 and cas.content_hash_of(back) == old
    assert "Served from the bucket" in http_api._receipt_html(back, old)[2].decode()
    assert "Served from the bucket" not in http_api._receipt_html(cas.fetch(now), now)[2].decode()
