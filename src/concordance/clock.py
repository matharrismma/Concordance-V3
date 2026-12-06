"""THE ONE CLOCK (2026-12-04).

Every part of the core that needs the instant reads it here and nowhere else: the time a reply states, the time a
ledger link is stamped, the time a memo entry was first worked out, the notary's receipt time, the issuance time
in a signed envelope, a telemetry line, the admission of a registered check, and the wait gate. Before this the
host's clock was read separately in eight modules, and a reply said nothing about when it was given.

What it is: the host's own clock, as seconds since 1970-01-01T00:00:00Z. Nothing outside the host checks it, and a
reply says so (`clock: "host"`). The core runs alone, so it asks no network for the time.

What it is not: an input to a check. No check reads it, so none of the eight tools' verdicts depends on it: a
verdict is worked out from the packet and the code, and the instant is stated beside it. `judged_at` is put on a
reply after the verdict and any seal are finished, so it is in no sealed record. One gate does read it: the wait
gate of the gated library path (engine.validate_packet), which holds a packet until its stated window has passed,
reads it when its caller gives no instant. No tool goes through that gate.

A span of time (a timeout, a rate, a retry) is not the instant. Spans are measured on the monotonic counter where
they are needed and are not read here.

tests/test_one_clock.py lists every place that reads this clock and fails when any other module of the package
reads the host's clock for itself.
"""
from __future__ import annotations

import time as _time
from typing import Any, Dict, Optional

SOURCE = "host"             # where the reading comes from; stated on every reply that carries one
_read = _time.time          # the host's clock. A test puts its own reading here, and nothing else does.


def now() -> float:
    """The instant, in seconds since 1970-01-01T00:00:00Z."""
    return _read()


def utc(seconds: float) -> str:
    """An instant as text, to the second, in UTC: 2026-12-04T19:07:31Z."""
    return _time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime(int(seconds)))


def stated(seconds: Optional[float] = None) -> Dict[str, Any]:
    """The instant as a reply states it: the text, the whole second it is the text of, and whose clock it is."""
    at = int(now() if seconds is None else seconds)
    return {"utc": utc(at), "epoch": at, "clock": SOURCE}


__all__ = ["SOURCE", "now", "stated", "utc"]
