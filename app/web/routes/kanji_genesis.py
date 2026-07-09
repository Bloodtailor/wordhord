"""Kanji Genesis — characters taken apart and named by YOU. Rolling
Component Congress (+ optional founding session at unlock); component name
candidates are original proposals only — no Heisig names verbatim (ledger:
derivative-work hygiene)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select

from app.core import estimator, evidence
from app.core.db import session_scope
from app.core.models import Component, Kanji, KnowledgeState, Lexeme, LexemeKanji
from app.engine import envelope as eng_envelope
from app.services import providers
from app.web import render

router = APIRouter()


@router.get("/kanji", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "kanji.html", active="kanji_genesis")


@router.get("/api/kanji/list")
def list_kanji(lang: str = "ja", user: int = 1):
    """Kanji from the student's own words, most-seen first."""
    with session_scope() as s:
        rows = s.execute(
            select(LexemeKanji.char, func.count())
            .join(Lexeme, Lexeme.id == LexemeKanji.lexeme)
            .where(Lexeme.language == lang)
            .group_by(LexemeKanji.char)
            .order_by(func.count().desc()).limit(60)).all()
        out = []
        for char, n in rows:
            k = s.execute(select(Kanji).where(Kanji.char == char)).scalars().first()
            out.append({"char": char, "in_words": n,
                        "meanings": (k.core_meanings if k else []) or [],
                        "components": (k.components if k else []) or []})
        congress = s.execute(select(Component)
                             .order_by(Component.ratified_name.isnot(None))
                             .limit(20)).scalars().all()
        return {"kanji": out, "congress": [
            {"id": c.id, "glyph": c.glyph, "ratified": c.ratified_name,
             "candidates": c.candidates or []} for c in congress]}


@router.post("/api/kanji/study/{char}")
async def study(char: str, req: Request):
    """Fill in a kanji's story: meanings + components + candidate names
    (original proposals) — generated once, then ratified by the student."""
    b = await req.json()
    lang, user = b.get("lang", "ja"), b.get("user", 1)
    with session_scope() as s:
        k = s.execute(select(Kanji).where(Kanji.char == char)).scalars().first()
        if k and k.core_meanings and k.components:
            comps = k.components
            meanings = k.core_meanings
        else:
            comps = meanings = None
    if comps is None:
        try:
            raw = providers.deepseek_chat([{"role": "user", "content":
                f"Decompose the kanji 「{char}」 for a learner. Reply JSON: "
                '{"meanings": ["<2-3 core meanings, EN>"], '
                '"components": [{"glyph": "<component>", "role": "<semantic|phonetic>", '
                '"name_candidates": ["<2 ORIGINAL vivid names you invent — never '
                'existing textbook names>"]}], '
                '"story": "<one ORIGINAL 1-2 line mnemonic image using those names>", '
                '"stroke_note": "<one line on stroke order>"}'}],
                json_mode=True, temperature=0.9, max_tokens=800)["text"]
            data = eng_envelope.parse_llm_json(raw)
        except Exception:
            return {"error": "generation failed"}
        meanings = data.get("meanings", [])
        comps = data.get("components", [])
        with session_scope() as s:
            k = s.execute(select(Kanji).where(Kanji.char == char)).scalars().first()
            if k is None:
                k = Kanji(char=char)
                s.add(k)
            k.core_meanings = meanings
            k.components = comps
            for c in comps:
                row = s.execute(select(Component).where(
                    Component.glyph == c.get("glyph", ""))).scalars().first()
                if row is None and c.get("glyph"):
                    s.add(Component(glyph=c["glyph"],
                                    candidates=[{"name": n, "author": "app"}
                                                for n in c.get("name_candidates", [])]))
        with session_scope() as s:
            evidence.post(s, user=user, language=lang, item_type="kanji",
                          item_id=_kanji_id(s, char), channel="read_kanji_alone",
                          signal="exposure", activity="kanji_genesis")
        return {"char": char, "meanings": meanings, "components": comps,
                "story": data.get("story", ""),
                "stroke_note": data.get("stroke_note", "")}
    return {"char": char, "meanings": meanings, "components": comps,
            "story": "", "stroke_note": ""}


def _kanji_id(s, char: str) -> int:
    k = s.execute(select(Kanji).where(Kanji.char == char)).scalars().first()
    return k.id if k else 0


@router.post("/api/kanji/ratify")
async def ratify(req: Request):
    """The Congress ratifies a component's name — the student's word is law."""
    b = await req.json()
    with session_scope() as s:
        c = s.get(Component, b["component_id"])
        if c:
            name = (b.get("name") or "").strip()[:80]
            c.ratified_name = name
            cands = list(c.candidates or [])
            if name and not any(x.get("name") == name for x in cands):
                cands.append({"name": name, "author": "student"})
                c.candidates = cands
    return {"ok": True}
