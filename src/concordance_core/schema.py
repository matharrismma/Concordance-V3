"""Packet schemas, generated from the verifiers themselves — never hand-written.

For each verifier module: the artifact key its run() reads (e.g. RE_VERIFY), the fields each
verify_* function reads from its spec, and the docstring's check list. `schema_for(domain)` serves
that as JSON Schema-ish; `validate_steps(steps)` turns a misnamed field into SCHEMA_ERROR naming the
field and its nearest known name, instead of a silent NOT_APPLICABLE.

The same reading gives what each check says about ITSELF: the law written once that it computes by (the call it
makes to that law's own `law()`, which is what it records as `shared_law`), the unit of each output it weighs
(its `band(..., unit=)`), and the unit each field reads (the chain's own reader, verifiers/si_units.py). Nothing
here assigns a law or a unit to a check: where a check's source cannot be read this way, the index says nothing.
`by_law` turns it round: every check, in any domain, that computes by a given law.
"""
from __future__ import annotations

import ast
import copy
import difflib
import importlib
import importlib.util
import inspect
import re
import sys
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import verifiers as _V
from .compute import _UNITS as _FACTORS  # the factor table the chain hands the unit reader (derivation.py)
from .derivation import _MATH_MODES
from .verifiers import base as _base
from .verifiers import mathematics as _math
from .verifiers import si_units as _si


def _module_for(domain: str) -> Optional[str]:
    _V._load_plugins()
    return _V.VERIFIERS.get((domain or "").lower())


def _str_consts(node: ast.AST) -> List[str]:
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


class _FromClaim:
    """Stands where a check's source reads what a claim sets. It is no value, and it is neither true nor false."""

    def __bool__(self) -> bool:
        raise TypeError("set by the claim")


_FROM_CLAIM = _FromClaim()
_ARITH = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
          ast.Div: lambda a, b: a / b}


def _number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _fixed(node: Optional[ast.AST], mod: Any, local: set) -> Any:
    """What an expression in a check's source is before any claim arrives: a literal, a name the module binds, an
    attribute of one, or arithmetic over those. Whatever reads a name the check binds itself is _FROM_CLAIM."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return _FROM_CLAIM if node.id in local else getattr(mod, node.id, _FROM_CLAIM)
    if isinstance(node, ast.Attribute):
        held = _fixed(node.value, mod, local)
        return _FROM_CLAIM if held is _FROM_CLAIM else getattr(held, node.attr, _FROM_CLAIM)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        v = _fixed(node.operand, mod, local)
        return -v if _number(v) else _FROM_CLAIM
    if isinstance(node, ast.BinOp) and type(node.op) in _ARITH:
        a, b = _fixed(node.left, mod, local), _fixed(node.right, mod, local)
        if _number(a) and _number(b):
            try:
                return _ARITH[type(node.op)](a, b)
            except ArithmeticError:
                return _FROM_CLAIM
    return _FROM_CLAIM


def _law_builder(f: Any) -> bool:
    """A law written once is a module that names its FORM and builds its record with law(). No list names them."""
    if f is _FROM_CLAIM:
        return False
    m = sys.modules.get(getattr(f, "__module__", None) or "")
    return m is not None and getattr(m, "law", None) is f and isinstance(getattr(m, "FORM", None), str)


def _binds(fn: ast.AST) -> set:
    """Every name a function binds itself: its parameters and whatever it assigns."""
    return ({n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            | {a.arg for a in ast.walk(fn) if isinstance(a, ast.arg)})


def _spread(call: ast.Call) -> bool:
    """A call written with * or **: what it passes is not in the source."""
    return any(isinstance(x, ast.Starred) for x in call.args) or any(k.arg is None for k in call.keywords)


def _weighed(fn: ast.AST, mod: Any) -> List[Tuple[Optional[ast.AST], Optional[ast.AST]]]:
    """Each band() a function calls, as the two expressions it passes for `what` and for `unit` (None, None where
    the call does not spell its arguments out)."""
    local, out = _binds(fn), []
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and _fixed(n.func, mod, local) is _base.band:
            kw = {k.arg: k.value for k in n.keywords}
            out.append((None, None) if _spread(n) else
                       (n.args[4] if len(n.args) > 4 else kw.get("what", ast.Constant("value")),
                        kw.get("unit", ast.Constant(""))))
    return out


def _through(helper: ast.FunctionDef, call: ast.Call, mod: Any, local: set) -> Optional[List[Tuple[Any, Any]]]:
    """The (what, unit) of each band() a check reaches through one helper of its own module: where the helper
    passes on one of its own parameters, that is the expression the check gave it, or the parameter's default.
    None where the check's call does not spell its arguments out."""
    a = helper.args
    params = [p.arg for p in a.posonlyargs + a.args]
    default = dict(zip(params[len(params) - len(a.defaults):], a.defaults))
    default.update({p.arg: d for p, d in zip(a.kwonlyargs, a.kw_defaults) if d is not None})
    if _spread(call):
        return None
    given: Dict[str, ast.AST] = dict(zip(params, call.args))
    given.update({k.arg: k.value for k in call.keywords})
    inner = _binds(helper)

    def read(node: Optional[ast.AST]) -> Any:
        if isinstance(node, ast.Name) and node.id in params + [p.arg for p in a.kwonlyargs]:
            if node.id in given:
                return _fixed(given[node.id], mod, local)
            return _fixed(default[node.id], mod, set()) if node.id in default else _FROM_CLAIM
        return _fixed(node, mod, inner)
    return [(read(what), read(unit)) for what, unit in _weighed(helper, mod)]


def _says_of_itself(fn: ast.AST, mod: Any, helpers: Dict[str, ast.FunctionDef]) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
    """What one check's own source says: (the shared laws it records, the unit each output it weighs hands on).

    A law is each call the check makes to a law's own `law()`, built by that builder from the arguments that are
    fixed before a claim arrives; an argument the check computes from the claim is listed under `from_claim` and
    given no value. A unit is read as a bind reads it (derivation._unit_handed): every band() that weighs the
    output `actual_<what>`, called by the check or through one helper of its module, must name one unit the
    chain's reader knows. A call that cannot be read this way adds nothing."""
    local = _binds(fn)
    records = "shared_law" in _str_consts(fn)
    laws: List[Dict[str, Any]] = []
    units: Dict[str, set] = {}
    unread = False
    for n in ast.walk(fn):
        if not isinstance(n, ast.Call):
            continue
        f = _fixed(n.func, mod, local)
        if _law_builder(f):
            kw = {k.arg: k.value for k in n.keywords}
            if not records or n.args:                       # a law() takes its arguments by name
                continue
            try:
                rec = f(**{k: _fixed(v, mod, local) for k, v in kw.items()})
            except Exception:  # noqa: BLE001  (the builder had to read what only a claim sets)
                continue
            if isinstance(rec, dict) and isinstance(rec.get("form"), str):
                claim = sorted(k for k, v in rec.items() if v is _FROM_CLAIM)
                rec = {k: v for k, v in rec.items() if v is not _FROM_CLAIM}
                if claim:
                    rec["from_claim"] = claim
                if rec not in laws:
                    laws.append(rec)
        elif isinstance(n.func, ast.Name) and n.func.id in helpers and n.func.id not in local:
            reached = _through(helpers[n.func.id], n, mod, local)
            unread = unread or reached is None
            for what, unit in reached or ():
                if isinstance(what, str):
                    units.setdefault("actual_" + what, set()).add(_si.unit_named(unit, _FACTORS))
                else:
                    unread = True
    for what, unit in _weighed(fn, mod):
        what = _fixed(what, mod, local)
        if isinstance(what, str):
            units.setdefault("actual_" + what, set()).add(_si.unit_named(_fixed(unit, mod, local), _FACTORS))
        else:
            unread = True
    # an output whose name the source does not fix could be any of them: then nothing is said of any
    return laws, ({} if unread else
                  {k: next(iter(v)) for k, v in sorted(units.items()) if len(v) == 1 and None not in v})


@lru_cache(maxsize=None)
def _analyse(mod_path: str) -> Dict[str, Any]:
    mod = importlib.import_module(mod_path)
    src = inspect.getsource(mod)
    tree = ast.parse(src)
    artifact: Optional[str] = None
    artifacts: List[str] = []
    root_fields: set = set()
    checks: Dict[str, List[str]] = {}
    laws: Dict[str, List[Dict[str, Any]]] = {}
    hands_on: Dict[str, Dict[str, str]] = {}
    fields: set = set()
    helpers = {n.name: n for n in tree.body
               if isinstance(n, ast.FunctionDef) and not n.name.startswith("verify_") and _weighed(n, mod)}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "run":
            for n in ast.walk(node):
                # packet.get("KEY") / dispatch(packet, 'KEY', ...)
                if isinstance(n, ast.Call):
                    f = n.func
                    if isinstance(f, ast.Attribute) and f.attr == "get" and n.args and \
                            isinstance(n.args[0], ast.Constant) and re.fullmatch(r"[A-Z][A-Z0-9_]+", str(n.args[0].value)):
                        artifact = artifact or n.args[0].value
                        if n.args[0].value not in artifacts:
                            artifacts.append(n.args[0].value)
                    if isinstance(f, ast.Name) and f.id == "dispatch" and len(n.args) > 1 and \
                            isinstance(n.args[1], ast.Constant):
                        artifact = artifact or n.args[1].value
                        if n.args[1].value not in artifacts:
                            artifacts.append(n.args[1].value)
                if isinstance(n, ast.Compare) and isinstance(n.left, ast.Constant) and isinstance(n.left.value, str):
                    fields.add(n.left.value)
                    if any(isinstance(c, ast.Name) and c.id == "packet" for c in n.comparators):
                        root_fields.add(n.left.value)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" \
                        and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                    v = n.args[0].value
                    if not re.fullmatch(r"[A-Z][A-Z0-9_]+", v):
                        fields.add(v)
                        if isinstance(n.func.value, ast.Name) and n.func.value.id == "packet":
                            root_fields.add(v)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("verify_"):
            # Every identifier-like string constant the check mentions is a candidate field, except the
            # check's own name (name = "...", or the first arg to confirm/na/error/mismatch) and strings
            # with a dot or space. Over-inclusion only loosens SCHEMA_ERROR; under-inclusion rejects valid
            # packets (found live 2026-10-23), so the net is cast wide on purpose.
            not_fields = set()
            for n in ast.walk(node):
                if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "name" for t in n.targets) \
                        and isinstance(n.value, ast.Constant):
                    not_fields.add(n.value.value)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("confirm", "na", "error", "mismatch") \
                        and n.args and isinstance(n.args[0], ast.Constant):
                    not_fields.add(n.args[0].value)
            keys = {s_ for s_ in _str_consts(node)
                    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,60}", s_) and s_ not in not_fields
                    and s_ not in ("spec", "True", "False", "None")}
            checks[node.name[7:]] = sorted(keys)
            fields |= keys
            law, unit = _says_of_itself(node, mod, helpers)
            if law:
                laws[node.name[7:]] = law
            if unit:
                hands_on[node.name[7:]] = unit
        # module-level tables (_RULES, _PLANCK_CHECKS, _CLASSES, …): their identifier-like strings are field
        # names or vocabulary; both are safe to accept
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and (t.id.isupper() or t.id.startswith("_"))
                                                for t in node.targets):
            for c in _str_consts(node):
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,60}", c):
                    fields.add(c)
    # INPUT fields — what a *claim* fills, versus what a check computes. The `fields` set above is
    # deliberately over-inclusive so validate_steps never rejects a valid packet; but a caller reading
    # the schema to BUILD a packet (the edge translator, or a model) must see only the keys a verifier
    # reads from its spec. Found 2026-10-27: the geometry schema advertised a_sq_plus_b_sq / actual_*
    # (computed outputs from the data dict), so the translator asked the model to fill the answer. The
    # inputs are the strings read via spec/gv/packet .get(...) or ["..."], tested with `"x" in spec`,
    # or iterated by an `all(k in gv for k in (...))` membership test.
    _SPEC_NAMES = {"spec", "gv", "packet", "a", "art"}   # the artifact dict's parameter names across modules

    def _is_spec(x: ast.AST) -> bool:
        return isinstance(x, ast.Name) and x.id in _SPEC_NAMES

    input_fields: set = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" \
                and _is_spec(n.func.value) and n.args and isinstance(n.args[0], ast.Constant) \
                and isinstance(n.args[0].value, str):
            input_fields.add(n.args[0].value)
        elif isinstance(n, ast.Subscript) and _is_spec(n.value) \
                and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
            input_fields.add(n.slice.value)
        elif isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], ast.In) \
                and isinstance(n.left, ast.Constant) and isinstance(n.left.value, str) \
                and n.comparators and _is_spec(n.comparators[0]):
            input_fields.add(n.left.value)
        elif isinstance(n, (ast.GeneratorExp, ast.ListComp, ast.SetComp)) \
                and isinstance(n.elt, ast.Compare) and len(n.elt.ops) == 1 and isinstance(n.elt.ops[0], ast.In) \
                and n.elt.comparators and _is_spec(n.elt.comparators[0]):   # all(k in gv for k in (...))
            for gen in n.generators:
                if isinstance(gen.iter, (ast.Tuple, ast.List, ast.Set)):
                    input_fields |= {e.value for e in gen.iter.elts
                                     if isinstance(e, ast.Constant) and isinstance(e.value, str)}
    input_fields = {f for f in input_fields
                    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,60}", f)
                    and not f.startswith("tolerance") and f != "rel_tol"
                    and f not in artifacts}   # the artifact KEY (LIN_VERIFY, GEOM_VERIFY) is the wrapper, not a field
    doc = inspect.getdoc(mod) or ""
    named = re.findall(r"^\s*\*\s+([a-z_]+\.[a-z0-9_]+)", doc, re.M)
    example = None
    m = re.search(r"packet shape[^\n]*\n(\s*\{.*?\n\s*\})", doc, re.S | re.I)
    if m:
        example = m.group(1).strip()
    reads = {f: u for f in sorted(input_fields) for u in (_si.unit_of_field(f),) if u}
    return {"module": mod_path.rsplit(".", 1)[-1], "artifact_key": artifact, "artifact_keys": artifacts, "root_fields": sorted(root_fields),
            "checks": checks, "named_checks": named, "fields": sorted(fields),
            "input_fields": sorted(input_fields), "example": example,
            "laws": laws, "units": {"reads": reads, "hands_on": hands_on}}


def schema_for(domain: str) -> Dict[str, Any]:
    d = (domain or "").lower()
    if d in ("mathematics", "math"):
        return {"domain": "mathematics", "forms": [
            {"shape": {"mode": "<one of %s>" % sorted(_MATH_MODES), "params": {"...": "mode-specific"}},
             "numeric": {"mode": "numeric", "params": {"numeric_expr": "12*3.5", "claimed_value": 42, "rel_tol": 1e-6}},
             "equality": {"mode": "equality", "params": {"expr_a": "(x+1)^2", "expr_b": "x^2+2*x+1", "variables": ["x"]}}}],
            "means": "pure arithmetic and symbolic identities; no artifact key"}
    mod = _module_for(d)
    if not mod:
        return {"error": f"no verifier for domain '{domain}'",
                "available": sorted({v.rsplit('.', 1)[-1] for v in _V.VERIFIERS.values()})}
    a = _analyse(mod)
    # Serve the fields a claim FILLS (what each verify_* reads from its spec), not the wider set that
    # validate_steps tolerates — the latter includes computed-output keys and would tell a caller to
    # fill the answer. Fall back to the wide set only if a module reads its inputs through an
    # unrecognised local (input_fields empty), so no domain loses its schema.
    inp = a.get("input_fields") or a["fields"]
    props = {f: {"type": ["number", "string", "boolean", "array", "object"]} for f in inp}
    return {"domain": d if mod not in _V.VERIFIERS.get("_core", ()) and not mod.startswith(__package__ + ".") else a["module"],
            "artifact_key": a["artifact_key"],
            "packet": {"type": "object", "properties": {a["artifact_key"] or "SPEC": {
                "type": "object", "properties": props, "additionalProperties": True}}},
            "checks": a["checks"], "named_checks": a["named_checks"], "example": a["example"],
            "laws": copy.deepcopy(a["laws"]), "units": copy.deepcopy(a["units"]),
            "means": "the properties are the fields a claim fills (what each verify_* reads from its spec); a "
                     "check fires when its trigger fields are present (see the module's run()). `laws` is the "
                     "shared law a check computes by, as it records it in `shared_law` (`from_claim` lists what "
                     "the claim sets); `units` is the unit each field reads and each output hands on, as a bind "
                     "between steps reads them. Both are read from the checks; a check not listed says nothing"}


def _named(mod_path: str) -> str:
    """The domain a caller names a module by: a core module by its own name, a plugin by the name it registered."""
    if mod_path.startswith(__package__ + "."):
        return mod_path.rsplit(".", 1)[-1]
    return next(k for k, v in sorted(_V.VERIFIERS.items()) if v == mod_path)


@lru_cache(maxsize=None)
def _law_index(mod_paths: Tuple[str, ...]) -> Dict[str, List[Dict[str, Any]]]:
    index: Dict[str, List[Dict[str, Any]]] = {}
    for mp in mod_paths:
        where = getattr(importlib.util.find_spec(mp), "origin", None) or ""
        if where.endswith(".py"):
            with open(where, encoding="utf-8") as fh:
                if "shared_law" not in fh.read():   # records no law: not loaded for this question
                    continue
        for check, recs in sorted(_analyse(mp)["laws"].items()):
            for rec in recs:
                index.setdefault(rec["form"], []).append(
                    {"domain": _named(mp), "check": check, **{k: v for k, v in rec.items() if k != "form"}})
    return index


def by_law(query: str = "", domains: Sequence[str] = ()) -> Dict[str, List[Dict[str, Any]]]:
    """What else obeys it: every check, in any domain, that computes by a law a check of `domains` computes by, or
    by a law `query` names by its form ("log scale", "product of powers"). Keyed by the law's form; empty when
    neither names one."""
    _V._load_plugins()
    index = _law_index(tuple(sorted(set(_V.VERIFIERS.values()))))
    words = " %s " % " ".join(re.findall(r"[a-z0-9]+", str(query or "").lower()))
    want = {form for form in index if " %s " % " ".join(re.findall(r"[a-z0-9]+", form.lower())) in words}
    for d in domains:
        mod = _module_for(d)
        if mod:
            want |= {rec["form"] for recs in _analyse(mod)["laws"].values() for rec in recs}
    return {form: copy.deepcopy(index[form]) for form in sorted(want) if form in index}


SCHEMA_ERROR_MEANS = ("a packet did not match its domain's schema; nothing was verified. Fix the named fields (find_verifier "
                      "returns the schema) and resend.")


def refused(steps: List[Dict[str, Any]], verdict: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The SCHEMA_ERROR these steps are owed, or None. It is read beside the verdict and never in place of one: a claim
    that was settled stands, whatever else its packet names."""
    bad = None if verdict in ("HOLDS", "PARTIAL", "BROKEN") else validate_steps(steps)
    return {"verdict": "SCHEMA_ERROR", "trail": [], "seal": None, "problems": bad, "means": SCHEMA_ERROR_MEANS} if bad else None


_FREE = ("units", "note", "label", "id", "claim", "source", "ref", "claimed_literal", "hedged")


def _misnamed(step: Any, given: Dict[str, Any], known: Sequence[str], a: Dict[str, Any], reader: str) -> List[Dict[str, Any]]:
    """The problem with the names in `given`, if there is one: none of them is read, or one looks misspelt. A name
    that only rides along (a label, a scenario note) is not a problem, and the verifier ignores it. `known` is cast
    wide; what the caller is told to fill is the part of it a claim fills (_analyse's input_fields)."""
    unknown = [k for k in given if k not in known and not str(k).startswith("tolerance") and k not in _FREE
               and not str(k).endswith("_as_written")][:8]         # engine-injected by the extractor
    recognised = any(k in known for k in given)
    near = {u: difflib.get_close_matches(u, list(known), n=2, cutoff=0.75) for u in unknown}
    typo = [u for u in unknown if near[u]]
    if not known or not unknown or (recognised and not typo):
        return []
    return [{"step": step, "field": (typo or unknown)[0],
             "problem": (f"field name(s) look like a misspelling of what {reader} reads" if recognised
                         else f"{reader} reads none of these fields"),
             "unknown": unknown, "nearest": near, "known_fields": (sorted(set(known) & set(a["input_fields"])) or sorted(known))[:40]}]


def validate_steps(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return a list of problems (empty = fine). A problem names the step, the field, and the fix."""
    problems: List[Dict[str, Any]] = []
    for i, st in enumerate(steps or []):
        sid = st.get("id") if isinstance(st, dict) else None
        if not isinstance(st, dict) or not isinstance(st.get("spec"), dict):
            problems.append({"step": sid or i, "field": "spec", "problem": "step must be {id, domain, spec:{...}}"})
            continue
        d = str(st.get("domain") or "").lower()
        spec = st["spec"]
        if d in ("mathematics", "math", ""):
            if "mode" in spec or "MATH_VERIFY" not in spec:
                mode = spec.get("mode")
                if mode not in _MATH_MODES:
                    problems.append({"step": sid, "field": "mode", "problem": f"unknown mode {mode!r}" if mode else "no mode was sent",
                                     "allowed": sorted(_MATH_MODES)})
                elif isinstance(spec.get("params"), dict):
                    a = _analyse(_math.__name__)
                    reads = a["checks"].get(_MATH_MODES[mode].__name__.removeprefix("verify_"), [])
                    problems += _misnamed(sid, spec["params"], reads, a, f"mode {mode!r}")
                continue
        mod = _module_for(d)
        if not mod:
            problems.append({"step": sid, "field": "domain", "problem": f"no verifier for domain '{d}'",
                             "nearest": difflib.get_close_matches(d, list(_V.VERIFIERS), n=3)})
            continue
        a = _analyse(mod)
        keys_all = a.get("artifact_keys") or ([a["artifact_key"]] if a["artifact_key"] else [])
        present = [k for k in keys_all if k in spec]
        if keys_all and not present:
            if "mode" in spec:
                continue   # a math-mode packet routed under a domain name; derivation handles it
            if a.get("root_fields") and any(k in a["root_fields"] for k in spec):
                pass   # a root-level packet the module reads directly (governance timing)
            elif len(keys_all) == 1:
                problems.append({"step": sid, "field": keys_all[0],
                                 "problem": f"spec must carry the artifact key {keys_all[0]!r}", "got": sorted(spec)[:10],
                                 "known_fields": a["input_fields"][:40]})
                continue
        key = present[0] if present else None
        art = spec.get(key) if key else spec
        if not isinstance(art, dict):
            problems.append({"step": sid, "field": key, "problem": "artifact must be an object"})
            continue
        problems += _misnamed(sid, art, a["fields"], a, "this domain")
    return problems


# ── what a document, a step and a packet are read as (2026-12-03: the whole request, one level down) ──────
# A document and a step are read by a closed set of keys (compose.seal_document, derivation.verify_derivation);
# tests/test_whole_request.py runs both on recording dicts so the sets cannot drift from the code. A packet has
# no closed set: its fields are whatever the domain's checks read, and `_analyse` casts that net wide. So for
# a packet this module only NOMINATES: the keys no check of the domain names. Whether such a key had no effect
# is measured by the caller, which re-runs the step without it (mcp.server._not_used).
DOCUMENT_KEYS = ("title", "steps", "parents", "text")
STEP_KEYS = ("id", "domain", "spec", "uses", "bind", "claim", "label")
# carried as a label or a note at any level, never read by a check, and said so in the reply's own words
ANNOTATIONS = ("note", "label", "id", "claim", "source", "ref", "title", "text", "summary", "description")


def _rides_along(key: Any) -> bool:
    return key in ANNOTATIONS or str(key).endswith("_as_written")        # the second: written in by the extractor


def stray_fields(step: Any) -> Dict[str, List[str]]:
    """The keys of one step's spec that no check of its domain names, by where they sit: "" for a key beside
    the packet, the artifact key for a field inside it. One level only: a field nested deeper is not looked at,
    and neither are a math form's params. Empty when there is none."""
    if not isinstance(step, dict) or not isinstance(step.get("spec"), dict):
        return {}
    d, spec = str(step.get("domain") or "").lower(), step["spec"]
    mod = None if d in ("mathematics", "math", "") and "MATH_VERIFY" not in spec else _module_for(d)
    a = _analyse(mod) if mod else {"fields": [], "artifact_keys": [], "artifact_key": None}
    if not mod and "mode" not in spec:
        return {}                                   # no verifier and no math form: nothing to judge a key by
    known = set(a["fields"]) | {"mode", "params"}
    keys_all = a.get("artifact_keys") or ([a["artifact_key"]] if a["artifact_key"] else [])
    found = {"": [str(k) for k in spec if k not in keys_all and k not in known and not _rides_along(k)]}
    for key in keys_all:
        if isinstance(spec.get(key), dict):
            found[key] = [str(k) for k in spec[key] if k not in known and not _rides_along(k)]
    return {where: keys for where, keys in found.items() if keys}


__all__ = ["schema_for", "validate_steps", "refused", "by_law", "stray_fields", "DOCUMENT_KEYS", "STEP_KEYS", "ANNOTATIONS"]
