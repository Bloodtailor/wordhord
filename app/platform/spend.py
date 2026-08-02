"""Spend meter — self-computed, never provider-queried.

Every LLM response reports exact token usage; ElevenLabs reports characters;
multiply by the price table. Append-only ledger (INSERT only — safe across
processes); summaries aggregate. Caps degrade gracefully: audio first
(Degraded), then paid calls halt (Halted).
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select

from app.core import config
from app.core.db import session_scope
from app.core.models import SpendRow

ALLOWED, DEGRADED, HALTED = "allowed", "degraded", "halted"


def _month() -> str:
    return dt.date.today().strftime("%Y-%m")


_pending: list[dict] = []


def record(provider: str, usd: float, detail: str = ""):
    """Append-only, never-blocking: on a lock collision the row buffers in
    memory and flushes with the next successful record/summary call."""
    _pending.append({"month": _month(), "provider": provider,
                     "usd": round(usd, 6), "detail": detail[:80]})
    _flush()


def _flush():
    global _pending
    if not _pending:
        return
    try:
        with session_scope() as s:
            for row in _pending:
                s.add(SpendRow(**row))
        _pending = []
    except Exception:
        pass  # keep buffered; next call retries


def month_total() -> float:
    _flush()
    with session_scope() as s:
        total = s.execute(select(func.coalesce(func.sum(SpendRow.usd), 0.0))
                          .where(SpendRow.month == _month())).scalar() or 0.0
    return total + sum(r["usd"] for r in _pending)


def guard(call_cost_est: float = 0.0, kind: str = "text") -> str:
    """Allowed | Degraded (audio halts, text continues) | Halted (paid stops)."""
    total = month_total()
    if total + call_cost_est >= config.SPEND_HARD_CAP_USD:
        return HALTED
    if total + call_cost_est >= config.SPEND_SOFT_CAP_USD:
        return HALTED if kind == "audio" else DEGRADED
    return ALLOWED


def summary() -> dict:
    with session_scope() as s:
        rows = s.execute(
            select(SpendRow.provider, func.sum(SpendRow.usd), func.count())
            .where(SpendRow.month == _month())
            .group_by(SpendRow.provider)).all()
    by = {p: round(u, 6) for p, u, _ in rows}
    return {"month": _month(), "total_usd": round(sum(by.values()), 6),
            "by_provider": by, "calls": sum(c for _, _, c in rows),
            "soft_cap": config.SPEND_SOFT_CAP_USD,
            "hard_cap": config.SPEND_HARD_CAP_USD}


def llm_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    prices = config.PRICES.get(model, {"input": 0.5, "output": 1.0})
    return (tokens_in * prices["input"] + tokens_out * prices["output"]) / 1e6


def tts_cost(char_count: int) -> float:
    return char_count * config.PRICES["elevenlabs_per_1k_chars"] / 1000
