"""WHEN THE FACTS GIVEN DO NOT FIX THE ANSWER (verifiers.geometry.verify_quadrilateral_area, 2026-12-03).

Three sides fix a triangle; four sides do not fix a quadrilateral. The check answers by what the facts settle: a
fifth fact (corners on one circle, or a diagonal of a convex figure) fixes the area and the claim is judged; without
one, a claim above the limit is false whatever the shape, and a claim within it gets no verdict, with the missing
fact and the proved limit named. A claim within the limit is never confirmed on four sides.

The truth in the generated family comes from COORDINATES and the shoelace formula, never from the formulas the check
uses. Worked case: sides 7, 24, 20, 15; on a circle the area is 234 and the diagonal 25 (triangles 84 and 150).
"""
from __future__ import annotations

import math
import random

import pytest

from concordance_core.audit import audit, extract
from concordance_core.config import EngineConfig
from concordance_core.derivation import _reduce_domain_results, verify_derivation
from concordance_core.schema import validate_steps
from concordance_core.verifiers import geometry as G
from concordance_core.verifiers.base import confirm, error, mismatch, na

BASE = {"quad_a": 7, "quad_b": 24, "quad_c": 20, "quad_d": 15}
NAME = "geometry.quadrilateral_area"


@pytest.fixture(autouse=True)
def _no_memo(monkeypatch):
    monkeypatch.setenv("CONCORDANCE_MEMO", "0")


def check(**more):
    return G.verify_quadrilateral_area(dict(BASE, **more))


def derive(gv):
    r = verify_derivation([{"id": "a", "domain": "geometry", "spec": {"GEOM_VERIFY": gv}}])
    return r, r["trail"][0]


# ── the generated family: truth by coordinates ──────────────────────────────────────────────────────────────────
def _shoelace(pts):
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))


def _dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _cross(o, p, q):
    return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])


def _convex(pts):
    turns = [_cross(pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4]) for i in range(4)]
    return all(t > 0 for t in turns) or all(t < 0 for t in turns)


def _roomy(pts, r):
    return min(_dist(pts[i], pts[(i + 1) % 4]) for i in range(4)) > 0.05 * r and abs(_shoelace(pts)) > 0.05 * r * r


def _family(kind, n, seed):
    """`cyclic`: four corners in order on a circle. `convex`: one of those pushed off the circle, still convex.
    `inward`: a triangle with a fourth corner inside it, so the figure bends inward there."""
    rng, out = random.Random(seed), []
    while len(out) < n:
        r = rng.uniform(0.5, 40)
        if kind == "inward":
            tri = [(r * math.cos(t), r * math.sin(t)) for t in sorted(rng.uniform(0, 2 * math.pi) for _ in range(3))]
            u, v = rng.uniform(0.15, 0.5), rng.uniform(0.15, 0.5)
            w = 1 - u - v
            pts = tri + [(u * tri[0][0] + v * tri[1][0] + w * tri[2][0], u * tri[0][1] + v * tri[1][1] + w * tri[2][1])]
            k = rng.randrange(4)
            pts = pts[k:] + pts[:k]
            if _roomy(pts, r) and not _convex(pts):
                out.append(pts)
            continue
        pts = [(r * math.cos(t), r * math.sin(t)) for t in sorted(rng.uniform(0, 2 * math.pi) for _ in range(4))]
        if kind == "convex":
            k, f = rng.randrange(4), rng.choice([rng.uniform(0.55, 0.9), rng.uniform(1.1, 1.8)])
            pts[k] = (pts[k][0] * f, pts[k][1] * f)
        if _roomy(pts, r) and _convex(pts):
            out.append(pts)
    return out


def _facts(pts):
    a, b, c, d = (_dist(pts[i], pts[(i + 1) % 4]) for i in range(4))
    return {"quad_a": a, "quad_b": b, "quad_c": c, "quad_d": d}, abs(_shoelace(pts)), _dist(pts[0], pts[2])


SHAPES = [(kind, pts) for kind in ("cyclic", "convex", "inward") for pts in _family(kind, 60, 20261203)]


def test_the_family_is_what_it_says():
    assert [k for k, _ in SHAPES].count("inward") == 60 and len(SHAPES) == 180
    assert all(_convex(p) == (k != "inward") for k, p in SHAPES)


# ── the limit: no shape with these sides has more ────────────────────────────────────────────────────────────────
def test_no_shape_in_the_family_has_more_area_than_the_limit():
    for _kind, pts in SHAPES:
        sides, area, _p = _facts(pts)
        limit = G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area)).data["largest_area"]
        assert area <= limit * (1 + 1e-9)


def test_the_limit_is_reached_on_a_circle_and_only_there():
    for kind, pts in SHAPES:
        sides, area, _p = _facts(pts)
        limit = G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area)).data["largest_area"]
        assert (abs(area - limit) <= 1e-9 * limit) == (kind == "cyclic")


# ── four sides: a limit, never a confirmation ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("share", [1.0, 0.999, 0.5, 1e-6], ids=["the limit", "just under", "half", "a sliver"])
def test_four_sides_never_confirm_a_claim_within_the_limit(share):
    for _kind, pts in SHAPES:
        sides, area, _p = _facts(pts)
        limit = G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area)).data["largest_area"]
        for claim in (area, limit * share):
            r = G.verify_quadrilateral_area(dict(sides, claimed_quad_area=claim))
            assert r.status == "NOT_APPLICABLE", (sides, claim, r.detail)
            assert r.data["limit"]["at_most"] == limit and r.data["limit"]["above"] == 0.0 and "band" not in r.data


@pytest.mark.parametrize("over", [1.00001, 1.02, 3.0])
def test_four_sides_refute_a_claim_above_the_limit_whatever_the_shape(over):
    for _kind, pts in SHAPES:
        sides, area, _p = _facts(pts)
        limit = G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area)).data["largest_area"]
        r = G.verify_quadrilateral_area(dict(sides, claimed_quad_area=limit * over))
        assert r.status == "MISMATCH" and "false whatever the shape" in r.detail
        assert r.data["band"]["high"] == limit and r.data["band"]["kind"] == "max" and not r.data["band"]["inside"]


def test_the_worked_case_on_four_sides():
    r = check(claimed_quad_area=200)
    assert r.status == "NOT_APPLICABLE" and r.name == NAME
    assert r.data["largest_area"] == pytest.approx(234.0, rel=1e-12)
    assert r.data["need"] == "quad_cyclic, or quad_diagonal with quad_convex"
    assert r.data["limit"] == {"what": "area", "above": 0.0, "at_most": r.data["largest_area"],
                               "reached": "with the corners on one circle",
                               "holds_for": "every quadrilateral with these four sides in this order"}
    assert r.detail == ("four sides do not fix a quadrilateral. Missing: quad_cyclic, or quad_diagonal with "
                        "quad_convex. The area is above 0 and at most 234 (with the corners on one circle); claimed "
                        "200 is within that: neither confirmed nor refuted")
    assert check(claimed_quad_area=234).status == "NOT_APPLICABLE"          # true only if it is on a circle
    assert check(claimed_quad_area=234.0001).status == "NOT_APPLICABLE"     # inside the limit's own rounding
    over = check(claimed_quad_area=240)
    assert over.status == "MISMATCH"
    assert over.detail == ("claimed area 240 is above 234, the largest any quadrilateral with these sides has (with "
                           "the corners on one circle): false whatever the shape")


@pytest.mark.parametrize("claim", [0, -1, -234, float("inf"), float("-inf"), float("nan")])
def test_an_area_that_is_not_above_zero_and_finite_is_false_on_any_facts(claim):
    assert check(claimed_quad_area=claim).status == "MISMATCH"
    assert check(claimed_quad_area=claim, quad_cyclic=True).status == "MISMATCH"
    assert check(claimed_quad_area=claim, quad_diagonal=25).status == "MISMATCH"
    assert check(claimed_quad_area=claim, quad_diagonal=25, quad_convex=True).status == "MISMATCH"


# ── the fifth fact fixes it ──────────────────────────────────────────────────────────────────────────────────────
def test_corners_on_one_circle_fix_the_area():
    assert check(claimed_quad_area=234, quad_cyclic=True).status == "CONFIRMED"
    r = check(claimed_quad_area=230, quad_cyclic=True)
    assert r.status == "MISMATCH" and r.data["counterexample"]["recomputed"] == pytest.approx(234.0)
    assert check(claimed_quad_area=234, quad_cyclic="true").status == "CONFIRMED"      # read by THE RULE
    assert check(claimed_quad_area=234, quad_cyclic=True, quad_diagonal=25).status == "CONFIRMED"
    for kind, pts in SHAPES:
        if kind != "cyclic":
            continue
        sides, area, p = _facts(pts)
        assert G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area, quad_cyclic=True)).status == "CONFIRMED"
        assert G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area, quad_cyclic=True,
                                                quad_diagonal=p)).status == "CONFIRMED"
        for off in (0.9, 0.97, 1.03, 1.1):
            assert G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area * off,
                                                    quad_cyclic=True)).status == "MISMATCH"


def test_a_diagonal_of_a_convex_figure_fixes_the_area():
    r = check(claimed_quad_area=234, quad_diagonal=25, quad_convex=True)
    assert r.status == "CONFIRMED" and r.data["fixed_by"] == "quad_diagonal and quad_convex"
    assert check(claimed_quad_area=200, quad_diagonal=25, quad_convex=True).status == "MISMATCH"
    # another flex of the same four sides: diagonal 24, triangles (7, 24, 24) and (20, 15, 24), by Heron
    other = math.sqrt(27.5 * 20.5 * 3.5 * 3.5) + math.sqrt(29.5 * 9.5 * 14.5 * 5.5)
    assert 232 < other < 233
    assert check(claimed_quad_area=other, quad_diagonal=24, quad_convex=True).status == "CONFIRMED"
    assert check(claimed_quad_area=234, quad_diagonal=24, quad_convex=True).status == "MISMATCH"
    for kind, pts in SHAPES:
        if kind == "inward":
            continue
        sides, area, p = _facts(pts)
        fixed = dict(sides, quad_diagonal=p, quad_convex=True)
        assert G.verify_quadrilateral_area(dict(fixed, claimed_quad_area=area)).status == "CONFIRMED"
        for off in (0.9, 0.97, 1.03, 1.1):
            assert G.verify_quadrilateral_area(dict(fixed, claimed_quad_area=area * off)).status == "MISMATCH"


# ── one diagonal leaves one figure or two ────────────────────────────────────────────────────────────────────────
# Second worked case: sides 17, 17, 10, 10 with the diagonal 16 between the two unequal corners. The triangles
# (17, 17, 16) and (10, 10, 16) have areas 120 and 48. Either side of the diagonal they make a kite, area 168, other
# diagonal 15 + 6 = 21. On the same side they make a dart, area 72, other diagonal 15 - 6 = 9.
KITE = {"quad_a": 17, "quad_b": 17, "quad_c": 10, "quad_d": 10}


def kite(**more):
    return G.verify_quadrilateral_area(dict(KITE, **more))


def _crosses(p1, p2, p3, p4):
    return _cross(p3, p4, p1) * _cross(p3, p4, p2) < 0 and _cross(p1, p2, p3) * _cross(p1, p2, p4) < 0


def _swapped(need):
    return need.replace("quad_diagonal_2", "@").replace("quad_diagonal", "quad_diagonal_2").replace("@", "quad_diagonal")


def _figures(a, b, c, d, p):
    """Every quadrilateral with sides a, b, c, d in order and the diagonal p from the a-d corner, built from
    COORDINATES: the far corners are where two circles cross, and a figure whose sides cross is not one."""
    xb, xd = (a * a + p * p - b * b) / (2 * p), (d * d + p * p - c * c) / (2 * p)
    yb, yd = math.sqrt(max(0.0, a * a - xb * xb)), math.sqrt(max(0.0, d * d - xd * xd))
    out = []
    for y in (-yd, yd):
        pts = [(0.0, 0.0), (xb, yb), (p, 0.0), (xd, y)]
        if not _crosses(pts[0], pts[1], pts[2], pts[3]) and not _crosses(pts[1], pts[2], pts[3], pts[0]):
            out.append(pts)
    return out


def test_one_diagonal_leaves_one_figure_or_two():
    assert kite(claimed_quad_area=170, quad_cyclic=True).status == "CONFIRMED"          # the limit on four sides
    for claim in (168, 72):
        r = kite(claimed_quad_area=claim, quad_diagonal=16)
        assert r.status == "NOT_APPLICABLE" and r.data["need"] == "quad_convex, or quad_diagonal_2"
        assert r.data["limit"]["one_of"] == pytest.approx([72.0, 168.0]) and r.data["limit"]["at_most"] == pytest.approx(168.0)
        assert r.data["limit"]["reached"] == "with the diagonal inside the figure"
        assert r.data["limit"]["holds_for"].endswith("and this diagonal") and "band" not in r.data
    assert kite(claimed_quad_area=168, quad_diagonal=16).detail == (
        "four sides and a diagonal leave two figures (the triangles added, or one taken from the other). Missing: "
        "quad_convex, or quad_diagonal_2. The area is 168 or 72; claimed 168 is one of them: neither confirmed nor refuted")
    # the first worked case has ONE figure on its diagonal 25: on the same side its sides cross
    one = check(claimed_quad_area=234, quad_diagonal=25)
    assert one.status == "CONFIRMED" and one.data["fixed_by"] == "quad_diagonal"
    assert check(claimed_quad_area=200, quad_diagonal=25).status == "MISMATCH"
    # and one on diagonal 20, which bends inward: the two triangles added, 201.44, under the circle's 234
    both = math.sqrt(25.5 * 18.5 * 1.5 * 5.5) + math.sqrt(27.5 * 7.5 * 12.5 * 7.5)
    assert both < 202 and check(claimed_quad_area=both).status == "NOT_APPLICABLE"
    bent = check(claimed_quad_area=both, quad_diagonal=20)
    assert bent.status == "CONFIRMED" and bent.data["fixed_by"] == "quad_diagonal"
    assert check(claimed_quad_area=both, quad_diagonal=20, quad_convex=False).data["fixed_by"] == "quad_diagonal and quad_convex"
    assert check(claimed_quad_area=150, quad_diagonal=20).status == "MISMATCH"
    assert check(claimed_quad_area=230, quad_diagonal=20).status == "MISMATCH"


def test_with_two_figures_a_claim_that_is_neither_area_is_false():
    r = kite(claimed_quad_area=100, quad_diagonal=16)
    assert r.status == "MISMATCH" and r.data["one_of"] == pytest.approx([72.0, 168.0])
    assert r.detail == ("claimed area 100 is neither 168 nor 72, the only areas a quadrilateral with these sides and this "
                        "diagonal has (the two triangles added, or one taken from the other): false whatever the shape")
    over = kite(claimed_quad_area=169, quad_diagonal=16)
    assert over.status == "MISMATCH" and over.data["band"]["high"] == pytest.approx(168.0)
    assert over.detail == ("claimed area 169 is above 168, the largest any quadrilateral with these sides and this "
                           "diagonal has (with the diagonal inside the figure): false whatever the shape")
    assert kite(claimed_quad_area=169).status == "NOT_APPLICABLE"                        # under the circle's 170
    for claim in (71.99, 72.01, 167.99, 1e-9):
        assert kite(claimed_quad_area=claim, quad_diagonal=16).status == "MISMATCH", claim
    for claim in (72 * (1 + 5e-7), 168 * (1 - 5e-7)):                                    # inside each one's own rounding
        assert kite(claimed_quad_area=claim, quad_diagonal=16).status == "NOT_APPLICABLE", claim


def test_convexity_or_the_other_diagonal_picks_between_two_figures():
    for facts, area in (({"quad_convex": True}, 168), ({"quad_convex": False}, 72),
                        ({"quad_diagonal_2": 21}, 168), ({"quad_diagonal_2": 9}, 72),
                        ({"quad_diagonal_2": 21, "quad_convex": True}, 168), ({"quad_diagonal_2": 9, "quad_convex": False}, 72)):
        r = kite(claimed_quad_area=area, quad_diagonal=16, **facts)
        assert r.status == "CONFIRMED", facts
        assert r.data["fixed_by"] == ("quad_diagonal and quad_diagonal_2" if "quad_diagonal_2" in facts
                                      else "quad_diagonal and quad_convex")
        assert kite(claimed_quad_area=240 - area, quad_diagonal=16, **facts).status == "MISMATCH"   # the other figure's


def test_the_other_diagonal_alone_is_the_same_figure_read_from_the_next_corner():
    # the kite's other diagonal cuts it into two equal triangles: on the same side they lie on each other, so one figure
    r = kite(claimed_quad_area=168, quad_diagonal_2=21)
    assert r.status == "CONFIRMED" and r.data["fixed_by"] == "quad_diagonal_2" and r.data["sides"] == [17.0, 17.0, 10.0, 10.0]
    assert kite(claimed_quad_area=72, quad_diagonal_2=9).status == "CONFIRMED"
    assert kite(claimed_quad_area=72, quad_diagonal_2=9, quad_convex=False).data["fixed_by"] == "quad_diagonal_2 and quad_convex"
    assert kite(claimed_quad_area=168, quad_diagonal_2=9).status == "MISMATCH"
    for _kind, pts in SHAPES:
        sides, area, _p = _facts(pts)
        a, b, c, d = (sides[k] for k in ("quad_a", "quad_b", "quad_c", "quad_d"))
        q = _dist(pts[1], pts[3])
        turned = {"quad_a": b, "quad_b": c, "quad_c": d, "quad_d": a}
        for claim in (area, area * 0.9):
            here = G.verify_quadrilateral_area(dict(sides, quad_diagonal_2=q, claimed_quad_area=claim))
            there = G.verify_quadrilateral_area(dict(turned, quad_diagonal=q, claimed_quad_area=claim))
            assert here.status == there.status and here.data.get("limit", {}).get("one_of") == there.data.get("limit", {}).get("one_of")
            assert here.data.get("need") == (_swapped(there.data["need"]) if "need" in there.data else None)
            assert here.data["sides"] == [a, b, c, d]                         # reported in the order they were sent


def test_one_diagonal_answers_as_the_figures_built_from_coordinates_allow():
    ones = twos = 0
    for _kind, pts in SHAPES:
        sides, area, p = _facts(pts)
        a, b, c, d = (sides[k] for k in ("quad_a", "quad_b", "quad_c", "quad_d"))
        areas = sorted(abs(_shoelace(f)) for f in _figures(a, b, c, d, p))
        assert any(abs(x - area) <= 1e-9 * area for x in areas)             # the shape itself is among them
        sent = dict(sides, quad_diagonal=p)
        if len(areas) == 1:
            ones += 1
            assert G.verify_quadrilateral_area(dict(sent, claimed_quad_area=area)).status == "CONFIRMED"
            for off in (0.9, 0.97, 1.03, 1.1):
                assert G.verify_quadrilateral_area(dict(sent, claimed_quad_area=area * off)).status == "MISMATCH"
            continue
        twos += 1
        for claim in areas:
            r = G.verify_quadrilateral_area(dict(sent, claimed_quad_area=claim))
            assert r.status == "NOT_APPLICABLE" and r.data["limit"]["one_of"] == pytest.approx(areas, rel=1e-9)
        for claim in ((areas[0] + areas[1]) / 2, areas[0] * 0.9, areas[1] * 1.05):
            assert G.verify_quadrilateral_area(dict(sent, claimed_quad_area=claim)).status == "MISMATCH"
        figs = _figures(a, b, c, d, p)
        by_convexity = len({_convex(f) for f in figs}) == 2                  # two figures both bent inward: it cannot pick
        for f in figs:                                                       # each fact that picks, for each figure
            picks = [{"quad_diagonal_2": _dist(f[1], f[3])}] + ([{"quad_convex": _convex(f)}] if by_convexity else [])
            for pick in picks:
                assert G.verify_quadrilateral_area(dict(sent, claimed_quad_area=abs(_shoelace(f)), **pick)).status == "CONFIRMED"
        named = G.verify_quadrilateral_area(dict(sent, claimed_quad_area=areas[0])).data["need"]
        assert named == ("quad_convex, or quad_diagonal_2" if by_convexity else "quad_diagonal_2")
    assert ones >= 40 and twos >= 40                                          # the family has both kinds, in number


def test_both_diagonals_fix_every_figure_bent_inward_or_not():
    for _kind, pts in SHAPES:
        sides, area, p = _facts(pts)
        sent = dict(sides, quad_diagonal=p, quad_diagonal_2=_dist(pts[1], pts[3]))
        r = G.verify_quadrilateral_area(dict(sent, claimed_quad_area=area))
        assert r.status == "CONFIRMED" and r.data["fixed_by"] == "quad_diagonal and quad_diagonal_2"
        assert G.verify_quadrilateral_area(dict(sent, claimed_quad_area=area, quad_convex=_convex(pts))).status == "CONFIRMED"
        assert G.verify_quadrilateral_area(dict(sent, claimed_quad_area=area, quad_convex=not _convex(pts))).status == "ERROR"
        for off in (0.9, 0.97, 1.03, 1.1):
            assert G.verify_quadrilateral_area(dict(sent, claimed_quad_area=area * off)).status == "MISMATCH"
        # the same area by the formula that needs no placing: K = sqrt(4 p^2 q^2 - (a^2 - b^2 + c^2 - d^2)^2) / 4
        a, b, c, d = (sides[k] for k in ("quad_a", "quad_b", "quad_c", "quad_d"))
        q = sent["quad_diagonal_2"]
        assert math.sqrt(4 * p * p * q * q - (a * a - b * b + c * c - d * d) ** 2) / 4 == pytest.approx(area, rel=1e-9)


def test_following_the_named_fact_reaches_a_verdict_for_every_shape():
    for kind, pts in SHAPES:
        sides, area, p = _facts(pts)
        truth = {"quad_cyclic": kind == "cyclic", "quad_diagonal": p, "quad_diagonal_2": _dist(pts[1], pts[3]),
                 "quad_convex": _convex(pts)}
        for claim, want in ((area, "CONFIRMED"), (area * 0.9, "MISMATCH")):
            sent = dict(sides, claimed_quad_area=claim)
            for _round in range(4):
                r = G.verify_quadrilateral_area(sent)
                if r.status != "NOT_APPLICABLE":
                    break
                named = [k for k in truth if k in r.data["need"].replace(",", " ").split() and k not in sent]
                assert named, (kind, r.data["need"], sorted(sent))          # every decline names a fact not yet sent
                sent.update({k: truth[k] for k in named})
            assert r.status == want, (kind, r.status, r.detail)


def test_a_figure_stated_not_convex_is_told_which_diagonals_to_send():
    r = check(claimed_quad_area=100, quad_convex=False)
    assert r.status == "NOT_APPLICABLE" and r.data["need"] == "quad_diagonal with quad_diagonal_2"
    assert r.data["framing_question"] == "What are the two diagonals?"
    assert r.data["limit"]["at_most"] == pytest.approx(234.0)
    assert r.data["limit"]["reached"] == "only with the corners on one circle, so by no figure that is not convex"
    assert check(claimed_quad_area=100, quad_convex=False, quad_cyclic=False).data["need"] == "quad_diagonal with quad_diagonal_2"
    assert check(claimed_quad_area=240, quad_convex=False).status == "MISMATCH"       # the limit still refutes
    assert kite(claimed_quad_area=72, quad_diagonal=16, quad_convex=False).status == "CONFIRMED"


def test_the_missing_fact_named_is_one_the_caller_has_not_sent():
    assert check(claimed_quad_area=100).data["need"] == "quad_cyclic, or quad_diagonal with quad_convex"
    assert check(claimed_quad_area=100, quad_cyclic=False).data["need"] == "quad_diagonal with quad_convex"
    assert check(claimed_quad_area=100, quad_convex=True).data["need"] == "quad_cyclic, or quad_diagonal"
    assert check(claimed_quad_area=100, quad_cyclic=False, quad_convex=True).data["need"] == "quad_diagonal"
    assert kite(claimed_quad_area=72, quad_diagonal=16).data["need"] == "quad_convex, or quad_diagonal_2"
    assert kite(claimed_quad_area=72, quad_diagonal=16, quad_cyclic=False).data["need"] == "quad_convex, or quad_diagonal_2"
    asks = {r.data["framing_question"] for r in (
        check(claimed_quad_area=100), check(claimed_quad_area=100, quad_cyclic=False),
        check(claimed_quad_area=100, quad_convex=True), check(claimed_quad_area=100, quad_convex=False),
        kite(claimed_quad_area=72, quad_diagonal=16))}
    assert len(asks) == 5 and all(a[0].isupper() and a.endswith("?") for a in asks)
    assert not any("? If not: W" in a for a in asks)


# Third worked case, two figures that BOTH bend inward. Corners (0, 0), (-1, 1), (8, 0) and (-4, -2) or (-4, 2): the
# diagonal 8 lies along the axis, the triangles on it have areas 4 and 8, and the corner at the origin is past a
# straight line either way. Added: 12, other diagonal sqrt(18). One taken from the other: 4, other diagonal sqrt(10).
BENT_TWICE = {"quad_a": math.sqrt(2), "quad_b": math.sqrt(82), "quad_c": math.sqrt(148), "quad_d": math.sqrt(20),
              "quad_diagonal": 8}


def test_when_both_figures_bend_inward_only_the_other_diagonal_is_named():
    for claim in (12, 4):
        for more in ({}, {"quad_convex": False}):
            r = G.verify_quadrilateral_area(dict(BENT_TWICE, claimed_quad_area=claim, **more))
            assert r.status == "NOT_APPLICABLE" and r.data["need"] == "quad_diagonal_2"
            assert r.data["framing_question"] == "What is the other diagonal, from the a-b corner to the c-d corner?"
            assert r.data["limit"]["one_of"] == pytest.approx([4.0, 12.0])
    assert G.verify_quadrilateral_area(dict(BENT_TWICE, claimed_quad_area=12, quad_convex=True)).status == "ERROR"
    assert G.verify_quadrilateral_area(dict(BENT_TWICE, claimed_quad_area=12, quad_diagonal_2=math.sqrt(18))).status == "CONFIRMED"
    assert G.verify_quadrilateral_area(dict(BENT_TWICE, claimed_quad_area=4, quad_diagonal_2=math.sqrt(10))).status == "CONFIRMED"
    assert G.verify_quadrilateral_area(dict(BENT_TWICE, claimed_quad_area=4, quad_diagonal_2=math.sqrt(18))).status == "MISMATCH"
    # sent the other way round: the diagonal that is there is quad_diagonal_2, so quad_diagonal is the one named
    turned = {"quad_a": math.sqrt(20), "quad_b": math.sqrt(2), "quad_c": math.sqrt(82), "quad_d": math.sqrt(148)}
    r = G.verify_quadrilateral_area(dict(turned, quad_diagonal_2=8, claimed_quad_area=12))
    assert r.data["need"] == "quad_diagonal"
    assert r.data["framing_question"] == "What is the other diagonal, from the a-d corner to the b-c corner?"


def test_every_example_sent_back_is_a_true_packet_that_shows_a_fact_asked_for():
    for r in (check(claimed_quad_area=100), check(claimed_quad_area=100, quad_convex=True),
              check(claimed_quad_area=100, quad_convex=False), kite(claimed_quad_area=72, quad_diagonal=16),
              G.verify_quadrilateral_area(dict(BENT_TWICE, claimed_quad_area=12))):
        sent = r.data["example"]
        assert G.verify_quadrilateral_area(sent).status == "CONFIRMED"
        ways = [way.split(" with ") for way in r.data["need"].split(", or ")]
        assert any(all(k in sent for k in way) for way in ways), (r.data["need"], sent)
    assert check(claimed_quad_area=100, quad_convex=False).data["example"]["quad_diagonal_2"] == 20
    assert G.verify_quadrilateral_area(dict(BENT_TWICE, claimed_quad_area=12)).data["example"]["quad_diagonal_2"] == 20
    assert "quad_diagonal_2" not in check(claimed_quad_area=100).data["example"]


# ── facts that cannot be, or contradict each other: an error, never a verdict ────────────────────────────────────
@pytest.mark.parametrize("more", [
    {"quad_a": "seven"}, {"quad_b": None}, {"quad_c": [20]}, {"claimed_quad_area": "big"}, {"quad_diagonal": "long"},
    {"quad_a": 0}, {"quad_b": -24}, {"quad_c": float("inf")}, {"quad_d": float("nan")}, {"quad_diagonal": 0},
    {"quad_diagonal": -25}, {"quad_diagonal": float("inf")},
    {"quad_a": 59}, {"quad_a": 60}, {"quad_d": 51.0},                    # one side as long as the other three
    {"quad_a": 59 - 1e-8},                                               # too thin to compute
    {"quad_a": 10 ** 400}, {"quad_diagonal": 10 ** 400}, {"claimed_quad_area": 10 ** 400},
    {"quad_diagonal": 10},                                               # closes on 20 and 15, not on 7 and 24
    {"quad_a": 10, "quad_b": 10, "quad_c": 3, "quad_d": 2, "quad_diagonal": 6},    # closes on 10 and 10, not on 3 and 2
    {"quad_a": 1e200, "quad_b": 1e200, "quad_c": 1e200, "quad_d": 1e200},
    {"quad_a": 1e-200, "quad_b": 1e-200, "quad_c": 1e-200, "quad_d": 1e-200},
    {"quad_cyclic": 1}, {"quad_cyclic": "maybe"}, {"quad_convex": 0}, {"quad_convex": "convex"},
    {"quad_cyclic": True, "quad_convex": False},
    {"quad_cyclic": True, "quad_diagonal": 20}, {"quad_cyclic": True, "quad_diagonal": 25.001},
    {"quad_cyclic": True, "quad_diagonal": 31}, {"quad_cyclic": True, "quad_diagonal": float("nan")},
    {"quad_diagonal": 31}, {"quad_diagonal": 35}, {"quad_diagonal": 17}, {"quad_diagonal": 5}, {"quad_diagonal": 4.9},
    {"quad_diagonal": 31, "quad_convex": True}, {"quad_diagonal": 4, "quad_convex": False},
    {"quad_diagonal_2": "long"}, {"quad_diagonal_2": [20]}, {"quad_diagonal_2": 0}, {"quad_diagonal_2": -20},
    {"quad_diagonal_2": float("inf")}, {"quad_diagonal_2": float("nan")}, {"quad_diagonal_2": 10 ** 400},
    {"quad_diagonal_2": 2}, {"quad_diagonal_2": 45},                     # closes no triangle with 24 and 20, or 15 and 7
    {"quad_diagonal": 25, "quad_diagonal_2": 0}, {"quad_diagonal": 25, "quad_diagonal_2": float("nan")},
    {"quad_diagonal": 25, "quad_diagonal_2": float("inf")}, {"quad_diagonal": 25, "quad_diagonal_2": -20},
    {"quad_diagonal": 25, "quad_diagonal_2": 15}, {"quad_diagonal": 25, "quad_diagonal_2": 8.8},
    {"quad_diagonal": 25, "quad_diagonal_2": 20.001}, {"quad_diagonal": 25, "quad_diagonal_2": 19.999},
    {"quad_diagonal": 25, "quad_convex": False}, {"quad_diagonal": 25, "quad_diagonal_2": 20, "quad_convex": False},
    {"quad_diagonal": 20, "quad_convex": True},
    {"quad_cyclic": True, "quad_diagonal_2": 25}, {"quad_cyclic": True, "quad_diagonal": 25, "quad_diagonal_2": 21},
], ids=repr)
def test_bad_or_contradicting_facts_are_an_error(more):
    for claim in (234, 100, 240, -1):
        spec = dict(BASE, claimed_quad_area=claim)
        spec.update(more)
        assert G.verify_quadrilateral_area(spec).status == "ERROR", spec


def test_a_convex_figure_the_lengths_forbid_is_an_error():
    # the control: a thin kite, sides 10, 2, 2, 10 with the diagonal 11.9 along its axis, IS convex and is judged
    kite = {"quad_a": 10, "quad_b": 2, "quad_c": 2, "quad_d": 10, "quad_diagonal": 11.9, "quad_convex": True}
    half = math.sqrt(11.95 * 1.95 * 9.95 * 0.05)
    assert G.verify_quadrilateral_area(dict(kite, claimed_quad_area=2 * half)).status == "CONFIRMED"
    # sides 7, 24, 20, 15 with the diagonal 20: the angles the two triangles make at the a-d corner add to 185 degrees
    assert math.degrees(math.acos((49 + 400 - 576) / 280.0) + math.acos((225 + 400 - 400) / 600.0)) > 184
    assert check(claimed_quad_area=201.4, quad_diagonal=20, quad_convex=True).status == "ERROR"
    bent = {"quad_a": 2, "quad_b": 10, "quad_c": 10, "quad_d": 2.5, "quad_diagonal": 9.0}
    at_corner = math.acos((4 + 81 - 100) / 36.0) + math.acos((6.25 + 81 - 100) / 45.0)
    assert at_corner > math.pi
    r = G.verify_quadrilateral_area(dict(bent, claimed_quad_area=10, quad_convex=True))
    assert r.status == "ERROR" and "bends inward" in r.detail
    # without the word convex it is the one figure these lengths make, and it is judged: the two triangles added
    area = math.sqrt(10.5 * 8.5 * 0.5 * 1.5) + math.sqrt(10.75 * 0.75 * 8.25 * 1.75)
    assert 18.9 < area < 19.0
    assert G.verify_quadrilateral_area(dict(bent, claimed_quad_area=area)).status == "CONFIRMED"
    assert G.verify_quadrilateral_area(dict(bent, claimed_quad_area=area, quad_convex=False)).status == "CONFIRMED"
    assert G.verify_quadrilateral_area(dict(bent, claimed_quad_area=10)).status == "MISMATCH"
    # the same figure named from the other end, so the bend is at the b-c corner
    other_end = {"quad_a": 10, "quad_b": 2, "quad_c": 2.5, "quad_d": 10, "quad_diagonal": 9.0}
    r = G.verify_quadrilateral_area(dict(other_end, claimed_quad_area=10, quad_convex=True))
    assert r.status == "ERROR" and "bends inward" in r.detail
    assert G.verify_quadrilateral_area(dict(other_end, claimed_quad_area=area)).status == "CONFIRMED"
    assert G.verify_quadrilateral_area(dict(other_end, claimed_quad_area=10)).status == "MISMATCH"


def test_a_figure_the_lengths_make_convex_cannot_be_stated_not_convex():
    r = check(claimed_quad_area=234, quad_diagonal=25, quad_convex=False)
    assert r.status == "ERROR"
    assert r.detail == "quad_convex contradicts the lengths: with these sides and this diagonal the figure is convex"
    r = kite(claimed_quad_area=168, quad_diagonal=16, quad_diagonal_2=21, quad_convex=False)
    assert r.status == "ERROR" and r.detail.endswith("with these sides and these diagonals the figure is convex")
    r = kite(claimed_quad_area=72, quad_diagonal=16, quad_diagonal_2=9, quad_convex=True)
    assert r.status == "ERROR" and r.detail.endswith("with these sides and these diagonals the figure bends inward")
    assert kite(claimed_quad_area=72, quad_diagonal_2=9, quad_convex=True).status == "ERROR"


def test_six_lengths_that_make_no_figure_are_an_error():
    r = check(claimed_quad_area=234, quad_diagonal=25, quad_diagonal_2=15)
    assert r.status == "ERROR"
    assert r.detail == ("no plane figure has these six lengths: with these sides and one diagonal of 25 the other is "
                        "20 or 8.8, not 15")
    # 8.8 is the length when both triangles lie on the same side of the diagonal 25, and there two sides cross
    r = check(claimed_quad_area=234, quad_diagonal=25, quad_diagonal_2=8.8)
    assert r.status == "ERROR" and "two sides cross" in r.detail
    assert check(claimed_quad_area=234, quad_diagonal=25, quad_diagonal_2=20).status == "CONFIRMED"
    assert check(claimed_quad_area=234, quad_diagonal=25, quad_diagonal_2=20.00001).status == "CONFIRMED"   # its own rounding
    assert check(claimed_quad_area=234, quad_diagonal=25, quad_diagonal_2=20.001).status == "ERROR"
    assert kite(claimed_quad_area=168, quad_diagonal=16, quad_diagonal_2=15).status == "ERROR"
    # a figure so thin that the second diagonal fits both placements: refused, not guessed
    thin = {"quad_a": 7, "quad_b": 24, "quad_c": 10, "quad_d": 15 + 1e-11, "quad_diagonal": 25,
            "quad_diagonal_2": math.hypot(15 - 1.96, 6.72)}
    r = G.verify_quadrilateral_area(dict(thin, claimed_quad_area=84))
    assert r.status == "ERROR" and "too thin for the second diagonal" in r.detail


def test_a_triangle_whose_area_cannot_be_computed_is_an_error_never_a_figure():
    """The four sides can pass every test on their own while the diagonal cuts off a triangle whose area the
    arithmetic loses: one so thin it comes to nothing, or one so large it overflows. With that triangle counted as
    nothing the other triangle's area would be confirmed as the whole figure's, so each is refused."""
    refused = "make a triangle too thin, too large or too small for its area to be computed"
    small = {"quad_a": 1e-80, "quad_b": 1e-80, "quad_c": 1e-79, "quad_d": 1e-79,
             "quad_diagonal": math.nextafter(2e-80, 0)}
    other = G._triangle_area(1e-79, 1e-79, small["quad_diagonal"])
    assert G._triangle_area(1e-80, 1e-80, small["quad_diagonal"]) == 0 < other      # the case is the one meant
    for claim in (other, 1e-159, 1.0):
        r = G.verify_quadrilateral_area(dict(small, claimed_quad_area=claim))
        assert r.status == "ERROR" and refused in r.detail, (claim, r.status, r.detail)
    large = {"quad_a": 1e77, "quad_b": 1e77, "quad_c": 1e77, "quad_d": 1e77, "quad_diagonal": 1.5e77}
    assert math.isinf(G._triangle_area(1e77, 1e77, 1.5e77))
    for claim in (1e154, 1.0):
        r = G.verify_quadrilateral_area(dict(large, claimed_quad_area=claim))
        assert r.status == "ERROR" and refused in r.detail, (claim, r.status, r.detail)
    # one step in from each, the same facts are judged
    assert G.verify_quadrilateral_area({"quad_a": 1e76, "quad_b": 1e76, "quad_c": 1e76, "quad_d": 1e76,
                                        "quad_diagonal": 1.5e76, "claimed_quad_area": 1.0}).status == "MISMATCH"


def test_on_one_circle_both_diagonals_are_checked():
    assert check(claimed_quad_area=234, quad_cyclic=True, quad_diagonal=25, quad_diagonal_2=20).status == "CONFIRMED"
    assert check(claimed_quad_area=234, quad_cyclic=True, quad_diagonal_2=20).status == "CONFIRMED"
    r = check(claimed_quad_area=234, quad_cyclic=True, quad_diagonal_2=25)
    assert r.status == "ERROR" and "quad_cyclic and quad_diagonal_2 contradict each other: on one circle that diagonal is 20, not 25" in r.detail
    r = check(claimed_quad_area=234, quad_cyclic=True, quad_diagonal=25, quad_diagonal_2=21)
    assert r.status == "ERROR" and "quad_diagonal_2" in r.detail and "is 20, not 21" in r.detail
    r = check(claimed_quad_area=234, quad_cyclic=True, quad_diagonal=24, quad_diagonal_2=20)
    assert r.status == "ERROR" and "quad_cyclic and quad_diagonal contradict" in r.detail and "is 25, not 24" in r.detail
    for kind, pts in SHAPES:
        if kind == "cyclic":
            sides, area, p = _facts(pts)
            q = _dist(pts[1], pts[3])
            a, b, c, d = (sides[k] for k in ("quad_a", "quad_b", "quad_c", "quad_d"))
            assert p * q == pytest.approx(a * c + b * d, rel=1e-9)             # Ptolemy: the family really is on a circle
            for more in ({"quad_diagonal_2": q}, {"quad_diagonal": p, "quad_diagonal_2": q}):
                assert G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area, quad_cyclic=True, **more)).status == "CONFIRMED"
            assert G.verify_quadrilateral_area(dict(sides, claimed_quad_area=area, quad_cyclic=True,
                                                    quad_diagonal_2=q * 1.001)).status == "ERROR"


def test_each_refusal_says_which_fact_cannot_be():
    assert "no quadrilateral has sides 59, 24, 20, 15" in check(quad_a=59, claimed_quad_area=1).detail
    assert "too thin" in check(quad_a=59 - 1e-8, claimed_quad_area=1).detail
    assert "must be positive and finite" in check(quad_a=-7, claimed_quad_area=1).detail
    assert "must be numeric" in check(quad_a="seven", claimed_quad_area=1).detail
    assert "quad_cyclic must be true or false" in check(quad_cyclic="maybe", claimed_quad_area=1).detail
    assert "does not close a triangle" in check(quad_diagonal=31, claimed_quad_area=1).detail
    assert "on one circle that diagonal is 25, not 20" in check(quad_cyclic=True, quad_diagonal=20, claimed_quad_area=1).detail
    assert "make a convex figure" in check(quad_cyclic=True, quad_convex=False, claimed_quad_area=1).detail


# ── the caller cannot widen the window ───────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("wide", [0.5, 1e9, -0.5, "1"])
def test_a_tolerance_sent_with_the_claim_never_loosens_it(wide):
    assert check(claimed_quad_area=230, quad_cyclic=True, tolerance_relative=wide).status == "MISMATCH"
    assert check(claimed_quad_area=230, quad_diagonal=25, quad_convex=True, tolerance_relative=wide).status == "MISMATCH"
    assert check(claimed_quad_area=236, tolerance_relative=wide).status == "MISMATCH"
    assert check(claimed_quad_area=234.01, quad_cyclic=True, tolerance_relative=wide).status == "MISMATCH"


def test_a_tolerance_may_tighten():
    assert check(claimed_quad_area=234.0001, quad_cyclic=True).status == "CONFIRMED"
    assert check(claimed_quad_area=234.0001, quad_cyclic=True, tolerance_relative=1e-9).status == "MISMATCH"
    assert check(claimed_quad_area=234, quad_cyclic=True, tolerance_relative=0).status == "CONFIRMED"
    assert check(claimed_quad_area=234.0000001, quad_cyclic=True, tolerance_relative=0).status == "MISMATCH"


@pytest.mark.parametrize("scale", [1e-6, 1e-3, 1.0, 1e3, 1e9])
def test_the_window_is_the_scale_of_the_area_never_a_flat_floor(scale):
    """The same figure at any size gets the same answers: a figure a millionth the size has an area 1e-12 the size,
    and a window with a flat floor would hold every small claim about it."""
    sides = {k: v * scale for k, v in BASE.items()}
    k = 234.0 * scale * scale

    def one(claim, **more):
        return G.verify_quadrilateral_area(dict(sides, claimed_quad_area=claim, **more)).status

    assert one(k, quad_cyclic=True) == "CONFIRMED"
    assert one(k * 0.99, quad_cyclic=True) == "MISMATCH" and one(k * 1.01, quad_cyclic=True) == "MISMATCH"
    assert one(k * 0.5, quad_cyclic=True) == "MISMATCH" and one(k * 2, quad_cyclic=True) == "MISMATCH"
    assert one(k, quad_diagonal=25 * scale, quad_convex=True) == "CONFIRMED"
    assert one(k * 0.99, quad_diagonal=25 * scale, quad_convex=True) == "MISMATCH"
    assert one(k * 0.5) == "NOT_APPLICABLE" and one(k) == "NOT_APPLICABLE"
    assert one(k * 1.01) == "MISMATCH" and one(k * 2) == "MISMATCH"
    assert one(k, quad_cyclic=True, quad_diagonal=25.01 * scale) == "ERROR"


# ── through the derivation: the verdict, the trail and the guidance ──────────────────────────────────────────────
def test_the_verdicts():
    assert derive(dict(BASE, quad_cyclic=True, claimed_quad_area=234))[0]["verdict"] == "HOLDS"
    assert derive(dict(BASE, quad_cyclic=True, claimed_quad_area=230))[0]["verdict"] == "BROKEN"
    assert derive(dict(BASE, quad_diagonal=25, quad_convex=True, claimed_quad_area=234))[0]["verdict"] == "HOLDS"
    assert derive(dict(BASE, claimed_quad_area=240))[0]["verdict"] == "BROKEN"
    assert derive(dict(BASE, quad_diagonal=25, claimed_quad_area=234))[0]["verdict"] == "HOLDS"       # one figure
    assert derive(dict(BASE, quad_diagonal=25, quad_diagonal_2=20, claimed_quad_area=234))[0]["verdict"] == "HOLDS"
    assert derive(dict(KITE, quad_diagonal=16, quad_diagonal_2=9, claimed_quad_area=72))[0]["verdict"] == "HOLDS"
    assert derive(dict(KITE, quad_diagonal=16, quad_diagonal_2=9, claimed_quad_area=168))[0]["verdict"] == "BROKEN"
    assert derive(dict(KITE, quad_diagonal=16, claimed_quad_area=100))[0]["verdict"] == "BROKEN"      # neither figure's
    for gv in (dict(BASE, claimed_quad_area=234), dict(BASE, claimed_quad_area=200),
               dict(KITE, quad_diagonal=16, claimed_quad_area=168), dict(KITE, quad_diagonal=16, claimed_quad_area=72),
               dict(BASE, quad_convex=False, claimed_quad_area=9)):
        r, t = derive(gv)
        assert r["verdict"] == "INCOMPLETE" and t["status"] == "NOT_APPLICABLE" and not r.get("seal")


def test_the_missing_fact_and_the_limit_reach_the_trail():
    r, t = derive(dict(BASE, claimed_quad_area=200))
    g = t["guidance"]
    assert g["need"] == "quad_cyclic, or quad_diagonal with quad_convex"
    assert g["limit"]["at_most"] == pytest.approx(234.0) and g["limit"]["above"] == 0.0
    assert g["framing_question"].startswith("Do the corners lie on one circle?") and g["example"]["quad_convex"] is True
    assert t["detail"].startswith(NAME + ": four sides do not fix") and t["detail"].endswith("neither confirmed nor refuted")
    assert t["refutations"]["not_applicable"] == [NAME]
    _, t = derive(dict(BASE, quad_convex=False, claimed_quad_area=9))
    assert set(t["guidance"]) == {"limit", "need", "framing_question", "example"}
    assert t["guidance"]["need"] == "quad_diagonal with quad_diagonal_2"
    _, t = derive(dict(KITE, quad_diagonal=16, claimed_quad_area=72))
    assert t["guidance"]["need"] == "quad_convex, or quad_diagonal_2"
    assert t["guidance"]["limit"]["one_of"] == pytest.approx([72.0, 168.0])


def test_the_reason_is_whole_inside_the_trail_s_300_characters():
    k = 123.4567
    wide_kite = dict(quad_a=17 * k, quad_b=17 * k, quad_c=10 * k, quad_d=10 * k, quad_diagonal=16 * k)
    for gv in (dict(quad_a=1234.567, quad_b=2345.678, quad_c=3456.789, quad_d=1987.654, claimed_quad_area=1234567.8),
               dict(quad_a=1234.567, quad_b=2345.678, quad_c=3456.789, quad_d=1987.654, quad_convex=False,
                    claimed_quad_area=1234567.8),
               dict(wide_kite, claimed_quad_area=168 * k * k), dict(wide_kite, claimed_quad_area=72 * k * k),
               dict(BENT_TWICE, claimed_quad_area=4), dict(BENT_TWICE, claimed_quad_area=12, quad_convex=False),
               dict(quad_a=0.001234, quad_b=0.002345, quad_c=0.003456, quad_d=0.001987, claimed_quad_area=0.0000012345)):
        _, t = derive(gv)
        assert t["status"] == "NOT_APPLICABLE" and len(t["detail"]) < 300
        assert t["detail"].endswith("neither confirmed nor refuted") and "Missing: quad_" in t["detail"]


def test_a_step_that_declined_is_never_bound_from():
    r = verify_derivation([
        {"id": "a", "domain": "geometry", "spec": {"GEOM_VERIFY": dict(BASE, claimed_quad_area=200)}},
        {"id": "b", "domain": "geometry", "uses": ["a"], "bind": {"rect_length": "a.largest_area"},
         "spec": {"GEOM_VERIFY": {"rect_width": 1, "claimed_rect_area": 234}}}])
    assert r["verdict"] != "HOLDS" and r["trail"][1]["status"] != "CONFIRMED"


# ── an open claim beside another check's answer ──────────────────────────────────────────────────────────────────
RECT_TRUE = {"rect_length": 3, "rect_width": 4, "claimed_rect_area": 12}
RECT_FALSE = {"rect_length": 3, "rect_width": 4, "claimed_rect_area": 13}


def test_an_open_claim_keeps_the_step_from_confirmed():
    r, t = derive(dict(BASE, claimed_quad_area=200, **RECT_TRUE))
    assert r["verdict"] == "INCOMPLETE" and t["status"] == "NOT_APPLICABLE"
    assert t["detail"].startswith(NAME + ": ") and "rectangle" not in t["detail"]
    assert t["guidance"]["need"] and t["guidance"]["limit"]["at_most"] == pytest.approx(234.0)
    assert derive(RECT_TRUE)[0]["verdict"] == "HOLDS"                       # the control: alone it holds
    assert derive(dict(BASE, quad_cyclic=True, claimed_quad_area=234, **RECT_TRUE))[0]["verdict"] == "HOLDS"


def test_a_refutation_beside_an_open_claim_still_refutes():
    assert derive(dict(BASE, claimed_quad_area=200, **RECT_FALSE))[0]["verdict"] == "BROKEN"
    assert derive(dict(BASE, claimed_quad_area=240, **RECT_TRUE))[0]["verdict"] == "BROKEN"


def test_the_reducer_s_order():
    opened = na("x.open", "not fixed", {"limit": {"what": "area", "above": 0.0, "at_most": 1.0}, "need": "one fact"})
    plain = na("x.plain", "nothing to say")
    held, bad, broke = confirm("x.ok", "fine"), mismatch("x.bad", "off"), error("x.err", "cannot")
    assert _reduce_domain_results([held, opened])["status"] == "NOT_APPLICABLE"
    assert _reduce_domain_results([opened, held])["status"] == "NOT_APPLICABLE"
    out = _reduce_domain_results([held, plain, opened])
    assert out["detail"] == "x.open: not fixed" and out["data"]["need"] == "one fact" and "limit" in out["data"]
    assert _reduce_domain_results([held, opened, bad])["status"] == "MISMATCH"
    assert _reduce_domain_results([held, opened, broke])["status"] == "ERROR"
    assert _reduce_domain_results([bad, broke, opened])["status"] == "MISMATCH"
    assert _reduce_domain_results([opened])["status"] == "NOT_APPLICABLE"


def test_a_decline_with_nothing_read_still_stands_aside():
    held, plain = confirm("x.ok", "fine"), na("x.plain", "nothing to say")
    framed = na("x.framed", "asks for the work", {"need": "the steps", "framing_question": "Which?"})
    odd = na("x.odd", "a limit that is not one", {"limit": 3.0})
    assert _reduce_domain_results([held, plain])["status"] == "CONFIRMED"
    assert _reduce_domain_results([held, framed])["status"] == "CONFIRMED"      # as before: only a proved limit holds a step
    assert _reduce_domain_results([held, odd])["status"] == "CONFIRMED"


# ── the rule fires on its own fields, and the schema knows them ──────────────────────────────────────────────────
def test_it_fires_only_with_four_sides_and_a_claim():
    for missing in ("quad_a", "quad_b", "quad_c", "quad_d", "claimed_quad_area"):
        gv = dict(BASE, claimed_quad_area=234, quad_cyclic=True)
        del gv[missing]
        out = G.run({"GEOM_VERIFY": gv})
        assert [r.name for r in out] == ["geometry"] and out[0].status == "NOT_APPLICABLE"
    assert [r.name for r in G.run({"GEOM_VERIFY": dict(BASE, claimed_quad_area=234)})] == [NAME]


def test_the_schema_takes_the_fields_and_names_a_misspelling():
    full = dict(BASE, claimed_quad_area=234, quad_cyclic=True, quad_convex=True, quad_diagonal=25, quad_diagonal_2=20)
    assert validate_steps([{"id": "s", "domain": "geometry", "spec": {"GEOM_VERIFY": full}}]) == []
    bad = dict(BASE, claimed_quad_area=234, quad_diag=25)
    found = validate_steps([{"id": "s", "domain": "geometry", "spec": {"GEOM_VERIFY": bad}}])
    assert found and found[0]["field"] == "quad_diag" and "quad_diagonal" in found[0]["nearest"]["quad_diag"]
    bad = dict(BASE, claimed_quad_area=234, quad_diagonal2=20)
    found = validate_steps([{"id": "s", "domain": "geometry", "spec": {"GEOM_VERIFY": bad}}])
    assert found and found[0]["field"] == "quad_diagonal2" and "quad_diagonal_2" in found[0]["nearest"]["quad_diagonal2"]


# ── the plain-text reader ────────────────────────────────────────────────────────────────────────────────────────
CFG = EngineConfig(skip_schema_validation=True)
WORKED = {"quad_a": 7.0, "quad_b": 24.0, "quad_c": 20.0, "quad_d": 15.0}


def _read(text):
    return [s["spec"]["GEOM_VERIFY"] for s in extract(text) if s["extractor"] == "quadrilateral"]


def _verdict(text):
    r = audit(text, CFG, seal=False)
    return r["verdict"], (r["results"] or [{}])[0]


@pytest.mark.parametrize("text", [
    "A cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.",
    "A cyclic quadrilateral with sides 7, 24, 20, and 15 has an area of 234.",
    "a cyclic quadrilateral whose sides are 7, 24, 20, 15 has area 234",
    "The area of a cyclic quadrilateral with sides 7, 24, 20 and 15 is 234.",
    "A cyclic quadrilateral with side lengths of 7 cm, 24 cm, 20 cm and 15 cm has an area of 234 cm2.",
    "A cyclic quadrilateral with sides 7, 24, 20 and 15 cm has an area of 234 square cm.",
    "A CYCLIC QUADRILATERAL WITH SIDES 7, 24, 20 AND 15 HAS AREA 234",
])
def test_the_reader_takes_four_sides_and_the_word_cyclic(text):
    assert _read(text) == [dict(WORKED, claimed_quad_area=234.0, claimed_quad_area_as_written="234", quad_cyclic=True)]
    verdict, first = _verdict(text)
    assert verdict == "HOLDS" and first["status"] == "CONFIRMED" and first["extractor"] == "quadrilateral"


def test_the_reader_s_claims_are_judged_as_written():
    assert _verdict("A cyclic quadrilateral with sides 7, 24, 20 and 15 has area 231.")[0] == "BROKEN"
    assert _verdict("A cyclic quadrilateral with sides 7, 24, 20 and 15 has area 233.9.")[0] == "BROKEN"
    assert _verdict("A cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.0.")[0] == "HOLDS"
    assert _verdict("A cyclic quadrilateral with sides 3, 4, 5 and 6 has an area of about 18.97.")[0] == "HOLDS"
    assert _verdict("A cyclic quadrilateral with sides 3, 4, 5 and 6 has an area of 20.")[0] == "BROKEN"
    assert _verdict("A cyclic quadrilateral with sides of 5, 5, 5 and 5 has area 25.")[0] == "HOLDS"      # a square
    # THE ENGINE'S OWN FIGURES RULE (base.stated_window), not this check's: "230" states two figures, so it is a
    # claim of 225 to 235 and 234 is inside it. geometry.rectangle reads "a rectangle 23.4 by 10 has area 230" the same.
    assert _verdict("A cyclic quadrilateral with sides 7, 24, 20 and 15 has area 230.")[0] == "HOLDS"
    assert _verdict("A rectangle 23.4 by 10 has area 230.")[0] == "HOLDS"
    assert check(claimed_quad_area=230, quad_cyclic=True).status == "MISMATCH"           # a number sent as a number is exact


def test_the_reader_leaves_four_sides_open_and_says_what_is_missing():
    text = "A quadrilateral with sides 7, 24, 20 and 15 has area 200."
    assert _read(text) == [dict(WORKED, claimed_quad_area=200.0, claimed_quad_area_as_written="200")]
    verdict, first = _verdict(text)
    assert verdict == "INCOMPLETE" and first["status"] == "NOT_APPLICABLE"
    assert "Missing: quad_cyclic, or quad_diagonal with quad_convex" in first["detail"]
    assert first["guidance"]["need"] == "quad_cyclic, or quad_diagonal with quad_convex"
    assert first["guidance"]["limit"]["at_most"] == pytest.approx(234.0)
    assert G.verify_quadrilateral_area(first["guidance"]["example"]).status == "CONFIRMED"
    for text in ("A quadrilateral with sides 7, 24, 20 and 15 has area 234.",
                 "A quadrilateral with sides 5, 5, 5 and 5 has area 25.",
                 "The area of a quadrilateral with sides 3, 4, 5 and 6 is 18."):
        assert _verdict(text)[0] == "INCOMPLETE", text
    held = _verdict("A rectangle 4 by 6 has area 24.")[1]
    assert held["status"] == "CONFIRMED" and "guidance" not in held                    # a settled claim carries none


@pytest.mark.parametrize("text", [
    "A quadrilateral with sides 7, 24, 20 and 15 has area 240.",
    "A quadrilateral with sides 7, 24, 20 and 15 has area 235.",
    "A quadrilateral with sides 7, 24, 20 and 15 has an area of about 234.2.",
    "The area of a quadrilateral with sides 3, 4, 5 and 6 is 25.",
    "A quadrilateral with sides 5, 5, 5 and 5 has area 26.",
    "A convex quadrilateral with sides 7, 24, 20 and 15 has area 250.",
    "A non-cyclic quadrilateral with sides 7, 24, 20 and 15 has area 250.",
    "A quadrilateral whose sides are 7, 24, 20, 15 has area 1,000.",
])
def test_the_reader_breaks_a_claim_above_every_shape(text):
    verdict, first = _verdict(text)
    assert verdict == "BROKEN" and "false whatever the shape" in first["detail"]


def test_the_word_convex_is_read_and_changes_only_what_is_asked_for():
    text = "A convex quadrilateral with sides 7, 24, 20 and 15 has area 234."
    assert _read(text) == [dict(WORKED, claimed_quad_area=234.0, claimed_quad_area_as_written="234", quad_convex=True)]
    verdict, first = _verdict(text)
    assert verdict == "INCOMPLETE" and first["guidance"]["need"] == "quad_cyclic, or quad_diagonal"


@pytest.mark.parametrize("text", [
    "A non-cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.",
    "A noncyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.",
    "A non cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.",
    "A not cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.",
    "A semi-cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.",
    "A non-convex quadrilateral with sides 7, 24, 20 and 15 has area 234.",
    "A not convex quadrilateral with sides 7, 24, 20 and 15 has area 234.",
])
def test_a_word_that_denies_cyclic_or_convex_is_never_read_as_it(text):
    specs = _read(text)
    assert specs == [dict(WORKED, claimed_quad_area=234.0, claimed_quad_area_as_written="234")]
    assert _verdict(text)[0] == "INCOMPLETE"                                # the area a circle gives is never confirmed


@pytest.mark.parametrize("text", [
    "A quadrilateral with sides 7, 24, 20 and 15 and a diagonal of 25 has area 234.",     # a diagonal: its corners are not stated
    "A quadrilateral that is not cyclic, with sides 7, 24, 20 and 15, has area 234.",
    "A pentagon with sides 7, 24, 20 and 15 has area 234.",
    "A quadrilateral with sides 7, 24 and 20 has area 234.",
    "A quadrilateral with sides 7, 24, 20, 15 and 9 has area 234.",
    "A cyclic quadrilateral with sides 7, 24, 20 and 15 has perimeter 66.",
    "A cyclic quadrilateral with sides 7 cm, 24 m, 20 cm and 15 cm has an area of 234.",   # two units
    "A cyclic quadrilateral with sides 7 cm, 24 cm, 20 cm and 15 cm has an area of 234 square meters.",
    "A cyclic quadrilateral with sides 7 ft, 24 ft, 20 ft and 15 ft has an area of 234 m2.",
    "A cyclic quadrilateral has area 234.",
    "sides 7, 24, 20 and 15 has area 234",
])
def test_what_a_sentence_does_not_state_plainly_is_not_read(text):
    assert _read(text) == []


def test_a_governed_sentence_is_declined_not_judged():
    verdict, first = _verdict("It is not true that a cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234.")
    assert verdict == "INCOMPLETE" and first["status"] == "DECLINED"


def test_the_reader_is_registered_once_beside_the_other_shapes():
    from concordance_core.audit import _EXTRACTORS
    names = [n for n, _ in _EXTRACTORS]
    assert names.count("quadrilateral") == 1 and names.index("triangle_inequality") < names.index("quadrilateral")


def test_the_limit_is_held_at_the_figures_the_sentence_states():
    # "235" states three figures: 234.5 to 235.5, all above the limit. "about 235" is hedged, so it reaches 234.
    assert _verdict("A quadrilateral with sides 7, 24, 20 and 15 has area 235.")[0] == "BROKEN"
    verdict, first = _verdict("A quadrilateral with sides 7, 24, 20 and 15 has an area of about 235.")
    assert verdict == "INCOMPLETE" and "at most 234" in first["detail"]
    assert _verdict("A quadrilateral with sides 7, 24, 20 and 15 has an area of about 237.")[0] == "BROKEN"
    assert check(claimed_quad_area=235).status == "MISMATCH"                 # a number sent as a number is exact
