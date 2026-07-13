"""Language layer — the Bootstrap Protocol made real.

One place answers: which language is active, what UI features it needs
(furigana is a Japanese thing), how to detect target-language text, and
what its name is. Content generators stay generic; this is the config.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import Profile, User

# ---------------------------------------------------------------- registry
# script: how the writing system behaves in the UI.
#   furigana      — ruby readings over the surface (ja only)
#   reading_help  — what the token "reading" field should carry
#   learner_knows_script — Latin-script targets: the garden teaches only
#                          the characters English readers DON'T have.
#   tts_respell   — kanji→kana before TTS: ElevenLabs has no reading
#                   dictionary and hallucinates kanji readings (鶏肉→きにく,
#                   measured by STT round-trip); it renders kana reliably.
#                   Per-language on purpose: ko "readings" are romanization
#                   and must never be spoken; phonetic scripts don't need it.
LANGS = {
    "ja": {"name": "日本語", "name_en": "Japanese",
           "furigana": True, "reading_help": "kana",
           "learner_knows_script": False, "tts_respell": True,
           "sentence_end": ["。", "！", "？", "」"],
           "tl_regex": r"[぀-ヿ一-鿿]"},
    "ko": {"name": "한국어", "name_en": "Korean",
           "furigana": False, "reading_help": "revised romanization",
           "learner_knows_script": False,
           "sentence_end": [".", "!", "?"],
           "tl_regex": r"[가-힣ㄱ-ㅎㅏ-ㅣ]"},
    "de": {"name": "Deutsch", "name_en": "German",
           "furigana": False, "reading_help": "the word itself",
           "learner_knows_script": True,
           "sentence_end": [".", "!", "?"],
           "stopwords": ("der", "die", "das", "und", "ist", "ich", "nicht",
                         "ein", "eine", "du", "wir", "haben", "sein", "mit")},
    "es": {"name": "Español", "name_en": "Spanish",
           "furigana": False, "reading_help": "the word itself",
           "learner_knows_script": True,
           "sentence_end": [".", "!", "?"],
           "stopwords": ("el", "la", "los", "las", "es", "y", "de", "que",
                         "un", "una", "yo", "tú", "está", "muy", "pero")},
    "en": {"name": "English", "name_en": "English",
           "furigana": False, "reading_help": "the word itself",
           "learner_knows_script": True, "sentence_end": [".", "!", "?"],
           "stopwords": ()},
}


def features(lang: str) -> dict:
    return LANGS.get(lang, LANGS["en"])


def name_en(lang: str) -> str:
    return features(lang)["name_en"]


# ------------------------------------------------------- active language
def started_languages(s: OrmSession, user: int = 1) -> list[dict]:
    """Languages with a live (non-archived, onboarded) profile."""
    profs = s.execute(select(Profile).where(
        Profile.user == user, Profile.archived == False,  # noqa: E712
        Profile.onboarded == True)).scalars().all()  # noqa: E712
    return [{"code": p.language,
             "name": features(p.language)["name"],
             "name_en": features(p.language)["name_en"],
             "placed": p.placed, "stage": p.wing_stage or ""}
            for p in profs]


def active_language(s: OrmSession, user: int = 1) -> str:
    """The user's chosen language, validated against live profiles."""
    u = s.get(User, user)
    live = {p["code"] for p in started_languages(s, user)}
    pick = (u.settings or {}).get("active_language") if u else None
    if pick in live:
        return pick
    # fall back to any placed profile, then any live profile, then ja
    profs = started_languages(s, user)
    placed = [p for p in profs if p["placed"]]
    if placed:
        return placed[0]["code"]
    if profs:
        return profs[0]["code"]
    return "ja"


def set_active(s: OrmSession, user: int, lang: str):
    u = s.get(User, user)
    if u is None:
        return
    merged = dict(u.settings or {})
    merged["active_language"] = lang
    u.settings = merged
    from sqlalchemy.orm.attributes import flag_modified
    flag_modified(u, "settings")


# ----------------------------------------------------- target-text share
def tl_share(text: str, lang: str) -> float:
    """How much of `text` is target language — drives graduation signals.
    Script languages: character share. Latin-script targets share the
    student's alphabet, so stopword hits over words approximate it."""
    f = features(lang)
    stripped = re.sub(r"\s", "", text)
    if not stripped:
        return 0.0
    if f.get("tl_regex"):
        hits = len(re.findall(f["tl_regex"], text))
        return hits / len(stripped)
    words = re.findall(r"[A-Za-zÀ-ÿ]+", text.lower())
    if not words:
        return 0.0
    stop = set(f.get("stopwords") or ())
    return sum(1 for w in words if w in stop) * 3.0 / len(words)  # rough


def has_tl_text(text: str, lang: str) -> bool:
    f = features(lang)
    if f.get("tl_regex"):
        return bool(re.search(f["tl_regex"], text))
    stop = set(f.get("stopwords") or ())
    words = re.findall(r"[A-Za-zÀ-ÿ]+", text.lower())
    return any(w in stop for w in words)
