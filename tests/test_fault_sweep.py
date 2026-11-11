"""The fault sweep: a fault forced inside a check, and what reads it (run 2026-11-11-errors-fail-closed, step measure).

tools/fault_sweep.py forces MemoryError, RecursionError, ValueError, TypeError, ZeroDivisionError, NotImplementedError
and every exception a handler names at each statement of each guarded try body a case reaches, on its first three
executions, in interpreters of its own with an import hook installed before anything imports concordance. These tests
pin what it finds at d5003f5, the step's base, in three records under tests/:

  fault_sweep_known.json     the findings, grouped by catcher, statement and what the case read (faults that agree on
                             the cases and runs share an entry), for the default set and for the full one. The sweep
                             must make exactly these. Step two (fix) empties both lists; the known list may only shrink.
  fault_sweep_reach.json     the statements a fault fired at, keyed by module, function and position in the function's
                             body (never by line), for each set; the flip sites, keyed by module, function and the
                             statement's text, which the hook marks even where no try guards them and which must stay
                             reached; and the run, not-fired and handler counts (the run count bounds the sweep's
                             cost on any machine; its time is measured by hand). The reach may only grow.
  fault_sweep_handlers.json  the table: every broad handler in scope (except Exception, except BaseException, a bare
                             except, in src/concordance/verifiers/, derivation.py and compute.py) with its kind, its
                             disposition and which set reaches it; the named handlers and readings THE RULE keeps; and
                             the statements that run more than three times in some case, which the table holds.

The default set (the 60 moat claims, the lighthouse row lim sin(x)/x at 0 = 1, the calendar packet and pi = 3.14 at
its stated precision) runs here; the full set (all 1796 benchmark cases and the two extras) is behind -m slow, which CI's
slow job runs, and is run by hand before each verdict of the run.

The static test reads each broad handler's body: it passes when the body returns error() or ends in a bare raise, or the
handler is a kept line THE RULE names, or it is one of OPEN_AT_BASE, the handlers whose body today reads otherwise. That
list is what lets the rule stand beside today's code until step two: it may only shrink, step two removes each entry it
fixes, and a broad handler outside it that reads otherwise fails at once.

The table also names THE RULE's two measurement handlers (plan nine): calendar_time.py:97 and networking.py:70, where the
named exception is the input's own answer to the claim (an ISO string or an address that does not parse is invalid).
The sweep never forces those exceptions at the measuring statement, since that forges an input, and still forces them at
every other statement of the try; the tests here check each handler's shape against the bar and run its four real
inputs with no fault.

The tool is loaded inside each test, never at module level, so with it absent every test here reads red.
"""
from __future__ import annotations

import ast
import importlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "fault_sweep.py"
KNOWN = ROOT / "tests" / "fault_sweep_known.json"
REACH = ROOT / "tests" / "fault_sweep_reach.json"
TABLE = ROOT / "tests" / "fault_sweep_handlers.json"
FIXED = ("MemoryError", "RecursionError", "ValueError", "TypeError", "ZeroDivisionError", "NotImplementedError")


def _tool():
    spec = importlib.util.spec_from_file_location("fault_sweep_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


# THE RULE's kept broad handlers, by key (module:function:position), each with the line it held at d5003f5.
KEPT = {
    "verifiers.riemann_accel:_numpy:body[1].body[0].handlers[0]": "riemann_accel.py:42, the optional numpy fallback",
    "verifiers.riemann_accel:_load_c:body[3].handlers[0]": "riemann_accel.py:116, the optional C accelerator fallback",
    "verifiers:_load_plugins:body[4].handlers[0]": "verifiers/__init__.py:183, the plugin loader",
    "derivation:verify_step:body[3].handlers[0]": "derivation.py:287, the engine's own boundary (an ERROR dict)",
    "derivation:warm:body[3].body[0].handlers[0]": "derivation.py:117, derivation.warm, which nothing in V3 calls",
    "compute:_arith:body[14].handlers[0]": "compute.py:230, which nothing in V3 calls",
    "compute:_arith:body[16].handlers[0]": "compute.py:236, which nothing in V3 calls",
    "verifiers.computer_science:verify_functional_correctness:body[6].body[2].handlers[0]":
        "computer_science.py:218, a crash of the code under test, which is the check's subject",
}

# Broad handlers whose body at d5003f5 reads something other than error() or a bare raise and is not a kept line, each
# with its line and kind there: tolerated until step two, which fixes each and deletes its line here. Nothing is added.
OPEN_AT_BASE = frozenset({
    "derivation:_spec_hash:body[1].handlers[0]",                                        # :45 default
    "derivation:_stratum:body[3].handlers[0]",                                          # :314 default
    "derivation:_trust:body[0].handlers[0]",                                            # :445 default
    "verifiers.calendar_time:verify_utc_offset:body[7].handlers[0]",                    # :207 not-checkable
    "verifiers.chemistry:verify_equation:body[3].handlers[0]",                          # :162 not-checkable
    "verifiers.chemistry:verify_equation:body[4].handlers[0]",                          # :171 not-checkable
    "verifiers.linear_algebra:_as_mat:body[2].handlers[0]",                             # :88 default
    "verifiers.linear_algebra:_as_vec:body[2].handlers[0]",                             # :75 default
    "verifiers.mathematics:_domain_mismatch:body[1].handlers[1]",                       # :1115 default
    "verifiers.mathematics:_generators:body[2].handlers[0]",                            # :407 default
    "verifiers.mathematics:_limit_answer:body[4].body[0].handlers[0]",                  # :804 refusal
    "verifiers.mathematics:_off_the_reals:body[1].handlers[0]",                         # :765 default
    "verifiers.mathematics:_on_the_list:body[1].handlers[0]",                           # :723 default
    "verifiers.mathematics:_pole_bases:body[3].handlers[0]",                            # :1097 default
    "verifiers.mathematics:_polynomial_in:body[4].handlers[0]",                         # :2039 default
    "verifiers.mathematics:_same_zeros:body[1].handlers[0]",                            # :1247 default
    "verifiers.mathematics:_settled:body[1].body[0].handlers[0]",                       # :265 default
    "verifiers.mathematics:_worked_equality:body[2].handlers[0]",                       # :1285 default
    "verifiers.mathematics:_worked_equality:body[3].handlers[0]",                       # :1291 default
    "verifiers.mathematics:parse_expression:body[2].handlers[1]",                       # :1069 refusal
    "verifiers.mathematics:verify_equality:body[5].body[6].body[4].body[0].handlers[0]",  # :1338 default
    "verifiers.mathematics:verify_inequality:body[13].handlers[0]",                     # :1536 default
    "verifiers.mathematics:verify_inequality:body[16].body[0].handlers[0]",             # :1551 default
    "verifiers.mathematics:verify_inequality:body[17].body[0].handlers[0]",             # :1560 default
    "verifiers.spectral:_np:body[0].handlers[0]",                                       # :48 default
    "verifiers.spectral:verify_diagonalize:body[10].handlers[0]",                       # :81 default
    "verifiers.wordcraft:_shelf_card_of:body[1].handlers[0]",                           # :180 default
    "verifiers.wordcraft:verify_morphology:body[16].body[0].handlers[0]",               # :469 default
})

# The flips plan six names, and checker-97's two later finds, each as the known list holds it: the statement (by its
# text), the clause of the handler of that statement's own try that catches the fault, the faults, one thing the case
# reads under each, and the case that first makes it in the default set.
NAMED_FLIPS = [
    ("_pole_bases: no pole found, x/x = 1 reads HOLDS (mathematics.py:1092)",
     "verifiers.mathematics", "_pole_bases", "for sub in expr.atoms(Pow):", ["Exception"], FIXED,
     "packet BROKEN>HOLDS", "x/x=1 (undefined at x=0)"),
    ("_domain_mismatch: the unevaluated re-read fails, x/x = 1 reads HOLDS (mathematics.py:1110)",
     "verifiers.mathematics", "_domain_mismatch", "ra = _parse(a_str, var_names, evaluate=False)", ["Exception"], FIXED,
     "packet BROKEN>HOLDS", "x/x=1 (undefined at x=0)"),
    ("the stated-precision path: fa = fb = None, the true pi = 3.14 reads BROKEN (mathematics.py:1336)",
     "verifiers.mathematics", "verify_equality", "fa, fb = float(ea.evalf()), float(eb.evalf())", ["Exception"], FIXED,
     "check b mathematics.equality CONFIRMED>MISMATCH", "extra:mathematics:pi=3.14_at_its_stated_precision"),
    ("calendar: ZoneInfo fails, the false utc_offset is dropped and the packet reads HOLDS (calendar_time.py:205)",
     "verifiers.calendar_time", "verify_utc_offset", "zi = ZoneInfo(tz)", ["Exception"], FIXED,
     "packet BROKEN>HOLDS", "extra:calendar_time:true_day_of_week_beside_false_utc_offset"),
    ("literal_is_claim: the literal is not the claim, the true pi = 3.14 reads BROKEN (base.py:216)",
     "verifiers.base", "literal_is_claim", "c, f = float(claimed), abs(float(literal_factor)) or 1.0",
     ["TypeError", "ValueError", "OverflowError"], ("TypeError", "ValueError", "OverflowError"),
     "check b mathematics.equality CONFIRMED>MISMATCH", "extra:mathematics:pi=3.14_at_its_stated_precision"),
    ("parse_expression: any exception, MemoryError included, reads as a refusal (mathematics.py:1069)",
     "verifiers.mathematics", "parse_expression", 'tree = _ast.parse(source, mode="eval")', ["Exception"], FIXED,
     "check b mathematics.equality CONFIRMED>NOT_APPLICABLE", "Pythagorean identity"),
    ("_limit_answer: any exception, MemoryError included, reads as a refusal (mathematics.py:804)",
     "verifiers.mathematics", "_limit_answer", "sides[side] = limit(function, variable, point, side)", ["Exception"],
     FIXED, "check l mathematics.limit CONFIRMED>NOT_APPLICABLE", "lighthouse:BM-00437:mathematics:correct"),
    ("calendar: a named ImportError drops the false utc_offset and the packet reads HOLDS (calendar_time.py:201)",
     "verifiers.calendar_time", "verify_utc_offset", "from zoneinfo import ZoneInfo", ["ImportError"], ("ImportError",),
     "packet BROKEN>HOLDS", "extra:calendar_time:true_day_of_week_beside_false_utc_offset"),
    ("the inequality's solve step: the false (x-3)**2 > 0 reads NOT_APPLICABLE (mathematics.py:1544)",
     "verifiers.mathematics", "verify_inequality",
     "sol = sp.solve_univariate_inequality(rel, x, relational=False, domain=dom)", ["Exception"], FIXED,
     "check b mathematics.inequality MISMATCH>NOT_APPLICABLE", "(x-3)^2>0 -- false only at x=3 (sampling trap)"),
]


# ── static: the table, the bodies, the named flips, the hook ─────────────────────────────────────────────────
def test_every_broad_handler_is_in_the_table_and_its_body_fails_closed_or_is_named():
    tool = _tool()
    table = _json(TABLE)
    now = {h["key"]: h for h in tool.broad_handlers()}
    rows = {r["handler"]: r for r in table["handlers"]}
    assert len(rows) == len(table["handlers"]), "a handler is listed twice"
    assert sorted(set(now) - set(rows)) == [], "a broad handler missing from the table"
    assert sorted(set(rows) - set(now)) == [], "a table entry whose handler no longer exists"
    assert set(KEPT) <= set(now), "a kept line THE RULE names is gone or moved"
    assert OPEN_AT_BASE <= set(now) - set(KEPT)
    for key, h in sorted(now.items()):
        r = rows[key]
        assert (r["clause"], r["kind"]) == (h["clause"], h["kind"]), (key, r, h["kind"])
        if h["kind"] in ("error", "raise"):
            assert r["disposition"] == "fails closed", key
        elif key in KEPT:
            assert r["disposition"] == "kept" and r["reason"], key
        else:
            assert key in OPEN_AT_BASE, f"{key} ({h['kind']}) neither returns error() nor ends in a bare raise"
            assert r["disposition"] == "open", key
        assert r["reached"] in ("default", "full", "none"), key
    assert {r["handler"] for r in table["handlers"] if r["disposition"] == "kept"} == set(KEPT)


def test_the_named_handlers_the_rule_keeps_are_in_the_table_as_they_read():
    tool = _tool()
    table = _json(TABLE)
    named = {h["key"]: h for h in tool.all_handlers() if not h["broad"]}
    assert table["kept_named"], "THE RULE keeps number_theory's MemoryError-to-ERROR handlers"
    for r in table["kept_named"]:
        h = named[r["handler"]]
        assert (h["clause"], h["kind"]) == (["MemoryError"], "error") == (r["clause"], r["kind"]), r


def test_the_known_list_holds_the_named_flips():
    """While a known list holds any finding it holds every named flip: at the base it must, since the sweep makes them
    and must make exactly the known list (an emptied list fails that test there). Step two empties both lists, as plan
    six says, and from then on every flip site must still be fired at and read fail closed, which the sweep tests hold."""
    tool = _tool()
    known, reach = _json(KNOWN), _json(REACH)
    handlers = {h["key"]: h for h in tool.all_handlers()}
    flips = {(f["module"], f["function"], f["text"]) for f in reach["flip_sites"]}
    assert len(flips) == len(NAMED_FLIPS) == len(reach["flip_sites"])
    for label, module, function, text, clause, faults, read, first in NAMED_FLIPS:
        assert (module, function, text) in flips, f"{label}: not a flip site in the reach file"
        rec = tool.site_record(module, function, text)             # the statement is still there, guarded or not
        site = rec["key"]
        for which in ("default", "full"):
            if not known[which]:
                continue                                    # emptied by the fix: nothing found, nothing to hold
            catchers = [k for k, h in handlers.items() if h["try"] == rec["try"] and h["clause"] == clause]
            assert len(catchers) == 1, (label, site, catchers)
            for fault in faults:
                hits = [g for g in known[which] if (g["catcher"], g["site"]) == (catchers[0], site)
                        and fault in g["faults"] and read in g["reads"]]
                assert hits, f"{label}: the {which} known list lacks {fault} at {site} reading {read!r}"
                if which == "default":
                    assert any(g["first"] == first for g in hits), (label, fault, [g["first"] for g in hits])


def test_the_hook_places_a_flip_site_no_try_guards_and_a_fault_there_escapes():
    tool = _tool()
    src = ("def f(x):\n"
           "    y = x + 1\n"
           "    try:\n"
           "        z = y * 2\n"
           "    except Exception:\n"
           "        z = 0\n"
           "    return z\n")
    flip = [{"module": "fake", "function": "f", "text": "y = x + 1"}]
    sites = {s["key"]: s for s in tool.Scan(src, "fake", flip).sites}
    assert set(sites) == {"fake:f:body[0]", "fake:f:body[1].body[0]"}
    assert sites["fake:f:body[0]"]["try"] is None and sites["fake:f:body[0]"]["flip"]
    assert sites["fake:f:body[1].body[0]"]["try"] == "fake:f:body[1]"
    tree = tool.instrument(src, "fake", flip)
    seen, caught = [], []

    def stmt(i, raise_at=None):
        seen.append(tool.SITES[i]["key"])
        if tool.SITES[i]["key"] == raise_at:
            raise MemoryError("forced")

    ns = {"__fault_sweep_s__": stmt, "__fault_sweep_h__": lambda j: caught.append(tool.HANDLERS[j]["key"])}
    exec(compile(tree, "<fake>", "exec"), ns)
    assert ns["f"](1) == 4 and seen == ["fake:f:body[0]", "fake:f:body[1].body[0]"] and caught == []
    ns["__fault_sweep_s__"] = lambda i: stmt(i, "fake:f:body[1].body[0]")
    assert ns["f"](1) == 0 and caught == ["fake:f:body[1].handlers[0]"]     # the guarded fault: its handler took it
    ns["__fault_sweep_s__"] = lambda i: stmt(i, "fake:f:body[0]")
    with pytest.raises(MemoryError):                                         # the unguarded flip site: nothing does
        ns["f"](1)


# THE RULE's measurement handlers (plan nine, checker-97 at line 19): the only two that meet the bar. Each: the function,
# the claim field that states the property its named exception reports, the input field, and the measuring statement.
MEASUREMENT = {
    "verifiers.calendar_time:verify_iso8601_valid:body[4].handlers[0]":
        ("verify_iso8601_valid", "claimed_iso8601_valid", "iso8601_string", "dt = datetime.fromisoformat(normalized)"),
    "verifiers.networking:verify_ip_format:body[4].handlers[0]":
        ("verify_ip_format", "claimed_format_valid", "address", "parsed = ipaddress.ip_address(str(addr))"),
}


def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def test_the_measurement_handlers_meet_the_bar():
    """A claim field states the property the exception reports; the branch only records the measured value (nothing but
    assignments: no return, pass, continue, na(), refusal or call); the verdict compares that value with the claim; the
    table names the measuring statement by key and text in the handler's own try, and the try's other statements."""
    tool = _tool()
    rows = {m["handler"]: m for m in _json(TABLE)["measurement"]}
    assert set(rows) == set(MEASUREMENT), "plan nine admits these two measurement handlers and no other"
    for key, (function, claim_field, input_field, text) in MEASUREMENT.items():
        m = rows[key]
        module = key.split(":")[0]
        sc = tool.scan_file(str(ROOT / "src" / "concordance" / (module.replace(".", "/") + ".py")))
        h = next(x for x in sc.handlers if x["key"] == key)
        assert not h["broad"] and h["clause"] == m["clause"], key
        assert all(isinstance(st, ast.Assign) and all(isinstance(t, ast.Name) for t in st.targets)
                   for st in h["node"].body), f"{key}: the branch does more than record the measured value"
        rec = tool.site_record(module, function, text)
        assert (rec["key"], rec["try"]) == (m["measuring_statement"]["key"], h["try"]), key
        assert m["measuring_statement"]["text"] == text
        others = sorted(x["key"] for x in sc.sites if x["try"] == h["try"] and x["key"] != rec["key"])
        assert others == sorted(m["other_statements_of_its_try"]), key
        fn = next(n for n in ast.walk(sc.tree) if isinstance(n, ast.FunctionDef) and n.name == function)
        bound = {n.value.args[0].value: n.targets[0].id for n in ast.walk(fn)
                 if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute)
                 and n.value.func.attr == "get" and _names(n.value.func) == {"spec"} and n.value.args
                 and isinstance(n.value.args[0], ast.Constant) and isinstance(n.targets[0], ast.Name)}
        assert (m["claim_field"], m["input_field"]) == (claim_field, input_field) and {claim_field, input_field} <= set(bound)
        measured = {t.id for st in h["node"].body for t in st.targets}
        assert m["measured_value"] in measured
        assert any(bound[claim_field] in _names(c) and m["measured_value"] in _names(c)
                   for c in ast.walk(fn) if isinstance(c, ast.Compare)), f"{key}: no verdict compares value and claim"


def test_the_measurement_handlers_read_their_four_inputs_with_no_fault():
    from concordance import derivation as D
    for m in _json(TABLE)["measurement"]:
        ins = m["inputs"]
        assert sorted((i["raises"], i["claimed"]) for i in ins) == [(False, False), (False, True), (True, False), (True, True)]
        assert len({i["input"] for i in ins if i["raises"]}) == len({i["input"] for i in ins if not i["raises"]}) == 1
        module, function = m["handler"].split(":")[:2]
        check = getattr(importlib.import_module("concordance." + module), function)
        for i in ins:
            spec = {m["input_field"]: i["input"], m["claim_field"]: i["claimed"]}
            want = "CONFIRMED" if i["claimed"] == (not i["raises"]) else "MISMATCH"
            r = check(spec)
            assert (r.status, i["reads"]) == (want, want), (m["check"], i, r)
            assert r.data[m["measured_data"]] is (not i["raises"]), (m["check"], i)    # False only through the handler
            out = D.verify_derivation([{"id": "m", "domain": m["domain"], "spec": {m["packet_key"]: spec}}])
            ref = out["trail"][0]["refutations"]
            got = ref["survived"] if want == "CONFIRMED" else [c["check"] for c in ref["counterexamples"]]
            assert got == [m["check"]] and ref["attempted"] == [m["check"]], (i, ref)
            assert out["verdict"] == ("HOLDS" if want == "CONFIRMED" else "BROKEN"), (i, out["verdict"])


def test_the_sweep_spares_a_measurement_handlers_exceptions_at_its_measuring_statement_only():
    tool = _tool()
    src = ("def f(spec):\n"
           "    claimed = spec.get('claimed_ok')\n"
           "    try:\n"
           "        s = str(spec.get('text'))\n"
           "        n = int(s)\n"
           "        actual = True\n"
           "    except (ValueError, TypeError):\n"
           "        actual = False\n"
           "    return actual == bool(claimed)\n")
    tool.instrument(src, "fake", ())
    tool.MEASURING["fake:f:body[1].body[1]"] = ["fake:f:body[1].handlers[0]"]
    by = {tool.SITES[i]["key"]: tool.faults_for(i) for i in range(len(tool.SITES))}
    names = lambda cs: sorted(c.__name__ for c in cs)                                       # noqa: E731
    assert names(by["fake:f:body[1].body[1]"][0]) == ["MemoryError", "NotImplementedError", "RecursionError",
                                                      "ZeroDivisionError"]
    assert names(by["fake:f:body[1].body[1]"][2]) == ["TypeError", "ValueError"]
    for other in ("fake:f:body[1].body[0]", "fake:f:body[1].body[2]"):
        assert names(by[other][0]) == sorted(FIXED) and by[other][2] == []


# ── the default set, swept here ──────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def default_sweep():
    tool = _tool()
    rep = tool.run("default")
    return tool, rep, tool.compare(rep, _json(KNOWN), _json(REACH), _json(TABLE))


def test_the_default_sweep_is_sound(default_sweep):
    tool, rep, _ = default_sweep
    assert tool.soundness(rep) == []                 # no void or unsteady case, no write into data/
    assert rep["set"] == "default" and rep["cases"] == 63
    assert rep["unbuildable"] == [] and rep["unresolved"] == []


def test_the_default_sweep_makes_exactly_the_known_findings(default_sweep):
    _, _, problems = default_sweep
    assert [p for p in problems if p.startswith("finding:")] == []


def test_the_default_sweep_holds_its_reach_and_fires_at_every_flip_site(default_sweep):
    _, rep, problems = default_sweep
    assert [p for p in problems if p.startswith(("reach:", "flip:"))] == []
    assert rep["flip_sites"] and all(rep["flip_sites"].values())


def test_the_table_marks_what_the_default_sweep_reaches(default_sweep):
    _, _, problems = default_sweep
    assert [p for p in problems if p.startswith("table:")] == []


# ── the full set: CI's slow job, and by hand before each verdict ─────────────────────────────────────────────
@pytest.mark.slow
def test_the_full_sweep_makes_exactly_the_known_findings_and_holds_its_reach():
    tool = _tool()
    rep = tool.run("full")
    assert tool.soundness(rep) == []
    assert tool.compare(rep, _json(KNOWN), _json(REACH), _json(TABLE)) == []
