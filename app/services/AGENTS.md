# app/services — shared capabilities

## Purpose

Everything the rooms reuse. Imports `app/core/`, `app/platform/` and `app/engine/`, **never**
`app/web/`. When two rooms need the same behavior it lands here; when they need the same
*constant*, it lands in `core/config.py`.

**Not here:** the provider gateway and the spend meter moved to `app/platform/` — they are the
outside world, not a capability the rooms share, and the engine has to be able to reach them.

## Ownership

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
  `decorate_envelope` stamps per-token render policy: **status is the same question in every
  language and is answered here**, while the reading layer is the language's — it calls the
  `furigana` hook, and a language without one gets `furigana_show: False` on every token and no
  ruby at all, which is exactly right for Spanish. `popover` likewise asks `popover_sections` for
  the extra actions only that language has.
- `content_pool.py` — **all generated content.** `store` / `get` / `text_of` / `flag` / `query` /
  `all_of_kind` (the Reader's whole shelf, which is grouped into stories and so cannot be
  truncated) / `recent` / `by_text` (the `ui_text` annotation cache) / `chapters_for_story` /
  `consume` / `buffer_count`.
- `authoring.py` — **the seam between a room and the content machinery.** `learner_context` /
  `drill_context` gather everything a generator is allowed to know (in one session, before any
  provider call), then `reader_chapter` / `drill_items` / `drill_set` / `eavesdrop` /
  `listening_episode` / `pimsleur_episode` run the generator and shelve what comes back. Also
  `annotate_and_store` (the no-raw-text path for text a room made) and `annotated_ui_text` (the
  `ui_text` cache — each unique string annotates once for the life of the database), plus the
  drill buffers, which are single-flight per kind+language so a page load and a set-fetch never
  stack generations. **A room calls these; a room never imports a generator** — that is what
  lets a room move into a module folder without dragging the engine with it. `want_facts` is
  opt-in because the student-facts document is personal: an original story may be flavoured by it,
  a retelling follows the work, and the strangers in an eavesdrop must never see it.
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
- `transcript.py` — **the conversations.** `recent` / `around` / `before` / `last_teacher` /
  `last_teacher_before` / `student_turns` / `get` / `add` / `clear`. **Reads come back oldest-first**; the query has to run
  newest-first to take the last N, and five rooms each reversed it by hand.
- `profiles.py` — **who the learner is.** `active` / `started` / `all_runs` / `by_id` / `create` /
  `user` / `native_language`, plus the `Language` settings rows. `active` filters
  `archived == False` and that is the whole point — an archived run's rows stay in the database
  forever so a restore can be lossless.
- `conversation.py` — **a chat turn, start to finish.** `turn_context` gathers what the teacher
  needs to speak, `converse_stream` streams pass 1, `annotate_teacher_turn` and
  `annotate_student_reply` run pass 2 and write down what it meant — the envelope onto the message,
  exposure and produce evidence, the coherence credit that upgrades the previous turn's *unclicked*
  words, the register ladder, and the unlock check. `close_session` keeps the last-session snapshot.
  Chat is the sun of the app and all of this used to live inside the engine.
- `unlocks.py` — evaluates each room's own precondition. It does **not** own the thresholds and
  must not import the web layer to find them: `main.py` calls `set_rules_provider(...)` with the
  registry's collector. It counts `familiar_plus` and `queued`; **any other numeric key is a
  precondition only the language can measure** (ja's `kanji_bearing`) and is answered by the
  `unlock_gates` hook — measured lazily, and reading zero when no module can answer, so the room
  stays shut rather than opening on an unmet requirement. `dev_unlock_all()` is the testing bypass
  (env default, `/dev` toggle persisted in `app_state`) that replaced lowering the real numbers.
  Suggestions never gate.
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
- `languages.py` — the language question **for this learner**: `active_language`,
  `started_languages`, `set_active`, `native_name(s, user)` for the student's own language,
  `teacher_name(s, lang)`, and `resolve` / `req_lang`, which fill in an unstated language from the
  active profile (see the no-`"ja"`-defaults law below). **The one place allowed to name a fallback
  language.** Every answer here needs the database — the static facts about a language (the
  registry, `features`, `name_en`, `autonym`, `tl_share`) live in
  `platform/language_registry.py`, below the engine, where generation can reach them.
- `script_service.py` — garden curricula. A language module may hand one over ready-made (ja does);
  otherwise one is generated once into `script_config:{lang}`. **⚑ The generated path is on notice
  and its `sound` field is measurably wrong for Korean** (`그.` → 「はい、こう。」, 2026-08-03): a lone
  symbol is mis-synthesized on every model, the carrier that fixes it is LLM-authored per language
  and nobody verified it. The Beginner Wing is moving to hand-authored, STT-verified content per
  language module (PLAN.md, QUEUED NEXT → Q2). **Ids are stamped here for both
  paths** — they are `knowledge_state.item_id` values, so the key space is core's and a module
  never gets to choose. A hand-built curriculum is not cached: it costs nothing to rebuild and a
  cache would outlive the module that supplied it.
- `wing_pool.py` · `placement_items.py` — generate-once pools per language.
- `localization.py` — `t()`, and `voice_check` (the banned-word gate on English copy).

**Lifecycle**
- `profile_archive.py` — restart/restore. Exports every learner row (found by *inspection* — any
  model with user + language columns) to `data/archives/`, wipes, reimports.
  `purge_generated_caches` is **restart-only**; restores keep caches.
- `scheduler.py` — pre-generation. `top_up` fills each buffer within `spend.guard`,
  cheapest-per-minute-of-use first. Every `BUFFERS` entry names **the rooms that consume it**, and
  a buffer no installed room consumes is skipped: a module is a folder anyone may delete, and
  pre-generating for a room that is gone spends real money every ten minutes on content nothing
  can show. It deliberately does *not* wait for the room to be unlocked — buffers fill ahead of
  the threshold so a room is stocked the moment it opens.
- `kanji/` — the JA kanji module, three concepts in three files (see below).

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
- **Money is `app/platform/`'s contract, not this layer's.** `@pay_once`, the spend guard and the
  never-silent degradation rule live in [`../platform/AGENTS.md`](../platform/AGENTS.md). A service
  that adds a paid call reads that rail first.
- **Never hold a database session across an LLM call.** `wing_pool.ensure_pool` is the reference:
  read session → close → call the model bare → new write session. This is a measured SQLite WAL
  deadlock, not a style preference.
- **Degradation is never silent.** Anything that stops working because of `spend.guard` must
  surface through `/api/notifications` and the health banner.
- **Media and pools are per-language.** Image dirs, scene keys, audio paths, and every generated
  `app_state` key carry the language. A language-less path is invariant 3 broken.
- **`respell_for_tts` asks the language module**, through the `tts_preprocess` hook, and passes the
  text through unchanged when there is none. Japanese swaps kanji for kana: ElevenLabs has no
  Japanese reading dictionary and hallucinates kanji readings (鶏肉 → いごみち, proven by STT
  round-trip). Korean "readings" are romanization and must never be spoken, which is why this is a
  hook and not a shared behaviour. Sudachi sometimes picks a formal-but-valid reading
  (鶏肉 → けいにく) — correct, just not colloquial. **It is part of the cache key**, so gaining or
  losing a module changes what gets cached, not what is heard against a stale file.
- **Nothing here generates content on a request thread.** Slow chains go through `jobs.start`
  (rail invariant 8). Do not hand-roll a thread and a poll key — that is how five copies with
  four incompatible key schemes happened, two of them missing the language.

### Kanji (ja only, guarded at every call site)

Every entry point takes `lang` explicitly (no ja default — see Local Contracts), so the language
travels with the call rather than being assumed by the file that happens to be Japanese-only.

`kanji/` is a package of three concepts, shaped like the module it becomes in Step 8. There is
**no re-export in its `__init__.py`** — a caller imports the concept it needs, so the import line
says which part it depends on.

| File | Owns |
|---|---|
| `characters.py` | `ensure_kanji_data` (batched generate-once per char: readings, meanings, components with *original* name candidates, and a story built only from ratified names), `breakdown`, `refresh_story`, `missing_breakdowns` / `ensure_missing_kanji_data` (spend-guarded batches the scheduler calls). |
| `components.py` | The Congress: `decompose_component` (one cached call per component — recursive, so components dig into components), `set_component_name` (ratify → dependent stories go stale), `ensure_component_notes`, `ensure_component_card`. |
| `study.py` | What the learner does — `wing`, `learn_kanji`, `combo_card`, `words_with_kanji` — plus everything the ja module's hooks ask of the kanji tables: `index_kanji` (a new word joins the map at creation), `read_probability` (what the furigana policy asks before hiding a reading), `kanji_bearing_count` (Genesis's unlock gate), `lexeme_ids_with` (the Atlas's kanji search) and `kanji_gloss_line` (the back of a kanji-intent flashcard). They live here, not in a core service, because they travel with the module: without it a kanji card back has no kanji line, no word joins a kanji map, and searching by kanji is not a thing the language does. |
| `_llm.py` | One temperature and one token ceiling for the whole module. Splitting the file made it visible — it had been a private helper two concepts happened to share. |

Dependencies run one way inside the package: `study → characters → components → _llm`.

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

No children. `app/services/` owns its 25 modules and the `kanji/` package directly — that
package is four small files of one module and does not need a rail of its own; it gets one when it
becomes a real module folder in Step 8.
