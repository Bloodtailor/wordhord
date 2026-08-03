"""Local (non-LLM) tokenization — the mechanical half of annotation.

Core knows one segmenter: plain Unicode word segmentation for languages
whose script the learner already reads (the SurfaceMap memo supplies lemmas
once a form has been adjudicated once). Anything better is the language's
own business and arrives through the `tokenize` hook — Japanese plugs
SudachiPy in from `modules/lang-ja/`. A language with neither reports
unavailable and callers fall back to the full LLM annotation path.

Tokens come back in envelope shape (surface/joiner/reading/lemma/...);
concat-exactness (D4) holds by construction. Fields the analyzer cannot
know (gloss_en, band, sense_hint) stay empty — the database or the gap
annotator (engine/annotate) fills them.
"""
from __future__ import annotations

import re

from app.platform import language_modules, language_registry

_SPACED_TOKEN = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*|[^\w\s]+|_+")


def _punct(surface: str) -> dict:
    return {"surface": surface, "joiner": "", "reading": "", "lemma": "",
            "lemma_reading": "", "pos": "punct", "gloss_en": "",
            "function_word": False}


def _tokenize_spaced(text: str) -> list[dict]:
    """Word/punct segmentation for languages whose script the learner
    already reads. No lemma knowledge — the SurfaceMap memo and the gap
    annotator carry that; reading = the word itself (LANGS reading_help)."""
    tokens: list[dict] = []
    pos_ = 0

    def gap(upto: int):
        g = text[pos_:upto]
        if g:
            if tokens:
                tokens[-1]["joiner"] += g
            else:
                tokens.append(_punct(g))

    for m in _SPACED_TOKEN.finditer(text):
        gap(m.start())
        surface = m.group(0)
        if re.match(r"[^\W_]", surface):
            tokens.append({"surface": surface, "joiner": "",
                           "reading": surface, "lemma": "",
                           "lemma_reading": "", "pos": "",
                           "function_word": False})
        else:
            tokens.append(_punct(surface))
        pos_ = m.end()
    gap(len(text))
    return tokens


# ---------------------------------------------------------------- public

def _spaced(language: str) -> bool:
    return bool(language_registry.features(language).get("learner_knows_script"))


def available(language: str) -> bool:
    if language_modules.hook(language, "tokenize") is not None:
        ready = language_modules.hook(language, "tokenizer_ready")
        return bool(ready()) if ready is not None else True
    return _spaced(language)


def tokenize(text: str, language: str) -> list[dict] | None:
    """Envelope-shaped tokens, or None when no local tokenizer exists
    (callers fall back to full LLM annotation)."""
    fn = language_modules.hook(language, "tokenize")
    if fn is not None:
        return fn(text)
    return _tokenize_spaced(text) if _spaced(language) else None
