"""scribe — score one pass of a multi-writer draft against the deterministic engine.

Ported from the 2026-10-20 prototype. The engine is the datum; the SVD over the writers × claims
matrix is a disagreement locator — it says WHERE writers read the spec differently, never whether
anyone is right. A flat spectrum (no dominant disagreement axis, yet real spread) is UNDERDETERMINED
and is returned as such; nothing is ever averaged into an answer.

Inputs
  drafts    [{writer, draft?, claims: [{id, value, formula?}]}]   — one entry per writer
  packets   {claim_id: [steps]}                                   — recompute steps per claim id
            (steps as verify takes them: [{id, domain, spec}]); the claimed value is substituted
            wherever a step's spec carries "<value>" or the key named by `value_key`
  claim_ids optional explicit column order

A Writer is anything with write(spec: str, feedback: str | None) -> {draft, claims}. The core ships
no LLM client; the demo in tools/ shows stub writers.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Protocol, Tuple

from ..derivation import verify_derivation


class Writer(Protocol):
    name: str

    def write(self, spec: str, feedback: Optional[str] = None) -> Dict[str, Any]: ...


# ── matrix ─────────────────────────────────────────────────────────────────────────────────────────
def claim_matrix(drafts: List[Dict[str, Any]], claim_ids: Optional[List[str]] = None):
    """Rows = writers, columns = claims, cells = the stated value (None if missing)."""
    writers = [str(d.get("writer") or f"w{i + 1}") for i, d in enumerate(drafts)]
    if not claim_ids:
        seen: List[str] = []
        for d in drafts:
            for c in d.get("claims") or []:
                if isinstance(c, dict) and c.get("id") and c["id"] not in seen:
                    seen.append(c["id"])
        claim_ids = seen
    M: List[List[Optional[float]]] = []
    for d in drafts:
        by = {c.get("id"): c for c in (d.get("claims") or []) if isinstance(c, dict)}
        row = []
        for cid in claim_ids:
            v = (by.get(cid) or {}).get("value")
            row.append(float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None)
        M.append(row)
    return writers, claim_ids, M


def spectrum(M: List[List[Optional[float]]], claim_ids: List[str]) -> Dict[str, Any]:
    """Column-normalise by the median, centre, SVD. Returns singular values, the top axis (which claims
    carry the disagreement), its share of the variance, and the spread (RMS row norm)."""
    try:
        import numpy as np
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("scribe needs numpy (pip install numpy)") from e
    A = np.array([[np.nan if v is None else v for v in row] for row in M], dtype=float)
    if A.size == 0 or A.shape[0] < 2:
        return {"singular_values": [], "top_axis": [], "top_axis_share": None, "spread": 0.0,
                "means": "fewer than two writers; no disagreement to locate"}
    med = np.nanmedian(A, axis=0)
    med = np.where((med == 0) | np.isnan(med), 1.0, med)
    R = A / med
    R = np.where(np.isnan(R), 1.0, R)          # a missing claim sits at the centre; it carries no weight here
    C = R - R.mean(axis=0)
    U, S, Vt = np.linalg.svd(C, full_matrices=False)
    tot = float((S ** 2).sum())
    share = float(S[0] ** 2 / tot) if tot > 1e-18 else None
    axis = [(claim_ids[j], float(Vt[0, j])) for j in np.argsort(-np.abs(Vt[0]))[:4]] if tot > 1e-18 else []
    spread = float(np.sqrt((C ** 2).sum() / A.shape[0]))
    return {"singular_values": [float(x) for x in S], "top_axis": axis, "top_axis_share": share,
            "spread": spread, "row_norms": [float(np.linalg.norm(C[i])) for i in range(A.shape[0])],
            "means": "columns normalised by their median and centred; the top right-singular vector names the "
                     "claims the writers disagree on most; share = its fraction of total variance"}


# ── verification ───────────────────────────────────────────────────────────────────────────────────
def _fill(steps: List[Dict[str, Any]], value: float, value_key: str) -> Tuple[List[Dict[str, Any]], int]:
    """The packet with the writer's value put in, and how many places took it. None means the recompute checks the
    packet's own numbers and says nothing of this writer's (2026-12-11: three writers $3.6M wrong read CONFIRMED)."""
    out = copy.deepcopy(steps)
    took = 0

    def walk(o):
        nonlocal took
        if isinstance(o, dict):
            for k, v in list(o.items()):
                if v == "<value>" or k == value_key:
                    o[k] = float(value)
                    took += 1
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(out)
    return out, took


def verify_matrix(writers, claim_ids, M, packets: Dict[str, List[Dict[str, Any]]],
                  value_key: str = "claimed_value") -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Run the recompute packets for every (writer, claim). Verdict per cell: CONFIRMED | MISMATCH |
    UNCHECKED (the recompute ran and proved nothing: refused, errored, incomplete or read only in part in any step;
    or the packet never takes the writer's value, so it could only have checked its own)
    | MISSING (no value)
    | NO_PACKET (no recompute defined) | plus the engine detail. A cell reads the composite verdict of all its steps,
    never its first step's status, and an UNCHECKED cell carries that composite and the detail of the step that fell
    short."""
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for i, w in enumerate(writers):
        out[w] = {}
        for j, cid in enumerate(claim_ids):
            v = M[i][j]
            if v is None:
                out[w][cid] = {"verdict": "MISSING", "detail": "no value stated"}
                continue
            steps = packets.get(cid)
            if not steps:
                out[w][cid] = {"verdict": "NO_PACKET", "detail": "no recompute packet for this claim"}
                continue
            filled, took = _fill(steps, v, value_key)
            if not took:
                out[w][cid] = {"verdict": "UNCHECKED", "composite": "INCOMPLETE",
                               "detail": f"the packet never takes this writer's value: no step holds \"<value>\" or a "
                                         f"'{value_key}' field, so its recompute checks its own numbers, not this one"}
                continue
            r = verify_derivation(filled)
            trail = r.get("trail") or []
            t0 = trail[0] if trail else {}
            cell = {"verdict": "CONFIRMED" if r.get("verdict") == "HOLDS" else
                    ("MISMATCH" if r.get("verdict") == "BROKEN" else "UNCHECKED"),
                    "detail": (t0.get("detail") or "")[:240]}
            if cell["verdict"] == "UNCHECKED":
                short = next((t for t in trail if t.get("status") != "CONFIRMED"
                              or (t.get("coverage") or {}).get("complete") is False), {})
                cell["composite"] = r.get("verdict")
                cell["detail"] = (short.get("detail") or r.get("detail") or r.get("read") or "")[:240]
            ref = t0.get("refutations") or {}
            if ref.get("bands"):
                b = ref["bands"][0]
                cell["band"] = [b.get("low"), b.get("high")]
                cell["off_by"] = b.get("off_by")
                cell["used"] = b.get("used")
            out[w][cid] = cell
    return out


def narrow_way(writers, claim_ids, M, verdicts) -> Dict[str, Any]:
    """Elimination, per claim: the band the recompute names, which stated values fell outside it (eliminated,
    with how far), and which survived. The answer is never the average of the drafts; it is what is left after
    the verifier has killed what it can — the narrow way. A claim with no band (no packet, or a verifier that
    has not adopted band()) is reported as un-narrowed."""
    out: Dict[str, Any] = {}
    for j, cid in enumerate(claim_ids):
        band = None
        eliminated, surviving, unknown = [], [], []
        for i, w in enumerate(writers):
            v = M[i][j]
            cell = verdicts[w][cid]
            if cell.get("band") and band is None:
                band = cell["band"]
            if v is None:
                continue
            if cell["verdict"] == "MISMATCH":
                eliminated.append({"writer": w, "value": v, "off_by": cell.get("off_by")})
            elif cell["verdict"] == "CONFIRMED":
                surviving.append({"writer": w, "value": v})
            else:
                unknown.append({"writer": w, "value": v, "why": cell["verdict"]})
        # the bracket: minimum and maximum of what survived (or, un-narrowed, of everything stated), cut to
        # the band. Two bounds make the optimum easy to find; a single point does not.
        pool = [x["value"] for x in surviving] or [x["value"] for x in unknown]
        bracket = None
        if pool:
            mn, mx = min(pool), max(pool)
            if band:
                lo, hi = band
                mn = max(mn, lo) if lo is not None else mn
                mx = min(mx, hi) if hi is not None else mx
            bracket = {"min": mn, "max": mx, "from": "surviving" if surviving else "stated, unverified"}
        # the claim's energy: prediction error of every stated value, clamped — an eliminated value is a full unit
        used = [verdicts[w][cid].get("used") for w in writers if M[writers.index(w)][j] is not None]
        energy = sum(min(float(u), 1.0) ** 2 if isinstance(u, (int, float)) else 0.0 for u in used) + \
                 sum(1.0 for w in writers if verdicts[w][cid]["verdict"] == "MISMATCH" and not isinstance(verdicts[w][cid].get("used"), (int, float)))
        out[cid] = {"band": band, "bracket": bracket, "eliminated": eliminated, "surviving": surviving,
                    "unnarrowed": unknown, "energy": energy,
                    "state": ("narrowed" if band and (surviving or eliminated) else "un-narrowed")}
    return out


# ── the pass report ────────────────────────────────────────────────────────────────────────────────
FLAT_SHARE = 0.5      # below this, no single axis explains the disagreement
SPREAD_TOL = 1e-4     # relative RMS spread; CONVERGED also requires no broken and no unchecked recompute, the real guard


def score_pass(drafts: List[Dict[str, Any]], packets: Optional[Dict[str, List[Dict[str, Any]]]] = None,
               claim_ids: Optional[List[str]] = None, value_key: str = "claimed_value") -> Dict[str, Any]:
    writers, ids, M = claim_matrix(drafts, claim_ids)
    spec = spectrum(M, ids)
    verdicts = verify_matrix(writers, ids, M, packets or {}, value_key)
    broken = {w: [cid for cid in ids if verdicts[w][cid]["verdict"] in ("MISMATCH", "MISSING")] for w in writers}
    unchecked = {w: [cid for cid in ids if verdicts[w][cid]["verdict"] == "UNCHECKED"] for w in writers}
    # no recompute was asked for: nothing fell short, and nothing passed either, so agreement there is not convergence
    no_packet = {w: [cid for cid in ids if verdicts[w][cid]["verdict"] == "NO_PACKET"] for w in writers}
    clean = [w for w in writers if not broken[w] and not unchecked[w]]
    norms = spec.get("row_norms") or [0.0] * len(writers)
    center = min(clean, key=lambda w: norms[writers.index(w)]) if clean else None
    divergent = {}
    for j, cid in enumerate(ids):
        col = [M[i][j] for i in range(len(writers)) if M[i][j] is not None]
        if len(col) > 1 and max(col) != min(col):
            ref = sorted(col)[len(col) // 2] or 1.0
            if (max(col) - min(col)) / abs(ref) > 1e-6:
                divergent[cid] = sorted(col)
    status = "CONVERGED" if (spec["spread"] <= SPREAD_TOL and clean and not any(broken.values())
                             and not any(unchecked.values()) and not any(no_packet.values())) else \
             ("UNDERDETERMINED" if (spec["top_axis_share"] is not None and spec["top_axis_share"] < FLAT_SHARE
                                    and spec["spread"] > SPREAD_TOL) else "OPEN")
    nw = narrow_way(writers, ids, M, verdicts)
    n_elim = sum(len(c["eliminated"]) for c in nw.values())
    n_surv = sum(len(c["surviving"]) for c in nw.values())
    n_narrowed = sum(1 for c in nw.values() if c["state"] == "narrowed")
    read = (f"{n_elim} stated value{'s' if n_elim != 1 else ''} eliminated by counterexample, {n_surv} inside "
            f"the band, across {n_narrowed} of {len(ids)} claims narrowed; status {status}")
    energy = sum(c.get("energy", 0.0) for c in nw.values())
    read += f"; energy {energy:.3g}"
    n_none = sum(len(v) for v in no_packet.values())
    if n_none:
        read += f"; {n_none} stated value{'s' if n_none != 1 else ''} had no recompute, so the pass cannot converge"
    report = {"status": status, "read": read, "energy": energy, "writers": writers, "claim_ids": ids, "matrix": M, "spectrum": spec,
              "verdicts": verdicts, "broken": broken, "broken_total": sum(len(v) for v in broken.values()),
              "unchecked": unchecked, "unchecked_total": sum(len(v) for v in unchecked.values()),
              "no_packet": no_packet, "no_packet_total": n_none,
              "narrow_way": nw,
              "clean_writers": clean, "center": center, "divergent": divergent,
              "means": {"status": "CONVERGED: spread at tolerance and every claim of every writer recomputed and "
                                  "passed; agreement on a claim with no recompute never converges. "
                                  "UNDERDETERMINED: real spread with no dominant axis — the spec is ambiguous, "
                                  "do not average; OPEN: a dominant disagreement axis, or broken, unchecked or "
                                  "unrecomputed claims, remain",
                        "unchecked": "claims whose recompute was refused, errored or incomplete, or whose packet never "
                                     "takes the writer's value: nothing passed, and nothing was proved false",
                        "no_packet": "claims with no recompute packet: nothing was checked, so they keep the pass OPEN",
                        "clean_writers": "writers with no broken and no unchecked claim; a claim with no packet does "
                                         "not count against them, and it does not count for them",
                        "center": "the clean draft nearest the centroid — never an average of drafts",
                        "narrow_way": "per claim: the band the recompute names, the values it eliminated and by how "
                                      "much, the values that survived, and the bracket [min, max] of the survivors "
                                      "cut to the band; the answer is what is left, not a mean",
                        "spectrum": "locates disagreement; it is not evidence of truth (writers sharing training "
                                    "data share errors)"}}
    report["feedback"] = {w: feedback(report, w) for w in writers}
    return report


def feedback(report: Dict[str, Any], writer: str) -> str:
    """What one writer is told before the next pass: the engine's verdicts on ITS claims and the values the
    group diverges on (unattributed). Never the truth, never another writer's draft."""
    L = [f"Pass report for {writer}: status {report['status']}."]
    sp = report["spectrum"]
    if sp.get("top_axis"):
        L.append("Disagreement axis (" + (f"{sp['top_axis_share']:.0%}" if sp.get("top_axis_share") else "n/a") +
                 " of variance): " + ", ".join(f"{c} ({w:+.2f})" for c, w in sp["top_axis"]) + ".")
    L.append("Engine verdicts on your claims:")
    for cid in report["claim_ids"]:
        v = report["verdicts"][writer][cid]
        if v["verdict"] == "MISMATCH" and v.get("band"):
            # the counterexample, not the answer: the band the value must lie in and how far outside it fell
            L.append(f"- {cid}: ELIMINATED — your value is outside [{v['band'][0]:,.6g}, {v['band'][1]:,.6g}] "
                     f"by {v.get('off_by') or 0:+,.6g}; recompute from the packet")
        else:
            L.append(f"- {cid}: {v['verdict']}" + ("" if v["verdict"] == "CONFIRMED" else f" — {v['detail']}"))
    if report["divergent"]:
        L.append("Values the writers diverge on (no names):")
        for cid, vals in report["divergent"].items():
            L.append(f"- {cid}: " + ", ".join(f"{x:,.6g}" for x in vals))
    L.append("Resolve every MISMATCH and every divergent claim from the spec text. Return the full draft and all claims.")
    return "\n".join(L)


def _carry(prev: Optional[Dict[str, Any]], rep: Dict[str, Any]) -> Dict[str, Any]:
    """Stage the brackets: a claim's bracket can only tighten from pass to pass, and a value eliminated once
    stays eliminated. Each pass is a rocket stage — it sheds what the verifier killed and hands the next pass a
    narrower window, never a wider one. The Tesla valve: flow forward is free; a pass whose energy ROSE for a
    claim is backflow — its bracket is not carried, the earlier stage stands, and the rejection is recorded."""
    out: Dict[str, Any] = {}
    for cid, nw in rep["narrow_way"].items():
        p = (prev or {}).get(cid) or {}
        br = nw.get("bracket")
        pb = p.get("bracket")
        rose = p.get("energy") is not None and nw.get("energy", 0.0) > p["energy"] + 1e-12
        if rose:
            br = pb    # backflow: keep the earlier, lower-energy stage
        if br and pb:
            lo, hi = max(br["min"], pb["min"]), min(br["max"], pb["max"])
            br = {"min": lo, "max": hi, "from": br["from"]} if lo <= hi else pb   # inconsistent → keep the older, tighter stage
        elif pb and not br:
            br = pb
        out[cid] = {"band": nw.get("band") or p.get("band"), "bracket": br,
                    "eliminated": list(p.get("eliminated") or []) + [e["value"] for e in nw["eliminated"]],
                    "energy": min(nw.get("energy", 0.0), p["energy"]) if p.get("energy") is not None else nw.get("energy", 0.0),
                    "energy_this_pass": nw.get("energy", 0.0), "backflow_rejected": rose,
                    "stage": (p.get("stage") or 0) + 1}
    return out


def _stage_note(carry: Dict[str, Any]) -> str:
    L = ["Stage constraints from earlier passes (values already eliminated do not return):"]
    for cid, c in carry.items():
        br = c.get("bracket")
        if br:
            L.append(f"- {cid}: stay within [{br['min']:,.6g}, {br['max']:,.6g}]"
                     + (f"; eliminated: {', '.join(f'{v:,.6g}' for v in c['eliminated'])}" if c["eliminated"] else ""))
        elif c["eliminated"]:
            L.append(f"- {cid}: eliminated: {', '.join(f'{v:,.6g}' for v in c['eliminated'])}")
    return "\n".join(L)


def run(writers: List[Writer], spec: str, packets: Dict[str, List[Dict[str, Any]]], passes: int = 3,
        claim_ids: Optional[List[str]] = None, value_key: str = "claimed_value") -> List[Dict[str, Any]]:
    """Drive N writers for up to `passes` stages. Each stage scores the drafts, carries the tightened brackets
    and the eliminated values forward (`report["stages"]`), and feeds every writer its own counterexamples plus
    the stage constraints. Stops early on CONVERGED or UNDERDETERMINED. Context is the caller's business: pass a
    de-identified spec and reapply afterwards."""
    # in-door: writers work on the de-identified skeleton; the held context goes back into the drafts at the end
    from .. import airlock
    passage = airlock.through(spec, lambda skel: skel, minimal=False)
    skeleton = passage.checked if passage.ok else spec
    reports: List[Dict[str, Any]] = []
    fb: Dict[str, Optional[str]] = {w.name: None for w in writers}
    carry: Optional[Dict[str, Any]] = None
    for _ in range(passes):
        drafts = []
        for w in writers:
            d = w.write(skeleton, fb.get(w.name))
            drafts.append({"writer": w.name, **d})
        rep = score_pass(drafts, packets, claim_ids, value_key)
        rep["drafts"] = drafts                              # as written: stripped, what the verifier scored
        carry = _carry(carry, rep)
        rep["stages"] = carry
        # out-door: the same drafts with the held context put back, for the user — never for the next writer
        revealed, paths = airlock.reveal_deep(drafts, passage.stripped) if passage.ok else (drafts, [])
        rep["drafts_revealed"] = revealed
        rep["context"] = airlock.passage_note(passage, paths) if passage.ok else {"stripped": False}
        reports.append(rep)
        if rep["status"] in ("CONVERGED", "UNDERDETERMINED"):
            break
        note = _stage_note(carry)
        fb = {w: rep["feedback"][w] + "\n" + note for w in rep["feedback"]}
    return reports


__all__ = ["Writer", "claim_matrix", "spectrum", "verify_matrix", "narrow_way", "score_pass", "feedback", "run",
           "FLAT_SHARE", "SPREAD_TOL"]
