"""Bidirectional translation — L2→L1 and L1→L2 over pool sentences.
Borderline judge-doubt → the student passes (ledger)."""
from __future__ import annotations

import random

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from app.core import evidence
from app.core.db import session_scope
from app.engine import envelope as eng_envelope
from app.services import content_pool, languages
from app.platform import language_registry, providers
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "bidirectional",
    "title": "Translation",
    "emoji": "↔️",
    "href": "/bidirectional",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 100},
    "home": True,
}


@router.get("/bidirectional", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "bidirectional.html", active="bidirectional")


@router.get("/api/bidi/item")
def item(direction: str = "l2l1", lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        rows = content_pool.query(s, "drill_item", lang, limit=20)
    if not rows:
        return {"error": "no sentences shelved yet"}
    row = random.choice(rows)
    d = (row.envelope.get("meta") or {}).get("drill") or {}
    return {"content_id": row.id, "sentence": row.text,
            "gloss": d.get("gloss_en", ""),
            "target_lexeme_id": None,
            "show": row.text if direction == "l2l1" else d.get("gloss_en", "")}


@router.post("/api/bidi/judge")
async def judge(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    direction = b.get("direction", "l2l1")
    if direction == "l2l1":
        ask = (f"Japanese sentence: {b.get('sentence')}\nA learner translated "
               f"it to English as: {b.get('answer')}\nIs the meaning "
               "essentially right? Borderline counts as right. "
               'Reply JSON {"pass": true|false, "note": "<one line>"}')
    else:
        ask = (f"English meaning: {b.get('gloss')}\nA learner produced this "
               f"Japanese: {b.get('answer')}\nIs it an acceptable natural way "
               "to say it (borderline counts as acceptable)? "
               'Reply JSON {"pass": true|false, "better": "<a native way>", '
               '"note": "<one line>"}')
    try:
        raw = providers.deepseek_chat([{"role": "user", "content": ask}],
                                      json_mode=True, temperature=0.2,
                                      max_tokens=300)["text"]
        verdict = eng_envelope.parse_llm_json(raw)
    except Exception:
        verdict = {"pass": True, "note": "judge unavailable — benefit of the doubt"}
    ok = bool(verdict.get("pass", True))
    with session_scope() as s:
        c = content_pool.get(s, b.get("content_id"))
        if c:
            from app.engine.tokens import is_content_word
            for tok in c.envelope.get("tokens", [])[:20]:
                if tok.get("lexeme_id") and is_content_word(tok):
                    evidence.post(s, user=user, language=lang,
                                  item_type="lexeme", item_id=tok["lexeme_id"],
                                  channel=language_registry.channel(
                                      lang, "produce" if direction == "l1l2"
                                      else "read"),
                                  signal="translation_pass" if ok else "translation_fail",
                                  strength=0.8, activity="bidirectional",
                                  context_ref=f"content:{c.id}")
    return {"pass": ok, "note": verdict.get("note", ""),
            "better": verdict.get("better")}
