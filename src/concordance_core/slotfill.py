"""SLOT-FILLERS — the second stage of the front-door funnel (2026-10-07).

The auditor's extractors (audit._EXTRACTORS) are word-order regexes: "a 2 kg object at 3 m/s has kinetic
energy 9 J" is caught, "the kinetic energy of a 2 kg mass at 3 m/s is 9 J" is not — same engine, same
numbers, inverted phrasing. And 67 of the 80 verified domains had no extractor at all: Ohm's law, escape
velocity, a molar mass by its NAME. Measured live 2026-10-07: 3 of 10 reasonable claims reached a verifier.

A slot-filler is anchored on UNITS, not word order. Volts, amps and ohms in one sentence are Ohm's law
whatever order they come in; kg, m/s and joules beside the words "kinetic energy" are ½mv². The packet keys
are filled from the unit each number carries, so the claim verb's position does not matter. Each filler
keeps the auditor's asymmetry: every slot must be present exactly once, or NOTHING is extracted — a miss
stays a miss, never a guess.

Two FOUND tables feed computed verifiers (receipts, never lookups): COMPOUNDS names a formula for a common
substance ("water" -> H2O; the periodic_table verifier then COMPUTES the molar mass), BODIES names a mass
and radius for a world ("earth"; the astronomy verifier then COMPUTES the escape velocity through G). A name
not in a table is not extracted. Nothing here parses a word as a formula — the pinned discipline of
_x_molar_mass stands; this is a lookup beside it, under its own extractor name.

Each filler returns [(quote, domain, spec)] exactly as an audit extractor does; audit registers them AFTER
its own, so a sentence both catch is deduped to the original (same domain + spec). Pure; no corpus, no IO.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

_N = r"(\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?)"
# CLAUSES, not sentences (P2, 2026-10-23): a compound sentence ("Water boils at 90 °C, and the kinetic energy
# of a 2 kg object at 3 m/s is 12 J") used to be quoted WHOLE as one claim, so the unchecked first clause was
# reported as covered. Fillers now work per clause and quote only the span their slots actually touched.
_SENT = re.compile(r"[.;\n]+|,\s+(?:and|but|while|whereas|so)\b")
_BARE_CONJ = re.compile(r"\s+(?:and|but|while|whereas)\s+")
_CLAUSE_VERB = re.compile(r"\b(?:is|are|was|were|has|have|had|equals?|draws|feels|weighs|measures|comes\s+to|"
                          r"totals?|=)\b|=", re.I)


def _clauses(text: str) -> List[str]:
    """Split on sentence ends and comma-conjunctions always; on a bare conjunction only when the left side is
    already a complete claim (has a verb) — so "a 10 ohm and a 20 ohm resistor" stays one clause."""
    out: List[str] = []
    for sent in _SENT.split(text or ""):
        parts = _BARE_CONJ.split(sent)
        cur = parts[0]
        for nxt in parts[1:]:
            if _CLAUSE_VERB.search(cur):
                out.append(cur); cur = nxt
            else:
                cur = cur + " and " + nxt
        out.append(cur)
    return out


def _tight(sent: str, *matches: Optional[re.Match]) -> str:
    """The quote for a filled claim: the span from the first matched slot to the last, extended left to the
    start of the clause's key phrase when that phrase precedes the slots. Never the whole sentence."""
    ms = [m for m in matches if m is not None]
    if not ms:
        return _quote(sent)
    a = min(m.start() for m in ms); b = max(m.end() for m in ms)
    return _quote(sent[a:b])


def _f(s: str) -> float:
    return float(s.replace(",", "").replace(" ", ""))


def _quote(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()[:160]


def _one(pattern: str, sent: str) -> Optional[re.Match]:
    """The single match of a unit-anchored number in a sentence, or None if there are 0 or 2+."""
    ms = list(re.finditer(pattern, sent, re.I))
    return ms[0] if len(ms) == 1 else None


# ── FOUND tables ───────────────────────────────────────────────────────────────────────────────────────
# Common substances by their everyday name -> molecular formula (IUPAC / standard chemistry). The formula
# is what the periodic_table verifier computes from; the name is only the key.
COMPOUNDS: Dict[str, str] = {
    "water": "H2O", "carbon dioxide": "CO2", "carbon monoxide": "CO", "methane": "CH4", "ammonia": "NH3",
    "glucose": "C6H12O6", "sucrose": "C12H22O11", "table salt": "NaCl", "sodium chloride": "NaCl",
    "ethanol": "C2H6O", "ethyl alcohol": "C2H6O", "methanol": "CH4O", "acetic acid": "C2H4O2",
    "sulfuric acid": "H2SO4", "sulphuric acid": "H2SO4", "hydrochloric acid": "HCl", "nitric acid": "HNO3",
    "sodium hydroxide": "NaOH", "potassium hydroxide": "KOH", "sodium bicarbonate": "NaHCO3",
    "baking soda": "NaHCO3", "hydrogen peroxide": "H2O2", "ozone": "O3", "oxygen": "O2", "nitrogen": "N2",
    "hydrogen": "H2", "chlorine": "Cl2", "propane": "C3H8", "butane": "C4H10", "benzene": "C6H6",
    "urea": "CH4N2O", "caffeine": "C8H10N4O2", "aspirin": "C9H8O4", "nitrous oxide": "N2O",
    "sulfur dioxide": "SO2", "nitrogen dioxide": "NO2", "hydrogen sulfide": "H2S", "silica": "SiO2",
    "quartz": "SiO2", "lime": "CaO", "quicklime": "CaO", "limestone": "CaCO3", "calcium carbonate": "CaCO3",
    "magnesium oxide": "MgO", "iron oxide": "Fe2O3", "rust": "Fe2O3", "potassium nitrate": "KNO3",
}

# Worlds by name -> (mass kg, mean radius m). NASA planetary fact sheets (nssdc.gsfc.nasa.gov); the
# astronomy verifier computes v = sqrt(2 G M / r) from these through the one constant source.
BODIES: Dict[str, Tuple[float, float]] = {
    "earth": (5.9722e24, 6.371e6), "moon": (7.346e22, 1.7374e6), "mars": (6.4171e23, 3.3895e6),
    "venus": (4.8675e24, 6.0518e6), "mercury": (3.3011e23, 2.4397e6), "jupiter": (1.8982e27, 6.9911e7),
    "saturn": (5.6834e26, 5.8232e7), "sun": (1.9885e30, 6.957e8), "uranus": (8.6810e25, 2.5362e7),
    "neptune": (1.02413e26, 2.4622e7),
}

_SPEED_UNIT = {"km/s": 1000.0, "kilometers per second": 1000.0, "kilometres per second": 1000.0,
               "m/s": 1.0, "meters per second": 1.0, "metres per second": 1.0}


# ── fillers ────────────────────────────────────────────────────────────────────────────────────────────
def x_ohms_law(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """Volts, amps and ohms in ONE sentence, any order, each exactly once -> electrical Ohm's law
    (V = I R). The spelled unit "ohm(s)"/Ω is required, which marks the sentence electrical, so the bare
    V/A after a number is unambiguous there. Two of a kind (a divider: 10 ohm and 20 ohm) -> nothing."""
    out = []
    for sent in _clauses(text):
        if not re.search(r"\bohms?\b|Ω", sent, re.I):
            continue
        v = _one(_N + r"\s*(?:volts?|V)\b", sent)
        i = _one(_N + r"\s*(?:amps?|amperes?|A)\b", sent)
        r = _one(_N + r"\s*(?:ohms?|Ω)\b", sent)
        _kw = re.search(r"\b(?:ohm'?s?\s+law|resistance|current|voltage)\b", sent, re.I)
        if not (v and i and r):
            continue
        out.append((_tight(sent, _kw, v, i, r), "electrical",
                    {"ELEC_VERIFY": {"voltage_V": _f(v.group(1)), "current_A": _f(i.group(1)),
                                     "resistance_ohm": _f(r.group(1))}}))
    return out


def x_kinetic_energy_units(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """kg, m/s and J/joules in ONE sentence that says "kinetic energy", any order -> physics ½mv²."""
    out = []
    for sent in _clauses(text):
        _kw = re.search(r"\bkinetic\s+energy\b", sent, re.I)
        if not _kw:
            continue
        m = _one(_N + r"\s*(?:kg|kilograms?)\b", sent)
        v = _one(_N + r"\s*(?:m/s|meters?\s+per\s+second|metres?\s+per\s+second)\b", sent)
        e = _one(_N + r"\s*(?:J|joules?)\b", sent)
        if not (m and v and e):
            continue
        out.append((_tight(sent, _kw, m, v, e), "physics",
                    {"PHYS_VERIFY": {"mass_kg": _f(m.group(1)), "velocity_m_per_s": _f(v.group(1)),
                                     "claimed_kinetic_energy_J": _f(e.group(1)),
                                     "claimed_kinetic_energy_as_written": e.group(1)}}))
    return out


def x_force_units(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """kg, m/s² and N in ONE sentence that says "force" or "accelerat…", any order -> Newton's F = m·a.
    The regex extractor _x_physics_force catches only "M kg at A m/s² exerts F N"; this catches the
    inverted orders ("under a force of F N, an M kg mass accelerates at A m/s²"). The three units anchor
    it and each must appear exactly once, so a wrong force breaks honestly — never a guess, never a false
    pass. Mirrors x_kinetic_energy_units; no m/s velocity slot, so no m/s-vs-m/s² collision."""
    out = []
    for sent in _clauses(text):
        _kw = re.search(r"\b(?:force|accelerat\w+)\b", sent, re.I)
        if not _kw:
            continue
        m = _one(_N + r"\s*(?:kg|kilograms?)\b", sent)
        a = _one(_N + r"\s*(?:m/s\^?2|m/s²|m/s/s|met(?:er|re)s?\s+per\s+second\s+squared)\b", sent)
        f = _one(_N + r"\s*(?:N|newtons?)\b", sent)
        if not (m and a and f):
            continue
        out.append((_tight(sent, _kw, m, a, f), "physics",
                    {"PHYS_VERIFY": {"mass_kg": _f(m.group(1)), "acceleration_m_per_s2": _f(a.group(1)),
                                     "claimed_force_N": _f(f.group(1))}}))
    return out


def x_kinematics_units(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """v0 (m/s), a (m/s²), t (s) and d (m) in ONE clause that says "accelerat…", any order -> physics
    d = v0·t + ½·a·t². The regex _x_kinematics catches only the in-order "starting at … accelerating
    at … for … s … travels … m"; this catches the inverted orders. The four units overlap in text
    (m/s² contains m/s contains m; "s" sits inside "m/s"), so each pattern uses a lookahead to claim
    only its own unit — m/s not before ²///, bare metres not before / or "per", seconds as a whole
    number-word. Each slot must be present exactly once or nothing is extracted; a wrong displacement
    breaks honestly. The verdict value (d) is handed over as the verifier computes it."""
    out = []
    for sent in _clauses(text):
        _kw = re.search(r"\baccelerat\w+\b", sent, re.I)
        if not _kw:
            continue
        v0 = _one(_N + r"\s*(?:m/s(?![\^2²/])|met(?:er|re)s?\s+per\s+second(?!\s+squared))\b", sent)
        a = _one(_N + r"\s*(?:m/s\^?2|m/s²|m/s/s|met(?:er|re)s?\s+per\s+second\s+squared)\b", sent)
        t = _one(_N + r"\s*(?:s|sec|seconds?)\b", sent)
        d = _one(_N + r"\s*(?:m|met(?:er|re)s?)\b(?!/|\s*\^|\s+per)", sent)
        if not (v0 and a and t and d):
            continue
        out.append((_tight(sent, _kw, v0, a, t, d), "physics",
                    {"PHYS_VERIFY": {"v0": _f(v0.group(1)), "a": _f(a.group(1)), "t": _f(t.group(1)),
                                     "claimed_displacement": _f(d.group(1))}}))
    return out


_MM_NAMED = re.compile(r"\bmolar\s+mass\s+of\s+(?:the\s+)?([a-z][a-z \-]{1,30}?)\s+(?:is|=|equals)\s*(?:about|approximately|roughly|~|≈)?\s*"
                       + _N + r"\s*(?:g\s*/\s*mol|grams?\s+per\s+mole?)?", re.I)


def x_molar_mass_named(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """"the molar mass of water is 18.015 g/mol" — a NAME found in COMPOUNDS -> its formula -> the
    periodic_table molar-mass verifier computes it. A name not in the table is not extracted."""
    out = []
    for m in _MM_NAMED.finditer(text or ""):
        name = re.sub(r"\s+", " ", m.group(1).strip().lower())
        formula = COMPOUNDS.get(name)
        if not formula:
            continue
        out.append((_quote(m.group(0)), "periodic_table",
                    {"PT_VERIFY": {"formula": formula, "claimed_molar_mass": _f(m.group(2)), "named": name,
                                   "claimed_literal": m.group(2)}}))      # the one rule (2026-10-08, H6)
    return out


_EV = re.compile(r"\bescape\s+velocity\s+(?:of|from|for|on)\s+(?:the\s+)?([a-z]+)\b[^.;\n]{0,40}?"
                 r"(?:is|=|equals|about|approximately|roughly|~|≈)\s*(?:about|approximately|roughly|~|≈)?\s*"
                 + _N + r"\s*(km/s|kilomet(?:er|re)s\s+per\s+second|m/s|met(?:er|re)s\s+per\s+second)\b", re.I)


def x_escape_velocity(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """"the escape velocity of earth is 11.2 km/s" — a world found in BODIES -> astronomy computes
    v = sqrt(2 G M / r). The claim is handed over AS WRITTEN ("11.2 km/s") so the verifier can judge it at
    the precision the person stated (see verifiers.base.stated_tolerance)."""
    out = []
    for m in _EV.finditer(text or ""):
        body = m.group(1).lower()
        if body not in BODIES:
            continue
        unit = re.sub(r"\s+", " ", m.group(3).lower())
        factor = _SPEED_UNIT.get(unit) or (1000.0 if unit.startswith("kilo") else 1.0)
        mass, radius = BODIES[body]
        out.append((_quote(m.group(0)), "astronomy",
                    {"ASTRO_VERIFY": {"escape_mass_kg": mass, "escape_radius_m": radius,
                                      "claimed_escape_velocity_m_s": _f(m.group(2)) * factor,
                                      "claimed_escape_velocity_as_written": f"{m.group(2)} {unit}",
                                      "body": body}}))
    return out


# ── MONEY, IN ANY WORD ORDER (2026-12-15) ──────────────────────────────────────────────────────────────
# The four money checks the auditor reads from prose — a monthly loan payment, compound growth, loan-to-value and
# debt-service coverage — were each one fixed-order regex, so "My mortgage is $300,000 at 6% for 30 years and the
# payment is $1,798.65 a month" reached nothing while "a $300,000 mortgage at 6% for 30 years is $1,798.65 a month"
# held. These read every number in the SENTENCE once and sort it by what it carries — a % is a rate, a number with
# years/months is a term, a number before "a month" is a monthly amount, anything else is an amount — then fill the
# packet from the labels beside the amounts. Each slot must be filled exactly once or nothing is extracted: a house
# price beside a loan amount and a payment is three amounts, which is ambiguous, so it stays unread.
# They work per sentence, not per clause: "the mortgage is X ... and the payment is Y" is one claim split by "and".
# A scale is read the way the person wrote it: "$300k", "300k", "$1.2 million". A rate stated per month ("0.5% a
# month") is not an annual rate, and is not read.
_MSENT = re.compile(r"\.(?=\s|$)|[;!?\n]")
_MNUM = re.compile(
    r"(?<![\w.,])(?P<cur>\$\s*)?(?P<n>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?![\d,]*\d)"
    r"(?P<scale>\s*(?:thousand|million|billion|trillion)\b|(?<=\d)k\b|(?<=\d)(?:mm|m|mn|b|bn)\b(?<=\w))?", re.I)
_MSCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "trillion": 1e12,
           "billion": 1e9}
_PCT_AFTER = re.compile(r"\s*(?:%|percent\b|per\s*cent\b)", re.I)
_PER_MONTH_RATE = re.compile(r"\s*(?:%|percent|per\s*cent)\s*(?:a|per|each|every)\s+month\b|"
                             r"\s*(?:%|percent|per\s*cent)\s*monthly\s+(?:rate|interest)\b", re.I)
_TERM_AFTER = re.compile(r"[\s-]*(?P<u>years?|yrs?|months?|mos?)\b(?!\s*(?:old|ago))|"
                         r"\s+(?:monthly\s+)?(?P<p>payments|installments)\b", re.I)
_MONTHLY_AFTER = re.compile(r"\s*(?:(?:a|per|/|each|every)\s*(?:month|mo)\b|monthly\b)", re.I)
_HEDGE_W = r"(?:about|around|roughly|approximately|approx\.?|nearly|almost|~|≈)?\s*"


def _msentences(text: str) -> List[Tuple[int, str]]:
    """(offset, sentence) — a period ends a sentence only before a space or the end, so 6.5% and $1,798.65 stay whole."""
    out, start = [], 0
    for m in _MSENT.finditer(text or ""):
        out.append((start, text[start:m.start()])); start = m.end()
    out.append((start, (text or "")[start:]))
    return [(o, s) for o, s in out if s.strip()]


def _mnumbers(sent: str) -> List[Dict[str, Any]]:
    """Every number in a sentence, once, sorted by what it carries: rate, term, monthly or amount."""
    out = []
    for m in _MNUM.finditer(sent):
        scale_w = (m.group("scale") or "").strip().lower()
        if scale_w in ("m", "mm", "mn", "b", "bn") and not m.group("cur"):
            scale_w = ""          # a bare "5 m" is metres, a bare "5 b" nothing: a one-letter scale needs the $
        end = m.end() if scale_w else m.end("n")
        rest = sent[end:]
        d = {"start": m.start(), "end": end, "text": sent[m.start("n"):end].strip(), "cur": bool(m.group("cur")),
             "value": float(m.group("n").replace(",", "")) * _MSCALE.get(scale_w, 1.0)}
        if _PCT_AFTER.match(rest):
            d["kind"] = "monthly_rate" if _PER_MONTH_RATE.match(rest) else "rate"
            d["end"] = end + _PCT_AFTER.match(rest).end()
        elif not d["cur"] and not scale_w and _TERM_AFTER.match(rest):
            t = _TERM_AFTER.match(rest)
            d["kind"] = "term"
            d["months"] = d["value"] * 12 if (t.group("u") or "").lower().startswith(("y",)) else d["value"]
            d["end"] = end + t.end()
        elif _MONTHLY_AFTER.match(rest):
            d["kind"] = "monthly"
            d["end"] = end + _MONTHLY_AFTER.match(rest).end()
        else:
            d["kind"] = "amount"
        out.append(d)
    return out


def _mquote(text: str, off: int, sent: str, spans: List[Tuple[int, int]]) -> str:
    a = min(x for x, _ in spans); b = max(y for _, y in spans)
    return _quote(text[off + a: off + b])


def _nearest_label(sent: str, num: Dict[str, Any], labels: Dict[str, "re.Pattern[str]"], reach: int = 40):
    """The label whose word sits nearest the number, before or after it, within `reach` characters; None on a tie."""
    best: List[Tuple[int, str, int, int]] = []
    for name, rx in labels.items():
        for m in rx.finditer(sent):
            if m.end() <= num["start"]:
                dist = num["start"] - m.end()
            elif m.start() >= num["end"]:
                dist = m.start() - num["end"]
            else:
                continue
            if dist <= reach:
                best.append((dist, name, m.start(), m.end()))
    if not best:
        return None
    best.sort()
    if len(best) > 1 and best[1][0] == best[0][0] and best[1][1] != best[0][1]:
        return None
    return best[0]


_LOAN_WORD = re.compile(r"\b(?:mortgage|loan|borrow\w*|financ\w*)\b", re.I)
_CLAIM_VERB_END = re.compile(r"(?:\bis|\bare|\bwas|\bwill\s+be|\bwould\s+be|\bcomes?\s+(?:out\s+)?to|\bworks?\s+out\s+to|"
                             r"\bcosts?|\bmeans|\bof|=|:)\s*" + _HEDGE_W + r"\$?\s*$", re.I)


def x_loan_payment_slots(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """A monthly loan payment in any word order -> real_estate M = P·r(1+r)^n / ((1+r)^n − 1). One sentence with
    a loan word (mortgage, loan, borrowed, financed), one annual rate %, one term (years, months, "30-year",
    "360 payments"), one monthly amount ("$1,798.65 a month", or the amount a "monthly payment" sentence ends on)
    and one other amount, the principal. Anything more or less extracts nothing."""
    out = []
    for off, sent in _msentences(text):
        kw = _LOAN_WORD.search(sent)
        if not kw:
            continue
        nums = _mnumbers(sent)
        rates = [n for n in nums if n["kind"] == "rate"]
        terms = [n for n in nums if n["kind"] == "term"]
        monthly = [n for n in nums if n["kind"] == "monthly"]
        amounts = [n for n in nums if n["kind"] == "amount"]
        if any(n["kind"] == "monthly_rate" for n in nums) or len(rates) != 1 or len(terms) != 1:
            continue
        if not monthly and re.search(r"\bmonthly\b|\bpayments?\b[^.]*\bmonth\b", sent, re.I) and amounts:
            last = max(amounts, key=lambda n: n["start"])
            if _CLAIM_VERB_END.search(sent[:last["start"]]) and last["start"] > max(rates[0]["start"], terms[0]["start"]):
                monthly, amounts = [last], [n for n in amounts if n is not last]
        if len(monthly) == 1 and len(amounts) == 2:
            # a price beside the loan ("a $375,000 house with a $300,000 mortgage"): the principal is the amount
            # whose nearest label is a loan word, and only when the other's nearest label is a price or value word
            labs = [_nearest_label(sent, n, _LTV_LABELS) for n in amounts]
            if all(labs) and {lab[1] for lab in labs} == {"loan", "value"}:
                amounts = [n for n, lab in zip(amounts, labs) if lab[1] == "loan"]
        if len(monthly) != 1 or len(amounts) != 1:
            continue
        pay, princ, rate, term = monthly[0], amounts[0], rates[0], terms[0]
        if princ["value"] <= 0 or rate["value"] <= 0 or term["months"] <= 0:
            continue
        spans = [(kw.start(), kw.end())] + [(n["start"], n["end"]) for n in (pay, princ, rate, term)]
        out.append((_mquote(text, off, sent, spans), "real_estate",
                    {"RE_VERIFY": {"loan_principal": princ["value"], "annual_rate": rate["value"] / 100.0,
                                   "loan_term_months": term["months"], "claimed_monthly_payment": pay["value"]}}))
    return out


_COMPOUND = re.compile(r"\bcompound\w*\b", re.I)
_FREQ = (("continuous", r"\bcontinuous(?:ly)?\b"), (365, r"\bdaily\b"), (52, r"\bweekly\b"),
         (12, r"\bmonthly\b"), (4, r"\bquarterly\b"), (2, r"\bsemi-?\s?annual(?:ly)?\b|\btwice\s+a\s+year\b"),
         (1, r"\b(?:annual(?:ly)?|yearly|once\s+a\s+year)\b"))
_RESULT_BEFORE = re.compile(r"(?:\bgrows?\s+(?:in)?to|\bgrew\s+to|\bbecomes?|\bbecame|\bturns?\s+into|\bend(?:s)?\s+up\s+(?:with|at)|"
                            r"\byou(?:'ll)?\s+(?:get|have)|\bget|\bgives?|\byields?|\bworth|\breach(?:es)?|\btotals?|"
                            r"\bbalance\s+(?:of|is)|\bis\s+now|\bwill\s+be|\bwould\s+be|=)\s*" + _HEDGE_W + r"\$?\s*$", re.I)


def x_compound_interest_slots(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """Compound growth in any word order -> finance A = P(1 + r/n)^(n·t). The word "compound…" is required, as in
    the regex reader: "at 5% for 10 years" alone could be simple interest. One rate %, one term (years, or months
    read as years/12), exactly two amounts, one of them introduced by a result verb ("grows to", "you get",
    "becomes", "worth", "=") — that is the claim, the other the principal. A compounding frequency stated in the
    sentence (monthly, quarterly, daily, …) is read; two frequencies, or "continuously", extract nothing."""
    out = []
    for off, sent in _msentences(text):
        kw = _COMPOUND.search(sent)
        if not kw:
            continue
        nums = _mnumbers(sent)
        rates = [n for n in nums if n["kind"] == "rate"]
        terms = [n for n in nums if n["kind"] == "term"]
        amounts = [n for n in nums if n["kind"] == "amount"]
        if any(n["kind"] in ("monthly_rate", "monthly") for n in nums) or len(rates) != 1 or len(terms) != 1 \
                or len(amounts) != 2:
            continue
        freqs = {f for f, rx in _FREQ if re.search(rx, sent, re.I)}
        if len(freqs) > 1 or "continuous" in freqs:
            continue
        per_year = freqs.pop() if freqs else 1
        results = [n for n in amounts if _RESULT_BEFORE.search(sent[:n["start"]])]
        if len(results) != 1:
            continue
        fv = results[0]
        p = next(n for n in amounts if n is not fv)
        years = terms[0]["months"] / 12.0
        if p["value"] <= 0 or years <= 0:
            continue
        spec = {"principal": p["value"], "rate": rates[0]["value"] / 100.0, "years": years,
                "claimed_future_value": fv["value"], "claimed_future_value_as_written": fv["text"]}
        if per_year != 1:
            spec["compounding_per_year"] = per_year
        spans = [(kw.start(), kw.end())] + [(n["start"], n["end"]) for n in (p, fv, rates[0], terms[0])]
        out.append((_mquote(text, off, sent, spans), "finance", {"FIN_VERIFY": spec}))
    return out


_SIMPLE = re.compile(r"\bsimple\s+interest\b", re.I)


def x_simple_interest_slots(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """Simple interest in any word order -> economics I = P·r·t (2026-12-19: "the simple interest on $12,000 at 6%
    for 3 years is $2,160" reached nothing). The words "simple interest" are required, as "compound…" is for
    compound growth. One rate %, one term, exactly two amounts: the claim is the one a claim verb introduces ("is",
    "comes to", "=", "earns", "you get"; when both are, the one after the rate and term), or in a question that opens
    with "is" the amount it ends on; the other is the principal. Anything more or less extracts nothing."""
    out = []
    for off, sent in _msentences(text):
        kw = _SIMPLE.search(sent)
        if not kw:
            continue
        nums = _mnumbers(sent)
        rates = [n for n in nums if n["kind"] == "rate"]
        terms = [n for n in nums if n["kind"] == "term"]
        amounts = [n for n in nums if n["kind"] == "amount"]
        if any(n["kind"] in ("monthly_rate", "monthly") for n in nums) or len(rates) != 1 or len(terms) != 1 \
                or len(amounts) != 2:
            continue
        claims = [n for n in amounts if _SIMPLE_CLAIM_BEFORE.search(sent[:n["start"]])]
        asked = None
        if not claims and _ASKED.match(sent) and (text or "")[off + len(sent): off + len(sent) + 1] == "?":
            last = max(nums, key=lambda n: n["start"])         # "Is the simple interest on $12,000 ... $2,160?"
            claims = [last] if last in amounts and not sent[last["end"]:].strip() else []
            asked = (len(sent) - len(sent.lstrip()), len(sent) + 1)
        if len(claims) == 2:                                    # "the principal is $12,000 and the interest ... is $2,160"
            after = max(rates[0]["start"], terms[0]["start"])
            claims = [n for n in claims if n["start"] > after]
        if len(claims) != 1:
            continue
        interest = claims[0]
        p = next(n for n in amounts if n is not interest)
        years = terms[0]["months"] / 12.0
        if p["value"] <= 0 or years <= 0:
            continue
        spans = [(kw.start(), kw.end())] + [(n["start"], n["end"]) for n in (p, interest, rates[0], terms[0])]
        if asked:
            spans.append(asked)                                  # the quote keeps "Is ... ?", so it reads again alone
        out.append((_mquote(text, off, sent, spans), "economics",
                    {"ECON_VERIFY": {"principal": p["value"], "rate": rates[0]["value"] / 100.0, "time_years": years,
                                     "claimed_simple_interest": interest["value"]}}))
    return out


_ASKED = re.compile(r"\s*(?:is|was|would|will|does|did)\b", re.I)
_SIMPLE_CLAIM_BEFORE = re.compile(r"(?:\bis|\bwas|\bwill\s+be|\bwould\s+be|\bcomes?\s+(?:out\s+)?to|\bcame\s+to|"
                                  r"\bworks?\s+out\s+to|\btotals?|\bearns?|\bearned|\bpays?|\bpaid|\byou(?:'ll)?\s+(?:get|earn|pay)|"
                                  r"\bgives?|\byields?|\bsimple\s+interest\s+of|=|:)\s*" + _HEDGE_W + r"\$?\s*$", re.I)


_LTV_KW = re.compile(r"\bltv\b|\bloan[-\s]to[-\s]value\b(?:\s+ratio)?", re.I)
_LTV_LABELS = {"loan": re.compile(r"\b(?:loan|mortgage|borrow\w*|financ\w*|debt|owe[ds]?)\b", re.I),
               "value": re.compile(r"\b(?:property|home|hous\w*|place|building|apprais\w*|value[ds]?|worth|price[ds]?|"
                                   r"asset|collateral|car|vehicle)\b", re.I)}
_RATIO_AFTER_KW = re.compile(r"^\s*(?:ratio\s+)?(?:of|is|was|=|:|at|comes\s+to)?\s*(?:an?\s+)?" + _HEDGE_W + r"$", re.I)
_RATIO_BEFORE_KW = re.compile(r"^\s*(?:x\s*)?$", re.I)


def _ratio_by_keyword(sent: str, nums: List[Dict[str, Any]], kw_rx: "re.Pattern[str]", pct_ok: bool):
    """The one number stated as the keyword's value: "LTV of 80%", "80% LTV", "an LTV of 0.8", "1.055x DSCR"."""
    hits = []
    for k in kw_rx.finditer(sent):
        for n in nums:
            if n["kind"] not in ("amount",) + (("rate",) if pct_ok else ()):
                continue
            if n["start"] >= k.end() and _RATIO_AFTER_KW.match(sent[k.end():n["start"]]):
                hits.append(n)
            elif n["end"] <= k.start() and _RATIO_BEFORE_KW.match(sent[n["end"]:k.start()]):
                hits.append(n)
    uniq = {id(n): n for n in hits}
    return list(uniq.values())[0] if len(uniq) == 1 else None


def _masked(sent: str, rx: "re.Pattern[str]") -> str:
    return rx.sub(lambda m: " " * len(m.group(0)), sent)


def x_ltv_slots(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """Loan-to-value in any word order -> real_estate LTV = loan / value. The words "LTV" or "loan-to-value" are
    required and carry the claimed ratio ("an LTV of 80%", "80% LTV", "0.8 loan-to-value"). Exactly two other
    amounts, each labelled by its nearest word: a loan (loan, mortgage, borrowed, owed) and a value (home,
    property, appraised, worth, price, collateral). Two of one label, or an unlabelled amount, extracts nothing."""
    out = []
    for off, sent in _msentences(text):
        kw = _LTV_KW.search(sent)
        if not kw:
            continue
        nums = _mnumbers(sent)
        ratio = _ratio_by_keyword(sent, nums, _LTV_KW, pct_ok=True)
        if ratio is None or any(n["kind"] in ("rate",) and n is not ratio for n in nums):
            continue
        amounts = [n for n in nums if n["kind"] == "amount" and n is not ratio]
        if len(amounts) != 2:
            continue
        plain = _masked(sent, _LTV_KW)
        labelled = {}
        for n in amounts:
            lab = _nearest_label(plain, n, _LTV_LABELS)
            if lab is None or lab[1] in labelled:
                labelled = {}
                break
            labelled[lab[1]] = (n, lab)
        if set(labelled) != {"loan", "value"}:
            continue
        loan, value = labelled["loan"][0], labelled["value"][0]
        raw = ratio["value"]
        ltv = raw / 100.0 if (ratio["kind"] == "rate" or raw > 1.5) else raw
        if value["value"] <= 0:
            continue
        spans = [(kw.start(), kw.end())] + [(n["start"], n["end"]) for n in (loan, value, ratio)] + \
                [(lab[2], lab[3]) for _, lab in labelled.values()]
        out.append((_mquote(text, off, sent, spans), "real_estate",
                    {"RE_VERIFY": {"loan_amount": loan["value"], "appraised_value": value["value"],
                                   "claimed_ltv": ltv}}))
    return out


_DSCR_KW = re.compile(r"\bdscr\b|\bdebt[-\s]service[-\s]coverage\b(?:\s+ratio)?", re.I)
_DSCR_LABELS = {"noi": re.compile(r"\bnoi\b|\bnet\s+operating\s+income\b", re.I),
                "ads": re.compile(r"\b(?:annual\s+)?debt\s+service\b|\bdebt\s+payments?\b", re.I)}


def x_dscr_slots(text: str) -> List[Tuple[str, str, Dict[str, Any]]]:
    """Debt-service coverage in any word order -> real_estate DSCR = NOI / annual debt service. "DSCR" or "debt
    service coverage" is required and carries the claimed ratio; exactly two other amounts, one labelled NOI / net
    operating income and one labelled debt service, each by its nearest label. Anything else extracts nothing."""
    out = []
    for off, sent in _msentences(text):
        kw = _DSCR_KW.search(sent)
        if not kw:
            continue
        nums = _mnumbers(sent)
        ratio = _ratio_by_keyword(sent, nums, _DSCR_KW, pct_ok=False)
        if ratio is None or any(n["kind"] in ("rate", "monthly_rate") for n in nums):
            continue
        amounts = [n for n in nums if n["kind"] == "amount" and n is not ratio]
        if len(amounts) != 2:
            continue
        plain = _masked(sent, _DSCR_KW)
        labelled = {}
        for n in amounts:
            lab = _nearest_label(plain, n, _DSCR_LABELS)
            if lab is None or lab[1] in labelled:
                labelled = {}
                break
            labelled[lab[1]] = (n, lab)
        if set(labelled) != {"noi", "ads"}:
            continue
        noi, ads = labelled["noi"][0], labelled["ads"][0]
        if ads["value"] <= 0:
            continue
        spans = [(kw.start(), kw.end())] + [(n["start"], n["end"]) for n in (noi, ads, ratio)] + \
                [(lab[2], lab[3]) for _, lab in labelled.values()]
        out.append((_mquote(text, off, sent, spans), "real_estate",
                    {"RE_VERIFY": {"net_operating_income": noi["value"], "annual_debt_service": ads["value"],
                                   "claimed_dscr": ratio["value"]}}))
    return out


# The money readers take the place of the four fixed-order regexes in audit._EXTRACTORS, under the same names.
MONEY = (
    ("loan_payment", x_loan_payment_slots),
    ("ltv", x_ltv_slots),
    ("dscr", x_dscr_slots),
    ("compound_interest", x_compound_interest_slots),
    ("simple_interest", x_simple_interest_slots),
)


# (name, fn) — registered by audit after its own extractors; names are what the report shows.
FILLERS = (
    ("ohms_law", x_ohms_law),
    ("kinetic_energy_units", x_kinetic_energy_units),
    ("force_units", x_force_units),
    ("kinematics_units", x_kinematics_units),
    ("molar_mass_named", x_molar_mass_named),
    ("escape_velocity", x_escape_velocity),
)
