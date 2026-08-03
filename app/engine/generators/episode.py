"""Pimsleur-mode episode generator — a ten-minute audio lesson script.

Graduated recall against the words that are due, with the narrator
speaking the learner's own language (the documented audio exception). The
script is a list of segments; `services/lesson_audio.py` stitches them
into one WAV later.

Drafting only, like the rest of `generators/` — the episode used to be
written inside the Pimsleur *room*, which called the model and built the
content row itself.
"""
from __future__ import annotations

import json

from app.engine import envelope as eng_envelope
from app.engine import prompts
from app.engine.context import LearnerContext
from app.platform import providers

MAX_TOKENS = 8000
MIN_SEGMENTS = 20


class EpisodeUnusable(RuntimeError):
    """The model answered but the script can't be used.

    Raised rather than returned as None so the reason reaches the poll
    state — a bare "failed" after a full-price generation call tells the
    learner (and the next session) nothing about what went wrong.
    """


def _script_from(raw: str) -> dict:
    """Parse an episode script and say plainly why it isn't usable.

    Both failures here are the same underlying event: a long script runs
    into the token ceiling and stops mid-JSON. `parse_llm_json` repairs the
    brackets, so it usually surfaces as a short segment list rather than a
    parse error.
    """
    try:
        script = eng_envelope.parse_llm_json(raw)
    except (json.JSONDecodeError, ValueError) as e:
        raise EpisodeUnusable(
            f"the episode script came back unreadable after {len(raw)} "
            f"characters ({e}) — the model most likely ran into the "
            f"{MAX_TOKENS}-token ceiling mid-script") from e
    segments = script.get("segments", [])
    if len(segments) < MIN_SEGMENTS:
        raise EpisodeUnusable(
            f"the episode script stopped short — {len(segments)} segments "
            f"from {len(raw)} characters, and an episode needs at least "
            f"{MIN_SEGMENTS}")
    return script


def draft(lang: str, ctx: LearnerContext) -> dict:
    """One episode as a container envelope.

    The `text` is a join of the unique target-language lines and `tokens`
    is empty on purpose: an episode's real content is its segment list, and
    the lines are annotated separately in one batch so the no-raw-text law
    still holds for every line the learner will hear.
    """
    due_words = "・".join(ctx.due_words) or "基本のあいさつ"
    raw = providers.deepseek_chat(
        [{"role": "user", "content": prompts.load(
            lang, "generate_episode", DUE_WORDS=due_words,
            KNOWN_SAMPLE=ctx.known_sample,
            NATIVE_NAME=ctx.native_name)}],
        json_mode=True, temperature=0.7, max_tokens=MAX_TOKENS)["text"]
    script = _script_from(raw)
    segments = script["segments"]
    lines = [sg["text"] for sg in segments
             if sg.get("type") == "target" and sg.get("text")]
    uniq = list(dict.fromkeys(lines))[:30]
    from app.engine import twopass
    twopass.annotate_batch(uniq, lang)      # no-raw-text law, one batch
    return {"text": " ".join(uniq)[:2000], "tokens": [],
            "meta": {"episode_title": script.get("title", "Episode"),
                     "segments": segments, "language": lang,
                     "narrator_lang": ctx.native_language,
                     "due_lexeme_ids": list(ctx.due_ids)}}
