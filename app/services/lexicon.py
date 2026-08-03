"""The lexicon — **every room's way in to `Lexeme` and `Sense`**.

Eight rooms reached past the services for a word and its gloss, and the
"first sense" query was hand-written seven times across the app. Two
orderings had grown up under one name, so both are spelled out here:

- `primary_sense` — the earliest recorded sense. This is what a gloss
  surface shows (the Atlas list, a card back, an image caption), because
  it is the meaning the word was first met in and it does not move under
  the learner.
- `commonest_sense` — the most-attested sense. `words.tl_definition` wants
  this one: a definition should describe the meaning actually being met.

Rooms get the ORM row back (the shape `cards.py` set) — what they must not
do is know the table.
"""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import Lexeme, Sense


def get(s: OrmSession, lexeme_id: int | None) -> Lexeme | None:
    return s.get(Lexeme, lexeme_id or 0)


def by_ids(s: OrmSession, ids: Iterable[int]) -> list[Lexeme]:
    """Several words in one trip — the wing's known-word filters."""
    ids = list(ids)
    if not ids:
        return []
    return list(s.execute(select(Lexeme).where(Lexeme.id.in_(ids))).scalars())


def all_for(s: OrmSession, language: str) -> list[Lexeme]:
    """The whole lexicon of a language — the Settings export, which is the
    only caller that legitimately wants all of it."""
    return list(s.execute(select(Lexeme).where(
        Lexeme.language == language)).scalars())


def ids_for(s: OrmSession, language: str) -> set[int]:
    """Which word ids belong to this language.

    A module with its own index into the lexicon (`lang-ja`'s kanji map)
    used to reach it with a join onto `Lexeme`. It gets the id set and
    intersects — the module keeps its own table and never names the
    spine's.
    """
    return set(s.execute(select(Lexeme.id).where(
        Lexeme.language == language)).scalars())


def senses(s: OrmSession, lexeme_id: int) -> list[Sense]:
    """All senses, oldest first — the popover shows the whole list."""
    return list(s.execute(select(Sense).where(Sense.lexeme == lexeme_id)
                          .order_by(Sense.id)).scalars())


def primary_sense(s: OrmSession, lexeme_id: int) -> Sense | None:
    return s.execute(select(Sense).where(Sense.lexeme == lexeme_id)
                     .order_by(Sense.id)).scalars().first()


def commonest_sense(s: OrmSession, lexeme_id: int) -> Sense | None:
    return s.execute(select(Sense).where(Sense.lexeme == lexeme_id)
                     .order_by(Sense.occurrences.desc(), Sense.id)
                     ).scalars().first()


def gloss(s: OrmSession, lexeme_id: int) -> str:
    """The one line a room actually wanted when it went looking for a
    sense. Empty when the word has no gloss yet — never a placeholder."""
    sense = primary_sense(s, lexeme_id)
    return sense.gloss_native if sense else ""
