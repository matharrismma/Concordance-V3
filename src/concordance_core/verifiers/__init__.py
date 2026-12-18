"""Verifiers — the deterministic checks, one module per domain.

Each domain verifier exposes `run(packet) -> list[VerifierResult]` and is imported LAZILY on first
use. Heavy deps (sympy/scipy/numpy) load only inside the modules that need them.

VERIFIERS maps every domain (canonical name + aliases) to its module. Third-party packs (the .org
application's scripture/theology checks, a customer's own policy checks) register through the
`concordance.verifiers` entry-point group and are merged in by _load_plugins().
"""
from __future__ import annotations

import importlib
import math
import re
from types import ModuleType
from typing import Dict, List, Optional, Tuple

from .base import VerifierResult, VerifierStatus, claims_not_read, confirm, error, is_claim, mismatch, na

_P = "concordance_core.verifiers."

# Domain name (canonical or alias) -> module path. Lazy import on demand.
VERIFIERS: Dict[str, str] = {
    # formal reasoning
    "mathematics": _P + "mathematics", "math": _P + "mathematics",
    "number_theory": _P + "number_theory",
    # get fairly close, with a proven bound (2026-10-09: "What we need is a way to get fairly close.") - the set
    # path's approximation step: anchor + one bounded step, the error a Taylor/Lipschitz remainder.
    "approximation": _P + "approximation", "get_close": _P + "approximation",
    "bounded_estimate": _P + "approximation",
    # change of domain: put the problem in the space where it diagonalizes, solve there, map back (2026-10-09:
    # "putting the problem in a Hilbert Space") - the eigenbasis flip and the Fourier flip.
    "spectral": _P + "spectral", "change_of_domain": _P + "spectral", "eigenbasis": _P + "spectral",
    "diagonalize": _P + "spectral",
    # sound laws: regular correspondences of historical linguistics, verified on cited cognate pairs
    # (2026-10-09: "How do we use this for linguistics?").
    "sound_law": _P + "sound_law", "sound_laws": _P + "sound_law", "grimms_law": _P + "sound_law",
    "historical_linguistics": _P + "sound_law",
    # RH by elimination through the divisor sum (Robin 1984) — a number_theory check, named so the engine
    # routes a Robin query and the nightly benchmark runs it on its own golden (2026-10-05)
    "robin": _P + "number_theory", "robins_inequality": _P + "number_theory",
    # RH by elimination through the prime count (Schoenfeld 1976) — the same window from another side, routed and
    # run nightly like the Robin check (2026-10-05)
    "schoenfeld": _P + "number_theory", "schoenfelds_inequality": _P + "number_theory",
    # the zeros give the primes: the explicit formula (von Mangoldt 1895) and Landau's formula (1912) read the prime
    # powers off the stored zeros and are checked against the sieve (ported from concordance-2, 9735558)
    "explicit_formula": _P + "number_theory", "zeros_to_primes": _P + "number_theory",
    # the zero count N(T) at a great height (Turing's method) — cheap, counts the zeros in the strip, routed and
    # run nightly like the other number_theory marks (2026-10-05)
    "zero_count": _P + "number_theory", "zeta_zero_count": _P + "number_theory",
    # two more RH-equivalent eliminations, same divisor-sum / primorial machinery (2026-10-05)
    "lagarias": _P + "number_theory", "lagarias_inequality": _P + "number_theory",
    "nicolas": _P + "number_theory", "nicolas_criterion": _P + "number_theory",
    # the sight picture: S(T), the signed residual of the zero count, tracked against RH's Selberg envelope
    "count_residual": _P + "number_theory", "s_of_t": _P + "number_theory",
    "combinatorics": _P + "combinatorics",
    # chains of symmetry moves in the cyclic and dihedral groups: compose a word, an element's order and inverse,
    # whether two moves commute (2026-12-18: the reversible-composition task a page on model reasoning set)
    "group_theory": _P + "group_theory", "dihedral": _P + "group_theory", "symmetry_group": _P + "group_theory",
    # the Rational Root Theorem: the complete set of rational roots of an integer-coefficient
    # polynomial, enumerated (p | a_0, q | a_n) and tested exactly (2026-10-12)
    "polynomial": _P + "polynomial", "rational_roots": _P + "polynomial", "rational_root": _P + "polynomial",
    "geometry": _P + "geometry",
    "formal_logic": _P + "formal_logic", "logic": _P + "formal_logic",
    "probability": _P + "probability",
    "statistics": _P + "statistics",
    # the cross-domain answer for Riemann: the zeta zeros' spacings follow random-matrix (GUE) statistics
    # (Montgomery-Odlyzko) — a statistics-domain mark on a number-theory question (2026-10-05)
    "gue": _P + "statistics", "zeta_spacing": _P + "statistics",
    # the path-trajectory floor (Wilson lower bound) — measure what works, earned by evidence (2026-10-06)
    "trajectory": _P + "statistics",
    # "do these independent measurements agree?" — the concordance check lives in statistics
    "measurement_consistency": _P + "statistics",
    "measurement_agreement": _P + "statistics",
    "measurement_concordance": _P + "statistics",
    "linear_algebra": _P + "linear_algebra",
    "information_theory": _P + "information_theory", "info_theory": _P + "information_theory",
    "computer_science": _P + "computer_science", "cs": _P + "computer_science",
    "cryptography": _P + "cryptography", "cryptology": _P + "cryptography",
    "operations_research": _P + "operations_research", "or": _P + "operations_research",
    "optimization": _P + "operations_research",
    "quantum_computing": _P + "quantum_computing", "quantum": _P + "quantum_computing",
    "qc": _P + "quantum_computing",
    # physical sciences
    "physics": _P + "physics",
    "chemistry": _P + "chemistry",
    "atomic": _P + "atomic",
    "molecular_geometry": _P + "molecular_geometry",
    "periodic_table": _P + "periodic_table",
    "physical_constants": _P + "physical_constants",
    "unit_conversion": _P + "units",
    "units": _P + "units",
    "conversion": _P + "units",
    "thermodynamics": _P + "thermodynamics", "thermo": _P + "thermodynamics", "heat": _P + "thermodynamics",
    "nuclear_physics": _P + "nuclear_physics", "nuclear": _P + "nuclear_physics",
    "radioactivity": _P + "nuclear_physics",
    "electrical": _P + "electrical", "electrical_engineering": _P + "electrical",
    "energy": _P + "energy", "power": _P + "energy", "off_grid": _P + "energy",
    "acoustics": _P + "acoustics",
    "optics": _P + "optics",
    "photonics": _P + "photonics", "integrated_photonics": _P + "photonics",
    "optical_engineering": _P + "photonics", "silicon_photonics": _P + "photonics",
    "materials_science": _P + "materials_science", "materials": _P + "materials_science",
    "metallurgy": _P + "materials_science",
    # earth & space
    "astronomy": _P + "astronomy",
    "ephemeris": _P + "ephemeris",
    "geology": _P + "geology", "earth_science": _P + "geology",
    "geography": _P + "geography",
    "meteorology": _P + "meteorology", "weather": _P + "meteorology",
    "hydrology": _P + "hydrology", "water": _P + "hydrology",
    "oceanography": _P + "oceanography", "ocean": _P + "oceanography", "marine_science": _P + "oceanography",
    "soil_science": _P + "soil_science", "soil": _P + "soil_science", "agronomy": _P + "soil_science",
    # life sciences
    "biology": _P + "biology",
    "genetics": _P + "genetics",
    "medicine": _P + "medicine", "clinical": _P + "medicine", "medical": _P + "medicine",
    "nutrition": _P + "nutrition",
    "exercise_science": _P + "exercise_science", "exercise": _P + "exercise_science",
    "ecology": _P + "ecology", "ecosystem": _P + "ecology", "environmental": _P + "ecology",
    "agriculture": _P + "agriculture",
    # applied / human systems
    "finance": _P + "finance",
    "economics": _P + "economics", "economy": _P + "economics", "macro": _P + "economics",
    "micro": _P + "economics",
    "labor": _P + "labor", "labour": _P + "labor", "employment": _P + "labor", "wages": _P + "labor",
    "real_estate": _P + "real_estate", "property": _P + "real_estate", "mortgage": _P + "real_estate",
    "law": _P + "law", "legal": _P + "law", "contract": _P + "law",
    "governance": _P + "governance", "business": _P + "governance",
    "household": _P + "governance", "education": _P + "governance",
    "manufacturing": _P + "manufacturing",
    "construction": _P + "construction", "building": _P + "construction",
    "architecture": _P + "architecture", "building_design": _P + "architecture",
    "structural": _P + "architecture",
    "networking": _P + "networking", "network": _P + "networking",
    "cybersecurity": _P + "cybersecurity", "cyber": _P + "cybersecurity", "infosec": _P + "cybersecurity",
    "document_validation": _P + "document_validation", "doc_validation": _P + "document_validation",
    "calendar_time": _P + "calendar_time", "calendar": _P + "calendar_time", "time": _P + "calendar_time",
    "history_chronology": _P + "history_chronology", "history": _P + "history_chronology",
    "chronology": _P + "history_chronology",
    "sports_analytics": _P + "sports_analytics", "sports": _P + "sports_analytics",
    "photography": _P + "photography", "photo": _P + "photography",
    # humanities
    "linguistics": _P + "linguistics",
    # the computable claims about words, letters and alphabets (linguistics as a strength, 2026-10-08)
    "music_theory": _P + "music_theory", "music": _P + "music_theory",
    "rhetoric": _P + "rhetoric", "argumentation": _P + "rhetoric", "fallacy": _P + "rhetoric",
    "philosophy": _P + "philosophy", "ethics": _P + "philosophy", "epistemology": _P + "philosophy",
    # the fleet turned inward — the library measuring its own finding, on the same terms it
    # holds everyone else to. Registered as an ordinary domain on purpose: our retrieval gets no
    # gentler a verifier than a stranger's chemistry.
    "retrieval": _P + "retrieval", "search_quality": _P + "retrieval",
    "information_retrieval": _P + "retrieval",
    # domains Atlas mapped before the engine could check them — now built from the map's own formulas
    "neuroscience": _P + "neuroscience", "neuro": _P + "neuroscience", "neurophysiology": _P + "neuroscience",
    "electrochemistry": _P + "electrochemistry", "echem": _P + "electrochemistry",
    "condensed_matter": _P + "condensed_matter", "solid_state": _P + "condensed_matter",
    "phonon": _P + "condensed_matter", "phonons": _P + "condensed_matter",   # lattice vibrations live in the solid state
    "game_theory": _P + "game_theory",
    # the Pressure Fighting System's combat grammar, enforced (Matt, 2026-10-06): a closed-set
    # classification of an exchange, MATCH/NO_MATCH, the first link of the chain to optimal
    "pressure_fighting": _P + "pressure_fighting", "combat_grammar": _P + "pressure_fighting",
    # chess — the third game-type witness, the one where optimal is computable (PERFT-proven rules engine
    # in concordance_core/chess.py; this adapter makes a chess claim chain + seal like the others)
    "wordcraft": _P + "wordcraft", "words": _P + "wordcraft", "spelling": _P + "wordcraft", "letters": _P + "wordcraft",
    "public_finance": _P + "public_finance", "bond": _P + "public_finance", "pilot": _P + "public_finance",
    "abatement": _P + "public_finance", "municipal_finance": _P + "public_finance",
    "chess": _P + "chess", "games": _P + "game_theory", "strategy": _P + "game_theory",
    "archaeology": _P + "archaeology", "radiocarbon": _P + "archaeology", "radiometric_dating": _P + "archaeology",
    # the elliptic-curve L-value door for the Birch and Swinnerton-Dyer stick (tick stick, 2026-10-05)
    "elliptic_curves": _P + "elliptic_curves", "elliptic": _P + "elliptic_curves", "bsd": _P + "elliptic_curves",
}

# Witness-surface verifiers — surfaced ONLY when surface == "witness" (the .org overlay).
# The foundation is shared on both surfaces; this governs only what the surface EXPOSES.
# `scripture` (ref resolution) is registered here; it needs the Bible corpus (data/bible_en.jsonl) to answer.
WITNESS_VERIFIERS: Dict[str, str] = {}   # v3: none in core; plugins register via entry points (below)


def _load_plugins() -> None:
    """Third-party verifier packs register under the `concordance.verifiers` entry-point group:
    name = domain (or alias), value = module path exposing run(packet). Loaded once, lazily."""
    global _PLUGINS_LOADED
    if _PLUGINS_LOADED:
        return
    _PLUGINS_LOADED = True
    try:
        from importlib.metadata import entry_points
        for ep in entry_points(group="concordance.verifiers"):
            VERIFIERS.setdefault(ep.name, ep.value)
    except Exception:  # noqa: BLE001 — a broken plugin never breaks the core
        pass


_PLUGINS_LOADED = False

# Cross-cutting verifiers run on every packet. Empty in the secular core.
CROSS_CUTTING_VERIFIERS: tuple = ()

_LOADED_MODULES: Dict[str, ModuleType] = {}


def _resolve(mod_path: Optional[str]) -> Optional[ModuleType]:
    if mod_path is None:
        return None
    cached = _LOADED_MODULES.get(mod_path)
    if cached is not None:
        return cached
    cached = importlib.import_module(mod_path)
    _LOADED_MODULES[mod_path] = cached
    return cached


def _get_module(domain: str) -> Optional[ModuleType]:
    """Resolve a SECULAR domain to its verifier module (lazy). None if unregistered."""
    return _resolve(VERIFIERS.get(domain))


def _get_witness_module(domain: str) -> Optional[ModuleType]:
    """Resolve a plugin-overlay domain to its verifier module (lazy). None if unregistered."""
    return _resolve(WITNESS_VERIFIERS.get(domain))


def run_for_domain(domain: str, packet, surface: str = "secular") -> List[VerifierResult]:
    """Run the verifiers for this domain, and name any claim the packet makes that none of them read. A packet with a
    number that is not finite outside its named claims confirms nothing: every confirmation drawn from it is an error
    (infinite load and inverter ratings 'fit', 2026-12-11). Where that number is NaN, no number at all, a counterexample
    is an error too. Where it is infinite, a counterexample stands: a field not named as a claim may still hold one
    (`to_value`, `true_value`, a conservation's `after`), and a claim of infinity is false."""
    d = (domain or "").lower()
    results = _read(d, packet)
    results = results + claims_not_read(f"{d}.every_claim", lambda swapped: _read(d, swapped), packet, results)
    bad = not_finite_inputs(packet, text=not (VERIFIERS.get(d) or "").endswith(".mathematics"))
    if not bad:
        return results
    why = (", ".join(p for p, _ in bad) + (" is" if len(bad) == 1 else " are") + " not a finite number, and a check "
           "takes finite numbers: nothing is confirmed from this packet")
    voided = ("CONFIRMED", "MISMATCH") if any(nan for _, nan in bad) else ("CONFIRMED",)
    if not any(r.status in voided for r in results):
        return results              # the checks already declined or refused it, in their own words: they stand
    return [error(f"{d}.inputs", why)] + [error(r.name, why) if r.status in voided else r for r in results]


_NOT_FINITE_TEXT = re.compile(r"^\s*[+-]?(?:(inf(?:inity)?)|nan)\s*$", re.I)


def not_finite_inputs(packet, text: bool = True) -> List[Tuple[str, bool]]:
    """Where the packet's INPUTS hold a number that is not finite, as (path, is NaN): a float inf or nan, or (with
    `text`) a string that float() reads as one, "Infinity" or " nan ". Claim fields are left to their checks, where a
    claim of infinity against a finite value is a counterexample (base.band). The mathematics forms read strings as
    expressions, where 'inf' is the symbol ∞, so they are asked with text=False. At most eight, in packet order."""
    out: List[Tuple[str, bool]] = []

    def walk(o, path):
        if len(out) >= 8 or isinstance(o, bool):
            return
        if isinstance(o, float):
            if not math.isfinite(o):
                out.append((path or "the packet", math.isnan(o)))
        elif isinstance(o, str):
            m = _NOT_FINITE_TEXT.match(o) if text else None
            if m:
                out.append((path or "the packet", m.group(1) is None))
        elif isinstance(o, dict):
            for k, v in o.items():
                if not is_claim(k):
                    walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(o, (list, tuple)):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
    walk(packet, "")
    return out


def _read(d: str, packet) -> List[VerifierResult]:
    """The checks themselves: core registry, then entry-point plugins, then spec-defined checks."""
    results: List[VerifierResult] = []
    _load_plugins()
    mod = _get_module(d)
    if mod is not None:
        results.extend(mod.run(packet))
    for cross in CROSS_CUTTING_VERIFIERS:
        results.extend(cross.run(packet))
    # VERIFIERS AS DATA (Gen 3 · 2, 2026-10-04): the admitted specs of this domain, run by the generic
    # evaluator; a result a module already produced shadows the spec's. A domain with no module is
    # served by its specs alone — a new domain without a deploy.
    from . import spec as _spec
    results.extend(_spec.run_for_domain(d, packet, have=(r.name for r in results)))
    return results


__all__ = [
    "VerifierResult", "VerifierStatus", "na", "confirm", "mismatch", "error",
    "run_for_domain", "VERIFIERS", "WITNESS_VERIFIERS", "CROSS_CUTTING_VERIFIERS",
]
