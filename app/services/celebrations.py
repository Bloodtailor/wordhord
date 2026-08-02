"""Celebration service — one queue; rooms enqueue, HOME fires them one at a
time; every unlock celebration introduces its feature (copy deck template).
Black Book is exempt by design (App Map §8)."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import Celebration


def enqueue(s: OrmSession, user: int, language: str, kind: str,
            payload: dict | None = None, dedupe_key: str | None = None):
    if dedupe_key:
        existing = s.execute(select(Celebration).where(
            Celebration.user == user, Celebration.language == language,
            Celebration.kind == kind)).scalars().all()
        if any((c.payload or {}).get("dedupe") == dedupe_key for c in existing):
            return
    payload = dict(payload or {})
    if dedupe_key:
        payload["dedupe"] = dedupe_key
    s.add(Celebration(user=user, language=language, kind=kind, payload=payload))


def pending(s: OrmSession, user: int, language: str) -> list[Celebration]:
    return s.execute(select(Celebration).where(
        Celebration.user == user, Celebration.language == language,
        Celebration.fired_ts.is_(None)).order_by(Celebration.id)).scalars().all()


def clear_pending(s: OrmSession, user: int, language: str):
    """Drop everything queued but not yet shown — `/dev`'s reset, so a
    ceremony can be triggered again from a clean queue."""
    from sqlalchemy import delete
    s.execute(delete(Celebration).where(
        Celebration.user == user, Celebration.language == language,
        Celebration.fired_ts.is_(None)))


def fire(s: OrmSession, celebration_id: int):
    row = s.get(Celebration, celebration_id)
    if row and row.fired_ts is None:
        row.fired_ts = dt.datetime.now(dt.timezone.utc)
