"""Shared Jinja environment + nav builder (one shell, states per wing X1)."""
from __future__ import annotations

from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core import config
from app.core.models import Profile

templates = Jinja2Templates(directory=str(
    config.REPO_ROOT / "app" / "web" / "templates"))

# Cache-buster: static URLs carry the newest file mtime, so every deploy of
# app.css/js invalidates WebView2's (aggressive) HTTP cache. Without this the
# window keeps running last week's JavaScript after an update.
_STATIC_DIR = config.REPO_ROOT / "app" / "web" / "static"
STATIC_VERSION = str(int(max(
    (p.stat().st_mtime for p in _STATIC_DIR.glob("*")), default=0)))
templates.env.globals["static_v"] = STATIC_VERSION

FEATURE_LABELS = {
    "atlas": ("🗺 Atlas", "/atlas"),
    "flashcards": ("🗂 Flashcards", "/flashcards"),
    "black_book": ("📓 Black Book", "/black-book"),
    "cloze": ("✏️ Cloze", "/drills/cloze"),
    "reorder": ("🔀 Reorder", "/drills/reorder"),
    "stranger": ("🕵️ Spot the Stranger", "/drills/stranger"),
    "dictation": ("🤝 Advice Line", "/drills/dictation"),
    "reader": ("📖 Reader", "/reader"),
    "extensive_listening": ("🎧 Listening", "/listening"),
    "kanji_genesis": ("㊙️ Kanji Genesis", "/kanji"),
    "dojo": ("🥋 Shadowing Dojo", "/dojo"),
    "pimsleur": ("📻 Audio Sessions", "/pimsleur"),
    "eavesdropper": ("🍜 Eavesdropper", "/eavesdropper"),
    "islands": ("🏝 Islands", "/islands"),
    "journal": ("📔 Journal", "/journal"),
    "roleplay": ("🎭 Roleplay", "/roleplay"),
    "bidirectional": ("↔️ Translation", "/bidirectional"),
    "goldlist": ("✒️ Goldlist", "/goldlist"),
    "daily_set": ("📅 Daily Set", "/daily-set"),
    "pitch": ("🎵 Pitch", "/pitch"),
}


def lang_param(lang: str = "", user: int = 1) -> str:
    """THE language query parameter for every API route.

    Use as `lang: str = Depends(render.lang_param)`. It replaced the
    hardcoded Japanese default, which was only ever right because the JS
    always sends `lang` — the page routes (/games, /daily-set, /dev) send
    none at all, and so rendered Japanese for a Korean learner.
    """
    from app.services import languages
    return languages.resolve(lang, user)


def get_profile(s: OrmSession, user: int = 1, language: str = "") -> Profile | None:
    from app.services import languages
    language = languages.resolve(language, user, s)
    return s.execute(select(Profile).where(
        Profile.user == user, Profile.language == language,
        Profile.archived == False)).scalars().first()  # noqa: E712


def build_nav(s: OrmSession, user: int, language: str, active: str = "") -> list[dict]:
    """Deliberately minimal (Aaron, 2026-07-13): every activity is reached
    THROUGH the Home dashboard so status is always seen on the way in. The
    exceptions that live in the sidebar: Chat (the main thing) and the
    Atlas (the map — always viewable, moved out of the unlock tree).
    Wing students get Basics Chat under the same label."""
    prof = get_profile(s, user, language)
    in_wing = bool(prof and prof.wing_stage == "wing")
    return [
        {"label": "🏠 Home", "href": "/", "active": active == "home"},
        {"label": "💬 Chat",
         "href": "/basics-chat" if in_wing else "/chat",
         "active": active in ("chat", "basics_chat")},
        {"label": "🗺 Atlas", "href": "/atlas", "active": active == "atlas"},
        {"label": "⚙️ Settings", "href": "/settings",
         "active": active == "settings"},
    ]


def page(req: Request, s: OrmSession, template: str, active: str = "",
         user: int = 1, language: str | None = None, **ctx):
    if not language:
        from app.services import languages
        language = languages.active_language(s, user)
    ctx.setdefault("nav", build_nav(s, user, language, active))
    ctx.setdefault("lang", language)
    from app.services import languages as _l
    ctx.setdefault("lang_features", _l.features(language))
    ctx.setdefault("started_langs", _l.started_languages(s, user))
    ctx.setdefault("teacher_name", _l.teacher_name(s, language))
    return templates.TemplateResponse(req, template, ctx)
