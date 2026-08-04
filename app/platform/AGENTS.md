# app/platform — the ground the app stands on

## Purpose

The outside world, and the facts that are true before any learner exists. Two things live here and
nothing else qualifies:

- **Paid external APIs** and the meter that guards them.
- **The language registry** — what languages we support and what is true about each one, plus the
  seam where a language plugs in what only *it* can do, and the door to the authored content its
  module ships.

**Imports `app/core/` only.** Ever. This layer sits below the engine, which is the whole reason it
exists: generating content means calling a model and knowing what a language is, and the engine
must not reach *up* into `app/services/` to do either. Both were filed under "capabilities the
rooms reuse", which they never were; Step 5c of the module plan moved them.

## Ownership

| File | Owns |
|---|---|
| `providers.py` | **The one door to every external API.** DeepSeek (text/JSON/SSE), Gemini (referee/vision/images), ElevenLabs (TTS/timestamps/STT/SFX/voices). Every call reports to the spend meter. Raises `ProviderError` and `SpendHalted`. **Every paid entry point carries `@pay_once`.** |
| `spend.py` | Self-metering, insert-only. `guard()` returns Allowed / Degraded / Halted; `summary()` feeds the Atlas and the health banner. |
| `language_registry.py` | `LANGS` plus the pure functions over it: `features`, `name_en` (what prompts want — they are written in English), `autonym` (UI chrome), `tl_share`, `has_tl_text`. No database, no session, no learner. **Facts only** — every language has an answer to every key here. |
| `language_content.py` | **The one door to authored language content** — `content_path` / `load_json` / `fingerprint` over `modules/lang-*/content/`, by name off the filesystem (no imports, so deletion stays safe). A missing file is `None`, surfaced honestly by callers; a malformed file raises for its author. This is Q2's read side: the Garden curriculum, the wing pool, the games' authored rounds. |
| `language_modules.py` | The `LanguageModule` protocol: what a language may *do* that no other can. `hook(language, name)` returns the active language's implementation or None, and the implementations live in `modules/lang-*/hooks.py`, injected by `main.py`. It sits here because the engine needs `tokenize` and `canonicalize_token` while the services and rooms need the rest, so the seam has to be below all of them. Three families: **capabilities** (tokenize, tts_preprocess, script_curriculum, unlock_gates, top_up), **envelope conventions** (canonicalize_token, reading_is_valid, conventions_version, multiword_spans, index_lexeme, normalize_for_compare), and **render policy** (furigana, popover_sections, search_item_ids). |

## Local Contracts

- **One door, or the guard is pointless.** Nothing outside `providers.py` opens an HTTP connection
  to a provider. That is what makes `@pay_once`, the spend meter and the degradation banner
  possible at all — a second door is a second place to forget all three.
- **Never pay twice for the same thing.** `providers.pay_once` wraps every paid call: identical
  calls that overlap share one real call, and one that arrives within `SETTLED_GRACE_S` (2s) of an
  identical result is answered from it. Both halves are needed — most paid handlers are `async def`
  running a blocking provider call, so uvicorn serialises them and a double-click's two requests
  land nose-to-tail rather than overlapping. Consequences worth knowing:
  - **A retry must change its prompt**, or it will be answered by the reply it is retrying.
    `envelope.generate_validated` numbers each correction attempt for exactly this reason.
  - It is not a cache — regenerating (another episode, more works, refresh the story) still costs,
    because a person takes longer than the grace window to read a result and ask again.
  - Errors are never held; a retry after a failure really retries.
  - New paid call ⇒ add `@pay_once` and list it in `tests/test_pay_once.py`, which fails otherwise.
- **Degradation is never silent.** Anything that stops working because of `spend.guard` must
  surface through `/api/notifications` and the health banner. It has shipped silently twice.
- **`ELEVENLABS_MODEL` is `eleven_turbo_v2_5` on purpose** — it honors `language_code`, while
  `multilingual_v2` guesses per clip and reads kanji as Mandarin on short text.
- **The registry knows nothing about a learner.** The moment a language answer needs the database —
  which language is active, what the student's native language is, what their teacher is called —
  it belongs in `services/languages.py` instead. That line is what lets the engine import this.
- **Facts go in `language_registry`, behaviour goes behind a hook.** If every language has an
  answer (its name, its sentence enders, its `tl_regex`, **the names of its evidence channels**),
  it is a fact and belongs in `LANGS` — no module required, which is why Korean needed none for
  the channel fix. If
  only one language can do it, it is a hook — and when a leak site fits no existing hook, **add the
  hook** rather than leaving the special case (Aaron, A3).
- **Every hook has a documented fallback, written where it is called.** The absence of a module
  must degrade the language, never break it: no tokenizer means the LLM annotates, no rulebook
  means `<lang>-0.0` and no validation, no furigana means no reading layer, no `card_back_extra`
  means the card back is the reading and the gloss, no `search_hint` means the Atlas invites
  "word / meaning".
  `tests/test_hygiene.py::test_no_language_is_special_cased_outside_its_own_domain` fails if a
  `== "ja"` reappears in core, and its allowlist is empty.

## Work Guidance

Adding a provider: one function in `providers.py`, `@pay_once` if it costs money, a price entry in
`core/config.py`, a line in `tests/test_pay_once.py`. Never a call from anywhere else.

Anything touching spend must be exercised against a **copy** of the real database — a scratch DB
has $0 spend and therefore cannot reproduce cap degradation.

## Verification

`tests/test_pay_once.py` (the decorator, the coalescing, and the gate that every paid call carries
it) · `tests/test_architecture_law.py::test_layers_only_depend_downward` (this layer imports `core`
and nothing else).

## Child DOX Index

No children. `app/platform/` is flat and owns all five modules directly.
