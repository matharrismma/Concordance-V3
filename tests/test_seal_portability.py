"""tools/seal_portability.py: the fingerprint is the seal the public door stores, and the comparison fails where it must.

The tool is only worth running on many machines if (1) what it hashes is exactly what a seal hashes - so the door's own
content_hash is the oracle here, on this machine - and (2) its comparison refuses every verdict difference and every
seal difference that tools/seal_portability_known.txt does not name with a reason.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance import signing  # noqa: E402
from concordance.config import EngineConfig  # noqa: E402
from concordance.mcp import server as _server  # noqa: E402

_spec = importlib.util.spec_from_file_location("seal_portability", ROOT / "tools" / "seal_portability.py")
sp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sp)

_GOLDENS = json.loads((ROOT / "data" / "domain_goldens.json").read_text(encoding="utf-8"))


def _steps(dom: str, which: str = "true"):
    g = _GOLDENS[dom]
    return [{"id": "g", "domain": dom, "spec": {g["packet_key"]: g[which]}}]


@pytest.fixture()
def door(tmp_path, monkeypatch):
    priv, _pub = signing.generate_keypair()
    monkeypatch.setenv("CONCORDANCE_ISSUER_KEY", priv)
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    cfg = EngineConfig()
    return lambda args: _server._call_tool("verify", {**args, "seal": True}, cfg)


# optics carries a value through math.asin (a listed case); acoustics and mathematics do not.
@pytest.mark.parametrize("dom,which", [("mathematics", "true"), ("acoustics", "true"), ("acoustics", "false"),
                                       ("optics", "true")])
def test_the_fingerprint_is_the_hash_the_door_seals(door, dom, which):
    steps = _steps(dom, which)
    out = door({"steps": steps})
    assert out["seal"] and out["seal"]["content_hash"]
    fp = sp.fingerprint(steps)
    assert fp["hash"] == out["seal"]["content_hash"]
    assert fp["verdict"] == out["verdict"]


def test_a_mode_packet_is_fingerprinted_as_the_door_wraps_it(door):
    params = {"numeric_expr": "sqrt(2) + 1", "claimed_value": "2.41421356237"}
    out = door({"mode": "numeric", "params": params})
    fp = sp.fingerprint([{"id": "b", "domain": "mathematics", "spec": {"mode": "numeric", "params": params}}])
    assert fp["hash"] == out["seal"]["content_hash"] and fp["verdict"] == out["verdict"] == "HOLDS"


def _doc(name, **cases):
    return {"platform": name, "python": "3.x", "cases": {k: {"verdict": v[0], "hash": v[1]} for k, v in cases.items()}}


def test_machines_that_agree_pass():
    a = _doc("A", x=("HOLDS", "h1"), y=("BROKEN", "h2"))
    r = sp.compare_docs([a, _doc("B", x=("HOLDS", "h1"), y=("BROKEN", "h2"))], {})
    assert r["ok"] and r["cases"] == 2


def test_an_unlisted_seal_difference_fails_and_a_listed_one_does_not():
    a, b = _doc("A", x=("HOLDS", "h1")), _doc("B", x=("HOLDS", "h9"))
    r = sp.compare_docs([a, b], {})
    assert not r["ok"] and r["hashes_differ_unlisted"] == ["x"]
    r = sp.compare_docs([a, b], {"x": "a margin through math.asin"})
    assert r["ok"] and r["hashes_differ_listed"] == ["x"] and r["hashes_differ_unlisted"] == []


def test_a_verdict_difference_fails_even_when_the_case_is_listed():
    a, b = _doc("A", x=("HOLDS", "h1")), _doc("B", x=("BROKEN", "h1"))
    r = sp.compare_docs([a, b], {"x": "listed for its seal, never for its verdict"})
    assert not r["ok"] and r["verdicts_differ"] == ["x"]


def test_a_case_missing_on_one_machine_fails():
    r = sp.compare_docs([_doc("A", x=("HOLDS", "h1")), _doc("B")], {})
    assert not r["ok"] and r["missing"] == ["x"]


def test_a_listed_case_that_now_agrees_is_named_for_deletion():
    a, b = _doc("A", x=("HOLDS", "h1")), _doc("B", x=("HOLDS", "h1"))
    r = sp.compare_docs([a, b], {"x": "fixed since", "gone": "no such case"})
    assert r["ok"] and r["listed_now_agree"] == ["x"] and r["listed_not_a_case"] == ["gone"]


def test_every_listed_case_is_a_case_and_carries_its_reason():
    listed = sp.known()
    assert listed, "the list exists and names the measured differences"
    ids = {cid for cid, _ in sp._cases()}
    assert set(listed) <= ids, sorted(set(listed) - ids)
    assert all(len(why) > 10 for why in listed.values())


def test_case_ids_are_unique_and_stable():
    a = [cid for cid, _ in sp._cases()]
    assert len(a) == len(set(a))
    assert a == [cid for cid, _ in sp._cases()]
