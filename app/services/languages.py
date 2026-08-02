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
    """English name — what every prompt wants, because every prompt is
    written in English and reads this next to other English names."""
    return features(lang)["name_en"]


def autonym(lang: str) -> str:
    """The language's name in itself (日本語). UI chrome, not prompts."""
    return features(lang)["name"]


def native_name(s: OrmSession, user: int = 1) -> str:
    """English name of the student's NATIVE language, for prompt injection.
    The single answer: three rooms had drifting copies of this table."""
    u = s.get(User, user)
    return name_en(u.native_language if u else "en")


# ------------------------------------------------------- active language
def started_languages(s: OrmSession, user: int = 1) -> list[dict]:
    """Languages with a live (non-archived, onboarded) profile."""
    profs = s.execute(select(Profile).where(
        Profile.user == user, Profile.archived == False,  # noqa: E712
        Profile.onboarded == True)).scalars().all()  # noqa: E712
    return [{"code": p.language,
             "name": autonym(p.language),
             "name_en": name_en(p.language),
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


def teacher_name(s: OrmSession, lang: str) -> str:
    """The teacher's name for this language, from its `Language` row.

    Japanese has ジョージ先生. Languages Aaron hasn't named yet fall back to a
    neutral word rather than a Japanese honorific — naming them is his call
    (TOUR item), and 先生 for a Korean teacher is the same lie as `lang="ja"`.
    """
    from app.core.models import Language
    row = s.get(Language, lang)
    return ((row.settings or {}).get("teacher_name") if row else "") or "Teacher"


def resolve(lang: str, user: int = 1, s: OrmSession | None = None) -> str:
    """Fill in an unstated language with the user's active one.

    THE replacement for `lang: str = "ja"`. A route that hardcoded "ja" was
    only ever correct because the client always sends `lang`; the day it
    didn't, a Korean learner got Japanese. Pass the session if you already
    hold one — this opens its own otherwise, which is fine on the rare path
    where the caller genuinely omitted the language.
    """
    if lang:
        return lang
    if s is not None:
        return active_language(s, user)
    from app.core.db import session_scope
    with session_scope() as own:
        return active_language(own, user)


def req_lang(body: dict, s: OrmSession | None = None) -> str:
    """`resolve` for a POST body — accepts either key the clients use."""
    stated = body.get("lang") or body.get("language") or ""
    try:
        user = int(body.get("user", 1) or 1)
    except (TypeError, ValueError):
        user = 1
    return resolve(stated, user, s)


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
