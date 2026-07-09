"""Karaoke reading — text lights up as the voice reads. Word-level sync when
character timestamps map to tokens cleanly (≥95%); sentence-level is the
acceptable permanent fallback (ledger). Auto page-turn + wait toggle."""
from __future__ import annotations

import base64
import hashlib
import json

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import select

from app.core import config
from app.core.db import get_state, session_scope, set_state
from app.core.models import Content
from app.services import providers, tts_cache
from app.web import render

router = APIRouter()


@router.get("/karaoke", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "karaoke.html", active="karaoke")


@router.get("/api/karaoke/pieces")
def pieces(lang: str = "ja"):
    with session_scope() as s:
        rows = s.execute(select(Content).where(
            Content.language == lang, Content.kind.in_(("reader", "weaver_story")),
            Content.flagged == False)  # noqa: E712
            .order_by(Content.id.desc()).limit(20)).scalars().all()
        return {"pieces": [{
            "content_id": c.id,
            "title": ((c.envelope.get("meta") or {}).get("reader") or {}).get(
                "title", c.text[:20] + "…")} for c in rows]}


@router.get("/api/karaoke/prepare/{content_id}")
def prepare(content_id: int, lang: str = "ja", user: int = 1):
    """Audio + timing map for one piece. Cached; measures word-sync fitness."""
    with session_scope() as s:
        c = s.get(Content, content_id)
        if c is None:
            return {"error": "not found"}
        cached = get_state(s, f"karaoke:{content_id}")
        text = c.text
        from app.services import words as words_svc
        env = words_svc.decorate_envelope(s, user, dict(c.envelope), lang)
    if cached:
        cached["envelope"] = env
        return cached
    voice = tts_cache.resolve_voice(lang)
    if not voice:
        return {"error": "no voice available"}
    try:
        res = providers.elevenlabs_tts_timestamps(text, voice,
                                                  language_code=lang)
    except Exception as e:
        return {"error": f"audio failed: {str(e)[:100]}"}
    audio_path = config.AUDIO_CACHE_DIR / lang / (
        "karaoke-" + hashlib.sha256(text.encode()).hexdigest()[:24] + ".mp3")
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    audio_path.write_bytes(base64.b64decode(res["audio_b64"]))

    # map character times → token spans; measure fitness
    tokens = env.get("tokens", [])
    spans, pos, mapped = [], 0, 0
    chars = res["chars"]
    starts, ends = res["starts"], res["ends"]
    joined = "".join(chars)
    for tok in tokens:
        surf = tok.get("surface", "")
        idx = joined.find(surf, pos)
        if idx >= 0 and idx < len(starts):
            end_i = min(idx + len(surf) - 1, len(ends) - 1)
            spans.append({"start": starts[idx], "end": ends[end_i]})
            pos = idx + len(surf)
            mapped += 1
        else:
            spans.append(None)
    fitness = mapped / max(1, len(tokens))
    mode = "word" if fitness >= 0.95 else "sentence"
    out = {"content_id": content_id, "audio": f"/api/karaoke/audio/{content_id}",
           "spans": spans, "mode": mode, "fitness": round(fitness, 3),
           "duration": ends[-1] if ends else 0}
    with session_scope() as s:
        set_state(s, f"karaoke:{content_id}", dict(out))
        set_state(s, f"karaoke_audio:{content_id}", {"path": str(audio_path)})
    out["envelope"] = env
    return out


@router.get("/api/karaoke/audio/{content_id}")
def audio(content_id: int):
    with session_scope() as s:
        info = get_state(s, f"karaoke_audio:{content_id}") or {}
    if not info.get("path"):
        return HTMLResponse(status_code=404, content="not prepared")
    return FileResponse(info["path"], media_type="audio/mpeg")
