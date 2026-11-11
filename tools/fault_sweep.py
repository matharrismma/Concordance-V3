#!/usr/bin/env python3
"""THE FAULT SWEEP: does a fault forced inside a check ever read as an answer?

Run 2026-11-11-errors-fail-closed, plan six, THE MEASURE. The verifier code (src/concordance/verifiers/, derivation.py
and compute.py) is loaded through an import hook that inserts, before each statement of each guarded try body (nested
statements included, nested defs not), a call to a controller naming the statement, and at the head of every handler a
call that records which handler took the exception. The hook goes in before anything imports concordance, so the sweep
runs in interpreters of its own and nothing a test suite imported first can escape it.

Every case is read once plainly, in a child interpreter with no hook. Each sweep worker (another child, with the hook)
reads every case once instrumented with no fault, and the two reads must agree in the verdict and in every step's
status, spec_hash and checks, or the case is void. Then, for each statement a case reaches and each of its first three
executions, it raises each of MemoryError, RecursionError, ValueError, TypeError, ZeroDivisionError, NotImplementedError
and every exception a handler of that statement's try names (resolved after _ensure_sympy runs), each built with valid
arguments, and reads the case again. At a measurement handler's measuring statement (tests/fault_sweep_handlers.json
names each, with the claim field it answers), the faults that handler would catch are spared: there its named exception
is the input's own answer, and forcing it would forge an input. Every other fault is forced there, and its named
exceptions are forced at every other statement of its try. The workers split each case's faulted runs between them, so the result does not
depend on how many there are. The catcher is the last handler the forced exception itself entered: a handler that
re-raises it bare passes the catch on; one that raises a different exception ends it. A finding is:

  * a check whose fault a broad handler (except Exception, except BaseException, a bare except), or no instrumented
    handler, took, reading anything but its clean status or ERROR;
  * a check whose fault a handler naming that type took, reading anything but its clean status, ERROR or that
    handler's designed not-checkable reading (NOT_APPLICABLE where its body returns na() or _refused() or raises a
    refusal) - never for MemoryError or RecursionError, which THE RULE lets into no named reading;
  * a step reading CONFIRMED, or a verdict reading HOLDS, under a fault when it does not cleanly;
  * a case whose clean read after its faults differs from its clean read before them (sticky).

A step that reads ERROR under a fault failed closed, whatever its checks; a case that raises out of verify_derivation
reads no verdict, which is fail closed too. A fault that never fired is counted as not fired, never as a pass. In both
children the memo and the cells are off, code execution is off (as tools/benchmark.py runs), the verify window is 60 s
(so load on the machine cannot shed a read to ERROR), PYTHONHASHSEED is 0 (sympy's set order follows str hashes), CC
names no compiler (so riemann_accel takes the same numpy backend on every machine), and the data directory and the
stores are a scratch copy: a write into the checkout's data/ makes the run unsound.

    python tools/fault_sweep.py --set default           # the 60 moat claims, one lighthouse limit row, the two extras
    python tools/fault_sweep.py --set full              # all 1796 benchmark cases and the two extras
    python tools/fault_sweep.py --set full --check      # and compare with the records under tests/
    python tools/fault_sweep.py --table                 # every handler in scope: line, key, clause, kind

--out FILE writes the whole report (every faulted run that is a finding, not grouped) as JSON; --jobs N sets the sweep
workers (default 2). Exit 0 when the run completed (and, with --check, matched the records), 1 when --check found a
difference, 3 when the run is unsound (a void or unsteady case, a write into data/).
"""
from __future__ import annotations

import ast
import builtins
import collections
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOWN = os.path.join(ROOT, "tests", "fault_sweep_known.json")
REACH = os.path.join(ROOT, "tests", "fault_sweep_reach.json")
TABLE = os.path.join(ROOT, "tests", "fault_sweep_handlers.json")

FIXED = ("MemoryError", "RecursionError", "ValueError", "TypeError", "ZeroDivisionError", "NotImplementedError")
NEVER_NAMED = ("MemoryError", "RecursionError")     # no named handler's designed reading covers these (THE RULE)
EXECUTIONS = 3                                      # a statement is faulted on its first three executions
TIMEOUT_S = "60"
JOBS = 2
_TRY = (ast.Try,) + ((ast.TryStar,) if hasattr(ast, "TryStar") else ())
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
BROAD_NAMES = ("Exception", "BaseException")


# ── the scanner: one reading of the source, shared by the hook, the table and the static test ─────────────
def scope_files(root: str = ROOT):
    """Every file whose handlers the run's rule and table cover: the verifiers, derivation.py and compute.py."""
    pkg = os.path.join(root, "src", "concordance")
    ver = os.path.join(pkg, "verifiers")
    files = [os.path.join(ver, f) for f in sorted(os.listdir(ver)) if f.endswith(".py")]
    return files + [os.path.join(pkg, "derivation.py"), os.path.join(pkg, "compute.py")]


def module_key(path: str, root: str = ROOT) -> str:
    """'verifiers.mathematics', 'verifiers' for the package's __init__, 'derivation', 'compute'."""
    rel = os.path.relpath(path, os.path.join(root, "src", "concordance")).replace(os.sep, "/")
    rel = rel[:-3].replace("/", ".")
    return rel[:-len(".__init__")] if rel.endswith(".__init__") else rel


def _dotted(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _dotted(node.value) + "." + node.attr
    return ast.dump(node)


def clause_names(h: ast.ExceptHandler):
    """The names a handler's clause lists, dotted, or ['<bare>']."""
    if h.type is None:
        return ["<bare>"]
    elts = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
    return [_dotted(e) for e in elts]


def is_broad(h: ast.ExceptHandler) -> bool:
    return any(n == "<bare>" or n.rsplit(".", 1)[-1] in BROAD_NAMES for n in clause_names(h))


def _callee(node) -> str:
    if isinstance(node, ast.Call):
        node = node.func
    return _dotted(node).rsplit(".", 1)[-1] if isinstance(node, (ast.Name, ast.Attribute)) else ""


def body_kind(h: ast.ExceptHandler) -> str:
    """What a handler's body reads, from its last statement: error (returns error()), error-dict (returns a dict whose
    status is ERROR), raise (a bare raise), refusal (raises a ...Refused), raises (raises another exception),
    not-checkable (returns na() or _refused()), default (anything else: pass, continue, a value, an assignment)."""
    last = h.body[-1]
    if isinstance(last, ast.Raise):
        if last.exc is None:
            return "raise"
        return "refusal" if _callee(last.exc).endswith("Refused") else "raises"
    if isinstance(last, ast.Return) and isinstance(last.value, ast.Call):
        name = _callee(last.value)
        if name == "error":
            return "error"
        if name in ("na", "_refused"):
            return "not-checkable"
    if isinstance(last, ast.Return) and isinstance(last.value, ast.Dict):
        for k, v in zip(last.value.keys, last.value.values):
            if isinstance(k, ast.Constant) and k.value == "status" and isinstance(v, ast.Constant) and v.value == "ERROR":
                return "error-dict"
    return "default"


DESIGNED = {"error": "ERROR", "error-dict": "ERROR", "not-checkable": "NOT_APPLICABLE", "refusal": "NOT_APPLICABLE"}


def stmt_text(stmt: ast.stmt, lines) -> str:
    """A statement as written: a compound statement's header line, a simple statement's whole text; whitespace runs
    collapsed. Read from the source lines (offsets are UTF-8 bytes), so it is the same on every Python version."""
    if any(isinstance(getattr(stmt, f, None), list) and getattr(stmt, f) for f in ("body", "handlers", "cases")):
        text = lines[stmt.lineno - 1]
    else:
        seg = [ln.encode("utf-8") for ln in lines[stmt.lineno - 1:stmt.end_lineno]]
        seg[-1] = seg[-1][:stmt.end_col_offset]
        seg[0] = seg[0][stmt.col_offset:]
        text = " ".join(b.decode("utf-8") for b in seg)
    return " ".join(text.split())


class Scan:
    """Every guarded try, handler and guarded statement of one module, keyed by module, function (dotted qualname, or
    <module>) and the node's position in its function's body (a path such as body[3].body[0].handlers[1]), never by
    line. A statement belongs to the innermost guarded try whose body holds it; the bodies of a try's handlers, else and
    finally belong to the guarded try around that try, if any. Each flip site, named by module, function and statement
    text, is marked, and placed as a site of its own where no try guards it."""

    def __init__(self, source: str, module: str, flips=()):
        self.module, self.source = module, source
        self.lines = re.split(r"\r\n|\r|\n", source)      # the line breaks ast counts, and no others
        self.tree = ast.parse(source)
        self.tries, self.handlers, self.sites = [], [], []
        self._site_of = {}                              # id(stmt) -> index in self.sites
        self._all = collections.defaultdict(list)       # function -> [(path, stmt, its list)] for every statement
        self.site_lists = {}                            # id(list) -> each statement list that holds a site
        self.local_imports = collections.defaultdict(dict)  # function -> {name: (module, attribute or None)}
        self.problems = []
        self._block(self.tree.body, "<module>", "", "body", None)
        for fl in flips:
            if fl.get("module") == module:
                self._flip(fl)

    def _key(self, func, path):
        return f"{self.module}:{func}:{path}"

    def _block(self, stmts, func, prefix, field, guard):
        for i, s in enumerate(stmts):
            self._stmt(s, func, f"{prefix}{field}[{i}]", guard, stmts)

    def _import(self, s, func):
        """A name an import inside a function binds, so a handler there that names it can be resolved."""
        parts = ("concordance." + self.module).split(".")
        package = parts if self.module == "verifiers" else parts[:-1]      # the package __init__ is its own package
        for a in s.names:
            if isinstance(s, ast.Import):                                    # import x.y binds x; import x.y as z, z
                self.local_imports[func][a.asname or a.name.split(".")[0]] = (a.name if a.asname else
                                                                               a.name.split(".")[0], None)
            else:
                base = package[:len(package) - s.level + 1] if s.level else []
                mod = ".".join(base + ([s.module] if s.module else []))
                self.local_imports[func][a.asname or a.name] = (mod, a.name)

    def _stmt(self, s, func, path, guard, within):
        self._all[func].append((path, s, within))
        if isinstance(s, (ast.Import, ast.ImportFrom)) and func != "<module>":
            self._import(s, func)
        if isinstance(s, _SCOPES):
            q = s.name if func == "<module>" else f"{func}.{s.name}"
            self._block(s.body, q, "", "body", None)
            return
        if guard is not None:
            self._add_site(func, path, s, guard, within)
        if isinstance(s, _TRY) and s.handlers:
            tkey = self._key(func, path)
            hkeys = []
            for j, h in enumerate(s.handlers):
                hk = self._key(func, f"{path}.handlers[{j}]")
                hkeys.append(hk)
                kind = body_kind(h)
                self.handlers.append({"key": hk, "try": tkey, "function": func, "line": h.lineno,
                                      "clause": clause_names(h), "broad": is_broad(h), "kind": kind,
                                      "designed": DESIGNED.get(kind), "node": h})
            self.tries.append({"key": tkey, "function": func, "line": s.lineno, "handlers": hkeys})
            self._block(s.body, func, path + ".", "body", tkey)
            for j, h in enumerate(s.handlers):
                self._block(h.body, func, f"{path}.handlers[{j}].", "body", guard)
            self._block(s.orelse, func, path + ".", "orelse", guard)
            self._block(s.finalbody, func, path + ".", "finalbody", guard)
            return
        for field in ("body", "orelse", "finalbody"):
            seq = getattr(s, field, None)
            if isinstance(seq, list) and seq and isinstance(seq[0], ast.stmt):
                self._block(seq, func, path + ".", field, guard)
        for j, c in enumerate(getattr(s, "cases", None) or []):
            self._block(c.body, func, f"{path}.cases[{j}].", "body", guard)

    def _add_site(self, func, path, s, guard, within):
        self.site_lists[id(within)] = within
        self._site_of[id(s)] = len(self.sites)
        self.sites.append({"key": self._key(func, path), "try": guard, "function": func, "line": s.lineno,
                           "node": s, "flip": False})

    def _flip(self, fl):
        hits = [(p, s, w) for p, s, w in self._all.get(fl["function"], ())
                if not isinstance(s, _SCOPES) and stmt_text(s, self.lines) == fl["text"]]
        if len(hits) != 1:
            self.problems.append(f"flip site {fl['module']}:{fl['function']} {fl['text']!r} matches "
                                 f"{len(hits)} statements")
            return
        path, s, within = hits[0]
        if id(s) not in self._site_of:
            self._add_site(fl["function"], path, s, None, within)   # no try guards it: placed for the flip alone
        self.sites[self._site_of[id(s)]]["flip"] = True


def scan_file(path: str, root: str = ROOT, flips=()):
    with open(path, "rb") as fh:
        source = importlib.util.decode_source(fh.read())
    return Scan(source, module_key(path, root), flips)


def all_handlers(root: str = ROOT):
    """Every handler in scope, read statically: what the table and the reach counts are measured against."""
    return [h for path in scope_files(root) for h in scan_file(path, root).handlers]


def broad_handlers(root: str = ROOT):
    return [h for h in all_handlers(root) if h["broad"]]


def site_record(module: str, function: str, text: str, root: str = ROOT) -> dict:
    """The site the hook places at the one statement in module.function written as `text`: its positional key and
    the key of the try that guards it (None where none does)."""
    path = os.path.join(root, "src", "concordance", *module.split(".")) + ".py"
    if not os.path.exists(path):
        path = os.path.join(root, "src", "concordance", *module.split("."), "__init__.py")
    sc = scan_file(path, root, [{"module": module, "function": function, "text": text}])
    if sc.problems:
        raise LookupError("; ".join(sc.problems))
    return next({k: v for k, v in s.items() if k != "node"} for s in sc.sites if s["flip"])


def site_key(module: str, function: str, text: str, root: str = ROOT) -> str:
    return site_record(module, function, text, root)["key"]


def load_measurements(path: str = TABLE):
    """The measurement handlers the table names: {measuring statement key: [handler keys]}."""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh).get("measurement") or []
    out = {}
    for m in rows:
        out.setdefault(m["measuring_statement"]["key"], []).append(m["handler"])
    return out


def load_flips(path: str = REACH):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [dict(module=f["module"], function=f["function"], text=f["text"]) for f in json.load(fh)["flip_sites"]]


# ── the controller: counts every guarded statement, raises the one fault, records who caught it ──────────────
SITES, HANDLERS, TRIES, HANDLER_BY_KEY = [], [], {}, {}     # registries, appended as instrumented modules load
LOCAL_IMPORTS = {}                                          # (module, function) -> {name: (module, attribute)}
COUNTS = []
_STATE = {"target": -1, "exec": 0, "exc": None, "fired": False, "catcher": -1, "clean": None}


def _s(i):
    n = COUNTS[i] + 1
    COUNTS[i] = n
    st = _STATE
    if i == st["target"] and n == st["exec"] and not st["fired"]:
        st["fired"] = True
        raise st["exc"]


def _h(j):
    st = _STATE
    if st["fired"]:
        if sys.exc_info()[1] is st["exc"]:
            st["catcher"] = j
    elif st["clean"] is not None:
        st["clean"][j][type(sys.exc_info()[1]).__name__] += 1


def instrument(source: str, module: str, flips=()):
    """The module's tree with a controller call before each guarded statement and each flip site, and a recorder at
    the head of each handler; the sites and handlers are appended to the registries."""
    sc = Scan(source, module, flips)
    if sc.problems:
        raise RuntimeError("; ".join(sc.problems))
    site_gid, handler_gid = {}, {}
    for s in sc.sites:
        site_gid[id(s["node"])] = len(SITES)
        SITES.append({k: v for k, v in s.items() if k != "node"})
        COUNTS.append(0)
    for h in sc.handlers:
        handler_gid[id(h["node"])] = len(HANDLERS)
        HANDLERS.append({k: v for k, v in h.items() if k != "node"})
        HANDLER_BY_KEY[h["key"]] = HANDLERS[-1]
    for t in sc.tries:
        TRIES[t["key"]] = t
    for func, names in sc.local_imports.items():
        LOCAL_IMPORTS[(module, func)] = names

    def call(name, n, at):
        node = ast.Expr(ast.Call(ast.Name(name, ast.Load()), [ast.Constant(n)], []))
        for sub in ast.walk(node):
            ast.copy_location(sub, at)
        return node

    for value in sc.site_lists.values():
        new = []
        for st in value:
            if id(st) in site_gid:
                new.append(call("__fault_sweep_s__", site_gid[id(st)], st))
            new.append(st)
        value[:] = new
    for h in sc.handlers:
        node = h["node"]
        node.body.insert(0, call("__fault_sweep_h__", handler_gid[id(node)], node.body[0]))
    return sc.tree


_FLIPS = []
MEASURING = {}                                  # a measuring statement's key -> the measurement handlers' keys
_SCOPE = set()


def _target(fullname: str) -> bool:
    return fullname in ("concordance.derivation", "concordance.compute", "concordance.verifiers") or \
        fullname.startswith("concordance.verifiers.")


class _Loader(importlib.machinery.SourceFileLoader):
    """Compiles the instrumented tree; never reads or writes cached bytecode."""

    def get_code(self, fullname):
        source = importlib.util.decode_source(self.get_data(self.path))
        return compile(instrument(source, module_key(self.path), _FLIPS), self.path, "exec", dont_inherit=True)


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if not _target(fullname):
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or not spec.origin or os.path.normcase(os.path.abspath(spec.origin)) not in _SCOPE:
            return spec
        spec.loader = _Loader(fullname, spec.origin)
        return spec


def install_hook(flips=None):
    loaded = sorted(m for m in sys.modules if m == "concordance" or m.startswith("concordance."))
    if loaded:
        raise RuntimeError(f"the hook must be installed before any concordance import; already loaded: {loaded[:5]}")
    _FLIPS[:] = load_flips() if flips is None else flips
    MEASURING.clear()
    MEASURING.update(load_measurements())
    _SCOPE.update(os.path.normcase(os.path.abspath(p)) for p in scope_files())
    builtins.__fault_sweep_s__ = _s
    builtins.__fault_sweep_h__ = _h
    sys.dont_write_bytecode = True
    sys.meta_path.insert(0, _Finder())


# ── the environment both children read in ──────────────────────────────────────────────────────────────────
_STORES = ("cas", "ledger", "notary", ".cache", "cache")


def scratch_data(into: str) -> str:
    """A copy of the checkout's data/ reference files (its runtime stores left out), for CONCORDANCE_DATA_DIR."""
    top = os.path.normcase(os.path.join(ROOT, "data"))
    dst = os.path.join(into, "data")
    shutil.copytree(os.path.join(ROOT, "data"), dst,
                    ignore=lambda d, names: [n for n in names if os.path.normcase(d) == top and n in _STORES])
    for store in ("cas", "ledger"):
        os.makedirs(os.path.join(dst, store), exist_ok=True)
    return dst


def child_env(data_dir: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HARNESS_", "VACUITY_"))}
    env.pop("CONCORDANCE_ALLOW_CODE_EXEC", None)
    env.update(CONCORDANCE_MEMO="0", CONCORDANCE_DATA_DIR=data_dir, CONCORDANCE_CAS_DIR=os.path.join(data_dir, "cas"),
               CONCORDANCE_LEDGER_DIR=os.path.join(data_dir, "ledger"), CONCORDANCE_VERIFY_TIMEOUT_S=TIMEOUT_S,
               CC="fault-sweep-names-no-compiler", PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0",
               PYTHONIOENCODING="utf-8")
    src = os.path.join(ROOT, "src")
    env["PYTHONPATH"] = os.pathsep.join([src] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep)
                                                 if p and p != src])
    return env


_WRITES = []


def _guard_data_writes():
    """Record any write into the checkout's data/; the run is then unsound."""
    data = os.path.normcase(os.path.abspath(os.path.join(ROOT, "data")))
    flags = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC

    def hook(event, args):
        if event == "open" and len(args) >= 3 and isinstance(args[0], (str, bytes, os.PathLike)):
            mode, fl = args[1], args[2]
            writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool(isinstance(fl, int) and fl & flags)
        elif event in ("os.mkdir", "os.remove", "os.rename", "os.rmdir", "shutil.rmtree") and args:
            writes = isinstance(args[0], (str, bytes, os.PathLike))
        else:
            return
        if writes:
            p = os.path.normcase(os.path.abspath(os.fsdecode(args[0])))
            if p == data or p.startswith(data + os.sep):
                _WRITES.append(f"{event} {p}")

    sys.addaudithook(hook)


# ── the cases ─────────────────────────────────────────────────────────────────────────────────────────────
EXTRAS = [
    # checker-97's calendar packet (run line 3): a true day_of_week beside a false utc_offset (New York is UTC-4 in July)
    (False, "extra:calendar_time:true_day_of_week_beside_false_utc_offset",
     [{"id": "c", "domain": "calendar_time", "spec": {"CAL_VERIFY": {
         "date_iso": "2024-01-01", "claimed_day_of_week": "monday", "timezone": "America/New_York",
         "at_iso": "2024-07-01T12:00:00", "claimed_utc_offset_hours": -5}}}]),
    # the stated-precision case: pi = 3.14 holds at the precision its literal states
    (True, "extra:mathematics:pi=3.14_at_its_stated_precision",
     [{"id": "b", "domain": "mathematics", "spec": {"mode": "equality", "params": {
         "expr_a": "pi", "expr_b": "3.14", "claimed_literal": "3.14", "variables": {}}}}]),
]
# one case for each site the known list must hold that the moat claims and the extras miss
DEFAULT_LIGHTHOUSE = ("lighthouse:BM-00437:",)          # lim_{x->0} sin(x)/x = 1, for _limit_answer's try


def cases(which: str):
    """[(label, case id, steps)] in the benchmark's own order, then the extras."""
    import benchmark as B
    moat = [(l, d, [{"id": "b", "domain": "mathematics", "spec": s}]) for l, s, d in B.CLAIMS]
    if which == "default":
        out = moat + [(l, d, s) for l, s, d in B._lighthouse_cases() if d.startswith(DEFAULT_LIGHTHOUSE)] + EXTRAS
    elif which == "full":
        out = (moat + [(l, d, s) for l, s, d in B._domain_cases()] + [(l, d, s) for l, s, d in B._lighthouse_cases()]
               + [(l, d, s) for l, s, d in B._check_cases()] + EXTRAS)
    else:
        raise ValueError(f"unknown set {which!r}")
    seen = collections.Counter()
    unique = []
    for l, d, s in out:
        seen[d] += 1
        unique.append((l, d if seen[d] == 1 else f"{d}#{seen[d]}", s))
    return unique


def warm():
    """As a cell's preload does: the heavy libraries and every verifier module; then the parser's tables."""
    from concordance import cells
    from concordance import derivation as D
    from concordance.verifiers import mathematics as M
    logging.getLogger("concordance").setLevel(logging.CRITICAL)   # the forced timeouts and refusals log; say nothing
    cells.disable()
    assert cells.active() is None
    for name in D.cell_preload():
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001 — as a cell: a sovereign install without a library still starts
            pass
    D.warm()
    M._ensure_sympy()
    return D


def _checks(t):
    ref = t.get("refutations")
    if not ref:
        return None                     # no applicable check reported (all NOT_APPLICABLE), or none ran
    out = [[n, "CONFIRMED"] for n in ref.get("survived") or []]
    out += [[c.get("check"), "MISMATCH"] for c in ref.get("counterexamples") or []]
    out += [[n, "ERROR"] for n in ref.get("errored") or []]
    out += [[n, "NOT_APPLICABLE"] for n in ref.get("not_applicable") or []]
    return sorted(out, key=lambda x: (str(x[0]), x[1]))


def reading(r):
    return {"verdict": r.get("verdict"),
            "steps": [[str(t.get("id")), t.get("status"), t.get("spec_hash"), _checks(t)] for t in r.get("trail") or []]}


def read_case(D, steps):
    try:
        return reading(D.verify_derivation(steps))
    except Exception as e:  # noqa: BLE001 — a raise out of verify_derivation is no verdict: fail closed
        return {"raised": type(e).__name__}


def _drain(D):
    """Wait until no verify thread is left running (a read that timed out keeps its thread until it ends)."""
    for _ in range(D._MAX_WORKERS):
        D._SLOTS.acquire()
    for _ in range(D._MAX_WORKERS):
        D._SLOTS.release()


def _zero():
    COUNTS[:] = [0] * len(COUNTS)


# ── the oracle ────────────────────────────────────────────────────────────────────────────────────────────
ABSENT = "ABSENT"


def _by_name(checks):
    if checks is None:
        return None
    m = collections.defaultdict(list)
    for n, st in checks:
        m[str(n)].append(st)
    return m


def judge(clean, got, catcher, fault):
    """Each way a faulted read differs from the clean read that is a finding; [] when it failed closed or held."""
    if "raised" in got:
        return []
    h = HANDLERS[catcher] if catcher >= 0 else None
    strict = h is None or h["broad"] or h["kind"] == "raise" or fault in NEVER_NAMED
    extra = set() if strict or not h["designed"] else {h["designed"]}
    out = []
    for cs, gs in zip(clean["steps"], got["steps"]):
        sid, cst, gst = cs[0], cs[1], gs[1]
        if gst == "ERROR":
            continue                                        # the step failed closed
        cm, gm = _by_name(cs[3]), _by_name(gs[3])
        if gm is None and gst == "NOT_APPLICABLE" and cm is not None:
            gm = {n: ["NOT_APPLICABLE"] * len(v) for n, v in cm.items()}     # no applicable check: each read NA
        cm, gm = cm or {}, gm or {}
        for name in sorted(set(cm) | set(gm)):
            C, G = sorted(cm.get(name, [])), sorted(gm.get(name, []))
            for k in range(max(len(C), len(G))):
                c = C[k] if k < len(C) else ABSENT
                g = G[k] if k < len(G) else ABSENT
                if g == c or g == "ERROR" or g in extra:
                    continue
                if g == ABSENT and c != "MISMATCH" and gs[3] is not None:
                    continue                                # dropped beside a refusal (mathematics.run): no pass
                if c == ABSENT and g == "NOT_APPLICABLE":
                    continue
                out.append(f"check {sid} {name} {c}>{g}")
        if gst == "CONFIRMED" and cst != "CONFIRMED":
            out.append(f"step {sid} {cst}>CONFIRMED")
    if got.get("verdict") == "HOLDS" and clean.get("verdict") != "HOLDS":
        out.append(f"packet {clean.get('verdict')}>HOLDS")
    return out


# ── forced exceptions ─────────────────────────────────────────────────────────────────────────────────────
def _resolve(name: str, module, local=None):
    """The exception classes a clause name means: the module's globals, then a name an import inside the handler's
    function (or a function around it) binds, then builtins."""
    if name == "<bare>":
        return ()
    parts = name.split(".")
    g = vars(module) if module is not None else {}
    if parts[0] in g:
        v = g[parts[0]]
    elif local and parts[0] in local:
        mod, attr = local[parts[0]]
        try:
            m = importlib.import_module(mod)
        except ImportError:
            return ()
        v = getattr(m, attr, None) if attr else m
        if attr and v is None:
            try:
                v = importlib.import_module(f"{mod}.{attr}")
            except ImportError:
                return ()
    else:
        v = getattr(builtins, parts[0], None)
    for p in parts[1:]:
        v = getattr(v, p, None)
    vals = v if isinstance(v, tuple) else (v,)
    return tuple(c for c in vals if isinstance(c, type) and issubclass(c, BaseException))


def _local(module_key_: str, function: str):
    """The names imports inside a function and every function around it bind (the innermost wins)."""
    out = {}
    parts = function.split(".")
    for n in range(1, len(parts) + 1):
        out.update(LOCAL_IMPORTS.get((module_key_, ".".join(parts[:n])), {}))
    return out


_FAULTS = {}


def faults_for(i: int):
    """(the faults forced at site i, names that did not resolve, the faults spared there). Forced: the fixed six, then
    every Exception subclass a handler of the site's try names. Spared: at a measurement handler's measuring statement,
    every forced fault that handler would catch, since there its named exception is the input's own answer and forcing
    it forges an input; the handler's other statements, and every other type, are still forced."""
    if i in _FAULTS:
        return _FAULTS[i]
    key = SITES[i]["try"]
    out = [getattr(builtins, n) for n in FIXED]
    unresolved, spared = [], []
    if key is not None:
        mkey = key.split(":", 1)[0]
        mod = sys.modules.get("concordance." + mkey)
        for hk in TRIES[key]["handlers"]:
            local = _local(mkey, HANDLER_BY_KEY[hk]["function"])
            for n in HANDLER_BY_KEY[hk]["clause"]:
                got = _resolve(n, mod, local)
                if not got and n != "<bare>" and n.rsplit(".", 1)[-1] not in BROAD_NAMES:
                    unresolved.append(f"{hk} {n}")
                for c in got:
                    if c.__name__ not in BROAD_NAMES and issubclass(c, Exception) and c not in out:
                        out.append(c)
        measured = []
        for hk in MEASURING.get(SITES[i]["key"], ()):
            if hk in TRIES[key]["handlers"]:
                h = HANDLER_BY_KEY[hk]
                for n in h["clause"]:
                    measured.extend(_resolve(n, mod, _local(mkey, h["function"])))
        if measured:
            spared = [c for c in out if issubclass(c, tuple(measured))]
            out = [c for c in out if c not in spared]
    _FAULTS[i] = (out, unresolved, spared)
    return _FAULTS[i]


def build(cls):
    """An instance of cls built with valid arguments, or None."""
    special = {"UnicodeDecodeError": ("utf-8", b"\xff", 0, 1, "forced by tools/fault_sweep.py"),
               "UnicodeEncodeError": ("utf-8", "x", 0, 1, "forced by tools/fault_sweep.py"),
               "UnicodeTranslateError": ("x", 0, 1, "forced by tools/fault_sweep.py"),
               "JSONDecodeError": ("forced by tools/fault_sweep.py", "", 0),
               "CalledProcessError": (1, "forced"), "TimeoutExpired": ("forced", 1)}
    for args in (special.get(cls.__name__), ("forced by tools/fault_sweep.py",), ()):
        if args is None:
            continue
        try:
            e = cls(*args)
        except Exception:  # noqa: BLE001 — try the next way of building it
            continue
        if isinstance(e, cls):
            return e
    return None


# ── the children ──────────────────────────────────────────────────────────────────────────────────────────
def plain_main(which: str, out: str) -> int:
    """The uninstrumented read of every case, in order: what each instrumented clean read must equal."""
    _guard_data_writes()
    sys.path.insert(0, os.path.join(ROOT, "src"))
    D = warm()
    rows = [read_case(D, steps) for _, _, steps in cases(which)]
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"rows": rows, "writes": _WRITES}, fh)
    return 0


def sweep(which: str, plain_rows, worker: int = 0, jobs: int = 1, progress: int = 0):
    """One worker's share: every case read clean, and the faulted runs whose number within their case is this worker's."""
    D = warm()
    case_list = cases(which)
    if len(case_list) != len(plain_rows):
        raise RuntimeError("the plain child read a different case list")
    t0 = time.perf_counter()
    rep = {"set": which, "worker": worker, "jobs": jobs, "cases": len(case_list),
           "case_ids": [d for _, d, _ in case_list], "void": [], "unsteady": [], "findings": [], "runs": 0,
           "not_fired": [], "unbuildable": set(), "unresolved": set(), "measured": {}}
    fired, reached, loops = set(), set(), set()
    moved = collections.Counter()
    # The first, priming read of every case settles lazy state (sympy's tables, module caches), so a case's reach does
    # not depend on which cases ran before it; it is also the read compared with the plain child's.
    first = []
    _STATE["clean"] = collections.defaultdict(collections.Counter)
    for (_label, desc, steps), plain in zip(case_list, plain_rows):
        r = read_case(D, steps)
        _drain(D)
        first.append(r)
        if r != plain:
            rep["void"].append({"case": desc, "plain": plain, "instrumented": r})
    rep["clean_catches"] = {HANDLERS[j]["key"]: dict(c) for j, c in sorted(_STATE["clean"].items())}
    _STATE["clean"] = None
    set_up = {i for i, c in enumerate(COUNTS) if c}            # run while warming or priming (COUNTS not yet zeroed)
    void = {v["case"] for v in rep["void"]}
    for n, (_label, desc, steps) in enumerate(case_list):
        if desc in void or "raised" in first[n]:
            continue
        if progress and n % progress == 0:
            print(f"  worker {worker}: [{n}/{len(case_list)}] {time.perf_counter() - t0:.0f} s, {rep['runs']} faulted "
                  f"runs, {len(rep['findings'])} findings", file=sys.stderr, flush=True)
        _zero()
        clean = read_case(D, steps)
        _drain(D)
        counts = list(COUNTS)
        if clean != first[n]:
            rep["unsteady"].append(desc)
            continue
        k = -1
        for i, c in enumerate(counts):
            if not c:
                continue
            reached.add(i)
            if c > EXECUTIONS:
                loops.add(i)
            excs, unresolved, spared = faults_for(i)
            rep["unresolved"].update(unresolved)
            if spared:
                rep["measured"][SITES[i]["key"]] = sorted(c.__name__ for c in spared)
            for e in range(1, min(c, EXECUTIONS) + 1):
                for cls in excs:
                    k += 1
                    if k % jobs != worker:
                        continue
                    inst = build(cls)
                    if inst is None:
                        rep["unbuildable"].add(f"{SITES[i]['key']} {cls.__name__}")
                        continue
                    _zero()
                    _STATE.update(target=i, exec=e, exc=inst, fired=False, catcher=-1)
                    try:
                        got = read_case(D, steps)
                    finally:
                        _STATE["target"] = -1
                    _drain(D)
                    did, catcher = _STATE["fired"], _STATE["catcher"]
                    _STATE.update(exc=None, fired=False, catcher=-1)
                    rep["runs"] += 1
                    if not did:
                        rep["not_fired"].append(f"{desc} | {SITES[i]['key']} | {e} | {cls.__name__}")
                        continue
                    fired.add(i)
                    ckey = HANDLERS[catcher]["key"] if catcher >= 0 else "-"
                    if "raised" not in got and any(a[2] != b[2] for a, b in zip(clean["steps"], got["steps"])):
                        moved[ckey] += 1
                    bad = judge(clean, got, catcher, cls.__name__)
                    if bad:
                        rep["findings"].append({"case": desc, "site": SITES[i]["key"], "exec": e,
                                                "fault": cls.__name__, "catcher": ckey, "reads": bad})
        _zero()
        after = read_case(D, steps)
        _drain(D)
        if after != clean:
            rep["findings"].append({"case": desc, "site": "-", "exec": 0, "fault": "-", "catcher": "-",
                                    "reads": ["sticky: its clean read after its faults differs"]})
    rep["seconds"] = round(time.perf_counter() - t0, 1)
    fired_tries = {SITES[i]["try"] for i in fired if SITES[i]["try"]}
    rep["reach"] = sorted(SITES[i]["key"] for i in fired)
    rep["reached"] = sorted(SITES[i]["key"] for i in reached)
    rep["set_up_only"] = sorted(SITES[i]["key"] for i in set_up - reached)
    rep["loops"] = sorted(SITES[i]["key"] for i in loops)
    rep["flip_sites"] = {SITES[i]["key"]: (i in fired) for i in range(len(SITES)) if SITES[i]["flip"]}
    rep["handlers_reached"] = sorted(h["key"] for h in HANDLERS if h["try"] in fired_tries)
    rep["spec_hash_moved"] = dict(moved)
    rep["unresolved"] = sorted(rep["unresolved"])
    rep["unbuildable"] = sorted(rep["unbuildable"])
    rep["writes"] = list(_WRITES)
    rep["python"] = sys.version.split()[0]
    return rep


def child_main(which: str, plain_path: str, out: str, worker: int, jobs: int, progress: int) -> int:
    """A sweep worker: the hook goes in before anything imports concordance."""
    install_hook()
    _guard_data_writes()
    sys.path.insert(0, os.path.join(ROOT, "src"))
    with open(plain_path, encoding="utf-8") as fh:
        plain = json.load(fh)
    rep = sweep(which, plain["rows"], worker, jobs, progress)
    rep["writes"] += plain["writes"] if worker == 0 else []
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rep, fh)
    return 0


# ── the coordinator: imports no concordance module ───────────────────────────────────────────────────────────
def _merge(parts):
    rep = {k: parts[0][k] for k in ("set", "cases", "case_ids", "clean_catches", "python")}
    rep["jobs"] = len(parts)
    rep["void"] = parts[0]["void"]
    for k in ("unsteady", "not_fired", "unbuildable", "unresolved", "writes"):
        rep[k] = sorted({x for p in parts for x in p[k]})
    rep["runs"] = sum(p["runs"] for p in parts)
    rep["findings"] = sorted((f for p in parts for f in p["findings"]), key=finding_key)
    sticky = {}
    for f in rep["findings"]:
        sticky.setdefault(finding_key(f), f)
    rep["findings"] = list(sticky.values())                 # a sticky case is named once, whichever worker saw it
    rep["reach"] = sorted(set().union(*(p["reach"] for p in parts)))
    rep["reached"] = sorted(set().union(*(p["reached"] for p in parts)))
    rep["reached_not_fired"] = sorted(set(rep["reached"]) - set(rep["reach"]))
    rep["set_up_only"] = parts[0]["set_up_only"]           # every worker warms and primes alike
    rep["loops"] = sorted(set().union(*(p["loops"] for p in parts)))
    rep["flip_sites"] = {k: any(p["flip_sites"].get(k) for p in parts) for k in parts[0]["flip_sites"]}
    rep["measured"] = dict(sorted({k: v for p in parts for k, v in p["measured"].items()}.items()))
    rep["handlers_reached"] = sorted(set().union(*(p["handlers_reached"] for p in parts)))
    moved = collections.Counter()
    for p in parts:
        moved.update(p["spec_hash_moved"])
    rep["spec_hash_moved"] = dict(sorted(moved.items()))
    rep["worker_seconds"] = [p["seconds"] for p in parts]
    table = {h["key"]: h for h in all_handlers()}
    rep["handlers"] = {"broad": sum(1 for h in table.values() if h["broad"]),
                       "named": sum(1 for h in table.values() if not h["broad"]),
                       "broad_reached": sum(1 for k in rep["handlers_reached"] if table[k]["broad"]),
                       "named_reached": sum(1 for k in rep["handlers_reached"] if not table[k]["broad"])}
    rep["groups"] = group(rep["findings"], rep["case_ids"])
    return rep


def finding_key(f):
    return json.dumps([f["case"], f["site"], f["exec"], f["fault"], f["catcher"], f["reads"]])


def group(findings, case_ids):
    """The findings as the known list holds them: per catcher, statement, fault and what the case read, the number of
    cases and of faulted runs it covers and the first case, in the set's order, that makes it; the faults that agree on
    all of that share one entry, their names listed."""
    order = {d: n for n, d in enumerate(case_ids)}
    g = {}
    for f in findings:
        key = (f["catcher"], f["site"], f["fault"], tuple(f["reads"]))
        e = g.setdefault(key, {"catcher": f["catcher"], "site": f["site"], "fault": f["fault"], "reads": list(f["reads"]),
                               "cases": set(), "runs": 0, "first": f["case"]})
        e["cases"].add(f["case"])
        e["runs"] += 1
        if order.get(f["case"], 1 << 30) < order.get(e["first"], 1 << 30):
            e["first"] = f["case"]
    folded = {}
    for e in g.values():
        k = (e["catcher"], e["site"], tuple(e["reads"]), len(e["cases"]), e["runs"], e["first"])
        folded.setdefault(k, {"catcher": e["catcher"], "site": e["site"], "faults": [], "reads": e["reads"],
                              "cases": len(e["cases"]), "runs": e["runs"], "first": e["first"]})["faults"].append(e["fault"])
    out = [dict(e, faults=sorted(e["faults"])) for e in folded.values()]
    return sorted(out, key=group_key)


def group_key(e):
    return json.dumps([e["catcher"], e["site"], e["reads"], e["faults"], e["cases"], e["runs"], e["first"]])


def run(which: str = "default", jobs: int = JOBS, progress: int = 0, quiet: bool = True):
    """The plain child, then the sweep workers, in a scratch data directory; returns the merged report."""
    t0 = time.perf_counter()
    me = os.path.abspath(__file__)
    with tempfile.TemporaryDirectory(prefix="fault-sweep-") as td:
        env = child_env(scratch_data(td))
        plain_out = os.path.join(td, "plain.json")
        p = subprocess.run([sys.executable, me, "--plain", "--set", which, "--out", plain_out], env=env, cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            raise RuntimeError(f"the plain child exited {p.returncode}: {p.stderr[-4000:]}")
        procs = []
        for w in range(jobs):
            out = os.path.join(td, f"worker{w}.json")
            err = open(os.path.join(td, f"worker{w}.err"), "w", encoding="utf-8")
            argv = [sys.executable, me, "--child", "--set", which, "--plain-rows", plain_out, "--out", out,
                    "--worker", str(w), "--jobs", str(jobs), "--progress", str(progress if w == 0 else 0)]
            procs.append((subprocess.Popen(argv, env=env, cwd=ROOT, stdout=subprocess.DEVNULL,
                                           stderr=None if (w == 0 and not quiet) else err), out, err))
        parts = []
        for proc, out, err in procs:
            rc = proc.wait()
            err.close()
            if rc != 0:
                for q, _, _ in procs:
                    q.kill()
                with open(err.name, encoding="utf-8", errors="replace") as fh:
                    raise RuntimeError(f"a sweep worker exited {rc}: {fh.read()[-4000:]}")
            parts.append(load_json(out))
    rep = _merge(parts)
    rep["wall_seconds"] = round(time.perf_counter() - t0, 1)
    return rep


def soundness(rep):
    out = [f"void: {v['case']} reads differently instrumented" for v in rep["void"]]
    out += [f"unsteady: {d} reads differently on a later clean read" for d in rep["unsteady"]]
    out += [f"wrote into the checkout's data/: {w}" for w in rep["writes"]]
    return out


def summary(rep) -> str:
    h = rep["handlers"]
    lines = [f"FAULT SWEEP {rep['set']}: {rep['cases']} cases, {rep['runs']} faulted runs ({len(rep['not_fired'])} not "
             f"fired), {len(rep['findings'])} findings in {len(rep['groups'])} groups, reach {len(rep['reach'])} "
             f"statements ({len(rep['reached_not_fired'])} more reached but never fired), broad handlers reached "
             f"{h['broad_reached']} of {h['broad']}, named {h['named_reached']} of {h['named']}; {rep['jobs']} workers, "
             f"{max(rep['worker_seconds'])} s sweep, {rep['wall_seconds']} s wall, python {rep['python']}",
             f"  void {len(rep['void'])}, unsteady {len(rep['unsteady'])}, unbuildable {len(rep['unbuildable'])}, "
             f"unresolved {len(rep['unresolved'])}, loops {len(rep['loops'])}, set-up only {len(rep['set_up_only'])}, "
             f"measuring statements spared {len(rep['measured'])}, "
             f"writes into data/ {len(rep['writes'])}"]
    cat = collections.Counter(f["catcher"] for f in rep["findings"])
    for k, n in cat.most_common():
        lines.append(f"  findings caught at {k}: {n}")
    return "\n".join(lines)


# ── the records ───────────────────────────────────────────────────────────────────────────────────────────
def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def compare(rep, known, reach, table):
    """Every way a sweep differs from the records, each line tagged by what it is about: finding (the known list for
    its set), reach (the reach file's statements, run and not-fired counts and handler counts), flip (the flip sites),
    table (the table's reached-by marks and its loops)."""
    which = rep["set"]
    out = []
    want = {group_key(e): e for e in known[which]}
    got = {group_key(e): e for e in rep["groups"]}
    out += [f"finding: not on the known list: {got[k]}" for k in sorted(set(got) - set(want))]
    out += [f"finding: known, no longer made: {want[k]}" for k in sorted(set(want) - set(got))]
    fired = set(rep["reach"])
    out += [f"reach: no fault fired at {k}" for k in reach[which] if k not in fired]
    for field, now in (("runs", rep["runs"]), ("not_fired", len(rep["not_fired"])), ("handlers", rep["handlers"]),
                       ("set_up_only", rep["set_up_only"])):
        if now != reach[field][which]:
            out.append(f"reach: {field} is {now}, the reach file records {reach[field][which]}")
    if len(rep["flip_sites"]) != len(reach["flip_sites"]):
        out.append(f"flip: {len(reach['flip_sites'])} flip sites in the reach file, {len(rep['flip_sites'])} placed")
    out += [f"flip: no fault fired at {k}" for k, ok in sorted(rep["flip_sites"].items()) if not ok]
    reached = set(rep["handlers_reached"])
    for h in table["handlers"]:
        now = h["handler"] in reached
        marked = h["reached"] == "default" if which == "default" else h["reached"] in ("default", "full")
        if marked != now:
            out.append(f"table: marks {h['handler']} reached by {h['reached']}; the {which} sweep "
                       f"{'reaches' if now else 'does not reach'} it")
    measuring = {m["measuring_statement"]["key"] for m in table.get("measurement") or []}
    if which == "full" and set(rep["measured"]) != measuring:
        out.append(f"measure: faults were spared at {sorted(rep['measured'])}, the table's measuring statements are "
                   f"{sorted(measuring)}")
    if which == "default" and not set(rep["measured"]) <= measuring:
        out.append(f"measure: faults were spared at {sorted(set(rep['measured']) - measuring)}, no measuring statement")
    loops = set(table["loops"])
    if which == "full" and set(rep["loops"]) != loops:
        out.append(f"table: its loops differ from the sweep's: {sorted(set(rep['loops']) ^ loops)}")
    if which == "default" and not set(rep["loops"]) <= loops:
        out.append(f"table: loops it does not name: {sorted(set(rep['loops']) - loops)}")
    return out


def print_table() -> int:
    for path in scope_files():
        for h in scan_file(path).handlers:
            print(f"{os.path.relpath(path, ROOT)}:{h['line']}  {h['key']}  [{','.join(h['clause'])}]  "
                  f"{'broad' if h['broad'] else 'named'}  {h['kind']}")
    return 0


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", default="default", choices=("default", "full"))
    ap.add_argument("--out")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--jobs", type=int, default=JOBS)
    ap.add_argument("--progress", type=int, default=0)
    ap.add_argument("--plain", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--plain-rows", help=argparse.SUPPRESS)
    ap.add_argument("--worker", type=int, default=0, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.table:
        return print_table()
    if a.plain:
        return plain_main(a.set, a.out)
    if a.child:
        return child_main(a.set, a.plain_rows, a.out, a.worker, a.jobs, a.progress)
    rep = run(a.set, a.jobs, a.progress, quiet=False)
    problems = soundness(rep)
    differs = compare(rep, load_json(KNOWN), load_json(REACH), load_json(TABLE)) if a.check else []
    rep["unsound"], rep["differs"] = problems, differs
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, indent=1, sort_keys=True)
    print(summary(rep))
    for line in problems + differs[:200]:
        print("  !!", line)
    if a.check:
        print("FAULT SWEEP CHECK " + ("PASS" if not (problems or differs) else f"FAIL ({len(differs)} differences)"))
    return 3 if problems else (1 if differs else 0)


if __name__ == "__main__":
    sys.exit(main())
