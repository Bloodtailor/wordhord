"""Goldlist — longhand lists, 2-week distills. Light self-assessed evidence
only; mastery gates unaffected (ledger)."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import evidence
from app.core.db import session_scope
from app.core.models import GoldList, GoldListEntry
from app.services import frontier, languages
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "goldlist",
    "title": "Goldlist",
    "emoji": "✒️",
    "href": "/goldlist",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 50},
    "home": True,
}


DISTILL_DAYS = 14


@router.get("/goldlist", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "goldlist.html", active="goldlist")


@router.get("/api/goldlist/lists")
def lists(user: int = 1, lang: str = Depends(render.lang_param)):
    now = dt.datetime.now(dt.timezone.utc)
    with session_scope() as s:
        rows = s.execute(select(GoldList).where(
            GoldList.user == user, GoldList.language == lang)
            .order_by(GoldList.id.desc())).scalars().all()
        out = []
        for gl in rows:
            entries = s.execute(select(GoldListEntry).where(
                GoldListEntry.list_id == gl.id)).scalars().all()
            created = gl.created if gl.created.tzinfo else \
                gl.created.replace(tzinfo=dt.timezone.utc)
            age = (now - created).days
            gens: dict[int, list] = {}
            for e in entries:
                gens.setdefault(e.generation, []).append(
                    {"id": e.id, "text": e.text, "gloss": e.gloss,
                     "distilled": e.distilled_to is not None})
            out.append({"id": gl.id, "age_days": age,
                        "ripe": age >= DISTILL_DAYS,
                        "generations": gens})
        # candidates for a new headlist
        cands = frontier.frontier(s, 10, "due", lang, user)
        return {"lists": out,
                "candidates": [{"lexeme_id": c.id, "lemma": c.lemma,
                                "reading": c.lemma_reading} for c in cands]}


@router.post("/api/goldlist/create")
async def create(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    items = b.get("items", [])[:10]
    if not items:
        return {"error": "empty"}
    with session_scope() as s:
        gl = GoldList(user=user, language=lang)
        s.add(gl)
        s.flush()
        for it in items:
            s.add(GoldListEntry(list_id=gl.id, generation=0,
                                text=it.get("text", ""),
                                gloss=it.get("gloss", ""),
                                lexeme=it.get("lexeme_id")))
        return {"ok": True, "id": gl.id}


@router.post("/api/goldlist/distill")
async def distill(req: Request):
    """Keep what stuck (~70% rule is the method's magic; we don't enforce)."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    keep_ids = set(b.get("keep", []))
    with session_scope() as s:
        entries = s.execute(select(GoldListEntry).where(
            GoldListEntry.list_id == b["list_id"],
            GoldListEntry.generation == b.get("generation", 0),
            GoldListEntry.distilled_to.is_(None))).scalars().all()
        next_gen = b.get("generation", 0) + 1
        for e in entries:
            if e.id in keep_ids:
                child = GoldListEntry(list_id=e.list_id, generation=next_gen,
                                      text=e.text, gloss=e.gloss,
                                      lexeme=e.lexeme)
                s.add(child)
                s.flush()
                e.distilled_to = child.id
            else:
                # not kept = the student says it stuck: light self-assessed
                # evidence only, gates unaffected (ledger)
                if e.lexeme:
                    evidence.post(s, user=user, language=lang,
                                  item_type="lexeme", item_id=e.lexeme,
                                  channel="produce",
                                  signal="self_assessed_known",
                                  activity="goldlist")
    return {"ok": True}
