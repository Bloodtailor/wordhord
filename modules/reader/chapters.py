"""Chapter generation — the Reader's own, since Step 10.

It lived split across core (`engine/generators.draft_reader_chapter` +
`authoring.reader_chapter`) only because the scheduler needed to call it;
now the module declares its buffer in `buffers.py` and the whole pipeline
lives with its only consumer. The shape is unchanged: draft against a
`LearnerContext` (the engine's contract), then shelve through
`content_pool` — gather and shelve are still services' verbs, reached
through them.
"""
from __future__ import annotations

import uuid

from app.core.db import session_scope
from app.engine import annotate, envelope as eng_envelope, identity, prompts
from app.engine.context import LearnerContext
from app.platform import providers
from app.services import authoring, content_pool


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


def draft_chapter(lang: str, ctx: LearnerContext, *,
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


def reader_chapter(lang: str, user: int = 1, *, retelling_of: str = "",
                   work_title: str = "", topic: str = "",
                   intensive: bool = False, chapter: int = 1,
                   story_id: str = "", story_title: str = "",
                   prior_chapters: list[dict] | None = None) -> int | None:
    """One reader chapter, shelved. Returns its content id."""
    ctx = authoring.learner_context(lang, user, want_facts=not retelling_of)
    drafted = draft_chapter(
        lang, ctx, retelling_of=retelling_of, work_title=work_title,
        topic=topic, intensive=intensive, chapter=chapter,
        story_id=story_id, story_title=story_title,
        prior_chapters=prior_chapters)
    if drafted is None:
        return None
    env, story_id = drafted
    with session_scope() as s:
        return content_pool.store(s, env, "reader", lang,
                                  topics=[topic] if topic else [],
                                  retelling_of=retelling_of,
                                  story_id=story_id, verified=True).id
