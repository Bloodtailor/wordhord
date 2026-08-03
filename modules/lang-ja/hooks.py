"""Japanese's implementation of the LanguageModule protocol.

One function per hook, each a thin adapter over the module's own code.
`app/platform/language_modules.py` documents what core does when a hook is
absent — delete this folder and Japanese keeps working as a plain language:
the LLM annotates instead of Sudachi, the voice reads kanji as best it can,
the Garden generates a kana list like any other script, and Kanji Genesis
never opens.
"""
from __future__ import annotations

from sqlalchemy.orm import Session as OrmSession

from app.core import estimator
from app.engine import rulebook

from . import script as ja_script
from . import tokenizer as ja_tokenizer


def tokenize(text: str) -> list[dict] | None:
    return ja_tokenizer.tokenize(text)


def tokenizer_ready() -> bool:
    return ja_tokenizer.ready()


def tts_preprocess(text: str) -> str:
    """Replace kanji-bearing tokens with their kana readings before
    synthesis. ElevenLabs guesses kanji readings and hallucinates on
    uncommon compounds, but renders kana reliably — both measured by STT
    round-trip. Kana/katakana/punct/digit tokens pass through untouched, so
    kana-only texts keep their existing cache keys.

    Karaoke bypasses this on purpose: its character timestamps must align
    to the original text.
    """
    toks = ja_tokenizer.tokenize(text)
    if not toks:
        return text          # analyzer unavailable: raw text beats no audio
    out = []
    for t in toks:
        surface = t.get("surface", "")
        reading = t.get("reading", "")
        if reading and rulebook.HAS_KANJI.search(surface):
            surface = reading
        out.append(surface + t.get("joiner", ""))
    return "".join(out)


def script_curriculum() -> dict:
    return ja_script.curriculum()


def unlock_gates(s: OrmSession, user: int, language: str) -> dict[str, int]:
    """Kanji Genesis needs kanji actually met in words, not just words —
    75 familiar+ of which 25 are kanji-bearing. Core counts the first; only
    Japanese can count the second."""
    from app.services.kanji import study as kanji_study
    known = estimator.item_ids_with_status(s, user, language,
                                           ("familiar", "mastered"))
    return {"kanji_bearing": kanji_study.kanji_bearing_count(s, known)}


def top_up(language: str) -> None:
    """Keep the kanji map level with the hoard: every kanji met in a word
    gets decomposed without waiting to be tapped (Aaron, 2026-07-13)."""
    from app.services.kanji import characters as kanji_characters
    kanji_characters.ensure_missing_kanji_data(language, limit=24)
