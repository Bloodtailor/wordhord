"""Word Services backend — THE universal lookup (App Map §6.1).

words.popover(token_ref) -> PopoverData; decorate_envelope() stamps
per-token render policy (furigana visibility per-kanji, status) so every
screen renders identically from the same machinery.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config, estimator, evidence
from app.core.models import (BlackBook, Evidence, KnowledgeState, Lexeme,
                             Profile, Queue, Sense)
from app.engine import rulebook


def _kanji_known(s: OrmSession, user: int, language: str, chars: set[str]) -> dict:
    """P(read) per kanji char for furigana policy."""
    from app.core.models import Kanji
    out = {}
    if not chars:
        return out
    rows = s.execute(select(Kanji).where(Kanji.char.in_(chars))).scalars().all()
    by_char = {k.char: k.id for k in rows}
    if not by_char:
        return {c: 0.0 for c in chars}
    ks = s.execute(select(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.item_type == "kanji",
        KnowledgeState.item_id.in_(list(by_char.values())),
        KnowledgeState.channel == "read_kanji_ctx")).scalars().all()
    p_by_id = {k.item_id: estimator.p_known(k.alpha, k.beta) for k in ks}
    for c in chars:
        out[c] = p_by_id.get(by_char.get(c, -1), 0.0)
    return out


def decorate_envelope(s: OrmSession, user: int, env: dict,
                      language: str = "ja") -> dict:
    """Add render policy to each token: furigana_show, status, function_word."""
    prof = s.execute(select(Profile).where(
        Profile.user == user, Profile.language == language,
        Profile.archived == False)).scalars().first()  # noqa: E712
    default_on = prof.furigana_default_on if prof else True
    tokens = env.get("tokens", [])
    chars = {ch for t in tokens for ch in t.get("surface", "")
             if rulebook.HAS_KANJI.match(ch)}
    kanji_p = _kanji_known(s, user, language, chars)

    lex_ids = [t.get("lexeme_id") for t in tokens if t.get("lexeme_id")]
    statuses = {}
    if lex_ids:
        rows = s.execute(select(KnowledgeState).where(
            KnowledgeState.user == user, KnowledgeState.item_type == "lexeme",
            KnowledgeState.item_id.in_(lex_ids),
            KnowledgeState.channel == estimator.OVERALL)).scalars().all()
        statuses = {r.item_id: r.status for r in rows}
    for t in tokens:
        t["status"] = statuses.get(t.get("lexeme_id"), "unseen")
        surf_kanji = [ch for ch in t.get("surface", "")
                      if rulebook.HAS_KANJI.match(ch)]
        if not surf_kanji:
            t["furigana_show"] = False
        elif default_on:
            # D3=on: furigana until the word's kanji prove known (p >= .8 all)
            t["furigana_show"] = not all(kanji_p.get(c, 0) >= 0.8
                                         for c in surf_kanji)
        else:
            # D3=off: appears only after a reveal showed a kanji is unknown
            t["furigana_show"] = any(0 < kanji_p.get(c, 0) < 0.5
                                     for c in surf_kanji)
    return env


def popover(s: OrmSession, user: int, language: str, lexeme_id: int,
            sense_id: int | None = None) -> dict:
    lx = s.get(Lexeme, lexeme_id)
    if lx is None:
        return {"error": "unknown word"}
    senses = s.execute(select(Sense).where(Sense.lexeme == lexeme_id)
                       .order_by(Sense.id)).scalars().all()
    sense = next((x for x in senses if x.id == sense_id), senses[0] if senses else None)
    seen = s.execute(select(func.count()).select_from(Evidence).where(
        Evidence.user == user, Evidence.item_type == "lexeme",
        Evidence.item_id == lexeme_id)).scalar() or 0
    queued = s.execute(select(Queue.id).where(
        Queue.user == user, Queue.lexeme == lexeme_id,
        Queue.consumed == False)).first() is not None  # noqa: E712
    in_bb = s.execute(select(BlackBook.id).where(
        BlackBook.user == user, BlackBook.lexeme == lexeme_id,
        BlackBook.struck_ts.is_(None))).first() is not None
    overall = s.execute(select(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.item_type == "lexeme",
        KnowledgeState.item_id == lexeme_id,
        KnowledgeState.channel == estimator.OVERALL)).scalars().first()
    # Sense bridge: if this occurrence's sense is new but others are known.
    bridge = None
    if sense and len(senses) > 1 and seen > 1:
        first = senses[0]
        if first.id != sense.id:
            bridge = {"known_gloss": first.gloss_native,
                      "new_gloss": sense.gloss_native}
    return {
        "lexeme_id": lx.id, "lemma": lx.lemma, "reading": lx.lemma_reading,
        "pos": lx.pos_class, "gloss": sense.gloss_native if sense else "",
        "senses": [{"id": x.id, "gloss": x.gloss_native} for x in senses],
        "bridge": bridge,
        "mwe": lx.mwe, "mwe_parts": lx.mwe_components if lx.mwe else [],
        "seen": seen, "status": overall.status if overall else "unseen",
        "queued": queued, "in_black_book": in_bb,
        "band": lx.band, "non_study": lx.non_study,
    }


def reveal(s: OrmSession, user: int, language: str, lexeme_id: int,
           channel: str = "read_kanji_ctx", activity: str = "chat",
           context_ref: str = "", session_id: int | None = None):
    """The click IS the flag — a click is only evidence, never a card."""
    evidence.post(s, user=user, language=language, item_type="lexeme",
                  item_id=lexeme_id, channel=channel, signal="reveal_click",
                  activity=activity, session=session_id, context_ref=context_ref)


def learn_this(s: OrmSession, user: int, language: str, lexeme_id: int,
               intent: str = "whole-word", intent_context: str = "",
               source: str = "click") -> bool:
    exists = s.execute(select(Queue.id).where(
        Queue.user == user, Queue.lexeme == lexeme_id,
        Queue.consumed == False)).first()  # noqa: E712
    if exists:
        return False
    s.add(Queue(user=user, language=language, lexeme=lexeme_id,
                intent=intent, intent_context=intent_context, source=source))
    evidence.refresh_item_status(s, user, language, "lexeme", lexeme_id)
    return True


def add_black_book(s: OrmSession, user: int, language: str, lexeme_id: int,
                   note: str = "") -> bool:
    exists = s.execute(select(BlackBook.id).where(
        BlackBook.user == user, BlackBook.lexeme == lexeme_id,
        BlackBook.struck_ts.is_(None))).first()
    if exists:
        return False
    s.add(BlackBook(user=user, language=language, lexeme=lexeme_id, note=note))
    return True
