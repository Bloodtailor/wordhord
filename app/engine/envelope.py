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

from app.engine.tokens import is_content_word, is_punct_token
from app.platform import language_modules

REQUIRED_TOKEN_FIELDS = ("surface", "reading", "lemma", "lemma_reading",
                         "pos", "gloss_en")


class EnvelopeError(Exception):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems[:5]))


def _repair_joiners(text: str, tokens: list[dict]) -> None:
    """Mechanical joiner repair (convention enforcement, not trust): if the
    token SURFACES match text in order, recompute each joiner as the exact
    gap between consecutive surfaces. Fixes models that guess whitespace."""
    pos = 0
    spans = []
    for t in tokens:
        surf = t.get("surface", "")
        if not surf:
            return
        idx = text.find(surf, pos)
        # gaps between surfaces may only be whitespace — anything else means
        # the tokenization itself is wrong and must bounce back to the model
        if idx == -1 or idx - pos > 4 or not text[pos:idx].isspace() and idx != pos:
            return
        spans.append((t, idx, idx + len(surf)))
        pos = idx + len(surf)
    if spans and spans[0][1] != 0:
        return
    if pos != len(text) and not text[pos:].isspace():
        return
    for k, (t, _start, end) in enumerate(spans):
        nxt = spans[k + 1][1] if k + 1 < len(spans) else len(text)
        t["joiner"] = text[end:nxt]


def validate(env: dict, language: str) -> list[str]:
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
    _repair_joiners(text, tokens)
    rebuilt = "".join(t.get("surface", "") + t.get("joiner", "") for t in tokens)
    if rebuilt != text:
        i = next((k for k in range(min(len(rebuilt), len(text)))
                  if rebuilt[k] != text[k]), min(len(rebuilt), len(text)))
        problems.append(
            "concat mismatch at char %d: text has %r, your tokens rebuild to %r "
            "— token surfaces must be exact contiguous substrings of text"
            % (i, text[max(0, i - 5):i + 8], rebuilt[max(0, i - 5):i + 8]))

    for i, tok in enumerate(tokens):
        if is_punct_token(tok):
            continue
        if (tok.get("pos") or "").lower() == "foreign":
            continue  # learner-mixed non-target words: surface + gloss only
        for f in REQUIRED_TOKEN_FIELDS:
            if not tok.get(f):
                problems.append(f"token {i} ({tok.get('surface', '?')}): missing {f}")
                break
        if tok.get("reading") and not _reading_ok(language, tok):
            # The message goes back to the model as retry feedback, so it
            # names the rulebook the reading broke rather than "rule 1",
            # which is a Japanese numbering core has no business knowing.
            problems.append(
                f"token {i} ({tok.get('surface')}): reading script violates "
                f"the {_version(language)} reading rule")

    for gp in env.get("grammar_points", []):
        if not gp.get("id"):
            problems.append("grammar point missing id")
    return problems


def _version(language: str) -> str:
    fn = language_modules.hook(language, "conventions_version")
    return fn() if fn else f"{language}-0.0"


def _reading_ok(language: str, tok: dict) -> bool:
    """A language with no rulebook must not fail validation over a script
    rule nobody taught us — the fallback is that any reading is legal."""
    fn = language_modules.hook(language, "reading_is_valid")
    return True if fn is None else bool(fn(tok))


def canonicalize(env: dict, language: str) -> dict:
    """Apply the language's own conventions to every token; tag the
    envelope with which rulebook did it, so a stored envelope says how it
    was normalized."""
    fn = language_modules.hook(language, "canonicalize_token")
    if fn is not None:
        for tok in env.get("tokens", []):
            fn(tok)
    meta = env.setdefault("meta", {})
    meta.setdefault("language", language)
    meta["rulebook_version"] = _version(language)
    return env


def known_rate(env: dict, known_check: Callable[[dict], bool]) -> float:
    """Realized known-rate over content words only (rule 5)."""
    content = [t for t in env.get("tokens", []) if is_content_word(t)]
    if not content:
        return 1.0
    return sum(1 for t in content if known_check(t)) / len(content)


def lexeme_id_for(env: dict, surface: str) -> int | None:
    """Which lexeme a surface string resolved to inside this envelope.

    An exact token match first, then the smallest token the surface
    contains — a drill target is often a conjugated form whose token is a
    substring of what the model called the target.
    """
    if not surface:
        return None
    for tok in env.get("tokens", []):
        if tok.get("surface") == surface and tok.get("lexeme_id"):
            return tok["lexeme_id"]
    for tok in env.get("tokens", []):
        if tok.get("lexeme_id") and tok.get("surface") \
                and tok["surface"] in surface:
            return tok["lexeme_id"]
    return None


def parse_llm_json(raw: str) -> dict:
    """LLM output → dict, tolerating markdown fences and truncated closers."""
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw
        if raw.rstrip().endswith("```"):
            raw = raw.rstrip()[:-3]
        if raw.lstrip().startswith("json"):
            raw = raw.lstrip()[4:]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # brace-balance repair for responses cut off mid-closer
        stack = []
        in_str = esc = False
        for ch in raw:
            if esc:
                esc = False
            elif ch == "\\" and in_str:
                esc = True
            elif ch == '"':
                in_str = not in_str
            elif not in_str:
                if ch in "{[":
                    stack.append("}" if ch == "{" else "]")
                elif ch in "}]" and stack:
                    stack.pop()
        if in_str:
            raw += '"'
        return json.loads(raw + "".join(reversed(stack)))


def generate_validated(call: Callable[[str | None], str], *, language: str,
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
        else:
            problems = validate(env, language)
            if not problems:
                return canonicalize(env, language), attempt
            feedback = ("Your previous envelope had these problems — fix them "
                        "and return the corrected JSON only: "
                        + "; ".join(problems[:8]))
        # Number the attempt. Two identical corrections in a row would build
        # a byte-identical prompt, and `providers.pay_once` answers identical
        # calls from the one it just made — which would spend a retry without
        # actually retrying. Saying which attempt this is keeps every retry a
        # real one, and tells the model it has already been corrected once.
        feedback += f" (correction attempt {attempt + 1} of {max_retries})"
    raise EnvelopeError(problems)
