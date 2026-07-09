"""Extensive listening — pool stories as audio, speeds 0.8/1.0/1.2 (client
playbackRate — no extra TTS cost). Optional single end question, skippable;
taking it upgrades evidence quality (ledger)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import evidence
from app.core.db import session_scope
from app.core.models import Content
from app.engine import rulebook
from app.services import providers
from app.web import render

router = APIRouter()


@router.get("/listening", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "listening.html",
                           active="extensive_listening")


@router.get("/api/listening/queue")
def queue(lang: str = "ja"):
    with session_scope() as s:
        rows = s.execute(select(Content).where(
            Content.language == lang,
            Content.kind.in_(("reader", "weaver_story", "eavesdrop")),
            Content.flagged == False)  # noqa: E712
            .order_by(Content.id.desc()).limit(15)).scalars().all()
        return {"episodes": [{
            "content_id": c.id, "kind": c.kind, "text": c.text,
            "title": ((c.envelope.get("meta") or {}).get("reader") or {}).get(
                "title", c.text[:20] + "…")} for c in rows]}


@router.post("/api/listening/finished")
async def finished(req: Request):
    """Listened through: hear-channel exposure for the piece's words —
    upgraded to understood if the end question was taken and passed."""
    b = await req.json()
    user, lang = b.get("user", 1), b.get("lang", "ja")
    understood = b.get("understood")  # None = skipped question
    with session_scope() as s:
        c = s.get(Content, b["content_id"])
        if c is None:
            return {"error": "not found"}
        for tok in c.envelope.get("tokens", [])[:80]:
            if tok.get("lexeme_id") and rulebook.is_content_word(tok):
                if understood is True:
                    sig, strength = "listen_understood", 1.0
                elif understood is False:
                    sig, strength = "exposure", 0.5
                else:
                    sig, strength = "exposure", 0.8
                evidence.post(s, user=user, language=lang, item_type="lexeme",
                              item_id=tok["lexeme_id"], channel="hear",
                              signal=sig, strength=strength,
                              activity="listening",
                              context_ref=f"content:{c.id}")
    return {"ok": True}


@router.get("/api/listening/question/{content_id}")
def question(content_id: int, lang: str = "ja"):
    """One optional comprehension question (generated, cached in meta)."""
    with session_scope() as s:
        c = s.get(Content, content_id)
        if c is None:
            return {"error": "not found"}
        meta = dict(c.envelope.get("meta") or {})
        if meta.get("listen_q"):
            return meta["listen_q"]
        text = c.text
    try:
        raw = providers.deepseek_chat([{"role": "user", "content":
            "One simple multiple-choice comprehension question (in easy "
            "Japanese) about this text, 3 options, exactly one correct. "
            'Reply JSON {"q": "...", "options": ["..."], "answer": <idx>}. '
            f"TEXT: {text[:800]}"}],
            json_mode=True, temperature=0.4, max_tokens=400)["text"]
        q = json.loads(raw)
    except Exception:
        return {"error": "unavailable"}
    with session_scope() as s:
        from sqlalchemy.orm.attributes import flag_modified
        c = s.get(Content, content_id)
        env = dict(c.envelope)
        env["meta"] = dict(env.get("meta") or {})
        env["meta"]["listen_q"] = q
        c.envelope = env
        flag_modified(c, "envelope")
    return q
