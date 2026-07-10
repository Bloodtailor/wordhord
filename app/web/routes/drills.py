"""The four drills — cloze, reorder, Spot the Stranger, dictation. Items are
views over verified pool sentences (offline play); they are the mastery
system's production/perception gates. IME-aware: kana-normalized comparison."""
from __future__ import annotations

import random

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import evidence
from app.core.db import session_scope
from app.core.models import Content, Lexeme
from app.engine import rulebook
from app.services import content_pool
from app.web import render

router = APIRouter()

DRILLS = {"cloze", "reorder", "stranger", "dictation"}


@router.get("/drills/{kind}", response_class=HTMLResponse)
def page(kind: str, request: Request):
    if kind not in DRILLS:
        kind = "cloze"
    with session_scope() as s:
        return render.page(request, s, "drills.html", active=kind, drill=kind)


@router.get("/api/drills/batch")
def batch(kind: str = "cloze", n: int = 10, lang: str = "ja", user: int = 1):
    with session_scope() as s:
        rows = content_pool.query(s, "drill_item", lang, limit=n * 3)
    random.shuffle(rows)
    items = []
    for row in rows[:n]:
        d = (row.envelope.get("meta") or {}).get("drill") or {}
        if not d.get("words"):
            continue
        target = d.get("target", "")
        words = d["words"]
        item = {"content_id": row.id, "sentence": row.text,
                "words": words, "gloss": d.get("gloss_en", ""),
                "target": target,
                "target_lexeme_id": _target_lexeme(row, target)}
        if kind == "cloze":
            item["blanked"] = row.text.replace(target, "＿＿", 1)
            others = [w for w in words if w != target and
                      not rulebook.is_punct_token({"surface": w, "pos": ""})]
            item["choices"] = _choices(target, rows, row.id)
        elif kind == "stranger":
            if not d.get("stranger_sentence"):
                continue
            item["sentence"] = d["stranger_sentence"]
            item["stranger"] = d["stranger_word"]
            words_out = _split_stranger(d)
            if d.get("stranger_word") not in words_out:
                continue  # can't reconstruct the swap — an unanswerable
                          # drill is worse than one fewer item
            item["stranger_words"] = words_out
        elif kind == "reorder":
            item["scrambled"] = random.sample(words, len(words))
        items.append(item)
    return {"items": items, "kind": kind,
            "note": "" if items else
            "No drill items shelved yet — they generate in the background "
            "after your next conversation."}


def _split_stranger(d: dict) -> list[str]:
    """Word list of the stranger sentence (swap the replaced word in).
    `words` come from the ORIGINAL sentence, so the replaced word is simply
    the one that no longer appears in the stranger sentence — the old extra
    `w in d["sentence"]` guard bailed whenever meta lacked a "sentence" key,
    shipping the original word list with NO stranger in it (unanswerable)."""
    words = list(d.get("words", []))
    stranger = d.get("stranger_word", "")
    ss = d.get("stranger_sentence", "")
    replaced = None
    for w in words:
        if w and w != d.get("target") and w not in ss:
            replaced = w
            break
    if replaced and stranger:
        return [stranger if w == replaced else w for w in words]
    return words


def _choices(target: str, rows, exclude_id: int) -> list[str]:
    pool = {(r.envelope.get("meta") or {}).get("drill", {}).get("target", "")
            for r in rows if r.id != exclude_id}
    pool.discard("")
    pool.discard(target)
    picks = random.sample(sorted(pool), min(3, len(pool))) if pool else []
    out = picks + [target]
    random.shuffle(out)
    return out


def _target_lexeme(row: Content, target: str) -> int | None:
    for tok in row.envelope.get("tokens", []):
        if tok.get("surface") == target and tok.get("lexeme_id"):
            return tok["lexeme_id"]
    for tok in row.envelope.get("tokens", []):
        if tok.get("lexeme_id") and target and tok.get("surface", "") in target:
            return tok["lexeme_id"]
    return None


@router.post("/api/drills/answer")
async def answer(req: Request):
    """Kana-normalized comparison; kana-for-kanji accepted (IME-aware)."""
    b = await req.json()
    kind, user, lang = b.get("kind"), b.get("user", 1), b.get("lang", "ja")
    lex_id = b.get("target_lexeme_id")
    correct = bool(b.get("correct"))
    if kind == "cloze" and b.get("typed") is not None:
        with session_scope() as s:
            lx = s.get(Lexeme, lex_id) if lex_id else None
        typed = rulebook.normalize_kana(b["typed"])
        accepted = {rulebook.normalize_kana(b.get("target", ""))}
        if lx:
            accepted.add(rulebook.normalize_kana(lx.lemma))
            accepted.add(rulebook.normalize_kana(lx.lemma_reading))
            for sp in (lx.spellings or []):
                accepted.add(rulebook.normalize_kana(sp))
        correct = typed in accepted
    if lex_id:
        signal_map = {
            "cloze": ("cloze_correct", "cloze_wrong", "produce"),
            "reorder": ("reorder_correct", "reorder_wrong", "produce"),
            "stranger": ("stranger_found", "stranger_missed", "produce"),
            "dictation": ("dictation_exact", "dictation_partial", "hear"),
        }
        pos, neg, channel = signal_map.get(kind, signal_map["cloze"])
        strength = 1.0
        if kind == "cloze" and not b.get("typed"):
            strength = 0.5  # picked, not typed — weaker production credit
        with session_scope() as s:
            evidence.post(s, user=user, language=lang, item_type="lexeme",
                          item_id=lex_id, channel=channel,
                          signal=pos if correct else neg, strength=strength,
                          activity=f"drill:{kind}",
                          context_ref=f"content:{b.get('content_id', '')}")
            from app.services import unlocks
            unlocks.check_new_unlocks(s, user, lang)
    return {"ok": True, "correct": correct}


@router.post("/api/drills/dictation_check")
async def dictation_check(req: Request):
    """Per-word diff in kana-normalized space."""
    b = await req.json()
    typed = rulebook.normalize_kana(b.get("typed", ""))
    words = b.get("words", [])
    diff = []
    matched = 0
    for w in words:
        norm = rulebook.normalize_kana(w)
        if rulebook.is_punct_token({"surface": w, "pos": ""}):
            continue
        hit = norm in typed
        if hit:
            matched += 1
        diff.append({"word": w, "hit": hit})
    return {"diff": diff, "matched": matched,
            "total": len(diff), "exact": matched == len(diff) and len(diff) > 0}
