"""Home — ONE shell, two states (ledger X1): wing = games grid + graduation
panel; graduated = the hoard shrine. Session-start cascade lives here.
Celebrations fire here, one at a time, tap-through-or-past."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select

from app.core import config, estimator
from app.core.db import get_state, session_scope
from app.core.models import (BlackBook, Card, Evidence, KnowledgeState,
                             Profile, User)
from app.services import celebrations, languages, spend, unlocks
from app.web import registry, render

router = APIRouter()

MANIFEST = {
    "id": 'home',
    "title": 'Home',
    "emoji": '🏠',
    "href": '/',
    "kind": 'core',
    "wing": 'both',
    "unlock": {},
    "home": False,
}


@router.get("/", response_class=HTMLResponse)
def home(request: Request, user: int = 1, lang: str = ""):
    with session_scope() as s:
        profiles = s.execute(select(Profile).where(
            Profile.user == user, Profile.archived == False,  # noqa: E712
            Profile.onboarded == True)).scalars().all()  # noqa: E712
        if not profiles:
            return RedirectResponse("/onboarding")
        from app.services import languages
        if not lang:
            lang = languages.active_language(s, user)
        # Prefer a PLACED profile — an abandoned half-onboarded language must
        # never wall off a working one (the ko-wedge, redline session 2).
        placed = [p for p in profiles if p.placed]
        prof = (next((p for p in placed if p.language == lang), None)
                or next((p for p in profiles if p.language == lang), None)
                or (placed[0] if placed else profiles[0]))
        lang = prof.language
        if not prof.placed:
            from app.engine import prompts as eng_prompts
            if eng_prompts.pack_exists(lang):
                return RedirectResponse("/placement")  # resume where they left off
            return RedirectResponse("/onboarding")
        pend = [{"id": c.id, "kind": c.kind, "payload": c.payload}
                for c in celebrations.pending(s, user, lang)]
        # both views render on one dashboard (Basics/Hoard toggle) — the
        # default follows wing_stage; graduation flips it, never walls it
        ctx = {"celebrations": pend, "state": prof.wing_stage or "graduated",
               "graduated": prof.wing_stage == "graduated",
               "default_view": "basics" if prof.wing_stage == "wing"
               else "main"}
        ctx.update(_wing_ctx(s, user, lang, prof))
        ctx.update(_hoard_ctx(s, user, lang, prof))
        from app.services import hoard_portrait
        hoard_portrait.maybe_refresh(user, lang)   # fire-and-forget repaint
        return render.page(request, s, "home.html", active="home",
                           user=user, language=lang, **ctx)


def _garden_coverage(s, user, lang) -> float:
    """Coverage of the FIRST script group (hiragana for ja) — trigger #1."""
    from app.services import script_service
    try:
        first = script_service.ensure_script(lang)["groups"][0]["symbols"]
    except Exception:
        return 0.0
    ids = {sym["id"] for sym in first}
    rows = s.execute(select(KnowledgeState.item_id).where(
        KnowledgeState.user == user, KnowledgeState.language == lang,
        KnowledgeState.item_type == "symbol",
        KnowledgeState.channel == estimator.OVERALL,
        KnowledgeState.status.in_(("familiar", "mastered")))).scalars().all()
    known = sum(1 for i in rows if i in ids)
    return min(1.0, known / max(1, len(ids)))


def _wing_ctx(s, user, lang, prof) -> dict:
    fam = estimator.familiar_plus_count(s, user, lang)
    coverage = _garden_coverage(s, user, lang)
    snap = prof.trigger_snapshot or {}
    tl_share = snap.get("tl_share", 0.0)
    typed_share = snap.get("typed_share", 0.0)
    g = config.GRADUATION
    bars = [
        {"label": "sounds you can read", "value": coverage / g["garden_coverage"],
         "now": f"{round(coverage * 100)}%", "goal": f"{round(g['garden_coverage'] * 100)}%",
         "how": "Script Garden lessons", "href": "/garden"},
        {"label": "words you know", "value": fam / g["words"],
         "now": str(fam), "goal": str(g["words"]),
         "how": "games and Basics Chat", "href": "/games"},
        {"label": "teacher speaks 日本語", "value": tl_share / g["tl_share"],
         "now": f"{round(tl_share * 100)}%", "goal": f"{round(g['tl_share'] * 100)}%",
         "how": "keep talking — the teacher shifts as you grow", "href": "/basics-chat"},
        {"label": "you reply in Japanese", "value": typed_share / g["typed_share"],
         "now": f"{round(typed_share * 100)}%", "goal": f"{round(g['typed_share'] * 100)}%",
         "how": "type answers yourself in Basics Chat (chips count less)",
         "href": "/basics-chat"},
    ]
    for b in bars:
        b["value"] = min(1.0, round(b["value"], 2))
    ready = all(b["value"] >= 1.0 for b in bars)
    games = []
    for gid, (emoji, name, blurb, min_words) in config.WING_GAMES.items():
        games.append({"id": gid, "emoji": emoji, "name": name, "blurb": blurb,
                      "locked": fam < min_words,
                      "to_go": max(0, min_words - fam)})
    # suggestion cascade (no LLM) — with a human reason attached
    today = dt.date.today().isoformat()
    weather_today = (get_state(s, f"weather:{user}:{lang}") or {}).get(today) or {}
    weather_done = len(weather_today) >= config.WEATHER_QUESTIONS_PER_DAY
    if coverage < 0.3:
        suggested = "garden"
        suggest_card = {"emoji": "🌱", "name": "Script Garden", "href": "/garden",
                        "why": "Learn to read the sounds first — a few minutes "
                               "here makes every game and chat easier."}
    elif snap.get("basics_last_day") != today:
        suggested = "basics_chat"
        suggest_card = {"emoji": "💬", "name": "Basics Chat", "href": "/basics-chat",
                        "why": "You haven't talked with your teacher today — "
                               "conversation is where words become yours."}
    elif not weather_done:
        suggested = "weather"
        suggest_card = {"emoji": "⛅", "name": "Weather Report",
                        "href": "/games/weather",
                        "why": "One tiny true question about today — the "
                               "smallest possible win."}
    else:
        suggested = "safari"
        suggest_card = {"emoji": "🦁", "name": "Sound Safari",
                        "href": "/games/safari",
                        "why": "Meet a few new words by sound and picture."}
    # self-serve door (X3): enabled after a P1-equivalent script check
    door_enabled = coverage >= 0.25 or (prof.cefr_seed not in ("", "A0"))
    return {"games": games, "bars": bars, "grad_ready": ready,
            "garden_pct": round(coverage * 100), "suggested": suggested,
            "suggest_card": suggest_card,
            "door_enabled": door_enabled, "words_known": fam,
            "greeting": _wing_greeting(coverage, fam)}


def _wing_greeting(coverage, fam) -> str:
    if fam >= 20:
        return f"Welcome back. {fam} words and growing."
    if coverage > 0.1:
        return "Welcome back. Your sounds are getting stronger."
    return "Welcome. Everything starts small."


GRADE_TEST_ROOMS = {"reading": "the Reader",
                    "writing": "drills and the Journal",
                    "listening": "Listening and the Eavesdropper",
                    "speaking": "the Shadowing Dojo"}


def _grade_badges(s, user, lang) -> dict:
    """読/書/聴/話 badges from the learning-profile pass's grades — level +
    an honest hover: where the grade comes from and where to test it."""
    from app.services import memories
    stored = memories.get_grades(s, user, lang)["grades"]
    out = {}
    for skill, room in GRADE_TEST_ROOMS.items():
        g = stored.get(skill) or {}
        if g.get("level"):
            tip = (g.get("note") or "graded from your recent activity") + \
                f" — test it further in {room}"
            out[skill] = {"level": g["level"], "tip": tip}
        else:
            tip = "still calibrating — keep chatting" + \
                ("; speaking is measured in the Shadowing Dojo"
                 if skill == "speaking" else f"; {room} feeds this grade")
            out[skill] = {"level": "…", "tip": tip}
    return out


def _heatmap(s, user, lang) -> dict:
    """Trailing five weeks of activity, from the evidence log (every real
    action posts evidence — the honest 'was I here' record)."""
    today = dt.date.today()
    # the Monday four weeks before this week's Monday: 5 aligned rows
    start = today - dt.timedelta(days=today.weekday() + 28)
    rows = dict(s.execute(select(func.date(Evidence.ts), func.count()).where(
        Evidence.user == user, Evidence.language == lang,
        Evidence.ts >= start).group_by(func.date(Evidence.ts))).all())

    def lvl(n):
        return 0 if n == 0 else 1 if n < 10 else 2 if n < 50 else 3
    weeks = []
    for w in range(5):
        week = []
        for dow in range(7):
            d = start + dt.timedelta(days=w * 7 + dow)
            n = int(rows.get(d.isoformat(), 0))
            week.append({"d": d.isoformat(), "n": n, "lvl": lvl(n),
                         "future": d > today})
        weeks.append(week)
    return {"weeks": weeks}


def _hoard_ctx(s, user, lang, prof) -> dict:
    from app.services import hoard_portrait
    from app.services import words as words_svc
    mastered = estimator.mastered_count(s, user, lang)
    fam = estimator.familiar_plus_count(s, user, lang)
    week_ago = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)
    weekly = s.execute(select(func.count(func.distinct(Evidence.item_id))).where(
        Evidence.user == user, Evidence.language == lang,
        Evidence.ts >= week_ago,
        Evidence.signal.in_(tuple(estimator.PRODUCE_POSITIVE)))).scalar() or 0
    due_cards = s.execute(select(func.count()).select_from(Card).where(
        Card.user == user, Card.language == lang,
        Card.suspended == False,  # noqa: E712
        Card.due <= dt.datetime.now(dt.timezone.utc))).scalar() or 0
    bb_count = s.execute(select(func.count()).select_from(BlackBook).where(
        BlackBook.user == user, BlackBook.language == lang,
        BlackBook.struck_ts.is_(None))).scalar() or 0
    # long absence? Asked of the evidence log — the source of truth for
    # "when was this learner last here" (invariant 1). It used to ask the
    # `session` table, which nothing ever wrote, so the welcome-back line
    # could never appear.
    last = s.execute(select(func.max(Evidence.ts)).where(
        Evidence.user == user, Evidence.language == lang)).scalar()
    # ts is written as UTC and read back naive, so compare against naive UTC
    utc_now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    absent = last is not None and \
        (utc_now - last).days >= config.LONG_ABSENCE_DAYS
    # unlock tree — the rooms that exist, saying what they each need. A
    # deleted room simply isn't in the registry, so it leaves no tile behind.
    state = unlocks.unlocked(s, user, lang)
    tree = []
    for m in registry.home_rooms():
        gate = m.get("gate")
        if gate and not (get_state(s, gate) or {}).get("pass"):
            continue  # a failed data gate hides the room (pitch: V-4)
        req = m["unlock"]
        need = req.get("familiar_plus", req.get("queued", 0))
        tree.append({"feature": m["id"],
                     "label": f"{m['emoji']} {m['title']}", "href": m["href"],
                     "open": state.get(m["id"], False),
                     "to_go": max(0, need - fam)})
    tree.sort(key=lambda t: (not t["open"], t["to_go"]))
    # Atlas lives in the sidebar now (Aaron, 2026-07-13) — not in the tree
    portrait = hoard_portrait.get_cached(s, user, lang) or {}
    return {"mastered": mastered, "familiar_plus": fam, "weekly": weekly,
            "grades": _grade_badges(s, user, lang),
            "heatmap": _heatmap(s, user, lang),
            "black_book": words_svc.black_book_entries(
                s, user, lang, include_struck=False)[:10],
            "portrait": portrait.get("text"),
            "portrait_tags": (portrait.get("tags") or [])[:5],
            "due_cards": due_cards, "bb_count": bb_count,
            "absent": absent, "tree": tree,
            "spend": spend.summary()}


@router.get("/api/notifications")
def notifications(user: int = 1, lang: str = Depends(render.lang_param)):
    """Pending celebrations for the toast layer (read-only — Home's ceremony
    is still what fires them) + system health the student must SEE (a silent
    audio blackout looked like the app breaking — session 5)."""
    with session_scope() as s:
        pend = celebrations.pending(s, user, lang)
        summary = spend.summary()
        return {"celebrations": [{"id": c.id, "kind": c.kind,
                                  "payload": c.payload} for c in pend],
                "audio_degraded": summary["total_usd"] >= summary["soft_cap"],
                "spend_total": round(summary["total_usd"], 2),
                "soft_cap": summary["soft_cap"]}


@router.post("/api/home/celebration_fired")
async def fire_celebration(req: Request):
    b = await req.json()
    with session_scope() as s:
        celebrations.fire(s, b["id"])
    return {"ok": True}


@router.get("/results", response_class=HTMLResponse)
def results_page(request: Request, user: int = 1, lang: str = ""):
    from app.core.models import PlacementRecord
    with session_scope() as s:
        if not lang:
            from app.services import languages
            lang = languages.active_language(s, user)
        state = get_state(s, f"placement_state:{user}:{lang}") or {}
        res = state.get("results", {})
        u = s.get(User, user)
        native = u.native_language if u else "en"
        n_records = s.execute(select(func.count()).select_from(PlacementRecord)
                              .where(PlacementRecord.user == user,
                                     PlacementRecord.language == lang)).scalar() or 0
        return render.templates.TemplateResponse(request, "results.html", {
            "res": res, "lang": lang, "native": native,
            "checkup": n_records > 1,          # spec: re-test framed as a check-up
            "wing": res.get("verdict") == "wing"})


@router.post("/api/home/graduate")
async def graduate(req: Request):
    """The ceremony (or the self-serve door's miniature version)."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    with session_scope() as s:
        prof = render.get_profile(s, user, lang)
        if prof and prof.wing_stage == "wing":
            prof.wing_stage = "graduated"
            prof.graduated_ts = dt.datetime.now(dt.timezone.utc)
            celebrations.enqueue(s, user, lang, "graduation",
                                 {"words": estimator.familiar_plus_count(s, user, lang),
                                  "self_serve": bool(b.get("self_serve"))},
                                 dedupe_key="graduation")
    return {"ok": True, "next": "/"}
