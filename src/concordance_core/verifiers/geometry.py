"""Geometry verifier (formal-reasoning ↔ physical-substance grid axis).

Triangle inequality, Pythagorean theorem, polygon angle sum, circle area
and circumference. Pure stdlib math; classical Euclidean public-domain
formulas.

Checks:
  * geometry.triangle_inequality        — three sides form valid triangle
  * geometry.pythagorean                 — right-triangle a² + b² = c²
  * geometry.polygon_interior_angle_sum  — (n-2)·180° for n-gon
  * geometry.circle_properties           — area = πr², circumference = 2πr
  * geometry.quadrilateral_area          — four sides give a limit, a fifth fact gives the area

GEOM_VERIFY shape (any subset):
    {
      "quad_a": 7, "quad_b": 24, "quad_c": 20, "quad_d": 15, "claimed_quad_area": 234,
      "quad_cyclic": true,       (or "quad_diagonal": 25 with "quad_convex": true or "quad_diagonal_2": 20)

      "tri_a": 3, "tri_b": 4, "tri_c": 5, "claimed_valid_triangle": true,

      "pyth_a": 3, "pyth_b": 4, "pyth_c": 5, "claimed_right_triangle": true,

      "polygon_n": 6, "claimed_interior_angle_sum_deg": 720,

      "circle_radius": 5.0,
      "claimed_circle_area": 78.5398,
      "claimed_circle_circumference": 31.4159,
    }
"""
from __future__ import annotations
import math
from fractions import Fraction
from typing import Any, Dict, List, Optional, Tuple

from .base import VerifierResult, na, confirm, mismatch, error, clamp_tol, band, bound, merge_checks
from .base import ROUNDING_EPS, rounding_allowance
from . import product_law as _law  # one law behind the areas and volumes that are a product of powers


def _literal_key(spec: Dict[str, Any]) -> Optional[str]:
    return next((k for k in spec if k.endswith("_as_written") and spec.get(k) not in (None, "")), None)


def _window(spec: Dict[str, Any], threshold: float, actual: float, claimed: float, data: Dict[str, Any],
            rounding: Optional[float] = None) -> Tuple[float, float]:
    """THE ONE RULE (2026-10-08, the failure report H6, found by the recall set): when the plain-text form hands over the
    claimed value as written (any `*_as_written` key), its stated figures set the window - half a unit in the last
    place, doubled by a hedge, exact for a one-figure claim without one. A structured call keeps the flat default.
    `claimed` is the value THIS check judges, whichever check the key was written for, so a literal sets the window only
    for the claim it states: beside any other claim in the packet it can only narrow, and `data` records that.

    Returns the threshold, and the allowance for the engine's own rounding where the claim is held by it alone
    (base.held_to_rounding; 0.0 otherwise), which the caller hands to band(). `rounding` is the check's own figure
    for a value its formula computes less exactly than the plain ones."""
    key = _literal_key(spec)
    if key is None:
        return threshold, 0.0
    from .base import window_for
    thr, info = window_for(spec, key, threshold, 1.0, actual, claimed=claimed, rounding=rounding)
    if info.get("literal_not_the_claim"):
        data.update({k: info[k] for k in ("stated_literal", "literal_not_the_claim")})
    return thr, info.get("rounding_allowance", 0.0)


# THE PRODUCT LAW (verifiers/product_law.py). Each of these is a constant times a product of powers, written once
# here: its double, the record of it, and the exact forms its verdict is opened again on all come from the one form.
_CIRCLE_AREA = _law.Form(_law.PI, ("circle_radius", 1), ("circle_radius", 1))
_CIRCLE_CIRCUMFERENCE = _law.Form(2, (_law.PI, 1), ("circle_radius", 1))
_RECT_AREA = _law.Form(1, ("rect_length", 1), ("rect_width", 1))
_SPHERE_VOLUME = _law.Form(Fraction(4, 3), (_law.PI, 1), ("sphere_radius", 3))
_SPHERE_AREA = _law.Form(4, (_law.PI, 1), ("sphere_radius", 2))
_CYLINDER_VOLUME = _law.Form(_law.PI, ("cyl_radius", 2), ("cyl_height", 1))
_CUBE_VOLUME = _law.Form(1, ("cube_side", 3))
_CUBE_AREA = _law.Form(6, ("cube_side", 2))


def _by_law(spec: Dict[str, Any], name: str, form: Any, inputs: Dict[str, Any], actual: float, claimed: float,
            threshold: float, what: str, data: Dict[str, Any]) -> VerifierResult:
    """One value the product law computed, judged: the band in doubles at the window _window gives, and where a
    literal states the claim's own figures, that verdict opened again on the exact forms
    (product_law.opened_again)."""
    def judged(thr: float, held: float, more: Optional[Dict[str, Any]] = None) -> VerifierResult:
        return band(name, actual, claimed, thr, what, more, fmt="{:.6f}", rounding=held)

    thr, held = _window(spec, threshold, actual, claimed, data)
    first, key = judged(thr, held), _literal_key(spec)
    if key is None:
        return first

    def settled() -> VerifierResult:        # the stated window with no allowance, widened to admit the claim
        plain = _window(spec, threshold, actual, claimed, {}, rounding=0.0)[0]
        return judged(max(plain, abs(actual - claimed)), 0.0, {"settled_exactly": True})

    return _law.opened_again(first, form, inputs, spec.get(key), spec.get("hedged"), claimed, settled)
from .base import dispatch  # declarative run() driver
from ._integer import _exact_integer, _exact_bool  # THE RULE (verifiers/_integer.py)


def verify_triangle_inequality(spec: Dict[str, Any]) -> VerifierResult:
    name = "geometry.triangle_inequality"
    a = spec.get("tri_a"); b = spec.get("tri_b"); c = spec.get("tri_c")
    claimed = spec.get("claimed_valid_triangle")
    if a is None or b is None or c is None or claimed is None:
        return na(name)
    try:
        af, bf, cf = float(a), float(b), float(c)
    except (TypeError, ValueError):
        return error(name, "side lengths must be numeric")
    if af <= 0 or bf <= 0 or cf <= 0:
        actual = False
    else:
        actual = (af + bf > cf) and (af + cf > bf) and (bf + cf > af)
    data = {"a": af, "b": bf, "c": cf, "actual_valid": actual,
            "claimed_valid": _exact_bool(claimed, "claimed_valid_triangle"),
            "rule": "triangle iff each pair of sides sums > the third (and all > 0)"}
    if actual == _exact_bool(claimed, "claimed_valid_triangle"):
        return confirm(name,
                       f"({af},{bf},{cf}) valid={actual} (matches claim)", data)
    return mismatch(name,
                    f"({af},{bf},{cf}) valid={actual}, claimed {_exact_bool(claimed, 'claimed_valid_triangle')}",
                    data)


def verify_pythagorean(spec: Dict[str, Any]) -> VerifierResult:
    name = "geometry.pythagorean"
    a = spec.get("pyth_a"); b = spec.get("pyth_b"); c = spec.get("pyth_c")
    claimed = spec.get("claimed_right_triangle")
    if a is None or b is None or c is None or claimed is None:
        return na(name)
    try:
        af, bf, cf = float(a), float(b), float(c)
    except (TypeError, ValueError):
        return error(name, "sides must be numeric")
    if af <= 0 or bf <= 0 or cf <= 0:
        return error(name, "sides must be positive")
    # c is hypotenuse — must be the largest.
    sides_squared_sum = af * af + bf * bf
    c_squared = cf * cf
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-6)
    diff = abs(sides_squared_sum - c_squared)
    threshold = max(1e-9, rel_tol * c_squared)
    literal: Dict[str, Any] = {}
    key = _literal_key(spec)
    if key is not None:
        # A yes or a no states no number, so no literal is this claim's own and none may help it: "is right" takes
        # the smaller window, and "is not right", which a wider window refutes, the larger.
        from .base import window_for
        narrowed, literal = window_for(spec, key, threshold, 1.0, c_squared, claimed=None)
        threshold = narrowed if _exact_bool(claimed, "claimed_right_triangle") else max(threshold, literal["literal_asked"])
        literal = {k: literal[k] for k in ("stated_literal", "literal_not_the_claim")}
    actual = (diff <= threshold) and (cf >= af and cf >= bf)
    data = {"a": af, "b": bf, "c": cf, **literal,
            "a_sq_plus_b_sq": sides_squared_sum,
            "c_sq": c_squared, "diff": diff,
            "actual_right_triangle": actual,
            "claimed_right_triangle": _exact_bool(claimed, "claimed_right_triangle"),
            "rule": "a² + b² = c² with c the hypotenuse"}
    if actual == _exact_bool(claimed, "claimed_right_triangle"):
        return confirm(name,
                       f"({af},{bf},{cf}) right-triangle={actual} (matches claim)",
                       data)
    return mismatch(name,
                    f"({af},{bf},{cf}) right-triangle={actual}, claimed {_exact_bool(claimed, 'claimed_right_triangle')}",
                    data)


def verify_polygon_angle_sum(spec: Dict[str, Any]) -> VerifierResult:
    name = "geometry.polygon_interior_angle_sum"
    n = spec.get("polygon_n")
    claimed = spec.get("claimed_interior_angle_sum_deg")
    if n is None or claimed is None:
        return na(name)
    try:                                   # an input (THE RULE)
        nf = _exact_integer(n, "polygon_n")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    try:
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "polygon_n must be int, claimed sum numeric")
    if nf < 3:
        return error(name, f"polygon must have at least 3 sides, got {nf}")
    actual = (nf - 2) * 180.0
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-6)
    threshold = max(1e-6, rel_tol * actual)
    data = {"n": nf, "rule": "(n-2)·180°"}
    threshold, held = _window(spec, threshold, actual, c, data)
    return band(name, actual, c, threshold, "sum_deg", data, fmt="{:g}", unit="°", rounding=held)


def verify_circle_properties(spec: Dict[str, Any]) -> VerifierResult:
    """Verify both area = πr² and circumference = 2πr if claimed."""
    name = "geometry.circle_properties"
    r = spec.get("circle_radius")
    a_claim = spec.get("claimed_circle_area")
    c_claim = spec.get("claimed_circle_circumference")
    if r is None or (a_claim is None and c_claim is None):
        return na(name)
    try:
        rf = float(r)
    except (TypeError, ValueError):
        return error(name, "radius must be numeric")
    if rf < 0:
        return error(name, "radius must be non-negative")
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-3)  # free-text circle claims are user-rounded (e.g. area 28.27 for pi*3^2=28.2743); 1e-3 matches the auditor's conversion tolerance. A caller may still TIGHTEN via the spec.
    inputs = {"circle_radius": r}
    actual_area = _CIRCLE_AREA.value(**inputs)
    actual_circ = _CIRCLE_CIRCUMFERENCE.value(**inputs)
    data: Dict[str, Any] = {
        "radius": rf,
        "actual_area": actual_area,
        "actual_circumference": actual_circ,
        "rule": "area = πr², circumference = 2πr",
        "shared_law": _law.law(area=_CIRCLE_AREA, circumference=_CIRCLE_CIRCUMFERENCE),
    }
    results: List[VerifierResult] = []
    if a_claim is not None:
        try:
            ac = float(a_claim)
            data["claimed_area"] = ac
            threshold = max(1e-6, rel_tol * actual_area) if actual_area > 0 else 1e-6
            results.append(_by_law(spec, name, _CIRCLE_AREA, inputs, actual_area, ac, threshold, "area", data))
        except (TypeError, ValueError):
            return error(name, "claimed_circle_area must be numeric")
    if c_claim is not None:
        try:
            cc = float(c_claim)
            data["claimed_circumference"] = cc
            threshold = max(1e-6, rel_tol * actual_circ) if actual_circ > 0 else 1e-6
            results.append(_by_law(spec, name, _CIRCLE_CIRCUMFERENCE, inputs, actual_circ, cc, threshold,
                                   "circumference", data))
        except (TypeError, ValueError):
            return error(name, "claimed_circle_circumference must be numeric")
    m = merge_checks(name, results, data)
    if m.status != "CONFIRMED":
        return m
    return confirm(name, f"r={rf} area={actual_area:.4f} circ={actual_circ:.4f}; {m.detail}", m.data)


def verify_rectangle_properties(spec: Dict[str, Any]) -> VerifierResult:
    """A = l × w ;  P = 2(l + w).  Square is a special case (l = w)."""
    name = "geometry.rectangle"
    l = spec.get("rect_length") or spec.get("rect_l")
    w = spec.get("rect_width") or spec.get("rect_w")
    if l is None or w is None:
        return na(name)
    try:
        lf, wf = float(l), float(w)
    except (TypeError, ValueError):
        return error(name, "rect_length and rect_width must be numeric")
    if lf < 0 or wf < 0:
        return error(name, f"rectangle dimensions must be non-negative; got l={lf}, w={wf}")
    inputs = {"rect_length": l, "rect_width": w}
    actual_area = _RECT_AREA.value(**inputs)
    actual_perim = 2.0 * (lf + wf)
    rel_tol = clamp_tol(spec, "rel_tol", 1e-4)
    results: List[VerifierResult] = []
    data: Dict[str, Any] = {
        "l": lf, "w": wf,
        "actual_area": actual_area, "actual_perimeter": actual_perim,
        "rule": "A = l × w ;  P = 2(l + w)",
        "shared_law": _law.law(area=_RECT_AREA),                # the perimeter is a sum, not a product
    }
    ca = spec.get("claimed_rect_area")
    if ca is not None:
        try:
            caf = float(ca)
            data["claimed_rect_area"] = caf
            threshold = max(1e-6, rel_tol * actual_area) if actual_area > 0 else 1e-6
            results.append(_by_law(spec, name, _RECT_AREA, inputs, actual_area, caf, threshold, "area", data))
        except (TypeError, ValueError):
            return error(name, "claimed_rect_area must be numeric")
    cp = spec.get("claimed_rect_perimeter")
    if cp is not None:
        try:
            cpf = float(cp)
            data["claimed_rect_perimeter"] = cpf
            threshold = max(1e-6, rel_tol * actual_perim) if actual_perim > 0 else 1e-6
            threshold, held = _window(spec, threshold, actual_perim, cpf, data)
            results.append(band(name, actual_perim, cpf, threshold, "perimeter", None, fmt="{:.6f}", rounding=held))
        except (TypeError, ValueError):
            return error(name, "claimed_rect_perimeter must be numeric")
    # Did the caller actually claim anything?
    if ca is None and cp is None:
        return na(name)
    m = merge_checks(name, results, data)
    if m.status != "CONFIRMED":
        return m
    return confirm(name, f"l={lf} w={wf} area={actual_area:.4f} perim={actual_perim:.4f}; {m.detail}", m.data)


def verify_sphere_properties(spec: Dict[str, Any]) -> VerifierResult:
    """V = (4/3)πr³ ;  A = 4πr²."""
    name = "geometry.sphere"
    r = spec.get("sphere_radius")
    if r is None:
        return na(name)
    try:
        rf = float(r)
    except (TypeError, ValueError):
        return error(name, "sphere_radius must be numeric")
    if rf < 0:
        return error(name, f"sphere_radius must be non-negative; got {rf}")
    inputs = {"sphere_radius": r}
    actual_vol = _SPHERE_VOLUME.value(**inputs)
    actual_area = _SPHERE_AREA.value(**inputs)
    rel_tol = clamp_tol(spec, "rel_tol", 1e-4)
    results: List[VerifierResult] = []
    data: Dict[str, Any] = {
        "r": rf,
        "actual_volume": actual_vol, "actual_surface_area": actual_area,
        "rule": "V = (4/3)πr³ ;  A = 4πr²",
        "shared_law": _law.law(volume=_SPHERE_VOLUME, surface_area=_SPHERE_AREA),
    }
    cv = spec.get("claimed_sphere_volume")
    if cv is not None:
        try:
            cvf = float(cv)
            data["claimed_sphere_volume"] = cvf
            threshold = max(1e-6, rel_tol * actual_vol) if actual_vol > 0 else 1e-6
            results.append(_by_law(spec, name, _SPHERE_VOLUME, inputs, actual_vol, cvf, threshold, "volume", data))
        except (TypeError, ValueError):
            return error(name, "claimed_sphere_volume must be numeric")
    ca = spec.get("claimed_sphere_surface_area")
    if ca is not None:
        try:
            caf = float(ca)
            data["claimed_sphere_surface_area"] = caf
            threshold = max(1e-6, rel_tol * actual_area) if actual_area > 0 else 1e-6
            results.append(_by_law(spec, name, _SPHERE_AREA, inputs, actual_area, caf, threshold, "surface_area",
                                   data))
        except (TypeError, ValueError):
            return error(name, "claimed_sphere_surface_area must be numeric")
    if cv is None and ca is None:
        return na(name)
    m = merge_checks(name, results, data)
    if m.status != "CONFIRMED":
        return m
    return confirm(name, f"r={rf} V={actual_vol:.4f} A={actual_area:.4f}; {m.detail}", m.data)


def verify_cylinder_properties(spec: Dict[str, Any]) -> VerifierResult:
    """V = πr²h ;  A_lateral = 2πrh ;  A_total = 2πr² + 2πrh."""
    import math
    name = "geometry.cylinder"
    r = spec.get("cyl_radius")
    h = spec.get("cyl_height")
    if r is None or h is None:
        return na(name)
    try:
        rf, hf = float(r), float(h)
    except (TypeError, ValueError):
        return error(name, "cyl_radius and cyl_height must be numeric")
    if rf < 0 or hf < 0:
        return error(name, f"cylinder dimensions must be non-negative; got r={rf}, h={hf}")
    inputs = {"cyl_radius": r, "cyl_height": h}
    actual_vol = _CYLINDER_VOLUME.value(**inputs)
    actual_lat = 2.0 * math.pi * rf * hf
    actual_tot = 2.0 * math.pi * rf**2 + actual_lat
    rel_tol = clamp_tol(spec, "rel_tol", 1e-4)
    results: List[VerifierResult] = []
    data: Dict[str, Any] = {
        "r": rf, "h": hf,
        "actual_volume": actual_vol,
        "actual_lateral_area": actual_lat,
        "actual_total_area": actual_tot,
        "rule": "V = πr²h ; A_lateral = 2πrh ; A_total = 2πr² + 2πrh",
        "shared_law": _law.law(volume=_CYLINDER_VOLUME),        # the one value this check judges
    }
    cv = spec.get("claimed_cyl_volume")
    if cv is not None:
        try:
            cvf = float(cv)
            data["claimed_cyl_volume"] = cvf
            threshold = max(1e-6, rel_tol * actual_vol) if actual_vol > 0 else 1e-6
            results.append(_by_law(spec, name, _CYLINDER_VOLUME, inputs, actual_vol, cvf, threshold, "volume", data))
        except (TypeError, ValueError):
            return error(name, "claimed_cyl_volume must be numeric")
    if cv is None:
        return na(name)
    m = merge_checks(name, results, data)
    if m.status != "CONFIRMED":
        return m
    return confirm(name, f"r={rf} h={hf} V={actual_vol:.4f}; {m.detail}", m.data)


def verify_cube_properties(spec: Dict[str, Any]) -> VerifierResult:
    """V = s³ ; A = 6s²."""
    name = "geometry.cube"
    s = spec.get("cube_side")
    if s is None:
        return na(name)
    try:
        sf = float(s)
    except (TypeError, ValueError):
        return error(name, "cube_side must be numeric")
    if sf < 0:
        return error(name, f"cube_side must be non-negative; got {sf}")
    inputs = {"cube_side": s}
    actual_vol = _CUBE_VOLUME.value(**inputs)
    actual_area = _CUBE_AREA.value(**inputs)
    rel_tol = clamp_tol(spec, "rel_tol", 1e-4)
    results: List[VerifierResult] = []
    data: Dict[str, Any] = {
        "s": sf,
        "actual_volume": actual_vol, "actual_surface_area": actual_area,
        "rule": "V = s³ ; A = 6s²",
        "shared_law": _law.law(volume=_CUBE_VOLUME, surface_area=_CUBE_AREA),
    }
    cv = spec.get("claimed_cube_volume")
    if cv is not None:
        try:
            cvf = float(cv)
            data["claimed_cube_volume"] = cvf
            threshold = max(1e-6, rel_tol * actual_vol) if actual_vol > 0 else 1e-6
            results.append(_by_law(spec, name, _CUBE_VOLUME, inputs, actual_vol, cvf, threshold, "volume", data))
        except (TypeError, ValueError):
            return error(name, "claimed_cube_volume must be numeric")
    ca = spec.get("claimed_cube_surface_area")
    if ca is not None:
        try:
            caf = float(ca)
            data["claimed_cube_surface_area"] = caf
            threshold = max(1e-6, rel_tol * actual_area) if actual_area > 0 else 1e-6
            results.append(_by_law(spec, name, _CUBE_AREA, inputs, actual_area, caf, threshold, "surface_area", data))
        except (TypeError, ValueError):
            return error(name, "claimed_cube_surface_area must be numeric")
    if cv is None and ca is None:
        return na(name)
    m = merge_checks(name, results, data)
    if m.status != "CONFIRMED":
        return m
    return confirm(name, f"s={sf} V={actual_vol:.4f} A={actual_area:.4f}; {m.detail}", m.data)


# Ideal central (bond) angles of regular spatial arrangements — pure geometry,
# independent of any chemistry. The tetrahedral angle is arccos(-1/3) = 109.47°.
_COORD_ANGLES = {
    "linear": 180.0,
    "trigonal_planar": 120.0,
    "tetrahedral": math.degrees(math.acos(-1.0 / 3.0)),
    "octahedral": 90.0,
    "square_planar": 90.0,
}


def verify_coordination_geometry(spec: Dict[str, Any]) -> VerifierResult:
    """Central (bond) angle of a regular coordination geometry — e.g. the
    tetrahedral angle arccos(-1/3) = 109.47 deg. Pure geometry; co-confirms
    molecular_geometry.vsepr on the symmetry axis."""
    name = "geometry.coordination_angle"
    coord = spec.get("coordination")
    claimed = spec.get("claimed_central_angle_deg")
    if coord is None or claimed is None:
        return na(name)
    key = str(coord).strip().lower().replace(" ", "_").replace("-", "_")
    ideal = _COORD_ANGLES.get(key)
    if ideal is None:
        return na(name, f"central angle not tabulated for {coord!r}")
    try:
        c = float(claimed)
    except (TypeError, ValueError):
        return error(name, "claimed_central_angle_deg must be numeric")
    return band(name, ideal, c, 0.1, "central_angle_deg", {"ideal_central_angle_deg": ideal, "geometry": key},
                fmt="{:.4f}", unit="deg")


def _triangle_area(a: float, b: float, c: float) -> float:
    """Heron's area in Kahan's ordering, which keeps its figures for a thin triangle."""
    a, b, c = sorted((a, b, c), reverse=True)
    return 0.25 * math.sqrt(max(0.0, (a + (b + c)) * (c - (a - b)) * (c + (a - b)) * (a + (b - c))))


def _angle(adjacent_1: float, adjacent_2: float, opposite: float) -> float:
    """The angle between two sides of a triangle, from its three sides (the cosine rule)."""
    c = (adjacent_1 ** 2 + adjacent_2 ** 2 - opposite ** 2) / (2.0 * adjacent_1 * adjacent_2)
    return math.acos(max(-1.0, min(1.0, c)))


_DIAGONALS = {"quad_diagonal": "from the a-d corner to the b-c corner",
              "quad_diagonal_2": "from the a-b corner to the c-d corner"}
_QUAD_EXAMPLE = {"quad_a": 7, "quad_b": 24, "quad_c": 20, "quad_d": 15, "quad_diagonal": 25, "claimed_quad_area": 234}


def verify_quadrilateral_area(spec: Dict[str, Any]) -> VerifierResult:
    """Three sides fix a triangle. Four sides do NOT fix a quadrilateral: it flexes, and its area is anything above
    zero up to the cyclic one's, K_max = sqrt((s-a)(s-b)(s-c)(s-d)) (Brahmagupta), since for every quadrilateral
    K^2 = (s-a)(s-b)(s-c)(s-d) - abcd cos^2((A+C)/2) (Bretschneider, 1842; CITED). So this check answers by what
    the facts given settle, and never by more:

      - quad_cyclic: true     the corners lie on one circle: K = K_max;
      - a diagonal            quad_diagonal joins the a-d corner to the b-c corner, quad_diagonal_2 the a-b corner to
                              the c-d corner. One diagonal cuts the figure into two triangles (Heron), and they lie
                              either side of it (added) or on the same side (one taken from the other, a figure only
                              when one triangle's far corner is inside the other; otherwise two sides cross and it is
                              no quadrilateral). So one diagonal leaves one figure or two;
      - what picks between two: quad_convex (the same-side figure never is convex), or the other diagonal, whose
                              length is different in each. Both diagonals fix every figure, bent inward or not;
      - one figure left: the claim is judged in a band;
      - none of that sent, or two figures left: a claim above the limit, or with a diagonal a claim that is neither
        figure's area, is a MISMATCH, false whatever the shape. Any other claim is NOT_APPLICABLE: neither confirmed
        nor refuted. The decline names the fact that is missing (`need`) and the limit that is proved (`limit`). Both
        reach the trail's guidance, and derivation._reduce_domain_results keeps the step from CONFIRMED beside
        another check's confirmation.

    Facts this check can see contradict each other are an ERROR, never a verdict.
      GEOM_VERIFY: {"quad_a": 7, "quad_b": 24, "quad_c": 20, "quad_d": 15, "claimed_quad_area": 234,
                    "quad_cyclic": true}   (sides in order round the figure)"""
    name = "geometry.quadrilateral_area"
    try:
        a, b = float(spec.get("quad_a")), float(spec.get("quad_b"))
        c, d = float(spec.get("quad_c")), float(spec.get("quad_d"))
        claimed = float(spec.get("claimed_quad_area"))
        p = None if spec.get("quad_diagonal") is None else float(spec.get("quad_diagonal"))
        q = None if spec.get("quad_diagonal_2") is None else float(spec.get("quad_diagonal_2"))
    except (TypeError, ValueError, OverflowError):
        return error(name, "the four sides, the claimed area and a diagonal, if given, must be numeric")
    try:
        cyclic = None if spec.get("quad_cyclic") is None else _exact_bool(spec.get("quad_cyclic"), "quad_cyclic")
        convex = None if spec.get("quad_convex") is None else _exact_bool(spec.get("quad_convex"), "quad_convex")
    except (TypeError, ValueError) as e:
        return error(name, str(e))
    sides = (a, b, c, d)
    if not all(math.isfinite(x) and x > 0 for x in sides):
        return error(name, "the four sides must be positive and finite")
    s = sum(sides) / 2.0
    if any(x >= 2.0 * s - x for x in sides):
        return error(name, f"no quadrilateral has sides {a:g}, {b:g}, {c:g}, {d:g}: one is not shorter than the "
                           f"other three together")
    largest = math.sqrt((s - a) * (s - b) * (s - c) * (s - d))
    if min(s - x for x in sides) < 1e-9 * s or not (math.isfinite(largest) and largest > 0):
        return error(name, "these sides make a figure too thin, too large or too small for its area to be computed "
                           "to the tolerance here")
    data: Dict[str, Any] = {"sides": list(sides), "largest_area": largest,
                            "rule": "K^2 = (s-a)(s-b)(s-c)(s-d) - abcd cos^2((A+C)/2); the largest is the cyclic one"}
    rel_tol = clamp_tol(spec, "tolerance_relative", 1e-6)
    # THE LARGEST AREA'S OWN ROUNDING (2026-12-03). Each (s - x) is a difference, so the half-sum's rounding is
    # multiplied by s / (s - x) in it, and the root halves what the product carries. A thin figure is computed less
    # exactly (measured against 60-digit decimals: up to 13.8 units in the last place on 300 generated figures), so
    # this value says what it loses, and a stated claim is not refuted by less (base.held_to_rounding).
    own_rounding = rounding_allowance(largest, ROUNDING_EPS + sum(s / (s - x) for x in sides))

    def judged(area: float, by: str, rounding: Optional[float] = None) -> VerifierResult:
        # the scale of the area, never a flat floor
        threshold, held = _window(spec, rel_tol * area, area, claimed, data, rounding)
        return band(name, area, claimed, threshold, "area", dict(data, fixed_by=by), rounding=held)

    first, other = "quad_diagonal", "quad_diagonal_2"
    if p is None and q is not None:                    # the same figure, read from its next corner round
        a, b, c, d, p, q = b, c, d, a, q, None
        first, other = other, first
    if cyclic:
        if convex is False:
            return error(name, "quad_cyclic and quad_convex: false contradict each other: corners on one circle "
                               "make a convex figure")
        on_circle = ((p, first, math.sqrt((a * c + b * d) * (a * d + b * c) / (a * b + c * d))),
                     (q, other, math.sqrt((a * c + b * d) * (a * b + c * d) / (a * d + b * c))))
        for length, field, there in on_circle:
            if length is not None and not abs(length - there) <= 1e-6 * there:
                return error(name, f"quad_cyclic and {field} contradict each other: on one circle that "
                                   f"diagonal is {there:,.6g}, not {length:,.6g}")
        return judged(largest, "quad_cyclic", own_rounding)
    figures: List[Any] = []                            # (area, convex, where the diagonal lies), the larger first
    if p is not None:
        if not (abs(a - b) < p < a + b and abs(c - d) < p < c + d):
            return error(name, f"no quadrilateral has these sides and a diagonal of {p:g}: it does not close a "
                               f"triangle with both pairs of sides")
        t1, t2 = _triangle_area(a, b, p), _triangle_area(c, d, p)
        if not (math.isfinite(t1 + t2) and min(t1, t2) > 0):
            return error(name, "these sides and this diagonal make a triangle too thin, too large or too small for its "
                               "area to be computed")
        # Each triangle's angles at the diagonal's two ends. Either side of the diagonal the figure is always a
        # quadrilateral, convex unless the two angles at one end pass a straight line. On the same side it is one
        # only when a triangle's angles are the smaller at BOTH ends: its far corner is then inside the other.
        end_1, end_2 = (_angle(a, p, b), _angle(d, p, c)), (_angle(b, p, a), _angle(c, p, d))
        apart_convex = sum(end_1) <= math.pi + 1e-9 and sum(end_2) <= math.pi + 1e-9
        gap_1, gap_2 = end_1[0] - end_1[1], end_2[0] - end_2[1]
        nested = gap_1 * gap_2 > 0 and min(abs(gap_1), abs(gap_2)) > 1e-9
        figures = [(t1 + t2, apart_convex, "the diagonal inside the figure")]
        if nested:
            figures.append((abs(t1 - t2), False, "the diagonal outside the figure"))
        by = ("quad_diagonal and quad_diagonal_2" if q is not None
              else f"{first} and quad_convex" if convex is not None else first)
        if q is not None:
            along = (a * a + p * p - b * b) / (2.0 * p) - (d * d + p * p - c * c) / (2.0 * p)
            apart_q, same_q = math.hypot(along, 2.0 * (t1 + t2) / p), math.hypot(along, 2.0 * (t1 - t2) / p)
            fits = [abs(q - x) <= 1e-6 * x for x in (apart_q, same_q)]
            if all(fits):
                return error(name, "these lengths make a figure too thin for the second diagonal to tell which of "
                                   "two figures it is")
            if not any(fits):
                return error(name, f"no plane figure has these six lengths: with these sides and one diagonal of "
                                   f"{p:,.6g} the other is {apart_q:,.6g} or {same_q:,.6g}, not {q:,.6g}")
            if fits[1] and not nested:
                return error(name, "with these six lengths two sides cross: that is no quadrilateral, and it has no "
                                   "one area")
            figures = [figures[0 if fits[0] else 1]]
        if convex is not None:
            figures = [f for f in figures if f[1] == convex]
            if not figures:
                return error(name, "quad_convex contradicts the lengths: with these sides and "
                                   + ("these diagonals" if q is not None else "this diagonal") + " the figure "
                                   + ("bends inward" if convex else "is convex"))
        if len(figures) == 1:
            return judged(figures[0][0], by)
    # The facts leave more than one figure. A limit can still be proved, and it is all that can be.
    two = len(figures) == 2
    high = figures[0][0] if two else largest
    reached = "with the diagonal inside the figure" if two else "with the corners on one circle"
    if convex is False and not two:
        reached = "only with the corners on one circle, so by no figure that is not convex"
    if not math.isfinite(claimed) or claimed <= 0:
        return mismatch(name, f"claimed area {claimed:g}: the area of a quadrilateral is above zero and finite", data)
    over = bound(name, claimed, high, "max", "claimed area", data,
                 tol=_window(spec, rel_tol * high, high, claimed, data, None if two else own_rounding)[0])
    if over.status == "MISMATCH":
        return mismatch(name, f"claimed area {claimed:,.6g} is above {high:,.6g}, the largest any quadrilateral with "
                              f"these sides{' and this diagonal' if two else ''} has ({reached}): false whatever "
                              f"the shape", over.data)
    if over.status != "CONFIRMED":
        return over
    if two:
        low = figures[1][0]
        for area in (high, low):
            fit = judged(area, first)
            if fit.status == "ERROR":
                return fit
            if fit.status == "CONFIRMED":
                break
        else:
            return mismatch(name, f"claimed area {claimed:,.6g} is neither {high:,.6g} nor {low:,.6g}, the only areas a "
                                  f"quadrilateral with these sides and this diagonal has (the two triangles added, or "
                                  f"one taken from the other): false whatever the shape", dict(data, one_of=[low, high]))
        why = "four sides and a diagonal leave two figures (the triangles added, or one taken from the other)"
        if convex is None and figures[0][1]:
            need, ask = f"quad_convex, or {other}", "Is the figure convex? If that is not known, what is the other diagonal?"
        else:
            need, ask = other, f"What is the other diagonal, {_DIAGONALS[other]}?"
        room = f"The area is {high:,.6g} or {low:,.6g}; claimed {claimed:,.6g} is one of them"
    else:
        why = "four sides do not fix a quadrilateral"
        if convex is False:
            need, ask = "quad_diagonal with quad_diagonal_2", "What are the two diagonals?"
        else:
            need = "quad_diagonal" if convex else "quad_diagonal with quad_convex"
            ask = "What is the diagonal from the a-d corner to the b-c corner" + ("?" if convex else ", and is the figure convex?")
            if cyclic is None:
                need, ask = "quad_cyclic, or " + need, "Do the corners lie on one circle? If not, w" + ask[1:]
        room = f"The area is above 0 and at most {high:,.6g} ({reached}); claimed {claimed:,.6g} is within that"
    limit: Dict[str, Any] = {
        "what": "area", "above": 0.0, "at_most": high, "reached": reached,
        "holds_for": "every quadrilateral with these four sides in this order" + (" and this diagonal" if two else "")}
    if two:
        limit["one_of"] = [low, high]
    example = dict(_QUAD_EXAMPLE, quad_diagonal_2=20) if "quad_convex" not in need and (two or convex is False) \
        else dict(_QUAD_EXAMPLE, quad_convex=True)
    return na(name, f"{why}. Missing: {need}. {room}: neither confirmed nor refuted",
              dict(data, limit=limit, need=need, framing_question=ask, example=example))


_RULES = [
    (("quad_a", "quad_b", "quad_c", "quad_d", "claimed_quad_area"), verify_quadrilateral_area),
    (lambda gv: ("coordination" in gv and "claimed_central_angle_deg" in gv), verify_coordination_geometry),
    (lambda gv: (all(k in gv for k in ("tri_a", "tri_b", "tri_c", "claimed_valid_triangle"))), verify_triangle_inequality),
    (lambda gv: (all(k in gv for k in ("pyth_a", "pyth_b", "pyth_c", "claimed_right_triangle"))), verify_pythagorean),
    (lambda gv: ("polygon_n" in gv and "claimed_interior_angle_sum_deg" in gv), verify_polygon_angle_sum),
    (lambda gv: ("circle_radius" in gv and (
        "claimed_circle_area" in gv or "claimed_circle_circumference" in gv
    )), verify_circle_properties),
    (lambda gv: ((gv.get("rect_length") is not None or gv.get("rect_l") is not None) and (
        gv.get("rect_width") is not None or gv.get("rect_w") is not None
    ) and (
        gv.get("claimed_rect_area") is not None or gv.get("claimed_rect_perimeter") is not None
    )), verify_rectangle_properties),
    (lambda gv: (gv.get("sphere_radius") is not None and (
        gv.get("claimed_sphere_volume") is not None
        or gv.get("claimed_sphere_surface_area") is not None
    )), verify_sphere_properties),
    (lambda gv: (gv.get("cyl_radius") is not None and gv.get("cyl_height") is not None and gv.get("claimed_cyl_volume") is not None), verify_cylinder_properties),
    (lambda gv: (gv.get("cube_side") is not None and (
        gv.get("claimed_cube_volume") is not None or gv.get("claimed_cube_surface_area") is not None
    )), verify_cube_properties),
]


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    return dispatch(packet, 'GEOM_VERIFY', _RULES, domain='geometry', none_reason='no GEOM_VERIFY artifacts present')


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "triangle", "rectangle", "circle", "area", "perimeter", "angle", "angles", "radius", "diameter", "hypotenuse",
    "pythagorean", "cube", "volume", "cubic", "sphere", "cylinder", "prism", "surface area", "circumference",
    "right triangle", "right angle", "isosceles", "equilateral", "scalene", "legs", "ladder", "leaning",
    "interior angles", "polygon", "quadrilateral", "pentagon", "hexagon", "heptagon", "octagon", "nonagon",
    "decagon",
)
