"""SEAL PORTABILITY — does every machine seal the same bytes?

A seal is the SHA-256 of the canonical record of a verdict, and anyone is told they can recompute it. That promise
holds only if every machine computes the same record. It need not: the C maths library differs between platforms in
the last bit of sin, exp, erf and the rest (measured 2026-11-29: 2,109 of 104,000 results differ by one unit in the
last place between Windows and Linux on the same Python), and the record seals margins and a budget computed from
such values. A verdict can agree everywhere while its seal does not.

    PYTHONPATH=src python tools/seal_portability.py emit OUT.json        # fingerprint every benchmark case here
    python tools/seal_portability.py compare A.json B.json [C.json ...]  # every machine must agree

EMIT runs each of tools/benchmark.py's cases the way the public door does (mcp/server.py's verify tool: the airlock
strips the held fields, verify_derivation checks the steps, the seal's domain is the first step's) and hashes exactly
what a seal stores: cas.content_hash_of(receipts.record_from_derivation(result, domain).to_dict()). The memo is off and
the data directory is a scratch one, so nothing is served from the bucket and nothing is stored.

COMPARE fails on (1) any verdict that differs between machines — always, known or not — (2) any seal hash that
differs, unless the case is listed in tools/seal_portability_known.txt with its reason, and (3) any case that raised
on any machine, listed or not: it has no seal at all. A listed case that now agrees on every machine compared is named
so its line can be deleted: the list only ever shrinks.

(3) is there because agreement is not the same as a seal. Until 2026-12-06 a case that raised was written down as a
fingerprint like any other, 84 statistics cases raised the same TypeError on every machine, and so they agreed
everywhere and the comparison passed over them: none of the 84 could be sealed anywhere.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
KNOWN = Path(__file__).resolve().parent / "seal_portability_known.txt"


def _cases() -> List[Tuple[str, Any]]:
    """Every benchmark case as (id, steps). The id is the benchmark's description plus the hash of its packet, so two
    cases that share a description stay apart and an id never moves when cases are added or reordered."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_bench", ROOT / "tools" / "benchmark.py")
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    raw = ([(d, [{"id": "b", "domain": "mathematics", "spec": s}]) for _, s, d in bench.CLAIMS]
           + [(d, s) for _, s, d in bench._domain_cases()]
           + [(d, s) for _, s, d in bench._lighthouse_cases()]
           + [(d, s) for _, s, d in bench._check_cases()])
    out, seen = [], {}
    for desc, steps in raw:
        tag = hashlib.sha256(json.dumps(steps, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]
        cid = f"{desc}#{tag}"
        seen[cid] = seen.get(cid, 0) + 1
        out.append((cid if seen[cid] == 1 else f"{cid}#{seen[cid]}", steps))
    return out


RAISED = "RAISED"                 # in place of a verdict: the case raised here, so it has no seal


def fingerprint(steps: Any) -> Dict[str, str]:
    """The verdict and the seal hash the public door would store for these steps, with nothing stored.

    It follows mcp/server.py's verify tool step for step (POST /verify calls that tool). Two of those steps do not
    move the hash today, measured 2026-11-29: the airlock (record_from_derivation redacts the claim it would hold) and
    the domain (record.axis_coords_for returns None for every domain). They stay, so the fingerprint is still the
    seal's the day either one starts to count."""
    from concordance_core import airlock, cas, receipts
    from concordance_core.derivation import verify_derivation
    steps, _held = airlock.strip_fields(steps)
    res = verify_derivation(steps)
    dom = str(steps[0].get("domain") or "mathematics") if steps else "mathematics"
    record = receipts.record_from_derivation(res, domain=dom)
    return {"verdict": str(res.get("verdict")), "hash": cas.content_hash_of(record.to_dict())}


def emit(out_path: str) -> int:
    os.environ["CONCORDANCE_MEMO"] = "0"                       # measure the verifiers, never the bucket
    os.environ["CONCORDANCE_DATA_DIR"] = tempfile.mkdtemp(prefix="seal-portability-")
    cases = {}
    for cid, steps in _cases():
        try:
            cases[cid] = fingerprint(steps)
        except Exception as e:  # noqa: BLE001 - written down, so the comparison can name it and fail on it
            cases[cid] = {"verdict": RAISED, "hash": f"{type(e).__name__}"}
    doc = {"platform": f"{platform.system()} {platform.machine()}", "python": platform.python_version(),
           "cases": cases}
    Path(out_path).write_text(json.dumps(doc, indent=0, sort_keys=True), encoding="utf-8")
    raised = sorted(cid for cid, row in cases.items() if row["verdict"] == RAISED)
    print(f"{doc['platform']} python {doc['python']}: {len(cases)} cases fingerprinted -> {out_path}"
          + (f"; {len(raised)} RAISED and have no seal" if raised else ""))
    for cid in raised:
        print(f"  RAISED {cases[cid]['hash']}: {cid}")
    return 0


def known() -> Dict[str, str]:
    """tools/seal_portability_known.txt: one case id per line, then '  # ' and the reason. Blank lines and lines that
    start with # are comments."""
    out = {}
    if KNOWN.exists():
        for line in KNOWN.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                cid, _, why = line.partition("  # ")
                out[cid.strip()] = why.strip()
    return out


def compare_docs(docs: List[Dict[str, Any]], allowed: Dict[str, str]) -> Dict[str, Any]:
    """The verdict of a comparison, as data: which cases disagree in verdict, in an unlisted hash, in a listed hash,
    which raised on some machine, and which listed cases now agree everywhere. ok is False on any verdict or unlisted
    hash difference, and on any case that raised, however well the machines agree about it."""
    ids = set().union(*(d["cases"] for d in docs)) if docs else set()
    verdicts, unlisted, listed, missing, raised = [], [], [], [], []
    for cid in sorted(ids):
        rows = [d["cases"].get(cid) for d in docs]
        if any(r is not None and r["verdict"] == RAISED for r in rows):
            raised.append(cid)
        if any(r is None for r in rows):
            missing.append(cid)
            continue
        if len({r["verdict"] for r in rows}) > 1:
            verdicts.append(cid)
        elif len({r["hash"] for r in rows}) > 1:
            (listed if cid in allowed else unlisted).append(cid)
    agree_now = sorted(c for c in allowed if c in ids and c not in listed and c not in verdicts)
    return {"ok": not (verdicts or unlisted or missing or raised), "cases": len(ids), "verdicts_differ": verdicts,
            "hashes_differ_unlisted": unlisted, "hashes_differ_listed": listed, "missing": missing, "raised": raised,
            "listed_now_agree": agree_now, "listed_not_a_case": sorted(c for c in allowed if c not in ids)}


def compare(paths: List[str]) -> int:
    docs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in paths]
    r = compare_docs(docs, known())
    print("machines: " + "; ".join(f"{d['platform']} python {d['python']}" for d in docs))
    print(f"{r['cases']} cases. verdicts differ: {len(r['verdicts_differ'])}. seal hashes differ: "
          f"{len(r['hashes_differ_unlisted'])} unlisted, {len(r['hashes_differ_listed'])} listed. "
          f"missing on some machine: {len(r['missing'])}. raised, so no seal: {len(r['raised'])}.")
    for key, label in (("verdicts_differ", "VERDICT DIFFERS"), ("hashes_differ_unlisted", "SEAL DIFFERS (unlisted)"),
                       ("missing", "MISSING"), ("raised", "RAISED (no seal)"),
                       ("hashes_differ_listed", "seal differs (listed)"),
                       ("listed_now_agree", "listed, now agrees everywhere - delete its line"),
                       ("listed_not_a_case", "listed, not a case any more - delete its line")):
        for cid in r[key]:
            print(f"  {label}: {cid}")
    print("SEAL PORTABILITY", "OK" if r["ok"] else "FAIL")
    return 0 if r["ok"] else 1


def main(argv: List[str]) -> int:
    if len(argv) == 2 and argv[0] == "emit":
        return emit(argv[1])
    if len(argv) >= 3 and argv[0] == "compare":
        return compare(argv[1:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
