"""Chess as a chainable verifier domain — the third triangulation point (Matt, 2026-10-06).

Strategy has three independent witnesses in this engine: game_theory (the abstract math), pressure_fighting
(the body under pressure), and CHESS (the mind under perfect information). Chess is the one where optimal is
literally COMPUTABLE, so it is the calibration rig: a strategic claim can be checked against ground truth.

The chess rules engine already exists and is PERFT-proven (src/concordance_core/chess.py); it VERIFIES what is
true of a position, it never plays. This module only adapts it to the verifier interface so a chess claim
chains and seals through the same route as the other two game verifiers (POST /verify steps, derivation, seal) —
no new chess logic, nothing generated, the math determines truth.

CHESS_VERIFY packet:
  {"fen": "...", "claim": "checkmate"|"check"|"stalemate"|"legal_move"|"material",
   "move": "e2e4"            # required for legal_move
   "claimed": true,          # the claimed truth of check/checkmate/stalemate/legal_move
   "claimed_balance": 0}     # the claimed material balance (white - black), for claim=material
"""
from __future__ import annotations

from typing import Any, Dict, List

from .base import VerifierResult, na, confirm, mismatch, error, band
from ._integer import _claimed_integer, _exact_integer, _exact_bool  # THE RULE (verifiers/_integer.py)

_BOOL_CLAIMS = ("check", "checkmate", "stalemate", "legal_move")


def verify_position(spec: Dict[str, Any]) -> VerifierResult:
    name = "chess.position"
    if not isinstance(spec, dict):
        return error(name, "chess spec must be an object")
    fen = spec.get("fen")
    claim = spec.get("claim")
    if not isinstance(fen, str) or not fen.strip():
        return error(name, "a FEN string is required")
    if claim not in _BOOL_CLAIMS + ("material",):
        return error(name, f"claim must be one of {_BOOL_CLAIMS + ('material',)}")
    from .. import chess as _chess
    move = spec.get("move")
    try:
        res = _chess.verify(fen, claim, str(move) if move is not None else None)
    except Exception as e:  # noqa: BLE001 — a computation that fails is an error, never a verdict
        return error(name, f"chess computation failed: {type(e).__name__}: {e}")
    verdict = res.get("verdict")
    if verdict == "INCOMPLETE":
        return error(name, res.get("detail") or "chess verify incomplete")
    data = {"fen": fen, "claim": claim, "detail": res.get("detail"), "chess_verdict": verdict}

    if claim == "material":
        # chess.verify always HOLDS for material; the trail carries the computed balance to check the claim
        trail = (res.get("trail") or [{}])[0]
        import ast
        try:
            mat = ast.literal_eval(trail.get("detail") or "{}")
            balance = _exact_integer(mat.get("balance"))      # the engine's own computed balance
        except Exception:  # noqa: BLE001
            return error(name, "could not read the material balance")
        data["balance"] = balance
        claimed = spec.get("claimed_balance")
        if claimed is None:
            return na(name, "claim claimed_balance (white - black material, in points)")
        try:                               # a claimed result (THE RULE): a fraction stands as written
            claimed_i = _claimed_integer(claimed, "claimed_balance", as_number=True)
        except (TypeError, ValueError) as e:
            return error(name, str(e))
        r = band(name, balance, claimed_i, 0, "balance", data, fmt="{:+.15g}")
        if r.status == "ERROR":
            return r
        return (confirm if r.passed else mismatch)(name, f"material (white - black): {r.detail}", r.data)

    computed = (verdict == "HOLDS")      # the property is true of the position
    data["computed"] = computed
    claimed = spec.get("claimed")
    if claimed is None:
        return na(name, f"claim claimed (the claimed truth of {claim})")
    if _exact_bool(claimed, "claimed_balance") != computed:
        return mismatch(name, f"{claim} is {computed} for this position; claimed {_exact_bool(claimed, 'claimed_balance')}", data)
    return confirm(name, f"{claim} is {computed} — matches the claim ({res.get('detail')})", data)


def run(packet: Dict[str, Any]) -> List[VerifierResult]:
    cv = packet.get("CHESS_VERIFY")
    if isinstance(cv, dict) and cv:
        return [verify_position(cv)]
    return [na("chess", "no CHESS_VERIFY artifact present")]


# How people say it: the everyday words and phrases that name this domain's claims. domain_resolver reads them
# from this source (never by import) to route plain text here, and the auditor names this domain beside a
# clause that uses them and that no reader caught. Phrases of at most three words of three letters or more.
VOCABULARY = (
    "chess", "checkmate", "stalemate", "castling", "passant", "chessboard", "chess position", "chess move",
    "fen position", "knight", "bishop", "rook",
)
