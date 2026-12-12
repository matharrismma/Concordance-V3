"""Read JPL Horizons (tests/fixtures/horizons_planets.csv) through ephemeris.separation's sky: the numbers MEASURED.md
gives for it.

    PYTHONPATH=src python tools/planet_positions.py          # the table
    PYTHONPATH=src python tools/planet_positions.py --json   # the same, as JSON

At each of the 400 instants it puts every body where Standish and Williams's elements put it and measures the angle
to where Horizons (DE441) puts it, beside the error JPL states for that body there. Then, for each of the 28 pairs of
the eight bodies, the angle between them beside Horizons's angle, and beside the reach the check gives it (the stated
errors, half again). A pair whose Horizons angle lies outside that reach could give a wrong verdict: it exits 1 on one.
It reads files and writes nothing."""
from __future__ import annotations

import csv
import itertools
import json
import math
import os
import sys
from collections import defaultdict
from typing import Any, Dict, List, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from concordance_core.verifiers import ephemeris as EP  # noqa: E402

TABLE = os.path.join(ROOT, "tests", "fixtures", "horizons_planets.csv")


def _unit(ra: float, dec: float) -> Tuple[float, float, float]:
    a, d = math.radians(ra), math.radians(dec)
    return math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)


def read_table(path: str = TABLE) -> Dict[float, Dict[str, Tuple[float, float, float]]]:
    """Each instant (JD, TT) with each body's Horizons place as a unit vector."""
    out: Dict[float, Dict[str, Tuple[float, float, float]]] = defaultdict(dict)
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(line for line in f if not line.startswith("#")):
            out[float(row["jd_tt"])][row["body"]] = _unit(float(row["ra_deg"]), float(row["dec_deg"]))
    return dict(out)


def measure(path: str = TABLE) -> Dict[str, Any]:
    table = read_table(path)
    bodies: Dict[str, Dict[str, float]] = {}
    pairs = {"pairs": 0, "outside_reach": 0, "worst_share_of_reach": 0.0, "worst_pair": None}
    for jde, truth in table.items():
        ours = {b: EP._sky_place(b, jde) for b in truth}
        for b, (u, reach) in ours.items():
            err = EP._angle_deg(u, truth[b])
            stated = reach / EP._ERROR_MARGIN
            row = bodies.setdefault(b, {"positions": 0, "worst_arcsec": 0.0, "worst_share_of_stated": 0.0})
            row["positions"] += 1
            row["worst_arcsec"] = max(row["worst_arcsec"], err * 3600.0)
            row["worst_share_of_stated"] = max(row["worst_share_of_stated"], err / stated)
        for a, b in itertools.combinations(sorted(truth), 2):
            ours_angle = EP._angle_deg(ours[a][0], ours[b][0])
            true_angle = EP._angle_deg(truth[a], truth[b])
            reach = ours[a][1] + ours[b][1]
            share = abs(ours_angle - true_angle) / reach
            pairs["pairs"] += 1
            if share > 1.0:
                pairs["outside_reach"] += 1
            if share > pairs["worst_share_of_reach"]:
                pairs["worst_share_of_reach"] = share
                pairs["worst_pair"] = {"jd_tt": jde, "bodies": [a, b], "ours_deg": ours_angle,
                                       "horizons_deg": true_angle, "reach_deg": reach}
    return {"instants": len(table), "bodies": bodies, "pairs": pairs}


def main(argv: List[str]) -> int:
    m = measure()
    if "--json" in argv:
        print(json.dumps(m, indent=1, sort_keys=True))
    else:
        print(f"{m['instants']} instants, JPL Horizons (DE441), -1999 to 3000")
        print(f"{'body':9s} {'positions':>9s} {'worst':>9s} {'of stated':>10s}")
        for b, row in sorted(m["bodies"].items()):
            print(f"{b:9s} {row['positions']:9d} {row['worst_arcsec']:8.0f}\" {row['worst_share_of_stated']:10.2f}")
        p = m["pairs"]
        print(f"pairs: {p['pairs']}, Horizons's angle outside the check's reach: {p['outside_reach']}; "
              f"the worst used {p['worst_share_of_reach']:.2f} of its reach")
    return 1 if m["pairs"]["outside_reach"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
