"""Script Garden — audio-only sound↔symbol binding. No romanization, ever.
Symbols ride knowledge_state with item_type='symbol'; coverage feeds
graduation trigger #1. All audio cached TTS (V-7: JA syllables clean)."""
from __future__ import annotations

import random

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import config, estimator, evidence
from app.core.db import session_scope
from app.web import render

router = APIRouter()

# frequency-ish introduction order (knob); ids are stable offsets
HIRAGANA = list("いんかしたとのうてになはこるきですまれおありさもをけやらせだ"
                "ろめつわえくみよそばひほふねむゆげじびずぶへぜどぐちぬ")
KATAKANA = list("アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホ"
                "マミムメモヤユヨラリルレロワヲン")
HIRA_BASE = config.SYMBOL_HIRA_BASE
KATA_BASE = config.SYMBOL_KATA_BASE


def _symbols(kind: str) -> list[tuple[int, str]]:
    if kind == "katakana":
        return [(KATA_BASE + i, ch) for i, ch in enumerate(KATAKANA)]
    return [(HIRA_BASE + i, ch) for i, ch in enumerate(HIRAGANA)]


def _states(s, user: int, lang: str) -> dict[int, dict]:
    rows = s.execute(select(estimator.KnowledgeState).where(
        estimator.KnowledgeState.user == user,
        estimator.KnowledgeState.language == lang,
        estimator.KnowledgeState.item_type == "symbol",
        estimator.KnowledgeState.channel == estimator.OVERALL)).scalars().all()
    return {r.item_id: {"status": r.status,
                        "p": estimator.p_known(r.alpha, r.beta)} for r in rows}


@router.get("/garden", response_class=HTMLResponse)
def garden_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "garden.html", active="garden")


@router.get("/api/garden/state")
def garden_state(user: int = 1, lang: str = "ja"):
    with session_scope() as s:
        states = _states(s, user, lang)
    out = {}
    for kind in ("hiragana", "katakana"):
        syms = _symbols(kind)
        out[kind] = [{"id": sid, "char": ch,
                      "status": states.get(sid, {}).get("status", "unseen"),
                      "p": round(states.get(sid, {}).get("p", 0), 2)}
                     for sid, ch in syms]
    hira_known = sum(1 for x in out["hiragana"]
                     if x["status"] in ("familiar", "mastered"))
    out["coverage"] = round(hira_known / len(HIRAGANA), 3)
    out["katakana_open"] = hira_known >= len(HIRAGANA) * 0.9
    return out


@router.get("/api/garden/lesson")
def lesson(user: int = 1, lang: str = "ja"):
    """Introduce 3–5 unmet (in order) + ~7 weakest review symbols."""
    from app.core import config
    with session_scope() as s:
        states = _states(s, user, lang)
    hira = _symbols("hiragana")
    unmet = [(sid, ch) for sid, ch in hira if sid not in states]
    kind = "hiragana"
    if not unmet:
        kata = _symbols("katakana")
        unmet = [(sid, ch) for sid, ch in kata if sid not in states]
        kind = "katakana" if unmet else "review"
    new = unmet[:config.GARDEN_LESSON_NEW]
    met = [(sid, ch) for sid, ch in hira + _symbols("katakana") if sid in states]
    met.sort(key=lambda x: states[x[0]]["p"])  # weakest first
    review = met[:config.GARDEN_LESSON_REVIEW]
    random.shuffle(review)
    return {"kind": kind,
            "new": [{"id": i, "char": c} for i, c in new],
            "review": [{"id": i, "char": c} for i, c in review]}


@router.post("/api/garden/answer")
async def answer(req: Request):
    b = await req.json()
    with session_scope() as s:
        evidence.post(s, user=b.get("user", 1), language=b.get("lang", "ja"),
                      item_type="symbol", item_id=b["symbol_id"], channel="hear",
                      signal="symbol_correct" if b.get("correct") else "symbol_wrong",
                      strength=float(b.get("strength", 1.0)), activity="garden")
    return {"ok": True}
