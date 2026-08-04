"""Shadowing Dojo — chase your own voice. Runtime-gated: first entry runs
the voice-setup wizard and V-3 LIVE (ASR accuracy on THIS student's voice
decides full-ASR vs verified-transcript feedback). No scores, ever —
observations only."""
from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse

from app.core import config, evidence
from app.core.db import get_state, session_scope, set_state
from app.engine.tokens import is_content_word
from app.platform import language_registry
from app.services import content_pool, languages, pronunciation
from app.platform import language_modules, providers
from app.web import render

router = APIRouter()



CONTENT = Path(__file__).parent / "content"


@lru_cache(maxsize=8)
def wizard_lines(lang: str) -> list[str]:
    """The three lines the learner reads aloud once so V-3 can measure ASR
    accuracy on THIS voice.

    Authored per language, in `content/<lang>/wizard.json` — the shape the
    Reader's canon set. They used to be three Japanese sentences hardcoded
    here, which meant a Korean learner was asked to read Japanese aloud and
    then had their microphone judged on the result. A language with no file
    gets none, and the room says so rather than measuring nonsense.
    """
    p = CONTENT / lang / "wizard.json"
    if not p.exists():
        return []
    return list(json.loads(p.read_text(encoding="utf-8")).get("lines", []))


def _wizard_key(user, lang):
    return f"dojo_wizard:{user}:{lang}"


def _voice_key(user):
    return f"dojo_voice:{user}"


@router.get("/dojo", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "dojo.html", active="dojo")


@router.get("/api/dojo/state")
def state(user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        wiz = get_state(s, _wizard_key(user, lang)) or {}
        voice_id = get_state(s, _voice_key(user)) or ""
    lines = wizard_lines(lang)
    return {"setup_done": bool(wiz.get("done")),
            "feedback_mode": wiz.get("feedback_mode"),
            "v3_accuracy": wiz.get("v3_accuracy"),
            "voice_id": voice_id,
            "wizard_lines": lines,
            # honest, rather than measuring a microphone against the wrong
            # language: no authored setup lines, no Dojo for this language
            "unavailable": "" if lines else
                           f"The Dojo needs setup lines in "
                           f"{language_registry.name_en(lang)} before it can "
                           f"listen to you, and none are installed yet.",
            "elevenlabs": bool(config.ELEVENLABS_API_KEY)}


@router.post("/api/dojo/voice")
async def set_voice(req: Request):
    """The student's own trained ElevenLabs voice ID — the model clips they
    shadow are generated in their own voice instead of the stock teacher
    voice. Empty string clears it back to the stock voice."""
    b = await req.json()
    user = b.get("user", 1)
    voice_id = str(b.get("voice_id", "")).strip()
    with session_scope() as s:
        set_state(s, _voice_key(user), voice_id)
    return {"ok": True, "voice_id": voice_id}


@router.post("/api/dojo/wizard")
async def wizard(user: int = Form(1), lang: str = Form(""),
                 line_index: int = Form(...),
                 audio: UploadFile = File(...)):
    """One wizard recording. After the last line: V-3 runs live."""
    lang = languages.resolve(lang, user)
    data = await audio.read()
    rec_dir = config.RECORDINGS_DIR / f"user{user}"
    rec_dir.mkdir(parents=True, exist_ok=True)
    path = rec_dir / f"wizard-{line_index}.webm"
    path.write_bytes(data)
    with session_scope() as s:
        wiz = get_state(s, _wizard_key(user, lang)) or {"recordings": {}}
        wiz.setdefault("recordings", {})[str(line_index)] = str(path)
        set_state(s, _wizard_key(user, lang), wiz)
    lines = wizard_lines(lang)
    if line_index < len(lines) - 1:
        return {"ok": True, "next": line_index + 1}
    # --- V-3, live: ASR each recording, measure word accuracy vs script ---
    results = []
    with session_scope() as s:
        wiz = get_state(s, _wizard_key(user, lang)) or {}
    for idx, script in enumerate(lines):
        p = (wiz.get("recordings") or {}).get(str(idx))
        if not p:
            continue
        try:
            stt = providers.elevenlabs_stt(open(p, "rb").read())
            heard = language_modules.normalize_for_compare(lang, stt.get("text", ""))
            want_words = [w for w in script.replace("。", "").split() if w]
            hits = sum(1 for w in want_words
                       if language_modules.normalize_for_compare(lang, w) in heard)
            results.append(hits / max(1, len(want_words)))
        except Exception:
            results.append(0.0)
    accuracy = round(sum(results) / max(1, len(results)), 3) if results else 0.0
    mode = "full_asr" if accuracy >= 0.8 else "verified_transcript"
    with session_scope() as s:
        wiz = get_state(s, _wizard_key(user, lang)) or {}
        wiz.update({"done": True, "v3_accuracy": accuracy,
                    "feedback_mode": mode, "voice": "stock",
                    "measured_at": dt.datetime.now().isoformat()})
        set_state(s, _wizard_key(user, lang), wiz)
        set_state(s, "audit_v3", {"accuracy": accuracy, "mode": mode,
                                  "note": "measured live at Dojo first use",
                                  "ts": dt.datetime.now().isoformat()})
    return {"ok": True, "done": True, "v3_accuracy": accuracy,
            "feedback_mode": mode}


@router.post("/api/dojo/mine")
async def mine(req: Request):
    """Send a sentence you met anywhere into the Dojo's practice set.

    The writer used to be a `to == "dojo"` branch inside core's
    `/api/words/mine`, which meant Word Services knew a room by name. It is
    the Dojo’s endpoint now, and it goes when the folder does.

    **⛑ Half-built, and it was already:** `practice_set` below reads these
    mined lines, but no surface has ever offered the action — nothing in the
    UI sent `to: "dojo"`. Wiring the ⛏ menu to it is a small, wanted
    follow-up (sentence mining is core, per Aaron 2026-08-02).
    """
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    sentence = (b.get("sentence") or "").strip()
    if not sentence:
        return {"error": "empty"}
    with session_scope() as s:
        mined = get_state(s, f"dojo_mined:{user}:{lang}") or []
        mined.append(sentence)
        set_state(s, f"dojo_mined:{user}:{lang}", mined[-20:])
    return {"ok": True}


SET_SIZE = 10


@router.get("/api/dojo/set")
def practice_set(user: int = 1, lang: str = Depends(render.lang_param)):
    """A fresh set of SET_SIZE sentences: pool sentences containing
    due/queue words, freshest sentence-mining deliveries first. Worked
    through one at a time, in order, at the student's own pace."""
    with session_scope() as s:
        rows = content_pool.query(s, "drill_item", lang, limit=12)
        extra = content_pool.query(s, "tutor_turn", lang, limit=6)
        out, seen = [], set()
        for r in rows + extra:
            text = r.text
            if 6 <= len(text) <= 60 and text not in seen:
                seen.add(text)
                out.append({"content_id": r.id, "text": text})
        # sentence-mining deliveries lead the set — freshest first
        mined = get_state(s, f"dojo_mined:{user}:{lang}") or []
        for m in reversed(mined[-5:]):
            if m not in seen:
                seen.add(m)
                out.insert(0, {"content_id": None, "text": m})
    return {"lines": out[:SET_SIZE]}


@router.post("/api/dojo/attempt")
async def attempt(user: int = Form(1), lang: str = Form(""),
                  line: str = Form(...), mode: str = Form("echo"),
                  confirmed_text: str = Form(""),
                  audio: UploadFile = File(...)):
    """One take: STT → per-word match (or verified-transcript confirmation
    round-trip) → coaching observations, never scores."""
    lang = languages.resolve(lang, user)
    data = await audio.read()
    rec_dir = config.RECORDINGS_DIR / f"user{user}"
    rec_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%H%M%S")
    path = rec_dir / f"take-{stamp}.webm"
    path.write_bytes(data)
    heard_text = confirmed_text
    if not heard_text:
        try:
            stt = providers.elevenlabs_stt(data)
            heard_text = stt.get("text", "")
        except Exception:
            heard_text = ""
    heard_norm = language_modules.normalize_for_compare(lang, heard_text)
    words = [w for w in line.replace("。", "").replace("、", " ").split() if w] \
        or [line.strip("。")]
    matches = [{"word": w,
                "hit": language_modules.normalize_for_compare(lang, w) in heard_norm}
               for w in words]
    hit_rate = sum(1 for m in matches if m["hit"]) / max(1, len(matches))
    observations = []
    if config.GEMINI_API_KEY and heard_text:
        try:
            import base64
            res = providers.gemini_generate(
                f"A {language_registry.name_en(lang)} learner shadowed this "
                f"line: " + line +
                "\nGive at MOST two short coaching observations about their "
                "pronunciation/prosody (audio attached) — friendly, concrete, "
                "no scores, no grades. Reply JSON {\"observations\": [\"...\"]}",
                json_mode=True, image_b64=base64.b64encode(data).decode(),
                image_mime="audio/webm")
            observations = json.loads(res["text"]).get("observations", [])[:2]
        except Exception:
            observations = []
    with session_scope() as s:
        pronunciation.record(s, user, lang, text=line, audio_path=str(path),
                             meta={"mode": mode,
                                   "hit_rate": round(hit_rate, 2)})
        # produce evidence on the line's known words when the take landed
        if hit_rate >= 0.7:
            row = content_pool.by_text(s, lang, line)
            if row:
                for tok in row.envelope.get("tokens", [])[:20]:
                    if tok.get("lexeme_id") and is_content_word(tok):
                        evidence.post(s, user=user, language=lang,
                                      item_type="lexeme", item_id=tok["lexeme_id"],
                                      channel="produce", signal="shadow_pass",
                                      activity="dojo")
    return {"heard": heard_text, "matches": matches,
            "hit_rate": round(hit_rate, 2), "observations": observations}
