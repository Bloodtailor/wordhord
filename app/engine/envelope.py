"""The Content Envelope — validate, concat-exact (D4 joiners), canonicalize.

No raw text exists in the system: every generated string of target-language
content passes through here. Hard requirements (doc 03 §3):
  - tokens concatenate byte-exactly to text (each token carries a trailing
    `joiner` — "" for spaceless languages, the following whitespace for
    spaced ones; machine-checked — ledger addendum D4);
  - readings hiragana except katakana loanwords (ja rulebook);
  - every non-punct token carries lemma + lemma_reading + gloss;
  - grammar points reference the named registry.
Validators run in production paths, not just tests (AC-9).
"""
from __future__ import annotations

import json
from typing import Callable

from app.engine import rulebook

REQUIRED_TOKEN_FIELDS = ("surface", "reading", "lemma", "lemma_reading",
                         "pos", "gloss_en")


class EnvelopeError(Exception):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems[:5]))


def validate(env: dict, language: str = "ja") -> list[str]:
    """Returns a list of problems; empty list = valid."""
    problems: list[str] = []
    if not isinstance(env, dict):
        return ["envelope is not an object"]
    text = env.get("text")
    tokens = env.get("tokens")
    if not isinstance(text, str) or not text:
        problems.append("missing text")
    if not isinstance(tokens, list) or not tokens:
        problems.append("missing tokens")
    if problems:
        return problems

    # D4 — concat-exactness with token-attached joiners.
    rebuilt = "".join(t.get("surface", "") + t.get("joiner", "") for t in tokens)
    if rebuilt != text:
        problems.append(
            f"concat mismatch: rebuilt {len(rebuilt)} chars != text {len(text)}")

    for i, tok in enumerate(tokens):
        if rulebook.is_punct_token(tok):
            continue
        for f in REQUIRED_TOKEN_FIELDS:
            if not tok.get(f):
                problems.append(f"token {i} ({tok.get('surface', '?')}): missing {f}")
                break
        if language == "ja" and tok.get("reading") and \
                not rulebook.valid_reading_script(tok):
            problems.append(
                f"token {i} ({tok.get('surface')}): reading script violates rule 1")

    for gp in env.get("grammar_points", []):
        if not gp.get("id"):
            problems.append("grammar point missing id")
    return problems


def canonicalize(env: dict, language: str = "ja") -> dict:
    """Apply the language rulebook to every token; tag the envelope."""
    if language == "ja":
        for tok in env.get("tokens", []):
            rulebook.canonicalize_token(tok)
    meta = env.setdefault("meta", {})
    meta.setdefault("language", language)
    meta["rulebook_version"] = rulebook.RULEBOOK_VERSION if language == "ja" \
        else f"{language}-0.0"
    return env


def known_rate(env: dict, known_check: Callable[[dict], bool]) -> float:
    """Realized known-rate over content words only (rule 5)."""
    content = [t for t in env.get("tokens", []) if rulebook.is_content_word(t)]
    if not content:
        return 1.0
    return sum(1 for t in content if known_check(t)) / len(content)


def parse_llm_json(raw: str) -> dict:
    """LLM output → dict, tolerating markdown fences."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw
        if raw.rstrip().endswith("```"):
            raw = raw.rstrip()[:-3]
        if raw.lstrip().startswith("json"):
            raw = raw.lstrip()[4:]
    return json.loads(raw)


def generate_validated(call: Callable[[str | None], str], *, language: str = "ja",
                       max_retries: int = 2) -> tuple[dict, int]:
    """Bounded-retry loop: call(feedback) -> raw JSON; validate; retry with
    named offenders; raise EnvelopeError after max_retries. Returns
    (envelope, retries_used)."""
    feedback = None
    problems: list[str] = []
    for attempt in range(max_retries + 1):
        raw = call(feedback)
        try:
            env = parse_llm_json(raw)
        except (json.JSONDecodeError, ValueError) as e:
            problems = [f"invalid JSON: {e}"]
            feedback = "Your previous reply was not valid JSON. Return ONLY the JSON object."
            continue
        problems = validate(env, language)
        if not problems:
            return canonicalize(env, language), attempt
        feedback = ("Your previous envelope had these problems — fix them and "
                    "return the corrected JSON only: " + "; ".join(problems[:8]))
    raise EnvelopeError(problems)
