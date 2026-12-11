"""A bad input never reads HOLDS: the faults an outside pressure test found on 2026-12-11, each pinned.

The test sent wrong data, impossible premises and mis-built packets, the way a careless or hostile agent
would. Each case here failed before this file: a far-off or infinite bearing, infinite ratings, a negative
mass, an abatement over 100%, a schedule naming a task that is not there or one id twice, a linear constraint
on a variable with no value, a scribe packet that never took the writer's value, agreement with no recompute,
a document whose prose was never read, personal data in a step's id or packet, and a NaN in a reply."""
import json
import math

import pytest

from concordance_core import compose, http_api, receipts, scribe
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import geography


def _one(domain, key, art):
    return verify_derivation([{"id": "s", "domain": domain, "spec": {key: art}}])["verdict"]


# ── finite numbers only ────────────────────────────────────────────────────────────────────────────────────────────
GEO = {"lat1": 51.5074, "lon1": -0.1278, "lat2": 48.8566, "lon2": 2.3522}
TRUE_BEARING = geography.verify_initial_bearing(dict(GEO, claimed_bearing_deg=0.0)).data["actual_bearing_deg"]


@pytest.mark.parametrize("claim", [TRUE_BEARING + 400.5, TRUE_BEARING - 400.5, 10_000.0, -10_000.0, 720.0])
def test_a_bearing_more_than_a_turn_away_is_never_confirmed(claim):
    """min(|a−c|, 360−|a−c|) went negative past a full turn, so every such claim sat 'inside' the window."""
    assert _one("geography", "GEO_LOC_VERIFY", dict(GEO, claimed_bearing_deg=claim)) != "HOLDS"


def test_a_bearing_near_north_is_judged_across_the_turn():
    near = (TRUE_BEARING + 359.5) % 360.0               # half a degree short, across 0/360
    assert _one("geography", "GEO_LOC_VERIFY", dict(GEO, claimed_bearing_deg=TRUE_BEARING)) == "HOLDS"
    assert _one("geography", "GEO_LOC_VERIFY", dict(GEO, claimed_bearing_deg=near, tolerance_deg=1.0)) == "HOLDS"
    assert _one("geography", "GEO_LOC_VERIFY", dict(GEO, claimed_bearing_deg=(TRUE_BEARING + 180) % 360)) == "BROKEN"


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan"), "Infinity", "-inf", " NaN ", "+INF"])
def test_an_input_that_is_not_finite_judges_nothing(bad):
    """Infinite load and inverter ratings 'satisfied' load ≤ rating. A packet with an input not finite now confirms
    nothing; where a check already refused it, its own words stand."""
    assert _one("energy", "ENERGY_VERIFY", {"peak_load_W": bad, "inverter_continuous_W": bad}) == "SYSTEM_ERROR"
    assert _one("energy", "ENERGY_VERIFY", {"peak_load_W": 2000, "inverter_continuous_W": bad}) == "SYSTEM_ERROR"


@pytest.mark.parametrize("bad", [float("inf"), "Infinity", "+INF", float("nan"), " NaN "])
def test_the_refusal_names_the_field_that_is_not_finite(bad):
    r = verify_derivation([{"id": "s", "domain": "energy", "spec": {"ENERGY_VERIFY": {
        "peak_load_W": 2000, "inverter_continuous_W": bad}}}])
    assert "inverter_continuous_W is not a finite number" in r["trail"][0]["detail"]


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan"), "Infinity", " NaN ", "+INF"])
def test_a_claim_that_is_not_finite_is_false(bad):
    """A claim of infinity against a finite value is a counterexample, as everywhere else (base.band)."""
    assert _one("geography", "GEO_LOC_VERIFY", dict(GEO, claimed_bearing_deg=bad)) == "BROKEN"


def test_a_finite_packet_still_holds():
    assert _one("energy", "ENERGY_VERIFY", {"peak_load_W": 2000, "inverter_continuous_W": 3000}) == "HOLDS"


# ── the premise, not only the arithmetic ──────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("m", [-2.0, 0.0])
def test_force_and_kinetic_energy_take_a_positive_mass(m):
    assert _one("physics", "PHYS_VERIFY", {"mass_kg": m, "acceleration_m_per_s2": 3.0, "claimed_force_N": m * 3.0}) == "INCOMPLETE"
    assert _one("physics", "PHYS_VERIFY", {"mass_kg": m, "velocity_m_per_s": 3.0,
                                            "claimed_kinetic_energy_J": 0.5 * m * 9.0}) == "INCOMPLETE"


def test_force_with_a_real_mass_still_holds():
    assert _one("physics", "PHYS_VERIFY", {"mass_kg": 2.0, "acceleration_m_per_s2": 3.0, "claimed_force_N": 6.0}) == "HOLDS"


def test_an_abatement_never_passes_one_hundred_percent():
    """A negative step raised the share past 1, and the payment it priced was negative."""
    full = [4_000_000.0] * 5
    art = {"full_tax_by_year": full, "abated_start": 0.8, "abated_step": -0.1, "abatement_years": 5,
           "claimed_pilot_year": 5, "claimed_pilot_payment": 4_000_000.0 * (1 - 1.2)}
    assert _one("public_finance", "PUBFIN_VERIFY", art) == "INCOMPLETE"
    art = {"full_tax_by_year": [-4_000_000.0] * 5, "abated_start": 0.8, "abated_step": 0.08, "abatement_years": 5,
           "claimed_total_abated": -4_000_000.0 * sum(0.8 - 0.08 * i for i in range(5))}
    assert _one("public_finance", "PUBFIN_VERIFY", art) == "INCOMPLETE"


def test_a_falling_abatement_still_holds():
    full = [4_000_000.0] * 10
    shares = [0.8 - 0.08 * i for i in range(10)]
    art = {"full_tax_by_year": full, "abated_start": 0.8, "abated_step": 0.08, "abatement_years": 10,
           "claimed_total_abated": sum(f * s for f, s in zip(full, shares))}
    assert _one("public_finance", "PUBFIN_VERIFY", art) == "HOLDS"


# ── a structure that does not hold together ───────────────────────────────────────────────────────────────────────
TASKS = [{"id": "A", "duration": 3, "depends_on": []}, {"id": "B", "duration": 5, "depends_on": ["A"]},
         {"id": "C", "duration": 2, "depends_on": ["A"]}, {"id": "D", "duration": 4, "depends_on": ["B", "C"]}]


@pytest.mark.parametrize("tasks, makespan", [
    (TASKS + [{"id": "B", "duration": 1, "depends_on": []}], 12),                       # one id twice
    (TASKS[:3] + [{"id": "D", "duration": 4, "depends_on": ["B", "Z"]}], 12),          # a task that is not there
    (TASKS[:3] + [{"id": "D", "duration": -4, "depends_on": ["B", "C"]}], 4),          # a negative duration
], ids=["duplicate id", "missing prerequisite", "negative duration"])
def test_a_schedule_that_does_not_hold_together_is_refused(tasks, makespan):
    assert _one("operations_research", "OR_VERIFY", {"tasks": tasks, "claimed_makespan": makespan}) != "HOLDS"


def test_a_sound_schedule_still_holds():
    assert _one("operations_research", "OR_VERIFY", {"tasks": TASKS, "claimed_makespan": 12}) == "HOLDS"


def test_a_constraint_on_a_variable_with_no_value_is_refused():
    art = {"variable_values": {"x": 2.0},
           "constraints": [{"lhs_coeffs": {"x": 1.0, "y": 1.0}, "operator": "<=", "rhs": 10.0},
                           {"lhs_coeffs": {"y": 1.0}, "operator": "<=", "rhs": 0.0}],
           "claimed_feasible": True}
    assert _one("operations_research", "OR_VERIFY", art) != "HOLDS"
    art["variable_values"]["y"] = 0.0
    assert _one("operations_research", "OR_VERIFY", art) == "HOLDS"


# ── scribe: no CONFIRMED without the writer's value, no CONVERGED without a recompute ─────────────────────────────
def _pf_tax(claimed):
    return [{"id": "s", "domain": "public_finance", "spec": {"PUBFIN_VERIFY": {
        "assessed_value": 18_000_000, "assessment_ratio": 0.40, "millage": 28.5, "claimed_tax": claimed}}}]


TAX = 18_000_000 * 0.40 * 28.5 / 1000
WRITERS = [{"writer": "w1", "claims": [{"id": "tax", "value": TAX}]}] + \
          [{"writer": f"w{i}", "claims": [{"id": "tax", "value": TAX + 3_600_000}]} for i in (2, 3, 4)]


def test_a_packet_that_never_takes_the_writers_value_confirms_no_one():
    rep = scribe.score_pass(WRITERS, {"tax": _pf_tax(TAX)})          # the packet checks its own number
    cells = [rep["verdicts"][w]["tax"] for w in rep["writers"]]
    assert all(c["verdict"] == "UNCHECKED" for c in cells), cells
    assert "never takes" in cells[0]["detail"]
    assert rep["clean_writers"] == [] and rep["status"] != "CONVERGED"


def test_a_bound_packet_still_sorts_the_writers():
    rep = scribe.score_pass(WRITERS, {"tax": _pf_tax("<value>")})
    assert [rep["verdicts"][w]["tax"]["verdict"] for w in rep["writers"]] == ["CONFIRMED"] + ["MISMATCH"] * 3


def test_agreement_with_no_recompute_never_converges():
    drafts = [{"writer": w, "claims": [{"id": "x", "value": 4_000_000}]} for w in ("a", "b")]
    rep = scribe.score_pass(drafts, {})
    assert rep["status"] == "OPEN" and rep["no_packet"] == {"a": ["x"], "b": ["x"]} and rep["no_packet_total"] == 2
    assert "no recompute" in rep["read"]


# ── a document is checked only as far as its steps ────────────────────────────────────────────────────────────────
STEPS = [{"id": "tax", "domain": "public_finance", "spec": {"PUBFIN_VERIFY": {
    "assessed_value": 18_000_000, "assessment_ratio": 0.40, "millage": 28.5, "claimed_tax": TAX}}}]


@pytest.mark.parametrize("prose", ["The tax is {tax}. The county has no debt.", "Tax {tax}. Jobs rose.",
                                   "The tax is {tax} and was approved in 2026."])
def test_a_document_whose_prose_says_something_is_partial_not_holds(prose):
    doc = compose.seal_document({"title": "t", "steps": STEPS, "text": prose}, EngineConfig(), seal=False)
    assert doc["verdict"] == "PARTIAL" and doc["prose_checked"] is False and doc["unchecked_text"]
    assert "prose" in doc["covers"]


@pytest.mark.parametrize("prose", [None, "Tax {tax}.", "The tax is {tax}."])
def test_a_document_of_steps_and_their_labels_still_holds(prose):
    doc = compose.seal_document({"title": "t", "steps": STEPS, **({"text": prose} if prose else {})},
                                EngineConfig(), seal=False)
    assert doc["verdict"] == "HOLDS" and "prose_checked" not in doc


@pytest.mark.parametrize("text, verdict", [
    ("2 + 2 = 4. The moon is cheese.", "PARTIAL"), ("2 + 2 = 4. Taxes fell.", "PARTIAL"),
    ("Taxes fell. 2 + 2 = 4.", "PARTIAL"), ("2 + 2 = 4.", "HOLDS"),
    ("In classical logic, P or not P is a tautology.", "HOLDS"),        # a lead-in inside the checked sentence
])
def test_a_plain_text_audit_names_a_short_sentence_it_did_not_check(text, verdict):
    from concordance_core import audit
    assert audit.audit(text, EngineConfig(), seal=False)["verdict"] == verdict


# ── personal data never enters a permanent record ─────────────────────────────────────────────────────────────────
def _pf_step(step_id, **extra):
    return {"id": step_id, "domain": "public_finance", "spec": {"PUBFIN_VERIFY": dict({
        "assessed_value": 18_000_000, "assessment_ratio": 0.40, "millage": 28.5, "claimed_tax": TAX}, **extra)}}


@pytest.mark.parametrize("step", [
    _pf_step("owner@example.com"),
    _pf_step("tax", contact="owner@example.com"),
    _pf_step("tax", note={"ssn": "123-45-6789"}),
], ids=["email as the step id", "email in an unused input", "ssn nested in an input"])
def test_a_packet_carrying_personal_data_is_checked_but_not_sealed(step):
    res = verify_derivation([step])
    assert res["verdict"] == "HOLDS"
    out = receipts.attach(res, config=EngineConfig(), domain="public_finance")
    assert out["seal"] is None and "personal data" in out["seal_error"]
    assert "example.com" not in json.dumps(out.get("seal_error"))


def test_a_clean_packet_is_still_sealed():
    out = receipts.attach(verify_derivation([_pf_step("tax")]), config=EngineConfig(), domain="public_finance")
    assert out["seal"] and out["seal"]["content_hash"]


def test_a_document_with_personal_data_in_a_step_id_stores_no_root():
    doc = compose.seal_document({"title": "t", "steps": [_pf_step("owner@example.com")]}, EngineConfig())
    assert doc["root"] is None and "personal data" in doc["seal_error"]


# ── replies are strict JSON ───────────────────────────────────────────────────────────────────────────────────────
def _strict(raw: bytes):
    def no(c):
        raise AssertionError(f"non-standard JSON constant {c}")
    return json.loads(raw, parse_constant=no)


def test_a_reply_never_carries_nan_or_infinity():
    _status, _h, body = http_api._json(200, {"a": float("nan"), "b": [float("inf"), -math.inf], "c": (1.5,)})
    assert _strict(body) == {"a": "NaN", "b": ["Infinity", "-Infinity"], "c": [1.5]}
