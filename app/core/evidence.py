"""THE bus: post(), recompute(), explain().

One append-only writer; every room posts observations through it; beliefs
recompute centrally; nothing writes knowledge state directly. Determinism
contract (AC-7): recompute() == incremental state.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config, estimator
from app.core.models import Evidence, KnowledgeState


def post(s: OrmSession, *, user: int, language: str, item_type: str,
         item_id: int, channel: str, signal: str, strength: float = 1.0,
         activity: str = "", session: int | None = None,
         context_ref: str = "") -> Evidence:
    """Append one evidence row and incrementally update beliefs."""
    if signal not in config.SIGNAL_WEIGHTS:
        raise ValueError(f"unknown evidence signal: {signal}")
    ev = Evidence(user=user, language=language, session=session,
                  activity=activity, item_type=item_type, item_id=item_id,
                  channel=channel, signal=signal, strength=strength,
                  context_ref=context_ref)
    s.add(ev)
    _apply(s, ev)
    return ev


def _apply(s: OrmSession, ev: Evidence, derive_status: bool = True):
    ks = estimator.get_or_create_ks(s, ev.user, ev.language, ev.item_type,
                                    ev.item_id, ev.channel)
    estimator.apply_signal(ks, ev.signal, ev.strength, ev.ts)
    overall = estimator.get_or_create_ks(s, ev.user, ev.language, ev.item_type,
                                         ev.item_id, estimator.OVERALL)
    estimator.apply_signal(overall, ev.signal, ev.strength, ev.ts)
    if derive_status:
        _refresh_status(s, ev.user, ev.language, ev.item_type, ev.item_id, overall)


def _refresh_status(s: OrmSession, user: int, language: str, item_type: str,
                    item_id: int, overall: KnowledgeState | None = None):
    if overall is None:
        overall = estimator.get_or_create_ks(s, user, language, item_type,
                                             item_id, estimator.OVERALL)
    overall.status = estimator.derive_item_status(s, user, language,
                                                  item_type, item_id)


def refresh_item_status(s: OrmSession, user: int, language: str,
                        item_type: str, item_id: int):
    """Public hook for non-evidence status changers (queue adds, etc.)."""
    _refresh_status(s, user, language, item_type, item_id)


def recompute(s: OrmSession, user: int, language: str):
    """Full rebuild of knowledge_state from the evidence log (the determinism
    check compares this against incrementally-maintained state)."""
    s.execute(delete(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.language == language))
    s.flush()
    rows = s.execute(select(Evidence).where(
        Evidence.user == user, Evidence.language == language)
        .order_by(Evidence.ts, Evidence.id)).scalars().all()
    for ev in rows:
        _apply(s, ev, derive_status=False)  # statuses derived once, at the end
    seen = {(ev.item_type, ev.item_id) for ev in rows}
    for item_type, item_id in seen:
        _refresh_status(s, user, language, item_type, item_id)


def explain(s: OrmSession, user: int, item_type: str, item_id: int,
            limit: int = 50) -> dict:
    """The receipts: powers the Atlas trail + the popover's 'why this?'."""
    rows = s.execute(select(Evidence).where(
        Evidence.user == user, Evidence.item_type == item_type,
        Evidence.item_id == item_id)
        .order_by(Evidence.ts.desc()).limit(limit)).scalars().all()
    channels = s.execute(select(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.item_type == item_type,
        KnowledgeState.item_id == item_id)).scalars().all()
    status = "unseen"
    beliefs = {}
    for ks in channels:
        if ks.channel == estimator.OVERALL:
            status = ks.status
        else:
            beliefs[ks.channel] = {
                "p_known": round(estimator.p_known(ks.alpha, ks.beta), 3),
                "observations": round(estimator.observations(ks.alpha, ks.beta), 1),
            }
    return {
        "status": status,
        "beliefs": beliefs,
        "trail": [{
            "ts": ev.ts.isoformat() if isinstance(ev.ts, dt.datetime) else str(ev.ts),
            "activity": ev.activity, "channel": ev.channel,
            "signal": ev.signal, "strength": ev.strength,
            "context_ref": ev.context_ref,
        } for ev in rows],
    }
