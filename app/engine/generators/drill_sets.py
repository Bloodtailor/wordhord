"""Second-generation drill sets — cloze, stranger, reorder, advice.

Ten fresh items per set, written against the student's own hoard with the
interests-&-facts and learning-profile documents as context. Every sentence
passes through the envelope law (local-first annotation).

**Drafting only.** `services/authoring.py` gathers the context, shelves the
items as `drill2_*` pool rows, and keeps the buffers topped up so a set is
always PRELOADED when the student walks in.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from app.engine import envelope as eng_envelope
from app.engine import localtok, prompts
from app.engine.context import DrillContext
from app.platform import providers


@dataclass
class DraftedItem:
    """One drill item: the sentence as a validated envelope, the drill
    metadata the room renders, and which surface the item is *about* (its
    lexeme id can only be read after identity resolution, which happens at
    store time — so the storer fills it in)."""
    envelope: dict
    meta: dict
    target_surface: str | None = None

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

def _default_llm(messages: list[dict]) -> str:
    return providers.deepseek_chat(messages, json_mode=True, temperature=0.8,
                                   max_tokens=7000)["text"]


def _llm_items(lang: str, ctx: DrillContext, task: str, llm,
               **extra) -> list[dict]:
    prompt = prompts.load(lang, task, **ctx.prompt_vars(), **extra)
    try:
        raw = (llm or _default_llm)([{"role": "user", "content": prompt}])
        items = eng_envelope.parse_llm_json(raw).get("items", [])
        return [it for it in items if isinstance(it, dict)]
    except Exception:
        return []


def _annotate(texts: list[str], lang: str) -> list[dict | None]:
    from app.engine import twopass
    return twopass.annotate_batch(texts, lang)


def _tiles(text: str, lang: str) -> list[dict]:
    """Clickable tiles: localtok tokens ({t, punct}); whitespace-split
    fallback for languages without a tokenizer."""
    from app.engine.tokens import is_punct_token
    toks = localtok.tokenize(text, lang)
    if toks:
        return [{"t": t["surface"], "punct": is_punct_token(t)}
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

def draft_cloze_set(lang: str, ctx: DrillContext, llm=None) -> list[DraftedItem]:
    items = _llm_items(lang, ctx, "generate_cloze_set", llm)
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
    return [DraftedItem(env, meta, meta["target"])
            for env, meta in zip(_annotate(texts, lang), metas)
            if env is not None]


def draft_stranger_set(lang: str, ctx: DrillContext,
                      llm=None) -> list[DraftedItem]:
    deck = ERROR_TYPES[:]
    random.shuffle(deck)
    assigned = [deck[i % len(deck)] for i in range(10)]
    error_menu = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(assigned))
    items = _llm_items(lang, ctx, "generate_stranger_set", llm,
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
    return [DraftedItem(env, meta, meta["corrected"])
            for env, meta in zip(_annotate(texts, lang), metas)
            if env is not None]


def draft_reorder_set(lang: str, ctx: DrillContext,
                      llm=None) -> list[DraftedItem]:
    items = _llm_items(lang, ctx, "generate_reorder_set", llm)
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
    out = []
    for env, meta in zip(_annotate(texts, lang), metas):
        if env is not None:
            meta["target_lexeme_id"] = None   # reorder is about word ORDER
            out.append(DraftedItem(env, meta))
    return out


def draft_advice_set(lang: str, ctx: DrillContext,
                     llm=None) -> list[DraftedItem]:
    items = _llm_items(lang, ctx, "generate_advice_set", llm)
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
    return [DraftedItem(env, meta)
            for env, meta in zip(_annotate(texts, lang), metas)
            if env is not None]


DRAFT = {"cloze": draft_cloze_set, "stranger": draft_stranger_set,
         "reorder": draft_reorder_set, "advice": draft_advice_set}
