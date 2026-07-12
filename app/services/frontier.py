"""frontier(n, mode, lang) — the ONE word selector.

Every activity that needs 'which words should this session use' calls this;
nothing else picks words. Modes:
  reinforce70/new30 — mostly learning/familiar words + some fresh queue/band picks
  due               — deliberate-study words + low-confidence familiar (probe set)
  known-only        — familiar+ only (games, islands: no unknowns allowed)

Deliberate-study words (the learn list) lead every generating mode:
words merely ENCOUNTERED in passing rank below words the learner has
explicitly claimed — queued < has a flashcard < in the Black Book.
"""
from __future__ import annotations

import random

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core import estimator
from app.core.models import BlackBook, Card, KnowledgeState, Lexeme, Queue


def _lexemes(s: OrmSession, ids: list[int]) -> list[Lexeme]:
    if not ids:
        return []
    rows = s.execute(select(Lexeme).where(Lexeme.id.in_(ids))).scalars().all()
    by_id = {r.id: r for r in rows}
    return [by_id[i] for i in ids if i in by_id
            and not by_id[i].non_study and not by_id[i].is_function_word]


def _ids_by_status(s: OrmSession, user: int, lang: str,
                   statuses: tuple[str, ...], limit: int = 400) -> list[int]:
    return list(s.execute(select(KnowledgeState.item_id).where(
        KnowledgeState.user == user, KnowledgeState.language == lang,
        KnowledgeState.item_type == "lexeme",
        KnowledgeState.channel == estimator.OVERALL,
        KnowledgeState.status.in_(statuses)).limit(limit)).scalars())


def learn_list(s: OrmSession, user: int, lang: str) -> list[int]:
    """The learner's deliberate-study words, strongest claim first:
    Black Book (it keeps slipping — weight 3) > has an active flashcard
    (weight 2) > queued learn-this intent (weight 1). Order is shuffled
    WITHIN a weight tier so repeated generations vary."""
    weights: dict[int, int] = {}
    for lid in s.execute(select(Queue.lexeme).where(
            Queue.user == user, Queue.language == lang,
            Queue.consumed == False)).scalars():  # noqa: E712
        weights[lid] = max(weights.get(lid, 0), 1)
    for lid in s.execute(select(Card.item_id).where(
            Card.user == user, Card.language == lang,
            Card.item_type == "lexeme",
            Card.suspended == False)).scalars():  # noqa: E712
        weights[lid] = max(weights.get(lid, 0), 2)
    for lid in s.execute(select(BlackBook.lexeme).where(
            BlackBook.user == user, BlackBook.language == lang,
            BlackBook.struck_ts.is_(None))).scalars():
        weights[lid] = max(weights.get(lid, 0), 3)
    ids = list(weights)
    random.shuffle(ids)
    return sorted(ids, key=lambda i: -weights[i])


def frontier(s: OrmSession, n: int, mode: str, lang: str,
             user: int = 1) -> list[Lexeme]:
    if mode == "known-only":
        ids = _ids_by_status(s, user, lang, ("familiar", "mastered"))
        random.shuffle(ids)
        return _lexemes(s, ids)[:n]

    if mode == "due":
        deliberate = learn_list(s, user, lang)
        probes = _ids_by_status(s, user, lang, ("learning", "encountered"))
        random.shuffle(probes)
        seen: set[int] = set()
        ids = [i for i in deliberate + probes
               if not (i in seen or seen.add(i))]
        return _lexemes(s, ids)[:n]

    # reinforce70/new30 (default) — learn-list words lead the reinforce leg
    deliberate = learn_list(s, user, lang)
    reinforce = _ids_by_status(s, user, lang, ("learning", "familiar", "queued"))
    random.shuffle(reinforce)
    fresh = _ids_by_status(s, user, lang, ("encountered",))
    random.shuffle(fresh)
    n_new = max(1, round(n * 0.3)) if fresh else 0
    picks = deliberate + reinforce
    seen = set()
    picks = [i for i in picks if not (i in seen or seen.add(i))][: n - n_new] \
        + fresh[:n_new]
    seen = set()
    picks = [i for i in picks if not (i in seen or seen.add(i))]
    return _lexemes(s, picks)[:n]
