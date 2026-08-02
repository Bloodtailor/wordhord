"""The Black Book — self-managed, self-reviewed; suggestions only from the
leech query (≥3 fails across ≥3 days). No evidence, no celebrations —
struck-through words are kept forever."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import distinct, func, select

from app.core import config
from app.core.db import session_scope
from app.core.models import BlackBook, Evidence
from app.services import languages, lexicon
from app.services import words as words_svc
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": 'black_book',
    "title": 'Black Book',
    "emoji": '📓',
    "href": '/black-book',
    "kind": 'core',
    "wing": 'both',
    "unlock": {},
    "home": False,
}


FAIL_SIGNALS = ("reveal_click", "produce_fail", "cloze_wrong", "fsrs_again",
                "teacher_check_fail", "translation_fail")


@router.get("/black-book", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "black_book.html", active="black_book")


@router.get("/api/blackbook/list")
def list_book(user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        return {"entries": words_svc.black_book_entries(s, user, lang),
                "suggestions": _suggestions(s, user, lang)}


def _suggestions(s, user: int, lang: str) -> list[dict]:
    """Leech query: >=N fails across >=M distinct days, not already in book."""
    in_book = set(s.execute(select(BlackBook.lexeme).where(
        BlackBook.user == user, BlackBook.language == lang)).scalars())
    rows = s.execute(
        select(Evidence.item_id, func.count(),
               func.count(distinct(func.date(Evidence.ts))))
        .where(Evidence.user == user, Evidence.language == lang,
               Evidence.item_type == "lexeme",
               Evidence.signal.in_(FAIL_SIGNALS))
        .group_by(Evidence.item_id)).all()
    out = []
    for item_id, fails, days in rows:
        if item_id in in_book or fails < config.BLACK_BOOK_LEECH_FAILS \
                or days < config.BLACK_BOOK_LEECH_DAYS:
            continue
        lx = lexicon.get(s, item_id)
        if lx and not lx.non_study and not lx.is_function_word:
            out.append({"lexeme_id": lx.id, "lemma": lx.lemma,
                        "reading": lx.lemma_reading, "fails": fails})
        if len(out) >= config.BLACK_BOOK_AUTO_SUGGESTIONS:
            break
    return out


@router.post("/api/blackbook/add")
async def add(req: Request):
    b = await req.json()
    with session_scope() as s:
        added = words_svc.add_black_book(s, b.get("user", 1), languages.req_lang(b),
                                         b["lexeme_id"], note=b.get("note", ""))
    return {"ok": True, "added": added}


@router.post("/api/blackbook/note")
async def note(req: Request):
    b = await req.json()
    with session_scope() as s:
        row = s.get(BlackBook, b["id"])
        if row:
            row.note = (b.get("note") or "")[:500]
    return {"ok": True}


@router.post("/api/blackbook/strike")
async def strike(req: Request):
    """Conquered — struck through, kept forever."""
    b = await req.json()
    with session_scope() as s:
        row = s.get(BlackBook, b["id"])
        if row and row.struck_ts is None:
            row.struck_ts = dt.datetime.now(dt.timezone.utc)
            s.flush()
            # striking lifts the familiar cap — re-derive the word's status
            from app.core import evidence
            evidence.refresh_item_status(s, row.user, row.language,
                                         "lexeme", row.lexeme)
    return {"ok": True}
