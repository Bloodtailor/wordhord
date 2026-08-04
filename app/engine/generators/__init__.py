"""Per-content-kind generators (build bible §engine/generators).

Each one takes a `LearnerContext` and returns a validated envelope. It does
not decide which words are due, what the learner likes, or where the result
is shelved — `services/authoring.py` gathers the first two and does the
third. All output is envelope-validated before it leaves here.
"""
from __future__ import annotations

import json

from app.engine import envelope as eng_envelope
from app.engine import prompts
from app.engine.context import LearnerContext
from app.platform import providers


def draft_drill_items(lang: str, ctx: LearnerContext,
                      n: int = 10) -> list[dict]:
    """n drill sentences as validated envelopes. Targets are words nearing
    their mastery gate plus a couple of easy ones — the Stranger's honest
    calibration sampling, which is why both lists are in the context."""
    targets = list(ctx.due_words) + list(ctx.easy_words)
    if not targets:
        return []
    raw = providers.deepseek_chat(
        [{"role": "user", "content": prompts.load(
            lang, "generate_drills", KNOWN_SAMPLE=ctx.known_sample,
            TARGETS="・".join(targets[:n]), N=min(n, len(targets)))}],
        json_mode=True, temperature=0.7, max_tokens=6000)["text"]
    try:
        items = eng_envelope.parse_llm_json(raw).get("items", [])
    except (json.JSONDecodeError, ValueError):
        return []
    if not items:
        return []
    from app.engine import twopass
    envs = twopass.annotate_batch([it["sentence"] for it in items], lang)
    out = []
    for it, env in zip(items, envs):
        if env is None:
            continue
        env.setdefault("meta", {})["drill"] = {
            "target": it.get("target", ""),
            "target_lemma": it.get("target_lemma", ""),
            "words": it.get("words", []),
            "stranger_sentence": it.get("stranger_sentence", ""),
            "stranger_word": it.get("stranger_word", ""),
            "gloss_en": it.get("gloss_en", ""),
        }
        out.append(env)
    return out


# The Reader's chapter generator moved to `modules/reader/chapters.py` in
# Step 10 — it was the last single-consumer generator here, kept only
# because the scheduler called it by name; the module declares its own
# buffer now (`modules/reader/buffers.py`).
