# modules/lang-ja — Japanese

## Purpose

The behaviour only Japanese has. A **language module**, not a room: no tile, no href, no unlock —
it declares which language it serves and implements the hooks in
`app/platform/language_modules.py`.

Delete this folder and Japanese still works as a plain language (Aaron, A3): the LLM annotates
instead of Sudachi, the voice reads kanji as best it can, the Garden generates a kana list from the
shared prompt like any other script, and Kanji Genesis never opens. Degraded, never broken.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | `kind: "language"`, `language: "ja"`. The whole declaration. |
| `hooks.py` | One thin function per hook. The only file core ever reaches. |
| `tokenizer.py` | SudachiPy morphological analysis — surface, reading, dictionary form, POS. Was `engine/localtok.py`'s ja half. |
| `script.py` | The hand-ordered kana lists and how a lone kana should sound. |
| `tests/` | Concat-exactness, reading rules, respell, the kana lists. |

**What Japanese does that no other language does**, all of it through hooks: the Sudachi
tokenizer, kanji→kana before synthesis, the kana curriculum, the `kanji_bearing` unlock gate, the
kanji top-up pass, the `ja-0.1` conventions (canonicalization, the reading rule, する-compounds,
katakana→hiragana folding), the kanji index every new word joins, the furigana policy, the
popover's "the kanji ▸", and the Atlas's kanji search.

**Still in core, and moving here in Step 8** (`PLAN.md`): `engine/rulebook.py` (the `ja-0.1`
conventions), `services/kanji/`, the Kanji Genesis room and its template, `prompts/ja/`, and the
`kanji` / `component` / `lexeme_kanji` tables. This module imports the first two today, which is
legal — a module may use `app/` — and is the reason Step 8 exists.

## Local Contracts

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

## Work Guidance

Adding behaviour: if core has an `if language == "ja"` in it, the fix is a **new hook in
`app/platform/language_modules.py`** plus a function here — never a special case left in core
(A3). Every hook needs a documented fallback for the language that has no module.

## Verification

```bash
pytest modules/lang-ja tests/test_language_modules.py
```

Then the whole suite. Anything touching readings or synthesis is verified by **STT round-trip**
against a copy of the real database, not by reading the string.

## Child DOX Index

No children. `tests/` is owned here directly.
