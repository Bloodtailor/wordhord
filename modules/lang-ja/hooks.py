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

from . import rulebook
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
    from .kanji import study as kanji_study
    known = estimator.item_ids_with_status(s, user, language,
                                           ("familiar", "mastered"))
    return {"kanji_bearing": kanji_study.kanji_bearing_count(s, known)}


def top_up(language: str) -> None:
    """Keep the kanji map level with the hoard: every kanji met in a word
    gets decomposed without waiting to be tapped (Aaron, 2026-07-13)."""
    from .kanji import characters as kanji_characters
    kanji_characters.ensure_missing_kanji_data(language, limit=24)


# ---------------------------------------------------- envelope conventions

canonicalize_token = rulebook.canonicalize_token
reading_is_valid = rulebook.valid_reading_script
multiword_spans = rulebook.suru_verb_mwe
normalize_for_compare = rulebook.normalize_kana


def conventions_version() -> str:
    return rulebook.RULEBOOK_VERSION


def index_lexeme(s: OrmSession, lexeme) -> None:
    """One row per kanji in the lemma — the index Kanji Genesis reads and
    the Atlas searches. Written at creation, so a word joins the kanji map
    the moment it is first met."""
    from .kanji import study as kanji_study
    if rulebook.HAS_KANJI.search(lexeme.lemma):
        kanji_study.index_kanji(s, lexeme)


# --------------------------------------------------------- render policy

def furigana(s: OrmSession, user: int, language: str, tokens: list[dict],
             default_on: bool) -> None:
    """Ruby readings over kanji, shown until the learner's kanji prove
    known. D3=on: furigana until every kanji in the word reads p ≥ .8.
    D3=off: it appears only where a reveal already showed one is unknown."""
    from .kanji import study as kanji_study
    chars = {ch for t in tokens for ch in t.get("surface", "")
             if rulebook.HAS_KANJI.match(ch)}
    p = kanji_study.read_probability(s, user, language, chars)
    for t in tokens:
        in_word = [ch for ch in t.get("surface", "")
                   if rulebook.HAS_KANJI.match(ch)]
        # `ruby` says the token HAS a reading layer, `furigana_show` says
        # whether it starts visible — the ruby element must exist either
        # way, because tapping it is how the learner peeks at the reading.
        t["ruby"] = bool(in_word)
        if not in_word:
            t["furigana_show"] = False
        elif default_on:
            t["furigana_show"] = not all(p.get(c, 0) >= 0.8 for c in in_word)
        else:
            t["furigana_show"] = any(0 < p.get(c, 0) < 0.5 for c in in_word)


def card_back_extra(s: OrmSession, user: int, language: str, lexeme,
                    intent: str) -> str:
    """`kanji: 食（eat）物（thing）` under the gloss, in word order — the
    whole point of the "kanji" card intent. Nothing for any other intent,
    and nothing for a word written without kanji."""
    if intent != "kanji":
        return ""
    from .kanji import study as kanji_study
    return kanji_study.kanji_gloss_line(s, lexeme.id)


def popover_sections(s: OrmSession, user: int, language: str,
                     lexeme) -> list[dict]:
    """"the kanji ▸" opens the Genesis breakdown instead of queueing —
    offered only for a word actually written with kanji."""
    if not rulebook.HAS_KANJI.search(lexeme.lemma or ""):
        return []
    return [{"id": "kanji", "label": "the kanji ▸"}]


def search_hint() -> str:
    return "kanji / word / meaning…"


def search_item_ids(s: OrmSession, language: str, query: str):
    """Kanji in the query mean "every word containing ALL of them" — the
    Atlas's hoard search. None when the query holds no kanji, which is the
    Atlas's signal to search text instead."""
    from .kanji import study as kanji_study
    chars = [ch for ch in query if rulebook.HAS_KANJI.match(ch)]
    if not chars:
        return None
    match: set | None = None
    for ch in chars:
        found = kanji_study.lexeme_ids_with(s, ch)
        match = found if match is None else (match & found)
    return match or set()
