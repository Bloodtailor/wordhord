"""Authoring — gather the context, run a generator, shelve the result.

This is the seam the engine was missing. A generator used to fetch its own
learner context and store its own output, which meant `app/engine/` reached
up into `app/services/` and a room had to call into the engine to make
anything. Now:

    room  →  authoring  →  engine generator  →  envelope
                       ←  store it           ←

Rooms call the functions here and never import a generator. That is also
what lets a room be lifted into a module folder later: it depends on a
service, not on the content machinery.

Each function returns what its caller actually wants — a content id, or a
count — and `None`/`0` when the model came back unusable. Nothing here
holds a session across a provider call (rail invariant 6): the context is
read in one session, the generation runs bare, the result is written in a
new one.
"""
from __future__ import annotations

import threading

from app.core import estimator
from app.core.db import session_scope
from app.engine.context import DrillContext, LearnerContext
from app.services import (content_pool, frontier, languages, lexicon,
                          memories, profiles, words)


def learner_context(lang: str, user: int = 1, *, want_facts: bool = False,
                    due_n: int = 0, easy_n: int = 0) -> LearnerContext:
    """Everything the generators are allowed to know, read in one session.

    `want_facts` is opt-in because the student-facts document is personal:
    an original story may be flavoured by it, a retelling follows the work,
    and the strangers in an eavesdrop must never see it at all.

    `due_n` / `easy_n` are opt-in too, because the frontier is the most
    expensive read here and most generators do not need it.
    """
    with session_scope() as s:
        known = frontier.frontier(s, 60, "known-only", lang, user)
        known_names = [w.lemma for w in known]
        if len(known_names) < 15:      # young learners: pad from the pool
            from app.services import wing_pool
            pool = wing_pool.game_words(s, lang, 60, user, require_emoji=False)
            seen = set(known_names)
            known_names += [p["lemma"] for p in pool
                            if p["lemma"] not in seen][:60]
        due = frontier.frontier(s, due_n, "due", lang, user) if due_n else []
        easy = (frontier.frontier(s, easy_n, "known-only", lang, user)
                if easy_n else [])
        prof = profiles.active(s, user, lang)
        return LearnerContext(
            known_sample="・".join(known_names) or "ごく基本的な単語のみ",
            familiar_plus=estimator.familiar_plus_count(s, user, lang),
            mastered=estimator.mastered_count(s, user, lang),
            cefr_seed=(prof.cefr_seed if prof else "") or "unassessed",
            profile_text=memories.get_profile(s, user, lang)["text"][:600],
            facts_text=(memories.get_facts(s, user, lang)["text"][:600]
                        if want_facts else ""),
            due_words=tuple(w.lemma for w in due),
            due_ids=tuple(w.id for w in due),
            easy_words=tuple(w.lemma for w in easy),
            topics=tuple(memories.interest_topics(s, user, lang)),
            known_ids=frozenset(estimator.item_ids_with_status(
                s, user, lang, ("learning", "familiar", "mastered"))),
            native_name=languages.native_name(s, user),
            native_language=profiles.native_language(s, user),
        )


def annotate_and_store(texts: list[str], lang: str,
                       kind: str) -> list[dict | None]:
    """Annotate a batch and shelve every envelope that validated.

    The no-raw-text law means generated text reaches a screen only through
    an envelope; this is the path for text a room made and wants to keep
    (game rounds, placement items, island sentences). `None` in the result
    marks a text that could not be annotated — flagged, never guessed.
    """
    from app.engine import twopass
    envs = twopass.annotate_batch(texts, lang)
    good = [e for e in envs if e is not None]
    if good:
        with session_scope() as s:
            for env in good:
                content_pool.store(s, env, kind, lang)
    return envs


def annotated_ui_text(lang: str, text: str) -> dict | None:
    """Any target-language string a surface wants to render, annotated once
    ever. The `ui_text` pool row IS the cache — a flashcard back, a pencil
    rewrite and a definition all pass through here, and each unique string
    costs one annotation for the life of the database."""
    with session_scope() as s:
        row = content_pool.by_text(s, lang, text, kind="ui_text")
        if row is not None:
            return dict(row.envelope)
    return (annotate_and_store([text], lang, "ui_text") or [None])[0]


def reader_chapter(lang: str, user: int = 1, *, retelling_of: str = "",
                   work_title: str = "", topic: str = "",
                   intensive: bool = False, chapter: int = 1,
                   story_id: str = "", story_title: str = "",
                   prior_chapters: list[dict] | None = None) -> int | None:
    """One reader chapter, shelved. Returns its content id."""
    from app.engine import generators
    ctx = learner_context(lang, user, want_facts=not retelling_of)
    drafted = generators.draft_reader_chapter(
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


def drill_items(lang: str, user: int = 1, n: int = 10) -> int:
    """A batch of drill sentences for the pool. Returns how many landed."""
    from app.engine import generators
    ctx = learner_context(lang, user, due_n=max(3, n - 2), easy_n=2)
    envs = generators.draft_drill_items(lang, ctx, n=n)
    if not envs:
        return 0
    with session_scope() as s:
        for env in envs:
            content_pool.store(s, env, "drill_item", lang, verified=True)
    return len(envs)


# ------------------------------------------------------------ drill sets

_STATUS_BANDS = ("mastered", "familiar", "learning", "encountered")
_inflight: set[str] = set()
_inflight_lock = threading.Lock()


def _hoard_block(s, user: int, language: str) -> str:
    """Every word the student has met, by status band, plus the Black Book.
    The drill prompts write WITHIN this — it is what keeps a set made of
    the learner's own hoard rather than invented vocabulary."""
    def lemmas(ids) -> str:
        out = [lx.lemma for lx in lexicon.by_ids(s, ids)
               if not lx.is_function_word and not lx.non_study]
        return "・".join(out) or "(none yet)"

    bands = {b: lemmas(list(estimator.item_ids_with_status(
        s, user, language, (b,)))[:300]) for b in _STATUS_BANDS}
    booked = lemmas(words.black_book_ids(s, user, language,
                                         include_struck=False))
    return (f"- MASTERED (use freely): {bands['mastered']}\n"
            f"- FAMILIAR (good to reinforce): {bands['familiar']}\n"
            f"- LEARNING (actively acquiring — weave these in): "
            f"{bands['learning']}\n"
            f"- ENCOUNTERED (met in passing only): {bands['encountered']}\n"
            f"- BLACK BOOK (their hardest words — the most valuable to "
            f"test): {booked}")


def drill_context(lang: str, user: int = 1) -> DrillContext:
    """What a drill set is written against, read in one session."""
    with session_scope() as s:
        targets = frontier.frontier(s, 12, "reinforce70/new30", lang, user)
        return DrillContext(
            facts=memories.get_facts(s, user, lang)["text"][:800]
                  or "(unknown yet)",
            profile=memories.get_profile(s, user, lang)["text"][:1200]
                    or "(unknown yet)",
            target_words=tuple(w.lemma for w in targets),
            known_sample=learner_context(lang, user).known_sample,
            hoard=_hoard_block(s, user, lang),
            native_name=languages.native_name(s, user),
        )


def _store_drill(lang: str, kind: str, item) -> None:
    """Shelve one drill item. Identity resolution happens INSIDE store, so
    the target's lexeme id is only readable afterwards — and re-stamping
    the envelope needs `flag_modified`, because an in-place JSON mutation
    dodges SQLAlchemy's diff check."""
    from sqlalchemy.orm.attributes import flag_modified
    from app.engine import envelope as eng_envelope
    env = item.envelope
    env.setdefault("meta", {})["drill2"] = item.meta
    with session_scope() as s:
        row = content_pool.store(s, env, kind, lang, verified=True)
        if item.target_surface is not None:
            item.meta["target_lexeme_id"] = eng_envelope.lexeme_id_for(
                env, item.target_surface)
            row.envelope = env
            flag_modified(row, "envelope")


def drill_set(kind: str, lang: str, user: int = 1, llm=None) -> int:
    """Draft one set of ten and shelve it. Returns how many landed."""
    from app.engine.generators import drill_sets
    if kind not in drill_sets.DRAFT:
        return 0
    ctx = drill_context(lang, user)
    items = drill_sets.DRAFT[kind](lang, ctx, llm=llm)
    for item in items:
        _store_drill(lang, f"drill2_{kind}", item)
    return len(items)


def ensure_drill_buffer(kind: str, lang: str, user: int = 1,
                        min_items: int = 10, llm=None) -> int:
    """Top the unconsumed pool up to a full set. Single-flight per
    kind+lang so a page load and a set-fetch never stack generations."""
    from app.engine.generators import drill_sets
    from app.platform import spend
    if kind not in drill_sets.DRAFT:
        return 0
    with session_scope() as s:
        if content_pool.buffer_count(s, f"drill2_{kind}", lang) >= min_items:
            return 0
    if llm is None and spend.guard(0.01) != spend.ALLOWED:
        return 0
    key = f"{kind}:{lang}"
    with _inflight_lock:
        if key in _inflight:
            return 0
        _inflight.add(key)
    try:
        return drill_set(kind, lang, user, llm=llm)
    finally:
        with _inflight_lock:
            _inflight.discard(key)


def kick_drill_refill_async(kind: str, lang: str, user: int = 1):
    def worker():
        try:
            ensure_drill_buffer(kind, lang, user)
        except Exception:
            pass
    threading.Thread(target=worker, daemon=True).start()


def eavesdrop(lang: str, n: int = 1, user: int = 1) -> int:
    """Overheard conversations for the Eavesdropper. Returns how many
    landed. The context carries interest topics and no facts — strangers
    may borrow a topic and must never know anything personal."""
    from app.engine.generators import eavesdrop as gen
    ctx = learner_context(lang, user)
    made = 0
    for _ in range(n):
        env = gen.draft(lang, ctx)
        if env is None:
            continue
        with session_scope() as s:
            content_pool.store(s, env, "eavesdrop", lang, verified=True)
        made += 1
    return made


def pimsleur_episode(lang: str, user: int = 1) -> int | None:
    """One audio lesson, shelved. Returns its content id.

    Raises `EpisodeUnusable` when the script came back too short to use —
    the job's poll state shows the reason rather than a bare "failed"
    after a full-price generation.
    """
    from app.engine.generators import episode as gen
    ctx = learner_context(lang, user, due_n=15)   # session closed before
    env = gen.draft(lang, ctx)                    # the model is called
    with session_scope() as s:
        return content_pool.store(s, env, "episode", lang, verified=True,
                                  provenance={"generator": "pimsleur"}).id


def listening_episode(lang: str, user: int = 1) -> int | None:
    """One extensive-listening episode, shelved. Returns its content id."""
    from app.engine.generators import extensive_listening as gen
    ctx = learner_context(lang, user)
    env = gen.draft(lang, ctx)
    if env is None:
        return None
    topic = (env.get("meta", {}).get("extensive_listening") or {}).get("topic")
    with session_scope() as s:
        return content_pool.store(s, env, "extensive_listening", lang,
                                  topics=[topic] if topic else [],
                                  verified=True).id
