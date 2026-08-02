"""Per-content-kind generators (build bible §engine/generators).
All output is envelope-validated before shelving; the scheduler calls these
in the background — no activity blocks on them except on-demand retellings."""
from __future__ import annotations

import json

from app.core.db import session_scope
from app.engine import envelope as eng_envelope
from app.engine import prompts


def _known_sample(lang: str, user: int = 1, n: int = 60) -> str:
    from app.services import frontier
    with session_scope() as s:
        words = frontier.frontier(s, n, "known-only", lang, user)
        if len(words) < 15:  # young learners: pad with the wing pool
            from app.services import wing_pool
            pool = wing_pool.game_words(s, lang, n, user, require_emoji=False)
            names = {w.lemma for w in words}
            return "・".join(list(names) + [p["lemma"] for p in pool
                                            if p["lemma"] not in names][:n])
    return "・".join(w.lemma for w in words) or "ごく基本的な単語のみ"


def gen_drill_batch(lang: str, user: int = 1, n: int = 10) -> int:
    """Generate n drill items → envelopes → pool (kind=drill_item).
    Targets: words nearing their mastery gate + ~2 easy-band words
    (Stranger's honest-calibration sampling). Returns items stored."""
    from app.services import content_pool, frontier
    from app.platform import providers
    with session_scope() as s:
        due = frontier.frontier(s, max(3, n - 2), "due", lang, user)
        easy = frontier.frontier(s, 2, "known-only", lang, user)
    targets = [w.lemma for w in due] + [w.lemma for w in easy]
    if not targets:
        return 0
    raw = providers.deepseek_chat(
        [{"role": "user", "content": prompts.load(
            lang, "generate_drills", KNOWN_SAMPLE=_known_sample(lang, user),
            TARGETS="・".join(targets[:n]), N=min(n, len(targets)))}],
        json_mode=True, temperature=0.7, max_tokens=6000)["text"]
    try:
        items = eng_envelope.parse_llm_json(raw).get("items", [])
    except (json.JSONDecodeError, ValueError):
        return 0
    if not items:
        return 0
    from app.engine import twopass
    envs = twopass.annotate_batch([it["sentence"] for it in items], lang)
    stored = 0
    with session_scope() as s:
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
            content_pool.store(s, env, "drill_item", lang, verified=True)
            stored += 1
    return stored


def _learner_signals(lang: str, user: int = 1) -> dict:
    """What the chapter-planning step needs: vocabulary BREADTH (counts, so
    the model can size a chapter), the placement estimate, and the living
    learning-profile doc."""
    from sqlalchemy import select as _select
    from app.core import estimator
    from app.core.models import Profile
    from app.services import memories
    with session_scope() as s:
        familiar_plus = estimator.familiar_plus_count(s, user, lang)
        mastered = estimator.mastered_count(s, user, lang)
        prof = s.execute(_select(Profile).where(
            Profile.user == user, Profile.language == lang,
            Profile.archived == False)).scalars().first()  # noqa: E712
        profile_text = memories.get_profile(s, user, lang)["text"][:600]
    return {"familiar_plus": familiar_plus, "mastered": mastered,
            "cefr_seed": (prof.cefr_seed if prof else "") or "unassessed",
            "profile_text": profile_text}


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


def gen_reader_chapter(lang: str, user: int = 1, *, retelling_of: str = "",
                       work_title: str = "", topic: str = "",
                       intensive: bool = False, chapter: int = 1,
                       story_id: str = "", story_title: str = "",
                       prior_chapters: list[dict] | None = None) -> int | None:
    """One chapter → pool (kind=reader). Returns content id or None.
    The model PLANS first (chapter length/scope sized to the learner's
    vocabulary breadth and the story's remaining ground), then writes.
    Chapter 1 mints story_id; continuations pass it back with the prior
    chapters so the whole story chains under one key. story_title is
    threaded explicitly — chapter titles are per-chapter and throwaway."""
    import uuid
    from app.services import content_pool
    from app.platform import providers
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
    # the facts document flavors ORIGINAL stories (retellings follow the work)
    interests = ""
    if not retelling_of:
        from app.services import memories
        with session_scope() as s:
            facts = memories.get_facts(s, user, lang)["text"][:600]
        if facts:
            interests = ("ABOUT THE READER (use for flavor and topical "
                         "hooks, never as a checklist):\n" + facts)
    signals = _learner_signals(lang, user)
    prompt_vars = dict(
        TASK_DESC=task, KNOWN_SAMPLE=_known_sample(lang, user),
        DENSITY_NOTE=density, INTERESTS=interests,
        KNOWN_WORD_COUNT=signals["familiar_plus"],
        MASTERED_WORD_COUNT=signals["mastered"],
        CEFR_SEED=signals["cefr_seed"],
        LEARNER_PROFILE=signals["profile_text"],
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
    with session_scope() as s:
        from app.engine import identity
        identity.resolve_envelope(s, env, lang)
        known_ids = _known_ids(s, user, lang)
        rate = eng_envelope.known_rate(
            env, lambda t: t.get("lexeme_id") in known_ids)
        env.setdefault("meta", {})["difficulty_realized"] = {
            "known_rate": round(rate, 3), "intensive": intensive}
        env["meta"]["reader"] = {"story_id": story_id, "chapter": chapter,
                                 "chapter_title": title,
                                 "story_title": story_title or title,
                                 "has_next": has_next, "plan": plan}
        row = content_pool.store(s, env, "reader", lang,
                                 topics=[topic] if topic else [],
                                 retelling_of=retelling_of,
                                 story_id=story_id, verified=True)
        return row.id


def _known_ids(s, user: int, lang: str) -> set[int]:
    from sqlalchemy import select
    from app.core import estimator
    from app.core.models import KnowledgeState
    return set(s.execute(select(KnowledgeState.item_id).where(
        KnowledgeState.user == user, KnowledgeState.language == lang,
        KnowledgeState.item_type == "lexeme",
        KnowledgeState.channel == estimator.OVERALL,
        KnowledgeState.status.in_(("learning", "familiar", "mastered")),
    )).scalars())
