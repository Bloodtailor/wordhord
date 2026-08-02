"""Media routes — generated word/scene illustrations and sound effects.

All endpoints degrade to 404 when generation is unavailable (no key, spend
degraded, provider down); every consumer keeps an emoji/silent fallback.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response
from sqlalchemy import select

from app.core.db import get_state, session_scope
from app.core.models import Lexeme, Sense
from app.services import media
from app.web import render

router = APIRouter(prefix="/api/media")

MANIFEST = {
    "id": "media",
    "title": "Media",
    "emoji": "🖼",
    "href": "",
    "kind": "core",
    "wing": "both",
    "unlock": {},
    "home": False,
}


@router.get("/word/{lexeme_id}")
def word_image(lexeme_id: int, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        lx = s.get(Lexeme, lexeme_id)
        if lx is None:
            return Response(status_code=404)
        sense = s.execute(select(Sense).where(Sense.lexeme == lx.id)
                          .order_by(Sense.id)).scalars().first()
        gloss = sense.gloss_native if sense else ""
        pool = get_state(s, f"wing_pool:{lang}") or {}
        emoji = (pool.get("emoji") or {}).get(str(lx.id), "")
        lemma = lx.lemma
    path = media.word_image(lexeme_id, lang, lemma, gloss, emoji)
    if not path:
        return Response(status_code=404)
    return FileResponse(path, media_type="image/png",
                        headers={"Cache-Control": "max-age=31536000"})


@router.get("/scene/{key}")
def scene_image(key: str):
    with session_scope() as s:
        prompts = get_state(s, "media_scene_prompts") or {}
    entry = prompts.get(key)
    if not entry:
        return Response(status_code=404)
    if isinstance(entry, str):          # pre-isolation format
        desc, lang = entry, "shared"
    else:
        desc, lang = entry.get("desc", ""), entry.get("lang", "shared")
    if not desc:
        return Response(status_code=404)
    path = media.scene_image(key, desc, lang)
    if not path:
        return Response(status_code=404)
    return FileResponse(path, media_type="image/png",
                        headers={"Cache-Control": "max-age=31536000"})


@router.get("/sfx/{name}")
def sfx(name: str):
    path = media.sfx_path(name)
    if not path:
        return Response(status_code=404)
    return FileResponse(path, media_type="audio/mpeg",
                        headers={"Cache-Control": "max-age=31536000"})
