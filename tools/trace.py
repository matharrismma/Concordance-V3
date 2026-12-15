#!/usr/bin/env python3
"""THE TRACE: from a verdict to the source bytes it rests on, and from changed bytes back to the verdicts.

A verdict in a domain is computed by that domain's verifier and by every module the verifier reaches. bucket.py
already hashes exactly those files into the fingerprint that keys a remembered verdict. This tool makes that
readable in both directions, and reads the remembered verdicts against it. It reads only: nothing is imported
beyond what the fingerprint itself loads, nothing is written, no verdict is recomputed.

    PYTHONPATH=src python tools/trace.py domain astronomy        # the files a verdict in this domain rests on,
                                                                 #   each with its sha256, and the fingerprint
    PYTHONPATH=src python tools/trace.py file src/concordance_core/verifiers/base.py [more files]
                                                                 # every domain whose verdicts rest on these files
    PYTHONPATH=src python tools/trace.py since v3.0.0a2          # the same, for every file git says changed since a
                                                                 #   ref (git diff --name-only REF -- src)
    PYTHONPATH=src python tools/trace.py remembered [--domain D] # each remembered verdict (the memo's records):
                                                                 #   does it still rest on today's bytes?
    PYTHONPATH=src python tools/trace.py seal HASH               # the traces beside a seal: which checker gave it,
                                                                 #   and which of the files it rests on have changed
    add --json for the whole answer as JSON

What "rests on" covers, and what it does not
  * COVERED: the code, and every table kept in the code (the CODATA constants, the periodic table, the eclipse
    canon's coefficients). A changed table is a changed file, so it moves the fingerprint of each domain that reads it.
  * NOT COVERED: a host's library (library.py). What a library answers is in neither the packet nor this code, which
    is why no verdict is remembered while one is in use. A verdict given with a library cannot be traced to bytes yet.
  * NOT COVERED: the printed source behind a table. A verifier names it by label ("Meeus ch. 7", "CODATA 2022"); no
    hash of the source document is kept. The trace ends at the table's bytes in this repository.
  * A sealed record carries its packet's hash and its verdict; it does not carry the fingerprint, so that a changed
    checker moves no seal. The trace filed beside each seal since 2026-12-13 does (receipts.py, the trace beside a seal): `seal HASH` reads
    it. A seal made before then has no trace; the remembered verdicts (the memo) carry the fingerprint, and
    `remembered` reads those.

Exit 0, and 2 for a refused argument. `remembered` and `seal` exit 0 whether or not verdicts rest on changed bytes: a changed fingerprint is a fact to read,
and the memo already never serves such a record.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

from concordance_core import __version__, bucket, cas, receipts  # noqa: E402
from concordance_core import verifiers as _V  # noqa: E402

PACKAGE = "concordance_core"
PKG_DIR = Path(bucket.__file__).resolve().parent


def domains() -> Dict[str, List[str]]:
    """Each verifier module and the domain names that reach it (a domain and its aliases), sorted."""
    _V._load_plugins()
    by_module: Dict[str, List[str]] = {}
    for name, module in _V.VERIFIERS.items():
        by_module.setdefault(module, []).append(name)
    return {m: sorted(ns) for m, ns in sorted(by_module.items())}


def _file_of(module: str) -> str:
    """A module's file, relative to the package's parent (src), with forward slashes; the module name if unknown."""
    p = bucket._source(module)
    if p is None:
        return module
    try:
        return p.resolve().relative_to(PKG_DIR.parent).as_posix()
    except ValueError:
        return p.as_posix()


def rests_on(domain: str) -> Dict[str, Any]:
    """The files a verdict in this domain rests on: the same set, in the same order, the fingerprint hashes."""
    d = (domain or "").strip().lower()
    sources = bucket._sources(d)
    if not sources:
        return {"domain": d, "known": False, "engine": __version__, "fingerprint": "unknown", "sources": []}
    return {
        "domain": d, "known": True, "engine": __version__, "fingerprint": bucket.verifier_fingerprint(d),
        "sources": [{"module": m, "file": _file_of(m), "sha256": hashlib.sha256(sources[m]).hexdigest(),
                     "bytes": len(sources[m])} for m in sorted(sources)],
    }


def module_of(path_or_module: str) -> Optional[str]:
    """The package module a file path or a module name means, or None when it is not a module of this package.

    Takes `concordance_core.verifiers.base`, `src/concordance_core/verifiers/base.py`, or the same path with
    backslashes or from any directory above the package.
    """
    s = path_or_module.strip().replace("\\", "/")
    if not s:
        return None
    if s.endswith(".py"):
        parts = s[:-3].split("/")
        if PACKAGE not in parts:
            return None
        parts = parts[len(parts) - 1 - parts[::-1].index(PACKAGE):]
        if parts[-1] == "__init__":
            parts = parts[:-1]
        s = ".".join(parts)
    if s.split(".")[0] != PACKAGE:
        return None
    return s if bucket._source(s) is not None else None


def resting_on(paths: List[str]) -> Dict[str, Any]:
    """Every domain whose verdicts rest on any of these files, with the files that touch it."""
    wanted: Dict[str, str] = {}
    outside: List[str] = []
    for p in paths:
        m = module_of(p)
        if m is None:
            outside.append(p)
        else:
            wanted[m] = p
    touched: Dict[str, List[str]] = {}
    reach: Dict[str, int] = {m: 0 for m in wanted}
    total = 0
    for module, names in domains().items():
        total += 1
        own = module.rpartition(".")[2]                 # a module's own name when it is one of its domains,
        name = own if own in names else names[0]         # not whichever alias sorts first
        closure = set(bucket.verifier_closure(name))
        hit = [m for m in wanted if m in closure]
        for m in hit:
            reach[m] += 1
        if hit:
            touched[name] = sorted(wanted[m] for m in hit)
    # a file every domain rests on is said once, not once per domain
    every = sorted(wanted[m] for m in wanted if total and reach[m] == total)
    return {"engine": __version__, "files": sorted(wanted.values()), "not_checker_source": sorted(outside),
            "no_domain_rests_on": sorted(wanted[m] for m in wanted if reach[m] == 0),
            "every_domain_rests_on": every,
            "domains_touched": len(touched), "domains": total, "touched": dict(sorted(touched.items()))}


def changed_since(ref: str) -> List[str]:
    """The files under src that git says differ between `ref` and the working tree."""
    if not ref or ref.startswith("-"):
        raise ValueError(f"not a git ref: {ref!r}")
    out = subprocess.run(["git", "-C", str(ROOT), "diff", "--name-only", ref, "--", "src"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise ValueError(f"git could not read {ref!r}: {out.stderr.strip()[:200]}")
    return [ln.strip() for ln in out.stdout.splitlines() if ln.strip()]


def remembered(domain: Optional[str] = None, directory: Optional[Path] = None) -> Dict[str, Any]:
    """Each remembered verdict, read against today's bytes. Reads the files as they are; counts no hit.

    A record is `current` when it was made by this engine version and this fingerprint, and `changed` when either
    differs: the code that gave that verdict is not the code that would give it today. `unreadable` is a file that is
    not a memo record.
    """
    d = Path(directory) if directory is not None else cas._cas_dir() / "bucket"   # bucket._dir() would make it
    want = (domain or "").strip().lower() or None
    rows: List[Dict[str, Any]] = []
    unreadable = 0
    for p in sorted(d.glob("*.json")):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
            dom = str(rec["domain"]).lower()
            made = {"engine": rec["engine"], "verifier": rec["verifier"]}
        except Exception:  # noqa: BLE001
            unreadable += 1
            continue
        if want and dom != want:
            continue
        now = {"engine": __version__, "verifier": bucket.verifier_fingerprint(dom)}
        rows.append({"key": p.stem, "domain": dom, "status": rec.get("status"), "spec_hash": rec.get("spec_hash"),
                     "verified_at": rec.get("verified_at"), "made_by": made,
                     "state": "current" if made == now else "changed"})
    by_domain: Dict[str, Dict[str, int]] = {}
    for r in rows:
        c = by_domain.setdefault(r["domain"], {"current": 0, "changed": 0})
        c[r["state"]] += 1
    return {"engine": __version__, "directory": str(d), "records": len(rows),
            "current": sum(1 for r in rows if r["state"] == "current"),
            "changed": sum(1 for r in rows if r["state"] == "changed"),
            "unreadable": unreadable, "by_domain": dict(sorted(by_domain.items())), "rows": rows}


def seal(seal_hash: str, directory: Optional[Path] = None) -> Dict[str, Any]:
    """The traces beside a seal, each read against today's bytes: which checker gave the verdict, and which of the
    files it rests on differ today. `directory` is the CAS directory (the traces are in its traces/)."""
    h = (seal_hash or "").strip().lower()
    if not cas._valid_hash(h):
        raise ValueError(f"not a seal's hash (64 hex): {seal_hash!r}")
    rows: List[Dict[str, Any]] = []
    for t in receipts.traces(h, base_dir=directory):
        doms = []
        for d in t.get("domains") or []:
            changed: List[str] = []
            gone: List[str] = []
            for s in d.get("sources") or []:
                p = bucket._source(str(s.get("module") or ""))
                if p is None:
                    gone.append(str(s.get("file")))
                elif hashlib.sha256(p.read_bytes()).hexdigest() != s.get("sha256"):
                    changed.append(str(s.get("file")))
            doms.append({"domain": d.get("domain"), "fingerprint": d.get("fingerprint"),
                         "fingerprint_today": bucket.verifier_fingerprint(str(d.get("domain") or "")),
                         "files": len(d.get("sources") or []), "changed": changed, "gone": gone})
        if t.get("library_in_use") or not any(x["files"] for x in doms):
            state = "not traced"
        elif any(x["changed"] or x["gone"] for x in doms):
            state = "changed"
        else:
            state = "current"
        rows.append({"engine": t.get("engine"), "checker": t.get("checker"),
                     "library_in_use": bool(t.get("library_in_use")), "domains": doms, "state": state})
    return {"seal": h, "sealed_here": cas.exists(h, base_dir=directory),
            "today": {"engine": __version__, "checker": receipts.checker_commit()}, "traces": len(rows), "rows": rows}


def _commit(c: Any) -> str:
    c = c if isinstance(c, dict) else {}
    return f"{c['commit'][:12]} ({c.get('from')})" if c.get("commit") else str(c.get("from") or "not known")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Trace a verdict to the source bytes it rests on, and back.")
    ap.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("domain").add_argument("domain")
    sub.add_parser("file").add_argument("paths", nargs="+")
    sub.add_parser("since").add_argument("ref")
    sub.add_parser("remembered").add_argument("--domain", default=None)
    sub.add_parser("seal").add_argument("hash")
    a = ap.parse_args(argv)

    try:
        if a.cmd == "domain":
            ans = rests_on(a.domain)
        elif a.cmd == "file":
            ans = resting_on(a.paths)
        elif a.cmd == "since":
            ans = dict(resting_on(changed_since(a.ref)), since=a.ref)
        elif a.cmd == "seal":
            ans = seal(a.hash)
        else:
            ans = remembered(a.domain)
    except ValueError as e:
        print(f"trace: refused: {e}", file=sys.stderr)
        return 2

    if a.json:
        print(json.dumps(ans, indent=2, ensure_ascii=False))
        return 0
    if a.cmd == "domain":
        if not ans["known"]:
            print(f"{ans['domain']}: no verifier by that name, so nothing to trace")
            return 0
        print(f"A verdict in {ans['domain']} rests on {len(ans['sources'])} files "
              f"(engine {ans['engine']}, fingerprint {ans['fingerprint']}):")
        for s in ans["sources"]:
            print(f"  {s['sha256'][:16]}  {s['bytes']:>8}  {s['file']}")
    elif a.cmd in ("file", "since"):
        head = f"changed since {ans['since']}" if a.cmd == "since" else "these files"
        print(f"{len(ans['files'])} checker files ({head}); verdicts in {ans['domains_touched']} of "
              f"{ans['domains']} domains rest on them.")
        every = set(ans["every_domain_rests_on"])
        if every:
            print(f"  every domain: {', '.join(sorted(every))}")
        for dom, files in ans["touched"].items():
            own = [f for f in files if f not in every]
            if own:
                print(f"  {dom}: {', '.join(own)}")
        if ans["no_domain_rests_on"]:
            print(f"  checker files no domain's verdict rests on: {', '.join(ans['no_domain_rests_on'])}")
        if ans["not_checker_source"]:
            print(f"  not checker source, so no verdict rests on them: {', '.join(ans['not_checker_source'])}")
    elif a.cmd == "seal":
        print(f"seal {ans['seal'][:16]}: {ans['traces']} trace(s) beside it"
              + ("" if ans["sealed_here"] else " (the seal itself is not on this node)") + ".")
        print(f"  today: engine {ans['today']['engine']}, checker {_commit(ans['today']['checker'])}")
        if not ans["rows"]:
            print("  no trace: it was sealed before traces were kept (2026-12-13), or on another node")
        for i, r in enumerate(ans["rows"], 1):
            print(f"  {i}. engine {r['engine']}, checker {_commit(r['checker'])}: {r['state']}")
            if r["library_in_use"]:
                print("     a host's library was in use, so this verdict is not traced to bytes")
            for d in r["domains"]:
                moved = "" if d["fingerprint"] == d["fingerprint_today"] else f" -> {d['fingerprint_today']} today"
                print(f"     {d['domain']}: {d['files']} files, fingerprint {d['fingerprint']}{moved}")
                for f in d["changed"]:
                    print(f"       changed: {f}")
                for f in d["gone"]:
                    print(f"       gone: {f}")
    else:
        print(f"{ans['records']} remembered verdicts in {ans['directory']}: {ans['current']} rest on today's bytes, "
              f"{ans['changed']} on bytes that have changed" +
              (f", {ans['unreadable']} files unreadable" if ans["unreadable"] else "") + ".")
        for dom, c in ans["by_domain"].items():
            if c["changed"]:
                print(f"  {dom}: {c['changed']} changed, {c['current']} current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
