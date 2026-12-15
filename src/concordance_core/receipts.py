"""Receipts — mint a re-checkable seal from a verification result.

This is what makes the thesis real. A verdict alone is "trust me"; a SEAL is the
receipt. Given a derivation result (verdict + worked trail), this builds the canonical
WitnessRecord, content-addresses it in the CAS (so anyone can re-fetch and re-verify it),
appends confirmed (PASS/HOLDS) results to the tamper-evident ledger chain, and returns the
seal {content_hash, cite_url}.

HONEST BY CONSTRUCTION: minting is best-effort for availability, but a verdict is NEVER
presented as receipted unless a real, re-fetchable seal was actually stored — on failure the
caller surfaces seal:null + a reason. A receipt you cannot re-check is exactly the "trust me"
this engine exists to defeat.

A receipt is minted for BROKEN verdicts too (proof a claim is false is as valuable as proof
it holds); only PASS results enter the ledger chain (the ledger records resolved precedents).

THE TRACE BESIDE THE SEAL (2026-12-13, the owner's pick): which checker gave a verdict is kept beside its seal, not in
it, so the same verdict under a changed checker keeps its one address. See "the trace beside a seal" below.

Sovereign: stdlib + the floor (cas, ledger, record) only; the trace reads bucket's fingerprint and whether a host's
library is in use, imported where it is taken.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import cas, ledger, redact
from .config import EngineConfig
from .packet import GateResult
from .record import WitnessRecord, axis_coords_for, with_permanent_ref
from .verifiers.base import VerifierResult

# verify_derivation verdicts -> the sealed record's DecisionStatus.
# SYSTEM_ERROR maps to QUARANTINE, never REJECT: REJECT is a finding ABOUT THE CLAIM, and an
# engine failure is a fact about US. Sealing our own bug as a rejection would put a permanent,
# citable "this was rejected" on something we never actually checked. Held, unjudged, is honest.
# PARTIAL maps to QUARANTINE, never PASS (2026-12-05): every step held, and one of them held over a line or a
# step it did not read. The record's spec_hash commits to the whole of what was sent, the unread part with it,
# so a PASS would be a pass on text nobody checked, and it would enter the ledger as a settled precedent. Held
# says what is true: the steps are CONFIRMED in the record, the gate names PARTIAL and the step, and the step's
# detail counts what was left.
_VERDICT_TO_OVERALL = {"HOLDS": "PASS", "BROKEN": "REJECT", "INCOMPLETE": "QUARANTINE",
                       "SYSTEM_ERROR": "QUARANTINE", "ERROR": "QUARANTINE", "PARTIAL": "QUARANTINE"}

# Appending to the hash chain is read-then-write; serialize it within the process so
# concurrent /verify requests cannot fork the chain (ThreadingHTTPServer is one process).
_LEDGER_LOCK = threading.Lock()


def _public_base(config: EngineConfig) -> str:
    """The re-checkable base URL for cite_url. Overridable; defaults to the WITNESS.

    Matt, 2026-08-01: "We could also make the .org keep the receipts." This used to default by
    minting surface, so the same kind of record claimed two different homes. The witness keeps
    the testimony — every new seal names .org, whichever surface minted it."""
    env = os.environ.get("CONCORDANCE_PUBLIC_BASE", "").strip()
    return env.rstrip("/")   # empty -> a relative cite_url (/s/<hash>) served by this engine


def _index_default() -> bool:
    """Whether a freshly sealed receipt is ALSO inserted into the live corpus immediately.

    Default True — the server/door path keeps the "searchable in the same breath" promise (and the
    server has the corpus resident, so it is O(1)). A cold one-shot batch tool (tools/tick.py, the
    Monte Carlo simulator) sets CONCORDANCE_SEAL_INDEX=0 so each seal stays bounded: the CAS object,
    the ledger link, and the durable card copies are all still written, but the live corpus is not
    touched — avoiding a ~6 GB/~90 s corpus build on a process that would exit immediately. The card
    becomes searchable at the next corpus load (a deploy already reloads)."""
    return os.environ.get("CONCORDANCE_SEAL_INDEX", "1").strip().lower() not in ("0", "false", "no", "off")


def _auto_summary(result: Dict[str, Any], domain: str) -> str:
    claim = ""
    for e in (result.get("trail") or []):
        if e.get("claim"):
            claim = str(e["claim"])
            break
    base = redact.redact(claim)[0] if claim else f"{domain} derivation"  # never seal PII in the summary
    return f"{base} — {result.get('verdict')} ({result.get('confirmed_steps', 0)}/{result.get('steps', 0)} steps)"


_OF_ONE_REPLY = ("bucket_hits",)      # how many steps the memo served: the reply's trace keeps it, the seal does not


def _sealed_budget(budget: Any) -> Any:
    """The link budget as it is sealed: without what is true of one reply only. A reply that worked a verdict
    out and a reply that was served it from the memo give one verdict, and so one record."""
    if not isinstance(budget, dict):
        return budget
    return {k: v for k, v in budget.items() if k not in _OF_ONE_REPLY}


def record_from_derivation(result: Dict[str, Any], *, domain: str = "mathematics",
                           packet_id: Optional[str] = None) -> WitnessRecord:
    """Adapt a derivation result (verdict + trail) into the canonical WitnessRecord.

    The trail becomes verifier_results (each step's status carries through, 1:1 with the
    derivation's own statuses), and a single RED gate reflects the composite verdict — so the
    sealed record is a faithful, self-describing snapshot of exactly what was checked."""
    verdict = str(result.get("verdict", "ERROR"))
    overall = _VERDICT_TO_OVERALL.get(verdict, "REJECT")
    trail = result.get("trail") or []
    vrs = tuple(
        VerifierResult(
            name=str(e.get("id") or f"s{i}"),
            status=str(e.get("status") or "ERROR"),
            detail=str(e.get("detail") or ""),
            # redact the human claim text before it enters the permanent, public seal — the
            # seal records the stripped form; the PII never reaches the ledger (math is untouched).
            # spec_hash binds the sealed record to the EXACT artifact verified: the content_hash
            # now commits to it, so a seal cannot be re-presented as proof of a different spec, and
            # a re-fetcher can rehash the spec they hold to confirm it is the one that was checked.
            data={"claim": redact.redact(str(e.get("claim", "")))[0], "domain": e.get("domain", ""),
                  "uses": e.get("uses", []), "link_ok": e.get("link_ok", True),
                  "spec_hash": str(e.get("spec_hash", "")),
                  # the one shared law the check applied and the constants that grounded it (verifiers/log_scale.py):
                  # sealed so the receipt names it; absent when the check used none, so such a record is unchanged
                  **({"shared_law": e["shared_law"]} if isinstance(e.get("shared_law"), dict) else {}),
                  # the verdict's certificate, re-checkable by docs/verify_receipt.py with nothing of this engine
                  **({"certificate": e["certificate"]} if isinstance(e.get("certificate"), dict) else {}),
                  # the inverted reading is sealed too: which refutations were attempted, the bands, and any
                  # counterexample — the strongest artifact a receipt can hold travels in the permanent record
                  **({"refutations": e["refutations"]} if e.get("refutations") else {})},
            # Whether a verdict was worked out now or served from the memo is a fact about one reply, not about
            # the verdict. The reply says which (the trail's `memo`, the trace's `bucket`); the record does not
            # (2026-12-04). Sealed, it gave one verdict two hashes, the second holding a reading of the clock.
            # A record sealed before then may hold `bucket` here; it still reads and re-hashes as it did.
        )
        for i, e in enumerate(trail)
    )
    gate = GateResult(
        gate="RED",
        status="PASS" if overall == "PASS" else "REJECT",
        reasons=[f"derivation verdict: {verdict}"],
        details={"verdict": verdict, "read": result.get("read"), "refutations": result.get("refutations"),
                 "budget": _sealed_budget((result.get("trace") or {}).get("budget")),
                 "steps": result.get("steps"),
                 "confirmed_steps": result.get("confirmed_steps"),
                 # error_at travels with the seal too: for a SYSTEM_ERROR, broken_at is correctly
                 # null, so without this the permanent record would name no step at all and
                 # anyone re-fetching it could not tell where our engine gave out.
                 "broken_at": result.get("broken_at"), "gap_at": result.get("gap_at"),
                 "error_at": result.get("error_at"),
                 # the step whose check held over something it did not read: sealed where there is one, so a
                 # PARTIAL record names its step; absent where there is none, so such a record is unchanged
                 **({"partial_at": result["partial_at"]} if result.get("partial_at") else {})},
    )
    return WitnessRecord(overall=overall, gate_results=(gate,), verifier_results=vrs,
                         axis_coords=axis_coords_for(domain), packet_id=packet_id)


def mint(result: Dict[str, Any], *, config: EngineConfig, domain: str = "mathematics",
         summary: Optional[str] = None, sealed_at: Optional[float] = None,
         index: bool = True, card: bool = True) -> Dict[str, Any]:
    """Mint a re-checkable seal, assembled as an ordered sequence of BOUNDED components — each delivers
    its portion of the receipt and none scans the whole ledger or corpus:

      1. record — the canonical WitnessRecord (portion: the record);
      2. seal   — content-address it in the CAS (portion: content_hash + cite_url);
      3. chain  — append PASS records to the hash chain (portion: ledgered + precedent), O(1) via the
                  ledger's head pointer and serialized so concurrent sealers cannot fork the chain;
      4. trace  — file which checker gave the verdict beside the seal, outside its hash (store_trace).

    Returns {ok: True, content_hash, cite_url, ledgered} on success (the CAS write succeeded and the
    seal is re-fetchable), or {ok: False, error} on failure. Never raises — but never lies: ok is True
    only if a real seal was stored. `index` carries to the CAS card step (True keeps the receipt
    searchable immediately; False defers that to the next corpus load)."""
    try:
        # 1. RECORD (portion: the witness record) — bounded, pure transform.
        record = record_from_derivation(result, domain=domain)
        # 2. SEAL (portion: content_hash + cite_url) — content-addressed, O(1) write, idempotent.
        content_hash = cas.store(record.to_dict(), index=index, card=card)
        if not content_hash:
            return {"ok": False, "error": "seal step produced no content_hash"}
        # 3. CHAIN (portion: ledgered + precedent) — PASS only; the append is O(1) via the ledger's
        #    head pointer and serialized by _LEDGER_LOCK so concurrent sealers cannot fork the chain.
        ledgered = False
        if record.overall == "PASS":
            axis = record.axis_coords.axis if record.axis_coords else domain
            precedent_id = f"ledger://{axis}/{content_hash[:16]}"  # unique per content
            with _LEDGER_LOCK:
                try:
                    ledger.seal_to_ledger(
                        with_permanent_ref(record, content_hash),
                        summary=(summary or _auto_summary(result, domain))[:200],
                        precedent_id=precedent_id, sealed_at=sealed_at, overwrite=False)
                    ledgered = True
                except FileExistsError:
                    ledgered = True  # identical content already chained — idempotent
                except Exception:  # noqa: BLE001 — ledger append failed; the CAS seal still stands
                    ledgered = False
        # 4. TRACE (portion: which checker gave it) — filed BESIDE the seal, outside its hash, so the same verdict
        #    under a changed checker keeps its one address and gains a second trace (below). Never fails it.
        try:
            store_trace(content_hash, trace_of(result, domain=domain, seal_hash=content_hash))
        except Exception:  # noqa: BLE001 — a trace that cannot be written leaves the seal as it is
            pass
        return {"ok": True, "content_hash": content_hash, "ledgered": ledgered,
                # /s/<hash> is the human-readable, crawlable, citable receipt page (server-rendered);
                # /seal?hash= remains the raw JSON for machines.
                "cite_url": f"{_public_base(config)}/s/{content_hash}"}
    except Exception as exc:  # noqa: BLE001 — never break a verdict because sealing failed
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}"}


# ── the trace beside a seal ──────────────────────────────────────────────────────────────────────────────────────────
# A seal's address is the hash of its record, and the record holds the verdict, not the code that gave it. That is on
# purpose (2026-12-04, and the owner's pick of 2026-12-13): the same verdict under a changed checker is one record with
# one address, so no seal moves when the checker is fixed. What gave the verdict is kept BESIDE the seal, the way a
# checked packet is (cas.store_spec), and the seal's hash does not cover it:
#
#     <cas>/traces/<seal hash>/<trace hash>.json
#
# One file per checker that gave this verdict: sealing it again under the same checker writes the same bytes to the
# same name, so nothing new; under a changed checker a second trace lands beside the first. A trace holds no clock, so
# two runs of one checker cannot differ. It names:
#   * engine          the package's version (__version__);
#   * checker         the commit and where that was read: the install's own address (a release archive, or the commit
#                     pip recorded) or the checkout's HEAD; where neither names one, "not known" and why. Never guessed.
#   * domains         for each domain on the trail, its verifier fingerprint and every file that fingerprint hashes
#                     (module, file, sha256): the same files, in the same order, bucket.py keys a remembered verdict
#                     by, so a trace is read later against that day's bytes file by file (tools/trace.py seal HASH);
#   * library_in_use  whether a host's library was in use; what it answers is in neither the packet nor the code, so
#                     such a verdict is not traced to bytes, and the trace says so (not_traced).
# What no trace reaches: the printed source behind a table, which a verifier names by label, not by hash.
# This lives here, not in a module of its own: no verdict rests on receipts (tools/trace.py file
# src/concordance_core/receipts.py), so the trace moved no fingerprint, and the core keeps its module count.

_PKG = Path(__file__).resolve().parent
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z")               # a git commit: sha-1, or sha-256
_ARCHIVE = re.compile(r"/archive/([0-9a-f]{40})\.(?:tar\.gz|zip)\Z")   # GitHub's archive of one commit
_CHECKER: Optional[Dict[str, Any]] = None
_RESTS: Dict[str, Dict[str, Any]] = {}

COMMIT_NOT_KNOWN = "not known: neither the install's address nor a checkout's HEAD names a commit"
LIBRARY_NOT_TRACED = ("a host's library was in use: what it answered is in neither the packet nor the code, so this "
                      "verdict is not traced to bytes")


def checker_commit() -> Dict[str, Any]:
    """The commit this process's checker was installed or checked out at, and where that was read. Read once."""
    global _CHECKER
    if _CHECKER is None:
        _CHECKER = _commit_from_install() or _commit_from_checkout(_PKG) or {"commit": None, "from": COMMIT_NOT_KNOWN}
    return dict(_CHECKER)


def _commit_from_install() -> Optional[Dict[str, Any]]:
    """The commit in the address pip recorded, only for the install whose files are the ones running: a source tree on
    the path beside an install is not that install, and its address would name another commit."""
    try:
        import importlib.metadata as md
        dist = md.distribution("concordance-core")
        if Path(str(dist.locate_file("concordance_core/__init__.py"))).resolve() != _PKG / "__init__.py":
            return None
        raw = json.loads(dist.read_text("direct_url.json") or "{}")
    except Exception:  # noqa: BLE001 — no install, or none readable: not this source
        return None
    return commit_from_address(raw)


def commit_from_address(raw: Any) -> Optional[Dict[str, Any]]:
    """The commit a direct_url.json names (PEP 610), or None: pip's vcs_info, else a release archive's URL."""
    if not isinstance(raw, dict):
        return None
    vcs = raw.get("vcs_info")
    if isinstance(vcs, dict) and isinstance(vcs.get("commit_id"), str) and _COMMIT.match(vcs["commit_id"]):
        return {"commit": vcs["commit_id"], "from": "the install's address (the commit pip recorded)"}
    m = _ARCHIVE.search(str(raw.get("url") or ""))
    if m:
        return {"commit": m.group(1), "from": "the install's address (a release archive)"}
    return None


def _commit_from_checkout(pkg: Path) -> Optional[Dict[str, Any]]:
    """The HEAD of the checkout the package runs from (src/concordance_core in a clone, as nh-v3 runs), read from
    .git's own files: nothing is run. The file hashes in the trace are what ran, committed or not."""
    if pkg.parent.name != "src":
        return None
    try:
        commit = git_head(pkg.parent.parent / ".git")
    except (OSError, UnicodeDecodeError):
        return None
    return {"commit": commit, "from": "the checkout's HEAD"} if commit else None


def git_head(dotgit: Path) -> Optional[str]:
    """The commit HEAD names, from the files of a .git directory or a worktree's .git file; None if unreadable."""
    if dotgit.is_file():                                                # a worktree: .git names its own git dir
        line = dotgit.read_text(encoding="utf-8").strip()
        if not line.startswith("gitdir:"):
            return None
        gitdir = (dotgit.parent / line[len("gitdir:"):].strip()).resolve()
    elif dotgit.is_dir():
        gitdir = dotgit
    else:
        return None
    head = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
    if _COMMIT.match(head):                                             # detached
        return head
    if not head.startswith("ref: "):
        return None
    ref = head[len("ref: "):].strip()
    if not ref.startswith("refs/") or ".." in ref.split("/"):
        return None
    common = gitdir
    if (gitdir / "commondir").is_file():                                # a worktree's branches live in the main repo
        common = (gitdir / (gitdir / "commondir").read_text(encoding="utf-8").strip()).resolve()
    for base in (gitdir, common):
        loose = base.joinpath(*ref.split("/"))
        if loose.is_file():
            value = loose.read_text(encoding="utf-8").strip()
            return value if _COMMIT.match(value) else None
    packed = common / "packed-refs"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8").splitlines():
            sha, _, name = line.partition(" ")
            if name.strip() == ref and _COMMIT.match(sha):
                return sha
    return None


def _file_of(module: str) -> str:
    """A module's file, relative to the package's parent, with forward slashes; the module name if unknown."""
    from . import bucket
    p = bucket._source(module)
    if p is None:
        return module
    try:
        return p.resolve().relative_to(_PKG.parent).as_posix()
    except ValueError:
        return p.as_posix()


def domain_bytes(domain: str) -> Dict[str, Any]:
    """A domain's fingerprint and the files it hashes, each with its sha256. Taken once a process, as the fingerprint
    is; if the bytes read here do not hash to the fingerprint this process keyed its verdicts by, the trace says so."""
    from . import bucket
    d = (domain or "").strip().lower()
    if d in _RESTS:
        return _RESTS[d]
    try:
        sources = bucket._sources(d)
    except Exception:  # noqa: BLE001 — a domain whose sources cannot be read is traced as unknown, never fails a seal
        sources = {}
    if not sources:
        entry: Dict[str, Any] = {"domain": d, "fingerprint": "unknown", "sources": []}
    else:
        h = hashlib.sha256()
        for module in sorted(sources):
            h.update(module.encode("utf-8") + b"\0" + sources[module])
        fingerprint = bucket.verifier_fingerprint(d)
        entry = {"domain": d, "fingerprint": fingerprint,
                 "sources": [{"module": m, "file": _file_of(m), "sha256": hashlib.sha256(sources[m]).hexdigest()}
                             for m in sorted(sources)]}
        if h.hexdigest()[:16] != fingerprint:
            entry["note"] = "these files are not the bytes this process's fingerprint was taken from"
    _RESTS[d] = entry
    return entry


def _trail_domains(result: Dict[str, Any], domain: str) -> List[str]:
    named = {str(e.get("domain") or "").strip().lower() for e in (result.get("trail") or []) if isinstance(e, dict)}
    named.discard("")
    return sorted(named or {(domain or "").strip().lower()})


def _library_in_use() -> bool:
    """Whether a host's library is in use. In a cell, current() raises NeedsTheLibrary (a BaseException, so no check
    can read it as a miss): the front holds one, so one is in use. The trace is no check; it records that and goes on."""
    from . import library
    try:
        return library.current() is not None
    except library.NeedsTheLibrary:
        return True


def trace_of(result: Dict[str, Any], *, domain: str, seal_hash: str) -> Dict[str, Any]:
    """What gave this verdict: the engine, the checker's commit, and the bytes of each domain on its trail."""
    from . import __version__
    t: Dict[str, Any] = {"seal": seal_hash, "engine": __version__, "checker": checker_commit(),
                         "domains": [domain_bytes(d) for d in _trail_domains(result, domain)],
                         "library_in_use": _library_in_use()}
    if t["library_in_use"]:
        t["not_traced"] = LIBRARY_NOT_TRACED
    return t


def _traces_dir(base_dir: Optional[Path]) -> Path:
    return (base_dir or cas._cas_dir()) / "traces"


def store_trace(seal_hash: str, trace: Dict[str, Any], *, base_dir: Optional[Path] = None) -> Optional[str]:
    """File a trace beside its seal under the trace's own hash; the trace's hash, or None for a hash that is not one."""
    from .validate import canonical_json_bytes, sha256_bytes
    if not cas._valid_hash(seal_hash):
        return None
    b = canonical_json_bytes(trace)
    h = sha256_bytes(b)
    p = _traces_dir(base_dir) / seal_hash / (h + ".json")
    if not p.exists() or p.read_bytes() != b:
        cas.write_whole(p, b)
    return h


def traces(seal_hash: str, *, base_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Every trace beside a seal, the first written first. A file whose bytes do not hash to its name is not read."""
    from .validate import sha256_bytes
    if not cas._valid_hash(seal_hash):
        return []
    d = _traces_dir(base_dir) / seal_hash
    if not d.is_dir():
        return []
    found = []
    for p in d.glob("*.json"):
        if not cas._valid_hash(p.stem):
            continue
        try:
            b = p.read_bytes()
            when = p.stat().st_mtime
        except OSError:
            continue
        if sha256_bytes(b) != p.stem:
            continue
        try:
            found.append((when, p.stem, json.loads(b.decode("utf-8"))))
        except ValueError:
            continue
    return [t for _w, _h, t in sorted(found, key=lambda x: (x[0], x[1]))]


_VALUE_PII = ("EMAIL", "SSN")   # a URL, an IP address or a long run of digits is an input some checks take


def personal_data(trail: List[Dict[str, Any]]) -> Optional[str]:
    """Where a trail would carry personal data into a permanent record, named without the value; None if nowhere.

    The claim text is redacted on its way into a record; a step's id, its `uses` and the packet filed beside the seal
    were not, so an email given as a step id was kept for good (2026-12-11). An id, a `uses` entry or a field name
    may hold nothing the redactor knows; a string value in the packet may hold no email address and no SSN."""
    for i, t in enumerate(trail):
        for f in [t.get("id"), *(t.get("uses") or [])]:
            if isinstance(f, str) and redact.has_pii(f):
                return f"the id of step {i + 1}" if f == t.get("id") else f"a step named in the uses of step {i + 1}"
        hit = _pii_in(t.get("_spec"), "")
        if hit:
            return f"the packet of step {i + 1}, at {hit}"
    return None


def _pii_in(o: Any, path: str) -> Optional[str]:
    if isinstance(o, dict):
        for k, v in o.items():
            p = f"{path}.{k}" if path else str(k)
            if isinstance(k, str) and redact.has_pii(k):
                return f"a field name under {path or 'the top'}"
            hit = _pii_in(v, p)
            if hit:
                return hit
    elif isinstance(o, (list, tuple)):
        for j, v in enumerate(o):
            hit = _pii_in(v, f"{path}[{j}]")
            if hit:
                return hit
    elif isinstance(o, str) and any(label in _VALUE_PII for _s, _e, label, _v in redact.pii_spans(o)):
        return path or "the packet"
    return None


def attach(result: Dict[str, Any], *, config: EngineConfig, domain: str = "mathematics",
           enabled: bool = True, index: Optional[bool] = None, card: bool = True) -> Dict[str, Any]:
    """Return a copy of `result` with an honest seal attached.

    seal = {content_hash, cite_url, ledgered} when a real seal was stored; seal = null with a
    seal_error when minting was attempted and failed; seal omitted only when disabled.

    `index` controls immediate corpus searchability of the receipt/verified cards: None (default)
    reads CONCORDANCE_SEAL_INDEX (see `_index_default` — True unless a cold batch tool sets it off);
    True/False force it. The seal itself (CAS object + ledger link) is identical regardless."""
    out = dict(result)
    withheld = personal_data(result.get("trail") or []) if enabled else None
    # the packets that were checked travel on the trail as `_spec`; file each beside the seal (by its own
    # hash, which the trail already names as spec_hash) and drop the private key from what is returned
    trail = []
    for t in (result.get("trail") or []):
        t = dict(t)
        spec = t.pop("_spec", None)
        if enabled and not withheld and isinstance(spec, dict):
            try:
                cas.store_spec(spec)
            except Exception:  # noqa: BLE001 — a sidecar failure never fails a seal
                pass
        trail.append(t)
    if trail:
        out["trail"] = trail
        result = dict(result, trail=trail)
    if not enabled:
        return out
    if withheld:
        out["seal"] = None
        out["seal_error"] = (f"not sealed: {withheld} holds personal data. The verdict stands, but a seal is permanent "
                             "and public; take it out and send the packet again")
        return out
    idx = _index_default() if index is None else bool(index)
    s = mint(result, config=config, domain=domain, index=idx, card=card)
    if s.get("ok"):
        out["seal"] = {"content_hash": s["content_hash"], "cite_url": s["cite_url"],
                       "ledgered": s.get("ledgered", False)}
        # 4. KEEP (portion: the verified card) — the sealed result joins the one keeping, so the
        # science and math live in the same graph as Scripture. Off to the side — a mint failure
        # never touches the seal — and idempotent (the same fact is one card). On the cold path
        # (index=False) the card still persists; only its live-corpus insert is deferred.
    else:
        out["seal"] = None
        out["seal_error"] = s.get("error", "seal could not be minted")
    return out
