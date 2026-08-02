"""Unlock tree — each room's OWN precondition (D1: counts familiar+), plus
declared data gates. Suggestions are never gates: this controls visibility
and celebration only; navigation stays free once a room is open.

The rules come FROM the rooms. `app/web/registry.py` collects every room's
`MANIFEST["unlock"]`, and `app/main.py` — the composition root — hands the
collector to `set_rules_provider`. Services must not import the web layer,
so the wiring points downward and this module never needs to know where a
room lives. When rooms become `modules/<id>/`, only the provider changes.
"""
from __future__ import annotations

from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config, estimator
from app.core.db import get_state
from app.core.models import KnowledgeState, LexemeKanji, Queue

from app.services import celebrations

DEV_UNLOCK_STATE_KEY = "dev_unlock_all"

_rules_provider: Callable[[], dict[str, dict]] = dict


def set_rules_provider(fn: Callable[[], dict[str, dict]]):
    """Wired once, by the composition root."""
    global _rules_provider
    _rules_provider = fn


def rules() -> dict[str, dict]:
    return _rules_provider()


def dev_unlock_all(s: OrmSession) -> bool:
    """The testing bypass that replaced lowering the real thresholds.
    Env sets the launch default; the /dev toggle persists an override."""
    stored = get_state(s, DEV_UNLOCK_STATE_KEY)
    if stored is None:
        return config.DEV_UNLOCK_ALL
    return bool(stored.get("on"))


def _kanji_bearing_count(s: OrmSession, user: int, language: str) -> int:
    # FLAGGED: a Japanese-specific requirement still evaluated in core.
    # It moves into the ja module's manifest in Step 8 of the module plan.
    fam_ids = select(KnowledgeState.item_id).where(
        KnowledgeState.user == user, KnowledgeState.language == language,
        KnowledgeState.item_type == "lexeme",
        KnowledgeState.channel == estimator.OVERALL,
        KnowledgeState.status.in_(("familiar", "mastered")))
    return s.execute(select(func.count(func.distinct(LexemeKanji.lexeme))).where(
        LexemeKanji.lexeme.in_(fam_ids))).scalar() or 0


def unlocked(s: OrmSession, user: int, language: str) -> dict[str, bool]:
    known = rules()
    if dev_unlock_all(s):
        return {feature: True for feature in known}
    fam = estimator.familiar_plus_count(s, user, language)
    queued = s.execute(select(func.count()).select_from(Queue).where(
        Queue.user == user, Queue.language == language)).scalar() or 0
    out = {}
    for feature, req in known.items():
        ok = True
        if "familiar_plus" in req:
            ok = ok and fam >= req["familiar_plus"]
        if "queued" in req:
            ok = ok and queued >= req["queued"]
        if "kanji_bearing" in req:
            ok = ok and _kanji_bearing_count(s, user, language) >= req["kanji_bearing"]
        # A data gate the room DECLARES, rather than an `if feature ==` here:
        # pitch names `audit_v4`, which failed at 60% against a 95% bar, so
        # the room stays hidden until a passing audit — not a code change.
        if req.get("gate"):
            ok = ok and bool((get_state(s, req["gate"]) or {}).get("pass"))
        out[feature] = ok
    return out


def check_new_unlocks(s: OrmSession, user: int, language: str):
    """Called after evidence lands: enqueue celebrations for fresh unlocks."""
    state = unlocked(s, user, language)
    from app.core.db import set_state
    known = rules()
    seen = get_state(s, f"unlocks_seen:{user}:{language}") or {}
    for feature, ok in state.items():
        # a room with no precondition was never locked, so it never "opens"
        if ok and not seen.get(feature) and known.get(feature):
            celebrations.enqueue(s, user, language, "unlock",
                                 {"feature": feature}, dedupe_key=feature)
            seen[feature] = True
    set_state(s, f"unlocks_seen:{user}:{language}", seen)
