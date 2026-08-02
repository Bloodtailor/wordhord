"""Local (non-LLM) tokenization — the mechanical half of annotation.

Pluggable per language: ja uses SudachiPy (offline morphological analysis —
surface, reading, dictionary form, POS: everything SurfaceMap matching
needs); spaced Latin-script languages use plain Unicode word segmentation
(the SurfaceMap memo supplies lemmas once a form has been adjudicated
once). A language with neither reports unavailable and callers fall back
to the full LLM annotation path (that's ko until an analyzer is added).

Tokens come back in envelope shape (surface/joiner/reading/lemma/...);
concat-exactness (D4) holds by construction. Fields the analyzer cannot
know (gloss_en, band, sense_hint) stay empty — the database or the gap
annotator (engine/annotate) fills them.
"""
from __future__ import annotations

import re
import threading
from functools import lru_cache

from app.platform import language_registry
from app.engine import rulebook

# ------------------------------------------------------------------ ja

_HAS_KANA = re.compile(r"[぀-ヿ]")
_HAS_LATIN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")

_sudachi_local = threading.local()  # Sudachi tokenizers are not thread-safe
_sudachi_dict = None
_sudachi_failed = False


def _sudachi():
    """Per-thread tokenizer over one shared dictionary; None if unavailable."""
    global _sudachi_dict, _sudachi_failed
    if _sudachi_failed:
        return None
    tok = getattr(_sudachi_local, "tok", None)
    if tok is not None:
        return tok
    try:
        from sudachipy import dictionary, tokenizer
        if _sudachi_dict is None:
            _sudachi_dict = dictionary.Dictionary()
        _sudachi_local.tok = (_sudachi_dict.create(),
                              tokenizer.Tokenizer.SplitMode.C)
        return _sudachi_local.tok
    except Exception:
        _sudachi_failed = True
        return None


def _ja_pos(pos: tuple) -> str:
    p1 = pos[0]
    if p1 in ("補助記号", "記号", "空白"):
        return "punct"
    if "助数詞" in pos:
        return "counter"
    simple = {"助詞": "particle", "助動詞": "auxiliary", "接続詞": "conjunction",
              "代名詞": "pronoun", "感動詞": "interjection", "動詞": "verb",
              "形容詞": "adjective", "形状詞": "adjective", "連体詞": "adjective",
              "副詞": "adverb", "接頭辞": "prefix", "接尾辞": "suffix"}
    if p1 in simple:
        return simple[p1]
    if p1 == "名詞":
        if pos[1] == "数詞":
            return "number"
        if pos[1] == "固有名詞":
            return "proper_noun"
        return "noun"
    return "expression"


def _ja_reading(surface: str, kata_reading: str) -> str:
    """Rule 1/11: hiragana readings, except katakana(-containing) and
    numeric surfaces keep the katakana reading."""
    if rulebook.HAS_KATAKANA.search(surface) or \
            rulebook.NUMERIC_SURFACE.match(surface):
        return kata_reading
    return rulebook.kata_to_hira(kata_reading)


@lru_cache(maxsize=4096)
def _ja_lemma_reading(lemma: str) -> str:
    tok = _sudachi()
    if tok is None:
        return ""
    dic, mode = tok
    kata = "".join(m.reading_form() for m in dic.tokenize(lemma, mode))
    return _ja_reading(lemma, kata)


def _punct(surface: str) -> dict:
    return {"surface": surface, "joiner": "", "reading": "", "lemma": "",
            "lemma_reading": "", "pos": "punct", "gloss_en": "",
            "function_word": False}


def _tokenize_ja(text: str) -> list[dict] | None:
    tok = _sudachi()
    if tok is None:
        return None
    dic, mode = tok
    tokens: list[dict] = []
    sahen: list[bool] = []
    for m in dic.tokenize(text, mode):
        surface = m.surface()
        if not surface:
            continue
        pos_tuple = m.part_of_speech()
        if surface.isspace() or pos_tuple[0] == "空白":
            if tokens:
                tokens[-1]["joiner"] += surface
            else:
                tokens.append(_punct(surface))
                sahen.append(False)
            continue
        pos = _ja_pos(pos_tuple)
        if pos == "punct":
            tokens.append(_punct(surface))
            sahen.append(False)
            continue
        if _HAS_LATIN.search(surface) and not _HAS_KANA.search(surface) \
                and not rulebook.HAS_KANJI.search(surface):
            # learner-mixed non-Japanese words: no lexeme, gloss = itself
            tokens.append({"surface": surface, "joiner": "", "reading": "",
                           "lemma": "", "lemma_reading": "", "pos": "foreign",
                           "gloss_en": surface, "function_word": False})
            sahen.append(False)
            continue
        lemma = m.dictionary_form() or surface
        reading = _ja_reading(surface, m.reading_form())
        tokens.append({
            "surface": surface, "joiner": "", "reading": reading,
            "lemma": lemma,
            "lemma_reading": reading if lemma == surface
            else _ja_lemma_reading(lemma),
            "pos": pos,
            "function_word": pos in ("particle", "auxiliary", "conjunction"),
        })
        sahen.append("サ変可能" in pos_tuple)
    # Rule 4: noun(サ変可能) + する share an mwe_id.
    mwe_id = 1
    for i in range(len(tokens) - 1):
        if sahen[i] and tokens[i + 1].get("lemma") == "する" \
                and tokens[i + 1].get("pos") == "verb":
            tokens[i]["mwe_id"] = tokens[i + 1]["mwe_id"] = mwe_id
            mwe_id += 1
    for t in tokens:
        # rulebook BEFORE matching, so よい lemmatizes to いい etc. and
        # variant forms hit their canonical lexemes
        rulebook.canonicalize_token(t)
    return tokens


# -------------------------------------------------------- spaced scripts

_SPACED_TOKEN = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*|[^\w\s]+|_+")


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

_ANALYZERS = {"ja": _tokenize_ja}


def available(language: str) -> bool:
    if language in _ANALYZERS:
        return language != "ja" or _sudachi() is not None
    return bool(language_registry.features(language).get("learner_knows_script"))


def tokenize(text: str, language: str) -> list[dict] | None:
    """Envelope-shaped tokens, or None when no local tokenizer exists
    (callers fall back to full LLM annotation)."""
    if language in _ANALYZERS:
        return _ANALYZERS[language](text)
    if language_registry.features(language).get("learner_knows_script"):
        return _tokenize_spaced(text)
    return None
