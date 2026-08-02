"""The Eavesdropping Machine — the reveal ladder: cold → anchors →
transcript → decoder → one honest check. Decoder codex collects decoded
contractions (small, high charm — ledger)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import evidence
from app.core.db import get_state, session_scope, set_state
from app.core.models import GrammarPoint
from app.services import content_pool, languages, tts_cache
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "eavesdropper",
    "title": "Eavesdropper",
    "emoji": "🍜",
    "href": "/eavesdropper",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 300},
    "home": True,
}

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


@router.get("/eavesdropper", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "eavesdropper.html", active="eavesdropper")


@router.get("/api/eavesdrop/list")
def list_drops(lang: str = Depends(render.lang_param), user: int = 1):
    with session_scope() as s:
        rows = content_pool.query(s, "eavesdrop", lang, limit=10)
        codex = get_state(s, f"decoder_codex:{user}:{lang}") or {}
        return {"drops": [{
            "content_id": c.id,
            "title": ((c.envelope.get("meta") or {}).get("eavesdrop") or {})
            .get("title", f"#{c.id}")} for c in rows],
            "codex": list(codex.values())}


@router.post("/api/eavesdrop/make")
async def make(req: Request):
    b = await req.json()
    from app.engine.generators import eavesdrop as gen
    made = gen.generate(languages.req_lang(b), 1, b.get("user", 1))
    return {"ok": made > 0}


@router.get("/api/eavesdrop/{content_id}")
def get_drop(content_id: int, lang: str = Depends(render.lang_param), user: int = 1):
    with session_scope() as s:
        c = content_pool.get(s, content_id)
        if c is None:
            return {"error": "not found"}
        meta = (c.envelope.get("meta") or {}).get("eavesdrop") or {}
    va, vb = _two_voices(lang)
    turns = []
    for t in meta.get("turns", []):
        turns.append({"speaker": t["speaker"], "text": t["text"],
                      "voice": va if t["speaker"] == "A" else vb})
    return {"title": meta.get("title", ""), "turns": turns,
            "anchors": meta.get("anchors", []),
            "contractions": meta.get("contractions", []),
            "check": meta.get("check")}


@router.post("/api/eavesdrop/decode")
async def decode(req: Request):
    """A decode moment: grammar evidence + the codex entry."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    surface, canonical = b.get("surface", ""), b.get("canonical", "")
    with session_scope() as s:
        gp = s.execute(select(GrammarPoint).where(
            GrammarPoint.language == lang,
            GrammarPoint.canonical_id == canonical)).scalars().first()
        if gp is None:
            gp = GrammarPoint(language=lang, canonical_id=canonical,
                              display_name=canonical,
                              register_tags=["casual", "contraction"])
            s.add(gp)
            s.flush()
        evidence.post(s, user=user, language=lang, item_type="grammar",
                      item_id=gp.id, channel="hear", signal="listen_understood",
                      activity="eavesdropper")
        codex = get_state(s, f"decoder_codex:{user}:{lang}") or {}
        codex[surface] = {"surface": surface, "canonical": canonical,
                          "note": b.get("note", "")}
        set_state(s, f"decoder_codex:{user}:{lang}", codex)
    return {"ok": True}


@router.post("/api/eavesdrop/finished")
async def finished(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    rung = b.get("rung", "cold")  # cold|anchors|transcript
    strength = {"cold": 1.0, "anchors": 0.7, "transcript": 0.4}.get(rung, 0.4)
    with session_scope() as s:
        c = content_pool.get(s, b["content_id"])
        if c:
            from app.engine import rulebook
            for tok in c.envelope.get("tokens", [])[:60]:
                if tok.get("lexeme_id") and rulebook.is_content_word(tok):
                    evidence.post(s, user=user, language=lang,
                                  item_type="lexeme", item_id=tok["lexeme_id"],
                                  channel="hear", signal="listen_understood",
                                  strength=strength, activity="eavesdropper",
                                  context_ref=f"content:{c.id}")
    return {"ok": True}
