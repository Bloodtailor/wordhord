"""Roleplay — five launch scenarios, kind dial defaults, stars inform but
never lock (ledger). A scene partner in character, not ジョージ."""
from __future__ import annotations


from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.db import session_scope
from app.core.models import SceneRecord
from app.services import languages
from app.platform import providers
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "roleplay",
    "title": "Roleplay",
    "emoji": "🎭",
    "href": "/roleplay",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 150},
    "home": True,
}


SCENARIOS = {
    "konbini": {"name": "コンビニ", "emoji": "🏪", "partner": "a convenience-store clerk",
                "goal": "buy something and answer the standard questions"},
    "restaurant": {"name": "レストラン", "emoji": "🍜", "partner": "a friendly server",
                   "goal": "get a table, order, ask one question about the menu"},
    "station": {"name": "駅", "emoji": "🚉", "partner": "a station attendant",
                "goal": "ask how to get somewhere and buy the right ticket"},
    "hotel": {"name": "ホテル", "emoji": "🏨", "partner": "a hotel front-desk clerk",
              "goal": "check in and ask about breakfast"},
    "friend": {"name": "友達の家", "emoji": "🏠", "partner": "a friend's parent",
               "goal": "arrive, greet politely, make small talk"},
}


@router.get("/roleplay", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "roleplay.html", active="roleplay",
                           scenarios=[{"id": k, **v} for k, v in SCENARIOS.items()])


@router.post("/api/roleplay/turn")
async def turn(req: Request):
    """One exchange. dials: patience (kind default), speed."""
    b = await req.json()
    scenario = SCENARIOS.get(b.get("scenario", "konbini"), SCENARIOS["konbini"])
    history = b.get("history", [])[-16:]
    patient = b.get("patience", "high")
    msgs = [{"role": "system", "content":
             f"You are {scenario['partner']} in Japan, in a roleplay with a "
             f"Japanese learner. Their goal: {scenario['goal']}. Stay fully in "
             f"character, speak natural but simple Japanese"
             + (", very patiently — rephrase kindly when they struggle"
                if patient == "high" else "")
             + ". Keep turns to 1-2 sentences. When the goal is clearly "
               "completed, append the token 【完】 to your reply. Never "
               "explain grammar, never leave character, no romaji."}]
    for m in history:
        msgs.append({"role": "assistant" if m["role"] == "partner" else "user",
                     "content": m["text"]})
    if not history:
        msgs.append({"role": "user", "content": "(the customer walks in)"})
    res = providers.deepseek_chat(msgs, temperature=1.0, max_tokens=300)
    text = res["text"].strip()
    done = "【完】" in text
    return {"text": text.replace("【完】", "").strip(), "done": done}


@router.post("/api/roleplay/finish")
async def finish(req: Request):
    """Stars inform, never lock: 1–3 from goal completion + flow."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    history = b.get("history", [])
    student_turns = [m for m in history if m.get("role") == "student"]
    stars = 1 + (1 if b.get("goal_done") else 0) + \
        (1 if len(student_turns) >= 4 else 0)
    with session_scope() as s:
        s.add(SceneRecord(user=user, language=lang,
                          scenario=b.get("scenario", ""),
                          dials={"patience": b.get("patience", "high")},
                          stars=stars, transcript=history))
    return {"stars": stars,
            "note": ["a first step", "solid — the goal landed",
                     "smooth run"][stars - 1]}
