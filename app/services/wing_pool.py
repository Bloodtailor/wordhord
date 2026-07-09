"""The wing's beginner word pool + game word selection.

Fresh students have empty compendiums; the wing pool seeds the games with
the universal beginner blocks (generated once per language, registered as
real lexemes so all evidence lands on real identity). Emoji ride in an
app_state map (V-9 measured 1.0 fitness).
"""
from __future__ import annotations

import random

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core import estimator
from app.core.db import get_state, session_scope, set_state
from app.core.models import KnowledgeState, Lexeme
from app.engine import envelope as eng_envelope
from app.engine import identity, prompts


def ensure_pool(language: str) -> dict:
    """Generate-once: beginner lexemes + emoji map. Returns the emoji map."""
    key = f"wing_pool:{language}"
    with session_scope() as s:
        cached = get_state(s, key)
    if cached:
        return cached
    from app.services import providers
    words = None
    for _ in range(3):
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(language, "generate_wing_pool")}],
            json_mode=True, temperature=0.5, max_tokens=8000)["text"]
        try:
            words = eng_envelope.parse_llm_json(raw).get("words")
        except Exception:
            continue
        if words and len(words) >= 40:
            break
    if not words:
        raise RuntimeError("wing pool generation failed")
    pool = {"emoji": {}, "kana": {}, "ids": []}
    with session_scope() as s:
        for w in words:
            tok = {"surface": w["lemma"], "reading": w.get("reading", ""),
                   "lemma": w["lemma"], "lemma_reading": w.get("reading", ""),
                   "pos": w.get("pos", "noun"), "gloss_en": w.get("gloss_en", ""),
                   "band": 1}
            lex_id = identity.resolve_token(
                s, language, tok,
                arbiter=lambda k, p: {"verdict": "split", "note": "pool seed"})
            if lex_id is None:
                continue
            pool["ids"].append(lex_id)
            if w.get("emoji"):
                pool["emoji"][str(lex_id)] = w["emoji"]
            if w.get("kana"):
                pool["kana"][str(lex_id)] = w["kana"]
        set_state(s, key, pool)
    return pool


def game_words(s: OrmSession, language: str, n: int, user: int = 1,
               require_emoji: bool = True, known_only: bool = False) -> list[dict]:
    """The Foundation's word feed: ~70% reinforcement + ~30% new-from-pool.
    Every word: {lexeme_id, lemma, kana, reading, gloss, emoji, status}."""
    pool = ensure_pool(language)
    emoji_map, kana_map = pool["emoji"], pool["kana"]

    met_rows = s.execute(select(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.language == language,
        KnowledgeState.item_type == "lexeme",
        KnowledgeState.channel == estimator.OVERALL,
        KnowledgeState.status != "unseen")).scalars().all()
    met_ids = {r.item_id: r.status for r in met_rows}

    def bundle(lex: Lexeme) -> dict | None:
        em = emoji_map.get(str(lex.id))
        if require_emoji and not em:
            return None
        from app.core.models import Sense
        sense = s.execute(select(Sense).where(Sense.lexeme == lex.id)
                          .order_by(Sense.id)).scalars().first()
        return {"lexeme_id": lex.id, "lemma": lex.lemma,
                "kana": kana_map.get(str(lex.id), lex.lemma_reading or lex.lemma),
                "reading": lex.lemma_reading, "emoji": em,
                "gloss": sense.gloss_native if sense else "",
                "status": met_ids.get(lex.id, "unseen")}

    pool_lexemes = s.execute(select(Lexeme).where(
        Lexeme.id.in_(pool["ids"]))).scalars().all()
    met = [lx for lx in pool_lexemes if lx.id in met_ids]
    fresh = [lx for lx in pool_lexemes if lx.id not in met_ids]
    random.shuffle(met)
    random.shuffle(fresh)
    if known_only:
        picks = met
    else:
        n_new = max(1, round(n * 0.3))
        picks = met[: n - n_new] + fresh[:n_new]
        if len(picks) < n:
            picks += fresh[n_new:n_new + (n - len(picks))]
    out = []
    for lx in picks:
        b = bundle(lx)
        if b:
            out.append(b)
        if len(out) >= n:
            break
    return out
