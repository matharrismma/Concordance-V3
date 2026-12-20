"""THE WHOLE REQUEST (mcp/server.py). A call is answered only when every part of it is one the tool handles.

Before this an argument the tool does not take was dropped with nothing said, a verify call carrying two forms
was answered on one of them, a value of the wrong JSON type was read as absent, and a call with nothing a tool
could use read SYSTEM_ERROR. The law is the tool's own schema in tool_registry, and this file reads the same
registry apart from the server to say what each call must come back with:

  * every argument sent is one the schema declares, of the JSON type it declares;
  * every argument the schema requires is sent;
  * verify is sent exactly one form: claim, or steps, or mode with params, or document;
  * a null is an argument not sent;
  * a call that breaks the law is not answered: nothing is computed, nothing is sealed, and the reply names
    each part, with the tools that take it where another tool does.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

from concordance_core import compose, derivation, http_api, schema, tool_registry as REG
from concordance_core.config import EngineConfig
from concordance_core.mcp import server

C = EngineConfig()
H = "0" * 64
STEP = {"id": "s1", "domain": "mathematics",
        "spec": {"mode": "numeric", "params": {"numeric_expr": "12000000*0.02", "claimed_value": 240000}}}
EQ = {"expr_a": "(a+b)**2", "expr_b": "a**2+2*a*b+b**2", "variables": {}}
DRAFTS = [{"writer": "a", "claims": [{"id": "pay", "value": 100.0}]},
          {"writer": "b", "claims": [{"id": "pay", "value": 120.0}]}]
DOC = {"title": "t", "steps": [STEP]}
TRUE_CLAIM, FALSE_CLAIM = "15% of 62400 is 9360", "15% of 62400 is 9361"

# one valid call for every tool, and for each of verify's four forms
BASE = {
    "verify/claim": ("verify", {"claim": TRUE_CLAIM, "seal": False}),
    "verify/mode": ("verify", {"mode": "equality", "params": EQ, "seal": False}),
    "verify/steps": ("verify", {"steps": [STEP], "seal": False}),
    "verify/document": ("verify", {"document": DOC, "seal": False}),
    "audit": ("audit", {"text": "2 + 2 = 4", "seal": False}),
    "discern": ("discern", {"text": "The tank holds 2 + 2 = 4 litres."}),
    "find_verifier": ("find_verifier", {"query": "compound interest"}),
    "seal_fetch": ("seal_fetch", {"hash": H}),
    "scribe": ("scribe", {"drafts": DRAFTS}),
    "capabilities": ("capabilities", {}),
    "ledger_verify": ("ledger_verify", {}),
}
# a value for every argument any tool declares, and for six names no tool declares
VALUES = {"steps": [STEP], "mode": "equality", "params": EQ, "claim": "9 percent of 200 is 18", "document": DOC,
          "seal": False, "text": "2 + 2 = 4", "query": "compound interest", "hash": H, "drafts": DRAFTS,
          "packets": {"pay": [STEP]}, "claim_ids": ["pay"],
          "tolerance": 0.5, "units": "USD", "note": "also check that the units agree", "domain": "finance",
          "id": "a1", "content_hash": H}
DECLARED = {t.name: sorted(t.schema.get("properties") or {}) for t in REG.REGISTRY}
UNDECLARED = [(label, key) for label, (tool, _args) in BASE.items() for key in VALUES if key not in DECLARED[tool]]
NULLS = [(label, key) for label, (tool, args) in BASE.items() for key in DECLARED[tool] if key not in args]


def _call(name, args):
    r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": args}}, C)
    assert "result" in r, r
    body = json.loads(r["result"]["content"][0]["text"])
    body.pop("judged_at", None)     # the instant a judging reply states (THE TIME IS STATED), not what it answered
    return body, r["result"]["isError"]


def _refused(body, is_error) -> bool:
    """The refusal and nothing else: an error, the argument code, no verdict and no seal."""
    return (is_error is True and body.get("error") == server._REFUSED and body.get("code") == "INVALID_SPEC"
            and "verdict" not in body and "seal" not in body and isinstance(body.get("detail"), list))


def _problems(body):
    return {p["argument"]: p for p in body["detail"]}


def test_the_generated_set_is_the_size_the_changelog_states():
    assert (len(BASE), len(VALUES), len(UNDECLARED), len(NULLS)) == (11, 18, 166, 17)
    assert set(DECLARED) == set(REG.NAMES) and len(DECLARED) == 8


# ── the law is the published schema ────────────────────────────────────────────────────────
def test_the_published_schemas_say_what_the_server_now_keeps():
    for tool in server.list_tools():
        assert tool["inputSchema"]["additionalProperties"] is False, tool["name"]


def test_every_declared_type_is_one_the_check_judges():
    """A type the check does not know would be an argument nobody judges. None may be declared."""
    for t in REG.REGISTRY:
        for key, prop in (t.schema.get("properties") or {}).items():
            assert prop.get("type") in server._JSON_TYPE, (t.name, key)
    assert set(server._VERIFY_FORMS) | {"params", "seal"} == set(DECLARED["verify"])


def test_the_refusal_is_an_argument_error_by_its_own_code():
    assert server.classify_error(server._REFUSED) == "INVALID_SPEC"


# ── a valid call is answered as it was ───────────────────────────────────────────────────────
@pytest.mark.parametrize("label", sorted(BASE))
def test_a_valid_call_is_answered(label):
    tool, args = BASE[label]
    body, is_error = _call(tool, args)
    assert not _refused(body, is_error) and body.get("code") != "INVALID_SPEC"
    assert server.check_arguments(tool, args) is None


def test_the_valid_verify_calls_reach_their_verdicts():
    assert [_call(*BASE[f"verify/{f}"])[0]["verdict"] for f in ("claim", "mode", "steps", "document")] == ["HOLDS"] * 4
    assert _call("verify", {"claim": FALSE_CLAIM, "seal": False})[0]["verdict"] == "BROKEN"


# ── an argument the tool does not take ───────────────────────────────────────────────────────
@pytest.mark.parametrize("label,key", UNDECLARED)
def test_an_argument_the_tool_does_not_take_is_refused_and_named(label, key):
    tool, args = BASE[label]
    body, is_error = _call(tool, {**args, key: VALUES[key]})
    assert _refused(body, is_error), body
    assert body["field"] == key and body["available"] == DECLARED[tool]
    takers = [t.name for t in REG.REGISTRY if t.name != tool and key in (t.schema.get("properties") or {})]
    want = {"argument": key, "problem": f"not an argument of {tool}"}
    if takers:
        want["taken_by"] = takers
    assert body["detail"] == [want]


@pytest.mark.parametrize("tool,key,takers", [
    ("verify", "text", ["discern", "audit"]),
    ("audit", "claim", ["verify"]),
    ("discern", "query", ["find_verifier"]),
    ("ledger_verify", "hash", ["seal_fetch"]),
    ("seal_fetch", "seal", ["verify", "audit"]),
    ("verify", "drafts", ["scribe"]),
])
def test_the_reply_names_the_tool_that_takes_the_argument(tool, key, takers):
    body, is_error = _call(tool, {key: VALUES[key]})
    assert _refused(body, is_error)
    assert _problems(body)[key]["taken_by"] == takers


def test_an_argument_no_tool_takes_is_named_with_no_tool():
    body, is_error = _call("find_verifier", {"query": "compound interest", "domain": "finance"})
    assert _refused(body, is_error) and "taken_by" not in _problems(body)["domain"]


def test_every_part_is_named_not_only_the_first():
    body, is_error = _call("audit", {"text": "2 + 2 = 4", "claim": TRUE_CLAIM, "tolerance": 0.5, "seal": "no"})
    assert _refused(body, is_error)
    assert set(_problems(body)) == {"claim", "tolerance", "seal"} and body["field"] == "claim"


# ── verify: one form to a call ───────────────────────────────────────────────────────────────
FORMS = {"claim": {"claim": FALSE_CLAIM}, "steps": {"steps": [STEP]},
         "mode": {"mode": "equality", "params": EQ}, "document": {"document": DOC}}
PAIRS = [(a, b) for i, a in enumerate(FORMS) for b in list(FORMS)[i + 1:]]


@pytest.mark.parametrize("a,b", PAIRS)
def test_two_forms_in_one_call_are_both_left_unanswered(a, b):
    body, is_error = _call("verify", {**FORMS[a], **FORMS[b], "seal": False})
    assert _refused(body, is_error), body
    named = _problems(body)
    assert set(named) == {a, b}
    assert named[a]["problem"] == f"one form to a call; this one was sent with {b}"
    assert named[b]["problem"] == f"one form to a call; this one was sent with {a}"


def test_a_false_claim_beside_a_true_step_gets_no_verdict():
    body, is_error = _call("verify", {"claim": FALSE_CLAIM, "steps": [STEP], "seal": False})
    assert _refused(body, is_error) and "HOLDS" not in json.dumps(body)


def test_three_forms_are_three_names():
    body, _ = _call("verify", {**FORMS["claim"], **FORMS["steps"], **FORMS["document"], "seal": False})
    assert _problems(body)["claim"]["problem"] == "one form to a call; this one was sent with steps, document"
    assert set(_problems(body)) == {"claim", "steps", "document"}


def test_params_are_read_only_with_mode():
    body, is_error = _call("verify", {"claim": TRUE_CLAIM, "params": EQ, "seal": False})
    assert _refused(body, is_error) and body["detail"] == [{"argument": "params", "problem": "read only with mode"}]
    body, is_error = _call("verify", {"params": EQ, "seal": False})
    assert _refused(body, is_error) and set(_problems(body)) == {"params", "claim, steps, mode or document"}


@pytest.mark.parametrize("args", [{}, {"seal": False}, {"claim": None, "steps": None}, {"params": {}},
                                  {"claim": None, "seal": False}])
def test_a_verify_call_that_sends_no_form_says_so_and_blames_no_verifier(args):
    body, is_error = _call("verify", args)
    assert _refused(body, is_error), body
    assert body["detail"] == [{"argument": "claim, steps, mode or document",
                               "problem": "one of them is required and none was sent"}]
    assert "SYSTEM_ERROR" not in json.dumps(body)


@pytest.mark.parametrize("args", [{"claim": ""}, {"claim": "   "}, {"steps": []}, {"document": {}},
                                  {"claim": "", "steps": []}])
def test_a_form_sent_empty_and_alone_is_answered_by_verify_itself(args):
    """As a required argument sent empty is for the other tools. tools/mc_fuzz.py sends blank claims and
    needs a verdict back; none of these may read as a claim that held."""
    body, is_error = _call("verify", {**args, "seal": False})
    assert not _refused(body, is_error) and not is_error
    assert body["verdict"] in ("INCOMPLETE", "SYSTEM_ERROR") and not body.get("seal")


def test_an_empty_form_sent_alone_reaches_its_own_answer_as_it_did():
    assert _call("verify", {"steps": [], "seal": False})[0]["detail"] == "no steps provided"
    assert _call("verify", {"document": {}, "seal": False})[0]["means"] == "a document needs at least one step"


@pytest.mark.parametrize("form,empty", [("steps", {"claim": ""}), ("steps", {"claim": "  "}), ("claim", {"steps": []}),
                                        ("claim", {"document": {}}), ("claim", {"params": {}}),
                                        ("mode", {"claim": ""}), ("document", {"steps": []})])
def test_a_form_with_nothing_in_it_is_not_a_second_form(form, empty):
    alone = _call("verify", {**FORMS[form], "seal": False})
    with_empty = _call("verify", {**FORMS[form], **empty, "seal": False})
    assert with_empty == alone and "verdict" in alone[0]


# ── the JSON type the schema declares ────────────────────────────────────────────────────────
@pytest.mark.parametrize("tool,args,key,problem", [
    ("verify", {"claim": TRUE_CLAIM, "seal": "false"}, "seal", "must be true or false"),
    ("verify", {"claim": TRUE_CLAIM, "seal": "true"}, "seal", "must be true or false"),
    ("verify", {"claim": TRUE_CLAIM, "seal": 0}, "seal", "must be true or false"),
    ("verify", {"claim": TRUE_CLAIM, "seal": 1}, "seal", "must be true or false"),
    ("verify", {"steps": json.dumps([STEP]), "seal": False}, "steps", "must be an array"),
    ("verify", {"steps": STEP, "seal": False}, "steps", "must be an array"),
    ("verify", {"claim": [TRUE_CLAIM], "seal": False}, "claim", "must be a string"),
    ("verify", {"claim": 9360, "seal": False}, "claim", "must be a string"),
    ("verify", {"claim": True, "seal": False}, "claim", "must be a string"),
    ("verify", {"document": json.dumps(DOC), "seal": False}, "document", "must be an object"),
    ("verify", {"mode": "equality", "params": [EQ], "seal": False}, "params", "must be an object"),
    ("verify", {"mode": 3, "params": EQ, "seal": False}, "mode", "must be a string"),
    ("audit", {"text": ["2 + 2 = 4"], "seal": False}, "text", "must be a string"),
    ("audit", {"text": "2 + 2 = 4", "seal": "0"}, "seal", "must be true or false"),
    ("discern", {"text": 5}, "text", "must be a string"),
    ("find_verifier", {"query": ["compound interest"]}, "query", "must be a string"),
    ("seal_fetch", {"hash": 5}, "hash", "must be a string"),
    ("scribe", {"drafts": "a"}, "drafts", "must be an array"),
    ("scribe", {"drafts": DRAFTS, "packets": []}, "packets", "must be an object"),
    ("scribe", {"drafts": DRAFTS, "claim_ids": "pay"}, "claim_ids", "must be an array"),
])
def test_a_value_of_the_wrong_json_type_is_refused_and_named(tool, args, key, problem):
    body, is_error = _call(tool, args)
    assert _refused(body, is_error), body
    assert body["detail"] == [{"argument": key, "problem": problem}]


def test_a_mode_outside_the_list_is_refused_with_the_list():
    body, is_error = _call("verify", {"mode": "sum", "params": {"a": 1}, "seal": False})
    modes = REG.BY_NAME["verify"].schema["properties"]["mode"]["enum"]
    assert _refused(body, is_error)
    assert body["detail"] == [{"argument": "mode", "problem": "must be one of: " + ", ".join(modes)}]
    for mode in modes:
        assert server.check_arguments("verify", {"mode": mode, "params": {"a": 1}}) is None


# ── a required argument, a null, and arguments that are not an object ───────────────────────────
@pytest.mark.parametrize("tool,args,key", [
    ("seal_fetch", {}, "hash"), ("find_verifier", {}, "query"), ("discern", {}, "text"), ("audit", {}, "text"),
    ("audit", {"text": None}, "text"), ("audit", {"seal": False}, "text"), ("scribe", {}, "drafts"),
    ("scribe", {"packets": {"pay": [STEP]}}, "drafts"),
])
def test_a_required_argument_that_was_not_sent_is_named(tool, args, key):
    body, is_error = _call(tool, args)
    assert _refused(body, is_error), body
    assert body["detail"] == [{"argument": key, "problem": "required and not sent"}]


@pytest.mark.parametrize("tool,args", [("discern", {"text": ""}), ("find_verifier", {"query": ""}),
                                       ("audit", {"text": "", "seal": False})])
def test_a_required_argument_sent_empty_is_answered_by_the_tool_itself(tool, args):
    body, is_error = _call(tool, args)
    assert not _refused(body, is_error) and not is_error


@pytest.mark.parametrize("label,key", NULLS)
def test_a_null_is_an_argument_not_sent(label, key):
    tool, args = BASE[label]
    assert _call(tool, {**args, key: None}) == _call(tool, args)


def test_a_null_under_a_name_the_tool_does_not_take_is_not_sent_either():
    assert _call("capabilities", {"query": None}) == _call("capabilities", {})


@pytest.mark.parametrize("label", sorted(BASE))
def test_a_null_is_judged_exactly_as_the_argument_left_out(label):
    tool, args = BASE[label]
    for key in DECLARED[tool]:
        without = {k: v for k, v in args.items() if k != key}
        assert server.check_arguments(tool, {**without, key: None}) == server.check_arguments(tool, without)


@pytest.mark.parametrize("arguments", ["2 + 2 = 4", [1], 7, True])
def test_arguments_that_are_not_an_object_are_refused_not_crashed(arguments):
    for tool in ("verify", "capabilities", "scribe"):
        body, is_error = _call(tool, arguments)
        assert _refused(body, is_error), body
        assert body["detail"][0] == {"argument": "arguments", "problem": "must be an object of named arguments"}
        assert "INTERNAL_FAILURE" not in json.dumps(body)


# ── nothing is computed and nothing is sealed ────────────────────────────────────────────────
REFUSALS = [
    ("verify", {"claim": TRUE_CLAIM, "tolerance": 0.5}),
    ("verify", {"claim": TRUE_CLAIM, "seal": "false"}),
    ("verify", {"claim": FALSE_CLAIM, "steps": [STEP]}),
    ("verify", {"text": TRUE_CLAIM}),
    ("verify", {}),
    ("audit", {"text": "2 + 2 = 4", "note": "and the units"}),
    ("audit", {"claim": TRUE_CLAIM}),
    ("discern", {"claim": TRUE_CLAIM}),
    ("find_verifier", {"text": "compound interest"}),
    ("seal_fetch", {"content_hash": H}),
    ("scribe", {"steps": [STEP]}),
    ("capabilities", {"query": "what is checked"}),
    ("ledger_verify", {"hash": H}),
]


class Engaged(BaseException):
    """Raised by an armed component. A BaseException, so no `except Exception` on the way can hide it."""


def _arm(monkeypatch):
    def armed(*_a, **_k):
        raise Engaged()
    from concordance_core import audit, capabilities, cas, compose, discern, domain_resolver, ledger, scribe
    monkeypatch.setattr(server, "verify_derivation", armed)
    for module, name in ((audit, "audit"), (discern, "discern"), (domain_resolver, "resolve_domain"),
                         (cas, "fetch"), (scribe, "score_pass"), (capabilities, "statement"),
                         (ledger, "verify_chain"), (compose, "seal_document")):
        monkeypatch.setattr(module, name, armed)


@pytest.mark.parametrize("tool,args", REFUSALS)
def test_a_refused_call_engages_nothing(monkeypatch, tool, args):
    _arm(monkeypatch)
    body, is_error = _call(tool, args)
    assert _refused(body, is_error)


@pytest.mark.parametrize("label", sorted(BASE))
def test_the_sentinels_bite(monkeypatch, label):
    """Every valid call reaches an armed component, so the test above cannot pass by arming the wrong thing."""
    _arm(monkeypatch)
    with pytest.raises(Engaged):
        _call(*BASE[label])


def test_a_refused_call_writes_no_seal_and_a_valid_one_does(monkeypatch, tmp_path):
    monkeypatch.setenv("CONCORDANCE_CAS_DIR", str(tmp_path / "cas"))
    monkeypatch.setenv("CONCORDANCE_LEDGER_DIR", str(tmp_path / "ledger"))
    for tool, args in REFUSALS:                       # none says seal:false; sealing is the default
        assert _refused(*_call(tool, args))
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
    body, is_error = _call("verify", {"claim": TRUE_CLAIM})
    assert not is_error and isinstance(body["seal"], dict)
    assert [p for p in tmp_path.rglob("*") if p.is_file()] != []


# ── every way in keeps the rule ──────────────────────────────────────────────────────────────
def test_the_dispatcher_itself_refuses():
    out = server._call_tool("verify", {"claim": TRUE_CLAIM, "tolerance": 0.5, "seal": False}, C)
    assert out["error"] == server._REFUSED and out["field"] == "tolerance" and "verdict" not in out
    assert server._is_business_error(out)


def test_the_http_route_refuses_with_a_400_and_the_same_names():
    status, _h, raw = http_api.route("POST", "/verify", {"seal": ["0"]}, {"claim": TRUE_CLAIM, "tolerance": 0.5}, {}, b"")
    body = json.loads(raw)
    assert status == 400 and body["code"] == "INVALID_SPEC" and body["error"] == server._REFUSED
    assert body["detail"] == [{"argument": "tolerance", "problem": "not an argument of verify"}]
    assert body["remedy"] == server.ERROR_CODES["INVALID_SPEC"] and "verdict" not in body
    status, _h, raw = http_api.route("POST", "/verify", {"seal": ["0"]}, {"claim": TRUE_CLAIM}, {}, b"")
    assert status == 200 and json.loads(raw)["verdict"] == "HOLDS" and json.loads(raw)["seal"] is None


def test_the_http_route_judges_seal_as_it_was_sent(monkeypatch, tmp_path):
    monkeypatch.setenv("CONCORDANCE_CAS_DIR", str(tmp_path / "cas"))
    monkeypatch.setenv("CONCORDANCE_LEDGER_DIR", str(tmp_path / "ledger"))
    for query in ({}, {"seal": ["0"]}):
        status, _h, raw = http_api.route("POST", "/verify", query, {"claim": TRUE_CLAIM, "seal": "false"}, {}, b"")
        assert status == 400 and json.loads(raw)["detail"] == [{"argument": "seal", "problem": "must be true or false"}]
    status, _h, raw = http_api.route("POST", "/scribe", {}, {"drafts": DRAFTS, "seal": False}, {}, b"")
    assert status == 400 and json.loads(raw)["field"] == "seal"
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_an_unknown_tool_is_answered_with_the_tools_there_are():
    r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": "check", "arguments": {"claim": TRUE_CLAIM}}}, C)
    assert r["error"]["code"] == -32602 and r["error"]["message"] == "unknown tool: check"
    assert r["error"]["data"] == {"tools": REG.NAMES}
    assert server.check_arguments("check", {"claim": TRUE_CLAIM}) is None      # not this check's to judge


# ══ ONE LEVEL DOWN: the keys of a document, a step and a packet ═════════════════════════════════════════
# Inside steps the published schema sets no rule, so nothing is refused: the verdict stands on what was read
# and the reply names what was not (`not_used`), beside the record and never inside it. A document and a step
# are read by a closed set of keys. A packet field is named only on two grounds together: no check of the
# domain names it, and the step's own check, run again without it, gives the same result.
_FIXTURES = str(Path(__file__).resolve().parent / "fixtures")
if _FIXTURES not in sys.path:
    sys.path.insert(0, _FIXTURES)
from derivation_tier import COMPOSE_DOC  # noqa: E402   par -> debt (binds par) -> dscr (binds debt)

with open(Path(__file__).resolve().parent.parent / "data" / "domain_goldens.json", encoding="utf-8") as _fh:
    GOLD = json.load(_fh)
DOMAINS = sorted(GOLD)
MEANS = server._NOT_USED_MEANS


def _gold_step(domain, label="true", sid="a"):
    g = GOLD[domain]
    return {"id": sid, "domain": domain, "spec": {g["packet_key"]: copy.deepcopy(g[label])}}


def _verify(args):
    out = dict(server._call_tool("verify", args, C))
    out.pop("judged_at", None)      # the instant, as in _call
    return out


def test_the_goldens_are_the_size_the_changelog_states():
    assert len(DOMAINS) == 87
    assert sum(isinstance(GOLD[d].get(label), dict) for d in DOMAINS for label in ("true", "false")) == 174


@pytest.mark.slow
def test_no_known_good_packet_carries_a_field_outside_its_domains_net():
    """So a clean packet nominates nothing, and is never run a second time."""
    for domain in DOMAINS:
        for label in ("true", "false"):
            assert schema.stray_fields(_gold_step(domain, label)) == {}, (domain, label)


@pytest.fixture
def tracked_data(monkeypatch, tmp_path):
    """Other test modules repoint CONCORDANCE_DATA_DIR for the whole run (tests/test_domain_goldens.py says
    why), and two domains' checks, count_residual and gue, read the zeros table through it: without it they
    decline. Found 2026-12-03, when the whole gate ran this file after the others. The stores stay temporary."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(Path(__file__).resolve().parent.parent / "data"))
    monkeypatch.setenv("CONCORDANCE_CAS_DIR", str(tmp_path / "cas"))
    monkeypatch.setenv("CONCORDANCE_LEDGER_DIR", str(tmp_path / "ledger"))


@pytest.mark.slow
@pytest.mark.parametrize("domain", DOMAINS)
def test_a_key_nothing_reads_is_named_at_each_level_in_every_domain(domain, tracked_data):
    step = _gold_step(domain)
    step["spec"][GOLD[domain]["packet_key"]]["zz_not_a_field"] = 0.5
    step["spec"]["zz_beside"] = "x"
    step["zz_on_the_step"] = 1
    out = _verify({"steps": [step], "seal": False})
    assert out["verdict"] == "HOLDS", out.get("trail")        # the verdict stands on what was read
    assert out["not_used"] == [
        {"level": "step", "step": "a", "keys": ["zz_on_the_step"], "means": MEANS["step"]},
        {"level": "packet", "step": "a", "keys": ["zz_beside", "zz_not_a_field"], "means": MEANS["packet"]}]


@pytest.mark.parametrize("args", [
    {"steps": [STEP], "seal": False}, {"document": DOC, "seal": False}, {"document": COMPOSE_DOC, "seal": False},
    {"mode": "equality", "params": EQ, "seal": False}, {"claim": TRUE_CLAIM, "seal": False},
    {"steps": [_gold_step("finance"), _gold_step("physics", sid="b")], "seal": False},
])
def test_a_call_with_nothing_stray_names_nothing(args):
    out = _verify(copy.deepcopy(args))
    assert "not_used" not in out and out["verdict"] == "HOLDS"


RIDE_ALONG = ("note", "label", "id", "claim", "source", "ref", "title", "text", "summary", "description")


def test_labels_and_notes_ride_along_at_every_level_and_are_not_named():
    assert schema.ANNOTATIONS == RIDE_ALONG                   # written out here, so a name dropped there is seen
    step = _gold_step("finance")
    notes = {k: "a note" for k in RIDE_ALONG}
    step["spec"][GOLD["finance"]["packet_key"]].update(notes, rate_as_written="5 percent")
    step["spec"].update({k: v for k, v in notes.items() if k != "id"})
    step.update({k: v for k, v in notes.items() if k not in ("id",)})
    assert "not_used" not in _verify({"steps": [step], "seal": False})
    doc = dict(DOC, **{k: v for k, v in notes.items() if k not in schema.DOCUMENT_KEYS})
    assert "not_used" not in _verify({"document": doc, "seal": False})


# ── the second ground: the result is the same without it ─────────────────────────────────────────
def test_a_field_outside_the_net_that_changes_the_result_is_not_named():
    """Measured 2026-12-03: `tolerance` is in no string of public_finance's own module, yet its check reads it
    (the result differs with it). The net alone would have named a field that mattered; the second ground
    does not. In a domain whose check never reads it, the same key is named."""
    step = _gold_step("public_finance")
    step["spec"]["PUBFIN_VERIFY"]["tolerance"] = 0.5
    assert schema.stray_fields(step) == {"PUBFIN_VERIFY": ["tolerance"]}             # the first ground holds
    lean = _gold_step("public_finance")
    assert derivation.verify_step("public_finance", step["spec"]) != derivation.verify_step("public_finance", lean["spec"])
    assert "not_used" not in _verify({"steps": [step], "seal": False})
    other = _gold_step("acoustics")
    other["spec"]["ACOUS_VERIFY"]["tolerance"] = 0.5
    assert _verify({"steps": [other], "seal": False})["not_used"] == [
        {"level": "packet", "step": "a", "keys": ["tolerance"], "means": MEANS["packet"]}]


def test_the_step_is_run_again_without_the_field_and_named_only_when_nothing_changed(monkeypatch):
    real, seen = derivation.verify_step, []

    def reads_it(domain, spec):
        seen.append(spec)
        out = dict(real(domain, spec))
        if "zz_not_a_field" in spec.get("ACOUS_VERIFY", {}):
            out["detail"] = out.get("detail", "") + " (and it read zz_not_a_field)"
        return out

    step = _gold_step("acoustics")
    step["spec"]["ACOUS_VERIFY"]["zz_not_a_field"] = 0.5
    monkeypatch.setattr(derivation, "verify_step", reads_it)
    assert "not_used" not in _verify({"steps": [step], "seal": False})
    assert [("zz_not_a_field" in s["ACOUS_VERIFY"]) for s in seen[-2:]] == [False, True]   # without it, then with it
    monkeypatch.setattr(derivation, "verify_step", real)
    assert _verify({"steps": [step], "seal": False})["not_used"][0]["keys"] == ["zz_not_a_field"]


def test_a_key_beside_the_packet_is_taken_out_for_the_second_run_too(monkeypatch):
    real = derivation.verify_step

    def reads_it(domain, spec):
        out = dict(real(domain, spec))
        if "zz_beside" in spec:
            out["detail"] = out.get("detail", "") + " (and it read zz_beside)"
        return out

    step = _gold_step("acoustics")
    step["spec"]["zz_beside"] = 1
    monkeypatch.setattr(derivation, "verify_step", reads_it)
    assert "not_used" not in _verify({"steps": [step], "seal": False})


def test_a_clean_step_is_never_run_a_second_time(monkeypatch):
    out_before = _verify({"steps": [_gold_step("acoustics")], "seal": False})
    real = derivation.verify_step
    calls = []
    monkeypatch.setattr(derivation, "verify_step", lambda d, s: calls.append(d) or real(d, s))
    assert _verify({"steps": [_gold_step("acoustics")], "seal": False}) == out_before
    ran_for_the_verdict = len(calls)
    step = _gold_step("acoustics")
    step["spec"]["zz_beside"] = 1
    _verify({"steps": [step], "seal": False})
    assert len(calls) - ran_for_the_verdict == ran_for_the_verdict + 2          # the verdict's run, and two more


def test_a_math_form_inside_a_step_is_judged_beside_its_mode_and_params_only():
    step = {"id": "m", "domain": "mathematics",
            "spec": {"mode": "numeric", "params": {"numeric_expr": "2+2", "claimed_value": 4, "zz_inside": 1},
                     "tolerance": 0.5}}
    out = _verify({"steps": [step], "seal": False})
    assert out["verdict"] == "HOLDS"
    assert out["not_used"] == [{"level": "packet", "step": "m", "keys": ["tolerance"], "means": MEANS["packet"]}]


# ── a step that binds, the limit on steps run again, and a refusal of the steps' shape ─────────────────
def test_a_step_that_binds_is_not_run_again_and_its_fields_are_not_named():
    doc = copy.deepcopy(COMPOSE_DOC)
    for step in doc["steps"]:
        step["spec"][next(iter(step["spec"]))]["zz_not_a_field"] = 0.5          # inside each step's own packet
        step["zz_on_the_step"] = 1
        assert schema.stray_fields(step) != {}
    bound = [s["id"] for s in doc["steps"] if s.get("bind")]
    out = _verify({"document": doc, "seal": False})
    assert bound == ["debt", "dscr"] and out["verdict"] == "HOLDS"
    assert [(e["level"], e["step"]) for e in out["not_used"]] == [
        ("step", "par"), ("packet", "par"), ("step", "debt"), ("step", "dscr")]


def test_one_call_runs_again_only_so_many_steps_and_says_which_it_did_not(monkeypatch):
    monkeypatch.setattr(server, "_NOT_USED_STEPS", 2)
    steps = []
    for sid in ("a", "b", "c", "d"):
        step = _gold_step("acoustics", sid=sid)
        step["spec"]["ACOUS_VERIFY"]["zz_not_a_field"] = 0.5
        steps.append(step)
    out = _verify({"steps": steps, "seal": False})
    assert [e.get("step") for e in out["not_used"]] == ["a", "b", None]
    assert out["not_used"][-1] == {"level": "packet", "untested_steps": ["c", "d"], "means": MEANS["untested"]}


def test_the_limit_is_sixteen_steps():
    assert server._NOT_USED_STEPS == 16


# ── a second run that gives out settles nothing ────────────────────────────────────────────────
DARK = {"status": "ERROR", "detail": "verification timed out (> 8.0s)"}


def test_two_runs_that_both_give_out_name_nothing(monkeypatch):
    """Found 2026-12-03 in the whole gate. A check that runs out of time answers with the same error each
    time, so 'the same result without the field' held with no check having run."""
    step = _gold_step("acoustics")
    step["spec"]["ACOUS_VERIFY"]["zz_not_a_field"] = 0.5
    monkeypatch.setattr(derivation, "verify_step", lambda domain, spec: dict(DARK))
    out = _verify({"steps": [step], "seal": False})
    assert out["verdict"] == "SYSTEM_ERROR"
    assert out["not_used"] == [{"level": "packet", "unsettled_steps": ["a"], "means": MEANS["unsettled"]}]


@pytest.mark.parametrize("dark_with_the_field", [False, True])
def test_one_run_giving_out_is_enough_to_say_nothing(monkeypatch, dark_with_the_field):
    real = derivation.verify_step

    def one_side_dark(domain, spec):
        if ("zz_not_a_field" in spec.get("ACOUS_VERIFY", {})) is dark_with_the_field:
            return dict(DARK)
        return real(domain, spec)

    step = _gold_step("acoustics")
    step["spec"]["ACOUS_VERIFY"]["zz_not_a_field"] = 0.5
    monkeypatch.setattr(derivation, "verify_step", one_side_dark)
    out = _verify({"steps": [step], "seal": False})
    assert out["verdict"] == ("SYSTEM_ERROR" if dark_with_the_field else "HOLDS")
    assert out["not_used"] == [{"level": "packet", "unsettled_steps": ["a"], "means": MEANS["unsettled"]}]


def test_a_check_that_declines_the_same_way_both_times_has_reached_its_answer(monkeypatch, tmp_path):
    """A decline is the check's own answer, the same on every run; an error is not an answer."""
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))            # no zeros table here: the check declines
    step = _gold_step("count_residual")
    step["spec"]["NUM_VERIFY"]["zz_not_a_field"] = 0.5
    out = _verify({"steps": [step], "seal": False})
    assert out["verdict"] == "INCOMPLETE", out.get("trail")
    assert out["not_used"] == [{"level": "packet", "step": "a", "keys": ["zz_not_a_field"], "means": MEANS["packet"]}]


def test_steps_refused_for_their_shape_carry_their_own_names_and_no_others():
    step = dict(_gold_step("finance"), zz_on_the_step=1)
    step["spec"] = {"zz_wrong_key": {"principal": 1}}
    out = _verify({"steps": [step], "seal": False})
    assert out["verdict"] == "SCHEMA_ERROR" and "not_used" not in out and out["problems"]


def test_a_document_refused_for_a_parent_not_held_carries_no_names(monkeypatch, tmp_path):
    """The one refusal that comes back from the composer itself: nothing was verified, so nothing is named."""
    monkeypatch.setenv("CONCORDANCE_CAS_DIR", str(tmp_path / "cas"))
    doc = dict(copy.deepcopy(DOC), author="nobody", parents=[H])
    out = _verify({"document": doc, "seal": False})
    assert out["verdict"] == "SCHEMA_ERROR" and out["problems"][0]["field"] == "parents"
    assert "not_used" not in out
    assert _verify({"document": dict(doc, parents=[]), "seal": False})["not_used"][0]["keys"] == ["author"]


def test_a_step_sent_with_no_id_is_named_by_its_place():
    first, second = _gold_step("acoustics"), _gold_step("acoustics")
    del first["id"], second["id"]
    second["zz_on_the_step"] = 1
    second["spec"]["zz_beside"] = 1
    out = _verify({"steps": [first, second], "seal": False})
    assert [(e["level"], e["step"]) for e in out["not_used"]] == [("step", "s1"), ("packet", "s1")]


# ── a document, the record, and the other ways in ──────────────────────────────────────────────
def test_a_document_is_named_at_all_three_levels_in_order():
    doc = copy.deepcopy(DOC)
    doc["author"] = "nobody"
    doc["steps"][0]["weight"] = 3
    doc["steps"][0]["spec"]["zz_beside"] = 1
    out = _verify({"document": doc, "seal": False})
    assert out["verdict"] == "HOLDS"
    assert out["not_used"] == [
        {"level": "document", "keys": ["author"], "means": MEANS["document"]},
        {"level": "step", "step": "s1", "keys": ["weight"], "means": MEANS["step"]},
        {"level": "packet", "step": "s1", "keys": ["zz_beside"], "means": MEANS["packet"]}]


def test_the_names_ride_beside_the_record_and_never_inside_it(monkeypatch, tmp_path):
    monkeypatch.setenv("CONCORDANCE_CAS_DIR", str(tmp_path / "cas"))
    monkeypatch.setenv("CONCORDANCE_LEDGER_DIR", str(tmp_path / "ledger"))
    step = dict(_gold_step("acoustics"), zz_on_the_step=1)
    out = _verify({"steps": [step]})
    assert out["not_used"] and out["seal"]["content_hash"]
    record = server._call_tool("seal_fetch", {"hash": out["seal"]["content_hash"]}, C)
    assert "error" not in record and "not_used" not in json.dumps(record)
    clean = _verify({"steps": [_gold_step("acoustics")]})
    assert "not_used" not in clean and clean["seal"]["content_hash"] == out["seal"]["content_hash"]   # the same record
    doc = dict(copy.deepcopy(DOC), author="nobody")
    out = _verify({"document": doc})
    assert out["not_used"] and out["root"]
    assert "not_used" not in json.dumps(server._call_tool("seal_fetch", {"hash": out["root"]}, C))


def test_the_names_come_back_through_the_server_and_the_http_route():
    step = dict(_gold_step("acoustics"), zz_on_the_step=1)
    body, is_error = _call("verify", {"steps": [step], "seal": False})
    assert not is_error and body["not_used"][0]["keys"] == ["zz_on_the_step"]
    status, _h, raw = http_api.route("POST", "/verify", {"seal": ["0"]}, {"steps": [step]}, {}, b"")
    assert status == 200 and json.loads(raw)["not_used"][0]["keys"] == ["zz_on_the_step"]


# ── the two closed sets are the keys the code reads ──────────────────────────────────────────
class _Recording(dict):
    """A dict that notes every key it is asked for by name."""

    def __init__(self, data, seen):
        super().__init__(data)
        self._seen = seen

    def get(self, key, default=None):
        self._seen.add(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self._seen.add(key)
        return super().__getitem__(key)

    def __contains__(self, key):
        self._seen.add(key)
        return super().__contains__(key)


def test_a_step_and_a_document_are_read_by_exactly_the_keys_the_sets_declare():
    """If the derivation or the composer starts reading another key, or stops reading one, this fails: the
    sets the names are judged by cannot drift from the code."""
    step_keys, doc_keys = set(), set()
    doc = copy.deepcopy(COMPOSE_DOC)
    doc["steps"][0]["label"], doc["steps"][0]["claim"] = "the par amount", "par is grossed up"
    doc["text"] = "see {par}"
    steps = [_Recording(s, step_keys) for s in doc["steps"]]
    assert derivation.verify_derivation(steps)["verdict"] == "HOLDS"
    out = compose.seal_document(_Recording(dict(doc, steps=steps, parents=[]), doc_keys), C, seal=False)
    assert out["verdict"] == "HOLDS"
    assert step_keys == set(schema.STEP_KEYS)
    assert doc_keys == set(schema.DOCUMENT_KEYS)
