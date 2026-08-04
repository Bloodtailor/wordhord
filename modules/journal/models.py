"""The tables the Journal owns.

Core's `SCHEMA_VERSION` does not cover them (Aaron, A4): `init_db` creates
`models.CORE_TABLES` and `ensure_tables()` below creates these, additively.
Delete this folder and they stay in the database with every row — dormant,
and picked up again on reinstall.

They are declared on core's `Base` on purpose: every row carries real foreign keys into the spine (the learner, the language, and the teacher's reply in `content`). And because they are on
that `Base`, `services/profile_archive.py` finds them by inspection, so a
restart still archives and restores this room's data without core naming a
single one of these classes.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Text)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, now

SCHEMA_VERSION = 1
STATE_KEY = "module_schema:journal"

class JournalEntry(Base):
    __tablename__ = "journal_entry"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    text: Mapped[str] = mapped_column(Text)
    envelope: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reply_content_id: Mapped[int | None] = mapped_column(ForeignKey("content.id"), nullable=True)
    private: Mapped[bool] = mapped_column(Boolean, default=False)
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


TABLES = (JournalEntry,)


def ensure_tables() -> None:
    """Create this module's tables if missing. Called at the composition
    root after `init_db`; additive only, so installing over an existing
    database leaves every row alone."""
    from app.core.db import engine, session_scope, set_state
    Base.metadata.create_all(engine, tables=[m.__table__ for m in TABLES])
    with session_scope() as s:
        set_state(s, STATE_KEY, {"version": SCHEMA_VERSION})
