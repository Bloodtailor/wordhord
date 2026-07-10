"""Placement item store — generated once per language, cached in the pool,
runs offline-fast afterwards. P1 is static from script config; P2–P5 are
LLM-generated (P5 flagged for sponsor review; shippable before review).
"""
from __future__ import annotations

import json
import random

from app.core.db import get_state, session_scope, set_state
from app.engine import envelope as eng_envelope
from app.engine import prompts

# P1 — script × sound, from script config (frequency-ordered kana head).
KANA_P1 = ["あ", "い", "う", "え", "お", "か", "き", "く", "け", "こ",
           "さ", "し", "す", "せ", "そ", "た", "ち", "つ", "て", "と",
           "な", "に", "ぬ", "ね", "の", "は", "ひ", "ふ", "へ", "ほ",
           "ま", "み", "む", "め", "も", "や", "ゆ", "よ", "ら", "り",
           "る", "れ", "ろ", "わ", "を", "ん"]


def p1_items(n: int = 8) -> list[dict]:
    items = []
    pool = KANA_P1[:20]  # early, common kana — a true zero fails these fast
    # each item asks a DIFFERENT kana — a missed sound never comes back
    # inside the same probe (that reads as being punished with it)
    answers = random.sample(pool, min(n, len(pool)))
    for answer in answers:
        choices = random.sample([k for k in pool if k != answer], 5) + [answer]
        random.shuffle(choices)
        items.append({"audio_text": answer, "choices": choices,
                      "answer": choices.index(answer)})
    return items


def ensure_items(language: str) -> dict:
    """Generate-once-and-cache P2–P5 for a language."""
    key = f"placement_items:{language}"
    with session_scope() as s:
        cached = get_state(s, key)
    if cached:
        return cached
    from app.services import providers
    items = None
    for _attempt in range(3):  # regenerate on malformed JSON; temp varies output
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(language, "generate_placement")}],
            json_mode=True, temperature=0.7, max_tokens=8000)["text"]
        try:
            cand = eng_envelope.parse_llm_json(raw)
        except Exception:
            continue
        if cand.get("p2") and cand.get("p3") and cand.get("p4") and cand.get("p5"):
            items = cand
            break
    if items is None:
        raise RuntimeError("placement generation failed after 3 attempts")
    items["p5_review"] = "flagged-for-sponsor-review"  # ledger: shippable before review
    with session_scope() as s:
        set_state(s, key, items)
    _envelope_items(items, language)
    # single-word items (p2/p3) resolve identity directly — the one-token
    # degenerate case (DECISIONS-BUILD); placement writes no learner evidence
    with session_scope() as s:
        from app.engine import identity
        for it in items.get("p2", []) + items.get("p3", []):
            tok = {"surface": it["word"], "reading": it.get("reading", ""),
                   "lemma": it["word"], "lemma_reading": it.get("reading", ""),
                   "pos": "noun", "gloss_en": "", "band": it.get("band", 1)}
            try:
                identity.resolve_token(s, language, tok,
                                       arbiter=lambda k, p: {"verdict": "split"})
            except Exception:
                continue
    return items


def _envelope_items(items: dict, language: str):
    """No-raw-text law: sentences + dialogue turns pass the envelope
    (background — placement never waits on it)."""
    import threading

    texts = [it["sentence"] for it in items.get("p4", [])]
    for dlg in items.get("p5", []):
        for t in dlg.get("turns", []):
            if t.get("text"):
                texts.append(t["text"])
            for opt in t.get("options", []) or []:
                texts.append(opt)

    def worker():
        from app.engine import twopass
        try:
            twopass.annotate_batch([t for t in texts if t][:40], language,
                                   store_kind="placement_item")
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()
