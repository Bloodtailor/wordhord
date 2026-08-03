# modules/lang-ja — Japanese

## Purpose

Everything about Japanese that no other language has: the hooks core calls, the rulebook those
hooks apply, the kanji map, and Kanji Genesis. **One folder is two declarations** — a *language*
module (hooks, no tile) and a *room* module (Kanji Genesis, declared like any other room).

Delete this folder and Japanese still works as a plain language (Aaron, A3): the LLM annotates
instead of Sudachi, the voice reads kanji as best it can, the Garden generates a kana list from the
shared prompt like any other script, the popover offers no kanji view, no furigana is shown, and
Kanji Genesis is simply not there. The `kanji` / `component` / `lexeme_kanji` tables stay in the
database with every row intact, so reinstalling finds the map as it was (A4). Degraded, never
broken.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | Both declarations: `kind: "language"` (`language: "ja"`) and the `kanji_genesis` room. |
| `hooks.py` | One thin function per hook. The only file core ever reaches. |
| `models.py` | **This module's tables** — `kanji`, `component`, `lexeme_kanji` — plus `ensure_tables()`, its door, and `SCHEMA_VERSION`, its own version key. |
| `rulebook.py` | The `ja-0.1` conventions in code: canonicalization, rule 1 readings, する-compounds, katakana folding. Mirrors `prompts/ja/_rulebook.md`. |
| `tokenizer.py` | SudachiPy morphological analysis — surface, reading, dictionary form, POS. |
| `script.py` | The hand-ordered kana lists and how a lone kana should sound. |
| `kanji/` | `characters.py` (per-character data + mnemonic), `components.py` (the Congress + its deck), `study.py` (the wing, learning a kanji, and everything the hooks ask of the tables). |
| `router.py` | Kanji Genesis: the wing, breakdown, learn, combo cards, ratify, decompose, the component deck. |
| `templates/kanji.html` · `static/client.js` · `static/client.css` | The room's page, and the popover's Genesis view that every page carries. |
| `prompts/ja/` | The 19 Japanese prompt overrides and `_rulebook.md`. |
| `tests/` | Concat-exactness, the reading rules, the respell, the kana lists, the rulebook, Genesis. |

**What Japanese does that no other language does**, all of it through hooks: the Sudachi tokenizer,
kanji→kana before synthesis, the kana curriculum, the `kanji_bearing` unlock gate, the kanji top-up
pass, the `ja-0.1` conventions, the kanji index every new word joins, the furigana policy, the
popover's "the kanji ▸", the kanji line on a card back, and the Atlas's kanji search and its hint.

## Local Contracts

- **The tables are this module's** (A4). `app/core/db.py` creates `models.CORE_TABLES` and nothing
  else; `ensure_tables()` creates these, additively, and records `module_schema:lang-ja`. Core's
  `SCHEMA_VERSION` does not cover them. The `_migrate_v5` / `_migrate_v7` column additions stayed
  in core because they are core's own upgrade history, and both now skip a database that never had
  the table.
- **The spine is reached through services, exactly as a room does it.** `kanji/` names its own
  three tables and no others: cards through `app/services/cards.py`, words and glosses through
  `app/services/lexicon.py`, beliefs through `app/core/estimator.py`, evidence through
  `app/core/evidence.py`. That is what let the package be lifted out of `app/services/` at all, and
  `tests/test_architecture_law.py` holds it.
- **Ids belong to core.** `script.curriculum()` returns characters and sounds with **no ids**;
  `services/script_service.py` numbers them for every language alike, because
  `knowledge_state.item_id` is core's key space. The kana order *is* the id order and a learner's
  symbol evidence is keyed on it — reordering the lists silently orphans their history.
- **Readings are hiragana, except katakana-containing and numeric surfaces** (rulebook rules 1/11).
  Never romanization.
- **`tts_preprocess` is part of the TTS cache key.** `eleven_turbo_v2_5` guesses kanji readings and
  hallucinates on uncommon compounds (鶏肉→筋肉, measured by STT round-trip) but renders kana
  reliably. Karaoke bypasses it on purpose: character timestamps must align to the original text.
  **⚑ This hook is on notice.** `eleven_v3` reads kanji correctly with no respelling at all
  (measured 2026-08-03, `docs/measured-audits.md`), and respelling to kana costs accuracy of its own
  — `一日中` → いちにちちゅう — and destroys the word identity a front-end needs for pitch accent. When
  the model moves (PLAN.md, QUEUED NEXT → Q1) this becomes the degraded fallback, not the default.
- **A lone kana is elongated** (`いー。`). A bare kana makes the voice guess the language, and
  `language_code` does not save it: re-measured 2026-08-03, bare `ア` came back as the **Chinese**
   啊 and bare `い` as no speech at all. **Still true on `eleven_v3`** (bare `い` → 「一」, bare `ぬ` →
  "Nı."), so this rule survives the model change. Every language needs its own carrier.
- **Sudachi tokenizers are not thread-safe**: one dictionary, a tokenizer per thread. Installed is
  not the same as ready, which is why `tokenizer_ready()` exists.
- **`client.js` adds to the popover; it never patches it.** It registers a renderer for the section
  id its own `popover_sections` hook offers, through `WS.registerSection`. Core draws whatever
  sections the server sends and knows none of them by name.

## Work Guidance

Adding behaviour: if core has an `if language == "ja"` in it, the fix is a **new hook in
`app/platform/language_modules.py`** plus a function here — never a special case left in core
(A3). Every hook needs a documented fallback for the language that has no module.
`tests/test_hygiene.py`'s `JA_DOMAIN` allowlist is **empty**, and adding an entry to it means a
hook was not designed.

Adding a rulebook rule means editing **both** `rulebook.py` and `prompts/ja/_rulebook.md` — the
post-processor and the prompt text are two halves of one contract.

## Verification

```bash
pytest modules/lang-ja tests/test_language_modules.py
```

Then the whole suite. Anything touching readings or synthesis is verified by **STT round-trip**
against a copy of the real database, not by reading the string.

## Child DOX Index

No children. `kanji/` and `tests/` are owned here directly.
