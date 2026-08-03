"""Pimsleur-mode audio sessions — 10-min generated episodes, graduated
recall. NL narrator prompts are the documented audio exception. Generation:
on-demand button + auto when ≥15 due items (scheduler hook)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse

from app.core import evidence
from app.core.db import get_state, session_scope
from app.services import content_pool, frontier, jobs, languages
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "pimsleur",
    "title": "Audio Sessions",
    "emoji": "📻",
    "href": "/pimsleur",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 100},
    "home": True,
}


@router.get("/pimsleur", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "pimsleur.html", active="pimsleur")


@router.get("/api/pimsleur/episodes")
def episodes(lang: str = Depends(render.lang_param), user: int = 1):
    with session_scope() as s:
        rows = content_pool.recent(s, "episode", lang, limit=10)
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
    lang, user = languages.req_lang(b), b.get("user", 1)

    def work():
        from app.services import authoring
        cid = authoring.pimsleur_episode(lang, user)
        return {"content_id": cid} if cid else None

    return jobs.start(jobs.key("episode", user, lang), work)


@router.get("/api/pimsleur/job")
def job(key: str):
    return jobs.status(key)


@router.get("/api/pimsleur/script/{content_id}")
def script(content_id: int):
    with session_scope() as s:
        c = content_pool.get(s, content_id)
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
    user, lang = b.get("user", 1), languages.req_lang(b)
    with session_scope() as s:
        c = content_pool.get(s, b["content_id"])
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
    lang, user = languages.req_lang(b), b.get("user", 1)
    content_id = int(b["content_id"])

    def work():
        from app.services import lesson_audio
        path = lesson_audio.build(content_id)
        return {"path": path} if path else None

    return jobs.start(jobs.key("audio", user, lang, str(content_id)), work)


@router.get("/api/pimsleur/audio/{content_id}")
def audio_file(content_id: int):
    with session_scope() as s:
        info = get_state(s, f"pimsleur_audio:{content_id}")
    if not info or not info.get("path"):
        return HTMLResponse(status_code=404, content="not built yet")
    return FileResponse(info["path"], media_type="audio/wav",
                        filename=f"episode-{content_id}.wav")
