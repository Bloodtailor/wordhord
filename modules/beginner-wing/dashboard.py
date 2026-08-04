"""The wing dashboard — Home's Basics view, served by the module that owns
it. Home renders a mount point and fetches `/api/wing/home`; this returns
the rendered fragment (greeting, stepper, suggestion, graduation meters,
the rooms grid). Delete the folder and Home's Basics view degrades to
Basics Chat alone — no dead tile, no dead meter.

GRADUATION lives here because the thresholds are the wing's own
preconditions for opening the main app (the same reasoning as A2 for
unlock thresholds); core still owns the ceremony itself
(`/api/home/graduate` flips `wing_stage`, which is a Profile column).
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from app.core import estimator
from app.core.db import get_state, session_scope
from app.platform import language_content, language_registry
from app.services import script_service
from app.web import render

from .games import GAMES

router = APIRouter()

# Graduation triggers (ALL tunable — sponsor: multiple signals)
GRADUATION = {
    "garden_coverage": 0.8,   # script coverage from the Garden
    "words": 50,              # familiar+ words (the seed hoard)
    "tl_share": 0.75,         # teacher's target-language share in Basics Chat
    "typed_share": 0.25,      # student self-typed replies share
}


def _garden_coverage(s, user, lang) -> float:
    """Coverage of the FIRST script group (hiragana for ja) — trigger #1."""
    try:
        first = script_service.ensure_script(lang)["groups"][0]["symbols"]
    except Exception:
        return 0.0
    ids = {sym["id"] for sym in first}
    rows = estimator.item_ids_with_status(
        s, user, lang, ("familiar", "mastered"), item_type="symbol")
    known = len(rows & ids)
    return min(1.0, known / max(1, len(ids)))


def _greeting(coverage, fam) -> str:
    if fam >= 20:
        return f"Welcome back. {fam} words and growing."
    if coverage > 0.1:
        return "Welcome back. Your sounds are getting stronger."
    return "Welcome. Everything starts small."


def _suggestion(s, user, lang, coverage, snap, today) -> tuple[str, dict]:
    """The no-LLM cascade, with a human reason attached."""
    weather_qs = (language_content.load_json(lang, "wing", "weather.json")
                  or {}).get("questions") or []
    weather_today = (get_state(s, f"weather:{user}:{lang}") or {}).get(today) or {}
    weather_done = not weather_qs or len(weather_today) >= len(weather_qs)
    if coverage < 0.3:
        return "garden", {"emoji": "🌱", "name": "Script Garden",
                          "href": "/garden",
                          "why": "Learn to read the sounds first — a few "
                                 "minutes here makes every game and chat "
                                 "easier."}
    if snap.get("basics_last_day") != today:
        return "basics_chat", {"emoji": "💬", "name": "Basics Chat",
                               "href": "/basics-chat",
                               "why": "You haven't talked with your teacher "
                                      "today — conversation is where words "
                                      "become yours."}
    if not weather_done:
        return "weather", {"emoji": "⛅", "name": "Weather Report",
                           "href": "/games/weather",
                           "why": "One tiny true question about today — the "
                                  "smallest possible win."}
    return "safari", {"emoji": "🦁", "name": "Sound Safari",
                      "href": "/games/safari",
                      "why": "Meet a few new words by sound and picture."}


@router.get("/api/wing/home", response_class=HTMLResponse)
def wing_home(user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        prof = render.get_profile(s, user, lang)
        graduated = bool(prof and prof.wing_stage == "graduated")
        fam = estimator.familiar_plus_count(s, user, lang)
        coverage = _garden_coverage(s, user, lang)
        snap = (prof.trigger_snapshot or {}) if prof else {}
        today = dt.date.today().isoformat()
        suggested, suggest_card = _suggestion(s, user, lang, coverage, snap,
                                              today)
    tl_share = snap.get("tl_share", 0.0)
    typed_share = snap.get("typed_share", 0.0)
    g = GRADUATION
    autonym = language_registry.autonym(lang)
    name_en = language_registry.name_en(lang)
    bars = [
        {"label": "sounds you can read", "value": coverage / g["garden_coverage"],
         "now": f"{round(coverage * 100)}%", "goal": f"{round(g['garden_coverage'] * 100)}%",
         "how": "Script Garden lessons", "href": "/garden"},
        {"label": "words you know", "value": fam / g["words"],
         "now": str(fam), "goal": str(g["words"]),
         "how": "games and Basics Chat", "href": "/games"},
        {"label": f"teacher speaks {autonym}", "value": tl_share / g["tl_share"],
         "now": f"{round(tl_share * 100)}%", "goal": f"{round(g['tl_share'] * 100)}%",
         "how": "keep talking — the teacher shifts as you grow", "href": "/basics-chat"},
        {"label": f"you reply in {name_en}", "value": typed_share / g["typed_share"],
         "now": f"{round(typed_share * 100)}%", "goal": f"{round(g['typed_share'] * 100)}%",
         "how": "type answers yourself in Basics Chat (chips count less)",
         "href": "/basics-chat"},
    ]
    for b in bars:
        b["value"] = min(1.0, round(b["value"], 2))
    ready = all(b["value"] >= 1.0 for b in bars)
    games = [{"id": gid, "emoji": emoji, "name": name, "blurb": blurb}
             for gid, (emoji, name, blurb, _min) in GAMES.items()]
    # self-serve door (X3): enabled after a P1-equivalent script check
    door_enabled = coverage >= 0.25 or \
        bool(prof and prof.cefr_seed not in ("", "A0"))
    html = render.templates.env.get_template("wing_dashboard_body.html").render(
        graduated=graduated, greeting=_greeting(coverage, fam),
        garden_pct=round(coverage * 100), words_known=fam, bars=bars,
        grad_ready=ready, door_enabled=door_enabled, suggested=suggested,
        suggest_card=suggest_card, games=games, lang_name=name_en)
    return HTMLResponse(html)
