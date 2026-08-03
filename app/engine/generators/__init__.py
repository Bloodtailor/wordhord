"""Per-content-kind generators (build bible §engine/generators).

Each one takes a `LearnerContext` and returns a validated envelope. It does
not decide which words are due, what the learner likes, or where the result
is shelved — `services/authoring.py` gathers the first two and does the
third. All output is envelope-validated before it leaves here.
"""
from __future__ import annotations

import json

from app.core.db import session_scope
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


def _prior_chapters_block(prior_chapters: list[dict] | None) -> str:
    """Prompt context for continuations: newest chapters kept whole, oldest
    dropped first when the budget overflows, restored to reading order."""
    if not prior_chapters:
        return ""
    budget, kept = 6000, []
    for ch in reversed(prior_chapters):
        t = f"[{ch.get('title', '')}]\n{ch.get('text', '')}"
        if budget - len(t) < 0:
            kept.append("…（earlier chapters omitted for length）…")
            break
        kept.append(t)
        budget -= len(t)
    return "\n\n".join(reversed(kept))


def draft_reader_chapter(lang: str, ctx: LearnerContext, *,
                         retelling_of: str = "", work_title: str = "",
                         topic: str = "", intensive: bool = False,
                         chapter: int = 1, story_id: str = "",
                         story_title: str = "",
                         prior_chapters: list[dict] | None = None
                         ) -> tuple[dict, str] | None:
    """One chapter as a validated envelope, plus the story_id it belongs
    to. Returns None if the model came back unusable.

    The model PLANS first (chapter length and scope sized to the learner's
    vocabulary breadth and the story's remaining ground), then writes.
    Chapter 1 mints a story_id; continuations pass it back with the prior
    chapters so the whole story chains under one key. story_title is
    threaded explicitly — chapter titles are per-chapter and throwaway.
    """
    import uuid
    if not story_id:
        story_id = uuid.uuid4().hex[:24]
    if retelling_of:
        task = (f"Chapter {chapter} of a faithful retelling of the famous work "
                f"「{work_title}」 (traditional/public-domain), told in the "
                f"story's own spirit at the learner's level.")
    else:
        task = (f"Chapter {chapter} of an original story"
                + (f" about: {topic}" if topic else " grounded in everyday life")
                + ". Warm, concrete, with real narrative pull.")
    density = ("This is INTENSIVE mode: allow roughly TWO new items per "
               "sentence — the reader chose the harder path." if intensive else "")
    # the facts document flavors ORIGINAL stories (a retelling follows the
    # work, so authoring leaves the facts out of the context for one)
    interests = ""
    if ctx.facts_text:
        interests = ("ABOUT THE READER (use for flavor and topical "
                     "hooks, never as a checklist):\n" + ctx.facts_text)
    prompt_vars = dict(
        TASK_DESC=task, KNOWN_SAMPLE=ctx.known_sample,
        DENSITY_NOTE=density, INTERESTS=interests,
        KNOWN_WORD_COUNT=ctx.familiar_plus,
        MASTERED_WORD_COUNT=ctx.mastered,
        CEFR_SEED=ctx.cefr_seed,
        LEARNER_PROFILE=ctx.profile_text,
        PRIOR_CHAPTERS=_prior_chapters_block(prior_chapters),
        CHAPTER_NUM=chapter)
    from app.engine import annotate
    if annotate.available(lang):
        # Light path: the LLM writes ONLY the story; tokenization is local
        # and annotation is DB-first (one small gap call at most).
        prompt = prompts.load(lang, "generate_reader_text", **prompt_vars)
        try:
            raw = providers.deepseek_chat(
                [{"role": "user", "content": prompt}], json_mode=True,
                temperature=0.9, max_tokens=3000)["text"]
            data = eng_envelope.parse_llm_json(raw)
        except Exception:
            return None
        text = (data.get("text") or "").strip()
        # runaway guards only — the model's own plan sets the target length
        if not (80 <= len(text) <= 2000):
            return None
        env = (annotate.annotate_texts([text], lang) or [None])[0]
        if env is None:
            return None
        title = (data.get("title") or "").strip() or work_title or topic or "無題"
        has_next = bool(data.get("has_next"))
        plan = data.get("plan") or {}
    else:
        prompt = prompts.load(lang, "generate_reader", **prompt_vars)

        def call(feedback):
            m = [{"role": "user", "content": prompt}]
            if feedback:
                m.append({"role": "user", "content": feedback})
            return providers.deepseek_chat(m, json_mode=True, temperature=0.9,
                                           max_tokens=8000)["text"]

        try:
            env, _ = eng_envelope.generate_validated(call, language=lang)
        except eng_envelope.EnvelopeError:
            return None
        if len(env.get("text", "")) > 500:
            # the annotation had to fit the same reply; past the ceiling it
            # is untrustworthy (truncation risk) — treat as a failed run
            return None
        title = env.pop("title", work_title or topic or "無題")
        has_next = bool(env.pop("has_next", False))
        plan = env.pop("plan", {}) or {}
    # identity resolution is the engine's own job (it is what makes an
    # envelope real), and it opens its own session against core
    with session_scope() as s:
        from app.engine import identity
        identity.resolve_envelope(s, env, lang)
    rate = eng_envelope.known_rate(
        env, lambda t: t.get("lexeme_id") in ctx.known_ids)
    env.setdefault("meta", {})["difficulty_realized"] = {
        "known_rate": round(rate, 3), "intensive": intensive}
    env["meta"]["reader"] = {"story_id": story_id, "chapter": chapter,
                             "chapter_title": title,
                             "story_title": story_title or title,
                             "has_next": has_next, "plan": plan}
    return env, story_id
