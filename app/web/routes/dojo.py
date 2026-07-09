"""Shadowing Dojo — chase your own voice. Runtime-gated: first entry runs
the voice-setup wizard and V-3 LIVE (ASR accuracy on THIS student's voice
decides full-ASR vs verified-transcript feedback). No scores, ever —
observations only."""
from __future__ import annotations

import datetime as dt
import json

from fastapi import APIRouter, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core import config, evidence
from app.core.db import get_state, session_scope, set_state
from app.core.models import Content, PronArchive
from app.engine import rulebook
from app.services import content_pool, providers, tts_cache
from app.web import render

router = APIRouter()

WIZARD_LINES = ["こんにちは、よろしくおねがいします。",
                "きょうは いい てんきですね。",
                "にほんごを べんきょうしています。"]


def _wizard_key(user, lang):
    return f"dojo_wizard:{user}:{lang}"


@router.get("/dojo", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "dojo.html", active="dojo")


@router.get("/api/dojo/state")
def state(user: int = 1, lang: str = "ja"):
    with session_scope() as s:
        wiz = get_state(s, _wizard_key(user, lang)) or {}
    return {"setup_done": bool(wiz.get("done")),
            "feedback_mode": wiz.get("feedback_mode"),
            "v3_accuracy": wiz.get("v3_accuracy"),
            "voice": wiz.get("voice", "stock"),
            "wizard_lines": WIZARD_LINES,
            "elevenlabs": bool(config.ELEVENLABS_API_KEY)}


@router.post("/api/dojo/wizard")
async def wizard(user: int = Form(1), lang: str = Form("ja"),
                 line_index: int = Form(...),
                 audio: UploadFile = File(...)):
    """One wizard recording. After the last line: V-3 runs live."""
    data = await audio.read()
    rec_dir = config.RECORDINGS_DIR / f"user{user}"
    rec_dir.mkdir(parents=True, exist_ok=True)
    path = rec_dir / f"wizard-{line_index}.webm"
    path.write_bytes(data)
    with session_scope() as s:
        wiz = get_state(s, _wizard_key(user, lang)) or {"recordings": {}}
        wiz.setdefault("recordings", {})[str(line_index)] = str(path)
        set_state(s, _wizard_key(user, lang), wiz)
    if line_index < len(WIZARD_LINES) - 1:
        return {"ok": True, "next": line_index + 1}
    # --- V-3, live: ASR each recording, measure word accuracy vs script ---
    results = []
    with session_scope() as s:
        wiz = get_state(s, _wizard_key(user, lang)) or {}
    for idx, script in enumerate(WIZARD_LINES):
        p = (wiz.get("recordings") or {}).get(str(idx))
        if not p:
            continue
        try:
            stt = providers.elevenlabs_stt(open(p, "rb").read())
            heard = rulebook.normalize_kana(stt.get("text", ""))
            want_words = [w for w in script.replace("。", "").split() if w]
            hits = sum(1 for w in want_words
                       if rulebook.normalize_kana(w) in heard)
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


@router.get("/api/dojo/lines")
def lines(user: int = 1, lang: str = "ja"):
    """Suggested lines: pool sentences containing due/queue words."""
    with session_scope() as s:
        rows = content_pool.query(s, "drill_item", lang, limit=10)
        extra = content_pool.query(s, "tutor_turn", lang, limit=5)
        out = []
        for r in rows + extra:
            text = r.text
            if 6 <= len(text) <= 60:
                out.append({"content_id": r.id, "text": text})
        # sentence-mining deliveries
        mined = get_state(s, f"dojo_mined:{user}:{lang}") or []
        for m in mined[-5:]:
            out.insert(0, {"content_id": None, "text": m})
    return {"lines": out[:12]}


@router.post("/api/dojo/attempt")
async def attempt(user: int = Form(1), lang: str = Form("ja"),
                  line: str = Form(...), mode: str = Form("echo"),
                  confirmed_text: str = Form(""),
                  audio: UploadFile = File(...)):
    """One take: STT → per-word match (or verified-transcript confirmation
    round-trip) → coaching observations, never scores."""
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
    heard_norm = rulebook.normalize_kana(heard_text)
    words = [w for w in line.replace("。", "").replace("、", " ").split() if w] \
        or [line.strip("。")]
    matches = [{"word": w,
                "hit": rulebook.normalize_kana(w) in heard_norm}
               for w in words]
    hit_rate = sum(1 for m in matches if m["hit"]) / max(1, len(matches))
    observations = []
    if config.GEMINI_API_KEY and heard_text:
        try:
            import base64
            res = providers.gemini_generate(
                "A Japanese learner shadowed this line: " + line +
                "\nGive at MOST two short coaching observations about their "
                "pronunciation/prosody (audio attached) — friendly, concrete, "
                "no scores, no grades. Reply JSON {\"observations\": [\"...\"]}",
                json_mode=True, image_b64=base64.b64encode(data).decode(),
                image_mime="audio/webm")
            observations = json.loads(res["text"]).get("observations", [])[:2]
        except Exception:
            observations = []
    with session_scope() as s:
        s.add(PronArchive(user=user, language=lang, text=line,
                          audio_path=str(path), kind="dojo",
                          meta={"mode": mode, "hit_rate": round(hit_rate, 2)}))
        # produce evidence on the line's known words when the take landed
        if hit_rate >= 0.7:
            rows = s.execute(select(Content).where(
                Content.text == line, Content.language == lang)).scalars().first()
            if rows:
                for tok in rows.envelope.get("tokens", [])[:20]:
                    if tok.get("lexeme_id") and rulebook.is_content_word(tok):
                        evidence.post(s, user=user, language=lang,
                                      item_type="lexeme", item_id=tok["lexeme_id"],
                                      channel="produce", signal="shadow_pass",
                                      activity="dojo")
    return {"heard": heard_text, "matches": matches,
            "hit_rate": round(hit_rate, 2), "observations": observations}
