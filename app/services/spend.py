"""Spend meter — self-computed, never provider-queried.

Every LLM response reports exact token usage; ElevenLabs reports characters;
multiply by the price table. Caps degrade gracefully: audio first (Degraded),
then paid calls halt (Halted). Copy for the banners lives in the copy deck.
"""
from __future__ import annotations

import datetime as dt
import threading

from sqlalchemy import select

from app.core import config
from app.core.db import session_scope
from app.core.models import AppState

ALLOWED, DEGRADED, HALTED = "allowed", "degraded", "halted"
_lock = threading.Lock()
_MONTH_KEY = "spend_month"


def _month() -> str:
    return dt.date.today().strftime("%Y-%m")


def _load() -> dict:
    with session_scope() as s:
        row = s.get(AppState, _MONTH_KEY)
        data = row.value if row else {}
    if data.get("month") != _month():
        data = {"month": _month(), "total_usd": 0.0, "by_provider": {}, "calls": 0}
    return data


def record(provider: str, usd: float, detail: str = ""):
    with _lock, session_scope() as s:
        row = s.get(AppState, _MONTH_KEY)
        data = row.value if row else {}
        if data.get("month") != _month():
            data = {"month": _month(), "total_usd": 0.0, "by_provider": {}, "calls": 0}
        data["total_usd"] = round(data.get("total_usd", 0.0) + usd, 6)
        by = data.setdefault("by_provider", {})
        by[provider] = round(by.get(provider, 0.0) + usd, 6)
        data["calls"] = data.get("calls", 0) + 1
        if row:
            row.value = dict(data)
        else:
            s.add(AppState(key=_MONTH_KEY, value=data))


def guard(call_cost_est: float = 0.0, kind: str = "text") -> str:
    """Allowed | Degraded (audio halts, text continues) | Halted (paid calls stop)."""
    total = _load().get("total_usd", 0.0)
    if total + call_cost_est >= config.SPEND_HARD_CAP_USD:
        return HALTED
    if total + call_cost_est >= config.SPEND_SOFT_CAP_USD:
        return HALTED if kind == "audio" else DEGRADED
    return ALLOWED


def summary() -> dict:
    data = _load()
    data["soft_cap"] = config.SPEND_SOFT_CAP_USD
    data["hard_cap"] = config.SPEND_HARD_CAP_USD
    return data


def llm_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    prices = config.PRICES.get(model, {"input": 0.5, "output": 1.0})
    return (tokens_in * prices["input"] + tokens_out * prices["output"]) / 1e6


def tts_cost(char_count: int) -> float:
    return char_count * config.PRICES["elevenlabs_per_1k_chars"] / 1000
