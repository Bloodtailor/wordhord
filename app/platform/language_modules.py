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
kanji as best it can, the Garden honestly reports that no curriculum is
installed. Degraded, never broken.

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

import unicodedata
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
        """The Garden's symbol inventory, hand-built in code. Fallback:
        authored `content/script.json` in the module's folder (see
        `language_content.py`), then whatever a pre-authored build cached —
        never generated (Aaron, Q2). A language with none of those has no
        curriculum, and the Garden says so."""

    def unlock_gates(self, s: Any, user: int, language: str) -> dict[str, int]:
        """Measured values for gate names a manifest declares beyond the
        core `familiar_plus` / `queued` (ja: `kanji_bearing`). Fallback: an
        unmeasurable gate reads zero, so the room stays shut."""

    def top_up(self, language: str) -> None:
        """The module's own budget-aware pre-generation pass, called by the
        scheduler. Fallback: nothing to pre-generate."""

    # ------------------------------------------------ envelope conventions
    # A language's rulebook: how its tokens canonicalize, what a valid
    # reading looks like, which runs of tokens are really one word. Core
    # applies whatever it is given and validates nothing it wasn't taught.

    def canonicalize_token(self, tok: dict) -> dict:
        """Apply the language's conventions to one token, in place (ja: the
        いい lemma rule, function-word and proper-noun flags, counters).
        Fallback: the token stands as the model wrote it."""

    def conventions_version(self) -> str:
        """Stamped on every envelope so a stored one says which rulebook
        produced it. Fallback: `<lang>-0.0`, meaning "no conventions"."""

    def reading_is_valid(self, tok: dict) -> bool:
        """Whether a token's reading obeys the language's script rules
        (ja rule 1: hiragana, except katakana and numeric surfaces).
        Fallback: True — core does not invent script rules it wasn't given,
        and a language with no rulebook must not fail validation."""

    def multiword_spans(self, tokens: list[dict]) -> list[tuple[int, int]]:
        """Index pairs that are really one word (ja rule 4: noun + する).
        Fallback: none — every token stands alone."""

    def index_lexeme(self, s: Any, lexeme: Any) -> None:
        """A new lexeme was created; index it however the language needs
        (ja: one row per kanji, which is what Kanji Genesis reads).
        Fallback: nothing to index."""

    def normalize_for_compare(self, text: str) -> str:
        """Fold text into the space where two spellings of the same
        utterance are equal — the Dojo's STT match, the Islands' answer
        check. ja folds katakana onto hiragana. Fallback: NFKC + casefold."""

    # ------------------------------------------------------ render policy

    def furigana(self, s: Any, user: int, language: str, tokens: list[dict],
                 default_on: bool) -> None:
        """Set `furigana_show` on each token. ja shows a reading until the
        word's kanji prove known. Fallback: no token gets furigana — a
        language with no module has no reading layer to show."""

    def card_back_extra(self, s: Any, user: int, language: str, lexeme: Any,
                        intent: str) -> str:
        """Extra text appended to a new flashcard's back for this intent
        (ja: `kanji: 食（eat）物（thing）` on the `kanji` intent). Returns ""
        when the language has nothing to add. Fallback: nothing appended —
        the card back is the reading and the gloss, everywhere."""

    def popover_sections(self, s: Any, user: int, language: str,
                         lexeme: Any) -> list[dict]:
        """Extra actions the word popover should offer for this word
        (ja: "the kanji ▸", when the word is written with any). Each is
        `{"id": ..., "label": ...}` and the client renders what it is
        given. Fallback: none — the popover is the same everywhere else."""

    def search_hint(self) -> str:
        """What the Atlas's search box invites the learner to type — the
        label for `search_item_ids` (ja: kanji, because typing one finds
        every word built with it). Fallback: "word / meaning…", which is
        all a language without the hook can actually do."""

    def search_item_ids(self, s: Any, language: str, query: str):
        """Lexeme ids matching a query in a way only this language can
        answer (ja: every word containing ALL the query's kanji, via the
        `lexeme_kanji` index). Return None when the query says nothing
        special. Fallback: None — the Atlas falls back to text search."""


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


def normalize_for_compare(language: str, text: str) -> str:
    """Fold text into the space where two spellings of the same utterance
    are equal — the Dojo's STT match, the Islands' answer check.

    The one hook whose fallback is an algorithm rather than "skip a step",
    which is why it is wrapped here instead of at each call site: two rooms
    need the identical default, and a second copy of it is a second thing
    to get wrong.
    """
    fn = hook(language, "normalize_for_compare")
    if fn is not None:
        return fn(text)
    return unicodedata.normalize("NFKC", text or "").strip().casefold()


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
