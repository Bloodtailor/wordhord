"""Eavesdrop generator — two-voice script, envelope-validated, register-
tagged; audio is rendered per-turn with two distinct voices (crisp podcast,
not messy café — the accepted expectation).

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
    """One overheard conversation as a validated envelope, or None if the
    model came back with something unusable."""
    raw = providers.deepseek_chat(
        [{"role": "user", "content": prompts.load(
            lang, "generate_eavesdrop", TOPICS=ctx.topic_line())}],
        json_mode=True, temperature=1.0, max_tokens=4000)["text"]
    try:
        script = eng_envelope.parse_llm_json(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    turns = script.get("turns", [])
    if len(turns) < 8:
        return None
    # no-raw-text law: the full transcript passes the envelope
    from app.engine import twopass
    envs = twopass.annotate_batch(
        [" ".join(t["text"] for t in turns)[:1200]], lang)
    env = envs[0] if envs and envs[0] else _plain(turns)
    env.setdefault("meta", {})["eavesdrop"] = {
        "title": script.get("title", ""), "turns": turns,
        "anchors": script.get("anchors", [])[:8],
        "contractions": script.get("contractions", []),
        "check": script.get("check"),
    }
    return env
