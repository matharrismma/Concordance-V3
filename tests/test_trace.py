"""The trace (tools/trace.py): from a verdict to the source bytes it rests on, and from changed bytes back.

The trace must say exactly what the memo's fingerprint hashes, never a list of its own, so each test holds it to
bucket.py's own answer.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from concordance_core import __version__, bucket
from concordance_core import verifiers as V

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "trace.py"
P = "concordance_core."


@pytest.fixture(scope="module")
def trace():
    spec = importlib.util.spec_from_file_location("trace_tool", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- a verdict to its bytes --------------------------------------------------------------------------------------

def test_a_domain_rests_on_exactly_the_files_the_fingerprint_hashes(trace):
    got = trace.rests_on("physical_constants")
    assert got["known"] and got["engine"] == __version__
    assert [s["module"] for s in got["sources"]] == bucket.verifier_closure("physical_constants")
    assert got["fingerprint"] == bucket.verifier_fingerprint("physical_constants")


def test_the_listed_hashes_rebuild_the_fingerprint(trace):
    """The trace is checkable by hand: hashing the listed files in the listed order gives the fingerprint."""
    got = trace.rests_on("astronomy")
    h = hashlib.sha256()
    for s in got["sources"]:
        data = (ROOT / "src" / s["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == s["sha256"] and len(data) == s["bytes"]
        h.update(s["module"].encode("utf-8") + b"\0" + data)
    assert h.hexdigest()[:16] == got["fingerprint"]


def test_a_table_kept_in_the_code_is_among_the_bytes(trace):
    files = [s["file"] for s in trace.rests_on("physical_constants")["sources"]]
    assert "concordance_core/verifiers/physical_constants.py" in files      # the CODATA table lives in this file
    assert "concordance_core/verifiers/base.py" in files


def test_an_unknown_domain_is_said_to_be_unknown(trace):
    got = trace.rests_on("no_such_domain")
    assert got == {"domain": "no_such_domain", "known": False, "engine": __version__, "fingerprint": "unknown",
                   "sources": []}


def test_an_alias_rests_on_what_its_domain_rests_on(trace):
    assert trace.rests_on("math")["sources"] == trace.rests_on("mathematics")["sources"]
    assert trace.rests_on(" Mathematics ")["fingerprint"] == trace.rests_on("mathematics")["fingerprint"]


# ---- changed bytes back to the verdicts --------------------------------------------------------------------------

def test_a_path_or_a_module_name_means_the_same_module(trace):
    want = P + "verifiers.base"
    for said in (want, "src/concordance_core/verifiers/base.py", "src\\concordance_core\\verifiers\\base.py",
                 "concordance_core/verifiers/base.py", str(ROOT / "src" / "concordance_core" / "verifiers" / "base.py")):
        assert trace.module_of(said) == want, said
    assert trace.module_of("src/concordance_core/verifiers/__init__.py") == P + "verifiers"
    for outside in ("README.md", "tools/trace.py", "src/concordance_core/no_such_module.py", "os.path", ""):
        assert trace.module_of(outside) is None, outside


@pytest.mark.slow
def test_one_verifiers_file_touches_its_domain_and_no_other(trace):
    got = trace.resting_on(["src/concordance_core/verifiers/geography.py"])
    assert got["touched"] == {"geography": ["src/concordance_core/verifiers/geography.py"]}
    assert got["domains_touched"] == 1 and got["every_domain_rests_on"] == []


@pytest.mark.slow
def test_a_shared_file_touches_every_domain_and_is_named_as_shared(trace):
    got = trace.resting_on(["src/concordance_core/verifiers/base.py"])
    assert got["domains_touched"] == got["domains"] == len(set(V.VERIFIERS.values()))
    assert got["every_domain_rests_on"] == ["src/concordance_core/verifiers/base.py"]


@pytest.mark.slow
def test_a_file_that_is_not_checker_source_touches_nothing_and_is_said(trace):
    got = trace.resting_on(["README.md", "tools/benchmark.py"])
    assert got["touched"] == {} and got["not_checker_source"] == ["README.md", "tools/benchmark.py"]


@pytest.mark.slow
def test_a_checker_file_no_verdict_reads_is_said_apart(trace):
    got = trace.resting_on(["src/concordance_core/http_api.py"])
    assert got["touched"] == {} and got["no_domain_rests_on"] == ["src/concordance_core/http_api.py"]
    assert got["not_checker_source"] == []


@pytest.mark.slow
def test_the_reverse_agrees_with_the_forward_for_every_domain(trace):
    """A domain is touched by a file exactly when that file is among the bytes the domain rests on."""
    target = P + "verifiers.si_units"
    forward = {name for module, names in trace.domains().items()
               for name in [module.rpartition(".")[2] if module.rpartition(".")[2] in names else names[0]]
               if target in bucket.verifier_closure(name)}
    assert forward and set(trace.resting_on([target])["touched"]) == forward
    assert "physical_constants" in forward and "geography" not in forward


@pytest.mark.slow
def test_a_domain_is_named_by_its_own_module_not_its_first_alias(trace):
    got = trace.resting_on(["src/concordance_core/verifiers/public_finance.py"])
    assert list(got["touched"]) == ["public_finance"]


def test_a_ref_that_git_cannot_read_is_refused(trace):
    for bad in ("", "--output=x", "no-such-ref-anywhere"):
        with pytest.raises(ValueError):
            trace.changed_since(bad)


# ---- the remembered verdicts -------------------------------------------------------------------------------------

def _record(directory: Path, key: str, **fields) -> None:
    (directory / f"{key}.json").write_text(json.dumps(fields), encoding="utf-8")


def test_a_remembered_verdict_is_read_against_todays_bytes(trace, tmp_path):
    now = bucket.verifier_fingerprint("geography")
    _record(tmp_path, "a" * 64, domain="geography", engine=__version__, verifier=now, status="CONFIRMED",
            spec_hash="1" * 64, verified_at=1.0, hits=3)
    _record(tmp_path, "b" * 64, domain="geography", engine=__version__, verifier="0" * 16, status="CONFIRMED",
            spec_hash="2" * 64, verified_at=2.0, hits=0)
    _record(tmp_path, "c" * 64, domain="geography", engine="0.0.1", verifier=now, status="MISMATCH",
            spec_hash="3" * 64, verified_at=3.0, hits=0)
    _record(tmp_path, "d" * 64, domain="physics", engine=__version__, verifier=bucket.verifier_fingerprint("physics"),
            status="CONFIRMED", spec_hash="4" * 64, verified_at=4.0, hits=0)
    (tmp_path / ("e" * 64 + ".json")).write_text("not a record", encoding="utf-8")

    got = trace.remembered(directory=tmp_path)
    assert (got["records"], got["current"], got["changed"], got["unreadable"]) == (4, 2, 2, 1)
    assert got["by_domain"] == {"geography": {"current": 1, "changed": 2}, "physics": {"current": 1, "changed": 0}}
    states = {r["key"][0]: r["state"] for r in got["rows"]}
    assert states == {"a": "current", "b": "changed", "c": "changed", "d": "current"}

    only = trace.remembered("Geography", directory=tmp_path)
    assert only["records"] == 3 and set(only["by_domain"]) == {"geography"}


def test_reading_the_remembered_verdicts_writes_nothing(trace, tmp_path):
    now = bucket.verifier_fingerprint("geography")
    _record(tmp_path, "a" * 64, domain="geography", engine=__version__, verifier=now, status="CONFIRMED",
            spec_hash="1" * 64, verified_at=1.0, hits=3)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    trace.remembered(directory=tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before       # no hit counted, no file made
    missing = tmp_path / "none" / "bucket"
    assert trace.remembered(directory=missing)["records"] == 0 and not missing.exists()


def test_the_command_line_answers_in_json(trace, capsys):
    assert trace.main(["--json", "domain", "geography"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["fingerprint"] == bucket.verifier_fingerprint("geography")
    assert trace.main(["since", "no-such-ref-anywhere"]) == 2
    assert "refused" in capsys.readouterr().err
