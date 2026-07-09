"""The Reader — the Canon Shelf: genre rail → famous works → personal +1
retellings (versions keep), plus interest originals. Reading is offline once
shelved; retellings generate on demand with progress shown (~1 min)."""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import config, evidence
from app.core.db import get_state, session_scope, set_state
from app.core.models import Content
from app.services import content_pool
from app.web import render

router = APIRouter()

CANON_PATH = config.REPO_ROOT / "content"


def _canon(lang: str) -> dict:
    p = CANON_PATH / lang / "canon.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"genres": []}


@router.get("/reader", response_class=HTMLResponse)
def reader_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "reader.html", active="reader",
                           intensive=False)


@router.get("/reader/intensive", response_class=HTMLResponse)
def intensive_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "reader.html", active="intensive_reading",
                           intensive=True)


@router.get("/api/reader/shelf")
def shelf(lang: str = "ja", user: int = 1):
    canon = _canon(lang)
    with session_scope() as s:
        mine = s.execute(select(Content).where(
            Content.language == lang, Content.kind == "reader",
            Content.flagged == False)  # noqa: E712
            .order_by(Content.id.desc())).scalars().all()
        weaver = content_pool.query(s, "weaver_story", lang, limit=10)
    versions = {}
    originals = []
    for c in mine:
        meta = (c.envelope.get("meta") or {}).get("reader") or {}
        entry = {"content_id": c.id, "title": meta.get("title", ""),
                 "chapter": meta.get("chapter", 1),
                 "known_rate": (c.difficulty_meta or {}).get("known_rate"),
                 "created": c.created.strftime("%Y-%m-%d")}
        if c.retelling_of:
            versions.setdefault(c.retelling_of, []).append(entry)
        else:
            originals.append(entry)
    for g in canon.get("genres", []):
        for w in g.get("works", []):
            w["versions"] = versions.get(w["id"], [])
    return {"genres": canon.get("genres", []), "originals": originals,
            "weaver_stories": [{"content_id": w.id,
                                "title": w.text[:24] + "…"} for w in weaver]}


@router.post("/api/reader/retell")
async def retell(req: Request):
    """On-demand retelling — the ONE permitted blocking generation
    (progress shown client-side, ~1 min)."""
    b = await req.json()
    lang, user = b.get("lang", "ja"), b.get("user", 1)
    work_id, title = b.get("work_id", ""), b.get("title", "")
    original = bool(b.get("original"))
    topic = b.get("topic", "")
    key = f"retell_job:{user}:{work_id or topic or 'original'}"
    with session_scope() as s:
        set_state(s, key, {"status": "working"})

    def worker():
        from app.engine import generators
        try:
            cid = generators.gen_reader_chapter(
                lang, user,
                retelling_of="" if original else work_id,
                work_title=title, topic=topic)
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


@router.get("/api/reader/read/{content_id}")
def read(content_id: int, user: int = 1, lang: str = "ja"):
    with session_scope() as s:
        c = s.get(Content, content_id)
        if c is None:
            return {"error": "not found"}
        from app.services import words as words_svc
        env = words_svc.decorate_envelope(s, user, dict(c.envelope), lang)
        meta = (env.get("meta") or {}).get("reader") or {}
        pos = get_state(s, f"reading_pos:{user}:{content_id}") or {}
        return {"envelope": env, "title": meta.get("title", ""),
                "text": c.text, "position": pos.get("page", 0),
                "retelling_of": c.retelling_of}


@router.post("/api/reader/page_turn")
async def page_turn(req: Request):
    """Page turn = exposure evidence for the page's content words."""
    b = await req.json()
    user, lang = b.get("user", 1), b.get("lang", "ja")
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
