"""MCP server — JSON-RPC over stdio (and Streamable HTTP via mcp/http.py). Stdlib only.

Eight tools, listed in tool_registry. Every result is JSON text. Tool failures are results, never
crashes: an internal failure returns code INTERNAL_FAILURE and says it is not a verdict.
"""
from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional

from .. import __version__, cas, clock as _clock
from .. import tool_registry as _registry
from ..config import EngineConfig
from ..derivation import verify_derivation

SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
PROTOCOL_VERSION = SUPPORTED_PROTOCOL_VERSIONS[-1]

INSTRUCTIONS = (
    "Not a truth engine: what can be computed is computed and the claim must fall in a narrow band around it; "
    "the rest is narrowed by attempted refutation, never proven. Start with find_verifier(query) for a packet "
    "schema, then verify(steps=[{id, domain, spec}]). Read the verdict exactly: HOLDS = survived every attempted "
    "refutation, not shown true; PARTIAL = what was checked held and something was left unchecked, which "
    "`coverage` names; BROKEN = a re-runnable counterexample, the only finding about the claim; "
    "INCOMPLETE = nothing applied; SYSTEM_ERROR = our verifier failed; SCHEMA_ERROR names the field to fix. "
    "`read` and `refutations` say what was attempted. seal_fetch returns a record whose re-hash must reproduce "
    "its content hash. Arithmetic and formula application only — never whether a correct result is safe, legal, "
    "or suitable."
)

ERROR_CODES: Dict[str, str] = {
    "INVALID_SPEC": "correct the arguments and retry — the message names what is missing or malformed",
    "SCHEMA_ERROR": "the packet does not match the domain's schema; the message names the field",
    "VERIFIER_NOT_FOUND": "no deterministic verifier covers this domain; consult capabilities for what does",
    "CLAIM_INCOMPLETE": "supply the missing quantities the trail names; the claim was not testable as given",
    "SEAL_NOT_FOUND": "the content hash resolves to nothing held; check the hash",
    "RATE_LIMITED": "back off and retry after the stated interval",
    "INTERNAL_FAILURE": "our fault, not the claim's; retry once, then report it — never read this as a verdict",
    "UNCLASSIFIED": "read the message",
}
_ERROR_PATTERNS = (("rate limit", "RATE_LIMITED"), ("schema", "SCHEMA_ERROR"), ("no seal", "SEAL_NOT_FOUND"),
                   ("not found", "SEAL_NOT_FOUND"), ("required", "INVALID_SPEC"), ("must be", "INVALID_SPEC"),
                   ("invalid", "INVALID_SPEC"), ("malformed", "INVALID_SPEC"), ("no verifier", "VERIFIER_NOT_FOUND"),
                   ("no applicable", "VERIFIER_NOT_FOUND"), ("incomplete", "CLAIM_INCOMPLETE"),
                   ("tool error", "INTERNAL_FAILURE"))

_STR_MAXLEN, _ARR_MAXITEMS, _NUM_BOUND = 4000, 200, 1e12


def negotiate_protocol_version(requested) -> str:
    r = str(requested or "").strip()
    return r if r in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]


def classify_error(message: str) -> str:
    m = str(message or "").lower()
    for pattern, code in _ERROR_PATTERNS:
        if pattern in m:
            return code
    return "UNCLASSIFIED"


def _is_business_error(result: Any) -> bool:
    return (isinstance(result, dict) and "error" in result
            and not (set(result) - {"error", "detail", "why", "hint", "available", "status", "field"}))


def _strictify(schema: Any) -> Any:
    if not isinstance(schema, dict):
        return schema
    s = dict(schema)
    t = s.get("type")
    if t == "object" or "properties" in s:
        s.setdefault("additionalProperties", False)
        if isinstance(s.get("properties"), dict):
            s["properties"] = {k: _strictify(v) for k, v in s["properties"].items()}
    if t == "string" and not any(k in s for k in ("enum", "pattern", "maxLength", "format", "const")):
        s["maxLength"] = _STR_MAXLEN
    if t == "array":
        s.setdefault("maxItems", _ARR_MAXITEMS)
        s["items"] = _strictify(s.get("items") if isinstance(s.get("items"), dict)
                                else {"type": "string", "maxLength": _STR_MAXLEN})
    if t in ("integer", "number"):
        s.setdefault("minimum", -_NUM_BOUND)
        s.setdefault("maximum", _NUM_BOUND)
    return s


def list_tools() -> List[dict]:
    return [{"name": t.name, "description": t.description, "effect": t.effect,
             "inputSchema": _strictify(t.schema)} for t in _registry.REGISTRY]


# ── THE WHOLE REQUEST (2026-12-03) ───────────────────────────────────────────────────────────────
# A call is answered only when every part of it is one the tool handles. Before this an argument the tool
# does not take was dropped with nothing said (measured: all but one of the calls tried), a verify call that carried two
# forms was answered on one of them (6 of 6: a false plain claim beside a true step read HOLDS), a value
# of the wrong JSON type was read as absent (seal: "false" sealed), and a call with nothing the tool could
# use read SYSTEM_ERROR, which blames the verifier. The law is the tool's own schema in tool_registry:
#   * every argument sent is one the schema declares, of the JSON type it declares;
#   * every argument the schema requires is sent;
#   * verify is sent exactly one form: claim, or steps, or mode with params, or document. A form sent with
#     nothing in it is not a second form; sent alone, it is verify's own to answer, as it was.
# A null is an argument not sent. A call that breaks the law is not answered: nothing is computed, nothing
# is sealed, and the reply names each part, with the tools that take it where another tool does.
_JSON_TYPE = {"string": (str, "a string"), "boolean": (bool, "true or false"), "number": ((int, float), "a number"),
              "integer": (int, "a whole number"), "array": (list, "an array"), "object": (dict, "an object")}
_VERIFY_FORMS = ("claim", "steps", "mode", "document")
_REFUSED = "invalid arguments: the call was not answered; nothing was computed and nothing was sealed"
_REFUSED_HINT = ("Every argument sent must be one this tool handles: `available` lists them, and `detail` names "
                 "each part that was not handled, with the tools that take it (`taken_by`) where another tool "
                 "does. Correct the call and send it again.")


def _carries_nothing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip()) or (isinstance(value, (list, dict)) and not value)


def check_arguments(name: str, args: Any) -> Optional[Dict[str, Any]]:
    """None when the call is whole; otherwise the refusal, in the shape of every other argument error
    (error, field, detail, available, hint). A tool this server does not have is not judged here."""
    spec = _registry.BY_NAME.get(name)
    if spec is None:
        return None
    props = spec.schema.get("properties") or {}
    problems: List[Dict[str, Any]] = []
    if not isinstance(args, dict):
        problems.append({"argument": "arguments", "problem": "must be an object of named arguments"})
    else:
        sent = {k: v for k, v in args.items() if v is not None}
        for key, value in sent.items():
            if key not in props:
                p: Dict[str, Any] = {"argument": str(key)[:80], "problem": f"not an argument of {name}"}
                takers = [t.name for t in _registry.REGISTRY if key in (t.schema.get("properties") or {})]
                if takers:
                    p["taken_by"] = takers
                problems.append(p)
                continue
            kind, words = _JSON_TYPE[props[key]["type"]]
            if not isinstance(value, kind) or (isinstance(value, bool) and kind is not bool):
                problems.append({"argument": key, "problem": f"must be {words}"})
            elif "enum" in props[key] and value not in props[key]["enum"]:
                problems.append({"argument": key, "problem": "must be one of: " + ", ".join(props[key]["enum"])})
        for key in spec.schema.get("required") or []:
            if key not in sent:
                problems.append({"argument": key, "problem": "required and not sent"})
        if name == "verify":
            forms = [f for f in _VERIFY_FORMS if not _carries_nothing(sent.get(f))]
            if "mode" not in forms and not _carries_nothing(sent.get("params")):
                problems.append({"argument": "params", "problem": "read only with mode"})
            if len(forms) > 1:
                problems.extend({"argument": f, "problem": "one form to a call; this one was sent with "
                                 + ", ".join(x for x in forms if x != f)} for f in forms)
            elif not any(f in sent for f in _VERIFY_FORMS):     # a form sent empty, alone, is verify's own to answer
                problems.append({"argument": "claim, steps, mode or document",
                                 "problem": "one of them is required and none was sent"})
    if not problems:
        return None
    return {"error": _REFUSED, "field": problems[0]["argument"], "detail": problems,
            "available": sorted(props), "hint": _REFUSED_HINT}


# ── one level down: the keys of a document, a step and a packet ───────────────────────────────────
# Inside steps the published schema sets no rule (a step is an object), so nothing here is refused. The
# verdict stands on what was read, and the reply NAMES what was not, beside the record and never inside it:
#   * a document and a step are read by a closed set of keys (schema.DOCUMENT_KEYS, schema.STEP_KEYS); any
#     other key was not read, and is named;
#   * a packet has no closed set, so a field is named only on two grounds together: no check of the domain
#     names it (schema.stray_fields), and the step's own check, run again without it, gives the same result.
# Labels and notes (schema.ANNOTATIONS) ride along and are not named. A step that binds an input from another
# step is not run again, and one call runs again at most _NOT_USED_STEPS steps; what was not tested is not named.
# A second run that gives out (an error, or out of time) settles nothing: its step is listed and no field named.
_NOT_USED_STEPS = 16
_NOT_USED_MEANS = {
    "document": "a document is read as title, steps, parents and text; these keys were not read",
    "step": "a step is read as id, domain, spec, uses, bind, claim and label; these keys were not read",
    "packet": "no check of this domain names these fields, and this step's own check gives the same result "
              "without them; the verdict does not rest on them",
    "untested": "more steps carry fields no check of their domain names than one call runs again; these "
                "steps were not tested, so nothing is said of their fields",
    "unsettled": "run again, these steps' checks did not reach a result (an error, or out of time), so there is "
                 "nothing to compare and nothing is said of their fields",
}
_REACHED = ("CONFIRMED", "MISMATCH", "NOT_APPLICABLE")       # a check that ran to its own answer; ERROR is none


def _not_used(steps: Any, document: Any = None) -> List[Dict[str, Any]]:
    from .. import schema as _schema
    from ..derivation import verify_step
    found: List[Dict[str, Any]] = []
    if isinstance(document, dict):
        extra = [str(k) for k in document if k not in _schema.DOCUMENT_KEYS and k not in _schema.ANNOTATIONS]
        if extra:
            found.append({"level": "document", "keys": extra, "means": _NOT_USED_MEANS["document"]})
    tested, untested, unsettled = 0, [], []
    for i, step in enumerate(steps if isinstance(steps, list) else []):
        if not isinstance(step, dict):
            continue
        sid = str(step.get("id") or f"s{i}")
        extra = [str(k) for k in step if k not in _schema.STEP_KEYS and k not in _schema.ANNOTATIONS]
        if extra:
            found.append({"level": "step", "step": sid, "keys": extra, "means": _NOT_USED_MEANS["step"]})
        stray = _schema.stray_fields(step)
        if not stray or step.get("bind"):
            continue
        if tested >= _NOT_USED_STEPS:
            untested.append(sid)
            continue
        tested += 1
        spec = step["spec"]
        lean = {k: ({f: v for f, v in val.items() if f not in stray[k]} if k in stray else val)
                for k, val in spec.items() if k not in stray.get("", ())}
        domain = str(step.get("domain", ""))
        without, with_them = verify_step(domain, lean), verify_step(domain, spec)
        if without.get("status") not in _REACHED or with_them.get("status") not in _REACHED:
            unsettled.append(sid)           # two runs that both gave out are equal, and say nothing of the fields
        elif without == with_them:
            found.append({"level": "packet", "step": sid, "keys": [k for keys in stray.values() for k in keys],
                          "means": _NOT_USED_MEANS["packet"]})
    if untested:
        found.append({"level": "packet", "untested_steps": untested, "means": _NOT_USED_MEANS["untested"]})
    if unsettled:
        found.append({"level": "packet", "unsettled_steps": unsettled, "means": _NOT_USED_MEANS["unsettled"]})
    return found


def _with_not_used(out: Any, steps: Any, document: Any = None) -> Any:
    """Put the names beside a result that was computed (a refusal of the steps' shape already names its own)."""
    if isinstance(out, dict) and out.get("verdict") != "SCHEMA_ERROR":
        names = _not_used(steps, document)
        if names:
            out["not_used"] = names
    return out


# ── the plain-claim door ─────────────────────────────────────────────────────────────────────────
def _with_context(out: Dict[str, Any], held: Any) -> Dict[str, Any]:
    """Out-door for packet and document results: put held context back into the response (never the seal)
    and say so. With nothing held, say that too — the loop ran, there was nothing to strip."""
    from .. import airlock as _airlock
    if not getattr(held, "pii_map", None):
        out["context"] = {"stripped": True, "held_placeholders": 0, "reapplied_at": [],
                          "means": "free-text fields were scanned; nothing personal found; numbers are never stripped"}
        return out
    revealed, paths = _airlock.reveal_deep(out, held)
    revealed["context"] = {"stripped": True, "held_placeholders": len(held.pii_map), "reapplied_at": paths,
                           "means": "free-text fields (title, labels, claim text, prose) were de-identified before "
                                    "checking; the seal binds to the stripped form; the originals were put back "
                                    "here by lookup, never regenerated"}
    return revealed


def _verify_plain(claim: str, config: EngineConfig, seal_on: bool, hint: Optional[str]) -> Dict[str, Any]:
    from .. import airlock as _airlock, audit as _audit, text as _text
    if _text.is_crisis(claim):
        return {"verdict": "INCOMPLETE", "claim": claim, "claims_found": 0, "trail": [], "seal": None,
                "generated": False, "crisis": True, "note": _text.CRISIS_RESPONSE}
    passage = _airlock.through(claim, lambda skel: _audit.audit(skel, config, seal=seal_on), minimal=True)
    if passage.leaked:
        return {"verdict": "QUARANTINE", "claim": claim, "claims_found": 0, "trail": [], "seal": None,
                "generated": False,
                "note": "The claim could not be de-identified safely; nothing was sent to the verifier and nothing "
                        "was sealed. Strip the personal details and try again."}
    ar = passage.result if isinstance(passage.result, dict) else {}
    results = ar.get("results") or []
    trail = [{"id": f"a{i + 1}", "domain": c.get("domain"), "status": c.get("status"),
              "detail": c.get("detail", ""), "claim": c.get("claim")} for i, c in enumerate(results)]
    verdict = str(ar.get("verdict") or "")
    out = {"verdict": "INCOMPLETE" if verdict == "NOTHING_TO_CHECK" else verdict,
           "claim": claim, "extracted": True,
           "claims_found": ar.get("claims_found", 0), "held": ar.get("held", 0),
           "broken": ar.get("broken", 0), "unchecked": ar.get("unchecked", 0),
           "checks": [{"claim": c.get("claim"), "verdict": c.get("status"), "domain": c.get("domain"),
                       "detail": c.get("detail")} for c in results],
           "trail": trail, "seal": ar.get("seal") if isinstance(ar.get("seal"), dict) else None,
           "coverage": ar.get("coverage"), "generated": False, "note": ar.get("note", "")}
    out["asks"] = list(ar.get("asks") or [])            # the questions the checks asked, at the top of the reply
    if hint:
        out["domain_hint"] = str(hint)
    # out-door: the user gets their context back everywhere except the sealed parts; the record stays stripped
    out, reapplied = _airlock.reveal_deep(out, passage.stripped)
    out["context"] = _airlock.passage_note(passage, reapplied)
    governed = ((ar.get("coverage") or {}).get("governed") or []) if isinstance(ar.get("coverage"), dict) else []
    if out["verdict"] == "INCOMPLETE":
        out["gap_at"] = claim
        if out["asks"]:
            # a check read the claim and asked for a fact: say so, and point at the question, never at the
            # arithmetic template offered when nothing was recognised
            out["means"] = ("a check read this claim, and a fact it needs was not stated: `asks` names the fact, the "
                            "question and an example to send. This says nothing about whether the claim is true.")
        elif any(c.get("status") == "NOT_APPLICABLE" for c in results):
            # a check read a claim, gave no verdict and asked for nothing (too large to check, a text it could not
            # parse): say that, and never that nothing was recognised or that every claim was governed
            out["means"] = ("a check read this claim and could not judge it: `checks` gives the reason in each "
                            "`detail`. This says nothing about whether the claim is true.")
        elif governed:
            out["means"] = ("every checkable claim here is governed by a negation, a reported belief or a condition "
                            "(see coverage.governed), so it was declined rather than checked as asserted; this says "
                            "nothing about whether the bare claim is true.")
        else:
            out["means"] = ("no deterministic extractor recognised a checkable claim; this says nothing about whether "
                            "the claim is true. Bring the domain's packet as steps=[{id, domain, spec}] "
                            "(find_verifier returns the schema), or {mode, params} for arithmetic.")
            try:
                out["structured"] = _audit.structured_hint(claim)
            except Exception:  # noqa: BLE001
                pass
    return out


def _answer(name: str, args: dict, config: EngineConfig) -> Any:
    args = args or {}
    refusal = check_arguments(name, args)          # the whole request, or no answer (see THE WHOLE REQUEST)
    if refusal:
        return refusal
    if name == "verify":
        if any(not _carries_nothing(args.get(f)) for f in _VERIFY_FORMS):
            # beside a form with something in it, an empty one is not a second form: the one counted is the one read
            args = {k: v for k, v in args.items() if k == "seal" or not _carries_nothing(v)}
        from .. import receipts, schema as _schema
        seal_on = args.get("seal", True) is not False
        from .. import airlock as _airlock
        if isinstance(args.get("document"), dict):
            from .. import compose as _compose, schema as _schema2
            # in-door: titles, labels, prose and claim text are de-identified before anything is checked or
            # sealed; numbers are untouched. The root record binds to the stripped form.
            doc, held = _airlock.strip_fields(args["document"])
            bad = _schema2.validate_steps(doc.get("steps") or [])
            if bad:
                return {"verdict": "SCHEMA_ERROR", "root": None, "problems": bad,
                        "means": "a step's packet did not match its domain's schema; nothing was sealed"}
            out = _compose.seal_document(doc, config, seal=seal_on)
            return _with_context(_with_not_used(out, doc.get("steps"), doc), held)
        claim = str(args.get("claim") or "").strip()
        if claim and not isinstance(args.get("steps"), list) and not args.get("mode"):
            return _verify_plain(claim, config, seal_on, args.get("domain"))
        held, steps = _airlock.Held({}), None
        if isinstance(args.get("steps"), list):
            steps, held = _airlock.strip_fields(args["steps"])
            bad = _schema.validate_steps(steps)
            if bad:
                return {"verdict": "SCHEMA_ERROR", "trail": [], "seal": None, "problems": bad,
                        "means": "a packet did not match its domain's schema; nothing was verified. Fix the named "
                                 "fields (find_verifier returns the schema) and resend."}
            res = verify_derivation(steps)
            dom = str(steps[0].get("domain") or "mathematics") if steps else "mathematics"
        else:
            res = verify_derivation([{"id": "b", "domain": "mathematics",
                                      "spec": {"mode": args.get("mode"), "params": args.get("params", {})}}])
            dom = "mathematics"
        sealed = receipts.attach(res, config=config, domain=dom, enabled=seal_on)
        return _with_context(_with_not_used(sealed, steps), held)      # named beside the record, after the seal
    if name == "discern":
        from .. import discern as _d
        return _d.discern(str(args.get("text") or ""))
    if name == "find_verifier":
        from .. import domain_resolver as _dr, schema as _schema
        # Breadth: ask the resolver for more candidates and serve more schemas, so the edge translator's
        # planner can plan over more actions (the decision is k-independent; only the candidate LIST
        # widens). resolve_domain's default k stays 3 everywhere else, so the confidence/entropy meta
        # other callers read is unchanged.
        r = _dr.resolve_domain(str(args.get("query") or ""), k=6)
        if isinstance(r, dict):
            doms = [r.get("decision")] + [c.get("domain") for c in (r.get("candidates") or [])]
            doms = [d for i, d in enumerate(doms) if d and d not in doms[:i]]
            r["domain"] = r.get("decision")
            r["schemas"] = {d: _schema.schema_for(d) for d in doms[:6]}
            # WHAT ELSE OBEYS IT. The laws the named domain's checks compute by, and any law the query names by
            # its form: each with every check, in any domain, that computes by it. Where no one domain is named,
            # only a law the query names is answered (each candidate's schema still lists its own). Read from
            # the checks themselves (schema.by_law); nothing here goes into a seal.
            named = [r["decision"]] if r.get("decision") else []
            r["by_law"] = {} if r.get("crisis") else _schema.by_law(str(args.get("query") or ""), named)
        return r
    if name == "seal_fetch":
        h = str(args.get("hash", ""))
        rec = cas.fetch(h)
        if rec is None:
            return {"error": "seal not found"}
        # provenance rides beside the record, never inside it: `record` re-hashes to `content_hash` as-is
        from .. import transparency as _tr
        att = _tr.attest(h) if (_tr.status()["issuer_key_configured"] or _tr._sidecar(h)) else None
        if att and "error" not in att:
            return {**rec, "attest": {"envelope": att.get("envelope"), "log": att.get("log"),
                                      "in_toto": att.get("in_toto"), "pq": att.get("pq"),
                                      "agentledger": _tr.agentledger_pob(h),
                                      "means": "verify with docs/verify_receipt.py: re-hash the record (minus content_hash "
                                               "and attest), check the COSE_Sign1 under the issuer key, check the log entry "
                                               "and its inclusion proof; in_toto is the same verdict as an in-toto Statement "
                                               "in a DSSE envelope, for in-toto/SLSA consumers; pq is an ML-DSA (FIPS 204, "
                                               "lattice) signature over the same bytes — durable against the quantum attack "
                                               "that breaks Ed25519; agentledger maps the seal to the AgentLedger "
                                               "proof-of-behavior fields (payload_hash/result_hash/prev_hash)"}}
        return rec
    if name == "audit":
        from .. import audit as _audit, text as _text
        t = str(args.get("text") or "")
        if _text.is_crisis(t):
            return {"verdict": "INCOMPLETE", "claims_found": 0, "results": [], "crisis": True,
                    "note": _text.CRISIS_RESPONSE}
        return _audit.audit(t, config, seal=args.get("seal", True) is not False)
    if name == "scribe":
        from .. import scribe as _scribe
        return _scribe.score_pass(args.get("drafts") or [], packets=args.get("packets") or {},
                                  claim_ids=args.get("claim_ids"))
    if name == "capabilities":
        from .. import capabilities as _cap
        return _cap.statement()
    if name == "ledger_verify":
        from .. import ledger as _ledger
        return _ledger.verify_chain()
    raise KeyError(f"unknown tool: {name}")


# THE TIME IS STATED (2026-12-04). A reply that gives a judgement says when it was given: `judged_at`, the instant
# read from the one clock (clock.py) as text and as a whole second, and whose clock it is. It is put on after the
# verdict and any seal are finished, so it is in the reply and adds nothing to what is sealed. Before this, no
# reply said when it was given. A reply that is only an error judged nothing: it states no time, and so it is still
# typed as an error on the wire (_is_business_error reads the reply's keys).
# Each tool is one or the other, and tests/test_the_time_is_stated.py fails for a tool that is in neither:
_JUDGES = frozenset({"verify", "audit", "scribe", "ledger_verify"})
_STATES_NO_TIME = {
    "seal_fetch": "the reply is the sealed record itself, and it must hash to its own name as it is",
    "discern": "a proposal: it reads the text and judges nothing",
    "find_verifier": "a lookup of which check to send a claim to",
    "capabilities": "a statement of what this engine is",
}


def _call_tool(name: str, args: dict, config: EngineConfig) -> Any:
    out = _answer(name, args, config)
    if name in _JUDGES and isinstance(out, dict) and not _is_business_error(out):
        out = dict(out, judged_at=_clock.stated())
    return out


def handle(request: dict, config: EngineConfig, session: Optional[Dict[str, Any]] = None,
           profile: Optional[str] = None) -> Optional[dict]:
    rid = request.get("id")
    method = request.get("method")
    params = request.get("params")
    if not isinstance(method, str) or not isinstance(params or {}, dict):
        return {"jsonrpc": "2.0", "id": rid, "error": {
            "code": -32600, "message": "a request names its method in words and carries its params as an object"}}
    if method == "initialize":
        negotiated = negotiate_protocol_version((request.get("params") or {}).get("protocolVersion"))
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": negotiated, "capabilities": {"tools": {}},
            "serverInfo": {"name": "concordance", "version": __version__},
            "instructions": INSTRUCTIONS}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": list_tools()}}
    if method == "tools/call":
        p = request.get("params") or {}
        name, args = p.get("name"), p.get("arguments") or {}
        if not isinstance(name, str) or name not in _registry.BY_NAME:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": f"unknown tool: {name}",
                                                          "data": {"tools": list(_registry.NAMES)}}}
        try:
            result = _call_tool(name, args, config)
        except KeyError as e:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": str(e)}}
        except Exception as e:  # noqa: BLE001 — tool errors are results, not crashes
            try:
                from .. import telemetry
                telemetry.record("mcp_error", tool=str(name), detail=f"{type(e).__name__}: {str(e)[:160]}")
            except Exception:  # noqa: BLE001
                pass
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps(
                    {"error": "tool error", "code": "INTERNAL_FAILURE",
                     "remedy": ERROR_CODES["INTERNAL_FAILURE"]})}], "isError": True}}
        if _is_business_error(result):
            code = classify_error(result.get("error"))
            typed = dict(result, code=code, remedy=ERROR_CODES.get(code, ERROR_CODES["UNCLASSIFIED"]))
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps(typed, ensure_ascii=False)}], "isError": True}}
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, default=str)}],
            "isError": False}}
    if method and method.startswith("notifications/"):
        return None
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def serve_stdio(surface: str = "secular") -> None:
    config = EngineConfig()
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")   # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(req, config)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


__all__ = ["handle", "serve_stdio", "list_tools", "check_arguments", "INSTRUCTIONS", "PROTOCOL_VERSION",
           "SUPPORTED_PROTOCOL_VERSIONS", "negotiate_protocol_version"]
