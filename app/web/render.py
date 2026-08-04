"""Shared Jinja environment + nav builder (one shell, states per wing X1)."""
from __future__ import annotations

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import ChoiceLoader, FileSystemLoader
from sqlalchemy.orm import Session as OrmSession

from app.core import config

_MODULES_DIR = config.REPO_ROOT / "modules"
_TEMPLATE_DIR = config.REPO_ROOT / "app" / "web" / "templates"

templates = Jinja2Templates(directory=str(_TEMPLATE_DIR))
# A module brings its own templates and they are found by plain name, so
# `render.page(..., "reader.html")` works whether the room lives in core or
# in `modules/reader/`. **Core is searched first on purpose** — a module
# adds screens, it must not silently shadow `base.html`.
templates.env.loader = ChoiceLoader(
    [FileSystemLoader(str(_TEMPLATE_DIR))]
    + [FileSystemLoader(str(d))
       for d in sorted(_MODULES_DIR.glob("*/templates"))])

# Cache-buster: static URLs carry the newest file mtime, so every deploy of
# app.css/js invalidates WebView2's (aggressive) HTTP cache. Without this the
# window keeps running last week's JavaScript after an update. **Module
# static counts** — a module left out of this scan ships its fixes to a
# cache that never expires.
_STATIC_DIRS = [config.REPO_ROOT / "app" / "web" / "static",
                *sorted(_MODULES_DIR.glob("*/static"))]
STATIC_VERSION = str(int(max(
    (p.stat().st_mtime for d in _STATIC_DIRS for p in d.glob("*")),
    default=0)))
templates.env.globals["static_v"] = STATIC_VERSION

# A module that adds to a SHARED surface — the popover, the toast layer —
# ships `static/client.js` (and optionally `client.css`), and `base.html`
# loads them on every page after core's. By convention, not by declaration:
# discovery is by name here exactly as it is for manifests, templates and
# prompts, so core still holds no list of modules. lang-ja's is the Kanji
# Genesis view that used to live inside `word_services.js`.
MODULE_CLIENT = [
    f"/modules/{p.parent.parent.name}/static/{p.name}"
    for suffix in ("client.js", "client.css")
    for p in sorted(_MODULES_DIR.glob(f"*/static/{suffix}"))]
templates.env.globals["module_client"] = MODULE_CLIENT

def lang_param(lang: str = "", user: int = 1) -> str:
    """THE language query parameter for every API route.

    Use as `lang: str = Depends(render.lang_param)`. It replaced the
    hardcoded Japanese default, which was only ever right because the JS
    always sends `lang` — the page routes (/games, /daily-set, /dev) send
    none at all, and so rendered Japanese for a Korean learner.
    """
    from app.services import languages
    return languages.resolve(lang, user)


def get_profile(s: OrmSession, user: int = 1, language: str = ""):
    """The live profile, with the language resolved first — the one call
    every page makes. `services/profiles.py` owns the query."""
    from app.services import languages, profiles
    return profiles.active(s, user, languages.resolve(language, user, s))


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
    from app.platform import language_registry
    from app.services import languages
    if not language:
        language = languages.active_language(s, user)
    ctx.setdefault("nav", build_nav(s, user, language, active))
    ctx.setdefault("lang", language)
    ctx.setdefault("lang_features", language_registry.features(language))
    ctx.setdefault("lang_name", language_registry.name_en(language))
    ctx.setdefault("autonym", language_registry.autonym(language))
    ctx.setdefault("started_langs", languages.started_languages(s, user))
    ctx.setdefault("teacher_name", languages.teacher_name(s, language))
    return templates.TemplateResponse(req, template, ctx)
