"""Read NASA's Five Millennium Canon (tests/fixtures/nasa_eclipses.csv) through the ephemeris checks: the numbers
MEASURED.md gives for ephemeris.eclipse and for dates before AD 1.

    PYTHONPATH=src python tools/eclipse_canon.py          # the table
    PYTHONPATH=src python tools/eclipse_canon.py --json   # the same, as JSON

It measures, against every eclipse row: Meeus's gamma and time of greatest eclipse (ch. 54) beside the canon's; the u
the canon's magnitude implies for a central solar eclipse beside Meeus's; the Delta T parabola beside the canon's Delta T; the
mean moon of ephemeris.moon_phase at the instant of each eclipse. Then the verdicts: each eclipse claimed by its body,
by its kind and by every other kind, at the UT date of its greatest eclipse; and, in each window of years whose
eclipses the canon lists in full, every new or full moon it does not list, claimed as an eclipse. A wrong verdict is a
true claim refuted or a false one held; NOT_APPLICABLE (too near an edge to decide) is neither. Exits 1 on a wrong one.
It reads files and writes nothing."""
from __future__ import annotations

import csv
import json
import math
import os
import sys
from collections import Counter
from typing import Any, Dict, List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from concordance_core.verifiers import ephemeris as EP  # noqa: E402

CANON = os.path.join(ROOT, "tests", "fixtures", "nasa_eclipses.csv")
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
BODY = {"S": "solar", "L": "lunar"}
KIND = {"S": {"T": "total", "A": "annular", "H": "hybrid", "P": "partial"},
        "L": {"T": "total", "P": "partial", "N": "penumbral"}}


def canon() -> Tuple[List[Dict[str, str]], List[Tuple[str, int, int]]]:
    with open(CANON, encoding="utf-8") as f:
        lines = [ln for ln in f if ln.strip()]
    windows = []
    for ln in lines:
        if ln.startswith("# window,"):
            _, kind, y0, y1 = ln[2:].strip().split(",")
            windows.append((kind, int(y0), int(y1)))
    return list(csv.DictReader([ln for ln in lines if not ln.startswith("#")])), windows


def tt_of(row: Dict[str, str]) -> float:
    y, mon, d = row["date"].split()
    h, mi, s = (int(x) for x in row["td"].split(":"))
    return EP._julian_day(int(y), MONTHS[mon], int(d) + (h + mi / 60 + s / 3600) / 24)


def lunation_of(row: Dict[str, str]) -> float:
    return EP._lunation_near(tt_of(row), row["kind"] == "L")


def measure() -> Dict[str, Any]:
    rows, windows = canon()
    out: Dict[str, Any] = {"eclipses": len(rows), "windows": [list(w) for w in windows]}
    gam, mins, du, dt, moon = [], [], [], [], {}
    verdicts: Counter = Counter()
    wrong: List[str] = []
    listed: Dict[str, List[float]] = {"S": [], "L": []}
    for r in rows:
        s = EP._syzygy(lunation_of(r))
        tt = tt_of(r)
        gam.append(abs(s["gamma"] - float(r["gamma"])))
        mins.append(abs(s["jde"] - tt) * 1440)
        year = int(r["date"].split()[0])
        dt.append(abs(EP._delta_t_days(tt) * 86400 - int(r["delta_t"])) / 60)
        g = float(r["gamma"])
        if r["kind"] == "S" and r["type"][0] in "TAH" and abs(g) < 0.9972:
            implied = (0.5461 / float(r["mag"]) - 0.5461) / 2 + math.sqrt(1 - g * g) * 0.00464
            du.append(abs(s["u"] - implied))
        ut = tt - int(r["delta_t"]) / 86400
        listed[r["kind"]].append(ut)
        age = EP._moon_phase_age_days(ut)
        c = 0.0 if r["kind"] == "S" else EP._SYNODIC_MONTH / 2
        era = f"{year // 500 * 500}s"
        moon[era] = max(moon.get(era, 0.0), min(abs(age - c), EP._SYNODIC_MONTH - abs(age - c)))
        iso, body, kind = EP._jd_to_iso_date(ut), BODY[r["kind"]], KIND[r["kind"]][r["type"][0]]
        claims = [(body, True), (f"{kind} {body}", True)]
        claims += [(f"{k} {body}", kind in EP._KIND_HOLDS[k]) for k in EP._ECLIPSE_KINDS[body] if k != kind]
        for claim, true in claims:
            st = EP.verify_eclipse({"iso_date": iso, "claimed_eclipse": claim}).status
            verdicts[("true claim" if true else "false claim", st)] += 1
            if st == "ERROR" or (true and st == "MISMATCH") or (not true and st == "CONFIRMED"):
                wrong.append(f"{r['date']} {r['type']}: {claim!r} read {st}")
        st = EP.verify_moon_phase({"iso_date": iso, "claimed_moon_phase": "new" if r["kind"] == "S" else "full"}).status
        verdicts[("moon_phase on the eclipse's date", st)] += 1
        if st != "CONFIRMED":
            wrong.append(f"{r['date']}: moon_phase read {st}")
    syzygies = 0
    for kind, y0, y1 in windows:
        t0, t1 = EP._julian_day(y0, 1, 1.0), EP._julian_day(y1 + 1, 1, 1.0)
        k = EP._lunation_near(t0, kind == "L") - 1
        while True:
            s = EP._syzygy(k)
            k += 1
            if s["ut"] >= t1:
                break
            if s["ut"] < t0:
                continue
            syzygies += 1
            if any(abs(t - s["ut"]) < 0.5 for t in listed[kind]):
                continue
            iso = EP._jd_to_iso_date(s["ut"])
            st = EP.verify_eclipse({"iso_date": iso, "claimed_eclipse": BODY[kind]}).status
            verdicts[("no eclipse that day", st)] += 1
            if st == "CONFIRMED":
                wrong.append(f"{kind} {iso}: no eclipse in the canon, read CONFIRMED")
    out.update({
        "worst_gamma_difference": max(gam), "worst_time_difference_min": max(mins),
        "central_solar_eclipses": len(du), "worst_u_difference": max(du),
        "worst_delta_t_difference_min": max(dt),
        "mean_moon_worst_days_by_era": {k: round(v, 3) for k, v in sorted(moon.items(), key=lambda x: int(x[0][:-1]))},
        "syzygies_in_windows": syzygies,
        "verdicts": {f"{a}: {b}": n for (a, b), n in sorted(verdicts.items())},
        "wrong": wrong,
    })
    return out


def main() -> int:
    m = measure()
    if "--json" in sys.argv:
        print(json.dumps(m, indent=1, ensure_ascii=False))
        return 1 if m["wrong"] else 0
    print(f"{m['eclipses']} eclipses of NASA's Five Millennium Canon, {len(m['windows'])} windows read in full "
          f"({m['syzygies_in_windows']} new and full moons)")
    print(f"  gamma within {m['worst_gamma_difference']:.4f}; greatest eclipse within "
          f"{m['worst_time_difference_min']:.1f} min; u within {m['worst_u_difference']:.4f} "
          f"({m['central_solar_eclipses']} central solar); Delta T within {m['worst_delta_t_difference_min']:.1f} min")
    print(f"  mean moon of moon_phase, worst days off the true syzygy by era: {m['mean_moon_worst_days_by_era']}")
    for k, n in m["verdicts"].items():
        print(f"  {k}: {n}")
    print(f"  wrong verdicts: {len(m['wrong'])}")
    for w in m["wrong"]:
        print(f"    {w}")
    return 1 if m["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
