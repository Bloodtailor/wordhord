"""The language registry — what a language IS, before any learner exists.

Static facts and pure text functions: which languages we support, what the
UI must do for each writing system, how to spot target-language text, and
what a language is called. No database, no profile, no session.

It lives in `platform/` because the ENGINE needs it. Generation has to know
that Japanese takes furigana and that a prompt should say "Japanese" rather
than "ja", and the engine must not reach up into `app/services/` to find
that out. Everything here that needs to know about *this learner* — which
language is active, what their native language is, what their teacher is
called — lives in `services/languages.py` instead.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- registry
# script: how the writing system behaves in the UI.
#   furigana      — ruby readings over the surface (ja only)
#   reading_help  — what the token "reading" field should carry
#   learner_knows_script — Latin-script targets: the garden teaches only
#                          the characters English readers DON'T have.
#
# These are FACTS, held here because every language has an answer. Anything
# only one language can DO — Japanese morphological analysis, kanji→kana
# before synthesis, a hand-built kana curriculum — is a hook in
# `language_modules.py` next door, implemented in `modules/lang-<code>/`.
# `tts_respell` used to live here as a flag beside the ja code that read
# it: two declarations of one fact, and the module's presence is the
# honest one.
LANGS = {
    "ja": {"name": "日本語", "name_en": "Japanese",
           "furigana": True, "reading_help": "kana",
           "learner_knows_script": False,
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
