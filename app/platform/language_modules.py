"""The LanguageModule seam — where a language plugs its own behaviour in.

`language_registry.py` next door holds the static *facts* about a language
(its name, its sentence enders, whether the learner already reads the
script). This holds the *behaviour*: the things only that language can do —
Japanese morphological analysis, kanji→kana before synthesis, a hand-built
kana curriculum, a kanji-bearing unlock gate.

Core never asks "is this Japanese?". It asks the active language's module
whether it provides a hook, and does the sane generic thing when it does
not. **Every hook is optional and every absence has a documented fallback**
(Aaron, A3): with `modules/lang-ja/` deleted, Japanese still works as a
plain language — the LLM annotates instead of Sudachi, the voice reads
kanji as best it can, the garden generates its kana list like any other
script. Degraded, never broken.

Why it lives in `platform/`: the engine needs the tokenizer hook and the
services need the rest, so the seam has to sit below both. The
implementations sit *above* everything, in `modules/`, and are injected at
the composition root — `app/main.py` calls `set_provider`, the same way it
hands `unlock_rules` to `services/unlocks.py`. Dependencies still point one
way.

Adding a hook is cheap and is the right move: when a leak site does not fit
an existing hook, **add the hook here** rather than special-casing a
language somewhere in core (A3 again — the core's job is to carry whatever
seam makes a language module integrate seamlessly).
"""
from __future__ import annotations

from typing import Any, Callable, Protocol


class LanguageModule(Protocol):
    """What a language module may provide. None of it is required.

    A module implements the hooks it has something to say about; `hook()`
    returns None for the rest and the caller falls back.
    """

    def tokenize(self, text: str) -> list[dict] | None:
        """Envelope-shaped tokens from a local analyzer, or None when the
        analyzer is unavailable (the caller falls back to LLM annotation).
        Fallback: core segments spaced scripts itself, and gives up on
        unspaced ones."""

    def tokenizer_ready(self) -> bool:
        """Whether `tokenize` can actually run right now — an analyzer with
        a missing dictionary is installed but not ready."""

    def tts_preprocess(self, text: str) -> str:
        """Rewrite text for synthesis (ja: kanji→kana, because ElevenLabs
        guesses readings). Fallback: synthesize the text as written."""

    def script_curriculum(self) -> dict | None:
        """The Garden's symbol inventory, hand-built. Fallback: core
        generates one from the shared `generate_script` prompt."""

    def unlock_gates(self, s: Any, user: int, language: str) -> dict[str, int]:
        """Measured values for gate names a manifest declares beyond the
        core `familiar_plus` / `queued` (ja: `kanji_bearing`). Fallback: an
        unmeasurable gate reads zero, so the room stays shut."""

    def top_up(self, language: str) -> None:
        """The module's own budget-aware pre-generation pass, called by the
        scheduler. Fallback: nothing to pre-generate."""


def _no_modules(_language: str) -> Any:
    return None


_provider: Callable[[str], Any] = _no_modules


def set_provider(fn: Callable[[str], Any]) -> None:
    """Wired once, by the composition root."""
    global _provider
    _provider = fn


def for_language(language: str) -> Any:
    """The active language's module, or None if it isn't installed."""
    return _provider(language)


def hook(language: str, name: str) -> Callable | None:
    """The named hook, or None. Call sites read:

        fn = language_modules.hook(lang, "tts_preprocess")
        return fn(text) if fn else text

    Deliberately explicit rather than a dispatcher with defaults — the
    fallback belongs next to the call, where the reader can see what
    happens without the module.
    """
    module = for_language(language)
    return getattr(module, name, None) if module is not None else None
