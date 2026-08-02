"""The language question, for THIS learner.

Which language is active, what the learner's own language is called, what
their teacher's name is, and how to fill in a language nobody stated. Every
answer here needs the database, which is exactly what separates it from
`platform/language_registry.py` — the static facts about a language live
there, below the engine, where generation can reach them.

**This is the one file allowed to name a fallback language** (rail
invariant 3), and `tests/test_hygiene.py` enforces that everywhere else.
"""
from __future__ import annotations

from sqlalchemy.orm import Session as OrmSession

from app.platform.language_registry import autonym, name_en


def native_name(s: OrmSession, user: int = 1) -> str:
    """English name of the student's NATIVE language, for prompt injection.
    The single answer: three rooms had drifting copies of this table."""
    from app.services import profiles
    return name_en(profiles.native_language(s, user))


# ------------------------------------------------------- active language
def started_languages(s: OrmSession, user: int = 1) -> list[dict]:
    """Languages with a live (non-archived, onboarded) profile."""
    from app.services import profiles
    return [{"code": p.language,
             "name": autonym(p.language),
             "name_en": name_en(p.language),
             "placed": p.placed, "stage": p.wing_stage or ""}
            for p in profiles.started(s, user)]


def active_language(s: OrmSession, user: int = 1) -> str:
    """The user's chosen language, validated against live profiles."""
    from app.services import profiles
    u = profiles.user(s, user)
    profs = started_languages(s, user)
    pick = (u.settings or {}).get("active_language") if u else None
    if pick in {p["code"] for p in profs}:
        return pick
    # fall back to any placed profile, then any live profile, then ja
    placed = [p for p in profs if p["placed"]]
    if placed:
        return placed[0]["code"]
    if profs:
        return profs[0]["code"]
    return "ja"


def teacher_name(s: OrmSession, lang: str) -> str:
    """The teacher's name for this language, from its `Language` row.

    Japanese has ジョージ先生. Languages Aaron hasn't named yet fall back to a
    neutral word rather than a Japanese honorific — naming them is his call
    (TOUR item), and 先生 for a Korean teacher is the same lie as `lang="ja"`.
    """
    from app.services import profiles
    row = profiles.language_row(s, lang)
    return ((row.settings or {}).get("teacher_name") if row else "") or "Teacher"


def resolve(lang: str, user: int = 1, s: OrmSession | None = None) -> str:
    """Fill in an unstated language with the user's active one.

    THE replacement for `lang: str = "ja"`. A route that hardcoded "ja" was
    only ever correct because the client always sends `lang`; the day it
    didn't, a Korean learner got Japanese. Pass the session if you already
    hold one — this opens its own otherwise, which is fine on the rare path
    where the caller genuinely omitted the language.
    """
    if lang:
        return lang
    if s is not None:
        return active_language(s, user)
    from app.core.db import session_scope
    with session_scope() as own:
        return active_language(own, user)


def req_lang(body: dict, s: OrmSession | None = None) -> str:
    """`resolve` for a POST body — accepts either key the clients use."""
    stated = body.get("lang") or body.get("language") or ""
    try:
        user = int(body.get("user", 1) or 1)
    except (TypeError, ValueError):
        user = 1
    return resolve(stated, user, s)


def set_active(s: OrmSession, user: int, lang: str):
    from sqlalchemy.orm.attributes import flag_modified
    from app.services import profiles
    u = profiles.user(s, user)
    if u is None:
        return
    merged = dict(u.settings or {})
    merged["active_language"] = lang
    u.settings = merged
    flag_modified(u, "settings")
