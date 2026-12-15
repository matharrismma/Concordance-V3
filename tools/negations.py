"""Negated sentences: a claim the text denies is never checked as asserted (MEASURED.md, measurement 12).

Each DENIED case is a TRUE sentence that denies a false claim ("A force of 10 N on a 2 kg mass does not give an
acceleration of 7 m/s^2"). It is right when the audit declines it (no claim held, none broken) and wrong when it
reads HOLDS or BROKEN: a BROKEN there calls a true sentence false. Each READ case is a sentence whose reader takes
the negation into its packet ("2024 is not a leap year"); it must keep the verdict its arithmetic deserves. Each
ASSERTED case is the positive twin of a denied one, and must still break, so the readers still read it.
Run against any checkout with --src, so the same cases measure before and after:

    python tools/negations.py                  # this checkout (the memo is forced off)
    python tools/negations.py --src OTHER/src  # another one
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

DENIED = [
    "A force of 10 N on a 2 kg mass does not give an acceleration of 7 m/s^2.",
    "A force of 10 N on a 2 kg mass doesn't give an acceleration of 7 m/s^2.",
    "A 2 kg object at 3 m/s does not have a kinetic energy of 20 J.",
    "A current of 2 A through a 5 ohm resistor does not give 12 V.",
    "A $300,000 loan at 6% for 30 years does not have a monthly payment of $2,100.",
    "A $300,000 loan at 6% for 30 years doesn’t have a monthly payment of $2,100.",
    "A $300,000 loan at 6% for 30 years never has a monthly payment of $2,100.",
    "A $300,000 loan at 6% for 30 years no longer has a monthly payment of $2,100.",
    "A $300,000 loan at 6% for 30 years isn't $2,100 a month.",
    "$10,000 at 5% compounded annually for 10 years does not grow to $20,000.",
    "A $300,000 loan at 6% for 30 years has a monthly payment of $2,100? No.",
    "It is not true that a $300,000 loan at 6% for 30 years has a monthly payment of $2,100.",
]
ASSERTED = [
    "A force of 10 N on a 2 kg mass gives an acceleration of 7 m/s^2.",
    "A 2 kg object at 3 m/s has a kinetic energy of 20 J.",
    "A current of 2 A through a 5 ohm resistor gives 12 V.",
    "A $300,000 loan at 6% for 30 years has a monthly payment of $2,100.",
    "A $300,000 loan at 6% for 30 years is $2,100 a month.",
    "$10,000 at 5% compounded annually for 10 years grows to $20,000.",
]
READ = [
    ("2023 is not a leap year.", "HOLDS"),
    ("2024 is not a leap year.", "BROKEN"),
    ("9 is not prime.", "HOLDS"),
    ("7 is not prime.", "BROKEN"),
    ("P and not P is a contradiction.", "HOLDS"),
    ("Sides 1, 2 and 10 cannot form a triangle.", "HOLDS"),
]
CASES = [(t, "DECLINED") for t in DENIED] + [(t, "BROKEN") for t in ASSERTED] + READ


def run(src: str):
    os.environ["CONCORDANCE_MEMO"] = "0"    # a measurement is never served from the bucket
    sys.path.insert(0, src)
    from concordance_core.audit import audit
    from concordance_core.config import EngineConfig
    cfg = EngineConfig(skip_schema_validation=True)
    right = wrong = unread = 0
    wrongs = []
    for text, want in CASES:
        r = audit(text, cfg, seal=False)
        got = "BROKEN" if r.get("broken") else ("HOLDS" if r.get("held") else None)
        if want == "DECLINED":
            ok, miss = got is None, False
        else:
            ok, miss = got == want, got is None
        if ok:
            right += 1
        elif miss:
            unread += 1
        else:
            wrong += 1
            wrongs.append((got, text))
    return right, wrong, unread, wrongs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(Path(__file__).resolve().parent.parent / "src"))
    args = ap.parse_args()
    right, wrong, unread, wrongs = run(args.src)
    for got, text in wrongs:
        print(f"  WRONG VERDICT {got}: {text}")
    print(f"{len(CASES)} cases: right verdict {right}, wrong verdict {wrong}, nothing read {unread}")
    return 1 if wrong or unread else 0


if __name__ == "__main__":
    sys.exit(main())
