"""SI UNITS — a small, honest unit normalizer: parse a unit expression into a dimension vector and a factor,
convert between expressions of the same dimension, and say NOTHING when it cannot parse.

Why (R4 of docs/archive/PROJECT_REVIEW_2026-10-03.md; Matt, 2026-10-03: "go in order"): since the Fable review a stated
unit that did not string-match the constant's own unit was DECLINED — never a false HOLDS ("299792458 km/s" had
earned one), never a false BROKEN — but the commonest phrasing of a wrong constant, "the speed of light is 150000
km/s", got no verdict at all. With a real normalizer a wrong unit MISMATCHes honestly, a formatting variant
("m s^-1", "J K^-1 mol^-1", "N m^2/kg^2") confirms, and an unknown unit still declines.

Distinct from verifiers/units.py (the CONV_VERIFY route: a claimed conversion equality over compute._UNITS). This
module is the dimensional algebra the constants verifier and the auditor's constant extractor use.

The parser is pure, stdlib only. Dimensions are a vector over the SI base (m, kg, s, A, K, mol, cd); the factor
converts the expression to the coherent SI unit of that dimension. Temperatures with offsets (°C, °F) are not
units of this kind and are not parsed here.

    parse("km/s")            -> ({"m": 1, "s": -1}, 1000.0)
    parse("J/(mol*K)")       -> ({"kg": 1, "m": 2, "s": -2, "mol": -1, "K": -1}, 1.0)
    convert(150000, "km/s", "m/s") -> 150000000.0
    same_dimension("N m^2/kg^2", "m^3/(kg*s^2)") -> True

At the foot, apart from the parser: THE UNIT A NAME CARRIES, two closed tables that name the unit a check recorded
and the unit a field's name ends in, for the derivation's bind.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from ._integer import _exact_integer  # THE RULE (verifiers/_integer.py)

Dims = Dict[str, int]
Parsed = Tuple[Dims, float]

_BASE = ("m", "kg", "s", "A", "K", "mol", "cd")

# symbol -> (dims, factor to coherent SI). Symbols are case-sensitive; names (below) are not.
_SYMBOLS: Dict[str, Parsed] = {
    "1": ({}, 1.0), "dimensionless": ({}, 1.0),
    "m": ({"m": 1}, 1.0), "g": ({"kg": 1}, 1e-3), "s": ({"s": 1}, 1.0), "A": ({"A": 1}, 1.0),
    "K": ({"K": 1}, 1.0), "mol": ({"mol": 1}, 1.0), "cd": ({"cd": 1}, 1.0),
    "N": ({"kg": 1, "m": 1, "s": -2}, 1.0), "J": ({"kg": 1, "m": 2, "s": -2}, 1.0),
    "W": ({"kg": 1, "m": 2, "s": -3}, 1.0), "Pa": ({"kg": 1, "m": -1, "s": -2}, 1.0),
    "C": ({"A": 1, "s": 1}, 1.0), "V": ({"kg": 1, "m": 2, "s": -3, "A": -1}, 1.0),
    "F": ({"kg": -1, "m": -2, "s": 4, "A": 2}, 1.0), "Hz": ({"s": -1}, 1.0),
    "T": ({"kg": 1, "s": -2, "A": -1}, 1.0), "Wb": ({"kg": 1, "m": 2, "s": -2, "A": -1}, 1.0),
    "H": ({"kg": 1, "m": 2, "s": -2, "A": -2}, 1.0), "Ω": ({"kg": 1, "m": 2, "s": -3, "A": -2}, 1.0),
    "ohm": ({"kg": 1, "m": 2, "s": -3, "A": -2}, 1.0),
    "eV": ({"kg": 1, "m": 2, "s": -2}, 1.602176634e-19), "cal": ({"kg": 1, "m": 2, "s": -2}, 4.184),
    "min": ({"s": 1}, 60.0), "h": ({"s": 1}, 3600.0), "hr": ({"s": 1}, 3600.0), "d": ({"s": 1}, 86400.0),
    "mi": ({"m": 1}, 1609.344), "ft": ({"m": 1}, 0.3048), "in": ({"m": 1}, 0.0254), "yd": ({"m": 1}, 0.9144),
    "nmi": ({"m": 1}, 1852.0), "Å": ({"m": 1}, 1e-10), "AU": ({"m": 1}, 1.495978707e11), "ly": ({"m": 1}, 9.4607304725808e15),
    "lb": ({"kg": 1}, 0.45359237), "oz": ({"kg": 1}, 0.028349523125), "t": ({"kg": 1}, 1000.0),
    "L": ({"m": 3}, 1e-3), "l": ({"m": 3}, 1e-3), "ha": ({"m": 2}, 1e4),
    "mph": ({"m": 1, "s": -1}, 0.44704), "kph": ({"m": 1, "s": -1}, 1000.0 / 3600.0), "kn": ({"m": 1, "s": -1}, 1852.0 / 3600.0),
    "bar": ({"kg": 1, "m": -1, "s": -2}, 1e5), "atm": ({"kg": 1, "m": -1, "s": -2}, 101325.0), "psi": ({"kg": 1, "m": -1, "s": -2}, 6894.757293168),
}
# words (any case, singular or plural) -> symbol
_NAMES: Dict[str, str] = {
    "meter": "m", "metre": "m", "second": "s", "sec": "s", "gram": "g", "gramme": "g", "kilogram": "kg", "kilogramme": "kg",
    "ampere": "A", "amp": "A", "kelvin": "K", "mole": "mol", "candela": "cd", "newton": "N", "joule": "J", "watt": "W",
    "pascal": "Pa", "coulomb": "C", "volt": "V", "farad": "F", "hertz": "Hz", "tesla": "T", "weber": "Wb", "henry": "H",
    "henries": "H", "ohm": "ohm", "electronvolt": "eV", "electron-volt": "eV", "calorie": "cal", "minute": "min",
    "hour": "h", "day": "d", "mile": "mi", "foot": "ft", "feet": "ft", "inch": "in", "inches": "in", "yard": "yd",
    "angstrom": "Å", "pound": "lb", "ounce": "oz", "tonne": "t", "liter": "L", "litre": "L", "hectare": "ha",
    "kilometer": "km", "kilometre": "km", "centimeter": "cm", "centimetre": "cm", "millimeter": "mm", "millimetre": "mm",
    "micrometer": "µm", "micrometre": "µm", "nanometer": "nm", "nanometre": "nm", "millisecond": "ms", "microsecond": "µs",
    "nanosecond": "ns", "milligram": "mg", "microgram": "µg", "kilojoule": "kJ", "megajoule": "MJ", "kilowatt": "kW",
    "megawatt": "MW", "kilopascal": "kPa", "megapascal": "MPa", "millivolt": "mV", "kilovolt": "kV", "milliampere": "mA",
    "milliamp": "mA", "kilohertz": "kHz", "megahertz": "MHz", "gigahertz": "GHz", "knot": "kn",
}
_PREFIX: Dict[str, float] = {
    "Y": 1e24, "Z": 1e21, "E": 1e18, "P": 1e15, "T": 1e12, "G": 1e9, "M": 1e6, "k": 1e3, "h": 1e2, "da": 1e1,
    "d": 1e-1, "c": 1e-2, "m": 1e-3, "µ": 1e-6, "u": 1e-6, "μ": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18,
    "z": 1e-21, "y": 1e-24,
}
# symbols that take an SI prefix (never the imperial / time words, never "mph")
_PREFIXABLE = {"m", "g", "s", "A", "K", "mol", "cd", "N", "J", "W", "Pa", "C", "V", "F", "Hz", "T", "Wb", "H", "Ω", "ohm", "eV", "cal", "L", "l", "t", "bar"}
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
# a symbol is letters (plus the few symbol characters); the exponent may follow as ^n, ^(n), or glued n / -n
_TOKEN = re.compile(r"^([A-Za-zµμΩÅ-]+?)(?:\^?\(?(-?\d+)\)?)?$")


def _lookup(sym: str) -> Optional[Parsed]:
    if sym in _SYMBOLS:
        return _SYMBOLS[sym]
    low = sym.lower()
    if low in ("ohm", "dimensionless", "l"):
        return _SYMBOLS[low]
    name = low[:-1] if low.endswith("s") and low[:-1] in _NAMES else low
    if name in _NAMES:
        return _lookup(_NAMES[name])
    for plen in (2, 1):                                    # 'da' then single-character prefixes
        p, rest = sym[:plen], sym[plen:]
        if p in _PREFIX and rest in _PREFIXABLE and rest in _SYMBOLS:
            dims, factor = _SYMBOLS[rest]
            return (dims, factor * _PREFIX[p])
    return None


def _atom(tok: str) -> Optional[Parsed]:
    """One unit atom with an optional exponent: 'km', 'm^3', 's-2', 'mol⁻¹', 'meters', 'kg2', '1'."""
    tok = tok.strip().translate(_SUP)
    if not tok:
        return None
    if tok == "1":
        return ({}, 1.0)
    m = _TOKEN.match(tok)
    if not m:
        return None
    sym, exp = m.group(1), _exact_integer(m.group(2) or 1)     # the exponent's own digits: exact
    base = _lookup(sym)
    if base is None:
        return None
    dims, factor = base
    return ({k: v * exp for k, v in dims.items()}, factor ** exp)


def _mul(a: Parsed, b: Parsed, sign: int = 1) -> Parsed:
    dims = dict(a[0])
    for k, v in b[0].items():
        dims[k] = dims.get(k, 0) + sign * v
    dims = {k: v for k, v in dims.items() if v}
    return dims, a[1] * (b[1] ** sign)


def parse(expr: str) -> Optional[Parsed]:
    """A unit expression -> (dims, factor to SI), or None when any part is not a unit it knows.
    Accepts '*', '·', '×' and whitespace as products; '/' and 'per' as division (left-associative, so
    'J/K/mol' = J·K⁻¹·mol⁻¹); one level of parentheses after '/'; exponents as ^n, superscripts, or glued n."""
    s = (expr or "").strip()
    if not s:
        return None
    s = re.sub(r"\bper\b", "/", s, flags=re.I).replace("×", "*").replace("·", "*").replace("**", "^")
    parts = s.split("/")
    result: Parsed = ({}, 1.0)
    for i, part in enumerate(parts):
        part = part.strip().strip("()").strip()
        if not part:
            if i == 0:
                continue                                   # a leading '/' : '/mol' = 1/mol
            return None
        group: Parsed = ({}, 1.0)
        for tok in re.split(r"[\s*]+", part):
            if not tok:
                continue
            a = _atom(tok)
            if a is None:
                return None
            group = _mul(group, a)
        result = _mul(result, group, 1 if i == 0 else -1)
    return result


def same_dimension(a: str, b: str) -> Optional[bool]:
    pa, pb = parse(a), parse(b)
    if pa is None or pb is None:
        return None
    return pa[0] == pb[0]


def convert(value: float, from_unit: str, to_unit: str) -> Optional[float]:
    """value in from_unit expressed in to_unit, or None when either is unknown or the dimensions differ."""
    pa, pb = parse(from_unit), parse(to_unit)
    if pa is None or pb is None or pa[0] != pb[0]:
        return None
    return float(value) * pa[1] / pb[1]


def describe(dims: Dims) -> str:
    """A readable dimension, e.g. 'm·s^-1' — for a MISMATCH detail a person can check."""
    if not dims:
        return "dimensionless"
    order = lambda kv: _BASE.index(kv[0]) if kv[0] in _BASE else 99
    return "·".join(f"{k}^{v}" if v != 1 else k for k, v in sorted(dims.items(), key=order))


def longest_unit_prefix(tokens: List[str], want: str) -> Optional[Tuple[str, int]]:
    """From a run of prose tokens after a number, the longest leading run that parses as a unit of the SAME
    dimension as `want` (so 'm s^-1 in vacuum' yields 'm s^-1', not 'm s^-1 in'); else the longest run that
    parses at all (a wrong dimension is a claim to answer, not to drop); else None. Returns (expr, n_tokens)."""
    pw = parse(want)
    best_any: Optional[Tuple[str, int]] = None
    for n in range(min(4, len(tokens)), 0, -1):
        expr = " ".join(tokens[:n])
        p = parse(expr)
        if p is None:
            continue
        if pw is not None and p[0] == pw[0]:
            return expr, n
        if best_any is None:
            best_any = (expr, n)
    return best_any


# -- THE UNIT A NAME CARRIES ------------------------------------------------------------------------------------
# A check records the unit of the value it recomputed (`band(..., unit=)`), and a field's name ends in the unit it
# reads (`load_W`, `battery_wh`, `area_m2`). So when one step's output is bound into another step's field, the two
# units can be compared before anything is computed (derivation.py does that, and only that, with these). It is
# here, in the unit module the core carries, because the derivation reads it at every bind; verifiers/units.py
# is the conversion check (CONV_VERIFY), a domain like any other, and stays outside the core's import closure.
# The factor table (compute._UNITS) is NOT imported here: the caller that has it hands it in (`factors`;
# derivation.py does). Seventeen domains read this module for dimensions and none of them reads that table, so a
# stored verdict of theirs must not move when it changes (tests/test_memo_closure.py).
# Both tables here are CLOSED. A spelling that is not listed names no unit we know and nothing is said about it; a unit
# is never guessed from part of a name. Left out on purpose, because the same letters mean two things somewhere in
# the checks: "C" (coulombs, and degrees Celsius), one lower-case letter at the end of a field (`rect_w`, `perm_k`,
# `temperature_f`), "ev" (electronvolts, and exposure value), "mol" (the end of `kJ_mol`), and energy per day
# (`solar_daily_yield` hands on a day's kWh as "kWh", so "kWh/day" and "kWh" are not told apart here).
_RECORDED = {
    "m": "m", "km": "km", "mm": "mm", "m²": "m2", "m2": "m2", "km²": "km2", "km2": "km2",
    "m³": "m3", "m3": "m3", "L": "L", "pc": "pc",
    "kg": "kg", "g": "g", "mg": "mg", "u": "u",
    "s": "s", "h": "h", "yr": "yr", "years": "yr",
    "K": "K", "°C": "degC", "°F": "degF", "deg": "deg", "°": "deg", "rad": "rad",
    "V": "V", "mV": "mV", "A": "A", "Ah": "Ah", "ohm": "ohm", "W": "W", "Wh": "Wh", "kWh": "kWh",
    "J": "J", "kcal": "kcal", "eV": "eV", "MeV": "MeV", "N": "N", "kN": "kN",
    "Pa": "Pa", "kPa": "kPa", "hPa": "hPa", "mmHg": "mmHg", "atm": "atm",
    "Hz": "Hz", "dB": "dB", "dBm": "dBm", "bits": "bits", "bpm": "bpm", "%": "%", "$": "$", "M": "M",
    "m/s": "m/s", "rad/s": "rad/s", "kg/m³": "kg/m3", "kg/m3": "kg/m3", "J/K": "J/K",
    "J/(mol*K)": "J/(mol*K)", "g/mol": "g/mol", "kN/m": "kN/m", "mg/dL": "mg/dL", "mL/min": "mL/min",
}
# what the factor table's rows are called here, so a unit a caller wrote out ("kilometers") is the one a check
# wrote short ("km"); a row not named here goes by its first spelling in that table ("mile")
_ROWS = {("L", 1.0): "m", ("L", 1000.0): "km", ("L", 0.001): "mm", ("M", 1.0): "g", ("M", 1000.0): "kg",
         ("M", 0.001): "mg", ("T", 1.0): "s", ("T", 3600.0): "h", ("V", 1.0): "L",
         # the angle rows (2026-12-07): "degrees" written out is the "deg" a check records, and "hertz" its "Hz"
         ("A", 1.0): "rad", ("A", math.pi / 180): "deg", ("A/T", 1.0): "rad/s", ("A/T", math.pi * 2): "Hz"}
# the end of a field's name, spelled as the fields spell it (several words where the unit is several)
_TAILS = {
    "m": "m", "km": "km", "mm": "mm", "m2": "m2", "km2": "km2", "m3": "m3", "L": "L",
    "kg": "kg", "g": "g", "mg": "mg", "s": "s", "seconds": "s", "hours": "h", "years": "yr",
    "K": "K", "deg": "deg", "V": "V", "mV": "mV", "A": "A", "Ah": "Ah", "ohm": "ohm",
    "W": "W", "wh": "Wh", "kwh": "kWh", "J": "J", "kcal": "kcal", "eV": "eV", "MeV": "MeV", "N": "N", "kn": "kN",
    "Pa": "Pa", "kPa": "kPa", "hz": "Hz", "db": "dB", "dbm": "dBm", "bits": "bits", "bpm": "bpm", "pct": "%",
    "percent": "%",
    "m_s": "m/s", "m_per_s": "m/s", "mps": "m/s", "kg_m3": "kg/m3", "kg_per_m3": "kg/m3", "J_per_K": "J/K",
    "kn_per_m": "kN/m",
}
# a tail standing behind one of these is part of something longer that is not listed, or is no unit at all: any
# word of a listed tail ("per" among them), a mole, a modulus
_BEFORE = frozenset(w for tail in _TAILS for w in tail.split("_")) | {"mol", "mod"}
# fields whose last word is spelled like a unit and is something else
_NOT_A_UNIT = frozenset({
    "v_s",                      # a speed of sound
    "length_m2",                # a second length, in metres
    "carrying_capacity_K",      # a population
    "elo_K",                    # a rating's K-factor
    "microstates_W",            # a count of microstates
    "shor_N",                   # the number to factor
    "row_payoff_A",             # player A's payoffs
})


def _first_spellings(factors: Dict[str, Any]) -> Dict[Any, str]:
    """Each row of a factor table under its first spelling there."""
    first: Dict[Any, str] = {}
    for spelling, row in factors.items():
        first.setdefault(row, spelling)
    return first


def unit_named(text: Any, factors: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """The one name of a unit as a check or a caller wrote it ("m²" and "m2" are m2, "kwh" is kWh, "kilometers" is
    km), or None when it is not one we know. A spelling written out ("kilometers") is known only through the factor
    table, `factors`: with none handed in, the two tables here are all that is read."""
    if not isinstance(text, str):
        return None
    t = text.strip()
    if t in _RECORDED:
        return _RECORDED[t]
    if t in _TAILS and "_" not in t:                    # a caller may spell a unit as a field does
        return _TAILS[t]
    row = factors.get(t.lower().rstrip(".")) if factors else None
    return (_ROWS.get(row) or _first_spellings(factors).get(row)) if row else None


def conversion_between(carried: Any, read: Any, factors: Optional[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    """The two units as the factor table spells them, when it carries both and they measure one kind of quantity:
    what a conversion step (CONV_VERIFY) between them would name. None when no such step can be checked here."""
    if not factors:
        return None
    spelled: Dict[Any, str] = {}
    for spelling in factors:
        spelled.setdefault(unit_named(spelling, factors), spelling)
    a, b = spelled.get(carried), spelled.get(read)
    if not a or not b or factors[a][0] != factors[b][0]:
        return None
    return {"from_unit": a, "to_unit": b}


def unit_of_field(field: Any) -> Optional[str]:
    """The unit a field's name ends in (`battery_wh` reads Wh, `velocity_m_per_s` reads m/s), or None. The longest
    listed tail is the one read, so `velocity_m_s` is never seconds; a tail standing behind another unit word,
    "per", "mol" or "mod" is part of something longer that is not listed, and is no unit we know (`dose_mg_per_kg`,
    `momentum_kg_m_s`, `delta_S_J_mol_K`, `a_pow_r_mod_N`); and a name that is nothing but the tail names no
    quantity (`m_s` is a spin)."""
    if not isinstance(field, str) or field in _NOT_A_UNIT:
        return None
    words = field.split("_")
    for n in (3, 2, 1):
        if len(words) > n and "_".join(words[-n:]) in _TAILS:
            if words[-n - 1] in _BEFORE:
                return None
            return _TAILS["_".join(words[-n:])]
    return None


def unit_read_at(body: Any, field: Any, factors: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """The unit a spec field reads: for `value` or `<x>_value` the unit the caller wrote beside it in `unit` or
    `<x>_unit` (read with the factor table when one is handed in), otherwise the one its name ends in."""
    if isinstance(field, str) and (field == "value" or field.endswith("_value")) and isinstance(body, dict):
        return unit_named(body.get(field[:-len("value")] + "unit"), factors)
    return unit_of_field(field)
