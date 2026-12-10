"""THE LOOKUP ANSWERS BY LAW (schema.py, the find_verifier tool, 2026-12-04).

A law written once (verifiers/log_scale.py, verifiers/product_law.py) is recorded by each check that computes by it
(`shared_law`: in the check's data, on the trail, in the sealed record), and a check records the unit of what it
weighs (`band.unit`). Until now only a RESULT said so. Asked by name for each of the 25 modules that record a law,
the lookup named a law in 0 of 25 replies, so a caller could not ask what else obeys one.

Now `schema_for(domain)` carries, for each check, the law it computes by and the unit each output hands on, and for
each field the unit it reads; `find_verifier` adds `by_law`: every check, in any domain, that computes by a law of
the domain it names or by a law the query names. All of it is READ FROM THE CHECKS (the call a check makes to a
law's own `law()`, its `band(..., unit=)`, the chain's own field reader), and nothing is assigned by hand, so these
tests hold it to what the checks record when they RUN: every benchmark artifact is handed to each check of its
module, one function at a time, and what comes back is compared with what the lookup says.
"""
from __future__ import annotations

import importlib
import importlib.util
import inspect
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import benchmark  # noqa: E402
from concordance_core import schema  # noqa: E402
from concordance_core import verifiers as V  # noqa: E402
from concordance_core.compute import _UNITS as FACTORS  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402
from concordance_core.derivation import verify_derivation  # noqa: E402
from concordance_core.mcp.server import _call_tool  # noqa: E402
from concordance_core.verifiers import acoustics  # noqa: E402
from concordance_core.verifiers import log_scale as LS  # noqa: E402
from concordance_core.verifiers import product_law as PL  # noqa: E402
from concordance_core.verifiers import si_units as U  # noqa: E402

C = EngineConfig()
CORE = sorted({v for v in V.VERIFIERS.values() if v.startswith("concordance_core.")})
# the one law-recording branch no benchmark claim runs: fibre loss from the two powers
EXTRA = [{"domain": "optics", "spec": {"OPT_VERIFY": {"power_in_mw": 10.0, "power_out_mw": 1.0, "claimed_loss_db": 10.0}}},
         # an angle conversion records a law of its own (units._PI_CONVERSION), and no benchmark case converts an angle
         {"domain": "unit_conversion", "spec": {"CONV_VERIFY": {"from_value": 1, "from_unit": "radian",
                                                                "to_unit": "degrees", "to_value": 57.2958}}}]


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


@lru_cache(maxsize=None)
def _mentions_a_law(mod_path):
    return "shared_law" in Path(importlib.util.find_spec(mod_path).origin).read_text(encoding="utf-8")


def _index():
    """What the lookup says: {(module, check): [law]}, {(module, check, output): unit}."""
    laws, hands = {}, {}
    for mp in CORE:
        s = schema.schema_for(mp.rsplit(".", 1)[-1])
        m = mp.rsplit(".", 1)[-1]
        for check, recs in (s.get("laws") or {}).items():
            laws[(m, check)] = recs
        for check, outs in ((s.get("units") or {}).get("hands_on") or {}).items():
            for out, unit in outs.items():
                hands[(m, check, out)] = unit
    return laws, hands


@pytest.fixture(scope="module")
def ran():
    """What the checks record when they run: {(module, check): [shared_law]}, {(module, check, output): {unit}}.
    A unit is read as a bind reads it: every band that weighs the output must name one unit the reader knows, else
    None. A check handed an artifact meant for another check of its module declines or raises, and adds nothing."""
    cases = ([s for _, s, _ in benchmark._domain_cases()] + [s for _, s, _ in benchmark._lighthouse_cases()]
             + [s for _, s, _ in benchmark._check_cases()])
    steps = [st for c in cases if isinstance(c, list) for st in c if isinstance(st, dict)] + EXTRA
    laws, units = {}, {}
    for st in steps:
        mp = V.VERIFIERS.get(str(st.get("domain") or "").lower())
        spec = st.get("spec")
        if mp not in CORE or not isinstance(spec, dict) or "mode" in spec:
            continue
        a = schema._analyse(mp)
        mod = importlib.import_module(mp)
        arts = [spec[k] for k in a["artifact_keys"] if isinstance(spec.get(k), dict)] or [spec]
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if not name.startswith("verify_") or fn.__module__ != mp:
                continue
            if not _mentions_a_law(mp) and name[7:] not in a["units"]["hands_on"]:
                continue                                    # says nothing the index repeats: not run for this
            for art in arts:
                try:
                    r = fn(dict(art))
                except Exception:  # noqa: BLE001
                    continue
                d = getattr(r, "data", None) or {}
                key = (a["module"], name[7:])
                if isinstance(d.get("shared_law"), dict):
                    laws.setdefault(key, []).append(d["shared_law"])
                bands = d.get("bands") or ([d["band"]] if isinstance(d.get("band"), dict) else [])
                for out in d:
                    said = [U.unit_named(b.get("unit"), FACTORS) for b in bands
                            if isinstance(b, dict) and "actual_" + str(b.get("what")) == out]
                    if said:
                        units.setdefault(key + (out,), set()).add(said[0] if all(u == said[0] for u in said) else None)
    return laws, units


def _fits(named, recorded):
    """The index's record is the recorded one: every key of the record is either named with the same value, of the
    same type, or listed as set by the claim; and the index names nothing the record lacks."""
    fixed = {k: v for k, v in named.items() if k != "from_claim"}
    return (set(fixed) | set(named.get("from_claim", ())) == set(recorded) and not set(fixed) & set(named.get("from_claim", ()))
            and all(recorded[k] == v and type(recorded[k]) is type(v) for k, v in fixed.items()))


def lookup(query):
    return _call_tool("find_verifier", {"query": query}, C)


# -- the law: what the index names is what the check records ----------------------------------------------------------
def test_the_law_the_index_names_is_the_law_each_check_records_when_it_runs(ran):
    named, _ = _index()
    recorded, _ = ran
    # it cannot pass on nothing: both laws, and every module that mentions one, are among what ran
    assert {r["form"] for recs in recorded.values() for r in recs} == {LS.FORM, PL.FORM}
    assert {m for m, _ in recorded} == {mp.rsplit(".", 1)[-1] for mp in CORE if _mentions_a_law(mp)} - {"log_scale", "product_law"}
    assert len(recorded) >= 42 and sum(len(v) for v in recorded.values()) >= 200
    # no check records a law the index does not name, and the index names none that no check records
    assert set(named) == set(recorded)
    for key, recs in recorded.items():
        for rec in recs:
            assert any(_fits(i, rec) for i in named[key]), (key, rec, named[key])
    for key, recs in named.items():
        for i in recs:
            assert any(_fits(i, rec) for rec in recorded[key]), (key, i)


def test_what_the_claim_sets_is_listed_and_given_no_value():
    rec, = schema.schema_for("acoustics")["laws"]["decibel_ratio"]
    assert rec == {"form": "log_scale", "law": LS.LAW, "base": 10, "from_claim": ["k", "reference"]}
    got = [acoustics.verify_decibel_ratio({"value": 2.0, "reference": ref, "claimed_db": 0, "db_kind": kind}).data["shared_law"]
           for kind, ref in (("intensity", 1.0), ("pressure", 4.0))]
    assert [(g["k"], g["reference"]) for g in got] == [(10.0, 1.0), (20.0, 4.0)]     # the two really are the claim's
    assert all(_fits(rec, g) for g in got)
    assert not _fits(dict(rec, base=2), got[0]) and not _fits(dict(rec, from_claim=["k"]), got[0])
    assert not _fits(dict(rec, k=10.0), got[0])                                      # named and listed: never both


@pytest.mark.parametrize("domain, check, key, value", [
    ("astronomy", "distance_modulus", "k", 5.0),
    ("sports_analytics", "elo_expected_score", "k", 400.0),
    ("electrical", "reflection_coefficient", "k", -20.0),                 # a negative literal
    ("thermodynamics", "boltzmann_entropy", "k", 1.380649e-23),           # another module's constant, read through it
    ("meteorology", "saturation_vapor_pressure", "reference", 6.112),
    ("music_theory", "equal_temperament_freq", "reference", 440.0),
    ("ecology", "shannon_diversity", "base", "e"),                        # the law module's own name for e
    ("archaeology", "half_lives_elapsed", "base", 2),
    ("cybersecurity", "subnet_hosts", "reference", 1),                    # none given: the law's own default
    ("cybersecurity", "subnet_hosts", "k", 1),                            # an int stays an int
    ("astronomy", "distance_modulus", "law", LS.LAW_INVERSE),
    ("information_theory", "shannon_entropy", "law", LS.LAW_ENTROPY),
    ("photography", "reciprocity_equivalent", "law", LS.LAW),
    ("optics", "fiber_attenuation", "from_claim", ["reference"]),
    ("nuclear_physics", "radioactive_decay", "k", 1.0),
])
def test_what_the_source_fixes_is_named_as_the_check_records_it(domain, check, key, value):
    rec, = schema.schema_for(domain)["laws"][check]
    assert rec[key] == value and type(rec[key]) is type(value) and rec["form"] == LS.FORM


def test_a_product_law_check_is_listed_with_each_value_it_computes_by_the_law():
    g = schema.schema_for("geometry")["laws"]
    assert g["sphere_properties"] == [{"form": "product_of_powers", "law": PL.LAW, "of": {
        "volume": {"k": "4/3*pi", "powers": {"sphere_radius": 3}},
        "surface_area": {"k": "4*pi", "powers": {"sphere_radius": 2}}}}]
    assert g["rectangle_properties"][0]["of"] == {"area": {"k": "1", "powers": {"rect_length": 1, "rect_width": 1}}}
    assert set(g) == {"circle_properties", "rectangle_properties", "sphere_properties", "cylinder_properties", "cube_properties"}
    assert schema.schema_for("physics")["laws"] == {"kinetic_energy_basic": [{"form": "product_of_powers", "law": PL.LAW, "of": {
        "kinetic_energy_J": {"k": "1/2", "powers": {"mass_kg": 1, "velocity_m_per_s": 2}}}}]}
    assert schema.schema_for("real_estate")["laws"] == {}                 # a domain no check of which records a law


# -- the unit ------------------------------------------------------------------------------------------------------
def test_the_unit_a_field_reads_is_the_chains_own_reading():
    total = 0
    for mp in CORE:
        m = mp.rsplit(".", 1)[-1]
        if m == "mathematics":
            continue
        reads = schema.schema_for(m)["units"]["reads"]
        fields = schema._analyse(mp)["input_fields"]
        assert reads == {f: U.unit_of_field(f) for f in fields if U.unit_of_field(f)}, m
        total += len(reads)
    assert total >= 250                                                   # 301 when written
    p = schema.schema_for("physics")["units"]["reads"]
    assert (p["mass_kg"], p["velocity_m_per_s"], p["claimed_kinetic_energy_J"]) == ("kg", "m/s", "J")
    eco = schema.schema_for("ecology")
    assert "carrying_capacity_K" in eco["packet"]["properties"]["ECO_VERIFY"]["properties"]
    assert "carrying_capacity_K" not in eco["units"]["reads"]             # a population, not kelvin
    assert "actual_kinetic_energy_J" not in p                             # a field a claim fills, never an output


def test_the_unit_an_output_hands_on_is_the_one_its_bands_record_when_it_runs(ran):
    _, named = _index()
    _, recorded = ran
    both = {k for k in named if k in recorded}
    assert len(named) >= 120 and len(both) >= 100                         # 123 and 106 when written
    assert {k: (named[k], recorded[k]) for k in both if recorded[k] != {named[k]}} == {}
    # the control: the comparison can fail. A unit the run never recorded for that output is seen as a difference.
    k = sorted(both)[0]
    assert recorded[k] != {"furlong"}


def test_a_band_reached_through_a_helper_of_the_module_is_read():
    h = schema.schema_for("acoustics")["units"]["hands_on"]
    assert h["doppler_shift"] == {"actual_f_observed": "Hz"} and h["decibel_ratio"] == {"actual_db": "dB"}
    assert schema.schema_for("condensed_matter")["units"]["hands_on"]["fermi_energy"] == {"actual_fermi_J": "J"}
    assert schema.schema_for("electrical")["units"]["hands_on"]["power"] == {"actual_power_W": "W"}


def test_a_unit_only_the_claim_sets_is_not_listed():
    assert "conversion" not in schema.schema_for("units")["units"]["hands_on"]
    assert "physical_constant" not in schema.schema_for("physical_constants")["units"]["hands_on"]


def test_the_units_the_index_names_are_the_units_the_chain_reads():
    """Built from the index alone. An output wired into a field the index says reads the same unit is put in; wired
    into a field it says reads another, it is refused, and the refusal names the two units the index named."""
    assert schema.schema_for("physics")["units"]["hands_on"]["newtons_second_law"] == {"actual_force_N": "N"}
    mat = schema.schema_for("materials_science")["units"]["reads"]
    assert (mat["force_N"], mat["area_m2"]) == ("N", "m2")
    force = {"id": "f", "domain": "physics",
             "spec": {"PHYS_VERIFY": {"mass_kg": 10, "acceleration_m_per_s2": 2, "claimed_force_N": 20}}}

    def stress(into):
        return {"id": "s", "domain": "materials_science", "bind": {"MAT_VERIFY." + into: "f.actual_force_N"},
                "spec": {"MAT_VERIFY": {"force_N": 20, "area_m2": 20, "claimed_stress_Pa": 1}}}
    same = {t["id"]: t for t in verify_derivation([force, stress("force_N")])["trail"]}
    assert "unit_mismatch" not in same["s"] and same["s"]["status"] == "CONFIRMED"
    other = {t["id"]: t for t in verify_derivation([force, stress("area_m2")])["trail"]}
    assert other["s"]["unit_mismatch"] == [{"bind": "MAT_VERIFY.area_m2<-f.actual_force_N", "carries": "N", "reads": "m2"}]


# -- the lookup ----------------------------------------------------------------------------------------------------
def test_the_lookup_names_what_else_obeys_the_law_of_the_domain_it_names():
    named, _ = _index()
    r = lookup("decibel ratio")
    assert r["domain"] == "acoustics" and set(r["by_law"]) == {"log_scale"}
    assert r["schemas"]["acoustics"]["laws"]["decibel_ratio"][0]["form"] == "log_scale"
    entries = r["by_law"]["log_scale"]
    assert {(e["domain"], e["check"]) for e in entries} == {k for k, recs in named.items() if any(i["form"] == "log_scale" for i in recs)}
    assert len(entries) >= 33 and len({e["domain"] for e in entries}) >= 20
    assert {"domain": "electrical", "check": "reflection_coefficient", "law": LS.LAW, "base": 10, "k": -20.0, "reference": 1} in entries
    assert {"domain": "acoustics", "check": "decibel_ratio", "law": LS.LAW, "base": 10, "from_claim": ["k", "reference"]} in entries
    assert all("form" not in e for e in entries)                           # the form is the key it is listed under
    g = lookup("area of a circle")
    assert g["domain"] == "geometry" and set(g["by_law"]) == {"product_of_powers"}
    assert {(e["domain"], e["check"]) for e in g["by_law"]["product_of_powers"]} == {
        ("geometry", "circle_properties"), ("geometry", "rectangle_properties"), ("geometry", "sphere_properties"),
        ("geometry", "cylinder_properties"), ("geometry", "cube_properties"), ("physics", "kinetic_energy_basic"),
        ("economics", "rule_of_72"), ("labor", "annual_to_hourly"), ("units", "conversion")}


def test_a_domain_whose_checks_record_no_law_is_answered_with_none():
    r = lookup("monthly mortgage payment")
    assert r["domain"] == "real_estate" and r["by_law"] == {} and r["schemas"]["real_estate"]["laws"] == {}


@pytest.mark.parametrize("query, forms", [
    ("log scale", {"log_scale"}), ("what else obeys the log_scale law?", {"log_scale"}), ("Log-Scale", {"log_scale"}),
    ("Product of Powers", {"product_of_powers"}), ("a log scale and a product of powers", {"log_scale", "product_of_powers"}),
    ("catalog scale", set()), ("scale log", set()), ("log scales", set()), ("product of two powers", set()), ("", set()),
])
def test_a_law_the_query_names_by_its_form_is_answered(query, forms):
    assert set(schema.by_law(query)) == forms
    if forms:
        assert forms <= set(lookup(query)["by_law"])


def test_where_no_one_domain_is_named_only_a_law_the_query_names_is_answered():
    r = lookup("entropy")                                                  # four domains fit, each with a log-scale check
    assert r["decision"] is None and r["ask"] is True and r["by_law"] == {}
    assert any(s.get("laws") for s in r["schemas"].values())               # each candidate still lists its own
    assert set(lookup("log scale")["by_law"]) == {"log_scale"}             # no domain named either, and the law is


def test_by_law_takes_a_domain_by_any_name_it_goes_by_and_ignores_one_it_does_not_know():
    assert set(schema.by_law(domains=["geometry"])) == {"product_of_powers"}
    assert set(schema.by_law(domains=["geometry", "acoustics"])) == {"log_scale", "product_of_powers"}
    assert schema.by_law(domains=["real_estate"]) == {} and schema.by_law(domains=["no_such_domain"]) == {} and schema.by_law() == {}
    assert set(schema.by_law(domains=["mortgage"])) == set()               # an alias of real_estate
    assert set(schema.by_law(domains=["heat"])) == {"log_scale"}           # an alias of thermodynamics


def test_a_cry_for_help_is_never_answered_with_a_law(monkeypatch):
    import concordance_core.text as text
    monkeypatch.setattr(text, "is_crisis", lambda t: True)
    r = lookup("log scale decibel ratio")
    assert r["crisis"] is True and r["by_law"] == {} and r["schemas"] == {}


def test_a_reply_is_the_callers_own_copy():
    r = lookup("decibel ratio")
    r["by_law"]["log_scale"][0]["domain"] = "changed"
    r["by_law"]["log_scale"].clear()
    r["schemas"]["acoustics"]["laws"]["decibel_ratio"][0]["base"] = 3
    r["schemas"]["acoustics"]["units"]["reads"].clear()
    r["schemas"]["acoustics"]["units"]["hands_on"]["decibel_ratio"]["actual_db"] = "furlong"
    again = lookup("decibel ratio")
    assert len(again["by_law"]["log_scale"]) >= 33 and all(e["domain"] != "changed" for e in again["by_law"]["log_scale"])
    s = again["schemas"]["acoustics"]
    assert s["laws"]["decibel_ratio"][0]["base"] == 10 and s["units"]["reads"]
    assert s["units"]["hands_on"]["decibel_ratio"] == {"actual_db": "dB"}


def test_asking_by_law_loads_no_mathematics_library_and_no_module_that_records_no_law():
    code = ("import sys; from concordance_core import schema; r = schema.by_law('log scale and product of powers'); "
            "print(sorted(r), [m for m in ('sympy', 'scipy', 'numpy', 'mpmath') if m in sys.modules], "
            "'concordance_core.verifiers.real_estate' in sys.modules, 'concordance_core.verifiers.acoustics' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert out.stdout.strip() == "['log_scale', 'product_of_powers'] [] False True", out.stdout + out.stderr


# -- the reader, on a module written for it --------------------------------------------------------------------------
FAKE_LAW = '''
FORM = "fake_form"


def law(*, a=0, b=None):
    if b:
        a = a
    return {"form": FORM, "law": "y = a", "a": a}


def other(*, a):
    return {"form": FORM, "law": "not the law", "a": a}
'''
FAKE_BARE = '''
FORM = "bare"


def law(*, a):
    return {"a": a}
'''
FAKE_NOFORM = '''
def law(*, a):
    return {"form": "nameless", "law": "", "a": a}
'''
FAKE_CHECKS = '''
import nh_fake_bare as BL
import nh_fake_law as FL
import nh_fake_noform as NL
from nh_fake_law import law as build
from concordance_core.verifiers.base import band, bound

K = 3
UNIT = "kg"
FLAG = True


def _weigh(name, actual, claimed, what, unit="Hz"):
    return band(name, actual, claimed, 0.1, what, {}, unit=unit)


def _weigh_kw(name, actual, claimed, *, what, unit="V"):
    return band(name, actual, claimed, 0.1, what, {}, unit=unit)


def _weigh_fixed(name, actual, claimed):
    return band(name, actual, claimed, 0.1, "depth", {}, unit="m")


def verify_fixed(spec):
    return band("f.fixed", 1.0, 1.0, 0.1, "mass", {"shared_law": FL.law(a=K * 2 - 1)}, unit=UNIT)


def verify_from_claim(spec):
    a = spec["a"]
    return band("f.claim", 1.0, 1.0, 0.1, "x", {"shared_law": build(a=a)}, unit="m")


def verify_builder_must_read_the_claim(spec):
    b = spec["b"]
    return {"shared_law": FL.law(a=1, b=b)}


def verify_not_recorded(spec):
    return FL.law(a=1)


def verify_starred(spec):
    return {"shared_law": build(*spec)}


def verify_spread(spec):
    return {"shared_law": build(**spec)}


def verify_shadowed(spec):
    K = spec["k"]
    return {"shared_law": FL.law(a=K)}


def verify_divided_by_nothing(spec):
    return {"shared_law": FL.law(a=K / 0)}


def verify_two_laws(spec):
    return {"shared_law": FL.law(a=1) if spec else FL.law(a=-K), "again": FL.law(a=1)}


def verify_not_the_builder(spec):
    return {"shared_law": FL.other(a=2)}


def verify_a_law_that_names_no_form(spec):
    return {"shared_law": BL.law(a=1)}


def verify_a_module_that_names_no_form(spec):
    return {"shared_law": NL.law(a=1)}


def verify_minus_a_yes(spec):
    return {"shared_law": FL.law(a=-FLAG)}


def verify_sum(spec):
    return {"shared_law": FL.law(a=K + 0.5)}


def verify_parameter(K):
    return {"shared_law": FL.law(a=K)}


def verify_helper_written_out(spec):
    return _weigh("f.h", 1.0, 1.0, "trip", unit="miles")


def verify_helper_shadowed(spec):
    _weigh = spec["f"]
    return _weigh("f.h", 1.0, 1.0, "ghost", unit="kg")


def verify_helper_keyword_only(spec):
    return _weigh_kw("f.h", 1.0, 1.0, what="volt")


def verify_band_spread(spec):
    return [band(*spec), band("f.s", 1.0, 1.0, 0.1, "kept", {}, unit="kg")]


def verify_helper_default(spec):
    return _weigh("f.h", 1.0, 1.0, "tone")


def verify_helper_given(spec):
    return _weigh("f.h", 1.0, 1.0, "level", unit="dB")


def verify_helper_keyword(spec):
    return _weigh("f.h", 1.0, 1.0, what="mark", unit=UNIT)


def verify_helper_fixed(spec):
    return _weigh_fixed("f.h", 1.0, 1.0)


def verify_helper_what_from_claim(spec):
    return [_weigh("f.h", 1.0, 1.0, spec["w"]), band("f.h", 1.0, 1.0, 0.1, "known", {}, unit="kg")]


def verify_helper_spread(spec):
    return [_weigh(*spec), band("f.h", 1.0, 1.0, 0.1, "kept", {}, unit="kg")]


def verify_two_units(spec):
    return [band("f.t", 1.0, 1.0, 0.1, "len", {}, unit="m"), band("f.t", 1.0, 1.0, 0.1, "len", {}, unit="km"),
            band("f.t", 1.0, 1.0, 0.1, "wide", {}, unit="m")]


def verify_unknown_unit(spec):
    return band("f.u", 1.0, 1.0, 0.1, "odd", {}, unit="furlongs")


def verify_no_unit(spec):
    return band("f.n", 1.0, 1.0, 0.1, "bare", {})


def verify_once_with_and_once_without(spec):
    return [band("f.o", 1.0, 1.0, 0.1, "half", {}, unit="m"), band("f.o", 1.0, 1.0, 0.1, "half", {})]


def verify_default_what(spec):
    return band("f.d", 1.0, 1.0, 0.1, unit="s")


def verify_keyword_what(spec):
    return band("f.k", 1.0, 1.0, 0.1, what="span", unit="mm")


def verify_what_from_claim(spec):
    w = spec["w"]
    return [band("f.w", 1.0, 1.0, 0.1, w, {}, unit="m"), band("f.w", 1.0, 1.0, 0.1, "known", {}, unit="kg")]


def verify_unit_from_claim(spec):
    return band("f.c", 1.0, 1.0, 0.1, "any", {}, unit=spec["unit"])


def verify_bound_only(spec):
    return bound("f.b", 1.0, 2.0, "max", "load", {}, unit="kg")


def verify_written_out(spec):
    return band("f.x", 1.0, 1.0, 0.1, "far", {}, unit="kilometers")
'''


@pytest.fixture()
def fake(tmp_path, monkeypatch):
    written = {"nh_fake_law": FAKE_LAW, "nh_fake_bare": FAKE_BARE, "nh_fake_noform": FAKE_NOFORM, "nh_fake_checks": FAKE_CHECKS}
    for name, text in written.items():
        (tmp_path / (name + ".py")).write_text(text, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setitem(V.VERIFIERS, "fakery", "nh_fake_checks")
    schema._analyse.cache_clear()
    yield schema._analyse("nh_fake_checks")
    for name in written:
        sys.modules.pop(name, None)
    schema._analyse.cache_clear()
    schema._law_index.cache_clear()


def test_the_reader_names_a_law_only_as_far_as_the_source_fixes_it(fake):
    """A third law is found with nothing listing it (a module that names its FORM and builds its record with law()),
    under whatever name the check imported it by."""
    law = {"form": "fake_form", "law": "y = a"}
    assert fake["laws"] == {
        "fixed": [dict(law, a=5)],                                         # arithmetic over what the module binds
        "sum": [dict(law, a=3.5)],
        "from_claim": [dict(law, from_claim=["a"])],
        "shadowed": [dict(law, from_claim=["a"])],                         # the check's own K, not the module's
        "parameter": [dict(law, from_claim=["a"])],                        # a parameter named as the module's K is
        "divided_by_nothing": [dict(law, from_claim=["a"])],
        "minus_a_yes": [dict(law, from_claim=["a"])],                      # a yes is not a number to do sums on
        "two_laws": [dict(law, a=1), dict(law, a=-3)],                     # each once
    }
    # silent, never guessed: the builder had to read what the claim sets; the record is not under shared_law;
    # arguments the source does not spell out; another function of the law's module; a law() whose record names no
    # form; a law() in a module that names no FORM
    assert not {"builder_must_read_the_claim", "not_recorded", "starred", "spread", "not_the_builder",
                "a_law_that_names_no_form", "a_module_that_names_no_form"} & set(fake["laws"])


def test_the_reader_names_a_unit_only_where_every_band_of_that_output_names_one_it_knows(fake):
    assert fake["units"]["hands_on"] == {
        "fixed": {"actual_mass": "kg"}, "from_claim": {"actual_x": "m"},
        "helper_default": {"actual_tone": "Hz"},                           # the helper's own default
        "helper_given": {"actual_level": "dB"}, "helper_keyword": {"actual_mark": "kg"},
        "helper_fixed": {"actual_depth": "m"}, "helper_written_out": {"actual_trip": "mile"},
        "helper_keyword_only": {"actual_volt": "V"},                       # a keyword-only parameter and its default
        "two_units": {"actual_wide": "m"},                                 # `len` is weighed in two units: not listed
        "default_what": {"actual_value": "s"}, "keyword_what": {"actual_span": "mm"},
        "written_out": {"actual_far": "km"},                               # named as the chain names it
    }
    # an unknown unit, none, one band with and one without, a unit only the claim names, a bound (the chain reads
    # no unit from one), a helper's name the check binds to something else; and where the source does not fix WHICH
    # output a band weighs (its name is the claim's, or the call is spread), nothing is said of any output of
    # that check, the one it does name included
    assert not {"unknown_unit", "no_unit", "once_with_and_once_without", "unit_from_claim", "bound_only",
                "helper_shadowed", "what_from_claim", "helper_what_from_claim", "helper_spread",
                "band_spread"} & set(fake["units"]["hands_on"])


def test_a_law_found_this_way_is_answered_by_its_form_under_the_name_its_domain_registered(fake):
    got = schema.by_law("the fake form")
    assert set(got) == {"fake_form"}
    assert {"domain": "fakery", "check": "fixed", "law": "y = a", "a": 5} in got["fake_form"]
    assert set(schema.by_law(domains=["fakery"])) == {"fake_form"}
    assert schema.schema_for("fakery")["laws"]["fixed"] == [{"form": "fake_form", "law": "y = a", "a": 5}]


def test_what_a_claim_sets_is_neither_true_nor_false():
    with pytest.raises(TypeError):
        bool(schema._FROM_CLAIM)
