"""Extensive listening generator — a two-voice "episode" for gist listening,
longer than Eavesdropper's ladder-drop and with no decode ladder: audio
renders per-turn with two distinct voices, comprehension is checked fresh
on every listen (never cached)."""
from __future__ import annotations

import json

from app.core.db import session_scope
from app.engine import envelope as eng_envelope
from app.engine import prompts


def generate(lang: str = "ja", user: int = 1) -> int | None:
    from sqlalchemy import select

    from app.core.models import Interest
    from app.services import content_pool, providers
    with session_scope() as s:
        topics = [i.topic for i in s.execute(select(Interest).where(
            Interest.user == user)).scalars()][:5]
    topic_str = "、".join(topics) or "日常のできごと、食べ物、旅行"
    raw = providers.deepseek_chat(
        [{"role": "user", "content": prompts.load(
            lang, "generate_extensive_listening", TOPICS=topic_str)}],
        json_mode=True, temperature=1.0, max_tokens=4500)["text"]
    try:
        script = eng_envelope.parse_llm_json(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    turns = script.get("turns", [])
    if len(turns) < 16:
        return None
    # no-raw-text law: the transcript passes the envelope
    from app.engine import twopass
    text = "\n".join(f"{t['speaker']}: {t['text']}" for t in turns)
    envs = twopass.annotate_batch(
        [" ".join(t["text"] for t in turns)[:2400]], lang)
    env = envs[0] if envs and envs[0] else {"text": text, "tokens": []}
    topic = script.get("topic", "")
    env.setdefault("meta", {})["extensive_listening"] = {
        "title": script.get("title", ""),
        "description": script.get("description", ""),
        "topic": topic,
        "turns": turns,
    }
    with session_scope() as s:
        row = content_pool.store(s, env, "extensive_listening", lang,
                                 topics=[topic] if topic else [],
                                 verified=True)
        return row.id
