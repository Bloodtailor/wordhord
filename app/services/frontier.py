"""frontier(n, mode, lang) — the ONE word selector.

Every activity that needs 'which words should this session use' calls this;
nothing else picks words. Modes:
  reinforce70/new30 — mostly learning/familiar words + some fresh queue/band picks
  due               — queued items + low-confidence familiar (probe set)
  known-only        — familiar+ only (games, islands: no unknowns allowed)
"""
from __future__ import annotations

import random

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core import estimator
from app.core.models import KnowledgeState, Lexeme, Queue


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


def frontier(s: OrmSession, n: int, mode: str, lang: str,
             user: int = 1) -> list[Lexeme]:
    if mode == "known-only":
        ids = _ids_by_status(s, user, lang, ("familiar", "mastered"))
        random.shuffle(ids)
        return _lexemes(s, ids)[:n]

    if mode == "due":
        queued = list(s.execute(select(Queue.lexeme).where(
            Queue.user == user, Queue.language == lang,
            Queue.consumed == False)  # noqa: E712
            .order_by(Queue.priority.desc(), Queue.added)).scalars())
        probes = _ids_by_status(s, user, lang, ("learning", "encountered"))
        random.shuffle(probes)
        seen: set[int] = set()
        ids = [i for i in queued + probes if not (i in seen or seen.add(i))]
        return _lexemes(s, ids)[:n]

    # reinforce70/new30 (default)
    reinforce = _ids_by_status(s, user, lang, ("learning", "familiar", "queued"))
    random.shuffle(reinforce)
    fresh = _ids_by_status(s, user, lang, ("encountered",))
    random.shuffle(fresh)
    n_new = max(1, round(n * 0.3)) if fresh else 0
    picks = reinforce[: n - n_new] + fresh[:n_new]
    seen = set()
    picks = [i for i in picks if not (i in seen or seen.add(i))]
    return _lexemes(s, picks)[:n]
