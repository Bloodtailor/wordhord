"""Developer tools — a control room for experiencing every event without
hours of play. Local single-user app: no auth, but every action is honest
(it writes real evidence / state through the same services the app uses),
so what you see after pressing a button is exactly what a student would see.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import delete, select

from app.core import estimator, evidence
from app.core.db import session_scope, set_state
from app.core.models import (Card, ChatMessage, Celebration, KnowledgeState,
                             Lexeme, Queue)
from app.services import celebrations, languages, media, unlocks, wing_pool
from app.web import registry, render

router = APIRouter()

MANIFEST = {
    "id": "dev",
    "title": "Dev",
    "emoji": "🛠",
    "href": "/dev",
    "kind": "core",
    "wing": "both",
    "unlock": {},
    "home": False,
}


@router.get("/dev", response_class=HTMLResponse)
def dev_page(request: Request, user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        prof = render.get_profile(s, user, lang)
        fam = estimator.familiar_plus_count(s, user, lang)
        sym = estimator.familiar_plus_count(s, user, lang, item_type="symbol")
        queued = s.execute(select(Queue).where(
            Queue.user == user, Queue.language == lang)).scalars().all()
        snap = (prof.trigger_snapshot or {}) if prof else {}
        return render.page(request, s, "dev.html", active="dev",
                           user=user, language=lang,
                           stage=(prof.wing_stage if prof else "—"),
                           placed=(prof.placed if prof else False),
                           fam=fam, symbols=sym, queued=len(queued),
                           snap=snap,
                           unlock_all=unlocks.dev_unlock_all(s),
                           features=sorted(registry.unlock_rules()))


@router.post("/api/dev/grant_words")
async def grant_words(req: Request):
    """Make N wing-pool words familiar with real evidence rows."""
    b = await req.json()
    user, lang, n = b.get("user", 1), languages.req_lang(b), int(b.get("n", 10))
    pool = wing_pool.ensure_pool(lang)
    granted = 0
    with session_scope() as s:
        fam_ids = set(s.execute(select(KnowledgeState.item_id).where(
            KnowledgeState.user == user, KnowledgeState.language == lang,
            KnowledgeState.item_type == "lexeme",
            KnowledgeState.channel == estimator.OVERALL,
            KnowledgeState.status.in_(("familiar", "mastered")))).scalars())
        for lex_id in pool["ids"]:
            if granted >= n:
                break
            if lex_id in fam_ids:
                continue
            for _ in range(2):
                evidence.post(s, user=user, language=lang, item_type="lexeme",
                              item_id=lex_id, channel="hear",
                              signal="teacher_check_pass", activity="dev:grant")
            granted += 1
        unlocks.check_new_unlocks(s, user, lang)
        fam = estimator.familiar_plus_count(s, user, lang)
    return {"ok": True, "granted": granted, "familiar_plus": fam}


@router.post("/api/dev/grant_symbols")
async def grant_symbols(req: Request):
    """Mark the first N script symbols familiar (garden coverage)."""
    b = await req.json()
    user, lang, n = b.get("user", 1), languages.req_lang(b), int(b.get("n", 60))
    from app.services import script_service
    syms = script_service.ensure_script(lang)["groups"][0]["symbols"]
    with session_scope() as s:
        for sym in syms[:n]:
            for _ in range(2):
                evidence.post(s, user=user, language=lang, item_type="symbol",
                              item_id=sym["id"], channel="hear",
                              signal="symbol_correct", activity="dev:grant")
        count = estimator.familiar_plus_count(s, user, lang, item_type="symbol")
    return {"ok": True, "symbols_familiar": count}


@router.post("/api/dev/queue_words")
async def queue_words(req: Request):
    """Queue N pool words for study (drives the flashcards unlock)."""
    b = await req.json()
    user, lang, n = b.get("user", 1), languages.req_lang(b), int(b.get("n", 10))
    from app.services import words as words_svc
    pool = wing_pool.ensure_pool(lang)
    added = 0
    with session_scope() as s:
        for lex_id in pool["ids"]:
            if added >= n:
                break
            if words_svc.learn_this(s, user, lang, lex_id,
                                    intent="whole-word", source="dev"):
                added += 1
        unlocks.check_new_unlocks(s, user, lang)
    return {"ok": True, "queued": added}


@router.post("/api/dev/signals")
async def set_signals(req: Request):
    """Set the Basics-Chat graduation signals directly."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    with session_scope() as s:
        prof = render.get_profile(s, user, lang)
        if not prof:
            return {"error": "no profile"}
        snap = dict(prof.trigger_snapshot or {})
        for k in ("tl_share", "typed_share", "basics_stage", "basics_good"):
            if b.get(k) is not None:
                snap[k] = b[k]
        prof.trigger_snapshot = snap
    return {"ok": True, "snapshot": snap}


@router.post("/api/dev/celebrate")
async def celebrate(req: Request):
    """Enqueue any celebration to preview its ceremony on Home."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    kind = b.get("kind", "unlock")
    with session_scope() as s:
        if kind == "unlock":
            celebrations.enqueue(s, user, lang, "unlock",
                                 {"feature": b.get("feature", "flashcards")})
        elif kind == "graduation":
            celebrations.enqueue(s, user, lang, "graduation",
                                 {"words": estimator.familiar_plus_count(s, user, lang)})
        else:
            celebrations.enqueue(s, user, lang, "milestone",
                                 {"text": b.get("text", "A milestone, for testing.")})
    return {"ok": True}


@router.post("/api/dev/stage")
async def set_stage(req: Request):
    """Flip between wing and graduated instantly."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    stage = b.get("stage", "wing")
    with session_scope() as s:
        prof = render.get_profile(s, user, lang)
        if not prof:
            return {"error": "no profile"}
        prof.wing_stage = stage
        if stage == "graduated" and not prof.graduated_ts:
            prof.graduated_ts = dt.datetime.now(dt.timezone.utc)
    return {"ok": True, "stage": stage}


@router.post("/api/dev/reset_placement")
async def reset_placement(req: Request):
    """Clear placement state so /placement runs fresh."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    with session_scope() as s:
        set_state(s, f"placement_state:{user}:{lang}", None)
    return {"ok": True, "next": "/placement"}


@router.post("/api/dev/clear_chat")
async def clear_chat(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    chat = b.get("chat", "basics")
    with session_scope() as s:
        s.execute(delete(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == lang,
            ChatMessage.chat == chat))
    return {"ok": True}


@router.post("/api/dev/clear_celebrations")
async def clear_celebrations(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    with session_scope() as s:
        s.execute(delete(Celebration).where(
            Celebration.user == user, Celebration.language == lang,
            Celebration.fired_ts.is_(None)))
    return {"ok": True}


@router.post("/api/dev/due_cards")
async def due_cards(req: Request):
    """Pull every card's due date to now (flashcards fill instantly)."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    now = dt.datetime.now(dt.timezone.utc)
    with session_scope() as s:
        cards = s.execute(select(Card).where(
            Card.user == user, Card.language == lang)).scalars().all()
        for c in cards:
            c.due = now
        n = len(cards)
    return {"ok": True, "cards_due": n}


@router.get("/api/dev/unlock_all")
def unlock_all_state():
    with session_scope() as s:
        return {"on": unlocks.dev_unlock_all(s)}


@router.post("/api/dev/unlock_all")
async def set_unlock_all(req: Request):
    """THE testing bypass. Every room opens regardless of its threshold, so
    the real preconditions can stay real — lowering them for testing is what
    lost the true numbers in `# was N` comments for weeks."""
    b = await req.json()
    on = bool(b.get("on"))
    with session_scope() as s:
        set_state(s, unlocks.DEV_UNLOCK_STATE_KEY, {"on": on})
    return {"ok": True, "on": on}


@router.post("/api/dev/unlock_check")
async def unlock_check(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    with session_scope() as s:
        unlocks.check_new_unlocks(s, user, lang)
        state = unlocks.unlocked(s, user, lang)
    return {"ok": True, "unlocked": state}


@router.post("/api/dev/warm_media")
async def warm_media(req: Request):
    """Kick off SFX generation + word images for the pool, in background."""
    b = await req.json()
    lang = languages.req_lang(b)
    media.warm_sfx_async()
    import threading

    def img_worker():
        pool = wing_pool.ensure_pool(lang)
        with session_scope() as s:
            for lex_id in pool["ids"]:
                lx = s.get(Lexeme, lex_id)
                if lx is None:
                    continue
                from app.core.models import Sense
                sense = s.execute(select(Sense).where(Sense.lexeme == lx.id)
                                  .order_by(Sense.id)).scalars().first()
                media.word_image(lex_id, lang, lx.lemma,
                                 sense.gloss_native if sense else "",
                                 (pool.get("emoji") or {}).get(str(lex_id), ""))
    threading.Thread(target=img_worker, daemon=True).start()
    return {"ok": True, "note": "SFX + word images generating in background"}
