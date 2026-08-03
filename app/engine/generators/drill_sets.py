"""Second-generation drill sets — cloze, stranger, reorder, advice.

Ten fresh items per set, generated from the student's own hoard (frontier
prioritization: the learn list leads) with the interests-&-facts and
learning-profile documents as context. Every sentence passes through the
envelope law (local-first annotation), lands in the content pool as its
own row (kind=drill2_*), and is marked consumed when served — buffers
refill in the background so a set is always PRELOADED when the student
walks in.
"""
from __future__ import annotations

import random
import threading

from app.core.db import session_scope
from app.engine import envelope as eng_envelope
from app.engine import localtok, prompts

# error variety for Spot the Stranger — items get these round-robin from a
# shuffled deck so one set never leans on a single error type
ERROR_TYPES = [
    "wrong particle",
    "wrong verb tense",
    "wrong vocabulary word (plausible but wrong meaning in context)",
    "wrong conjugation form",
    "wrong adjective inflection",
    "politeness/register mismatch (one word too casual or too formal)",
    "wrong counter word or number expression",
    "wrong loanword / near-miss word choice",
]

_inflight: set[str] = set()
_inflight_lock = threading.Lock()


def _default_llm(messages: list[dict]) -> str:
    from app.platform import providers
    return providers.deepseek_chat(messages, json_mode=True, temperature=0.8,
                                   max_tokens=7000)["text"]


def _hoard_block(s, user: int, lang: str) -> str:
    """The full hoard by status + the Black Book, for the generation
    prompts — the model writes WITHIN what the student has met."""
    from sqlalchemy import select
    from app.core import estimator
    from app.core.models import BlackBook, KnowledgeState, Lexeme

    def lemmas(ids):
        out = []
        for i in ids:
            lx = s.get(Lexeme, i)
            if lx is not None and not lx.is_function_word and not lx.non_study:
                out.append(lx.lemma)
        return "・".join(out) or "(none yet)"

    by_status = {}
    for status in ("mastered", "familiar", "learning", "encountered"):
        by_status[status] = lemmas(s.execute(
            select(KnowledgeState.item_id).where(
                KnowledgeState.user == user, KnowledgeState.language == lang,
                KnowledgeState.item_type == "lexeme",
                KnowledgeState.channel == estimator.OVERALL,
                KnowledgeState.status == status).limit(300)).scalars().all())
    booked = lemmas(s.execute(select(BlackBook.lexeme).where(
        BlackBook.user == user, BlackBook.language == lang,
        BlackBook.struck_ts.is_(None))).scalars().all())
    return (f"- MASTERED (use freely): {by_status['mastered']}\n"
            f"- FAMILIAR (good to reinforce): {by_status['familiar']}\n"
            f"- LEARNING (actively acquiring — weave these in): "
            f"{by_status['learning']}\n"
            f"- ENCOUNTERED (met in passing only): {by_status['encountered']}\n"
            f"- BLACK BOOK (their hardest words — the most valuable to "
            f"test): {booked}")


def _context_vars(lang: str, user: int) -> dict:
    # TODO(5c-2b): this file still gathers its own context. It takes a
    # LearnerContext argument when the drill generators are inverted.
    from app.services import authoring, frontier, languages, memories
    with session_scope() as s:
        facts = memories.get_facts(s, user, lang)["text"][:800]
        profile = memories.get_profile(s, user, lang)["text"][:1200]
        targets = [w.lemma for w in frontier.frontier(
            s, 12, "reinforce70/new30", lang, user)]
        hoard = _hoard_block(s, user, lang)
        native = languages.native_name(s, user)
    return {
        "FACTS": facts or "(unknown yet)",
        "PROFILE": profile or "(unknown yet)",
        "TARGET_WORDS": "・".join(targets) or "(no priorities yet — use "
                                             "ultra-common words)",
        "KNOWN_SAMPLE": authoring.learner_context(lang, user).known_sample,
        "HOARD": hoard,
        "NATIVE_NAME": native,
    }


def _llm_items(lang: str, user: int, task: str, llm, **extra) -> list[dict]:
    prompt = prompts.load(lang, task, **_context_vars(lang, user), **extra)
    try:
        raw = (llm or _default_llm)([{"role": "user", "content": prompt}])
        items = eng_envelope.parse_llm_json(raw).get("items", [])
        return [it for it in items if isinstance(it, dict)]
    except Exception:
        return []


def _annotate(texts: list[str], lang: str) -> list[dict | None]:
    from app.engine import twopass
    return twopass.annotate_batch(texts, lang)


def _store(lang: str, kind: str, env: dict, meta: dict,
           lexeme_surface: str | None = None) -> bool:
    """Shelve one item. Lexeme resolution happens INSIDE store, so the
    target lexeme id is read after it (and re-stamped with flag_modified —
    in-place JSON mutations dodge SQLAlchemy's diff check)."""
    from sqlalchemy.orm.attributes import flag_modified
    from app.services import content_pool
    env.setdefault("meta", {})["drill2"] = meta
    with session_scope() as s:
        row = content_pool.store(s, env, kind, lang, verified=True)
        if lexeme_surface is not None:
            meta["target_lexeme_id"] = _lexeme_for(env, lexeme_surface)
            row.envelope = env
            flag_modified(row, "envelope")
    return True


def _lexeme_for(env: dict, surface: str) -> int | None:
    for tok in env.get("tokens", []):
        if tok.get("surface") == surface and tok.get("lexeme_id"):
            return tok["lexeme_id"]
    for tok in env.get("tokens", []):
        if tok.get("lexeme_id") and surface and tok.get("surface") and \
                tok["surface"] in surface:
            return tok["lexeme_id"]
    return None


def _tiles(text: str, lang: str) -> list[dict]:
    """Clickable tiles: localtok tokens ({t, punct}); whitespace-split
    fallback for languages without a tokenizer."""
    from app.engine import rulebook
    toks = localtok.tokenize(text, lang)
    if toks:
        return [{"t": t["surface"], "punct": rulebook.is_punct_token(t)}
                for t in toks if t.get("surface")]
    return [{"t": w, "punct": False} for w in text.split()]


def _find_span(tiles: list[dict], surface: str) -> tuple[int, int] | None:
    """Minimal consecutive tile run matching (or containing) `surface`."""
    n = len(tiles)
    for width in range(1, min(n, 6) + 1):        # exact match, smallest first
        for i in range(n - width + 1):
            joined = "".join(t["t"] for t in tiles[i:i + width])
            if joined == surface:
                return i, i + width - 1
    for width in range(1, min(n, 6) + 1):        # then smallest containing
        for i in range(n - width + 1):
            joined = "".join(t["t"] for t in tiles[i:i + width])
            if surface in joined:
                return i, i + width - 1
    return None


# ------------------------------------------------------------ generators

def gen_cloze_set(lang: str, user: int = 1, llm=None) -> int:
    items = _llm_items(lang, user, "generate_cloze_set", llm)
    texts, metas = [], []
    for it in items[:10]:
        sentence = (it.get("sentence") or "").strip()
        target = (it.get("target") or "").strip()
        distractors = [str(d).strip() for d in (it.get("distractors") or [])
                       if str(d).strip() and str(d).strip() != target][:3]
        if not sentence or not target or target not in sentence \
                or len(distractors) < 2:
            continue
        choices = distractors + [target]
        random.shuffle(choices)
        texts.append(sentence)
        metas.append({"target": target, "choices": choices,
                      "blanked": sentence.replace(target, "＿＿", 1),
                      "why": (it.get("why") or "")[:160]})
    stored = 0
    for env, meta in zip(_annotate(texts, lang), metas):
        if env is None:
            continue
        stored += _store(lang, "drill2_cloze", env, meta,
                         lexeme_surface=meta["target"])
    return stored


def gen_stranger_set(lang: str, user: int = 1, llm=None) -> int:
    deck = ERROR_TYPES[:]
    random.shuffle(deck)
    assigned = [deck[i % len(deck)] for i in range(10)]
    error_menu = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(assigned))
    items = _llm_items(lang, user, "generate_stranger_set", llm,
                       ERROR_TYPES=error_menu)
    texts, metas = [], []
    for it in items[:10]:
        correct = (it.get("correct") or "").strip()
        wrong = (it.get("wrong") or "").strip()
        err = (it.get("error_surface") or "").strip()
        if not correct or not wrong or wrong == correct or err not in wrong:
            continue
        tiles = _tiles(wrong, lang)
        span = _find_span(tiles, err)
        if span is None:
            continue
        texts.append(correct)   # the envelope holds the CORRECT sentence
        metas.append({"tiles": tiles, "wrong_from": span[0],
                      "wrong_to": span[1],
                      "error_type": (it.get("error_type") or "")[:60],
                      "why": (it.get("why") or "")[:240],
                      "corrected": (it.get("corrected_surface") or "")[:60],
                      "correct_sentence": correct})
    stored = 0
    for env, meta in zip(_annotate(texts, lang), metas):
        if env is None:
            continue
        stored += _store(lang, "drill2_stranger", env, meta,
                         lexeme_surface=meta["corrected"])
    return stored


def gen_reorder_set(lang: str, user: int = 1, llm=None) -> int:
    items = _llm_items(lang, user, "generate_reorder_set", llm)
    texts, metas = [], []
    for it in items[:10]:
        sentence = (it.get("sentence") or "").strip()
        if not sentence:
            continue
        order = [t["t"] for t in _tiles(sentence, lang) if not t["punct"]]
        extras = [str(x).strip() for x in (it.get("extras") or [])
                  if str(x).strip() and str(x).strip() not in order][:3]
        if len(order) < 3 or not extras:
            continue
        texts.append(sentence)
        metas.append({"order": order, "extras": extras,
                      "gloss": (it.get("gloss_en") or "")[:160]})
    stored = 0
    for env, meta in zip(_annotate(texts, lang), metas):
        if env is None:
            continue
        meta["target_lexeme_id"] = None
        stored += _store(lang, "drill2_reorder", env, meta)
    return stored


def gen_advice_set(lang: str, user: int = 1, llm=None) -> int:
    items = _llm_items(lang, user, "generate_advice_set", llm)
    texts, metas = [], []
    for it in items[:10]:
        setup = (it.get("setup") or "").strip()
        question = (it.get("question") or "").strip()
        options = [o for o in (it.get("options") or [])
                   if isinstance(o, dict) and (o.get("text") or "").strip()]
        genuine = [o for o in options if o.get("genuine")]
        if not setup or not question or not (2 <= len(options) <= 4) \
                or len(genuine) != 1:
            continue
        random.shuffle(options)
        texts.append(setup + question)   # one audio line, one envelope
        metas.append({
            "setup": setup, "question": question,
            "setup_native": (it.get("setup_native") or "")[:240],
            "question_native": (it.get("question_native") or "")[:240],
            "options": [{"text": o["text"].strip(),
                         "native": (o.get("native") or "")[:240]}
                        for o in options],
            "right": options.index(genuine[0])})
    stored = 0
    for env, meta in zip(_annotate(texts, lang), metas):
        if env is None:
            continue
        stored += _store(lang, "drill2_advice", env, meta)
    return stored


GEN = {"cloze": gen_cloze_set, "stranger": gen_stranger_set,
       "reorder": gen_reorder_set, "advice": gen_advice_set}


# --------------------------------------------------------------- buffers

def ensure_buffer(kind: str, lang: str, user: int = 1,
                  min_items: int = 10, llm=None) -> int:
    """Top the unconsumed pool up to a full set. Single-flight per
    kind+lang so page loads and set-fetches never stack generations."""
    from app.services import content_pool
    from app.platform import spend
    if kind not in GEN:
        return 0
    with session_scope() as s:
        have = content_pool.buffer_count(s, f"drill2_{kind}", lang)
    if have >= min_items:
        return 0
    if llm is None and spend.guard(0.01) != spend.ALLOWED:
        return 0
    key = f"{kind}:{lang}"
    with _inflight_lock:
        if key in _inflight:
            return 0
        _inflight.add(key)
    try:
        return GEN[kind](lang, user, llm=llm)
    finally:
        with _inflight_lock:
            _inflight.discard(key)


def kick_refill_async(kind: str, lang: str, user: int = 1):
    def worker():
        try:
            ensure_buffer(kind, lang, user)
        except Exception:
            pass
    threading.Thread(target=worker, daemon=True).start()
