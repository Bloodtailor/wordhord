"""Extensive listening generator — a two-voice "episode" for gist listening,
longer than Eavesdropper's ladder-drop and with no decode ladder: audio
renders per-turn with two distinct voices, and comprehension is checked
fresh on every listen (never cached).

Generation only: `services/authoring.py` gathers the context and shelves
what comes back.
"""
from __future__ import annotations

import json

from app.engine import envelope as eng_envelope
from app.engine import prompts
from app.engine.context import LearnerContext
from app.platform import providers


def _plain(turns: list[dict]) -> dict:
    """Annotation failed — keep the transcript readable rather than losing
    the generation. A tokenless envelope renders as plain text."""
    lines = [f"{t['speaker']}: {t['text']}" for t in turns]
    return {"text": "\n".join(lines), "tokens": []}


def draft(lang: str, ctx: LearnerContext) -> dict | None:
    """One episode as a validated envelope, or None if the model came back
    with something too short to listen to."""
    raw = providers.deepseek_chat(
        [{"role": "user", "content": prompts.load(
            lang, "generate_extensive_listening", TOPICS=ctx.topic_line())}],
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
    envs = twopass.annotate_batch(
        [" ".join(t["text"] for t in turns)[:2400]], lang)
    env = envs[0] if envs and envs[0] else _plain(turns)
    env.setdefault("meta", {})["extensive_listening"] = {
        "title": script.get("title", ""),
        "description": script.get("description", ""),
        "topic": script.get("topic", ""),
        "turns": turns,
    }
    return env
