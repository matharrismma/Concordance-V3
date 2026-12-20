"""The trace beside a seal (receipts.py): which checker gave a verdict, kept outside the seal's hash.

The owner's pick, 2026-12-13: the trace sits beside the seal. A seal's address stays the same when the checker changes
(2026-12-04); the trace names the checker's commit and the files the verdict rests on, and the seal does not cover it.
Each test holds the trace to bucket.py's own answer, never to a list of its own.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from concordance_core import __version__, bucket, cas, receipts
from concordance_core import library as L
from concordance_core import verifiers as V
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify_derivation

ROOT = Path(__file__).resolve().parent.parent
C = EngineConfig()
TAX = 18_000_000 * 0.40 * 28.5 / 1000
COMMIT_A = "a" * 40
COMMIT_B = "b" * 40


def _step(step_id: str = "tax") -> dict:
    return {"id": step_id, "domain": "public_finance", "spec": {"PUBFIN_VERIFY": {
        "assessed_value": 18_000_000, "assessment_ratio": 0.40, "millage": 28.5, "claimed_tax": TAX}}}


def _seal(**kw) -> dict:
    return receipts.attach(verify_derivation([_step()]), config=C, domain="public_finance", **kw)


@pytest.fixture
def stores(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    for var in ("CONCORDANCE_CAS_DIR", "CONCORDANCE_LEDGER_DIR"):
        monkeypatch.delenv(var, raising=False)
    return tmp_path / "cas"


@pytest.fixture
def checker_a(monkeypatch):
    monkeypatch.setattr(receipts, "_CHECKER", {"commit": COMMIT_A, "from": "the install's address (a release archive)"})


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("trace_tool_for_seals", ROOT / "tools" / "trace.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- beside the seal, not under its hash -------------------------------------------------------------------------

def test_a_seal_has_a_trace_beside_it_naming_the_checker_and_its_files(stores, checker_a):
    h = _seal()["seal"]["content_hash"]
    (t,) = receipts.traces(h)
    assert t["seal"] == h and t["engine"] == __version__ and t["checker"]["commit"] == COMMIT_A
    (d,) = t["domains"]
    assert d["domain"] == "public_finance"
    assert d["fingerprint"] == bucket.verifier_fingerprint("public_finance") != "unknown"
    assert [s["module"] for s in d["sources"]] == bucket.verifier_closure("public_finance")
    assert t["library_in_use"] is False and "not_traced" not in t
    assert (stores / "traces" / h).is_dir()


def test_the_listed_hashes_are_the_bytes_that_rebuild_the_fingerprint(stores, checker_a):
    (d,) = receipts.traces(_seal()["seal"]["content_hash"])[0]["domains"]
    fp = hashlib.sha256()
    for s in d["sources"]:
        b = bucket._source(s["module"]).read_bytes()
        assert hashlib.sha256(b).hexdigest() == s["sha256"]
        assert s["file"] == s["module"].replace(".", "/") + ".py" or s["file"].endswith("/__init__.py")
        fp.update(s["module"].encode("utf-8") + b"\0" + b)
    assert fp.hexdigest()[:16] == d["fingerprint"] and "note" not in d


def test_the_seal_does_not_cover_the_trace(stores, checker_a):
    h = _seal()["seal"]["content_hash"]
    record = cas.fetch(h)
    assert cas.content_hash_of(record) == h
    assert COMMIT_A not in json.dumps(record)
    assert bucket.verifier_fingerprint("public_finance") not in json.dumps(record)
    bare = receipts.record_from_derivation(verify_derivation([_step()]), domain="public_finance").to_dict()
    assert cas.content_hash_of(bare) == h                    # the record made with no trace anywhere: the same address


def test_a_changed_checker_keeps_the_seal_and_adds_a_second_trace(stores, checker_a, monkeypatch):
    first = _seal()["seal"]["content_hash"]
    monkeypatch.setattr(receipts, "_CHECKER", {"commit": COMMIT_B, "from": "the checkout's HEAD"})
    assert _seal()["seal"]["content_hash"] == first
    assert sorted(t["checker"]["commit"] for t in receipts.traces(first)) == [COMMIT_A, COMMIT_B]


def test_the_same_checker_sealing_again_writes_nothing_new(stores, checker_a):
    h = _seal()["seal"]["content_hash"]
    there = stores / "traces" / h
    before = {p.name: p.read_bytes() for p in there.iterdir()}
    _seal()
    assert {p.name: p.read_bytes() for p in there.iterdir()} == before and len(before) == 1


@pytest.mark.parametrize("where", ["store_trace", "trace_of"])
def test_a_trace_that_cannot_be_written_leaves_the_seal(stores, checker_a, monkeypatch, where):
    def broken(*_a, **_k):
        raise OSError("the disk is full")
    monkeypatch.setattr(receipts, where, broken)
    out = _seal()
    assert out["seal"] and out["seal"]["content_hash"] and cas.fetch(out["seal"]["content_hash"])
    assert receipts.traces(out["seal"]["content_hash"]) == []


def test_no_seal_no_trace(stores, checker_a):
    withheld = receipts.attach(verify_derivation([_step("owner@example.com")]), config=C, domain="public_finance")
    assert withheld["seal"] is None
    off = _seal(enabled=False)
    assert "seal" not in off
    assert not (stores / "traces").exists()


def test_a_verdict_given_with_a_library_is_said_not_to_be_traced(monkeypatch, checker_a):
    res = verify_derivation([_step()])
    monkeypatch.setattr(L, "_held", object())
    t = receipts.trace_of(res, domain="public_finance", seal_hash="0" * 64)
    assert t["library_in_use"] is True and t["not_traced"] == receipts.LIBRARY_NOT_TRACED
    monkeypatch.setattr(L, "_held", None)
    monkeypatch.setattr(L, "_in_the_front", True)          # a cell's front holds one: current() raises
    assert receipts.trace_of(res, domain="public_finance", seal_hash="0" * 64)["library_in_use"] is True


def test_each_domain_on_the_trail_is_traced_once(checker_a):
    res = {"trail": [{"domain": "public_finance"}, {"domain": "Public_Finance"}, {"domain": "mathematics"}, {}]}
    t = receipts.trace_of(res, domain="ignored", seal_hash="0" * 64)
    assert [d["domain"] for d in t["domains"]] == ["mathematics", "public_finance"]
    assert receipts.trace_of({"trail": []}, domain="mathematics", seal_hash="0" * 64)["domains"][0]["domain"] == \
        "mathematics"
    assert receipts.domain_bytes("no_such_domain") == {"domain": "no_such_domain", "fingerprint": "unknown", "sources": []}


@pytest.mark.parametrize("bad", ["", "../../etc", "A" * 64, "0" * 63, "0" * 64 + "/..", "g" * 64])
def test_a_hash_that_is_not_one_reads_and_writes_nothing(stores, bad):
    assert receipts.traces(bad) == []
    assert receipts.store_trace(bad, {"seal": bad}) is None
    assert not (stores / "traces").exists()


def test_traces_are_read_the_first_written_first(stores, checker_a):
    import os
    h = _seal()["seal"]["content_hash"]
    (first,) = (stores / "traces" / h).iterdir()
    later = dict(json.loads(first.read_bytes()), checker={"commit": "0" * 40, "from": "the checkout's HEAD"})
    second = (stores / "traces" / h) / (receipts.store_trace(h, later) + ".json")
    os.utime(first, (2_000_000_000, 2_000_000_000))       # the name sorts one way, the writing the other
    os.utime(second, (1_000_000_000, 1_000_000_000))
    assert [t["checker"]["commit"] for t in receipts.traces(h)] == ["0" * 40, COMMIT_A]
    os.utime(second, (3_000_000_000, 3_000_000_000))
    assert [t["checker"]["commit"] for t in receipts.traces(h)] == [COMMIT_A, "0" * 40]


def test_a_damaged_trace_is_not_read(stores, checker_a):
    h = _seal()["seal"]["content_hash"]
    (p,) = (stores / "traces" / h).iterdir()
    p.write_bytes(p.read_bytes().replace(b"public_finance", b"public_financf"))
    assert receipts.traces(h) == []


@pytest.mark.slow
def test_no_verdict_rests_on_the_trace_so_adding_it_moved_no_fingerprint():
    V._load_plugins()
    by_module = {}
    for name, module in V.VERIFIERS.items():
        by_module.setdefault(module, name)
    assert len(by_module) > 50
    for name in by_module.values():
        closure = set(bucket.verifier_closure(name))
        assert "concordance_core.receipts" not in closure, name


# ---- which commit ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("raw, commit", [
    ({"url": "https://github.com/o/r/archive/" + "c" * 40 + ".tar.gz", "archive_info": {}}, "c" * 40),
    ({"url": "https://github.com/o/r.git", "vcs_info": {"vcs": "git", "commit_id": "d" * 40}}, "d" * 40),
    ({"url": "file:///home/nh/concordance-3", "dir_info": {"editable": True}}, None),
    ({"url": "file:///C:/scratch/concordance-core-9b16b87", "dir_info": {}}, None),
    ({"url": "https://github.com/o/r/archive/main.tar.gz"}, None),
    ({"url": "https://github.com/o/r/archive/" + "c" * 40 + ".tar.gz.evil"}, None),
    ({"vcs_info": {"commit_id": "not-a-commit"}}, None),
    ("not a dict", None),
], ids=["release archive", "pip vcs_info", "editable", "a folder", "a branch archive", "not the end",
        "not a commit", "not a dict"])
def test_the_install_address_names_a_commit_only_where_it_holds_one(raw, commit):
    assert (receipts.commit_from_address(raw) or {}).get("commit") == commit


def test_a_checkout_head_is_read_from_its_files(tmp_path):
    g = tmp_path / ".git"
    (g / "refs" / "heads").mkdir(parents=True)
    (g / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (g / "refs" / "heads" / "main").write_text("e" * 40 + "\n", encoding="utf-8")
    assert receipts.git_head(g) == "e" * 40
    (g / "refs" / "heads" / "main").unlink()
    (g / "packed-refs").write_text("# pack-refs with: peeled\n" + "f" * 40 + " refs/heads/main\n", encoding="utf-8")
    assert receipts.git_head(g) == "f" * 40
    (g / "HEAD").write_text("1" * 40 + "\n", encoding="utf-8")                      # detached
    assert receipts.git_head(g) == "1" * 40
    (tmp_path / "escape").write_text("9" * 40 + "\n", encoding="utf-8")       # there, outside .git: never read
    (g / "HEAD").write_text("ref: refs/heads/../../../escape\n", encoding="utf-8")
    assert receipts.git_head(g) is None
    assert receipts.git_head(tmp_path / "nothing") is None


def test_a_worktree_head_is_read_through_its_git_file(tmp_path):
    main = tmp_path / "repo" / ".git"
    wt = main / "worktrees" / "w"
    (main / "refs" / "heads").mkdir(parents=True)
    wt.mkdir(parents=True)
    (main / "refs" / "heads" / "topic").write_text("2" * 40 + "\n", encoding="utf-8")
    (wt / "HEAD").write_text("ref: refs/heads/topic\n", encoding="utf-8")
    (wt / "commondir").write_text("../..\n", encoding="utf-8")
    checkout = tmp_path / "w"
    checkout.mkdir()
    (checkout / ".git").write_text(f"gitdir: {wt}\n", encoding="utf-8")
    assert receipts.git_head(checkout / ".git") == "2" * 40


def test_this_checkout_names_the_commit_git_names():
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True)
    assert head.returncode == 0, head.stderr
    assert receipts._commit_from_checkout(receipts._PKG) == {"commit": head.stdout.strip(), "from": "the checkout's HEAD"}
    assert receipts._commit_from_checkout(Path("/not/a/source/tree/concordance_core")) is None


def test_an_install_beside_the_running_source_is_not_read_as_it(monkeypatch):
    class Elsewhere:
        def locate_file(self, _p):
            return "/somewhere/else/concordance_core/__init__.py"

        def read_text(self, _n):
            return json.dumps({"url": "https://github.com/o/r/archive/" + "c" * 40 + ".tar.gz"})
    import importlib.metadata as md
    monkeypatch.setattr(md, "distribution", lambda _name: Elsewhere())
    assert receipts._commit_from_install() is None

    class Here(Elsewhere):
        def locate_file(self, _p):
            return str(receipts._PKG / "__init__.py")
    monkeypatch.setattr(md, "distribution", lambda _name: Here())
    assert receipts._commit_from_install() == {"commit": "c" * 40, "from": "the install's address (a release archive)"}


# ---- the tool reads a trace against today's bytes ----------------------------------------------------------------

def test_the_tool_reads_each_trace_against_todays_bytes(stores, checker_a, tool):
    h = _seal()["seal"]["content_hash"]
    got = tool.seal(h)
    assert got["sealed_here"] and got["traces"] == 1
    (row,) = got["rows"]
    assert row["state"] == "current" and row["checker"]["commit"] == COMMIT_A
    assert row["domains"][0]["fingerprint"] == row["domains"][0]["fingerprint_today"]
    # a trace whose first file held other bytes then: that file reads as changed today
    (p,) = (stores / "traces" / h).iterdir()
    older = json.loads(p.read_bytes())
    older["checker"] = {"commit": COMMIT_B, "from": "the checkout's HEAD"}
    older["domains"][0]["sources"][0]["sha256"] = "0" * 64
    receipts.store_trace(h, older)
    rows = {r["checker"]["commit"]: r for r in tool.seal(h)["rows"]}
    assert rows[COMMIT_A]["state"] == "current" and rows[COMMIT_B]["state"] == "changed"
    assert rows[COMMIT_B]["domains"][0]["changed"] == [older["domains"][0]["sources"][0]["file"]]


def test_the_tool_says_when_a_seal_has_no_trace_and_refuses_what_is_not_a_hash(stores, tool, capsys):
    assert tool.main(["seal", "0" * 64]) == 0
    out = capsys.readouterr().out
    assert "0 trace(s)" in out and "no trace" in out and "not on this node" in out
    assert tool.main(["seal", "../../etc/passwd"]) == 2
