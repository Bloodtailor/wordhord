"""Word Services routes — the popover API every screen consumes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from app.core.db import session_scope
from app.core import evidence
from app.platform import language_registry, providers
from app.services import languages, tts_cache, words
from app.web import render

router = APIRouter(prefix="/api/words")

MANIFEST = {
    "id": "word_services",
    "title": "Word Services",
    "emoji": "🔍",
    "href": "",
    "kind": "core",
    "wing": "both",
    "unlock": {},
    "home": False,
}


@router.get("/popover")
def get_popover(lexeme_id: int, sense_id: int | None = None,
                lang: str = Depends(render.lang_param), user: int = 1):
    with session_scope() as s:
        return words.popover(s, user, lang, lexeme_id, sense_id)


@router.post("/reveal")
async def post_reveal(req: Request):
    """The client says HOW the word was met — a sense, never a channel
    name. `read_kanji_ctx` is a fact about Japanese, and the browser used
    to send it for every language."""
    b = await req.json()
    lang = languages.req_lang(b)
    with session_scope() as s:
        words.reveal(s, b.get("user", 1), lang, b["lexeme_id"],
                     channel=language_registry.channel(
                         lang, b.get("sense", "read")),
                     activity=b.get("activity", "chat"),
                     context_ref=b.get("context_ref", ""))
    return {"ok": True}


@router.post("/furigana_peek")
async def post_peek(req: Request):
    b = await req.json()
    with session_scope() as s:
        lang = languages.req_lang(b)
        evidence.post(s, user=b.get("user", 1), language=lang,
                      item_type="lexeme", item_id=b["lexeme_id"],
                      channel=language_registry.channel(lang),
                      signal="furigana_peek",
                      activity=b.get("activity", "chat"),
                      context_ref=b.get("context_ref", ""))
    return {"ok": True}


@router.post("/stt")
async def post_stt(user: int = Form(1), lang: str = Form(""),
                   audio: UploadFile = File(...)):
    """The core ear (Step 10): any room may transcribe the learner's
    speech. The mic itself is `UI.mic` in `ui.js`; this is the server half
    of the seam. Always sends the active language as the STT hint — a
    short clip without one gets language-ID'd almost at random (measured
    2026-08-04)."""
    lang = languages.resolve(lang, user)
    data = await audio.read()
    if not data:
        return {"error": "empty"}
    try:
        out = providers.elevenlabs_stt(
            data, mime=audio.content_type or "audio/webm",
            language_code=lang)
    except Exception as e:
        return {"error": str(e)[:200]}
    return {"text": (out.get("text") or "").strip(),
            "language_code": out.get("language_code", "")}


@router.post("/learn")
async def post_learn(req: Request):
    b = await req.json()
    with session_scope() as s:
        added = words.learn_this(s, b.get("user", 1), languages.req_lang(b),
                                 b["lexeme_id"], intent=b.get("intent", "whole-word"),
                                 intent_context=b.get("intent_context", ""),
                                 source=b.get("source", "click"))
    return {"ok": True, "added": added}


@router.post("/blackbook")
async def post_blackbook(req: Request):
    b = await req.json()
    with session_scope() as s:
        added = words.add_black_book(s, b.get("user", 1), languages.req_lang(b),
                                     b["lexeme_id"], note=b.get("note", ""))
    return {"ok": True, "added": added}


@router.get("/explain")
def get_explain(lexeme_id: int, user: int = 1):
    with session_scope() as s:
        return evidence.explain(s, user, "lexeme", lexeme_id)


@router.post("/mine")
async def mine(req: Request):
    """Sentence mining — the ⛏ verb (long-press, popover, or pickaxe drag).
    Default destination: a cloze flashcard — the LLM picks the containing
    SENTENCE out of the mined text (not the whole paragraph) and enriches
    the back; the card forms in the background so the strike feels instant.
    Optional: a Dojo line."""
    import threading
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    sentence = (b.get("sentence") or "").strip()
    word = (b.get("word") or "").strip()
    if not sentence:
        return {"error": "empty"}
    lexeme_id, context_ref = b.get("lexeme_id") or 0, b.get("context_ref", "")

    def worker():
        try:
            words.mine_card(user, lang, sentence, word,
                            lexeme_id=lexeme_id, context_ref=context_ref)
        except Exception:
            pass  # never let a background enrichment crash surface
    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "forming": True}


@router.post("/learn_phrase")
async def learn_phrase(req: Request):
    """Highlight → 'learn this phrase': the selection becomes a flashcard
    (front = phrase, back = LLM gloss/translation), made in the background.
    This replaces the popover's per-word 'this phrase' intent."""
    import threading
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    phrase = (b.get("phrase") or "").strip()[:120]
    if not phrase:
        return {"error": "empty"}
    context_ref = b.get("context_ref", "")
    context_text = b.get("context") or ""
    if not context_text and context_ref.startswith("chatmsg:"):
        # the server's copy of the message is clean (no furigana glyphs)
        from app.services import transcript
        with session_scope() as s:
            msg = transcript.get(s, int(context_ref.split(":", 1)[1] or 0))
            context_text = msg.text if msg else ""

    def worker():
        try:
            words.phrase_card(user, lang, phrase, context_text=context_text,
                              context_ref=context_ref)
        except Exception:
            pass
    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "forming": True}


@router.post("/annotate")
async def annotate_text(req: Request):
    """Universal text → decorated envelope for any UI surface (flashcards,
    pencil rewrites, definitions…): every string of target-language text
    renders through the same Word Services machinery. Cached in the content
    pool (kind=ui_text) so each unique text annotates once, ever."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    text = (b.get("text") or "").strip()[:500]
    if not text:
        return {"error": "empty"}
    from app.services import authoring
    env = authoring.annotated_ui_text(lang, text)
    if env is None:
        return {"error": "annotate_failed"}
    with session_scope() as s:
        return {"envelope": words.decorate_envelope(s, user, env, lang)}


@router.post("/define")
async def define(req: Request):
    """📖 target-language definition built from the learner's known words."""
    b = await req.json()
    return words.tl_definition(b.get("user", 1), languages.req_lang(b),
                               int(b.get("lexeme_id") or 0))


@router.post("/custom_card")
async def custom_card(req: Request):
    """Ask-teacher's card maker: point at a fragment, describe the card you
    want, get it designed + filed. Synchronous — the panel shows the result
    so the student can see what they'll be reviewing."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    fragment = (b.get("fragment") or "").strip()
    request_text = (b.get("request") or "").strip()
    if not fragment and not request_text:
        return {"error": "empty"}
    context_ref = b.get("context_ref", "")
    context_text = ""
    if context_ref.startswith("chatmsg:"):
        from app.services import transcript
        with session_scope() as s:
            msg = transcript.get(s, int(context_ref.split(":", 1)[1] or 0))
            context_text = msg.text if msg else ""
    return words.custom_card(user, lang, fragment, request_text,
                             context_text=context_text,
                             teacher_note=(b.get("teacher_note") or "")[:600],
                             context_ref=context_ref)


@router.get("/audio")
def get_audio(text: str = Query(..., max_length=500), lang: str = Depends(render.lang_param),
              speed: float = 1.0, voice: str | None = None):
    path = tts_cache.speak(text, lang, voice=voice, speed=speed)
    if path is None:
        return HTMLResponse(status_code=503,
                            content="audio unavailable (degraded or offline)")
    return FileResponse(path, media_type="audio/mpeg")
