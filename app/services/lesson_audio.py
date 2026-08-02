"""Stitch a Pimsleur episode's segments into one downloadable audio file —
"save the whole lesson as one clip." Everything is raw PCM end to end (see
tts_cache.speak_pcm) so concatenation is just byte-joining and pauses are
just zero-bytes; the stdlib `wave` module writes the result. No ffmpeg."""
from __future__ import annotations

from pathlib import Path

from app.core import config
from app.core.db import session_scope, set_state
from app.core.models import Content
from app.services import tts_cache

LESSON_AUDIO_DIR = config.AUDIO_CACHE_DIR / "lessons"
BEAT_GAP_SECONDS = 0.35  # brief breathing room between beats, beyond scripted pauses


def _silence(seconds: float) -> bytes:
    n_samples = max(0, int(tts_cache.PCM_SAMPLE_RATE * seconds))
    return b"\x00\x00" * n_samples  # 16-bit mono silence


def build(content_id: int) -> str | None:
    """Synthesizes (or reuses cached) PCM for every segment and writes one
    WAV file for the whole episode. Returns the file path, or None if a
    segment's audio isn't available (degraded spend, no voice, provider
    failure) or the episode/segments don't exist."""
    with session_scope() as s:
        c = s.get(Content, content_id)
        if c is None:
            return None
        meta = c.envelope.get("meta") or {}
        segments = meta.get("segments", [])
        lang = meta.get("language") or c.language
        narrator_lang = meta.get("narrator_lang", "en")

    if not segments:
        return None

    chunks: list[bytes] = []
    for sg in segments:
        kind = sg.get("type")
        if kind == "pause":
            chunks.append(_silence(sg.get("seconds", 2)))
        elif kind in ("narrator", "target"):
            text = sg.get("text", "")
            if not text:
                continue
            seg_lang = lang if kind == "target" else narrator_lang
            pcm = tts_cache.speak_pcm(text, seg_lang)
            if pcm is None:
                return None
            chunks.append(pcm)
            chunks.append(_silence(BEAT_GAP_SECONDS))

    if not chunks:
        return None

    LESSON_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    path = LESSON_AUDIO_DIR / f"{content_id}.wav"
    _write_wav(path, b"".join(chunks))

    with session_scope() as s:
        set_state(s, f"pimsleur_audio:{content_id}", {"path": str(path)})
    return str(path)


def _write_wav(path: Path, pcm: bytes) -> None:
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tts_cache.PCM_SAMPLE_RATE)
        w.writeframes(pcm)
