"""Canonicalization rulebook — ja-0.1 (doc 03 §4), enforced in code.

Convention gaps found in audits become new rules here, never silent
judgment calls. The rulebook is embedded in prompts AND enforced by this
post-processor; the prompt text version lives in prompts/ja/_rulebook.md.
"""
from __future__ import annotations

import re
import unicodedata

RULEBOOK_VERSION = "ja-0.1"

HIRAGANA = re.compile(r"^[぀-ゟー]+$")
KATAKANA = re.compile(r"^[゠-ヿー・]+$")
HAS_KANJI = re.compile(r"[一-鿿㐀-䶿々]")
PUNCT_POS = {"punct", "punctuation", "symbol", "sym"}
FUNCTION_POS = {"particle", "auxiliary", "aux", "copula", "conjunction"}
CONJUNCTIONS = {"それから", "でも", "だから", "しかし", "そして", "また",
                "けど", "けれど", "けれども", "が", "のに", "ので"}
II_VARIANTS = {"良い", "よい"}

KATA_TO_HIRA = {chr(k): chr(k - 0x60) for k in range(0x30A1, 0x30F7)}


def kata_to_hira(text: str) -> str:
    return "".join(KATA_TO_HIRA.get(ch, ch) for ch in text)


def normalize_kana(text: str) -> str:
    """Kana-normalized comparison space (IME-aware answer checking)."""
    return kata_to_hira(unicodedata.normalize("NFKC", text or "").strip())


def is_punct_token(tok: dict) -> bool:
    pos = (tok.get("pos") or "").lower()
    if pos in PUNCT_POS:
        return True
    surface = tok.get("surface", "")
    return all(not ch.isalnum() and not (
        "぀" <= ch <= "ヿ" or "一" <= ch <= "鿿") for ch in surface)


def is_function_word(tok: dict) -> bool:
    """Rules 3+5: closed-class POS and named conjunctions are function words."""
    if tok.get("function_word"):
        return True
    pos = (tok.get("pos") or "").lower()
    if pos in FUNCTION_POS:
        return True
    return tok.get("lemma", "") in CONJUNCTIONS


def is_content_word(tok: dict) -> bool:
    """Known-rate is computed over content words only (rule 5 — counting
    particles fakes comprehension). Learner-mixed foreign words don't count."""
    return not is_punct_token(tok) and not is_function_word(tok) \
        and not tok.get("non_study", False) \
        and (tok.get("pos") or "").lower() != "foreign"


KANA_ONLY = re.compile(r"^[぀-ゟ゠-ヿー・]+$")
HAS_KATAKANA = re.compile(r"[゠-ヿ]")
NUMERIC_SURFACE = re.compile(r"^[0-9０-９〇,，.．%％]+$")


def valid_reading_script(tok: dict) -> bool:
    """Rule 1: readings in hiragana; katakana loanword (segments) keep
    katakana — so ジョージ先生 may read ジョージせんせい, but a pure-kanji
    surface never takes a katakana reading.
    Rule 11 (redline session 2 — found live on ３対０): numeral surfaces may
    read in katakana (０→ゼロ is the natural loanword reading); rejecting it
    killed whole-turn annotation over one digit."""
    reading = tok.get("reading", "")
    if not reading:
        return is_punct_token(tok)
    if not KANA_ONLY.match(reading):
        return False
    if HAS_KATAKANA.search(reading) and not HAS_KATAKANA.search(tok.get("surface", "")) \
            and not NUMERIC_SURFACE.match(tok.get("surface", "")):
        return False
    return True


def canonicalize_token(tok: dict) -> dict:
    """Apply ja-0.1 conventions in place; returns the token."""
    # Rule 2: いい is the learner-facing lemma; 良い/よい variant-link to it.
    if tok.get("lemma") in II_VARIANTS and tok.get("lemma_reading") in ("よい", "いい"):
        tok["variant_of"] = tok["lemma"]
        tok["lemma"], tok["lemma_reading"] = "いい", "いい"
    # Rule 3/5: function-word classification.
    if is_function_word(tok):
        tok["function_word"] = True
    # Rule 6: proper nouns are non_study.
    if (tok.get("pos") or "").lower() in ("proper_noun", "propn", "name"):
        tok["non_study"] = True
    # Rule 8: counters get their own pos.
    if (tok.get("pos") or "").lower() == "counter":
        tok["pos"] = "counter"
    # Readings for kanji-less surfaces default to the surface itself.
    if not tok.get("reading") and not is_punct_token(tok):
        tok["reading"] = tok["surface"]
    return tok


def suru_verb_mwe(tokens: list[dict]) -> list[tuple[int, int]]:
    """Rule 4: noun + する pairs → MWE spans (indices) for auto-registration."""
    spans = []
    for i in range(len(tokens) - 1):
        a, b = tokens[i], tokens[i + 1]
        if (b.get("lemma") == "する" and (a.get("pos") or "").lower() == "noun"
                and a.get("mwe_id") is not None
                and a.get("mwe_id") == b.get("mwe_id")):
            spans.append((i, i + 1))
    return spans


def decontract(surface: str) -> str | None:
    """Rule 7 (forward direction): contraction → canonical grammar id.
    The Eavesdropper decoder applies this in reverse."""
    table = {"ちゃった": "てしまう-past", "ちゃう": "てしまう", "じゃ": "では",
             "なきゃ": "なければ", "なくちゃ": "なくては", "とく": "ておく",
             "てる": "ている", "でる": "でいる", "って": "quotation-と"}
    for k, v in table.items():
        if k in surface:
            return v
    return None
