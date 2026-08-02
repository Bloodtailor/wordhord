"""The hoard's portrait — the LLM looks at what the student has actually
gathered (mastered/familiar/learning words, their interests, recent
conversation) and describes what this hoard lets them talk about in the
real world, plus short topic tags. Celebration, grounded in evidence.

Fire-and-forget refresh: the dashboard always serves the cached portrait;
a background thread repaints it when the hoard has grown or the portrait
has aged. All DB reads happen in a closed session BEFORE the LLM call
(the SQLite law: never hold a session across a provider call).
"""
from __future__ import annotations

import datetime as dt
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.db import get_state, session_scope, set_state

PORTRAIT_STALE_GROWTH = 10   # familiar+ words gained since the last paint
PORTRAIT_STALE_DAYS = 7

_inflight: set[str] = set()
_inflight_lock = threading.Lock()


def _key(user: int, language: str) -> str:
    return f"hoard_portrait:{user}:{language}"


def get_cached(s: OrmSession, user: int, language: str) -> dict | None:
    return get_state(s, _key(user, language))


def _stale(cache: dict | None, fam_now: int) -> bool:
    if not cache or not cache.get("text"):
        return True
    if fam_now - int(cache.get("familiar_at") or 0) >= PORTRAIT_STALE_GROWTH:
        return True
    try:
        at = dt.datetime.fromisoformat(cache["at"])
    except (KeyError, ValueError):
        return True
    now = dt.datetime.now(dt.timezone.utc)
    if at.tzinfo is None:
        at = at.replace(tzinfo=dt.timezone.utc)
    return (now - at).days >= PORTRAIT_STALE_DAYS


def _word_lines(s: OrmSession, user: int, language: str) -> str:
    from app.core import estimator
    from app.core.models import KnowledgeState, Lexeme, Sense
    caps = {"mastered": 60, "familiar": 40, "learning": 20}
    lines = []
    for status, cap in caps.items():
        ids = list(s.execute(select(KnowledgeState.item_id).where(
            KnowledgeState.user == user, KnowledgeState.language == language,
            KnowledgeState.item_type == "lexeme",
            KnowledgeState.channel == estimator.OVERALL,
            KnowledgeState.status == status)
            .order_by(KnowledgeState.last_seen.desc()).limit(cap)).scalars())
        words = []
        for i in ids:
            lx = s.get(Lexeme, i)
            if lx is None or lx.is_function_word or lx.non_study:
                continue
            sense = s.execute(select(Sense).where(Sense.lexeme == lx.id)
                              .order_by(Sense.id)).scalars().first()
            gloss = f" ({sense.gloss_native})" if sense and sense.gloss_native \
                else ""
            words.append(lx.lemma + gloss)
        if words:
            lines.append(f"{status.upper()}: " + "、".join(words))
    return "\n".join(lines)


def _recent_conversation(s: OrmSession, user: int, language: str) -> str:
    from app.core.models import ChatMessage
    msgs = s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.role.in_(("student", "teacher")))
        .order_by(ChatMessage.id.desc()).limit(30)).scalars().all()
    return "\n".join(f"{'T' if m.role == 'teacher' else 'S'}: {m.text[:160]}"
                     for m in reversed(msgs))


def _recent_topics(s: OrmSession, language: str) -> str:
    from app.core.models import Content
    rows = s.execute(select(Content.topics).where(
        Content.language == language)
        .order_by(Content.id.desc()).limit(50)).scalars().all()
    seen: list[str] = []
    for topics in rows:
        for t in topics or []:
            if t and t not in seen:
                seen.append(t)
    return "、".join(seen[:20])


def refresh(user: int, language: str, llm=None) -> dict | None:
    """One paint. Reads in a closed session, calls the LLM with none open,
    writes the cache in a fresh session. Returns the new cache or None."""
    from app.core import estimator
    from app.engine import envelope as eng_envelope
    from app.engine import prompts
    from app.services import localization, memories
    with session_scope() as s:
        fam_now = estimator.familiar_plus_count(s, user, language)
        words = _word_lines(s, user, language)
        facts = memories.get_facts(s, user, language)["text"][:800]
        convo = _recent_conversation(s, user, language)
        topics = _recent_topics(s, language)
    if not words:
        return None   # nothing to celebrate yet
    prompt = prompts.load(language, "hoard_portrait", WORDS=words,
                          FACTS=facts, CONVERSATION=convo, TOPICS=topics)

    def _default(messages):
        from app.platform import providers
        return providers.deepseek_chat(messages, json_mode=True,
                                       temperature=0.7,
                                       max_tokens=500)["text"]
    try:
        raw = (llm or _default)([{"role": "user", "content": prompt}])
        data = eng_envelope.parse_llm_json(raw)
    except Exception:
        return None
    text = str(data.get("portrait") or "").strip()
    if len(text) > 450:
        # trim at the last full sentence, never mid-thought
        cut = max(text.rfind(end, 0, 450) for end in (".", "。", "!", "？", "?"))
        text = text[:cut + 1] if cut > 0 else text[:450]
    tags = [str(t).strip() for t in (data.get("tags") or [])
            if str(t).strip()][:8]
    if not text or localization.voice_check(text):
        return None   # empty or guilt-flavored: keep whatever we had
    cache = {"text": text, "tags": tags,
             "at": dt.datetime.now(dt.timezone.utc).isoformat(),
             "familiar_at": fam_now}
    with session_scope() as s:
        set_state(s, _key(user, language), cache)
    return cache


def maybe_refresh(user: int, language: str, llm=None):
    """Kick a background repaint when the cached portrait is stale.
    Never blocks the caller; single-flight per (user, language)."""
    from app.core import estimator
    with session_scope() as s:
        cache = get_cached(s, user, language)
        fam_now = estimator.familiar_plus_count(s, user, language)
    if not _stale(cache, fam_now):
        return
    key = _key(user, language)
    with _inflight_lock:
        if key in _inflight:
            return
        _inflight.add(key)

    def worker():
        try:
            refresh(user, language, llm=llm)
        except Exception:
            pass   # the old portrait keeps hanging until the next visit
        finally:
            with _inflight_lock:
                _inflight.discard(key)

    threading.Thread(target=worker, daemon=True).start()
