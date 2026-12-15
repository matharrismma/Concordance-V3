"""P2 (2026-10-23): a misnamed packet field returns SCHEMA_ERROR naming the field and its nearest known
name — never a silent NOT_APPLICABLE. find_verifier returns the generated schema."""
from concordance_core import schema
from concordance_core.config import EngineConfig
from concordance_core.mcp.server import _call_tool

C = EngineConfig()


def test_misnamed_field_is_a_schema_error_with_the_fix():
    r = _call_tool("verify", {"steps": [{"id": "m", "domain": "real_estate", "spec": {"RE_VERIFY": {
        "principal": 12_000_000, "annual_rate": 0.045, "years": 20, "claimed_monthly_payment": 75917.93}}}]}, C)
    assert r["verdict"] == "SCHEMA_ERROR"
    p = r["problems"][0]
    assert p["step"] == "m" and "principal" in p["unknown"]
    assert p["nearest"]["principal"] == ["loan_principal"]
    assert r.get("seal") is None


def test_the_well_formed_packet_holds():
    r = _call_tool("verify", {"steps": [{"id": "m", "domain": "real_estate", "spec": {"RE_VERIFY": {
        "loan_principal": 12_000_000, "annual_rate": 0.045, "loan_term_months": 240,
        "claimed_monthly_payment": 75917.93}}}], "seal": False}, C)
    assert r["verdict"] == "HOLDS"


def test_missing_artifact_key_is_named():
    r = _call_tool("verify", {"steps": [{"id": "x", "domain": "medicine", "spec": {
        "weight_kg": 70, "dose_mg_per_kg": 5, "claimed_dose_mg": 350}}]}, C)
    assert r["verdict"] == "SCHEMA_ERROR" and r["problems"][0]["field"] == "MED_VERIFY"
    assert {"weight_kg", "dose_mg_per_kg"} <= set(r["problems"][0]["known_fields"])      # one reply is enough to fix it


def test_a_math_mode_names_what_it_reads():
    """Callers guess {expression, expected} and {left, right}: both came back as INCOMPLETE with nothing to go on."""
    for mode, guess, reads in (("numeric", {"expression": "17*23", "expected": 391}, {"numeric_expr", "claimed_value"}),
                               ("equality", {"left": "17*23", "right": "391"}, {"expr_a", "expr_b"})):
        r = _call_tool("verify", {"mode": mode, "params": guess}, C)
        assert r["verdict"] == "SCHEMA_ERROR" and reads <= set(r["problems"][0]["known_fields"]), r
        assert r["seal"] is None


def test_an_unknown_mode_in_a_step_is_the_callers_to_fix_not_a_failure_of_ours():
    for spec, said in (({"mode": "sum", "params": {}}, "unknown mode 'sum'"), ({"params": {"expr_a": "1"}}, "no mode was sent"),
                       ({"expr_a": "1", "expr_b": "1"}, "no mode was sent")):
        r = _call_tool("verify", {"steps": [{"id": "x", "domain": "mathematics", "spec": spec}]}, C)
        p = r["problems"][0]
        assert r["verdict"] == "SCHEMA_ERROR" and p["problem"] == said and "numeric" in p["allowed"]


def test_a_name_never_withholds_a_verdict():
    """A word beside a settled claim looks misspelt: `variables` in an inequality, and `named`, which our own text reader
    writes. The claim is settled, so the verdict is what comes back."""
    for claimed, verdict in ((18.015, "HOLDS"), (19.5, "BROKEN")):
        r = _call_tool("verify", {"claim": f"the molar mass of water is {claimed} g/mol", "seal": False}, C)
        assert r["verdict"] == verdict
    r = _call_tool("verify", {"mode": "inequality", "params": {"lhs": "2**10", "op": ">", "rhs": "1000", "variables": []},
                              "seal": False}, C)
    assert r["verdict"] == "HOLDS", r


def test_unknown_domain_is_named_with_nearest():
    r = _call_tool("verify", {"steps": [{"id": "x", "domain": "realestate", "spec": {"RE_VERIFY": {}}}]}, C)
    assert r["verdict"] == "SCHEMA_ERROR" and r["problems"][0]["field"] == "domain"
    assert "real_estate" in r["problems"][0]["nearest"]


def test_find_verifier_returns_the_schema():
    r = _call_tool("find_verifier", {"query": "monthly mortgage payment"}, C)
    assert r["domain"] == "real_estate"
    s = r["schemas"]["real_estate"]
    assert s["artifact_key"] == "RE_VERIFY" and "loan_principal" in s["packet"]["properties"]["RE_VERIFY"]["properties"]
    assert "monthly_mortgage" in s["checks"]


def test_every_registered_domain_has_a_schema():
    from concordance_core import verifiers as V
    V._load_plugins()
    # core modules are addressed by basename; an installed plugin (entry point) by its registered domain
    names = {v.rsplit(".", 1)[-1] if v.startswith("concordance_core.") else k for k, v in V.VERIFIERS.items()}
    for mod in sorted(names):
        s = schema.schema_for(mod)
        assert "error" not in s, mod
        if mod != "mathematics":
            assert s["artifact_key"] and s["checks"], mod


def test_plain_claim_results_are_marked_extracted():
    r = _call_tool("verify", {"claim": "the force on a 10 kg mass accelerating at 3 m/s^2 is 30 N", "seal": False}, C)
    assert r["verdict"] == "HOLDS" and r["extracted"] is True
    assert r["coverage"]["complete"] is True
