"""Flashcards — spaced review of exactly the words the student chose.
Queue holds intent; card creation is a visible, cancellable step. FSRS owns
scheduling; ratings write evidence but never count as the production leg."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import estimator, evidence
from app.core.db import session_scope
from app.core.models import Card, Lexeme, Queue, Sense
from app.services import fsrs_adapter, languages
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": 'flashcards',
    "title": 'Flashcards',
    "emoji": '🗂',
    "href": '/flashcards',
    "kind": 'core',
    "wing": 'both',
    "unlock": {"queued": 10},
    "home": True,
}


@router.get("/flashcards", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "flashcards.html", active="flashcards")


@router.get("/api/cards/pending")
def pending(user: int = 1, lang: str = Depends(render.lang_param)):
    """Queue intents not yet made into cards — '{n} new cards ready to make'."""
    with session_scope() as s:
        rows = s.execute(select(Queue).where(
            Queue.user == user, Queue.language == lang,
            Queue.consumed == False)).scalars().all()  # noqa: E712
        out = []
        for q in rows:
            lx = s.get(Lexeme, q.lexeme)
            if lx:
                out.append({"queue_id": q.id, "lemma": lx.lemma,
                            "reading": lx.lemma_reading, "intent": q.intent})
        return {"pending": out}


@router.post("/api/cards/make")
async def make(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    skip = set(b.get("skip", []))
    made = 0
    with session_scope() as s:
        rows = s.execute(select(Queue).where(
            Queue.user == user, Queue.language == lang,
            Queue.consumed == False)).scalars().all()  # noqa: E712
        for q in rows:
            q.consumed = True
            if q.id in skip:
                continue
            lx = s.get(Lexeme, q.lexeme)
            if lx is None:
                continue
            sense = s.execute(select(Sense).where(Sense.lexeme == lx.id)
                              .order_by(Sense.id)).scalars().first()
            gloss = sense.gloss_native if sense else ""
            # each intent is a genuinely different card (they used to be
            # near-duplicates — session 6):
            #   whole-word  see the word  → recall reading AND meaning
            #   kanji       see the word  → meaning + its kanji, named
            #   reading     see the word  → recall ONLY the reading
            #   collocation see the phrase you met it in → recall the word
            kanji_line = ""
            if q.intent == "kanji":
                from app.core.models import Kanji, LexemeKanji
                lk = s.execute(select(LexemeKanji).where(
                    LexemeKanji.lexeme == lx.id)
                    .order_by(LexemeKanji.position)).scalars().all()
                parts = []
                for row in lk:
                    k = s.execute(select(Kanji).where(
                        Kanji.char == row.char)).scalars().first()
                    meanings = "・".join((k.core_meanings or [])[:2]) if k else ""
                    parts.append(f"{row.char}（{meanings}）" if meanings
                                 else row.char)
                if parts:
                    kanji_line = "\nkanji: " + " ".join(parts)
            fronts = {
                "whole-word": (lx.lemma, f"{lx.lemma_reading} — {gloss}"),
                "kanji": (lx.lemma,
                          f"{lx.lemma_reading} — {gloss}{kanji_line}"),
                "reading": (lx.lemma, lx.lemma_reading),
                "collocation": (q.intent_context or lx.lemma,
                                f"{lx.lemma}（{lx.lemma_reading}）— {gloss}"),
            }
            front, back = fronts.get(q.intent, fronts["whole-word"])
            exists = s.execute(select(Card).where(
                Card.user == user, Card.item_id == lx.id,
                Card.item_type == "lexeme",
                Card.card_type == q.intent)).scalars().first()
            if exists:
                continue  # duplicate intent merges into the existing card
            state, due = fsrs_adapter.new_state()
            s.add(Card(user=user, language=lang, item_type="lexeme",
                       item_id=lx.id, card_type=q.intent, front=front,
                       back=back, fsrs_state=state, due=due))
            made += 1
    return {"ok": True, "made": made}


@router.get("/api/cards/due")
def due(user: int = 1, lang: str = Depends(render.lang_param)):
    now = dt.datetime.now(dt.timezone.utc)
    with session_scope() as s:
        rows = s.execute(select(Card).where(
            Card.user == user, Card.language == lang,
            Card.item_type != "component",   # the component deck lives in
            Card.suspended == False,  # noqa: E712  the kanji wing
            Card.due <= now).order_by(Card.due).limit(50)).scalars().all()
        # auto-suspend cards whose word mastered elsewhere ("knows this — resting")
        out = []
        for c in rows:
            if c.item_type == "lexeme":
                status = estimator.derive_item_status(s, user, lang,
                                                      "lexeme", c.item_id)
                if status == "mastered":
                    c.suspended = True
                    continue
            reading = None
            if c.item_type == "lexeme":
                lx = s.get(Lexeme, c.item_id)
                reading = lx.lemma_reading if lx else None
            out.append({"id": c.id, "front": c.front, "back": c.back,
                        "reading": reading,
                        "lexeme_id": c.item_id if c.item_type == "lexeme" else None,
                        "type": c.card_type})
        return {"due": out}


@router.post("/api/cards/revise")
async def revise(req: Request):
    """✎ describe-an-edit: returns an LLM proposal, writes nothing."""
    b = await req.json()
    from app.services import words as words_svc
    return words_svc.revise_card(b.get("user", 1), languages.req_lang(b),
                                 int(b.get("card_id") or 0),
                                 b.get("request") or "")


@router.post("/api/cards/update")
async def update_card(req: Request):
    """Apply a previewed revision — exactly the text the student saw."""
    b = await req.json()
    with session_scope() as s:
        c = s.get(Card, b.get("card_id") or 0)
        if c is None:
            return {"error": "no card"}
        if b.get("front"):
            c.front = str(b["front"])[:500]
        if b.get("back"):
            c.back = str(b["back"])[:1500]
    return {"ok": True}


@router.post("/api/cards/delete")
async def delete_card(req: Request):
    """Permanent delete (🗑 in review) — the row goes; review history
    already in the evidence log stays."""
    b = await req.json()
    with session_scope() as s:
        c = s.get(Card, b.get("card_id") or 0)
        if c is None:
            return {"error": "no card"}
        s.delete(c)
    return {"ok": True}


@router.post("/api/cards/rate")
async def rate(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    rating = int(b.get("rating", 3))
    with session_scope() as s:
        c = s.get(Card, b["card_id"])
        if c is None:
            return {"error": "no card"}
        state, new_due = fsrs_adapter.review(dict(c.fsrs_state or {}), rating)
        c.fsrs_state = state
        c.due = new_due
        if c.item_type in ("lexeme", "kanji", "component"):
            channel = ("read_kanji_ctx" if c.item_type == "lexeme"
                       else "read_kanji_alone")
            evidence.post(s, user=user, language=lang, item_type=c.item_type,
                          item_id=c.item_id, channel=channel,
                          signal={1: "fsrs_again", 2: "fsrs_hard",
                                  3: "fsrs_good", 4: "fsrs_easy"}[rating],
                          activity="flashcards")
        leech = fsrs_adapter.lapses(state) >= 8
        if leech:
            c.suspended = True  # suggested to the Black Book client-side
        return {"ok": True, "next_due": new_due.isoformat(), "leech": leech,
                "lexeme_id": c.item_id if c.item_type == "lexeme" else None}
