"""Basics Chat — native-mixing CI chat (S0–S3). Same two-pass machinery as
the main Chat, same teacher persona (graduation = your teacher switching
languages). Hard rule: suggested chips use ONLY known words (filtered +
fixture). ✎ off at S0–S1, quiet from S2."""
from __future__ import annotations

import datetime as dt
import json
import re
import threading

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from sqlalchemy import select

from app.core.db import session_scope
from app.core.models import ChatMessage, Language, User
from app.engine import prompts, twopass
from app.services import memories, providers, wing_pool
from app.web import render

router = APIRouter()

JA_CHARS = re.compile(r"[぀-ヿ一-鿿]")   # ja chip filter (word extraction)
NATIVE_NAMES = {"en": "English", "ja": "日本語", "de": "German", "es": "Spanish",
                "ko": "Korean"}
ALWAYS_OK_CHIPS = {"はい", "いいえ", "わかりません", "ときどき", "そうです",
                   "네", "아니요", "몰라요",
                   "ja", "nein", "sí", "no", "gracias", "danke"}


def _stage(prof) -> int:
    return int((prof.trigger_snapshot or {}).get("basics_stage", 0))


def _known_set(s, user, lang) -> set[str]:
    from app.core import estimator
    from app.core.models import KnowledgeState, Lexeme
    ids = s.execute(select(KnowledgeState.item_id).where(
        KnowledgeState.user == user, KnowledgeState.language == lang,
        KnowledgeState.item_type == "lexeme",
        KnowledgeState.channel == estimator.OVERALL,
        KnowledgeState.status != "unseen")).scalars().all()
    if not ids:
        return set()
    rows = s.execute(select(Lexeme).where(Lexeme.id.in_(ids))).scalars().all()
    known = set()
    for lx in rows:
        known.add(lx.lemma)
        if lx.lemma_reading:
            known.add(lx.lemma_reading)
        for sp in (lx.spellings or []):
            known.add(sp)
    return known


def _tl_words(text: str, lang: str) -> list[str]:
    """Target-language word candidates for the chip filter, per script."""
    if lang == "ja":
        return re.findall(r"[぀-ヿ一-鿿ー]+", text)
    if lang == "ko":
        return re.findall(r"[가-힣]+", text)
    return re.findall(r"[A-Za-zÀ-ÿ]+", text)


def filter_chips(chips: list[dict], known: set[str], lang: str = "ja") -> list[dict]:
    """The Basics Chat hard rule: chips from known words only (has a fixture)."""
    known_lower = {k.lower() for k in known}
    out = []
    for c in chips or []:
        text = c.get("text", "")
        words = _tl_words(text, lang)
        ok = True
        for w in words:
            if w in ALWAYS_OK_CHIPS or w.lower() in ALWAYS_OK_CHIPS or \
                    w in known or w.lower() in known_lower:
                continue
            # tolerate pure-particle fragments and tiny grammar glue
            if len(w) <= 2 and not re.search(r"[一-鿿]", w):
                continue
            if any(k in w for k in known if len(k) >= 2):
                continue
            ok = False
            break
        if ok:
            out.append(c)
    return out


@router.get("/basics-chat", response_class=HTMLResponse)
def basics_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "chat.html", active="basics_chat",
                           chat_kind="basics")


@router.get("/api/basics/stream")
def stream(lang: str = "ja", user: int = 1):
    def gen():
        with session_scope() as s:
            prof = render.get_profile(s, user, lang)
            stage = _stage(prof) if prof else 0
            u = s.get(User, user)
            native = u.native_language if u else "en"
            settings = (s.get(Language, lang).settings or {})
            known = _known_set(s, user, lang)
            system = prompts.load(lang, "converse_basics",
                                  TEACHER_NAME=settings.get("teacher_name", "先生"),
                                  STAGE=stage,
                                  NATIVE_NAME=NATIVE_NAMES.get(native, native),
                                  DOSSIER=memories.dossier(s, user, lang),
                                  KNOWN_WORDS="・".join(list(known)[:60]) or "（none yet）")
            history = s.execute(select(ChatMessage).where(
                ChatMessage.user == user, ChatMessage.language == lang,
                ChatMessage.chat == "basics").order_by(ChatMessage.id.desc())
                .limit(20)).scalars().all()[::-1]
        msgs = [{"role": "system", "content": system}]
        for m in history:
            msgs.append({"role": "assistant" if m.role == "teacher" else "user",
                         "content": m.text})
        if not history:
            msgs.append({"role": "user", "content":
                         "(first ever session — introduce yourself in the "
                         "student's language, warmly, one line, then the "
                         "first sandwich question)"})
        text_parts = []
        try:
            for chunk in providers.deepseek_stream(msgs, temperature=1.0,
                                                   max_tokens=600):
                if chunk.get("delta"):
                    text_parts.append(chunk["delta"])
                    yield "data: " + json.dumps({"delta": chunk["delta"]},
                                                ensure_ascii=False) + "\n\n"
        except providers.SpendHalted:
            yield "data: " + json.dumps({"error": "cap"}) + "\n\n"
            return
        except providers.ProviderError:
            yield "data: " + json.dumps({"error": "provider"}) + "\n\n"
            return
        text = "".join(text_parts).strip()
        if not text:
            yield "data: " + json.dumps({"error": "empty"}) + "\n\n"
            return
        with session_scope() as s:
            msg = ChatMessage(user=user, language=lang, chat="basics",
                              role="teacher", text=text)
            s.add(msg)
            s.flush()
            mid = msg.id
            _update_signals(s, user, lang)
        yield "data: " + json.dumps({"saved": mid}) + "\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@router.post("/api/basics/annotate/{msg_id}")
def annotate(msg_id: int, lang: str = "ja", user: int = 1):
    try:
        result = twopass.annotate_teacher_turn(user, lang, msg_id)
    except Exception as e:
        return {"error": "annotate_failed", "detail": str(e)[:200]}
    if result.get("chips"):
        with session_scope() as s:
            known = _known_set(s, user, lang)
            filtered = filter_chips(result["chips"], known, lang)
            msg = s.get(ChatMessage, msg_id)
            if msg:
                msg.chips = filtered
        result["chips"] = filtered
    return result


@router.post("/api/basics/send")
async def send(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), b.get("lang", "ja")
    text = (b.get("text") or "").strip()
    if not text:
        return {"error": "empty"}
    from_chip = bool(b.get("from_chip"))
    with session_scope() as s:
        prev = s.execute(select(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == lang,
            ChatMessage.chat == "basics", ChatMessage.role == "teacher")
            .order_by(ChatMessage.id.desc())).scalars().first()
        msg = ChatMessage(user=user, language=lang, chat="basics",
                          role="student", text=text,
                          meta={"source": "chip" if from_chip else "typed"})
        s.add(msg)
        s.flush()
        msg_id, prev_text = msg.id, prev.text if prev else ""
        prof = render.get_profile(s, user, lang)
        stage = _stage(prof) if prof else 0

    def retro():
        try:
            from app.services import languages
            res = twopass.annotate_student_reply(user, lang, msg_id, prev_text)
            # sponsor override (session 6): the rewrite card shows at EVERY
            # stage — at S0 an English message earns its full target-language
            # rendering, which IS the sandwich lesson (supersedes the
            # ✎-off-at-S0/S1 ledger entry)
            with session_scope() as s2:
                _advance_stage(s2, user, lang, res.get("coherent"),
                               typed_ja=not from_chip and
                               languages.has_tl_text(text, lang))
        except Exception:
            pass

    threading.Thread(target=retro, daemon=True).start()
    return {"student_msg_id": msg_id}


@router.post("/api/basics/explain")
async def explain(req: Request):
    """The ？ button: answering is allowed; volunteering never."""
    b = await req.json()
    with session_scope() as s:
        msg = s.get(ChatMessage, b["msg_id"])
        u = s.get(User, b.get("user", 1))
        native = NATIVE_NAMES.get(u.native_language if u else "en", "English")
        text = msg.text if msg else ""
    if not text:
        return {"explanation": ""}
    res = providers.deepseek_chat([
        {"role": "system", "content":
            f"A beginner asks what this Japanese-teacher message means and how "
            f"it works. Explain briefly and plainly in {native} — 2-3 sentences, "
            f"no jargon, no lecture. Message: {text}"},
    ], temperature=0.3, max_tokens=300)
    return {"explanation": res["text"]}


def _advance_stage(s, user, lang, coherent, typed_ja: bool):
    """Stage ladder: climb after consecutive coherent exchanges (self-typed
    Japanese counts double); descend immediately on confusion."""
    prof = render.get_profile(s, user, lang)
    if not prof:
        return
    snap = dict(prof.trigger_snapshot or {})
    good = snap.get("basics_good", 0)
    stage = int(snap.get("basics_stage", 0))
    if coherent is False:
        stage = max(0, stage - 1)
        good = 0
    elif coherent:
        good += 2 if typed_ja else 1
        if good >= 4 and stage < 3:
            stage += 1
            good = 0
    snap["basics_stage"] = stage
    snap["basics_good"] = good
    prof.trigger_snapshot = snap


def _update_signals(s, user, lang):
    """Graduation signals: teacher's TL share + student's typed share."""
    from app.services import languages
    rows = s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == lang,
        ChatMessage.chat == "basics").order_by(ChatMessage.id.desc())
        .limit(24)).scalars().all()
    teacher = [m.text for m in rows if m.role == "teacher"]
    students = [m for m in rows if m.role == "student"]
    tl_share = min(1.0, languages.tl_share("".join(teacher), lang)) \
        if teacher else 0.0
    typed = [m for m in students if (m.meta or {}).get("source") == "typed"
             and languages.has_tl_text(m.text, lang)]
    typed_share = len(typed) / max(1, len(students)) if students else 0.0
    prof = render.get_profile(s, user, lang)
    if prof:
        snap = dict(prof.trigger_snapshot or {})
        snap["tl_share"] = round(tl_share, 3)
        snap["typed_share"] = round(typed_share, 3)
        snap["basics_last_day"] = dt.date.today().isoformat()
        prof.trigger_snapshot = snap
