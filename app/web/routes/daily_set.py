"""Daily Set — a composed session: 5/10/20-minute chips, chat always last
(ledger). Wing students get the mini-set variant."""
from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from app.core.db import session_scope
from app.services import cards
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "daily_set",
    "title": "Daily Set",
    "emoji": "📅",
    "href": "/daily-set",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 30},
    "home": True,
}


SETS = {
    5: [("flashcards", "⚡ a handful of cards", "/flashcards"),
        ("chat", "💬 two chat turns", "/chat")],
    10: [("flashcards", "⚡ cards", "/flashcards"),
         ("drill", "🧩 one drill round", "/drills/cloze"),
         ("chat", "💬 the conversation", "/chat")],
    20: [("flashcards", "⚡ cards", "/flashcards"),
         ("drill", "🧩 a drill round", "/drills/cloze"),
         ("reader", "📖 a reader page", "/reader"),
         ("chat", "💬 the conversation — take your time", "/chat")],
}
WING_SET = [("weather", "⛅ today's 3 questions", "/games/weather"),
            ("garden", "🌱 one garden lesson", "/garden"),
            ("basics", "💬 Basics Chat", "/basics-chat")]


@router.get("/daily-set", response_class=HTMLResponse)
def page(request: Request, user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        prof = render.get_profile(s, user, lang)
        wing = prof is not None and prof.wing_stage == "wing"
        due = cards.due_count(s, user, lang)
        return render.page(request, s, "daily_set.html", active="daily_set",
                           wing=wing, due=due,
                           sets={k: [{"id": i, "label": l, "href": h}
                                     for i, l, h in v]
                                 for k, v in SETS.items()},
                           wing_set=[{"id": i, "label": l, "href": h}
                                     for i, l, h in WING_SET])
