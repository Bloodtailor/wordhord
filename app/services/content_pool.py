"""Content pool — store/query generated content. Storage is cheap; prompt
context flows one way: out of Chat (the injection policy lives in the engine,
not here). Corpus counters increment at store time (verified pool entry).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import Content
from app.engine import identity


def store(s: OrmSession, env: dict, kind: str, language: str,
          topics: list[str] | None = None, retelling_of: str = "",
          story_id: str = "", audio_path: str | None = None,
          verified: bool = False, provenance: dict | None = None,
          arbiter=None) -> Content:
    """Resolve identity (counting corpus occurrences) and shelve the envelope."""
    from sqlalchemy.orm.attributes import flag_modified
    row = Content(language=language, kind=kind, text=env.get("text", ""),
                  envelope={}, topics=topics or [],
                  retelling_of=retelling_of, story_id=story_id,
                  audio_path=audio_path,
                  verified=verified, provenance=provenance or {},
                  difficulty_meta=env.get("meta", {}).get("difficulty_realized", {}))
    s.add(row)
    s.flush()
    identity.resolve_envelope(s, env, language, arbiter=arbiter, count=True,
                              context_ref=f"content:{row.id}")
    row.envelope = env
    flag_modified(row, "envelope")  # in-place mutations dodge the diff check
    return row


def query(s: OrmSession, kind: str, language: str, *, unconsumed_only: bool = False,
          verified_only: bool = False, topic: str | None = None,
          retelling_of: str | None = None, limit: int = 20) -> list[Content]:
    q = select(Content).where(Content.language == language, Content.kind == kind,
                              Content.flagged == False)  # noqa: E712
    if unconsumed_only:
        q = q.where(Content.consumed == False)  # noqa: E712
    if verified_only:
        q = q.where(Content.verified == True)  # noqa: E712
    if retelling_of is not None:
        q = q.where(Content.retelling_of == retelling_of)
    rows = s.execute(q.order_by(Content.id).limit(limit * 3)).scalars().all()
    if topic:
        rows = [r for r in rows if topic in (r.topics or [])] or rows
    return rows[:limit]


def chapters_for_story(s: OrmSession, language: str, story_id: str) -> list[Content]:
    """All chapters of one story, oldest first (by chapter number, then id)."""
    if not story_id:
        return []
    rows = s.execute(select(Content).where(
        Content.language == language, Content.story_id == story_id,
        Content.kind == "reader", Content.flagged == False)  # noqa: E712
        .order_by(Content.id)).scalars().all()
    return sorted(rows, key=lambda r: ((r.envelope.get("meta") or {})
                                       .get("reader", {}).get("chapter", 1), r.id))


def consume(s: OrmSession, content_id: int):
    row = s.get(Content, content_id)
    if row:
        row.consumed = True


def buffer_count(s: OrmSession, kind: str, language: str) -> int:
    from sqlalchemy import func
    return s.execute(select(func.count()).select_from(Content).where(
        Content.language == language, Content.kind == kind,
        Content.consumed == False,  # noqa: E712
        Content.flagged == False)).scalar() or 0  # noqa: E712
