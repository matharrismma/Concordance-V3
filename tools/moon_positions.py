"""Read JPL Horizons (tests/fixtures/horizons_moon.csv) through ephemeris.crescent's Moon: the numbers MEASURED.md
gives for it.

    PYTHONPATH=src python tools/moon_positions.py          # the table
    PYTHONPATH=src python tools/moon_positions.py --json   # the same, as JSON

At each instant it puts the Moon where the 194 kept terms of ELP 2000-82B put it (with the tidal term fitted to DE441)
and measures the angle to where Horizons (DE441) puts it, and the difference in distance, beside the reach the check
gives it. The 400 instants of set "fit" are those the tidal term was fitted on; the 73 of set "held" were read only
afterwards. Then the Moon seen from two places on Earth's surface (tests/fixtures/horizons_moon_topocentric.csv, set
"topocentric"), as ephemeris.separation sees it when a place is sent: its parallax, up to a degree, worked out here.
An instant whose angle lies outside the reach could give a wrong verdict: it exits 1 on one. It reads files and
writes nothing."""
from __future__ import annotations

import csv
import json
import math
import os
import sys
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from concordance_core.verifiers import ephemeris as EP  # noqa: E402

TABLE = os.path.join(ROOT, "tests", "fixtures", "horizons_moon.csv")
TOPOCENTRIC = os.path.join(ROOT, "tests", "fixtures", "horizons_moon_topocentric.csv")


def _rows(path: str) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def _unit(row: Dict[str, str]) -> Any:
    a, d = math.radians(float(row["ra_deg"])), math.radians(float(row["dec_deg"]))
    return math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)


def _tally(sets: Dict[str, Dict[str, Any]], name: str, jde: float, err: float, reach: float) -> Dict[str, Any]:
    s = sets.setdefault(name, {"positions": 0, "worst_arcsec": 0.0, "worst_share_of_reach": 0.0,
                               "outside_reach": 0, "worst_distance_km": 0.0, "worst_at_jd_tt": None})
    s["positions"] += 1
    s["worst_arcsec"] = max(s["worst_arcsec"], err * 3600.0)
    if err > reach:
        s["outside_reach"] += 1
    if err / reach > s["worst_share_of_reach"]:
        s["worst_share_of_reach"], s["worst_at_jd_tt"] = err / reach, jde
    return s


def measure(path: str = TABLE, topocentric: str = TOPOCENTRIC) -> Dict[str, Any]:
    sets: Dict[str, Dict[str, Any]] = {}
    for row in _rows(path):
        jde = float(row["jd_tt"])
        u, dist, reach = EP._moon_place(jde)
        s = _tally(sets, row["set"], jde, EP._angle_deg(u, _unit(row)), reach)
        s["worst_distance_km"] = max(s["worst_distance_km"], abs(dist - float(row["delta_km"])))
    for row in _rows(topocentric):
        jde = float(row["jd_tt"])
        u, dist, reach = EP._moon_place(jde)
        seen = EP._topocentric(EP._precess_to_date(u, jde), dist, jde - EP._delta_t_days(jde),
                               float(row["lat"]), float(row["lon"]))
        _tally(sets, "topocentric", jde, EP._angle_deg(seen, EP._precess_to_date(_unit(row), jde)), reach)
    return {"sets": sets}


def main(argv: List[str]) -> int:
    m = measure()
    if "--json" in argv:
        print(json.dumps(m, indent=1, sort_keys=True))
    else:
        print("the Moon against JPL Horizons (DE441), -1999 to 3000")
        for name, s in sorted(m["sets"].items()):
            print(f"{name:11s} {s['positions']:4d} places: worst {s['worst_arcsec']:6.0f}\", the worst used "
                  f"{s['worst_share_of_reach']:.2f} of its reach, {s['outside_reach']} outside it"
                  + (f"; distance within {s['worst_distance_km']:.0f} km" if s["worst_distance_km"] else ""))
    return 1 if any(s["outside_reach"] for s in m["sets"].values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
