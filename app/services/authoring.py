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

from app.core import estimator
from app.core.db import session_scope
from app.engine.context import LearnerContext
from app.services import content_pool, frontier, memories, profiles


def learner_context(lang: str, user: int = 1, *, want_facts: bool = False,
                    due_n: int = 0) -> LearnerContext:
    """Everything the generators are allowed to know, read in one session.

    `want_facts` is opt-in because the student-facts document is personal:
    an original story may be flavoured by it, a retelling follows the work,
    and the strangers in an eavesdrop must never see it at all.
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
        due, easy = (), ()
        if due_n:
            due = tuple(w.lemma for w in
                        frontier.frontier(s, max(3, due_n - 2), "due", lang, user))
            easy = tuple(w.lemma for w in
                         frontier.frontier(s, 2, "known-only", lang, user))
        prof = profiles.active(s, user, lang)
        return LearnerContext(
            known_sample="・".join(known_names) or "ごく基本的な単語のみ",
            familiar_plus=estimator.familiar_plus_count(s, user, lang),
            mastered=estimator.mastered_count(s, user, lang),
            cefr_seed=(prof.cefr_seed if prof else "") or "unassessed",
            profile_text=memories.get_profile(s, user, lang)["text"][:600],
            facts_text=(memories.get_facts(s, user, lang)["text"][:600]
                        if want_facts else ""),
            due_words=due, easy_words=easy,
            topics=tuple(memories.interest_topics(s, user, lang)),
            known_ids=frozenset(estimator.item_ids_with_status(
                s, user, lang, ("learning", "familiar", "mastered"))),
        )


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
    ctx = learner_context(lang, user, due_n=n)
    envs = generators.draft_drill_items(lang, ctx, n=n)
    if not envs:
        return 0
    with session_scope() as s:
        for env in envs:
            content_pool.store(s, env, "drill_item", lang, verified=True)
    return len(envs)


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
