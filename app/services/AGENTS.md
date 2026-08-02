# app/services — shared capabilities

## Purpose

Everything the rooms reuse. Imports `app/core/` and `app/engine/`, **never** `app/web/`. When two
rooms need the same behavior it lands here; when they need the same *constant*, it lands in
`core/config.py`.

## Ownership

**Money and providers**
- `providers.py` — DeepSeek (text/JSON/SSE), Gemini (referee/vision/images), ElevenLabs
  (TTS/timestamps/STT/SFX/voices). Every call reports to the spend meter. Raises `ProviderError`
  and `SpendHalted`. **Every paid entry point carries `@pay_once`** — see below.
- `spend.py` — self-metering. `guard()` returns Allowed / Degraded / Halted; `summary()` feeds the
  Atlas and the health banner.

**Audio and media**
- `tts_cache.py` — content-hash audio cache, native-voice resolution, `respell_for_tts`,
  `speak` / `speak_pcm` / `cached_only`.
- `media.py` — generated images under **per-language** dirs, the SFX palette, `register_scene`
  (lives here so no room imports another), `purge_language_media`.
- `lesson_audio.py` — Pimsleur episode stitching (speech + scripted silence → one WAV).
- `karaoke_audio.py` — reader listen-along prep. **Intentionally bypasses `respell_for_tts`** so
  timestamps align to the original text.

**Word selection and knowledge surfacing**
- `frontier.py` — THE word selector. `learn_list()` ranks deliberate claims (Black Book 3 >
  active flashcard 2 > unconsumed queue 1) ahead of words merely encountered; every generating mode
  leads with it.
- `words.py` — the Word Services back end: `popover`, `reveal`, `learn_this`, `mine_card`,
  `phrase_card`, `custom_card`, `revise_card`, `tl_definition`, and the Black Book —
  `black_book_entries` / `black_book_ids` / `black_book_count` / `black_book_entry` /
  `add_black_book`. The Atlas wants the *unstruck* ids (those words are capped at familiar); the
  leech query wants every word ever entered, so a conquest is never re-suggested.
- `content_pool.py` — **all generated content.** `store` / `get` / `text_of` / `flag` / `query` /
  `all_of_kind` (the Reader's whole shelf, which is grouped into stories and so cannot be
  truncated) / `recent` / `by_text` (the `ui_text` annotation cache) / `chapters_for_story` /
  `consume` / `buffer_count`.
- `fsrs_adapter.py` · `celebrations.py` (one queue — rooms enqueue, Home fires, `/dev` clears).
- `cards.py` — **the deck, and the queue of intents that feeds it.** `due_count` / `due` /
  `component_due_count` / `component_due` / `get` / `carded_item_ids` / `exists` / `create` /
  `delete` / `all_for` / `make_all_due`, plus `pending` / `queued_item_ids` / `all_queued` over
  `Queue`. Seven rooms hand-wrote these queries; Home and the Daily Set had byte-identical due
  counts that had drifted from what Flashcards actually serves. `due_count` counts exactly what
  `due()` will hand over, and `component_due_count` exactly what `component_due` serves — the
  component deck is the Kanji wing's, served by `/api/kanji/component_cards`. **`create` is the
  only way to make a card**, because it is the one place a fresh FSRS state and a first due date
  are decided: Chat's ✎ pattern card was built by hand without them and could never come up for
  review.
- `lexicon.py` — **the words.** `get` / `by_ids` / `all_for` / `senses` / `primary_sense` /
  `commonest_sense` / `gloss`. Two orderings had grown up under one name: `primary_sense` is the
  earliest recorded meaning (what a gloss surface shows — it does not move under the learner) and
  `commonest_sense` is the most attested (what a definition should describe).
- `transcript.py` — **the conversations.** `recent` / `around` / `last_teacher` /
  `student_turns` / `get` / `add` / `clear`. **Reads come back oldest-first**; the query has to run
  newest-first to take the last N, and five rooms each reversed it by hand.
- `profiles.py` — **who the learner is.** `active` / `started` / `all_runs` / `by_id` / `create` /
  `user` / `native_language`, plus the `Language` settings rows. `active` filters
  `archived == False` and that is the whole point — an archived run's rows stay in the database
  forever so a restore can be lossless.
- `unlocks.py` — evaluates each room's own precondition. It does **not** own the thresholds and
  must not import the web layer to find them: `main.py` calls `set_rules_provider(...)` with the
  registry's collector. `dev_unlock_all()` is the testing bypass (env default,
  `/dev` toggle persisted in `app_state`) that replaced lowering the real numbers. Suggestions
  never gate.
- `jobs.py` — **the** background job: `key(kind, user, lang, extra)` builds the one key scheme,
  `start(key, work)` runs `work` in a thread behind single-flight and writes its outcome, and
  `status(key)` is the poll surface. `work` returns a dict merged into the done state, or `None`
  for a clean failure; an exception becomes `{"status": "failed", "detail": …}` rather than being
  swallowed. Liveness is tracked in-process on purpose — a `working` row left behind by a killed
  process must not wedge its key forever.

**The living documents**
- `memories.py` — two LLM-maintained documents in `app_state`, both editable in the Atlas.
  Also owns `interest_topics()`, the answer to "what is this student interested in" for the
  eavesdropper and listening episodes — read from `kind="interest"` memories, so a topic can
  never leak a personal fact. Documents:
  `student_facts` (who the learner is) and `learning_profile` (struggles, focus, habits, per-skill
  CEFR grades). Periodic single-flight passes; `dossier()` renders them for prompts; `log_ask`
  persists ask-teacher Q&A as profile evidence.
- `hoard_portrait.py` — the generated portrait of what the hoard supports, repainted on growth or
  age.

**Language plumbing**
- `languages.py` — the registry (ja/ko/de/es), `active_language`, per-script `tl_share`, feature
  flags including `tts_respell`. **The one place allowed to name a fallback language.** Also owns
  every language-name answer: `name_en` (what prompts want — they are written in English),
  `autonym` (UI chrome), `native_name(s, user)` for the student's own language, and
  `teacher_name(s, lang)`. `resolve(lang, user, s)` and `req_lang(body, s)` fill in an unstated
  language from the active profile — see the no-`"ja"`-defaults law below.
- `script_service.py` — garden curricula. Japanese is hand-built with stable ids; other languages
  generate a grouped inventory once into `script_config:{lang}`.
- `wing_pool.py` · `placement_items.py` — generate-once pools per language.
- `localization.py` — `t()`, and `voice_check` (the banned-word gate on English copy).

**Lifecycle**
- `profile_archive.py` — restart/restore. Exports every learner row (found by *inspection* — any
  model with user + language columns) to `data/archives/`, wipes, reimports.
  `purge_generated_caches` is **restart-only**; restores keep caches.
- `scheduler.py` — pre-generation. `top_up` fills each unlocked activity's buffer within
  `spend.guard`, cheapest-per-minute-of-use first.
- `kanji_service.py` — the JA kanji module (see below).

## Local Contracts

- **A service is the only way a room reaches the spine.** `cards`, `content_pool`, `lexicon`,
  `transcript`, `profiles` (and `estimator`/`evidence` in core) hold every query the rooms used to
  write by hand — 61 room→table pairs across 22 rooms, cleared in Step 5b of the module plan.
  `tests/test_architecture_law.py` fails on any room that names a spine table again, and it reads
  attribute access (`models.Lexeme`) as well as imports. **Name the operation the room performs,
  not the table** — `pending`, `last_teacher`, `all_of_kind`, `black_book_ids`. Every drift bug
  found during that migration was two rooms sharing a query name that had come to mean two
  different things, and a named operation is what makes that visible.
- **No hardcoded language defaults.** A `lang: str = "ja"` signature or a `.get("lang", "ja")`
  body read says "Japanese" while meaning "whatever the caller forgot to tell me" — and it was
  true 138 times, only because the JS always sends `lang`. The pages that don't (`/games`,
  `/daily-set`, `/dev`) and the idle scheduler served Japanese to every learner regardless of
  their choice. The honest forms: a **required argument** (services and the engine never guess),
  `languages.resolve(...)` / `languages.req_lang(body)` where a caller may legitimately omit it,
  and `Depends(render.lang_param)` on a route. `tests/test_hygiene.py` enforces this over `app/`
  and `tests/`; only `services/languages.py` is exempt.
- **Never pay twice for the same thing.** `providers.pay_once` wraps every paid call: identical
  calls that overlap share one real call, and one that arrives within `SETTLED_GRACE_S` (2s) of
  an identical result is answered from it. Both halves are needed — most paid handlers are
  `async def` running a blocking provider call, so uvicorn serialises them and a double-click's
  two requests land nose-to-tail rather than overlapping. Consequences worth knowing:
  - **A retry must change its prompt**, or it will be answered by the reply it is retrying.
    `envelope.generate_validated` numbers each correction attempt for exactly this reason.
  - It is not a cache — regenerating (another episode, more works, refresh the story) still
    costs, because a person takes longer than the grace window to read a result and ask again.
  - Errors are never held; a retry after a failure really retries.
  - New paid call ⇒ add `@pay_once` and list it in `tests/test_pay_once.py`, which fails
    otherwise.
- **Never hold a database session across an LLM call.** `wing_pool.ensure_pool` is the reference:
  read session → close → call the model bare → new write session. This is a measured SQLite WAL
  deadlock, not a style preference.
- **Degradation is never silent.** Anything that stops working because of `spend.guard` must
  surface through `/api/notifications` and the health banner.
- **Media and pools are per-language.** Image dirs, scene keys, audio paths, and every generated
  `app_state` key carry the language. A language-less path is invariant 3 broken.
- **`respell_for_tts` is gated per language** via `languages.features(lang)["tts_respell"]` — ja
  only. ElevenLabs has no Japanese reading dictionary and hallucinates kanji readings (鶏肉 → いごみち,
  proven by STT round-trip); Korean "readings" are romanization and must never be spoken. Sudachi
  sometimes picks a formal-but-valid reading (鶏肉 → けいにく) — correct, just not colloquial.
- **`ELEVENLABS_MODEL` is `eleven_turbo_v2_5` on purpose** — it honors `language_code`, while
  `multilingual_v2` guesses per clip and reads kanji as Mandarin on short text.
- **Nothing here generates content on a request thread.** Slow chains go through `jobs.start`
  (rail invariant 8). Do not hand-roll a thread and a poll key — that is how five copies with
  four incompatible key schemes happened, two of them missing the language.

### Kanji (ja only, guarded at every call site)

Every entry point takes `lang` explicitly (no ja default — see Local Contracts), so the language
travels with the call rather than being assumed by the file that happens to be Japanese-only.

`kanji_service.py` owns `ensure_kanji_data` (batched generate-once per char: readings, meanings,
components with *original* name candidates, and a story built only from ratified names),
`decompose_component` (one cached call per component — recursive, so components dig into
components), `breakdown`, `learn_kanji`, `combo_card`, `refresh_story`, `set_component_name`
(ratify → dependent stories go stale), `ensure_component_card`,
`missing_breakdowns` / `ensure_missing_kanji_data` (spend-guarded batches the scheduler calls).

It also answers the kanji questions core rooms have — `lexeme_ids_with` (the Atlas's kanji search
over `lexeme_kanji`) and `kanji_gloss_line` (the back of a kanji-intent flashcard). They live here,
not in a core service, because they travel to the ja module in Step 8: without that module a
kanji card back simply has no kanji line and searching by kanji is not a thing the language does.

Splits are LLM judgment; the *mechanism* is what's guaranteed. `kanji.split_version = 0` marks
legacy flat rows, which regenerate once on next touch. **Kanji statuses track kanji-level study
only** — meeting a word does not mark its kanji encountered. Changing that is an evidence-model
design change, not a bug fix.

## Work Guidance

- Verifying audio content without ears: TTS it, then run it back through
  `providers.elevenlabs_stt`. That round-trip found lone-kana clips rendering as noise and proved
  the kanji-respelling bug.
- New service, new question: does a room need this, or does one room need it? One room means it
  belongs in that room.

## Verification

`tests/test_tts_respell.py` · `tests/test_lesson_audio.py` · `tests/test_learnlist_facts.py` ·
`tests/test_mine_phrase.py` · `tests/test_kanji_genesis.py`. Anything touching spend, TTS, images,
or LLM calls must also be exercised against a **copy** of the real database — a scratch DB has $0
spend and cannot reproduce cap degradation.

## Child DOX Index

No children. `app/services/` is flat and owns all 27 modules directly.
