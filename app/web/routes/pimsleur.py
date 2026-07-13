"""Pimsleur-mode audio sessions — 10-min generated episodes, graduated
recall. NL narrator prompts are the documented audio exception. Generation:
on-demand button + auto when ≥15 due items (scheduler hook)."""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import select

from app.core import evidence
from app.core.db import get_state, session_scope, set_state
from app.core.models import Content, User
from app.engine import envelope as eng_envelope
from app.engine import prompts
from app.services import frontier, providers
from app.web import render

router = APIRouter()

NATIVE_NAMES = {"en": "English", "de": "German", "es": "Spanish", "ko": "Korean",
                "ja": "Japanese"}


@router.get("/pimsleur", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "pimsleur.html", active="pimsleur")


@router.get("/api/pimsleur/episodes")
def episodes(lang: str = "ja", user: int = 1):
    with session_scope() as s:
        rows = s.execute(select(Content).where(
            Content.language == lang, Content.kind == "episode")
            .order_by(Content.id.desc()).limit(10)).scalars().all()
        due = frontier.frontier(s, 20, "due", lang, user)
        return {"episodes": [{
            "content_id": c.id,
            "title": (c.envelope.get("meta") or {}).get("episode_title",
                                                        f"Episode {c.id}"),
            "segments": len((c.envelope.get("meta") or {}).get("segments", [])),
        } for c in rows], "due_count": len(due)}


@router.post("/api/pimsleur/generate")
async def generate(req: Request):
    b = await req.json()
    lang, user = b.get("lang", "ja"), b.get("user", 1)
    key = f"episode_job:{user}"
    with session_scope() as s:
        set_state(s, key, {"status": "working"})

    def worker():
        try:
            cid = _generate_episode(lang, user)
            with session_scope() as s:
                set_state(s, key, {"status": "done", "content_id": cid}
                          if cid else {"status": "failed"})
        except Exception as e:
            with session_scope() as s:
                set_state(s, key, {"status": "failed", "detail": str(e)[:120]})

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "job": key}


def _generate_episode(lang: str, user: int) -> int | None:
    from app.engine import generators
    with session_scope() as s:
        due = frontier.frontier(s, 15, "due", lang, user)
        u = s.get(User, user)
        narrator_lang = u.native_language if u else "en"
        native = NATIVE_NAMES.get(narrator_lang, "English")
        due_ids = [w.id for w in due]
    due_words = "・".join(w.lemma for w in due) or "基本のあいさつ"
    raw = providers.deepseek_chat(
        [{"role": "user", "content": prompts.load(
            lang, "generate_episode", DUE_WORDS=due_words,
            KNOWN_SAMPLE=generators._known_sample(lang, user),
            NATIVE_NAME=native)}],
        json_mode=True, temperature=0.7, max_tokens=8000)["text"]
    try:
        script = eng_envelope.parse_llm_json(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    segments = script.get("segments", [])
    if len(segments) < 20:
        return None
    ja_lines = [sg["text"] for sg in segments
                if sg.get("type") == "target" and sg.get("text")]
    from app.engine import twopass
    # no-raw-text law: unique JA lines pass the envelope in one batch
    uniq = list(dict.fromkeys(ja_lines))[:30]
    twopass.annotate_batch(uniq, lang)
    env = {"text": " ".join(uniq)[:2000], "tokens": [],
           "meta": {"episode_title": script.get("title", "Episode"),
                    "segments": segments, "language": lang,
                    "narrator_lang": narrator_lang,
                    "due_lexeme_ids": due_ids}}
    with session_scope() as s:
        row = Content(language=lang, kind="episode", text=env["text"],
                      envelope=env, verified=True,
                      provenance={"generator": "pimsleur"})
        s.add(row)
        s.flush()
        return row.id


@router.get("/api/pimsleur/job")
def job(key: str):
    with session_scope() as s:
        return get_state(s, key) or {"status": "unknown"}


@router.get("/api/pimsleur/script/{content_id}")
def script(content_id: int):
    with session_scope() as s:
        c = s.get(Content, content_id)
        if c is None:
            return {"error": "not found"}
        meta = c.envelope.get("meta") or {}
        return {"title": meta.get("episode_title", ""),
                "segments": meta.get("segments", []),
                "narrator_lang": meta.get("narrator_lang", "en")}


@router.post("/api/pimsleur/finished")
async def finished(req: Request):
    """Episode completed: hear + spoken-recall credit on its due words."""
    b = await req.json()
    user, lang = b.get("user", 1), b.get("lang", "ja")
    with session_scope() as s:
        c = s.get(Content, b["content_id"])
        if c is None:
            return {"error": "not found"}
        for lex_id in (c.envelope.get("meta") or {}).get("due_lexeme_ids", []):
            evidence.post(s, user=user, language=lang, item_type="lexeme",
                          item_id=lex_id, channel="hear",
                          signal="listen_understood", strength=0.8,
                          activity="pimsleur",
                          context_ref=f"content:{c.id}")
    return {"ok": True}


@router.post("/api/pimsleur/audio/build")
async def build_audio(req: Request):
    """Stitches one episode's segments into a single downloadable clip —
    a background job like /generate, polled via the generic /job endpoint."""
    b = await req.json()
    content_id = int(b["content_id"])
    key = f"audio_job:{content_id}"
    with session_scope() as s:
        set_state(s, key, {"status": "working"})

    def worker():
        from app.services import lesson_audio
        try:
            path = lesson_audio.build(content_id)
            with session_scope() as s:
                set_state(s, key, {"status": "done"} if path
                          else {"status": "failed"})
        except Exception as e:
            with session_scope() as s:
                set_state(s, key, {"status": "failed", "detail": str(e)[:120]})

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "job": key}


@router.get("/api/pimsleur/audio/{content_id}")
def audio_file(content_id: int):
    with session_scope() as s:
        info = get_state(s, f"pimsleur_audio:{content_id}")
    if not info or not info.get("path"):
        return HTMLResponse(status_code=404, content="not built yet")
    return FileResponse(info["path"], media_type="audio/wav",
                        filename=f"episode-{content_id}.wav")
