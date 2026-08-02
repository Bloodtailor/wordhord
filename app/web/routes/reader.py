"""The Reader — one room for everything reading: the Canon Shelf (genre rail
→ famous works → personal +1 retellings), interest originals, chapter-by-
chapter continuation, and the karaoke listen-along. Reading is offline once
shelved; generation runs in background jobs with progress shown (~1 min).

The shelf's genres/works are generated once per language (seeded from
content/<lang>/canon.json where a hand-curated file exists) and cached in
app_state; "suggest more" endpoints grow the same cache on demand.
"""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from sqlalchemy import select

from app.core import config, evidence
from app.core.db import get_state, session_scope, set_state
from app.core.models import Content
from app.engine import envelope as eng_envelope
from app.engine import prompts
from app.services import content_pool, karaoke_audio, languages, providers
from app.web import render

router = APIRouter()

CANON_PATH = config.REPO_ROOT / "content"


# ------------------------------------------------------------------- canon

def _canon_key(lang: str) -> str:
    return f"reader_canon:{lang}"


def _generate_canon(lang: str) -> dict | None:
    """One-time LLM bootstrap for a language with no seed file. No session
    is held across the call (SQLite invariant: the spend ledger writes
    during provider calls)."""
    try:
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(lang, "generate_canon")}],
            json_mode=True, temperature=0.6, max_tokens=4000)["text"]
        data = eng_envelope.parse_llm_json(raw)
    except Exception:
        return None
    genres = data.get("genres") or []
    if not genres:
        return None
    return {"language": lang, "generated": True, "genres": genres}


def _canon(lang: str) -> dict:
    with session_scope() as s:
        cached = get_state(s, _canon_key(lang))
    if cached is not None:
        return cached
    seed_path = CANON_PATH / lang / "canon.json"
    if seed_path.exists():
        canon = json.loads(seed_path.read_text(encoding="utf-8"))
    else:
        canon = _generate_canon(lang) or \
            {"language": lang, "generated": False, "genres": []}
    with session_scope() as s:
        set_state(s, _canon_key(lang), canon)
    return canon


def _save_canon(lang: str, canon: dict):
    with session_scope() as s:
        set_state(s, _canon_key(lang), canon)


@router.post("/api/reader/canon/regenerate")
async def canon_regenerate(req: Request):
    """Retry affordance for a failed first bootstrap — never fires when a
    real shelf already exists."""
    b = await req.json()
    lang = languages.req_lang(b)
    canon = _canon(lang)
    if canon.get("genres"):
        return {"ok": True, "genres": canon["genres"]}
    fresh = _generate_canon(lang)
    if not fresh:
        return {"ok": False}
    _save_canon(lang, fresh)
    return {"ok": True, "genres": fresh["genres"]}


@router.post("/api/reader/canon/more_works")
async def canon_more_works(req: Request):
    """LLM appends a few more works to one genre (dedupe by title/id)."""
    b = await req.json()
    lang, genre_id = languages.req_lang(b), b.get("genre_id", "")
    canon = _canon(lang)
    genre = next((g for g in canon.get("genres", [])
                  if g.get("id") == genre_id), None)
    if genre is None:
        return {"error": "unknown genre"}
    note = ("this genre has no safe named works — give ONE more original-in-"
            "spirit work, \"original\": true"
            if genre.get("original_spirit") else
            "named, safely public-domain works only (author dead 70+ years, "
            "or traditional/anonymous)")
    existing = "、".join(w.get("title", "") for w in genre.get("works", []))
    try:
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(
                lang, "generate_canon_works", N="4",
                GENRE_NAME=genre.get("name", ""),
                GENRE_NAME_EN=genre.get("name_en", ""),
                ORIGINAL_SPIRIT_NOTE=note, EXISTING_TITLES=existing)}],
            json_mode=True, temperature=0.7, max_tokens=1500)["text"]
        works = eng_envelope.parse_llm_json(raw).get("works") or []
    except Exception:
        return {"error": "suggestions did not come together — try again"}
    have_titles = {w.get("title") for w in genre.get("works", [])}
    have_ids = {w.get("id") for g in canon.get("genres", [])
                for w in g.get("works", [])}
    added = []
    for w in works:
        if not w.get("title") or w["title"] in have_titles:
            continue
        wid, n = w.get("id") or "work", 2
        while wid in have_ids:
            wid = f"{w.get('id') or 'work'}_{n}"
            n += 1
        w["id"] = wid
        have_ids.add(wid)
        have_titles.add(w["title"])
        genre.setdefault("works", []).append(w)
        added.append(w)
    if added:
        _save_canon(lang, canon)
    return {"ok": True, "genre": genre, "added": len(added)}


@router.post("/api/reader/canon/more_genre")
async def canon_more_genre(req: Request):
    """LLM appends one genre not already on the shelf."""
    b = await req.json()
    lang = languages.req_lang(b)
    canon = _canon(lang)
    existing = "、".join(f"{g.get('name', '')} ({g.get('name_en', '')})"
                         for g in canon.get("genres", []))
    try:
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(
                lang, "generate_canon_genre", EXISTING_GENRES=existing)}],
            json_mode=True, temperature=0.8, max_tokens=1500)["text"]
        genre = eng_envelope.parse_llm_json(raw).get("genre") or {}
    except Exception:
        return {"error": "that one did not come together — try again"}
    if not genre.get("name") or not genre.get("works"):
        return {"error": "that one did not come together — try again"}
    have_ids = {g.get("id") for g in canon.get("genres", [])}
    have_names = {g.get("name") for g in canon.get("genres", [])}
    if genre.get("name") in have_names:
        return {"error": "the shelf already has that genre — try again"}
    gid, n = genre.get("id") or "genre", 2
    while gid in have_ids:
        gid = f"{genre.get('id') or 'genre'}_{n}"
        n += 1
    genre["id"] = gid
    canon.setdefault("genres", []).append(genre)
    _save_canon(lang, canon)
    return {"ok": True, "genre": genre}


# -------------------------------------------------------------------- pages

@router.get("/reader", response_class=HTMLResponse)
def reader_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "reader.html", active="reader")


# -------------------------------------------------------------------- shelf

@router.get("/api/reader/shelf")
def shelf(lang: str = Depends(render.lang_param), user: int = 1):
    canon = _canon(lang)
    with session_scope() as s:
        mine = s.execute(select(Content).where(
            Content.language == lang, Content.kind == "reader",
            Content.flagged == False)  # noqa: E712
            .order_by(Content.id)).scalars().all()
        weaver = content_pool.query(s, "weaver_story", lang, limit=10)
        stories: dict[str, list[Content]] = {}
        for c in mine:
            # pre-v6 rows have no story_id: each is its own one-chapter story
            stories.setdefault(c.story_id or f"legacy:{c.id}", []).append(c)
        positions = {c.id: (get_state(s, f"reading_pos:{user}:{c.id}") or {})
                     for c in mine}
        weaver_entries = [{"story_id": "", "content_id": w.id, "kind": "weaver",
                           "title": w.text[:24] + "…", "chapter": None,
                           "chapter_count": 1, "has_next": False, "position": 0,
                           "known_rate": None,
                           "created": w.created.strftime("%Y-%m-%d")}
                          for w in weaver]
    versions: dict[str, list[dict]] = {}
    continue_reading = []
    for sid, rows in stories.items():
        rows.sort(key=lambda r: ((r.envelope.get("meta") or {})
                                 .get("reader", {}).get("chapter", 1), r.id))
        latest = rows[-1]
        meta = (latest.envelope.get("meta") or {}).get("reader") or {}
        entry = {"story_id": sid, "content_id": latest.id, "kind": "story",
                 "title": meta.get("story_title") or meta.get("chapter_title")
                          or meta.get("title", ""),
                 "chapter": meta.get("chapter", 1), "chapter_count": len(rows),
                 # pre-v6 rows have no story_id to chain from — no continue
                 "has_next": bool(meta.get("has_next"))
                 and not sid.startswith("legacy:"),
                 "position": positions.get(latest.id, {}).get("page", 0),
                 "known_rate": (latest.difficulty_meta or {}).get("known_rate"),
                 "created": latest.created.strftime("%Y-%m-%d")}
        if latest.retelling_of:
            versions.setdefault(latest.retelling_of, []).append(entry)
        continue_reading.append(entry)
    for g in canon.get("genres", []):
        for w in g.get("works", []):
            w["versions"] = versions.get(w["id"], [])
    continue_reading += weaver_entries
    continue_reading.sort(key=lambda e: e["created"], reverse=True)
    return {"genres": canon.get("genres", []),
            "continue_reading": continue_reading,
            "canon_failed": not canon.get("genres")
            and canon.get("generated") is False}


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
    key = f"retell_job:{user}:{work_id or topic or 'original'}"
    with session_scope() as s:
        set_state(s, key, {"status": "working"})

    def worker():
        from app.engine import generators
        try:
            cid = generators.gen_reader_chapter(
                lang, user,
                retelling_of="" if original else work_id,
                work_title=title, topic=topic, intensive=intensive,
                story_title=title)
            with session_scope() as s:
                set_state(s, key, {"status": "done", "content_id": cid}
                          if cid else {"status": "failed"})
        except Exception as e:
            with session_scope() as s:
                set_state(s, key, {"status": "failed", "detail": str(e)[:120]})

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "job": key}


@router.post("/api/reader/continue")
async def continue_story(req: Request):
    """The next chapter of an existing story: prior chapters feed the
    planning step so the model continues coherently."""
    b = await req.json()
    lang, user = languages.req_lang(b), b.get("user", 1)
    with session_scope() as s:
        prev = s.get(Content, b["content_id"])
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
    key = f"retell_job:{user}:{story_id}"
    with session_scope() as s:
        set_state(s, key, {"status": "working"})

    def worker():
        from app.engine import generators
        try:
            cid = generators.gen_reader_chapter(
                lang, user, retelling_of=retelling_of, work_title=story_title,
                topic=topic, intensive=intensive, chapter=next_chapter,
                story_id=story_id, story_title=story_title,
                prior_chapters=prior)
            with session_scope() as s:
                set_state(s, key, {"status": "done", "content_id": cid}
                          if cid else {"status": "failed"})
        except Exception as e:
            with session_scope() as s:
                set_state(s, key, {"status": "failed", "detail": str(e)[:120]})

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "job": key}


@router.get("/api/reader/job")
def job(key: str):
    with session_scope() as s:
        return get_state(s, key) or {"status": "unknown"}


# ------------------------------------------------------------------ reading

@router.get("/api/reader/read/{content_id}")
def read(content_id: int, user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        c = s.get(Content, content_id)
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
                          item_id=lex_id, channel="read_kanji_ctx",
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
        c = s.get(Content, b["content_id"])
        if c:
            c.flagged = True
    return {"ok": True,
            "message": "Dropped. Good call — life's too short for boring books."}


@router.post("/api/reader/report")
async def report(req: Request):
    b = await req.json()
    with session_scope() as s:
        c = s.get(Content, b["content_id"])
        if c:
            c.flagged = True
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
