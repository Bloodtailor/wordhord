"""Script Garden — audio-only sound↔symbol binding, for ANY language.
Symbols ride knowledge_state with item_type='symbol'; the curriculum comes
from script_service (a language module's hook or its authored script.json —
never generated). Coverage of the first group feeds graduation trigger #1.
No romanization, ever."""
from __future__ import annotations

import random

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import estimator, evidence
from app.core.db import session_scope
from app.platform import language_registry
from app.services import languages, script_service
from app.web import render

router = APIRouter()

LESSON_NEW = 4        # new symbols per micro-lesson
LESSON_REVIEW = 7     # ~7 review items per lesson (ledger)


def _states(s, user: int, lang: str) -> dict[int, dict]:
    rows = s.execute(select(estimator.KnowledgeState).where(
        estimator.KnowledgeState.user == user,
        estimator.KnowledgeState.language == lang,
        estimator.KnowledgeState.item_type == "symbol",
        estimator.KnowledgeState.channel == estimator.OVERALL)).scalars().all()
    return {r.item_id: {"status": r.status,
                        "p": estimator.p_known(r.alpha, r.beta)} for r in rows}


def _unavailable(lang: str) -> dict:
    """The honest empty state: no curriculum is installed, and the fix is
    authored content, not a retry (Aaron, Q2)."""
    return {"error": "script_unavailable",
            "message": f"No script curriculum is installed for "
                       f"{language_registry.name_en(lang)} yet — a language "
                       f"module supplies one (see "
                       f"modules/beginner-wing/AUTHORING.md)."}


@router.get("/garden", response_class=HTMLResponse)
def garden_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "garden.html", active="garden")


@router.get("/api/garden/state")
def garden_state(user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        states = _states(s, user, lang)
    try:
        script = script_service.ensure_script(lang)
    except script_service.ScriptUnavailable:
        return _unavailable(lang)
    out_groups = []
    prev_coverage = 1.0
    for gi, g in enumerate(script.get("groups", [])):
        syms = [{"id": sym["id"], "char": sym["char"],
                 "sound": sym.get("sound", sym["char"]),
                 "status": states.get(sym["id"], {}).get("status", "unseen"),
                 "p": round(states.get(sym["id"], {}).get("p", 0), 2)}
                for sym in g.get("symbols", [])]
        known = sum(1 for x in syms if x["status"] in ("familiar", "mastered"))
        coverage = known / max(1, len(syms))
        # a later group shows once the previous one is ~grown, OR as soon as
        # lessons have started teaching it (the old rule hid katakana while
        # the lessons were already handing it out)
        touched = any(x["status"] != "unseen" for x in syms)
        out_groups.append({"name": g.get("name", f"stage {gi + 1}"),
                           "name_native": g.get("name_native", ""),
                           "symbols": syms, "coverage": round(coverage, 3),
                           "open": gi == 0 or prev_coverage >= 0.9 or touched})
        prev_coverage = coverage
    first = out_groups[0] if out_groups else {"coverage": 0}
    return {"groups": out_groups, "coverage": first["coverage"],
            "learner_knows_script": bool(script.get("learner_knows_script"))}


@router.get("/api/garden/lesson")
def lesson(user: int = 1, lang: str = Depends(render.lang_param)):
    """Introduce 3–5 unmet (in group order) + ~7 weakest review symbols."""
    with session_scope() as s:
        states = _states(s, user, lang)
    try:
        script = script_service.ensure_script(lang)
    except script_service.ScriptUnavailable:
        return _unavailable(lang)
    all_syms: list[dict] = []
    for g in script.get("groups", []):
        all_syms.extend(g.get("symbols", []))
    unmet = [sym for sym in all_syms if sym["id"] not in states]
    new = unmet[:LESSON_NEW]
    met = [sym for sym in all_syms if sym["id"] in states]
    met.sort(key=lambda x: states[x["id"]]["p"])  # weakest first
    review = met[:LESSON_REVIEW]
    random.shuffle(review)
    def pack(sym):
        return {"id": sym["id"], "char": sym["char"],
                "sound": sym.get("sound", sym["char"])}
    return {"kind": "script",
            "new": [pack(x) for x in new],
            "review": [pack(x) for x in review]}


@router.post("/api/garden/answer")
async def answer(req: Request):
    b = await req.json()
    with session_scope() as s:
        evidence.post(s, user=b.get("user", 1), language=languages.req_lang(b),
                      item_type="symbol", item_id=b["symbol_id"], channel="hear",
                      signal="symbol_correct" if b.get("correct") else "symbol_wrong",
                      strength=float(b.get("strength", 1.0)), activity="garden")
    return {"ok": True}
