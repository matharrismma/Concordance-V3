"""Domain resolver — the verify member's next hop, deterministic and model-free.

The Router (router.py) names the MEMBER ("this is a checkable claim -> verify"). This names the
DOMAIN within verify: a plain-language claim -> which of the deterministic verifiers should see it.
No model, like everything else in the body — the signal comes entirely from the verifiers' OWN
vocabulary, harvested statically from source so it can never drift from what actually exists:

  1. the registry aliases (VERIFIERS keys: "mortgage"->real_estate, "heat"->thermodynamics) — a
     hand-curated keyword map already, weight 3;
  2. each module's `verify_*` function names ("verify_molar_mass" -> "molar mass"), weight 2;
  3. distinctive words in each module's docstring, inverse-domain-frequency weighted (a word in one
     domain scores; a word in twenty is generic and nearly free), weight 1.

Sources are read by parsing the .py files (ast), never by importing them, so the package keeps its
lazy-import property (sympy/scipy stay unloaded). Two rules carried from the Router: crisis is never
routed here (callers check is_crisis first; we re-check to be safe), and genuine ambiguity ASKS — a
near-tie returns no single decision and the candidates, never a guess. Every candidate carries the
literal terms that matched, because a rule-based resolver can always show its work.
"""
from __future__ import annotations

import ast
import math
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .verifiers import VERIFIERS

# ORTHOGONALIZE THE DOMAIN BASIS (DESIGN_FROM_THE_DOTS lever 2). The domain vectors share phrases — the
# Gram off-diagonals, which show up as cross-talk (the runner-up crowding the leader). Down-weight each
# phrase by HOW MANY domains carry it, so a domain scores on what is DISTINCT to it (common-mode removal).
# A phrase in one domain is untouched (82% of them); a shared phrase contributes less to each, so the
# correct domain's own vocabulary wins the margin. Default ON; CONCORDANCE_DECORR=off restores the flat
# basis. Measured on the recall families: cross-talk 0.270->0.225, invariance 96.9%->99.0%.
_DECORR = (os.environ.get("CONCORDANCE_DECORR", "idf").strip().lower() not in ("off", "0", "false", "none"))

# Words too generic to distinguish a domain — verifier docstrings all share them.
_STOP = frozenset("""
the a an and or of to in on for with without by from as is are be was were been it its this that
these those at into over under not no yes if then else when while each per via not value values
check checks verify verifies verified verifier claim claimed result results compute computed
packet spec domain test tests data number numbers given return returns true false must may can
one two three any all some none only same other another here there which what whom they their
within across between against never always exact exactly deterministic input output run runs field
fields key keys list set string float int bool dict object kind type name names
""".split())

_WORD = re.compile(r"[a-z][a-z0-9_]{2,}")
_INCLUDE_DOCSTRINGS = True           # source (3); toggled off in tuning to isolate its signal/noise

# source (4): the everyday vocabulary a person actually uses for each domain — the bridge the
# aliases/function-names can't build ("convert"->units, "joist"->construction, "half life"->nuclear).
# Hand-curated from how the domains are spoken, NOT reverse-engineered from any test set; auditable,
# version-controlled, and still only a CONFIRM-menu (the person picks). A term may list under several
# domains when it is genuinely shared (the menu then offers both). Phrases are <=3 words, tokens >=3
# chars (one- and two-letter cues like "f-stop" don't tokenize, so they're spelled out: "aperture").
# Each domain keeps its own, as VOCABULARY in its verifier module (2026-12-16), read here from the source.


def vocabulary_of(source: Path) -> Tuple[str, ...]:
    """A verifier module's VOCABULARY, read from its source without importing it; () where it declares none."""
    try:
        tree = ast.parse(source.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return ()
    for node in tree.body:
        if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "VOCABULARY" for t in node.targets)
                and isinstance(node.value, (ast.Tuple, ast.List))):
            return tuple(e.value for e in node.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str))
    return ()


_SOURCES = Path(__file__).resolve().parent / "verifiers"
_SYNONYMS: Dict[str, Tuple[str, ...]] = {}   # domain -> its VOCABULARY, filled by _build()
Index = Dict[str, Dict[str, float]]   # phrase -> {domain: weight}

_INDEX: Index = {}
_DOMAINS: set = set()
_BUILT = False


def _canon_of(modpath: str) -> str:
    return modpath.rsplit(".", 1)[-1]


def _phrases(text: str, n: int = 3):
    """Unigrams..n-grams of the word tokens in text."""
    toks = _WORD.findall(text.lower())
    for i in range(len(toks)):
        for size in range(1, n + 1):
            if i + size <= len(toks):
                yield " ".join(toks[i:i + size])


def _add(index: Index, phrase: str, domain: str, weight: float) -> None:
    if not phrase:
        return
    index.setdefault(phrase, {})
    index[phrase][domain] = max(index[phrase].get(domain, 0.0), weight)


def _add_names(index: Index, registry: Dict[str, str], said: Dict[str, Tuple[str, ...]]) -> set:
    """The domains a registry names, with each alias (underscores as spaces) and each everyday phrase in `index`. A
    phrase for a domain the registry does not have is ignored."""
    domains = {_canon_of(modpath) for modpath in registry.values()}
    for alias, modpath in registry.items():
        _add(index, alias.replace("_", " "), _canon_of(modpath), 3.0)
    for dom in domains & said.keys():
        for term in said[dom]:
            # Normalize exactly as _phrases tokenizes a query (3+ letter words, at most 3 of them). A curated
            # phrase stored RAW with a short word in it ("speed of light", "day of the week") could never
            # match a query and was a silent dead entry — 20 of 550 were (issue #22). Longer than the
            # n-gram window is dead too, so it is skipped rather than stored.
            term_n = " ".join(_WORD.findall(term.lower()))
            if term_n and len(term_n.split()) <= 3:
                _add(index, term_n, dom, 3.0)
    return domains


def _add_checks(index: Index, source: Path, dom: str) -> str:
    """Each verify_* / check_* function a verifier defines, as a phrase and as its words. Returns the module's docstring,
    or nothing where the source cannot be read."""
    try:
        tree = ast.parse(source.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return ""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for pre in ("verify_", "check_", "_verify_"):
                if node.name.startswith(pre):
                    phrase = node.name[len(pre):].replace("_", " ").strip()
                    if phrase and phrase not in _STOP:
                        _add(index, phrase, dom, 2.0)
                        for w in phrase.split():
                            if w not in _STOP and len(w) >= 3:
                                _add(index, w, dom, 1.5)
    return (ast.get_docstring(tree) or "").lower()


def index_of(registry: Dict[str, str], said: Dict[str, Tuple[str, ...]], sources: Path) -> Index:
    """The words that name a host's own verifiers, for resolve_domain(more=...): its registry, the everyday phrases it
    gives for them, and the folder that holds their source."""
    index: Index = {}
    for dom in _add_names(index, registry, said):
        _add_checks(index, sources / f"{dom}.py", dom)
    return index


def _build() -> None:
    """Build the phrase->domain weight index once, from static source (no imports)."""
    global _BUILT
    if _BUILT:
        return
    _SYNONYMS.update({dom: vocabulary_of(_SOURCES / f"{dom}.py")
                      for dom in {_canon_of(modpath) for modpath in VERIFIERS.values()}})
    _DOMAINS.update(_add_names(_INDEX, VERIFIERS, _SYNONYMS))
    doc_terms: Dict[str, Dict[str, int]] = {}   # domain -> {word: count}
    for dom in sorted(_DOMAINS):
        # module docstring words (counted now, idf-weighted after the full pass)
        counts: Dict[str, int] = {}
        for w in _WORD.findall(_add_checks(_INDEX, _SOURCES / f"{dom}.py", dom)):
            if w in _STOP or len(w) < 4:
                continue
            counts[w] = counts.get(w, 0) + 1
        doc_terms[dom] = counts

    # inverse domain frequency for docstring words: a word in few domains is distinctive.
    ndom = max(len(_DOMAINS), 1)
    df: Dict[str, int] = {}
    for counts in doc_terms.values():
        for w in counts:
            df[w] = df.get(w, 0) + 1
    if _INCLUDE_DOCSTRINGS:
        for dom, counts in doc_terms.items():
            for w, c in counts.items():
                if df[w] >= max(6, ndom // 10):
                    continue   # appears in many domains -> generic prose/code leak, skip at the source
                               # (the tuning queue showed canonical/match/engine/physical/arithmetic...
                               #  were routing noise; no real term spans 7+ of 77 unrelated domains)
                idf = math.log(ndom / (df[w] + 0.5))
                _add(_INDEX, w, dom, min(1.0, 0.25 * idf) + 0.05 * min(c, 3))

    # ORTHOGONALIZE THE DOMAIN BASIS — the final pass over the whole index (aliases + synonyms +
    # function names + docstrings), so EVERY shared phrase is decorrelated, not only the docstring words.
    # Down-weight by domain-frequency: a phrase in one domain is untouched; a phrase in d domains keeps
    # log(1 + N/d)/log(1 + N). This shrinks the Gram off-diagonals (cross-talk) without discarding any
    # domain — the distinctive vocabulary that clears the floor is df=1 and stays at full strength.
    if _DECORR:
        nd = max(len(_DOMAINS), 1)
        denom = math.log(1 + nd)
        for _p, _doms in _INDEX.items():
            _dfreq = len(_doms)
            if _dfreq <= 1:
                continue
            _f = math.log(1 + nd / _dfreq) / denom
            for _d in _doms:
                _doms[_d] *= _f
    _BUILT = True


# A claim can be bare arithmetic with no domain word at all ("40 + 60 + 25 = 125", "5! = 120",
# "sqrt(144) = 12", "pi is 3.14159"): no vocabulary to match, but the STRUCTURE names the
# destination — route by the shape of the key (radix), not by scanning the corpus. This is a
# FALLBACK, consulted only when the vocabulary did not reach the floor, so a real domain word
# always wins. The hyphen is deliberately NOT an operator here: "2026-05-02" is a date, not a
# subtraction, and none of the bare-arithmetic forms need subtraction.
_ARITH_OP = re.compile(r"\d\s*[+*/×÷^%]\s*\d")
_ARITH_WORD = re.compile(r"\d\s*(?:x|times|divided by|plus|minus)\b|\bto the power\b"
                         r"|\bsquare root\b|\bsqrt\b|\d\s*%|\bpercent\b")
_ARITH_BANG = re.compile(r"\d\s*!")
_ARITH_CONST = re.compile(r"\b(?:pi|tau|phi|euler)\b")


def _structural(text: str) -> Optional[str]:
    """The domain a bare numeric claim computes to, or None — shape only, never vocabulary.
    A factorial bang -> number_theory; arithmetic, roots, powers, percent, a named constant ->
    mathematics (verify_numeric / verify_equality / verify_number_theory see the actual claim)."""
    s = text.lower()
    if not any(ch.isdigit() for ch in s):
        return None
    if _ARITH_BANG.search(s):
        return "number_theory"
    if _ARITH_OP.search(s) or _ARITH_WORD.search(s) or _ARITH_CONST.search(s):
        return "mathematics"
    return None


def resolve_domain(text: str, k: int = 3, margin: float = 0.34, floor: float = 2.5,
                   more: Optional[Index] = None) -> Dict:
    """Name the verify DOMAIN(s) a plain claim should go to. Model-free; explains itself.

    -> {query, crisis, candidates:[{domain, score, why}], decision, ask, reason}
       decision is the single domain when one clearly leads; otherwise None and ask=True (a near-tie
       or weak signal asks rather than guesses). `why` is the literal terms that matched.
       `more` is a host's own words (index_of), read beside the core's; the core's own are never changed by it.
    """
    _build()
    t = (str(text) if text else "").strip()
    if not t:
        return {"query": "", "crisis": False, "candidates": [], "decision": None,
                "ask": True, "reason": "nothing was brought"}

    # Crisis is never routed to a verifier. Callers check first; we re-check so the resolver is
    # safe to call on its own. Imported from ask (never copied — a duplicated safety list drifts).
    try:
        from .text import is_crisis
        if is_crisis(t):
            return {"query": t, "crisis": True, "candidates": [], "decision": None,
                    "ask": False, "reason": "crisis — real people first, never a verifier"}
    except Exception:
        pass

    scores: Dict[str, float] = {}
    why: Dict[str, List[str]] = {}
    seen_phrase: set = set()
    for phrase in _phrases(t):
        hit = [*_INDEX.get(phrase, {}).items(), *(more or {}).get(phrase, {}).items()]
        if not hit:
            continue
        # a longer phrase that already contributed its words shouldn't be double-paid; we credit the
        # phrase and record it, and let unigram overlaps stand (they reinforce, bounded by weights).
        for dom, w in hit:
            scores[dom] = scores.get(dom, 0.0) + w
            if phrase not in seen_phrase:
                why.setdefault(dom, []).append(phrase)
        seen_phrase.add(phrase)

    if not scores:
        dom = _structural(t)
        if dom:
            return {"query": t, "crisis": False,
                    "candidates": [{"domain": dom, "score": 2.6, "why": ["numeric form"]}],
                    "decision": dom, "ask": False, "reason": f"{dom}: a bare numeric/arithmetic form"}
        return {"query": t, "crisis": False, "candidates": [], "decision": None,
                "ask": True, "reason": "no verifier vocabulary matched — try search, or rephrase"}

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    cands = [{"domain": d, "score": round(s, 2),
              "why": sorted(set(why.get(d, [])), key=lambda p: (-len(p), p))[:6]}
             for d, s in ranked[:k]]

    top_dom, top_score = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    # BORN RULE + LOGARITHMS (Matt, 2026-10-12), SURFACED as a first-class confidence signal: route by
    # amplitude SQUARED, normalized to a probability distribution over the candidates; entropy (logs) is
    # the ambiguity, crosstalk the runner-up's share. The DECISION keeps the proven pairwise margin
    # (lead = 1 - second/top >= margin) — which IS this confidence for two candidates. Measured: swapping
    # the decision to the full-distribution confidence only DEFERS more many-way ties (route 81.4% ->
    # 77.8%) with invariance flat, no clear gain for a resolver the answer path already masks — so the
    # math says keep the decision and EXPOSE the signal (for the FIND door, display, and a future,
    # recall-measured rework). See the validated design in memory.
    amps = [max(0.0, s) ** 2 for _, s in ranked[:max(k, 3)]]
    _Z = sum(amps) or 1.0
    probs = [a / _Z for a in amps]
    entropy = -sum(p * math.log2(p) for p in probs if p > 0.0)
    meta = {"confidence": round(probs[0] if probs else 0.0, 3), "entropy": round(entropy, 3),
            "crosstalk": round(second / top_score, 3) if top_score else 0.0}
    # Name a single domain only when the leader is strong AND clearly ahead; else ask.
    lead = (top_score - second) / top_score if top_score else 0.0
    if top_score >= floor and (len(ranked) == 1 or lead >= margin):
        return {"query": t, "crisis": False, "candidates": cands, "decision": top_dom,
                "ask": False, "reason": f"{top_dom}: matched {cands[0]['why']}", **meta}
    # Basis overlap, not genuine ambiguity: if the SAME term drove both leaders ("molar mass" for
    # chemistry AND periodic_table), that is one signal split across overlapping domains, not two
    # interpretations — route to the stronger. The sine/cosine lesson: this tie is non-orthogonality,
    # not a real choice, and either verifier would see the same claim. A near-tie driven by
    # DIFFERENT terms is a real ambiguity and still asks, below.
    if top_score >= floor and len(cands) > 1 and (set(cands[0]["why"]) & set(cands[1]["why"])):
        return {"query": t, "crisis": False, "candidates": cands, "decision": top_dom, "ask": False,
                "reason": f"{top_dom}: {cands[0]['why']} (shared term across overlapping domains, strongest wins)", **meta}
    # Vocabulary was too weak to name a domain (below the floor): try the structural form before
    # giving up. A genuine near-tie between real domains (top >= floor) still asks — never guessed.
    if top_score < floor:
        dom = _structural(t)
        if dom:
            return {"query": t, "crisis": False,
                    "candidates": [{"domain": dom, "score": 2.6, "why": ["numeric form"]}] + cands,
                    "decision": dom, "ask": False, "reason": f"{dom}: a bare numeric/arithmetic form", **meta}
    return {"query": t, "crisis": False, "candidates": cands, "decision": None, "ask": True,
            "reason": "more than one domain fits — ask which: " + ", ".join(c["domain"] for c in cands), **meta}


def domains() -> List[str]:
    """Every canonical verify domain the resolver can name."""
    _build()
    return sorted(_DOMAINS)
