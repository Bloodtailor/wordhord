"""Token predicates — the questions about a token that are not any one
language's business.

These read `pos` and `function_word`, which are fields **we** define in the
envelope schema, so they mean the same thing in every language. They used
to live in `rulebook.py`, whose version string is `ja-0.1` — so eight rooms
and the whole engine were importing the Japanese rulebook to ask "is this
punctuation?".

The language-specific half stayed behind: a language's own conventions
(which surfaces are function words beyond the closed-class POS, what a
valid reading looks like, how a lemma canonicalizes) arrive through the
hooks in `app/platform/language_modules.py`, and the language stamps its
verdicts onto the token during canonicalization. By the time anything here
runs, `function_word` already carries whatever the language decided.
"""
from __future__ import annotations

PUNCT_POS = {"punct", "punctuation", "symbol", "sym"}
FUNCTION_POS = {"particle", "auxiliary", "aux", "copula", "conjunction"}


def is_punct_token(tok: dict) -> bool:
    """Punctuation by declared POS, or by having no letters or digits in it
    at all. `str.isalnum()` is Unicode-aware — kana, kanji, hangul and
    accented Latin are all alphanumeric to it, and 。、「 are not — so this
    needs no per-script character ranges."""
    if (tok.get("pos") or "").lower() in PUNCT_POS:
        return True
    return all(not ch.isalnum() for ch in tok.get("surface", ""))


def is_function_word(tok: dict) -> bool:
    """Closed-class POS, or a surface the language's conventions already
    flagged during canonicalization (ja: its named conjunctions)."""
    if tok.get("function_word"):
        return True
    return (tok.get("pos") or "").lower() in FUNCTION_POS


def is_content_word(tok: dict) -> bool:
    """Known-rate is computed over content words only (rule 5 — counting
    particles fakes comprehension). Learner-mixed foreign words don't
    count, and neither do proper nouns marked non-study."""
    return not is_punct_token(tok) and not is_function_word(tok) \
        and not tok.get("non_study", False) \
        and (tok.get("pos") or "").lower() != "foreign"
