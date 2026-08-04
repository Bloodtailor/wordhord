"""Karaoke listen-along audio — whole-chapter TTS with character timestamps
mapped to token spans. The Reader's own since Step 10: it lived in services
only while a second consumer was imaginable, and none ever arrived.

Word-level sync when character timestamps map to tokens cleanly (≥95%);
sentence-level is the acceptable permanent fallback (ledger). The synthesis
deliberately bypasses tts_cache.respell_for_tts: character timestamps must
align to the ORIGINAL text — a kana-respelled version would shift every
offset. (Trade-off carried from the standalone Karaoke room: kanji-reading
hallucination risk in exchange for correct alignment.)

Sessions are opened and closed around the provider call, never across it
(the SQLite invariant: the spend ledger writes during provider calls).
"""
from __future__ import annotations

import base64
import hashlib

from app.core import config
from app.core.db import get_state, session_scope, set_state
from app.platform import providers
from app.services import content_pool, tts_cache

AUDIO_URL = "/api/reader/karaoke/audio/{content_id}"


def prepare(content_id: int, lang: str, user: int = 1) -> dict:
    """Audio + timing map for one piece. Cached; measures word-sync fitness.
    Returns {content_id, audio, spans, mode, fitness, duration, envelope}
    or {"error": ...}."""
    with session_scope() as s:
        c = content_pool.get(s, content_id)
        if c is None:
            return {"error": "not found"}
        cached = get_state(s, f"karaoke:{content_id}")
        text = c.text
        from app.services import words as words_svc
        env = words_svc.decorate_envelope(s, user, dict(c.envelope), lang)
    if cached:
        # entries cached by the old standalone room carry its dead URL
        cached["audio"] = AUDIO_URL.format(content_id=content_id)
        cached["envelope"] = env
        return cached
    voice = tts_cache.resolve_voice(lang)
    if not voice:
        return {"error": "no voice available"}
    try:
        res = providers.elevenlabs_tts_timestamps(text, voice,
                                                  language_code=lang)
    except Exception as e:
        return {"error": f"audio failed: {str(e)[:100]}"}
    audio_path = config.AUDIO_CACHE_DIR / lang / (
        "karaoke-" + hashlib.sha256(text.encode()).hexdigest()[:24] + ".mp3")
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    audio_path.write_bytes(base64.b64decode(res["audio_b64"]))

    # map character times → token spans; measure fitness
    tokens = env.get("tokens", [])
    spans, pos, mapped = [], 0, 0
    chars = res["chars"]
    starts, ends = res["starts"], res["ends"]
    joined = "".join(chars)
    for tok in tokens:
        surf = tok.get("surface", "")
        idx = joined.find(surf, pos)
        if idx >= 0 and idx < len(starts):
            end_i = min(idx + len(surf) - 1, len(ends) - 1)
            spans.append({"start": starts[idx], "end": ends[end_i]})
            pos = idx + len(surf)
            mapped += 1
        else:
            spans.append(None)
    fitness = mapped / max(1, len(tokens))
    mode = "word" if fitness >= 0.95 else "sentence"
    out = {"content_id": content_id,
           "audio": AUDIO_URL.format(content_id=content_id),
           "spans": spans, "mode": mode, "fitness": round(fitness, 3),
           "duration": ends[-1] if ends else 0}
    with session_scope() as s:
        set_state(s, f"karaoke:{content_id}", dict(out))
        set_state(s, f"karaoke_audio:{content_id}", {"path": str(audio_path)})
    out["envelope"] = env
    return out


def audio_path(content_id: int) -> str | None:
    with session_scope() as s:
        info = get_state(s, f"karaoke_audio:{content_id}") or {}
    return info.get("path") or None
