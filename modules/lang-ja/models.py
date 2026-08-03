"""The tables Japanese owns.

`kanji`, `component` and `lexeme_kanji` were core tables until Step 8 of the
module plan. Nothing outside this module has ever queried them — the Atlas's
kanji search, the furigana policy and the flashcard kanji line all arrive
through hooks — so they were core only by habit.

**Module tables are additive and they carry their own version** (Aaron, A4).
Core's `SCHEMA_VERSION` stops covering them: `init_db` creates exactly
`models.CORE_TABLES`, and `ensure_tables()` below is the only thing that
creates these. Delete this folder and the three tables stay in the database,
dormant, with every row intact — reinstalling the module finds Aaron's kanji
map exactly as he left it.

They are declared on core's `Base` on purpose: `lexeme_kanji.lexeme` is a
real foreign key into the spine, and SQLite resolves that inside one
MetaData. Ownership is enforced by *who creates what*, not by keeping two
metadatas apart.
"""
from __future__ import annotations

from sqlalchemy import (JSON, Boolean, ForeignKey, Index, Integer, String,
                        Text)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base

# Bumped only when THIS module's tables change. Core's schema version and
# this one move independently, which is the whole point of A4.
SCHEMA_VERSION = 1
STATE_KEY = "module_schema:lang-ja"


class Kanji(Base):
    __tablename__ = "kanji"
    id: Mapped[int] = mapped_column(primary_key=True)
    char: Mapped[str] = mapped_column(String(4), unique=True)
    core_meanings: Mapped[list] = mapped_column(JSON, default=list)
    components: Mapped[list] = mapped_column(JSON, default=list)
    kun_readings: Mapped[list] = mapped_column(JSON, default=list)
    on_readings: Mapped[list] = mapped_column(JSON, default=list)
    story: Mapped[str] = mapped_column(Text, default="")        # the mnemonic
    stroke_note: Mapped[str] = mapped_column(Text, default="")
    # a component rename makes dependent stories stale (core schema v5)
    story_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    # core v7: 0 = legacy flat component list (every nesting level mixed in);
    # 1 = top-level-only split — legacy rows regenerate on next touch
    split_version: Mapped[int] = mapped_column(Integer, default=0)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class Component(Base):
    __tablename__ = "component"
    id: Mapped[int] = mapped_column(primary_key=True)
    glyph: Mapped[str] = mapped_column(String(4), unique=True)
    ratified_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    candidates: Mapped[list] = mapped_column(JSON, default=list)  # {name, author, note}
    phonetic_hint: Mapped[str] = mapped_column(String(80), default="")
    canon_notes: Mapped[str] = mapped_column(Text, default="")
    # core v7: this component's own immediate split (list of glyphs) —
    # null = never computed, [] = atomic (splits no further)
    parts: Mapped[list | None] = mapped_column(JSON, nullable=True)


class LexemeKanji(Base):
    """One row per kanji in a lemma — the index Kanji Genesis reads and the
    Atlas searches. Written by the `index_lexeme` hook at word creation."""
    __tablename__ = "lexeme_kanji"
    id: Mapped[int] = mapped_column(primary_key=True)
    lexeme: Mapped[int] = mapped_column(ForeignKey("lexeme.id"))
    char: Mapped[str] = mapped_column(String(4))
    position: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (Index("ix_lexkanji_char", "char"),)


TABLES = (Kanji, Component, LexemeKanji)


def ensure_tables() -> None:
    """Create this module's tables if they are missing, and record the
    version. Called at the composition root, after `init_db`.

    Additive only: it never drops or rewrites, so installing the module on a
    database that already holds Aaron's 500+ kanji rows is a no-op that
    leaves every one of them alone. `create_all` is checkfirst by default —
    the columns core's v5/v7 migrations added are already there on an old
    database, and a new one gets them from the model.
    """
    from app.core.db import engine, session_scope, set_state
    Base.metadata.create_all(engine, tables=[m.__table__ for m in TABLES])
    with session_scope() as s:
        set_state(s, STATE_KEY, {"version": SCHEMA_VERSION})
