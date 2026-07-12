"""Generated-media cache — word illustrations, scene art, and sound effects.

Same law as the audio cache: everything cacheable gets cached, hits are free
forever, misses are spend-guarded. Images are generated lazily the first time
a game shows the word; a bounded semaphore keeps a burst of tiles from
stampeding the provider. Failures return None — the UI keeps its emoji.
"""
from __future__ import annotations

import hashlib
import re
import threading
from pathlib import Path

from app.core import config
from app.services import providers

_gen_semaphore = threading.BoundedSemaphore(2)
_inflight: set[str] = set()
_inflight_lock = threading.Lock()

# One shared style line so the deck looks like one artist drew it.
_WORD_STYLE = (
    "Simple flat illustration for a language-learning flashcard: {subject}. "
    "One clear centered subject, minimal warm-toned background, soft rounded "
    "shapes, gentle lighting. Absolutely no text, no letters, no numbers, "
    "no captions, no watermarks anywhere in the image.")

_SCENE_STYLE = (
    "Warm children's picture-book illustration of this scene: {subject}. "
    "Clear, friendly, uncluttered composition where every listed element is "
    "easy to point at. Absolutely no text, no letters, no numbers, no "
    "captions, no watermarks anywhere in the image.")


def _img_path(key: str, lang: str = "shared") -> Path:
    """Per-language subdirectories so a restart can purge one language's
    images without touching another's (nothing is shared across languages)."""
    h = hashlib.sha256(key.encode()).hexdigest()[:32]
    d = config.IMAGE_CACHE_DIR / lang
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{h}.png"


def _generate_to(path: Path, prompt: str) -> str | None:
    """Single-flight per path: one generator, other callers get the miss."""
    name = path.name
    with _inflight_lock:
        if name in _inflight:
            return None
        _inflight.add(name)
    try:
        with _gen_semaphore:
            if path.exists():
                return str(path)
            data = providers.gemini_image(prompt)
            path.write_bytes(data)
            return str(path)
    except Exception:
        return None
    finally:
        with _inflight_lock:
            _inflight.discard(name)


def word_image(lexeme_id: int, lang: str, lemma: str, gloss: str,
               emoji: str = "") -> str | None:
    """Cached path for a word illustration, generating on first miss."""
    p = _img_path(f"word|{lang}|{lexeme_id}", lang)
    if p.exists():
        return str(p)
    subject = gloss or lemma
    if emoji:
        subject += f" (the concept usually drawn as the emoji {emoji})"
    return _generate_to(p, _WORD_STYLE.format(subject=subject))


def scene_image(key: str, description: str, lang: str = "shared") -> str | None:
    """Cached path for a scene illustration keyed by content hash."""
    p = _img_path(f"scene|{lang}|{key}", lang)
    if p.exists():
        return str(p)
    return _generate_to(p, _SCENE_STYLE.format(subject=description))


def scene_key(description: str, lang: str = "shared") -> str:
    return hashlib.sha256(f"{lang}|{description}".encode()).hexdigest()[:20]


def register_scene(description: str, lang: str = "shared") -> str:
    """Store a scene brief server-side; returns the key the client fetches.
    Keeps prompt text out of client hands — the URL is just a hash."""
    from app.core.db import get_state, session_scope, set_state
    key = scene_key(description, lang)
    with session_scope() as s:
        prompts = get_state(s, "media_scene_prompts") or {}
        if key not in prompts or prompts[key].get("lang") != lang:
            prompts[key] = {"desc": description, "lang": lang}
            # keep the map bounded — old scenes age out with their cache files
            if len(prompts) > 400:
                for k in list(prompts)[:100]:
                    prompts.pop(k, None)
            set_state(s, "media_scene_prompts", prompts)
    return key


def purge_language_media(lang: str):
    """Restart-from-scratch, media edition: this language's generated audio
    and images are deleted so a new run rebuilds everything fresh. Shared UI
    sound effects stay — they are app chrome, not language content."""
    import shutil
    for d in (config.AUDIO_CACHE_DIR / lang, config.IMAGE_CACHE_DIR / lang):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)


# ------------------------------------------------------------------- sfx
# Named palette — generated once each, then cached forever. Prompts tuned
# for quiet, non-punishing feedback (voice rules: wrong is exposure).
SFX_PROMPTS = {
    "correct":  ("Short gentle two-note marimba success chime, warm and soft, "
                 "under one second", 1.2),
    "wrong":    ("Single soft muted woodblock tap, low pitch, gentle and "
                 "neutral, not harsh, under half a second", 0.8),
    "complete": ("Short cheerful ascending xylophone jingle, four notes, "
                 "celebratory but gentle, about two seconds", 2.2),
    "unlock":   ("Warm magical sparkle chime with soft bells, rising, about "
                 "two seconds", 2.0),
    "click":    ("Very short soft UI pop click, subtle, pleasant", 0.5),
    "flip":     ("Soft quick card flip whoosh, subtle", 0.6),
    "caught":   ("Soft cartoonish descending trombone-like womp, playful not "
                 "sad, about one second", 1.2),
    "mine":     ("Crisp video-game pickaxe strike on stone, satisfying rocky "
                 "crack with a tiny gem sparkle at the end, under one second",
                 1.0),
}


def sfx_path(name: str) -> str | None:
    if name not in SFX_PROMPTS:
        return None
    p = config.SFX_CACHE_DIR / f"{name}.mp3"
    if p.exists():
        return str(p)
    prompt, dur = SFX_PROMPTS[name]
    with _inflight_lock:
        if f"sfx:{name}" in _inflight:
            return None
        _inflight.add(f"sfx:{name}")
    try:
        data = providers.elevenlabs_sfx(prompt, duration_seconds=dur)
        p.write_bytes(data)
        return str(p)
    except Exception:
        return None
    finally:
        with _inflight_lock:
            _inflight.discard(f"sfx:{name}")


def warm_sfx_async():
    """Fire-and-forget: generate any missing SFX in the background."""
    def worker():
        for name in SFX_PROMPTS:
            sfx_path(name)
    threading.Thread(target=worker, daemon=True).start()


_EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF☀-➿⬀-⯿]")


def emoji_scene_description(art: str, words: list[str] | None = None) -> str:
    """Turn an emoji tableau + optional word list into a scene brief."""
    emojis = " ".join(_EMOJI_RE.findall(art))
    desc = f"a scene containing these elements: {emojis}"
    if words:
        desc += " — the elements are: " + ", ".join(w for w in words if w)
    return desc
