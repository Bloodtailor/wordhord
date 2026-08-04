"""The Reader's routes — one room for everything reading: the Canon Shelf
(genre rail → famous works → personal +1 retellings), interest originals,
chapter-by-chapter continuation, and the karaoke listen-along. Reading is
offline once shelved; generation runs in background jobs with progress
shown (~1 min).

Routes stay thin: parse, resolve the language, call one thing, shape the
reply. The behaviour lives in `canon.py` and `shelf.py` beside this file,
and everything the room shares with the rest of the app goes through
`app/services/`.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, Response

from app.core import evidence
from app.core.db import get_state, session_scope, set_state
from app.platform import language_registry
from app.services import content_pool, jobs, karaoke_audio, languages
from app.web import render

from . import canon as canon_svc
from . import shelf as shelf_svc

router = APIRouter()


# ------------------------------------------------------------------- canon

@router.post("/api/reader/canon/regenerate")
async def canon_regenerate(req: Request):
    return canon_svc.regenerate(languages.req_lang(await req.json()))


@router.post("/api/reader/canon/more_works")
async def canon_more_works(req: Request):
    b = await req.json()
    return canon_svc.add_works(languages.req_lang(b), b.get("genre_id", ""))


@router.post("/api/reader/canon/more_genre")
async def canon_more_genre(req: Request):
    return canon_svc.add_genre(languages.req_lang(await req.json()))


# -------------------------------------------------------------- page/shelf

@router.get("/reader", response_class=HTMLResponse)
def reader_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "reader.html", active="reader")


@router.get("/api/reader/shelf")
def shelf(lang: str = Depends(render.lang_param), user: int = 1):
    return shelf_svc.build(lang, user)


# --------------------------------------------------------------- generation

@router.post("/api/reader/retell")
async def retell(req: Request):
    """Chapter 1 of a new story (retelling or original) — background job,
    client polls /api/reader/job."""
    b = await req.json()
    lang, user = languages.req_lang(b), b.get("user", 1)
    work_id, title = b.get("work_id", ""), b.get("title", "")
    original = bool(b.get("original"))
    topic = b.get("topic", "")
    intensive = bool(b.get("intensive"))
    def work():
        from app.services import authoring
        cid = authoring.reader_chapter(
            lang, user,
            retelling_of="" if original else work_id,
            work_title=title, topic=topic, intensive=intensive,
            story_title=title)
        return {"content_id": cid} if cid else None

    return jobs.start(
        jobs.key("retell", user, lang, work_id or topic or "original"), work)


@router.post("/api/reader/continue")
async def continue_story(req: Request):
    """The next chapter of an existing story: prior chapters feed the
    planning step so the model continues coherently."""
    b = await req.json()
    lang, user = languages.req_lang(b), b.get("user", 1)
    with session_scope() as s:
        prev = content_pool.get(s, b["content_id"])
        if prev is None or not prev.story_id:
            return {"error": "this story cannot continue"}
        story_id = prev.story_id
        chapters = content_pool.chapters_for_story(s, lang, story_id)
        if not chapters:
            return {"error": "this story cannot continue"}
        prior = [{"title": (c.envelope.get("meta") or {})
                  .get("reader", {}).get("chapter_title", ""),
                  "text": c.text} for c in chapters]
        last_meta = (chapters[-1].envelope.get("meta") or {}).get("reader") or {}
        story_title = last_meta.get("story_title", "")
        next_chapter = last_meta.get("chapter", len(chapters)) + 1
        retelling_of = chapters[-1].retelling_of
        intensive = bool((chapters[-1].difficulty_meta or {}).get("intensive"))
        topic = (chapters[-1].topics or [""])[0]
    def work():
        from app.services import authoring
        cid = authoring.reader_chapter(
            lang, user, retelling_of=retelling_of, work_title=story_title,
            topic=topic, intensive=intensive, chapter=next_chapter,
            story_id=story_id, story_title=story_title,
            prior_chapters=prior)
        return {"content_id": cid} if cid else None

    # its own kind, so continuing story X can't collide with retelling a
    # work whose id happens to read the same
    return jobs.start(jobs.key("chapter", user, lang, story_id), work)


@router.get("/api/reader/job")
def job(key: str):
    return jobs.status(key)


# ------------------------------------------------------------------ reading

@router.get("/api/reader/read/{content_id}")
def read(content_id: int, user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        c = content_pool.get(s, content_id)
        if c is None:
            return {"error": "not found"}
        from app.services import words as words_svc
        env = words_svc.decorate_envelope(s, user, dict(c.envelope), lang)
        meta = (env.get("meta") or {}).get("reader") or {}
        pos = get_state(s, f"reading_pos:{user}:{content_id}") or {}
        chapters = content_pool.chapters_for_story(s, lang, c.story_id) \
            if c.story_id else []
        return {"envelope": env,
                "title": meta.get("chapter_title") or meta.get("title", ""),
                "story_title": meta.get("story_title", ""),
                "text": c.text, "position": pos.get("page", 0),
                "retelling_of": c.retelling_of, "story_id": c.story_id,
                "chapter": meta.get("chapter", 1),
                "chapter_count": max(1, len(chapters)),
                # pre-v6 rows have no story_id to chain from — no continue
                "has_next": bool(meta.get("has_next")) and bool(c.story_id),
                "is_latest_chapter": (not chapters)
                or chapters[-1].id == c.id}


@router.post("/api/reader/page_turn")
async def page_turn(req: Request):
    """Page turn = exposure evidence for the page's content words."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    with session_scope() as s:
        set_state(s, f"reading_pos:{user}:{b['content_id']}",
                  {"page": b.get("page", 0)})
        for lex_id in b.get("lexeme_ids", [])[:80]:
            evidence.post(s, user=user, language=lang, item_type="lexeme",
                          item_id=lex_id,
                          channel=language_registry.channel(lang),
                          signal="exposure", activity="reader",
                          context_ref=f"content:{b['content_id']}")
        from app.services import unlocks
        unlocks.check_new_unlocks(s, user, lang)
    return {"ok": True}


@router.post("/api/reader/drop")
async def drop(req: Request):
    """First-class, guilt-free. The generator learns the topic signal."""
    b = await req.json()
    with session_scope() as s:
        content_pool.flag(s, b["content_id"])
    return {"ok": True,
            "message": "Dropped. Good call — life's too short for boring books."}


@router.post("/api/reader/report")
async def report(req: Request):
    b = await req.json()
    with session_scope() as s:
        content_pool.flag(s, b["content_id"])
    return {"ok": True, "message": "Pulled from the shelf. Thanks for the eyes."}


# ------------------------------------------------------------------ karaoke

@router.get("/api/reader/karaoke/prepare/{content_id}")
def karaoke_prepare(content_id: int, lang: str = Depends(render.lang_param), user: int = 1):
    return karaoke_audio.prepare(content_id, lang, user)


@router.get("/api/reader/karaoke/audio/{content_id}")
def karaoke_audio_file(content_id: int):
    path = karaoke_audio.audio_path(content_id)
    if not path:
        return Response(status_code=404, content="not prepared")
    return FileResponse(path, media_type="audio/mpeg")
