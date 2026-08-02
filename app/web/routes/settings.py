"""Settings — the one place plumbing is visible: keys, money, languages,
preferences, data, restart (archive, never delete)."""
from __future__ import annotations

import datetime as dt
import json
import shutil

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import select

from app.core import config
from app.core.db import session_scope
from app.core.models import Language, Profile, User
from app.services import languages, spend
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "settings",
    "title": "Settings",
    "emoji": "⚙️",
    "href": "/settings",
    "kind": "core",
    "wing": "both",
    "unlock": {},
    "home": False,
}


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, user: int = 1, lang: str = ""):
    from app.services import languages as lang_svc
    with session_scope() as s:
        u = s.get(User, user)
        if not lang:
            lang = lang_svc.active_language(s, user)
        langs = s.query(Language).all()
        profiles = s.execute(select(Profile).where(
            Profile.user == user)).scalars().all()
        have = {"deepseek": bool(config.DEEPSEEK_API_KEY),
                "elevenlabs": bool(config.ELEVENLABS_API_KEY),
                "gemini": bool(config.GEMINI_API_KEY)}
        backups = sorted(config.BACKUP_DIR.glob("compendium-*.db"),
                         reverse=True)[:10]
        # Voices load async via /api/settings/voices — a live provider call
        # here made every visit to Settings hang for seconds.
        return render.page(request, s, "settings.html", active="settings",
                           user=user, language=lang,
                           have_keys=have, spend=spend.summary(),
                           languages=[{"code": l.code, "name": l.name,
                                       "voice": (l.settings or {}).get("teacher_voice"),
                                       "is_current": l.code == lang,
                                       "active": any(p.language == l.code and not p.archived
                                                     and p.onboarded for p in profiles)}
                                      for l in langs],
                           archived=[{"id": p.id, "language": p.language,
                                      "created": p.created.strftime("%Y-%m-%d"),
                                      "has_archive": bool((p.trigger_snapshot or {})
                                                          .get("archive_file")),
                                      "summary": (p.trigger_snapshot or {})
                                                 .get("archive_summary")}
                                     for p in profiles if p.archived],
                           backups=[{"name": b.name,
                                     "when": dt.datetime.fromtimestamp(
                                         b.stat().st_mtime).strftime("%Y-%m-%d %H:%M")}
                                    for b in backups],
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
    """Caps apply immediately AND persist to .env (they used to silently
    reset on restart)."""
    b = await req.json()
    if b.get("soft") is not None:
        config.SPEND_SOFT_CAP_USD = float(b["soft"])
        config.write_env_key("WORDHORD_SOFT_CAP", str(config.SPEND_SOFT_CAP_USD))
    if b.get("hard") is not None:
        config.SPEND_HARD_CAP_USD = float(b["hard"])
        config.write_env_key("WORDHORD_HARD_CAP", str(config.SPEND_HARD_CAP_USD))
    return {"ok": True, "note": "saved — applies now and survives restarts"}


@router.post("/api/settings/prefs")
async def set_prefs(req: Request):
    b = await req.json()
    with session_scope() as s:
        u = s.get(User, b.pop("user", 1))
        merged = dict(u.settings or {})
        merged.update(b)
        u.settings = merged
        if "furigana" in b:
            prof = render.get_profile(s, u.id, b.get("language", ""))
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
def export_json(user: int = 1, lang: str = Depends(render.lang_param), download: int = 0):
    """JSON export = the whole story (evidence + lexicon + state).
    Default response reports WHERE the file landed (pywebview has no
    download UI); ?download=1 streams the file itself."""
    from app.core.models import Evidence
    from app.services import lexicon
    out_path = config.DATA_DIR / f"wordhord-export-{lang}.json"
    with session_scope() as s:
        data = {
            "lexemes": [{"id": l.id, "lemma": l.lemma, "reading": l.lemma_reading,
                         "pos": l.pos_class, "band": l.band}
                        for l in lexicon.all_for(s, lang)],
            "evidence": [{"ts": e.ts.isoformat(), "item": e.item_id,
                          "type": e.item_type, "channel": e.channel,
                          "signal": e.signal, "activity": e.activity}
                         for e in s.query(Evidence).filter_by(
                             user=user, language=lang)],
        }
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    if download:
        return FileResponse(out_path, filename=out_path.name,
                            media_type="application/json")
    return {"ok": True, "path": str(out_path),
            "lexemes": len(data["lexemes"]), "evidence": len(data["evidence"])}


@router.post("/api/settings/active_language")
async def set_active_language(req: Request):
    b = await req.json()
    from app.services import languages as lang_svc
    # switching TO an unnamed language is meaningless — it used to fall
    # back to "ja", i.e. silently switch the learner to Japanese
    pick = (b.get("language") or "").strip()
    if pick not in lang_svc.LANGS:
        return {"ok": False, "error": "unknown language"}
    with session_scope() as s:
        lang_svc.set_active(s, b.get("user", 1), pick)
    return {"ok": True}


@router.post("/api/settings/restart")
async def restart(req: Request):
    """Archive, never delete (X2): whole-db backup, then this language's
    learner data is exported to an archive file and removed — the next run
    truly starts from zero. 'Bring back' reimports the archive."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    await backup_now()
    from app.services import media, profile_archive
    with session_scope() as s:
        prof = render.get_profile(s, user, lang)
        fname = profile_archive.archive_and_wipe(s, user, lang, prof)
        # restart means FROM SCRATCH: generated pools, audio and images for
        # this language go too — a new run rebuilds its own world
        profile_archive.purge_generated_caches(s, lang)
        if prof:
            prof.archived = True
    media.purge_language_media(lang)
    return {"ok": True, "archived_to": fname, "next": "/onboarding"}


@router.post("/api/settings/restore")
async def restore_profile(req: Request):
    """Bring back an archived run, exactly as it was. The live run of that
    language (if any) is archived the same way first — you can flip between
    runs freely. Any orphaned learner data is archived too, never merged:
    importing on top of leftovers would double-count knowledge."""
    b = await req.json()
    from app.services import languages as lang_svc
    from app.services import profile_archive
    with session_scope() as s:
        prof = s.get(Profile, b["profile_id"])
        if not prof:
            return {"error": "no such profile"}
        active = render.get_profile(s, prof.user, prof.language)
        if active and active.id != prof.id:
            profile_archive.archive_and_wipe(s, prof.user, prof.language, active)
            active.archived = True
        elif active is None:
            # no live profile, but stray rows may exist (pre-archive-era
            # restarts): archive them unattached, then start clean
            profile_archive.archive_and_wipe(s, prof.user, prof.language, None)
        fname = (prof.trigger_snapshot or {}).get("archive_file")
        imported = profile_archive.import_archive(s, fname) if fname else False
        prof.archived = False
        # "back to how it was" includes being IN that language
        lang_svc.set_active(s, prof.user, prof.language)
    return {"ok": True, "imported": imported,
            "note": "" if imported else
            "profile restored; no data archive existed for it (it predates "
            "the archive system), so it comes back empty"}


@router.post("/api/settings/restore_backup")
async def restore_backup(req: Request):
    """Stage a whole-database backup for restore. The swap happens on next
    launch (the live db can't be replaced under the running engine)."""
    b = await req.json()
    name = b.get("name", "")
    src = config.BACKUP_DIR / name
    if not src.exists() or not name.startswith("compendium-"):
        return {"error": "unknown backup"}
    shutil.copy2(src, config.DATA_DIR / "restore-pending.db")
    return {"ok": True,
            "note": "staged — close the app window and start it again "
                    "(run.bat); the backup replaces the database on launch, "
                    "and the current database is backed up first"}
