"""The transcript — **every room's way in to `ChatMessage`**.

One table holds every conversation the learner has had: the main Chat, the
Beginner Wing's `basics` chat, and (read-only) whatever the Islands and the
living documents want to look back at. Five rooms wrote the same three
queries against it — "the last N turns", "the teacher's previous turn",
"the few turns around this one".

Ordering is the thing worth pinning down: reads come back **oldest first**,
which is the order every caller then wanted, even though the query has to
run newest-first to take the last N. Each room reversing the list itself
was one `[::-1]` away from a silently backwards prompt.
"""
from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import ChatMessage

MAIN = "main"


def get(s: OrmSession, msg_id: int | None) -> ChatMessage | None:
    return s.get(ChatMessage, msg_id or 0)


def recent(s: OrmSession, user: int, language: str, chat: str = MAIN,
           limit: int = 60) -> list[ChatMessage]:
    """The last `limit` turns of one conversation, oldest first."""
    return list(s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.chat == chat).order_by(ChatMessage.id.desc())
        .limit(limit)).scalars())[::-1]


def around(s: OrmSession, user: int, language: str, chat: str, msg_id: int,
           limit: int = 6) -> list[ChatMessage]:
    """The turns leading up to and including one message, oldest first —
    the context an ask-teacher question is asked inside."""
    return list(s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.chat == chat, ChatMessage.id <= msg_id)
        .order_by(ChatMessage.id.desc()).limit(limit)).scalars())[::-1]


def before(s: OrmSession, user: int, language: str, chat: str, msg_id: int,
           limit: int = 6) -> list[ChatMessage]:
    """The turns leading up to but NOT including one message, oldest first
    — the conversation a reply was written into."""
    return list(s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.chat == chat, ChatMessage.id < msg_id)
        .order_by(ChatMessage.id.desc()).limit(limit)).scalars())[::-1]


def last_teacher(s: OrmSession, user: int, language: str,
                 chat: str = MAIN) -> ChatMessage | None:
    """What the teacher said last — the thing a student reply is a reply
    to, and so the anchor for retro-annotation."""
    return s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.chat == chat, ChatMessage.role == "teacher")
        .order_by(ChatMessage.id.desc())).scalars().first()


def last_teacher_before(s: OrmSession, user: int, language: str, chat: str,
                        msg_id: int) -> ChatMessage | None:
    """The teacher turn a given message was replying to — the one whose
    words a coherent reply is evidence of having understood."""
    return s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.chat == chat, ChatMessage.role == "teacher",
        ChatMessage.id < msg_id)
        .order_by(ChatMessage.id.desc())).scalars().first()


def student_turns(s: OrmSession, user: int, language: str,
                  limit: int = 40) -> list[ChatMessage]:
    """Only what the learner produced, across every conversation — the
    Islands watch for their phrases turning up in real use."""
    return list(s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.role == "student").order_by(ChatMessage.id.desc())
        .limit(limit)).scalars())[::-1]


def add(s: OrmSession, user: int, language: str, chat: str, role: str,
        text: str, meta: dict | None = None) -> ChatMessage:
    """Append a turn and flush, so the caller has its id."""
    msg = ChatMessage(user=user, language=language, chat=chat, role=role,
                      text=text, meta=meta or {})
    s.add(msg)
    s.flush()
    return msg


def clear(s: OrmSession, user: int, language: str, chat: str) -> None:
    """Wipe one conversation — `/dev`'s reset. The evidence it produced
    stays; the log is the source of truth, not the transcript."""
    s.execute(delete(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.chat == chat))
