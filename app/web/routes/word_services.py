"""Word Services routes — the popover API every screen consumes."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, HTMLResponse

from app.core.db import session_scope
from app.core import evidence
from app.services import tts_cache, words

router = APIRouter(prefix="/api/words")


@router.get("/popover")
def get_popover(lexeme_id: int, sense_id: int | None = None,
                lang: str = "ja", user: int = 1):
    with session_scope() as s:
        return words.popover(s, user, lang, lexeme_id, sense_id)


@router.post("/reveal")
async def post_reveal(req: Request):
    b = await req.json()
    with session_scope() as s:
        words.reveal(s, b.get("user", 1), b.get("lang", "ja"), b["lexeme_id"],
                     channel=b.get("channel", "read_kanji_ctx"),
                     activity=b.get("activity", "chat"),
                     context_ref=b.get("context_ref", ""))
    return {"ok": True}


@router.post("/furigana_peek")
async def post_peek(req: Request):
    b = await req.json()
    with session_scope() as s:
        evidence.post(s, user=b.get("user", 1), language=b.get("lang", "ja"),
                      item_type="lexeme", item_id=b["lexeme_id"],
                      channel="read_kanji_ctx", signal="furigana_peek",
                      activity=b.get("activity", "chat"),
                      context_ref=b.get("context_ref", ""))
    return {"ok": True}


@router.post("/learn")
async def post_learn(req: Request):
    b = await req.json()
    with session_scope() as s:
        added = words.learn_this(s, b.get("user", 1), b.get("lang", "ja"),
                                 b["lexeme_id"], intent=b.get("intent", "whole-word"),
                                 intent_context=b.get("intent_context", ""),
                                 source=b.get("source", "click"))
    return {"ok": True, "added": added}


@router.post("/blackbook")
async def post_blackbook(req: Request):
    b = await req.json()
    with session_scope() as s:
        added = words.add_black_book(s, b.get("user", 1), b.get("lang", "ja"),
                                     b["lexeme_id"], note=b.get("note", ""))
    return {"ok": True, "added": added}


@router.get("/explain")
def get_explain(lexeme_id: int, user: int = 1):
    with session_scope() as s:
        return evidence.explain(s, user, "lexeme", lexeme_id)


@router.get("/audio")
def get_audio(text: str = Query(..., max_length=500), lang: str = "ja",
              speed: float = 1.0):
    path = tts_cache.speak(text, lang, speed=speed)
    if path is None:
        return HTMLResponse(status_code=503,
                            content="audio unavailable (degraded or offline)")
    return FileResponse(path, media_type="audio/mpeg")
