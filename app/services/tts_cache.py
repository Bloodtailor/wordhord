"""Content-hash audio cache — speak(text, lang, voice) -> audio path.

Everything cacheable gets cached; cache hits are free forever. When spend
is degraded, cache-only mode: hits still play, misses return None.

Voice resolution: language.settings.teacher_voice if set (Settings/onboarding
writes it), else the first voice on the user's ElevenLabs account, persisted
to app_state so the pick is stable. Per-language voice *taste* is a TOUR item.
"""
from __future__ import annotations

import hashlib
import threading
from pathlib import Path

from app.core import config
from app.core.db import get_state, session_scope, set_state
from app.core.models import Language
from app.services import providers, spend

_voice_lock = threading.Lock()
_voice_cache: dict[str, str] = {}


def resolve_voice(lang: str) -> str | None:
    if lang in _voice_cache:
        return _voice_cache[lang]
    with _voice_lock:
        if lang in _voice_cache:
            return _voice_cache[lang]
        with session_scope() as s:
            row = s.get(Language, lang)
            v = (row.settings or {}).get("teacher_voice") if row else None
            if not v:
                v = (get_state(s, "fallback_voice") or {}).get("voice_id")
            if not v:
                try:
                    voices = providers.elevenlabs_voices()
                except Exception:
                    return None
                if not voices:
                    return None
                v = voices[0]["voice_id"]
                set_state(s, "fallback_voice",
                          {"voice_id": v, "name": voices[0]["name"]})
        _voice_cache[lang] = v
        return v


def _path_for(text: str, lang: str, voice: str, speed: float) -> Path:
    h = hashlib.sha256(f"{lang}|{voice}|{speed}|{text}".encode()).hexdigest()[:32]
    d = config.AUDIO_CACHE_DIR / lang
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{h}.mp3"


def speak(text: str, lang: str, voice: str | None = None,
          speed: float = 1.0) -> str | None:
    """Returns a filesystem path to cached audio, or None if unavailable
    (degraded spend + cache miss, no voice, or provider failure)."""
    voice = voice or resolve_voice(lang)
    if not voice:
        return None
    p = _path_for(text, lang, voice, speed)
    if p.exists():
        return str(p)
    if spend.guard(spend.tts_cost(len(text)), kind="audio") != spend.ALLOWED:
        return None
    try:
        audio = providers.elevenlabs_tts(text, voice)
    except Exception:
        return None
    p.write_bytes(audio)
    return str(p)


def cached_only(text: str, lang: str, voice: str | None = None,
                speed: float = 1.0) -> str | None:
    voice = voice or resolve_voice(lang)
    if not voice:
        return None
    p = _path_for(text, lang, voice, speed)
    return str(p) if p.exists() else None
