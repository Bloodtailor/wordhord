"""Settings — the one place plumbing is visible: keys, money, languages,
preferences, data, restart (archive, never delete)."""
from __future__ import annotations

import datetime as dt
import json
import shutil

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy import select

from app.core import config
from app.core.db import session_scope
from app.core.models import Language, Profile, User
from app.services import spend
from app.web import render

router = APIRouter()


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, user: int = 1, lang: str = "ja"):
    with session_scope() as s:
        u = s.get(User, user)
        langs = s.query(Language).all()
        profiles = s.execute(select(Profile).where(
            Profile.user == user)).scalars().all()
        have = {"deepseek": bool(config.DEEPSEEK_API_KEY),
                "elevenlabs": bool(config.ELEVENLABS_API_KEY),
                "gemini": bool(config.GEMINI_API_KEY)}
        # Voices load async via /api/settings/voices — a live provider call
        # here made every visit to Settings hang for seconds.
        return render.page(request, s, "settings.html", active="settings",
                           user=user, language=lang,
                           have_keys=have, spend=spend.summary(),
                           languages=[{"code": l.code, "name": l.name,
                                       "voice": (l.settings or {}).get("teacher_voice"),
                                       "active": any(p.language == l.code and not p.archived
                                                     and p.onboarded for p in profiles)}
                                      for l in langs],
                           archived=[{"id": p.id, "language": p.language,
                                      "created": p.created.strftime("%Y-%m-%d")}
                                     for p in profiles if p.archived],
                           prefs=(u.settings or {}) if u else {},
                           data_dir=str(config.DATA_DIR))


_voices_cache: dict = {"ts": 0.0, "voices": []}


@router.get("/api/settings/voices")
def list_voices():
    """Voice list for the picker — cached 10 min so Settings stays instant."""
    import time
    now = time.time()
    if now - _voices_cache["ts"] > 600:
        try:
            from app.services import providers
            _voices_cache["voices"] = providers.elevenlabs_voices()[:25]
            _voices_cache["ts"] = now
        except Exception:
            _voices_cache["ts"] = now - 540  # brief backoff, retry in 1 min
    return {"voices": _voices_cache["voices"]}


@router.post("/api/settings/caps")
async def set_caps(req: Request):
    b = await req.json()
    if b.get("soft") is not None:
        config.SPEND_SOFT_CAP_USD = float(b["soft"])
    if b.get("hard") is not None:
        config.SPEND_HARD_CAP_USD = float(b["hard"])
    return {"ok": True, "note": "applies immediately; restart resets to .env values"}


@router.post("/api/settings/prefs")
async def set_prefs(req: Request):
    b = await req.json()
    with session_scope() as s:
        u = s.get(User, b.pop("user", 1))
        merged = dict(u.settings or {})
        merged.update(b)
        u.settings = merged
        if "furigana" in b:
            prof = render.get_profile(s, u.id, b.get("language", "ja"))
            if prof:
                prof.furigana_default_on = b["furigana"] != "never"
    return {"ok": True}


@router.post("/api/settings/voice")
async def set_voice(req: Request):
    b = await req.json()
    from sqlalchemy.orm.attributes import flag_modified
    with session_scope() as s:
        row = s.get(Language, b["language"])
        if row:
            settings = dict(row.settings or {})
            settings["teacher_voice"] = b.get("voice_id") or None
            # explicit choice is law; empty selection returns to auto-native
            settings["teacher_voice_source"] = "user" if b.get("voice_id") \
                else "auto"
            row.settings = settings
            flag_modified(row, "settings")
    from app.services import tts_cache
    tts_cache._voice_cache.clear()
    return {"ok": True}


@router.post("/api/settings/backup")
async def backup_now():
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = config.BACKUP_DIR / f"compendium-{stamp}.db"
    shutil.copy2(config.DB_PATH, dest)
    backups = sorted(config.BACKUP_DIR.glob("compendium-*.db"))
    for old in backups[:-14]:
        old.unlink()  # keep >= 14
    return {"ok": True, "path": dest.name}


@router.get("/api/settings/export")
def export_json(user: int = 1, lang: str = "ja"):
    """JSON export = the whole story (evidence + lexicon + state)."""
    from app.core.models import Evidence, KnowledgeState, Lexeme
    out_path = config.DATA_DIR / f"wordhord-export-{lang}.json"
    with session_scope() as s:
        data = {
            "lexemes": [{"id": l.id, "lemma": l.lemma, "reading": l.lemma_reading,
                         "pos": l.pos_class, "band": l.band}
                        for l in s.query(Lexeme).filter_by(language=lang)],
            "evidence": [{"ts": e.ts.isoformat(), "item": e.item_id,
                          "type": e.item_type, "channel": e.channel,
                          "signal": e.signal, "activity": e.activity}
                         for e in s.query(Evidence).filter_by(
                             user=user, language=lang)],
        }
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    return FileResponse(out_path, filename=out_path.name,
                        media_type="application/json")


@router.post("/api/settings/restart")
async def restart(req: Request):
    """Archive, never delete (X2). Auto-backup first."""
    b = await req.json()
    user, lang = b.get("user", 1), b.get("lang", "ja")
    await backup_now()
    with session_scope() as s:
        prof = render.get_profile(s, user, lang)
        if prof:
            prof.archived = True
    return {"ok": True, "next": "/onboarding"}


@router.post("/api/settings/restore")
async def restore_profile(req: Request):
    b = await req.json()
    with session_scope() as s:
        prof = s.get(Profile, b["profile_id"])
        if prof:
            # archive any active profile of the same language first
            active = render.get_profile(s, prof.user, prof.language)
            if active and active.id != prof.id:
                active.archived = True
            prof.archived = False
    return {"ok": True}
