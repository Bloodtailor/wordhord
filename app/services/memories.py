"""Memories / the dossier — written by the chats, at session end and every
~10 turns; read by content-generating activities. Auto-committed, editable,
never written by non-chat rooms (exception: Weather game facts, by ledger).
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import Memory, User
from app.engine import prompts


def dossier(s: OrmSession, user: int, language: str, max_items: int = 40) -> str:
    """Prompt-ready block: the student as the teacher knows them."""
    u = s.get(User, user)
    rows = s.execute(select(Memory).where(
        Memory.user == user, Memory.language == language,
        Memory.deleted == False)  # noqa: E712
        .order_by(Memory.id.desc()).limit(max_items)).scalars().all()
    lines = [f"- Student's name: {u.name}" if u and u.name else "- (name not given yet)"]
    for kind in ("fact", "interest", "joke", "summary"):
        for m in [r for r in rows if r.kind == kind][:12]:
            lines.append(f"- [{kind}] {m.text}")
    return "\n".join(lines)


def extract_items(language: str, existing_dossier: str,
                  transcript: str) -> list[dict]:
    """LLM extraction pass (no DB session — lock hygiene)."""
    from app.services import providers
    raw = providers.deepseek_chat([
        {"role": "user", "content": prompts.load(
            language, "memory_extract", EXISTING=existing_dossier,
            TRANSCRIPT=transcript[:6000])},
    ], json_mode=True, temperature=0.2, max_tokens=800)["text"]
    try:
        return json.loads(raw).get("memories", [])
    except json.JSONDecodeError:
        return []


def save_items(s: OrmSession, user: int, language: str, items: list[dict],
               session_id: int | None = None, private: bool = False) -> int:
    n = 0
    for it in items[:6]:
        if it.get("kind") in ("fact", "interest", "joke", "summary") and it.get("text"):
            s.add(Memory(user=user, language=language, kind=it["kind"],
                         text=it["text"][:400], source_session=session_id,
                         private=private))
            n += 1
    return n


def list_memories(s: OrmSession, user: int, language: str) -> list[dict]:
    rows = s.execute(select(Memory).where(
        Memory.user == user, Memory.language == language,
        Memory.deleted == False)  # noqa: E712
        .order_by(Memory.id.desc())).scalars().all()
    return [{"id": m.id, "kind": m.kind, "text": m.text,
             "created": m.created.isoformat() if m.created else "",
             "private": m.private} for m in rows]


def edit(s: OrmSession, memory_id: int, text: str | None = None,
         delete: bool = False):
    m = s.get(Memory, memory_id)
    if not m:
        return
    if delete:
        m.deleted = True
    elif text is not None:
        m.text = text[:400]
        m.edited = True
