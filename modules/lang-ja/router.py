"""Kanji Genesis — the kanji/radicals wing (JAPANESE ONLY: every endpoint
here guards on the language). Characters taken apart and named by YOU;
component name candidates are original proposals only — no Heisig names
verbatim (ledger: derivative-work hygiene).

The wing: Atlas-style tables of kanji and components by status, saved
mnemonics with a stale flag when a component was renamed, the component
flashcard deck, and 🎓 ask for any character."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core.db import session_scope
from app.services import cards, languages, lexicon
from app.web import render

from .kanji import characters as kanji_characters
from .kanji import components as kanji_components
from .kanji import study as kanji_study
from .manifest import MANIFEST as _MANIFEST
from .models import Component, Kanji

router = APIRouter()

# The room's declaration lives in `manifest.py` beside the language's, so
# this folder has ONE place that says what it provides.
LANGUAGE = next(m["language"] for m in _MANIFEST if m["kind"] == "language")


def _ja_only(lang: str) -> dict | None:
    """Genesis is about kanji; there is nothing to show for another
    language. This is not core branching on a language — the room IS the
    language module, and the check is what keeps a stale `?lang=` from
    rendering one learner's kanji under another's profile."""
    if lang != LANGUAGE:
        return {"error": "Kanji Genesis is a Japanese thing — "
                         "switch to 日本語 to use it."}
    return None


@router.get("/kanji", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "kanji.html", active="kanji_genesis")


@router.get("/api/kanji/wing")
def wing(lang: str = Depends(render.lang_param), user: int = 1):
    return _ja_only(lang) or kanji_study.wing(lang, user)


@router.post("/api/kanji/breakdown")
async def breakdown(req: Request):
    """Per-kanji view for the popover ('learn this ▸ the kanji') and the
    wing detail: readings, meanings, components with the student's names,
    the story. Generates once for unseen characters."""
    b = await req.json()
    lang, user = languages.req_lang(b), b.get("user", 1)
    guard = _ja_only(lang)
    if guard:
        return guard
    word = (b.get("word") or "").strip()
    if not word and b.get("lexeme_id"):
        with session_scope() as s:
            lx = lexicon.get(s, int(b["lexeme_id"]))
            word = lx.lemma if lx else ""
    chars = kanji_characters.kanji_chars(word)
    if not chars:
        return {"error": "no kanji here"}
    data = kanji_characters.ensure_kanji_data(chars, lang, user)
    return {"word": word, "kanji": [data[c] for c in chars if c in data]}


@router.post("/api/kanji/learn")
async def learn(req: Request):
    b = await req.json()
    lang = languages.req_lang(b)
    return _ja_only(lang) or kanji_study.learn_kanji(
        b.get("user", 1), lang, (b.get("char") or "").strip()[:1])


@router.post("/api/kanji/combo_card")
async def combo(req: Request):
    b = await req.json()
    lang = languages.req_lang(b)
    return _ja_only(lang) or kanji_study.combo_card(
        b.get("user", 1), lang, int(b.get("lexeme_id") or 0))


@router.post("/api/kanji/refresh_story")
async def refresh_story(req: Request):
    b = await req.json()
    lang = languages.req_lang(b)
    return _ja_only(lang) or kanji_characters.refresh_story(
        (b.get("char") or "").strip()[:1], lang, b.get("user", 1))


@router.post("/api/kanji/ratify")
async def ratify(req: Request):
    """The Congress ratifies a component's name — the student's word is
    law; dependent stories go stale, the component's flashcard updates."""
    b = await req.json()
    with session_scope() as s:
        ok = kanji_components.set_component_name(
            s, int(b.get("component_id") or 0), b.get("name") or "",
            user=b.get("user", 1))
    return {"ok": ok}


@router.get("/api/kanji/words")
def kanji_words(char: str = "", lang: str = Depends(render.lang_param), user: int = 1):
    """Words in the hoard that contain this kanji — the detail card's
    'seen in your words' section."""
    guard = _ja_only(lang)
    if guard:
        return guard
    char = char.strip()[:1]
    if not char:
        return {"error": "which kanji?"}
    return {"char": char,
            "words": kanji_study.words_with_kanji(char, lang, user)}


@router.post("/api/kanji/decompose")
async def decompose(req: Request):
    """Dig one level into a component (罙 → 穴 + 木) — generated once,
    cached, and every discovered part is itself diggable."""
    b = await req.json()
    lang = languages.req_lang(b)
    guard = _ja_only(lang)
    if guard:
        return guard
    return kanji_components.decompose_component(b.get("glyph") or "", lang,
                                             user=b.get("user", 1))


@router.post("/api/kanji/component_info")
async def component_info(req: Request):
    """'About this piece' paragraphs for the Congress — generated once
    per component, then read from the stored note."""
    b = await req.json()
    guard = _ja_only(languages.req_lang(b))
    if guard:
        return guard
    glyphs = [str(g).strip()[:2] for g in (b.get("glyphs") or []) if g]
    return {"notes": kanji_components.ensure_component_notes(glyphs)}


@router.get("/api/kanji/component_cards")
def component_cards(lang: str = Depends(render.lang_param), user: int = 1):
    """The component deck — separate from the main flashcards."""
    guard = _ja_only(lang)
    if guard:
        return guard
    with session_scope() as s:
        out = []
        for c in cards.component_due(s, user, lang):
            comp = s.get(Component, c.item_id)
            if comp is None:
                continue
            used_in = [k.char for k in s.execute(select(Kanji)).scalars()
                       if any(x.get("glyph") == comp.glyph
                              for x in (k.components or []))]
            out.append({"id": c.id, "component_id": comp.id,
                        "glyph": comp.glyph, "name": comp.ratified_name,
                        "candidates": comp.candidates or [],
                        "used_in": used_in[:8], "back": c.back})
    return {"due": out}
