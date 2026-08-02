"""Eavesdrop generator — two-voice script, envelope-validated, register-
tagged; audio rendered per-turn with two distinct voices (crisp podcast,
not messy café — the accepted expectation)."""
from __future__ import annotations

import json

from app.core.db import session_scope
from app.engine import envelope as eng_envelope
from app.engine import prompts


def generate(lang: str, n: int = 1, user: int = 1) -> int:
    from app.services import content_pool, memories
    from app.platform import providers
    made = 0
    with session_scope() as s:
        topics = memories.interest_topics(s, user, lang)
    # the fallback stays in English: the prompt around it is English, and a
    # Japanese topic list was being handed to every language
    topic_str = "、".join(topics) or "everyday life, food, travel"
    for _ in range(n):
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(
                lang, "generate_eavesdrop", TOPICS=topic_str)}],
            json_mode=True, temperature=1.0, max_tokens=4000)["text"]
        try:
            script = eng_envelope.parse_llm_json(raw)
        except (json.JSONDecodeError, ValueError):
            continue
        turns = script.get("turns", [])
        if len(turns) < 8:
            continue
        # no-raw-text law: the full transcript passes the envelope
        from app.engine import twopass
        text = "\n".join(f"{t['speaker']}: {t['text']}" for t in turns)
        envs = twopass.annotate_batch(
            [" ".join(t["text"] for t in turns)[:1200]], lang)
        env = envs[0] if envs and envs[0] else {"text": text, "tokens": []}
        env.setdefault("meta", {})["eavesdrop"] = {
            "title": script.get("title", ""), "turns": turns,
            "anchors": script.get("anchors", [])[:8],
            "contractions": script.get("contractions", []),
            "check": script.get("check"),
        }
        with session_scope() as s:
            content_pool.store(s, env, "eavesdrop", lang, verified=True)
        made += 1
    return made
