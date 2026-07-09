"""Unlock tree — thresholds from config (D1: counts familiar+), plus data
gates (V-4 pitch) and runtime gates (Dojo mic). Suggestions are never gates:
this only controls visibility/celebration, navigation stays free once open.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config, estimator
from app.core.db import get_state
from app.core.models import KnowledgeState, LexemeKanji, Queue

from app.services import celebrations


def _kanji_bearing_count(s: OrmSession, user: int, language: str) -> int:
    fam_ids = select(KnowledgeState.item_id).where(
        KnowledgeState.user == user, KnowledgeState.language == language,
        KnowledgeState.item_type == "lexeme",
        KnowledgeState.channel == estimator.OVERALL,
        KnowledgeState.status.in_(("familiar", "mastered")))
    return s.execute(select(func.count(func.distinct(LexemeKanji.lexeme))).where(
        LexemeKanji.lexeme.in_(fam_ids))).scalar() or 0


def unlocked(s: OrmSession, user: int, language: str) -> dict[str, bool]:
    fam = estimator.familiar_plus_count(s, user, language)
    queued = s.execute(select(func.count()).select_from(Queue).where(
        Queue.user == user, Queue.language == language)).scalar() or 0
    v4 = get_state(s, "audit_v4") or {}
    out = {}
    for feature, req in config.UNLOCK_THRESHOLDS.items():
        ok = True
        if "familiar_plus" in req:
            ok = ok and fam >= req["familiar_plus"]
        if "queued" in req:
            ok = ok and queued >= req["queued"]
        if "kanji_bearing" in req:
            ok = ok and _kanji_bearing_count(s, user, language) >= req["kanji_bearing"]
        if feature == "pitch":
            ok = ok and bool(v4.get("pass"))  # V-4 data gate: fail ⇒ room hides
        out[feature] = ok
    return out


def check_new_unlocks(s: OrmSession, user: int, language: str):
    """Called after evidence lands: enqueue celebrations for fresh unlocks."""
    state = unlocked(s, user, language)
    from app.core.db import set_state
    seen = get_state(s, f"unlocks_seen:{user}:{language}") or {}
    for feature, ok in state.items():
        if ok and not seen.get(feature) and \
                config.UNLOCK_THRESHOLDS.get(feature):
            celebrations.enqueue(s, user, language, "unlock",
                                 {"feature": feature}, dedupe_key=feature)
            seen[feature] = True
    set_state(s, f"unlocks_seen:{user}:{language}", seen)
