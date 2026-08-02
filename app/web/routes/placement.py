"""Placement — the probe ladder (P1–P5). Routing, not harvesting: writes a
verdict + CEFR seed, NEVER word-level evidence. Server-side state machine;
resumes mid-rung on quit; early-exit aggressive on confident passes."""
from __future__ import annotations

import datetime as dt
import random

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select

from app.core.db import get_state, session_scope, set_state
from app.core.models import PlacementRecord
from app.services import languages, placement_items, profiles
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "placement",
    "title": "Placement",
    "emoji": "📐",
    "href": "/placement",
    "kind": "core",
    "wing": "both",
    "unlock": {},
    "home": False,
}


FRAMINGS = {"p1": "plc.rung_p1", "p2": "plc.rung_words", "p3": "plc.rung_words",
            "p4": "plc.rung_words", "p5": "plc.rung_chat"}


def _key(user, lang):
    return f"placement_state:{user}:{lang}"


@router.get("/placement", response_class=HTMLResponse)
def placement_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "placement.html", hide_nav=True)


@router.post("/api/placement/start")
async def start(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    from app.engine import prompts as eng_prompts
    if not eng_prompts.pack_exists(lang):
        return {"ok": False, "error": "language_not_ready",
                "message": "This language's content pack isn't built yet — "
                           "Japanese shipped first."}
    try:
        items = placement_items.ensure_items(lang)
        p1 = placement_items.p1_items(lang, 8)
    except Exception:
        return {"ok": False, "error": "generation_failed",
                "message": "Couldn't prepare placement items — check your "
                           "keys and connection, then try again."}
    state = {
        "rung": "p1" if p1 else "p2",   # trivially-known scripts skip P1
        "idx": 0, "correct": 0, "wrong": 0, "streak": 0,
        "results": {}, "p1": p1,
        "p2": items.get("p2", [])[:8], "p3": items.get("p3", []),
        "p4": items.get("p4", []), "p5": items.get("p5", [])[:3],
        "p5_dialogue": 0, "p5_turn": 0, "p5_correct": 0, "p5_total": 0,
        "band_reached": 0, "started": dt.datetime.now().isoformat(),
    }
    with session_scope() as s:
        set_state(s, _key(user, lang), state)
    return {"ok": True}


def _flat_emoji(e) -> str:
    """Generated scene emojis sometimes arrive as arrays (["☕","🌅"]) —
    flatten to one string so display and equality both work."""
    return "".join(e) if isinstance(e, (list, tuple)) else (e or "")


def _item_payload(state) -> dict:
    rung = state["rung"]
    if rung == "done":
        return {"done": True}
    framing = FRAMINGS[rung]
    if rung == "p1":
        it = state["p1"][state["idx"]]
        return {"rung": "p1", "framing_key": framing, "kind": "audio-symbol",
                "audio_text": it["audio_text"], "choices": it["choices"],
                "answer": it["answer"]}
    if rung in ("p2", "p3"):
        it = state[rung][state["idx"]]
        opts = [_flat_emoji(it["emoji"])] + \
            [_flat_emoji(x) for x in it["distractors"][:3]]
        random.seed(state["idx"] * 7 + (1 if rung == "p2" else 2))
        random.shuffle(opts)
        payload = {"rung": rung, "framing_key": framing, "kind": "word-picture",
                   "choices": opts, "answer_emoji": _flat_emoji(it["emoji"])}
        if rung == "p2":
            # kana reading, not surface — a lone kanji makes TTS guess
            payload["audio_text"] = it.get("reading") or it["word"]
        else:
            payload["word"] = it["word"]
        return payload
    if rung == "p4":
        it = state["p4"][state["idx"]]
        opts = [_flat_emoji(it["scene_emoji"])] + \
            [_flat_emoji(x) for x in it["distractor_scenes"][:3]]
        random.seed(state["idx"] * 13)
        random.shuffle(opts)
        return {"rung": "p4", "framing_key": framing, "kind": "sentence-scene",
                "sentence": it["sentence"], "choices": opts,
                "answer_emoji": _flat_emoji(it["scene_emoji"])}
    # p5 — micro-dialogue
    dlg = state["p5"][state["p5_dialogue"]]
    turns = dlg["turns"]
    # advance to the current choice turn, sending prior context
    context, i = [], 0
    for t in turns:
        if t.get("B_choices"):
            if i == state["p5_turn"]:
                return {"rung": "p5", "framing_key": framing, "kind": "dialogue",
                        "context": context, "options": t["options"],
                        "answer": t["answer"]}
            i += 1
            context.append({"speaker": "B", "text": t["options"][t["answer"]]})
        else:
            context.append(t)
    return {"rung": "p5", "kind": "dialogue-exhausted"}


@router.get("/api/placement/next")
def next_item(user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        state = get_state(s, _key(user, lang))
    if not state:
        return {"error": "not started"}
    if state["rung"] == "done":
        return {"done": True, "verdict": state["results"]}
    return _item_payload(state)


@router.post("/api/placement/answer")
async def answer(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    correct = bool(b.get("correct"))
    with session_scope() as s:
        state = get_state(s, _key(user, lang))
    if not state or state["rung"] == "done":
        return {"error": "no active placement"}
    rung = state["rung"]

    if rung == "p5":
        state["p5_total"] += 1
        if correct:
            state["p5_correct"] += 1
        state["p5_turn"] += 1
        dlg = state["p5"][state["p5_dialogue"]]
        n_choices = sum(1 for t in dlg["turns"] if t.get("B_choices"))
        if state["p5_turn"] >= n_choices:
            state["p5_dialogue"] += 1
            state["p5_turn"] = 0
            if state["p5_dialogue"] >= len(state["p5"]):
                _finish(state, user, lang)
        _save(user, lang, state)
        return {"correct": correct, "next": state["rung"] != "done"}

    state["idx"] += 1
    if correct:
        state["correct"] += 1
        state["streak"] += 1
    else:
        state["wrong"] += 1
        state["streak"] = 0
    if rung == "p3" and correct:
        item_band = state["p3"][min(state["idx"] - 1, len(state["p3"]) - 1)].get("band", 1)
        state["band_reached"] = max(state["band_reached"], item_band)

    advance = False
    fail_out = state["wrong"] >= 3          # three misses ends the rung
    if rung == "p1":
        if state["correct"] >= 5 and state["wrong"] == 0:
            advance = True                   # 5/5
        elif state["correct"] >= 7:
            advance = True                   # 7/8
        elif state["idx"] >= len(state["p1"]) or fail_out:
            _route_to_wing(state, user, lang, "garden")
            _save(user, lang, state)
            return {"correct": correct, "next": False}
    elif rung == "p2":
        if state["streak"] >= 5:                 # spec gate: 5/5 clean
            advance = True
        elif fail_out or state["idx"] >= len(state["p2"]):
            _route_to_wing(state, user, lang, "basics_chat")
            _save(user, lang, state)
            return {"correct": correct, "next": False}
    elif rung in ("p3", "p4"):
        items = state[rung]
        # coarse band-ratchet: a 4-streak skips the rest of the band
        if state["streak"] >= 4 and state["idx"] < len(items):
            cur_band = items[min(state["idx"], len(items) - 1)].get("band", 1)
            while state["idx"] < len(items) and \
                    items[state["idx"]].get("band", 1) <= cur_band:
                state["idx"] += 1
            state["streak"] = 0
        if state["idx"] >= len(items):
            advance = True
        elif fail_out:
            if rung == "p3":
                _route_to_wing(state, user, lang, "basics_chat")
                _save(user, lang, state)
                return {"correct": correct, "next": False}
            advance = True                   # weak P4 still gets its P5 shot

    if advance:
        order = ["p1", "p2", "p3", "p4", "p5"]
        state["results"][rung] = {"correct": state["correct"],
                                  "wrong": state["wrong"]}
        state["rung"] = order[order.index(rung) + 1]
        state["idx"] = state["correct"] = state["wrong"] = state["streak"] = 0
    _save(user, lang, state)
    return {"correct": correct, "next": state["rung"] != "done"}


def _save(user, lang, state):
    with session_scope() as s:
        set_state(s, _key(user, lang), state)


def _route_to_wing(state, user, lang, suggest: str):
    state["results"][state["rung"]] = {"correct": state["correct"],
                                       "wrong": state["wrong"]}
    state["rung"] = "done"
    p1 = state["results"].get("p1", {})
    p1_passed = p1.get("correct", 0) >= 5 and suggest != "garden"
    state["results"].update({
        "verdict": "wing", "suggest": suggest,
        "cefr_seed": "A1" if p1_passed else "A0",
        "reading": "weak",
    })
    _record(user, lang, state)


def _finish(state, user, lang):
    state["rung"] = "done"
    p5_rate = state["p5_correct"] / max(1, state["p5_total"])
    passed = p5_rate >= 0.75
    band = state.get("band_reached", 0)
    if passed:
        cefr = "B1" if band >= 3 else "A2"
        state["results"].update({
            "verdict": "main", "suggest": "chat", "cefr_seed": cefr,
            "reading": "strong" if band >= 3 else "ok",
        })
    else:
        state["results"].update({
            "verdict": "wing", "suggest": "basics_chat", "cefr_seed": "A1",
            "reading": "ok",
        })
    _record(user, lang, state)


def _record(user, lang, state):
    res = state["results"]
    with session_scope() as s:
        s.add(PlacementRecord(user=user, language=lang, rung_results=res,
                              verdict=res["verdict"], cefr_seed=res["cefr_seed"],
                              reading_strength=res.get("reading", "")))
        prof = render.get_profile(s, user, lang)             or profiles.create(s, user, lang)
        prof.placed = True
        prof.cefr_seed = res["cefr_seed"]
        prof.calibrating = True
        prof.furigana_default_on = res.get("reading") != "strong"  # D3
        if res["verdict"] == "wing":
            prof.wing_stage = "wing"
            prof.register = 0
        else:
            prof.wing_stage = "graduated"
            prof.graduated_ts = dt.datetime.now(dt.timezone.utc)
            prof.register = {"A2": 1, "B1": 3}.get(res["cefr_seed"], 1)


@router.get("/api/placement/results")
def results(user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        state = get_state(s, _key(user, lang))
    if not state or state["rung"] != "done":
        return {"error": "not finished"}
    return state["results"]


@router.get("/results", response_class=HTMLResponse)
def results_page(request: Request, user: int = 1, lang: str = ""):
    """The verdict screen placement.html sends the learner to. It lived in
    `home.py`, which is the only reason Home read `placement_record` at
    all — a placement page belongs to placement."""
    with session_scope() as s:
        if not lang:
            lang = languages.active_language(s, user)
        state = get_state(s, _key(user, lang)) or {}
        res = state.get("results", {})
        native = profiles.native_language(s, user)
        n_records = s.execute(select(func.count()).select_from(PlacementRecord)
                              .where(PlacementRecord.user == user,
                                     PlacementRecord.language == lang)).scalar() or 0
        return render.templates.TemplateResponse(request, "results.html", {
            "res": res, "lang": lang, "native": native,
            "checkup": n_records > 1,          # spec: re-test framed as a check-up
            "wing": res.get("verdict") == "wing"})
