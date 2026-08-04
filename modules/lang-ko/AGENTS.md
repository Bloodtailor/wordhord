# modules/lang-ko — Korean

## Purpose

Korean's language module — the first module that is **content alone**: no `hooks.py`, no room, no
tables. It ships the authored data core reads through `app/platform/language_content.py`, starting
with the Script Garden's Hangul curriculum. It exists because Q2 (Aaron) made the Beginner Wing
authored: content is written out of band, checked, and dropped in — never generated on demand.

## Ownership

| Path | What it is |
|---|---|
| `manifest.py` | The declaration: `kind: "language"`, `language: "ko"`. No room. |
| `content/script.json` | The Garden's Hangul curriculum: basic vowels → consonant letter names → first syllables. |

## Local Contracts

- **Symbol ids are positional.** Core stamps `knowledge_state.item_id` from group/position
  (group *n* starts at 1000 + *n*·100). Extend the curriculum by APPENDING to a group or adding a
  group; reordering re-points the learner's existing symbol evidence at different characters.
- **Every `sound` is what the TTS speaks, and it must anchor the language.** The generated
  curriculum this file replaced taught 그 with a sound that synthesized as Japanese
  (「はい、こう。」 — measured 2026-08-03). The authored forms: vowels and syllables use the
  elongated doubled form with native punctuation (아아. 가아.) — the same trick that fixed lone
  kana; consonants use their standard Korean letter names (기역. 니은.), which are real words a
  voice cannot mis-language, and are how Korean children learn the letters.
- **No romanization ever** — the Garden's standing rule, unchanged here.
- **Adding wing content**: `content/wing/pool.json`, `wing/simon.json`, `wing/weather.json`,
  `wing/ui.json`, `wing/rounds/{oddout,rush,fork}.json` make the wing's games playable in Korean.
  The schemas and quality rules are in `modules/beginner-wing/AUTHORING.md` — that brief is the
  generator now. Until they exist, the games show an honest empty state.

## Verification

`pytest` (the module carries no tests of its own yet — the content contract is covered by
`tests/test_language_modules.py`). After editing `script.json`, play a Garden lesson under Korean
and listen: the symbol you see must be the sound you hear.

## Child DOX Index

No children.
