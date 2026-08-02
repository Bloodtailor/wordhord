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

from app.platform import language_registry
from app.core import config
from app.core.db import session_scope
from app.core.models import Language
from app.platform import providers, spend

_voice_lock = threading.Lock()
_voice_cache: dict[str, str] = {}


LANG_ACCENTS = {"ja": ("japanese",), "ko": ("korean",), "de": ("german",),
                "es": ("spanish", "mexican", "castilian", "latin american"),
                "en": ("american", "british", "australian", "irish", "english")}


def _is_native(voice: dict, lang: str) -> bool:
    """Native means the voice's OWN language/accent label is the target.
    ElevenLabs 'verified_languages' only means the voice may SPEAK the
    language — George (British) is 'verified' for ja and sounds exactly like
    the accent bug this rule exists to prevent (V-7)."""
    labels = voice.get("labels") or {}
    if str(labels.get("language", "")).lower() == lang:
        return True
    accent = str(labels.get("accent", "")).lower()
    return any(a in accent for a in LANG_ACCENTS.get(lang, (lang,)))


def _pick_native_voice(lang: str) -> str | None:
    """The cascade: account voice verified for the language → pull one from
    the shared Voice Library (native-speaker filter) → None, never an
    accented fallback (the V-7 rule: no EN voice speaks the target language)."""
    try:
        for v in providers.elevenlabs_voices():
            if _is_native(v, lang):
                return v["voice_id"]
    except Exception:
        return None
    if lang == "en":
        # stock ElevenLabs voices are EN-native; first is fine for narration
        try:
            voices = providers.elevenlabs_voices()
            return voices[0]["voice_id"] if voices else None
        except Exception:
            return None
    try:
        for cand in providers.elevenlabs_shared_voices(lang):
            # the library item's own language field is the speaker's language
            if (cand.get("language") or "").lower().startswith(lang) or \
                    _is_native(cand, lang):
                try:
                    return providers.elevenlabs_add_shared_voice(
                        cand["public_owner_id"], cand["voice_id"],
                        f"Wordhord {lang} - {cand.get('name', 'native')}"[:40])
                except Exception:
                    continue  # slot/tier issue on this one: try the next
    except Exception:
        pass
    return None


def _voice_is_native_now(voice_id: str, lang: str) -> bool:
    try:
        for v in providers.elevenlabs_voices():
            if v["voice_id"] == voice_id:
                return _is_native(v, lang)
    except Exception:
        return True  # can't check offline: trust the pin
    return False  # pinned voice no longer on the account


def resolve_voice(lang: str) -> str | None:
    if lang in _voice_cache:
        return _voice_cache[lang]
    with _voice_lock:
        if lang in _voice_cache:
            return _voice_cache[lang]
        with session_scope() as s:
            row = s.get(Language, lang)
            settings = (row.settings or {}) if row else {}
            v = settings.get("teacher_voice")
            source = settings.get("teacher_voice_source", "auto")
        # a USER-chosen voice is law; an AUTO pick self-heals if it turns
        # out non-native (stale pins from earlier versions included)
        if v and source == "auto" and lang != "en" and \
                not _voice_is_native_now(v, lang):
            v = None
        if not v:
            v = _pick_native_voice(lang)
            if v:
                with session_scope() as s:
                    row = s.get(Language, lang)
                    if row:
                        settings = dict(row.settings or {})
                        settings["teacher_voice"] = v
                        settings["teacher_voice_source"] = "auto"
                        row.settings = settings
                        from sqlalchemy.orm.attributes import flag_modified
                        flag_modified(row, "settings")
        if v:
            _voice_cache[lang] = v
        return v


def resolve_voice_pair(lang: str) -> tuple[str | None, str | None]:
    """Two DISTINCT native voices (Eavesdropper's two speakers). Falls back
    to (native, native) — one crisp voice beats two accented ones."""
    a = resolve_voice(lang)
    if not a:
        return None, None
    try:
        for v in providers.elevenlabs_voices():
            if v["voice_id"] != a and _is_native(v, lang):
                return a, v["voice_id"]
    except Exception:
        return a, a
    try:
        for cand in providers.elevenlabs_shared_voices(lang):
            if cand["voice_id"] == a:
                continue
            if (cand.get("language") or "").lower().startswith(lang):
                try:
                    b = providers.elevenlabs_add_shared_voice(
                        cand["public_owner_id"], cand["voice_id"],
                        f"Wordhord {lang} B - {cand.get('name', '')}"[:40])
                    return a, b
                except Exception:
                    continue
    except Exception:
        pass
    return a, a


def _path_for(text: str, lang: str, voice: str, speed: float) -> Path:
    # model + forced language are part of the identity: clips rendered under
    # the old guess-the-language model must never be served again
    key = f"{config.ELEVENLABS_MODEL}|{lang}|{voice}|{speed}|{text}"
    h = hashlib.sha256(key.encode()).hexdigest()[:32]
    d = config.AUDIO_CACHE_DIR / lang
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{h}.mp3"


def respell_for_tts(text: str, lang: str) -> str:
    """language_registry.LANGS[lang]["tts_respell"]: replace kanji-bearing tokens
    with their kana readings before synthesis — ElevenLabs guesses kanji
    readings and hallucinates on uncommon compounds, but renders kana
    reliably (both measured by STT round-trip). Kana/katakana/punct/digit
    tokens pass through untouched, so kana-only texts keep their existing
    cache keys. Karaoke bypasses this on purpose: its character timestamps
    must align to the original text."""
    if not language_registry.features(lang).get("tts_respell"):
        return text
    from app.engine import localtok, rulebook
    toks = localtok.tokenize(text, lang)
    if not toks:
        return text  # analyzer unavailable: raw text beats no audio
    out = []
    for t in toks:
        surface = t.get("surface", "")
        reading = t.get("reading", "")
        if reading and rulebook.HAS_KANJI.search(surface):
            surface = reading
        out.append(surface + t.get("joiner", ""))
    return "".join(out)


def speak(text: str, lang: str, voice: str | None = None,
          speed: float = 1.0) -> str | None:
    """Returns a filesystem path to cached audio, or None if unavailable
    (degraded spend + cache miss, no voice, or provider failure)."""
    text = respell_for_tts(text, lang)
    voice = voice or resolve_voice(lang)
    if not voice:
        return None
    p = _path_for(text, lang, voice, speed)
    if p.exists():
        return str(p)
    if spend.guard(spend.tts_cost(len(text)), kind="audio") != spend.ALLOWED:
        return None
    try:
        audio = providers.elevenlabs_tts(text, voice, language_code=lang)
    except Exception:
        return None
    p.write_bytes(audio)
    return str(p)


def cached_only(text: str, lang: str, voice: str | None = None,
                speed: float = 1.0) -> str | None:
    text = respell_for_tts(text, lang)  # same key space as speak()
    voice = voice or resolve_voice(lang)
    if not voice:
        return None
    p = _path_for(text, lang, voice, speed)
    return str(p) if p.exists() else None


# ---------------------------------------------------------- PCM (stitching)

PCM_SAMPLE_RATE = 24000  # matches the "pcm_24000" output_format requested below


def _pcm_path_for(text: str, lang: str, voice: str) -> Path:
    key = f"pcm{PCM_SAMPLE_RATE}|{lang}|{voice}|{text}"
    h = hashlib.sha256(key.encode()).hexdigest()[:32]
    d = config.AUDIO_CACHE_DIR / lang / "pcm"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{h}.pcm"


def speak_pcm(text: str, lang: str, voice: str | None = None) -> bytes | None:
    """Raw 16-bit mono PCM at PCM_SAMPLE_RATE for one segment — separate
    cache from speak()'s mp3 (different wire format, same content identity).
    This is the building block full-episode stitching concatenates directly,
    with no ffmpeg/mp3-decoding step required."""
    text = respell_for_tts(text, lang)
    voice = voice or resolve_voice(lang)
    if not voice:
        return None
    p = _pcm_path_for(text, lang, voice)
    if p.exists():
        return p.read_bytes()
    if spend.guard(spend.tts_cost(len(text)), kind="audio") != spend.ALLOWED:
        return None
    try:
        pcm = providers.elevenlabs_tts(text, voice, language_code=lang,
                                       output_format=f"pcm_{PCM_SAMPLE_RATE}")
    except Exception:
        return None
    p.write_bytes(pcm)
    return pcm
