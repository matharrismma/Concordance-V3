"""EACH MEASURED PEAK AGAINST ITS ADMITTED LIMIT (2026-12-03, Matt: "Yes, build it").

One part of the checker docs/WINDOW_AND_RECORD.md describes: manufacturing.peaks_within_limits takes a window's
`limits` and its record's `peaks` and answers, for every comparison, inside, outside or cannot determine. These tests
pin the three answers and the verdict each reads as, the exact edge (no tolerance, and equal is inside), every input
it will not compare and the reason it gives, that a caller's mistake never reads as a fault of the engine, that what a
caller needs travels out with the verdict, and that the page's own example is what the check answers. Runnable with
`pytest`.
"""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

import pytest

from concordance_core import derivation
from concordance_core.derivation import verify_derivation
from concordance_core.schema import schema_for, validate_steps
from concordance_core.verifiers import base, manufacturing as M

NAME = "manufacturing.peaks_within_limits"
PAGE = Path(__file__).resolve().parents[1] / "docs" / "WINDOW_AND_RECORD.md"
INF, NAN = float("inf"), float("nan")

TORQUE = {"quantity": "torque", "bound": "max", "value": 12.0, "unit": "N·m"}
SPEED = {"quantity": "speed", "bound": "max", "value": 30.0, "unit": "deg/s"}


def peak(value, quantity="torque", unit="N·m", **more):
    return dict({"quantity": quantity, "peak": value, "unit": unit}, **more)


def one(spec):
    """The single result an MFG_VERIFY packet holding only the two lists gives through the module's own dispatch."""
    out = M.run({"MFG_VERIFY": spec})
    assert [r.name for r in out] == [NAME], [(r.name, r.status) for r in out]
    return out[0]


def steps(spec):
    return [{"id": "s", "domain": "manufacturing", "spec": {"MFG_VERIFY": spec}}]


def told(spec):
    """What a caller is told: the whole verdict, and the one step of its trail."""
    out = verify_derivation(steps(spec))
    return out, out["trail"][0]


# ── the three answers, and the verdict each reads as ─────────────────────────────────────────────────────────────
def test_inside_holds_and_outside_is_broken_with_the_two_numbers():
    r = one({"limits": [TORQUE], "peaks": [peak(9.4)]})
    assert r.status == "CONFIRMED", r.detail
    assert r.data["answers"] == [{"quantity": "torque", "bound": "max", "answer": "inside",
                                  "compared": {"peak": 9.4, "limit": 12.0, "unit": "N·m"}}]
    f = one({"limits": [TORQUE], "peaks": [peak(13.1)]})
    assert f.status == "MISMATCH" and "13.1" in f.detail and "12.0" in f.detail, f.detail
    assert f.data["answers"][0]["answer"] == "outside"
    assert f.data["answers"][0]["compared"] == {"peak": 13.1, "limit": 12.0, "unit": "N·m"}
    assert f.data["counterexample"]["recomputed"] == 13.1 and f.data["counterexample"]["band"] == [None, 12.0]
    assert told({"limits": [TORQUE], "peaks": [peak(9.4)]})[0]["verdict"] == "HOLDS"
    assert told({"limits": [TORQUE], "peaks": [peak(13.1)]})[0]["verdict"] == "BROKEN"


def test_a_limit_with_no_reading_cannot_be_determined_and_never_holds():
    spec = {"limits": [TORQUE, SPEED], "peaks": [peak(9.4)]}
    r = one(spec)
    assert r.status == "NOT_APPLICABLE" and r.detail.startswith("cannot determine: speed (max)"), r.detail
    assert [a["answer"] for a in r.data["answers"]] == ["inside", "cannot determine"]
    assert (r.data["inside"], r.data["outside"], r.data["cannot_determine"]) == (1, 0, 1)
    assert told(spec)[0]["verdict"] == "INCOMPLETE"


def test_a_reading_outside_outranks_what_could_not_be_determined():
    spec = {"limits": [TORQUE, SPEED], "peaks": [peak(12.5), "not an entry"]}
    r = one(spec)
    assert r.status == "MISMATCH" and "outside by 0.5" in r.detail
    assert [a["answer"] for a in r.data["answers"]] == ["outside", "cannot determine"]
    assert r.data["unread_entries"] == ["peaks[1] is not an object"] and r.data["unread_count"] == 1
    out, step = told(spec)
    assert out["verdict"] == "BROKEN" and "speed (max)" in step["guidance"]["need"]


# ── the edge is exact ────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("kind, limit, at, past", [
    ("max", 12.0, 12.0, math.nextafter(12.0, INF)),
    ("min", 12.0, 12.0, math.nextafter(12.0, -INF)),
    ("max", -45.0, -45.0, math.nextafter(-45.0, INF)),
    ("min", 0.0, 0.0, -5e-324),
    ("max", 0.0, -0.0, 5e-324),
])
def test_a_peak_equal_to_its_limit_is_inside_and_one_step_past_it_is_outside(kind, limit, at, past):
    lim = {"quantity": "q", "bound": kind, "value": limit, "unit": "u"}
    assert one({"limits": [lim], "peaks": [peak(at, "q", "u")]}).status == "CONFIRMED"
    assert one({"limits": [lim], "peaks": [peak(past, "q", "u")]}).status == "MISMATCH"


def test_an_integer_and_a_float_of_the_same_value_compare_as_equal():
    lim = {"quantity": "count", "bound": "max", "value": 12, "unit": "parts"}
    assert one({"limits": [lim], "peaks": [peak(12.0, "count", "parts")]}).status == "CONFIRMED"
    assert one({"limits": [lim], "peaks": [peak(13, "count", "parts")]}).status == "MISMATCH"


def test_no_tolerance_can_be_handed_in():
    spec = {"limits": [dict(TORQUE, tolerance=5)], "peaks": [peak(12.5, tolerance=5)], "tolerance": 5,
            "tolerance_absolute": 5, "tolerance_relative": 0.5}
    assert validate_steps(steps(spec)) == []
    assert one(spec).status == "MISMATCH"


# ── every reading against every limit on its quantity ────────────────────────────────────────────────────────────
def test_every_reading_meets_every_limit_on_its_quantity():
    lims = [{"quantity": "angle", "bound": "max", "value": 45.0, "unit": "deg"},
            {"quantity": "angle", "bound": "min", "value": -45.0, "unit": "deg"}]
    r = one({"limits": lims, "peaks": [peak(44.2, "angle", "deg"), peak(-12.0, "angle", "deg")]})
    assert r.status == "CONFIRMED" and r.data["inside"] == 4 and len(r.data["bands"]) == 4
    low = one({"limits": lims, "peaks": [peak(44.2, "angle", "deg"), peak(-46.0, "angle", "deg")]})
    assert low.status == "MISMATCH" and (low.data["inside"], low.data["outside"]) == (3, 1)
    assert low.data["counterexample"]["kind"] == "min" and low.data["counterexample"]["recomputed"] == -46.0


def test_a_peak_with_no_limit_is_named_and_changes_nothing():
    r = one({"limits": [TORQUE], "peaks": [peak(9.4), peak(900.0, "temperature", "K")]})
    assert r.status == "CONFIRMED" and r.data["peaks_without_a_limit"] == ["temperature"]


def test_a_limit_copied_into_a_peak_entry_is_not_read():
    copied = peak(13.1, limit={"bound": "max", "value": 99.0, "unit": "N·m"})
    r = one({"limits": [TORQUE], "peaks": [copied]})
    assert r.status == "MISMATCH" and r.data["answers"][0]["compared"]["limit"] == 12.0


def test_the_source_of_a_reading_is_named_with_it():
    r = one({"limits": [TORQUE], "peaks": [peak(9.4, source_id="tq-J1")]})
    assert r.data["answers"][0]["source_id"] == "tq-J1" and r.data["bands"][0]["what"] == "torque peak from tq-J1"
    assert one({"limits": [TORQUE], "peaks": [peak(9.4)]}).data["bands"][0]["what"] == "torque peak"


def test_space_around_a_name_is_not_part_of_it_and_its_case_is():
    assert one({"limits": [TORQUE], "peaks": [peak(9.4, " torque ", " N·m")]}).status == "CONFIRMED"
    r = one({"limits": [TORQUE], "peaks": [peak(9.4, "Torque")]})
    assert r.status == "NOT_APPLICABLE" and r.data["peaks_without_a_limit"] == ["Torque"]


# ── the share of a limit that was spent is stated only where it is one ───────────────────────────────────────────
def test_a_bound_below_zero_states_no_share_of_the_limit():
    spent = one({"limits": [TORQUE], "peaks": [peak(9.4)]}).data["bands"][0]["used"]
    assert spent == pytest.approx(9.4 / 12.0)
    lim = {"quantity": "angle", "bound": "min", "value": -45.0, "unit": "deg"}
    spec = {"limits": [lim], "peaks": [peak(-30.0, "angle", "deg")]}
    r = one(spec)
    alone = base.bound("x", -30.0, -45.0, "min")                           # what bound() itself reads: inside, 150% spent
    assert alone.status == "CONFIRMED" and alone.data["band"]["used"] == 1.5
    assert r.status == "CONFIRMED" and r.data["bands"][0]["used"] is None
    assert r.data["bands"][0]["inside"] is True and r.data["bands"][0]["off_by"] == 15.0
    out, step = told(spec)
    assert out["verdict"] == "HOLDS" and step["refutations"]["margin"] is None


# ── what it will not compare, and the reason it gives ────────────────────────────────────────────────────────────
REFUSED = [
    ({"limits": [TORQUE], "peaks": []}, "torque (max): no peak that can be read"),
    ({"limits": [TORQUE], "peaks": [peak(9.4, unit="Nm")]}, "units differ ('Nm' against 'N·m'), and no unit is converted"),
    ({"limits": [TORQUE], "peaks": [peak("9.4")]}, "peaks[0] (torque): peak is text, not a number"),
    ({"limits": [TORQUE], "peaks": [peak(True)]}, "peak is true or false, not a number"),
    ({"limits": [TORQUE], "peaks": [peak(NAN)]}, "peak is not finite"),
    ({"limits": [TORQUE], "peaks": [peak(INF)]}, "peak is not finite"),
    ({"limits": [TORQUE], "peaks": [peak(None)]}, "peak is missing"),
    ({"limits": [TORQUE], "peaks": [peak([9.4])]}, "peak is not a number"),
    ({"limits": [TORQUE], "peaks": [peak(2 ** 53 + 2)]}, "peak is an integer past 2**53"),
    ({"limits": [TORQUE], "peaks": [{"quantity": "torque", "peak": 9.4}]}, "peaks[0] (torque): unit is missing"),
    ({"limits": [TORQUE], "peaks": [{"peak": 9.4, "unit": "N·m"}]}, "peaks[0]: quantity is missing"),
    ({"limits": [TORQUE], "peaks": [None]}, "peaks[0] is not an object"),
    ({"limits": [dict(TORQUE, value="12")], "peaks": [peak(9.4)]}, "limits[0] (torque): value is text, not a number"),
    ({"limits": [dict(TORQUE, value=-INF)], "peaks": [peak(9.4)]}, "value is not finite"),
    ({"limits": [dict(TORQUE, bound="maximum")], "peaks": [peak(9.4)]}, "bound must be 'max' or 'min'"),
    ({"limits": [dict(TORQUE, bound=["max"])], "peaks": [peak(9.4)]}, "bound must be 'max' or 'min'"),
    ({"limits": [dict(TORQUE, unit="")], "peaks": [peak(9.4)]}, "limits[0] (torque): unit is missing"),
    ({"limits": [dict(TORQUE, unit=3)], "peaks": [peak(9.4)]}, "limits[0] (torque): unit is missing or is not text"),
    ({"limits": [dict(TORQUE, quantity="q" * 65)], "peaks": [peak(9.4)]}, "limits[0]: quantity is missing or is not text"),
    ({"limits": [5], "peaks": [peak(9.4)]}, "limits[0] is not an object"),
    ({"limits": [], "peaks": [peak(9.4)]}, "no limit is given"),
    ({"peaks": [peak(9.4)]}, "limits must be given as a list"),
    ({"limits": [TORQUE]}, "peaks must be given as a list"),
    ({"limits": TORQUE, "peaks": peak(9.4)}, "limits and peaks must be given as a list"),
]


@pytest.mark.parametrize("spec, says", REFUSED, ids=[says for _spec, says in REFUSED])
def test_what_cannot_be_compared_is_named_and_reads_incomplete(spec, says):
    r = one(spec)
    assert r.status == "NOT_APPLICABLE" and r.detail.startswith("cannot determine: "), (r.status, r.detail)
    assert says in r.detail or says in r.data["need"], (r.detail, r.data.get("need"))
    out, step = told(spec)
    assert out["verdict"] == "INCOMPLETE"
    assert step["guidance"]["need"] and step["guidance"]["example"] == M._PEAK_EXAMPLE


def test_one_call_answers_256_comparisons_and_refuses_the_next():
    lims = [{"quantity": "q", "bound": "max", "value": 100.0 + i, "unit": "u"} for i in range(16)]
    full = one({"limits": lims, "peaks": [peak(float(i), "q", "u") for i in range(16)]})
    assert M._MAX_COMPARISONS == 256 and full.status == "CONFIRMED" and full.data["inside"] == 256
    over = one({"limits": lims + [dict(lims[0])], "peaks": [peak(float(i), "q", "u") for i in range(16)]})
    assert over.status == "NOT_APPLICABLE" and "272 comparisons are asked" in over.detail


def test_many_unread_entries_are_counted_and_only_some_are_named():
    r = one({"limits": [TORQUE], "peaks": [peak(9.4)] + [0] * 40})
    assert r.status == "NOT_APPLICABLE" and r.data["unread_count"] == 40 and len(r.data["unread_entries"]) == 12
    assert "and 28 more" in r.data["need"]


# ── a caller's mistake is never a fault of the engine ────────────────────────────────────────────────────────────
ODD = [None, 5, 5.5, True, "x", "", {}, [], [[]], [None], [{}], [[{}]], {"quantity": "torque"}, [{"quantity": {}}],
       [{"quantity": ["torque"], "bound": "max", "value": 1, "unit": "u"}],
       [{"quantity": "torque", "bound": {"max": 1}, "value": 1, "unit": "u"}],
       [{"quantity": "torque", "bound": "max", "value": {"v": 1}, "unit": "u"}],
       [{"quantity": "torque", "bound": "max", "value": 10 ** 400, "unit": "u"}],
       [{"quantity": "torque", "bound": "max", "value": 1e308, "unit": ["u"]}],
       [{"quantity": "torque", "peak": -(10 ** 400), "unit": "u"}], [{"quantity": "torque", "peak": NAN, "unit": "u"}],
       [{"quantity": "torque", "peak": 1e308, "unit": "u", "source_id": {"id": 1}}]]


def test_no_odd_shape_raises_or_holds_or_reads_as_a_fault_of_the_engine():
    seen = set()
    for a in ODD:
        for b in ODD:
            for spec in ({"limits": a, "peaks": b}, {"limits": a}, {"peaks": b}):
                r = one(spec)                                              # raises nothing
                assert r.status in ("NOT_APPLICABLE", "MISMATCH"), (spec, r.status, r.detail)
                seen.add(r.status)
    assert seen == {"NOT_APPLICABLE"}                                      # none of these pairs holds a comparison
    for a in ODD:
        verdict = told({"limits": a, "peaks": a})[0]["verdict"]
        assert verdict == "INCOMPLETE", (a, verdict)


def test_the_widest_floats_compare_without_a_fault():
    lim = {"quantity": "x", "bound": "max", "value": -1.7e308, "unit": "u"}
    r = one({"limits": [lim], "peaks": [peak(1.7e308, "x", "u")]})
    assert r.status == "MISMATCH" and r.data["answers"][0]["answer"] == "outside"


# ── what travels out with the verdict ────────────────────────────────────────────────────────────────────────────
def test_each_comparison_travels_out_as_a_band():
    out, step = told({"limits": [TORQUE, SPEED], "peaks": [peak(9.4, source_id="tq-J1"), peak(31.0, "speed", "deg/s")]})
    assert out["verdict"] == "BROKEN"
    bands = {b["what"]: b for b in step["refutations"]["bands"]}
    assert set(bands) == {"torque peak from tq-J1", "speed peak"}
    t, s = bands["torque peak from tq-J1"], bands["speed peak"]
    assert (t["actual"], t["high"], t["low"], t["inside"], t["kind"], t["unit"]) == (9.4, 12.0, None, True, "max", "N·m")
    assert (s["actual"], s["high"], s["inside"], s["unit"]) == (31.0, 30.0, False, "deg/s")
    assert step["refutations"]["counterexamples"][0]["recomputed"] == 31.0


def test_the_example_a_caller_is_handed_is_a_packet_that_holds():
    _out, step = told({"limits": [TORQUE]})
    example = json.loads(step["guidance"]["example"])
    assert validate_steps(steps(example)) == []
    assert told(example)[0]["verdict"] == "HOLDS"


# ── the schema knows the two lists ───────────────────────────────────────────────────────────────────────────────
def test_the_schema_serves_the_two_lists_and_names_a_misspelling():
    schema = schema_for("manufacturing")
    assert {"limits", "peaks"} <= set(schema["packet"]["properties"]["MFG_VERIFY"]["properties"])
    assert schema["checks"]["peaks_within_limits"] == ["limits", "peaks"]
    assert NAME in schema["named_checks"] and '"limits": [' in schema["example"]
    assert validate_steps(steps({"limits": [TORQUE], "peaks": [peak(9.4)]})) == []
    bad = validate_steps(steps({"limit": [TORQUE], "peaks": [peak(9.4)]}))
    assert bad and bad[0]["field"] == "limit" and "limits" in bad[0]["nearest"]["limit"]


# ── the page and the check say the same thing ────────────────────────────────────────────────────────────────────
def _page_blocks():
    text = PAGE.read_text(encoding="utf-8").replace("\r\n", "\n")
    blocks = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", text, re.S)]
    return text, blocks


def test_the_call_the_page_shows_holds():
    _text, blocks = _page_blocks()
    call = [b for b in blocks if "steps" in b]
    assert len(call) == 1 and validate_steps(call[0]["steps"]) == []
    out = verify_derivation(call[0]["steps"])
    assert out["verdict"] == "HOLDS" and out["trail"][0]["refutations"]["bands"][0]["what"] == "torque peak from tq-J1"


def test_the_answer_the_page_shows_is_the_one_the_check_gives():
    _text, blocks = _page_blocks()
    window = next(b for b in blocks if "window_id" in b)
    reading = next(b for b in blocks if "peak" in b)
    shown = next(b for b in blocks if "answer" in b)
    torque = [lim for lim in window["limits"] if lim["quantity"] == "torque"]
    given = one({"limits": torque, "peaks": [reading]}).data["answers"][0]
    assert {k: given[k] for k in shown} == shown
    whole = one({"limits": window["limits"], "peaks": [reading]})          # the page shows one peak of three
    assert whole.status == "NOT_APPLICABLE" and (whole.data["inside"], whole.data["cannot_determine"]) == (1, 2)


def test_the_page_states_the_limits_the_code_keeps():
    text, _blocks = _page_blocks()
    assert f"at most {M._MAX_COMPARISONS} comparisons" in text
    assert "implements one part of the checker (6.1)" in text and "`manufacturing.peaks_within_limits`" in text
    if not os.environ.get("CONCORDANCE_MAX_EXPR_CHARS"):
        assert derivation._MAX_SPEC_CHARS == 4000 and "4,000 characters" in text


def test_the_check_is_named_in_the_module_docstring():
    assert NAME in (M.__doc__ or "").split()
