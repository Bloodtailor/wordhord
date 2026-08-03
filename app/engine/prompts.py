"""Prompt loader — prompts are repo artifacts (prompts/{lang}/{task}.md),
versioned, layered: task card + rulebook layer + learner context + persona.
{{INCLUDE:path}} pulls shared blocks; {{VAR}} placeholders fill at call time.

A drop-in module brings its own prompts in `modules/<id>/prompts/`, laid out
the same way. The search runs core first, then each module: **a module ADDS
tasks, it never shadows a core one** — silent shadowing is how a prompt
change stops taking effect for no visible reason, so the collision is a
failing test (`tests/test_modules.py`) rather than a precedence rule to
remember.
"""
from __future__ import annotations

from app.platform import language_registry
import re
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = REPO_ROOT / "prompts"
_INCLUDE = re.compile(r"\{\{INCLUDE:([^}]+)\}\}")


def roots() -> list[Path]:
    """Every directory laid out like `prompts/`: core, then the modules'."""
    return [PROMPTS_DIR, *sorted((REPO_ROOT / "modules").glob("*/prompts"))]


def _find(lang: str, task: str) -> Path | None:
    for root in roots():
        for sub in (lang, "shared"):
            p = root / sub / f"{task}.md"
            if p.exists():
                return p
    return None


@lru_cache(maxsize=64)
def _raw(lang: str, task: str) -> str:
    p = _find(lang, task)
    if p is None:                     # let the caller see which task, not a
        raise FileNotFoundError(      # bare path from four directories ago
            f"no prompt for task {task!r} (language {lang!r})")
    text = p.read_text(encoding="utf-8")

    def sub(m):
        rel = m.group(1).strip()
        for root in roots():
            inc = root / rel
            if inc.exists():
                return inc.read_text(encoding="utf-8")
        raise FileNotFoundError(f"{p}: {{{{INCLUDE:{rel}}}}} not found")

    return _INCLUDE.sub(sub, text)


def pack_exists(lang: str) -> bool:
    """A language is startable when it has its own prompt pack OR the
    generic shared pack covers it (Bootstrap Protocol: config away)."""
    if (PROMPTS_DIR / lang).is_dir():
        return True
    return lang in language_registry.LANGS and \
        (PROMPTS_DIR / "shared" / "generate_placement.md").exists()


def load(lang: str, task: str, **vars) -> str:
    text = _raw(lang, task)
    # Generic (shared/) templates need to know which language they serve —
    # auto-filled so every caller doesn't have to pass them.
    f = language_registry.features(lang)
    vars.setdefault("LANGUAGE_NAME", language_registry.name_en(lang))
    vars.setdefault("LANGUAGE_NATIVE_NAME", language_registry.autonym(lang))
    vars.setdefault("LANGUAGE_CODE", lang)
    vars.setdefault("READING_HELP", f["reading_help"])
    for k, v in vars.items():
        text = text.replace("{{" + k + "}}", str(v))
    # Unfilled optional blocks collapse to empty.
    text = re.sub(r"\{\{[A-Z_]+\}\}", "", text)
    return text
