"""Money sentences in any word order: how many reach the right verdict (MEASURED.md, measurement 11).

Each case is a true money claim (or its wrong twin) written in an order the fixed-order regexes did not read. A case
counts as right when the audit's verdict is the one its arithmetic deserves, wrong when it is the other one, and
unread when no claim was extracted. Run against any checkout with --src, so the same cases measure before and after:

    CONCORDANCE_MEMO=0 python tools/money_orders.py                  # this checkout
    CONCORDANCE_MEMO=0 python tools/money_orders.py --src OTHER/src  # another one
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

LOAN = [
    "My mortgage is $300,000 at 6% for 30 years and the payment is {} a month.",
    "a $300,000 mortgage at 6% for 30 years is {} a month",
    "The monthly payment on a 30-year, $300,000 mortgage at 6% is {}.",
    "At 6% over 30 years, a $300,000 loan costs {} per month.",
    "I pay {} a month on a $300,000 mortgage at 6% for 30 years.",
    "We borrowed $300,000 for 30 years at 6% APR, so the payment is {} per month.",
    "a $300k mortgage at 6% for 30 years is {} a month",
    "We bought a $375,000 house with a $300,000 mortgage at 6% for 30 years, paying {} a month.",
]
OTHER = [
    "$10,000 at 5% compounded annually for 10 years grows to $16,288.95",
    "Invest $10,000 for 10 years at 5% compounded annually and you get $16,288.95.",
    "After 10 years of 5% annual compounding, $10,000 becomes $16,288.95.",
    "With interest compounded yearly at 5%, $10,000 is worth $16,288.95 after 10 years.",
    "$10,000 at 5% compounded monthly for 10 years grows to $16,470.09",
    "We borrowed 240,000 against a home appraised at 300,000, an LTV of 80%.",
    "The LTV is 80% on a $300,000 home with a $240,000 mortgage.",
    "At an 80% loan-to-value, a $300,000 property carries a $240,000 loan.",
    "The DSCR is 1.055 with 24,000 NOI and 22,755 in annual debt service.",
    "With annual debt service of 22,755 and net operating income of 24,000, the debt service coverage ratio is 1.055.",
]
CASES = ([(t.format("$1,798.65"), "HOLDS") for t in LOAN] + [(t.format("$2,100"), "BROKEN") for t in LOAN]
         + [(t, "HOLDS") for t in OTHER])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(Path(__file__).resolve().parent.parent / "src"))
    args = ap.parse_args()
    sys.path.insert(0, args.src)
    from concordance_core.audit import audit
    from concordance_core.config import EngineConfig
    cfg = EngineConfig(skip_schema_validation=True)
    right = wrong = unread = 0
    for text, want in CASES:
        r = audit(text, cfg, seal=False)
        got = "BROKEN" if r.get("broken") else ("HOLDS" if r.get("held") else None)
        if got is None:
            unread += 1
        elif got == want:
            right += 1
        else:
            wrong += 1
            print(f"  WRONG VERDICT {got}: {text}")
    print(f"{len(CASES)} cases: right verdict {right}, wrong verdict {wrong}, nothing read {unread}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
