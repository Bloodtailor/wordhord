"""Extensive listening — self-contained two-voice episodes, generated on
demand and revisited freely. Speeds 0.8/1.0/1.2 (client playbackRate — no
extra TTS cost). Four comprehension questions, generated fresh every listen
(never cached) — answer all four to return to the episode picker."""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import evidence
from app.core.db import get_state, session_scope, set_state
from app.core.models import Content
from app.engine import rulebook
from app.services import languages, providers, tts_cache
from app.web import render

router = APIRouter()

VOICE_CACHE: dict = {}


def _two_voices(lang: str) -> tuple[str | None, str | None]:
    """Two distinct NATIVE voices (V-7 rule — never an accented speaker)."""
    if lang in VOICE_CACHE:
        return VOICE_CACHE[lang]
    try:
        VOICE_CACHE[lang] = tts_cache.resolve_voice_pair(lang)
    except Exception:
        VOICE_CACHE[lang] = (None, None)
    return VOICE_CACHE[lang]


@router.get("/listening", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "listening.html",
                           active="extensive_listening")


@router.get("/api/listening/queue")
def queue(lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        rows = s.execute(select(Content).where(
            Content.language == lang, Content.kind == "extensive_listening",
            Content.flagged == False)  # noqa: E712
            .order_by(Content.id.desc()).limit(50)).scalars().all()
        episodes = []
        for c in rows:
            meta = (c.envelope.get("meta") or {}).get("extensive_listening") or {}
            episodes.append({
                "content_id": c.id,
                "title": meta.get("title") or c.text[:20] + "…",
                "description": meta.get("description", ""),
                "topic": meta.get("topic", ""),
                "created": c.created.strftime("%Y-%m-%d"),
            })
        return {"episodes": episodes}


@router.post("/api/listening/generate")
async def generate(req: Request):
    """On-demand episode as a background job (thread + poll, the reader's
    pattern) — running the ~1min LLM chain inline in an async handler
    freezes uvicorn's event loop and with it the whole app."""
    b = await req.json()
    lang, user = languages.req_lang(b), b.get("user", 1)
    key = f"listening_job:{user}:{lang}"
    with session_scope() as s:
        set_state(s, key, {"status": "working"})

    def worker():
        from app.engine.generators import extensive_listening as gen
        try:
            cid = gen.generate(lang, user)
            with session_scope() as s:
                set_state(s, key, {"status": "done", "content_id": cid}
                          if cid else {"status": "failed"})
        except Exception as e:
            with session_scope() as s:
                set_state(s, key, {"status": "failed", "detail": str(e)[:120]})

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "job": key}


@router.get("/api/listening/job")
def job(key: str):
    with session_scope() as s:
        return get_state(s, key) or {"status": "unknown"}


@router.get("/api/listening/episode/{content_id}")
def episode(content_id: int, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        c = s.get(Content, content_id)
        if c is None:
            return {"error": "not found"}
        meta = (c.envelope.get("meta") or {}).get("extensive_listening") or {}
    va, vb = _two_voices(lang)
    turns = [{"speaker": t["speaker"], "text": t["text"],
              "voice": va if t["speaker"] == "A" else vb}
             for t in meta.get("turns", [])]
    return {"content_id": content_id, "title": meta.get("title", ""),
            "description": meta.get("description", ""),
            "topic": meta.get("topic", ""),
            "created": c.created.strftime("%Y-%m-%d"), "turns": turns}


@router.get("/api/listening/questions/{content_id}")
def questions(content_id: int, lang: str = Depends(render.lang_param)):
    """Four comprehension questions — generated fresh on every listen, never
    cached in the envelope (unlike Eavesdropper's single stashed check)."""
    with session_scope() as s:
        c = s.get(Content, content_id)
        if c is None:
            return {"error": "not found"}
        meta = (c.envelope.get("meta") or {}).get("extensive_listening") or {}
    turns = meta.get("turns", [])
    text = "\n".join(f"{t['speaker']}: {t['text']}" for t in turns) or c.text
    lang_name = languages.features(lang)["name_en"]
    try:
        raw = providers.deepseek_chat([{"role": "user", "content":
            f"Four multiple-choice comprehension questions (in easy "
            f"{lang_name}) about this dialogue, each with 3 options and "
            'exactly one correct answer. Reply JSON {"questions": [{"q": '
            '"...", "options": ["...", "...", "..."], "answer": <idx>}, '
            '...]} with exactly 4 items. DIALOGUE:\n' + text[:2000]}],
            json_mode=True, temperature=0.5, max_tokens=900)["text"]
        data = json.loads(raw)
        qs = data.get("questions", [])[:4]
    except Exception:
        qs = []
    if not qs:
        return {"error": "unavailable"}
    return {"questions": qs}


@router.post("/api/listening/finished")
async def finished(req: Request):
    """Listened through + answered: hear-channel evidence for the episode's
    words, scaled by how many of the four questions landed."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    correct, total = b.get("correct", 0), b.get("total", 4)
    frac = correct / total if total else 0
    if frac >= 0.75:
        sig, strength = "listen_understood", 1.0
    elif frac >= 0.5:
        sig, strength = "listen_understood", 0.6
    else:
        sig, strength = "exposure", 0.5
    with session_scope() as s:
        c = s.get(Content, b["content_id"])
        if c is None:
            return {"error": "not found"}
        for tok in c.envelope.get("tokens", [])[:80]:
            if tok.get("lexeme_id") and rulebook.is_content_word(tok):
                evidence.post(s, user=user, language=lang, item_type="lexeme",
                              item_id=tok["lexeme_id"], channel="hear",
                              signal=sig, strength=strength,
                              activity="listening",
                              context_ref=f"content:{c.id}")
    return {"ok": True}
