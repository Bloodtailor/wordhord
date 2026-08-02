"""Prompt loader — prompts are repo artifacts (prompts/{lang}/{task}.md),
versioned, layered: task card + rulebook layer + learner context + persona.
{{INCLUDE:path}} pulls shared blocks; {{VAR}} placeholders fill at call time.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
_INCLUDE = re.compile(r"\{\{INCLUDE:([^}]+)\}\}")


@lru_cache(maxsize=64)
def _raw(lang: str, task: str) -> str:
    p = PROMPTS_DIR / lang / f"{task}.md"
    if not p.exists():
        p = PROMPTS_DIR / "shared" / f"{task}.md"
    text = p.read_text(encoding="utf-8")

    def sub(m):
        inc = PROMPTS_DIR / m.group(1).strip()
        return inc.read_text(encoding="utf-8")

    return _INCLUDE.sub(sub, text)


def pack_exists(lang: str) -> bool:
    """A language is startable when it has its own prompt pack OR the
    generic shared pack covers it (Bootstrap Protocol: config away)."""
    if (PROMPTS_DIR / lang).is_dir():
        return True
    from app.services import languages
    return lang in languages.LANGS and \
        (PROMPTS_DIR / "shared" / "generate_placement.md").exists()


def load(lang: str, task: str, **vars) -> str:
    text = _raw(lang, task)
    # Generic (shared/) templates need to know which language they serve —
    # auto-filled so every caller doesn't have to pass them.
    from app.services import languages
    f = languages.features(lang)
    vars.setdefault("LANGUAGE_NAME", languages.name_en(lang))
    vars.setdefault("LANGUAGE_NATIVE_NAME", languages.autonym(lang))
    vars.setdefault("LANGUAGE_CODE", lang)
    vars.setdefault("READING_HELP", f["reading_help"])
    for k, v in vars.items():
        text = text.replace("{{" + k + "}}", str(v))
    # Unfilled optional blocks collapse to empty.
    text = re.sub(r"\{\{[A-Z_]+\}\}", "", text)
    return text
