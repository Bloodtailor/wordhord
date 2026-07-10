"""Shared Jinja environment + nav builder (one shell, states per wing X1)."""
from __future__ import annotations

from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core import config
from app.core.models import Profile
from app.services import unlocks

templates = Jinja2Templates(directory=str(
    config.REPO_ROOT / "app" / "web" / "templates"))

FEATURE_LABELS = {
    "flashcards": ("🗂 Flashcards", "/flashcards"),
    "black_book": ("📓 Black Book", "/black-book"),
    "cloze": ("✏️ Cloze", "/drills/cloze"),
    "reorder": ("🔀 Reorder", "/drills/reorder"),
    "stranger": ("🕵️ Spot the Stranger", "/drills/stranger"),
    "dictation": ("👂 Dictation", "/drills/dictation"),
    "reader": ("📖 Reader", "/reader"),
    "intensive_reading": ("🔬 Intensive Reading", "/reader/intensive"),
    "karaoke": ("🎤 Karaoke", "/karaoke"),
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


def get_profile(s: OrmSession, user: int = 1, language: str = "ja") -> Profile | None:
    return s.execute(select(Profile).where(
        Profile.user == user, Profile.language == language,
        Profile.archived == False)).scalars().first()  # noqa: E712


def build_nav(s: OrmSession, user: int, language: str, active: str = "") -> list[dict]:
    prof = get_profile(s, user, language)
    nav: list[dict] = [{"label": "🏠 Home", "href": "/", "active": active == "home"}]
    if prof and prof.wing_stage in ("wing", "graduated"):
        nav.append({"section": "The Basics"})
        nav.append({"label": "🌱 Script Garden", "href": "/garden", "active": active == "garden"})
        nav.append({"label": "💬 Basics Chat", "href": "/basics-chat", "active": active == "basics_chat"})
        nav.append({"label": "🎪 Games", "href": "/games", "active": active == "games"})
    nav.append({"section": "Rooms"})
    if not prof or prof.wing_stage != "wing":
        nav.append({"label": "💬 Chat", "href": "/chat", "active": active == "chat"})
    nav.append({"label": "🗺 Atlas", "href": "/atlas", "active": active == "atlas"})
    state = unlocks.unlocked(s, user, language)
    for feature, (label, href) in FEATURE_LABELS.items():
        if state.get(feature):
            nav.append({"label": label, "href": href,
                        "active": active == feature})
    nav.append({"section": "·"})
    nav.append({"label": "⚙️ Settings", "href": "/settings", "active": active == "settings"})
    return nav


def page(req: Request, s: OrmSession, template: str, active: str = "",
         user: int = 1, language: str = "ja", **ctx):
    ctx.setdefault("nav", build_nav(s, user, language, active))
    ctx.setdefault("lang", language)
    return templates.TemplateResponse(req, template, ctx)
