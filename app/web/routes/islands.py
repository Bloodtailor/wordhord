"""Language Islands — polished personal scripts (self-intro first, auto-
offered at unlock). Fluency meter includes live-use detection: island
sentences matched lemma-level against the student's own chat replies."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core.db import session_scope
from app.core.models import ChatMessage, Island
from app.engine import rulebook
from app.services import languages, memories, providers
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "islands",
    "title": "Islands",
    "emoji": "🏝",
    "href": "/islands",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 200},
    "home": True,
}


@router.get("/islands", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "islands.html", active="islands")


@router.get("/api/islands/list")
def list_islands(user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        rows = s.execute(select(Island).where(
            Island.user == user, Island.language == lang)).scalars().all()
        out = []
        for isl in rows:
            fl = isl.fluency or {}
            live_hits = _live_use(s, user, lang, isl)
            out.append({"id": isl.id, "name": isl.name,
                        "sentences": isl.sentences,
                        "reps": fl.get("reps", {}), "live_hits": live_hits})
        return {"islands": out, "self_intro_offered": not rows}


def _live_use(s, user, lang, isl) -> int:
    """Lemma-level match of island sentences in the student's own replies —
    cheap magic (ledger)."""
    msgs = s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == lang,
        ChatMessage.role == "student").order_by(ChatMessage.id.desc())
        .limit(60)).scalars().all()
    student_text = rulebook.normalize_kana("".join(m.text for m in msgs))
    hits = 0
    for sent in isl.sentences or []:
        key = rulebook.normalize_kana(sent.get("text", ""))[:12]
        if key and key in student_text:
            hits += 1
    return hits


@router.post("/api/islands/build")
async def build(req: Request):
    """Generate an island from the dossier (self-intro or chosen topic)."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    topic = b.get("topic", "self-introduction")
    with session_scope() as s:
        dossier = memories.dossier(s, user, lang)
    raw = providers.deepseek_chat([{"role": "user", "content":
        f"Build a 'language island' — 8 short polished Japanese sentences a "
        f"learner will drill until automatic — on the topic: {topic}. Use "
        f"their real details from this dossier where natural:\n{dossier}\n"
        'Simple, natural, spoken Japanese. Reply JSON {"sentences": '
        '[{"text": "<JA>", "gloss": "<EN>"}]}. No romaji.'}],
        json_mode=True, temperature=0.7, max_tokens=1500)["text"]
    try:
        sentences = json.loads(raw).get("sentences", [])[:10]
    except json.JSONDecodeError:
        return {"error": "generation failed"}
    from app.engine import twopass
    twopass.annotate_batch([x["text"] for x in sentences], lang,
                           store_kind="island_sentence")
    with session_scope() as s:
        isl = Island(user=user, language=lang, name=topic,
                     sentences=sentences, fluency={"reps": {}})
        s.add(isl)
        s.flush()
        return {"ok": True, "id": isl.id}


@router.post("/api/islands/rep")
async def rep(req: Request):
    """One spoken/read rep of a sentence — the meter climbs."""
    b = await req.json()
    from sqlalchemy.orm.attributes import flag_modified
    with session_scope() as s:
        isl = s.get(Island, b["island_id"])
        if isl is None:
            return {"error": "not found"}
        fl = dict(isl.fluency or {})
        reps = dict(fl.get("reps", {}))
        key = str(b.get("index", 0))
        reps[key] = reps.get(key, 0) + 1
        fl["reps"] = reps
        isl.fluency = fl
        flag_modified(isl, "fluency")
    return {"ok": True, "reps": reps[key]}
