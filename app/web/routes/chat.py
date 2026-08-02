"""Chat routes — the sun. Two-pass: /send saves the student message and
retro-annotates in background; /stream streams pass 1; /annotate runs pass 2.
History restore re-requests annotation for teacher turns missing envelopes
(punch #5)."""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.db import session_scope
from app.core.models import ChatMessage, Card
from app.engine import prompts, twopass
from app.services import languages, memories, providers
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": 'chat',
    "title": 'Chat',
    "emoji": '💬',
    "href": '/chat',
    "kind": 'core',
    "wing": 'main',
    "unlock": {},
    "home": False,
}


@router.get("/chat")
def chat_page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "chat.html", active="chat",
                           chat_kind="main")


@router.get("/api/chat/history")
def history(chat: str = "main", lang: str = Depends(render.lang_param), user: int = 1, limit: int = 60):
    with session_scope() as s:
        rows = s.execute(select(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == lang,
            ChatMessage.chat == chat).order_by(ChatMessage.id.desc())
            .limit(limit)).scalars().all()[::-1]
        from app.services import words
        out = []
        for m in rows:
            env = m.envelope
            if env and m.role == "teacher":
                env = words.decorate_envelope(s, user, env, lang)
            out.append({"id": m.id, "role": m.role, "text": m.text,
                        "envelope": env, "pencil": m.pencil, "chips": m.chips,
                        "needs_annotate": m.role == "teacher" and not m.envelope})
        return {"messages": out}


@router.post("/api/chat/send")
async def send(req: Request):
    b = await req.json()
    user, lang, chat = b.get("user", 1), languages.req_lang(b), b.get("chat", "main")
    text = (b.get("text") or "").strip()
    if not text:
        return {"error": "empty"}
    with session_scope() as s:
        prev_teacher = s.execute(select(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == lang,
            ChatMessage.chat == chat, ChatMessage.role == "teacher")
            .order_by(ChatMessage.id.desc())).scalars().first()
        msg = ChatMessage(user=user, language=lang, chat=chat, role="student",
                          text=text)
        s.add(msg)
        s.flush()
        msg_id, prev_text = msg.id, prev_teacher.text if prev_teacher else ""

    def retro():
        try:
            twopass.annotate_student_reply(user, lang, msg_id, prev_text)
        except Exception:
            pass  # underdetermined/offline: reply stays plain, never blocks
        try:
            # periodic living documents (every N messages; single-flight):
            # interests & facts, then the learning profile — chat mode is
            # the profile's ONLY trigger by design
            memories.maybe_update_facts(user, lang)
            memories.maybe_update_profile(user, lang)
        except Exception:
            pass

    threading.Thread(target=retro, daemon=True).start()
    return {"student_msg_id": msg_id}


@router.get("/api/chat/stream")
def stream(chat: str = "main", lang: str = Depends(render.lang_param), user: int = 1):
    """SSE: pass-1 teacher turn. Emits delta events, then 'saved' with id."""
    def gen():
        text_parts = []
        try:
            for chunk in twopass.converse_stream(user, lang, chat):
                if chunk.get("delta"):
                    text_parts.append(chunk["delta"])
                    yield "data: " + json.dumps({"delta": chunk["delta"]},
                                                ensure_ascii=False) + "\n\n"
        except providers.SpendHalted:
            yield "data: " + json.dumps({"error": "cap"}) + "\n\n"
            return
        except providers.ProviderError as e:
            yield "data: " + json.dumps({"error": "provider",
                                         "detail": str(e)[:120]}) + "\n\n"
            return
        text = "".join(text_parts).strip()
        if not text:
            yield "data: " + json.dumps({"error": "empty"}) + "\n\n"
            return
        with session_scope() as s:
            msg = ChatMessage(user=user, language=lang, chat=chat,
                              role="teacher", text=text)
            s.add(msg)
            s.flush()
            mid = msg.id
        yield "data: " + json.dumps({"saved": mid}) + "\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@router.post("/api/chat/annotate/{msg_id}")
def annotate(msg_id: int, lang: str = Depends(render.lang_param), user: int = 1):
    """Pass 2 on a teacher turn (also the history-repair path)."""
    try:
        return twopass.annotate_teacher_turn(user, lang, msg_id)
    except Exception as e:
        return {"error": "annotate_failed", "detail": str(e)[:200]}


@router.get("/api/chat/message/{msg_id}")
def get_message(msg_id: int, user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        m = s.get(ChatMessage, msg_id)
        if not m:
            return {"error": "not found"}
        return {"id": m.id, "role": m.role, "text": m.text, "pencil": m.pencil,
                "chips": m.chips, "annotated": bool(m.envelope)}


@router.post("/api/chat/queue_pattern")
async def queue_pattern(req: Request):
    """✎ footer: the pattern becomes a recall card directly (its sentence
    pair IS the card — DECISIONS-BUILD)."""
    b = await req.json()
    with session_scope() as s:
        s.add(Card(user=b.get("user", 1), language=languages.req_lang(b),
                   item_type="pattern", item_id=0, card_type="recall",
                   front=b.get("original", ""), back=b.get("rewrite", ""),
                   context_ref=f"chatmsg:{b.get('msg_id', 0)}"))
    return {"ok": True}


@router.post("/api/chat/close")
async def close(req: Request):
    b = await req.json()
    lang = languages.req_lang(b)
    twopass.close_session(b.get("user", 1), lang, b.get("chat", "main"))
    from app.services import scheduler
    scheduler.kick_async(lang)  # session close = top-up moment (build bible)
    return {"ok": True}


@router.get("/api/chat/cefr")
def cefr(lang: str = Depends(render.lang_param), user: int = 1, chat: str = "main"):
    with session_scope() as s:
        rows = s.execute(select(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == lang,
            ChatMessage.chat == chat).order_by(ChatMessage.id.desc())
            .limit(40)).scalars().all()[::-1]
        transcript = "\n".join(
            f"{'T' if m.role == 'teacher' else 'S'}: {m.text}" for m in rows)
    if len(transcript) < 40:
        return {"skills": [], "note": "not enough conversation yet"}
    raw = providers.deepseek_chat([
        {"role": "user", "content": prompts.load(lang, "cefr_review",
                                                 TRANSCRIPT=transcript[:8000])},
    ], json_mode=True, temperature=0.2, max_tokens=1500)["text"]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"skills": [], "note": "review unavailable"}


@router.get("/api/chat/memories")
def get_memories(lang: str = Depends(render.lang_param), user: int = 1):
    """The facts document (single text) — edit it in Atlas → About you."""
    with session_scope() as s:
        f = memories.get_facts(s, user, lang)
    return {"facts": f["text"], "updated": f["updated"]}


@router.post("/api/chat/memories/edit")
async def edit_memory(req: Request):
    b = await req.json()
    with session_scope() as s:
        memories.edit(s, b["id"], text=b.get("text"),
                      delete=bool(b.get("delete")))
    return {"ok": True}


@router.post("/api/chat/translate")
async def translate(req: Request):
    """🌐 on a teacher bubble: the whole turn in the student's native
    language. Cached on the message — repeat looks are free."""
    b = await req.json()
    user = b.get("user", 1)
    with session_scope() as s:
        msg = s.get(ChatMessage, b["msg_id"])
        if msg is None:
            return {"error": "not found"}
        cached = (msg.meta or {}).get("translation")
        if cached:
            return {"translation": cached, "cached": True}
        text = msg.text
        native = languages.native_name(s, user)
    res = providers.deepseek_chat([
        {"role": "system", "content":
            f"Translate this language-teacher's message into natural "
            f"{native}. Translate ONLY — no commentary, no romanization "
            f"guides. Keep emoji where they appear."},
        {"role": "user", "content": text},
    ], temperature=0.2, max_tokens=500)
    translation = res["text"].strip()
    with session_scope() as s:
        msg = s.get(ChatMessage, b["msg_id"])
        if msg is not None:
            msg.meta = {**(msg.meta or {}), "translation": translation}
            # needing the whole turn translated = out of the +1 zone; the
            # ladder descends NOW (repeat looks hit the cache, no re-signal)
            if msg.role == "teacher":
                from app.core.models import Profile
                prof = s.execute(select(Profile).where(
                    Profile.user == user, Profile.language == msg.language,
                    Profile.archived == False)).scalars().first()  # noqa: E712
                if prof is not None:
                    twopass.update_register(s, prof, reveal_rate=None,
                                            coherent=None, said_confused=True)
    return {"translation": translation, "cached": False}


@router.post("/api/chat/ask_teacher")
async def ask_teacher(req: Request):
    """Highlight-and-ask: a side-channel question about a fragment of a
    teacher turn ("is this a set phrase?", "why this particle?") answered
    in the student's native language — the conversation itself never sees
    it, so asking never interrupts the flow."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    fragment = (b.get("fragment") or "").strip()[:200]
    question = (b.get("question") or "").strip()[:300]
    if not fragment or not question:
        return {"error": "empty"}
    with session_scope() as s:
        msg = s.get(ChatMessage, b.get("msg_id") or 0)
        native = languages.native_name(s, user)
        if msg is not None:
            full_text = msg.text
            recent = s.execute(select(ChatMessage).where(
                ChatMessage.user == user, ChatMessage.language == lang,
                ChatMessage.chat == msg.chat, ChatMessage.id <= msg.id)
                .order_by(ChatMessage.id.desc()).limit(6)).scalars().all()[::-1]
            context = "\n".join(
                f"{'Teacher' if m.role == 'teacher' else 'Student'}: {m.text[:200]}"
                for m in recent)
        else:
            # non-chat rooms (drill reveals…) send their own context text
            full_text = (b.get("context") or "")[:800]
            context = full_text or "(a standalone sentence from an exercise)"
    res = providers.deepseek_chat([
        {"role": "system", "content":
            f"You are a patient language teacher's assistant. The student "
            f"highlighted a fragment of the teacher's message and asked a "
            f"question about it. Answer in plain {native}, 2-4 sentences, "
            f"concrete and honest — name the grammar point or set phrase if "
            f"there is one, say so plainly if there isn't. No lecture."},
        {"role": "user", "content":
            f"CONVERSATION:\n{context}\n\n"
            f"HIGHLIGHTED FRAGMENT: 「{fragment}」\n"
            f"(from the teacher's message: {full_text[:300]})\n\n"
            f"STUDENT'S QUESTION: {question}"},
    ], temperature=0.3, max_tokens=400)
    answer = res["text"].strip()
    with session_scope() as s:
        # kept for the learning profile: what needed explaining, and how
        memories.log_ask(s, user, lang, fragment, question, answer)
    return {"answer": answer}
