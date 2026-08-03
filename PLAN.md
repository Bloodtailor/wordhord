# PLAN — Plug-and-Play Modules

**The vision (Aaron, 2026-08-01):** every activity/room becomes its own drop-in module, and every
language's specific features become their own drop-in module, all sitting on a core that is worth
perfecting on its own. Delete a module's folder and the rest of the app works fine. Core = Home
(the hoard), Chat, Flashcards, Black Book, Atlas, and Word Services (the popover), plus the
platform plumbing (onboarding, placement, settings, spine, engine). A language module like
Japanese ships its own rooms (Kanji Genesis) AND core-visible features (kanji rows in the popover,
furigana, kanji cards). Once the core is stable, each module is a small project we can perfect
independently, ship when ready, and delete when broken.

This file is the working plan. It is **forward-tense** — it names files and schema versions that
do not exist yet — and is therefore exempt from `tests/test_dox.py`'s current-state checks.
Everything else about DOX applies to the work itself.

---

## How to drive this plan (instructions to the executing session)

You are one session in a relay. The loop:

1. **Read the DOX chain first** (`CLAUDE.md` → root `AGENTS.md` → `wordhord/AGENTS.md` → the
   children for whatever you'll touch). Then read this plan top to bottom — including the
   Decision Log, where earlier sessions recorded what they learned.
2. **Pick the first step that isn't `[x]`.** If a step is marked `[~]` (in progress), continue it;
   its log entry says where it stopped.
3. **Re-verify the step's claims against the current code before acting.** The baseline below was
   measured 2026-08-01 and rots like any other document. If reality disagrees with the plan, the
   code wins — amend the plan (see Amendment rules) and say so.
4. **Do the work.** Suite green (`pytest tests/`), pyflakes clean, and *play* the affected rooms in
   the browser preview — route-200s have repeatedly lied in this codebase. Re-run
   `tests/e2e_synthetic.py` for any step touching the engine, prompt loading, or the app loader.
   Anything touching spend/TTS/LLM gets verified against a **copy** of the real DB, never the live
   one.
5. **DOX pass.** Update the owning `AGENTS.md` files for anything you changed; refresh Child DOX
   Indexes; the module template in Step 6 includes each module's own `AGENTS.md`.
6. **Update this plan.** Tick the box, write a dated log entry (what shipped, what surprised you,
   what the next session should know). Amend future steps if you learned something that changes
   them.
7. **Commit at every green checkpoint.** Aaron has said plainly that finished work should already
   be committed. One step may be several commits; never leave a step's work uncommitted at
   session end.

### Amendment rules

You **may** — and should — reorder, split, merge, refine, or add steps as reality surfaces new
information. Record every amendment in the Decision Log with a one-line why. You may **not**:
quietly weaken a step's Definition of Done, drop part of the end-state vision, or resolve an item
in "Assumptions awaiting Aaron" by picking silently — those are his calls; ask or leave flagged.
If a step turns out too big for one session, split it into `Na`/`Nb` in place and finish `Na`.

### Ground rules that hold at every commit

- The app boots and the full suite is green. No commit strands the app half-migrated.
- Rooms never import rooms (existing law). New law arrives in Step 5: rooms never import spine
  ORM models directly.
- The DOX gate (`tests/test_dox.py`) stays green — when you move/delete files, fix the docs in
  the same commit.
- Windows + PowerShell 5.1: never round-trip file text through `Get-Content`/`Set-Content`
  (silent UTF-8 double-encoding — it has already corrupted docs once). Use the Edit tool or .NET
  IO.

---

## Target architecture (the end state)

```
wordhord/
  app/                          THE PLATFORM + CORE (permanent, not deletable)
    core/  engine/  services/   spine, content machinery, shared capabilities
    web/                        shell: render, base template, core static (WS/UI js)
      routes/                   core rooms only: home, chat, basics_chat,
                                flashcards, black_book, atlas, word_services,
                                onboarding, placement, settings, dev, media
  modules/                      DROP-IN. Delete a folder → app still works.
    reader/                     room modules: one activity each
    drills/  listening/  eavesdropper/  pimsleur/  dojo/
    journal/  islands/  roleplay/  bidirectional/  goldlist/
    daily-set/  pitch/  beginner-wing/        (garden + the 11 games)
    lang-ja/                    language modules: rooms + core-visible hooks
                                (kanji tables/service/room, furigana policy,
                                 TTS respell, SudachiPy tokenizer, ja prompts)
  prompts/shared/               the generic layer stays core
```

**Module anatomy** (settled in Step 6, sketched here):

```
modules/<id>/
  manifest.py      MANIFEST = {id, title, emoji, href, kind: "room"|"language",
                   wing: "beginner"|"main"|"both", unlock: {...}, provides: [...]}
                   ← the only required file. The module owns its unlock
                     precondition; core reads it and does the unlocking (A2).
  router.py        FastAPI router (room modules)
  templates/       module-owned Jinja (ChoiceLoader adds this dir)
  static/          module-owned JS/CSS (mounted at /modules/<id>/static,
                   INCLUDED in the cache-buster mtime scan — WebView2 trap)
  prompts/         optional prompt overrides/additions (loader search path)
  models.py        optional, additive-only tables, own version key in app_state
  hooks.py         language modules: the LanguageModule protocol impl
  tests/           module-local tests (pytest collects modules/*/tests)
  AGENTS.md        the module's own DOX rail
```

**LanguageModule hook protocol** (settled in Step 7, consumers already located):
`tokenizer()` (localtok plug) · `decorate_envelope()` (furigana policy) · `tts_preprocess()`
(respell) · `popover_sections()` (the kanji rows) · `envelope_conventions()` (rulebook) ·
`script_curriculum()` · `extra_unlock_gates()`. Core calls each hook if the active language's
module provides it; every hook has a no-op default.

---

## Current baseline (measured 2026-08-01 — re-verify before relying on it)

The good news: median function length 11 lines, only 10 of 577 functions over 60 lines, only 4
dead top-level functions, and `app/main.py` **already** loads rooms dynamically with a
`ModuleNotFoundError` guard — deleting a room file already doesn't crash the app. Rooms already
never import each other (enforced). The distance to the vision is concentrated in five things:

1. **138 hardcoded `lang = "ja"` defaults across 35 files** — signatures like
   `def words(..., lang: str = "ja")` and `b.get("lang", "ja")`. Almost none are ja *logic*;
   they're lazy defaults that work only because the client always passes `lang`.
2. **A room is declared in four places**: the name list in `app/main.py`, `FEATURE_LABELS` in
   `app/web/render.py`, `UNLOCK_THRESHOLDS` in `app/core/config.py`, and Home's unlock tree.
   Worse, the thresholds there are *lowered testing values* with the real ones in `# was N`
   comments — a trap for Step 4.
3. **Rooms reach past services into the ORM**: 9 rooms import `Content`, 8 `Lexeme`, 7 `Card`,
   4 `KnowledgeState`.
4. **Six sites of genuine ja logic outside the ja domain**: `services/unlocks.py`
   (kanji_bearing), `services/words.py` `decorate_envelope` (furigana policy inline),
   `engine/envelope.py` (three `== "ja"` branches), `routes/atlas.py` (HAS_KANJI import),
   `services/scheduler.py` (ja-only kanji top-up), `services/tts_cache.py` (respell gate).
5. **Assorted duplication/bloat**: `NATIVE_NAMES` dicts in 3 rooms + 2 `_native_name()`
   implementations (canonical answer exists in `services/languages.py`); the thread+poll job
   pattern hand-rolled 5 times with 4 incompatible key schemes (`episode_job:{user}` is missing
   the language — a real bug); dead `Session`/`Interest` tables; `Memory` table down to one
   writer; dead `estimator.cefr_estimate`, `kanji_service.backfill_links`,
   `memories.list_memories`, `script_service.total_first_group`; empty `app/activities/`
   packages; `spike.py` build-scaffolding still mounted; 124 hand-rolled `fetch()` calls while
   `WS.api` exists.

---

## The steps

### Phase A — pay down the debt that blocks everything (Steps 1–3)

- [x] **Step 1 — Language honesty pass** *(size M)* — done 2026-08-01, see Session log
  Kill every hardcoded `"ja"` language default; one canonical language-name helper.
  - Replace `lang: str = "ja"` query defaults with `lang: str = ""` resolved through
    `languages.active_language(s, user)`; replace `.get("lang", "ja")` likewise (a small
    `req_lang(s, body)` helper in `services/languages.py` is fine). `render.page()` already does
    this correctly — match it.
  - Collapse the three room-local `NATIVE_NAMES` dicts (`chat.py:199`, `basics_chat.py:25`,
    `pimsleur.py:23`) and both `_native_name()` copies (`chat.py:203`, `words.py:210`) into
    `services/languages.py`. **Careful:** the copies have diverged — chat says `"Japanese"`,
    basics says `"日本語"` (autonym). Check each call site's intent; the registry likely needs
    both `name_en` and `autonym`. Don't blind-merge.
  - Add the gate: a hygiene test forbidding `= "ja"` defaults and `.get("lang", "ja")` /
    `.get("language", "ja")` anywhere in `app/` except the language registry itself.
    `dev.py` may keep explicit conveniences only if they resolve through the helper.
  - **Done when:** gate green over the whole tree; full suite green; chat, flashcards, atlas,
    reader played in preview under a non-ja active language without passing explicit `lang`.

- [x] **Step 2 — One background-job service** *(size S)* — done 2026-08-01, see Session log
  - New `services/jobs.py`: `start(key, fn)` (thread + single-flight + error capture into the
    poll state) and `status(key)`; standard key scheme `job:{kind}:{user}:{lang}[:{extra}]`.
  - Migrate the five hand-rolled variants: `routes/listening.py:71`, `routes/pimsleur.py:52`
    (**fix: key lacks language**), `routes/pimsleur.py:154`, `routes/reader.py:246` and `:292`.
    Leave fire-and-forget threads (retro annotate, media warmers) alone unless trivial.
  - **Done when:** all five poll flows work in preview (generate a listening episode, a reader
    retell + continue, a pimsleur episode + audio build on a real-DB copy); suite green; a small
    test covers single-flight and error surfacing.

- [x] **Step 3 — Bloat removal** *(size M)* — done 2026-08-02, see Session log
  - Schema **v8**: drop the never-written `Session` and `Interest` tables (migration per the
    documented pattern; auto-backup first; run against a copy of the real DB before the real
    one). Finish the `Memory` migration: `routes/games.py:185` (weather fact) writes to the
    student-facts document instead; then `Memory` is read-only legacy — decide keep-or-drop and
    log it.
  - Delete dead functions: `estimator.cefr_estimate` (superseded by LLM skill grades),
    `kanji_service.backfill_links` (one-shot, already ran), `memories.list_memories`,
    `script_service.total_first_group`. Grep first — the baseline is a day old already.
  - Delete the empty `app/activities/` tree and its references in
    `tests/test_architecture_law.py`.
  - Trim `spike.py` to what's actually used (`/api/health`; check `tests/e2e_synthetic.py`
    and `app/main.py --spike` before deleting the rest; the spike *page* should not ship).
  - Optional if time allows: migrate template `fetch()` calls to `WS.api` opportunistically —
    do NOT do all 124 in one pass; take the rooms this step already touches.
  - **Done when:** v8 migrates a real-DB copy cleanly; suite green; e2e green (it boots the
    schema); DOX pass updates `app/core/AGENTS.md` (schema history) and the rail.

- [x] **Step 2a — Never pay twice, app-wide** *(size S — inserted by Aaron, see Decision Log)*
  `providers.pay_once` on every paid entry point; duplicate identical calls cost one generation
  whether they overlap or arrive back-to-back. `tests/test_pay_once.py` fails if a new paid call
  is added without it.
  - **Still open (deliberately):** most paid handlers are `async def` running a blocking provider
    call, which pins uvicorn's event loop — rail invariant 8, violated widely. It makes the app
    freeze during any generation, and it is *why* duplicates arrive back-to-back instead of
    overlapping. `pay_once` covers the money either way; the freeze is untouched. Fixing it means
    moving the paid work off the loop (`asyncio.to_thread` in each handler, or `jobs.start`).
    Worth its own step.

### Phase B — one room declaration, one access law (Steps 4–5)

- [x] **Step 4 — Room manifests + registry** *(size M)* — done 2026-08-02, see Session log
  - Each route module gains a `MANIFEST` dict: `id`, `title`, `emoji`, `href`, `kind`
    (`"room"`/`"language"`), **`wing`** (`"beginner"` | `"main"` | `"both"` — per A2), **`unlock`**
    (the module's own precondition: `{"familiar_plus": N}`, `{"queued": N}`, `{}` for always-on,
    plus any module-specific gate it declares), and home placement.
  - New `app/web/registry.py` discovers manifests (scan `app/web/routes/*`, later also
    `modules/*/manifest.py`) and becomes the single source. `app/main.py`'s hardcoded name list,
    `render.FEATURE_LABELS`, and Home's unlock tree all derive from it. `services/unlocks.py`
    iterates the registry; an absent module simply doesn't appear anywhere.
  - **`config.UNLOCK_THRESHOLDS` is deleted, not converted to overrides** (A2: the module owns its
    own requirement). Two things fall out of that, and both are required work in this step:
    - **Restore the real numbers.** Today's table is *testing values* — `config.py` says so and
      keeps the originals in `# was N` comments. Manifests must carry the real preconditions:
      stranger 50, reader 150, kanji_genesis 75 (+25 kanji-bearing), dojo 50, pimsleur 100,
      eavesdropper 300, islands 200, journal 200, roleplay 150, bidirectional 100, goldlist 50,
      extensive_listening 100, pitch 50. The entries with no `# was` comment (flashcards queued
      10, cloze 30, reorder 40, dictation 20, daily_set 30, always-on atlas/black_book) are
      already real — carry them across unchanged.
    - **Give Aaron back his testing bypass**, which is the only reason the numbers were lowered:
      add `config.DEV_UNLOCK_ALL` (env-overridable, default `False`) honored by
      `services.unlocks.unlocked()`, with a toggle on `/dev`. Manifests then never carry testing
      values. Verify the toggle works before removing the lowered numbers.
  - Data gates that aren't vocabulary counts stay expressible: `pitch` declares its V-4 data gate
    and `dojo` its mic gate in the manifest rather than as `if feature == "pitch"` in
    `unlocks.py`. `kanji_bearing` moves to the ja module's manifest in Step 8 — until then it may
    stay in core, flagged.
  - **Done when:** deleting any non-core route file leaves Home rendering with that room absent
    (no dead tile, no crash) — proven by a new test that builds the app minus one room;
    `DEV_UNLOCK_ALL` verified both ways in preview; `grep -r UNLOCK_THRESHOLDS app/` is empty;
    suite green; play Home + two rooms.

- [x] **Step 5 — The spine access law** *(size L — split taken)* — done 2026-08-02
  - [x] **5a — the law, the ratchet, and the first service** — done 2026-08-02, see Session log.
  - [x] **5b — migrate the rooms** — done 2026-08-02, see Session log. All 61 pairs cleared;
    `SPINE_DEBT` is gone and `OWN_TABLES` is now the whole law.
  - Rooms may import their **own** activity tables (journal → `JournalEntry`, etc.) but spine
    tables (`Lexeme`, `Sense`, `KnowledgeState`, `Content`, `Card`, `Queue`, `Evidence`,
    `ChatMessage`, `User`, `Profile`…) only via services. Add the missing service functions the
    migration reveals (content queries, card CRUD, knowledge reads — most already half-exist in
    `words`/`content_pool`/`estimator`).
  - Extend `tests/test_architecture_law.py` with an AST check + per-room own-table allowlist.
  - **Done when:** the law test is green in enforce mode; suite green; e2e green; the rooms
    with the heaviest ORM use (atlas, home, flashcards, dev) played in preview. ✔ all met.

- [x] **Step 5c — The layer chain, made true** *(size L — inserted by Aaron 2026-08-02, see
  Decision Log; split into 5c-1 / 5c-2)*
  `app/engine/` imports `app/services/` at 20 sites across 9 files, while both the project rail and
  the engine's own rail claimed "core only". Measured, that is **two** problems:
  - [x] **5c-1 — extract `app/platform/`.** `providers.py` and `spend.py` move there, and the pure
    half of `languages.py` (`features` / `name_en` / `autonym` / `tl_share` / `has_tl_text` — no
    database, no learner) becomes `platform/language_registry.py`. These were never "capabilities
    the rooms reuse"; they are the outside world and a static registry, and the engine reaching
    *down* to them is correct. ~14 of the 33 name-imports are legalised by putting them where they
    belong. `services/languages.py` keeps its name and its learner-aware half.
    - **The prize is the gate, not the move:** a new layering test asserting `platform/` imports
      `core/` only · `engine/` imports `core/` + `platform/` only · `services/` adds `engine/` ·
      `web/` sits on top and no room imports a room. The chain stops being aspiration.
  - [x] **5c-2a — invert the generators** — done 2026-08-02, see Session log. The engine's
    `draft_*` functions take a `LearnerContext` and return an envelope; `services/authoring.py`
    gathers and shelves. Reader, drill items, eavesdrop and the listening episode are done, and
    the rooms call `authoring` instead of importing a generator.
  - [x] **5c-2b — the last two** — done 2026-08-02, see Session log. `twopass.py` split: the
    engine speaks, `services/conversation.py` runs the turn. `drill_sets.py` drafts against a
    `DrillContext`. Pimsleur's episode became `engine/generators/episode.py` +
    `authoring.pimsleur_episode`. **`INVERSION_DEBT` is gone and the layer chain has no
    exceptions.**
  - **Done when:** the layering test is green in enforce mode with no exemptions; no `app/engine/`
    file imports `app/services/`; suite + e2e green; chat, reader, a drill set and a listening
    episode played on a real-DB copy (generation paths — they must be exercised, not just 200-ed).

### Phase C — prove the module shape on hard cases (Steps 6–8)

- [x] **Step 6 — Pilot room module: the Reader** *(size L)* — done 2026-08-03, see Session log
  Reader is deliberately the hard case (background jobs, karaoke audio, canon, chapter chains).
  - Create `modules/reader/` per the anatomy above; move router, `reader.html`, its JS/CSS
    slice, and the reader prompts. Registry discovers `modules/*/manifest.py`.
  - Platform work this step owns: Jinja `ChoiceLoader` over core + module template dirs;
    per-module static mounts; **extend `render.py`'s `STATIC_VERSION` mtime scan to module
    static dirs** (else WebView2 serves stale module JS — the classic trap); prompt loader
    search path gains module prompt dirs (`engine/prompts.py`).
  - Add `tests/test_modules.py`: app builds with and without the module; without it, Home shows
    no reader tile and nothing 500s.
  - **Done when:** reader works from `modules/reader/` in preview (retell, continue, karaoke on
    a real-DB copy); the without-module test passes; e2e green (it exercises the reader);
    module has its own `AGENTS.md`; the rail's Child DOX Index gains `modules/`. ✔ all met.

- [x] **Step 7 — LanguageModule hook protocol** *(size L, not M — split taken; see Decision Log)*
  - Define the protocol (hooks listed in the target architecture), every hook optional with a
    documented fallback. Per A3, **when a leak site doesn't fit an existing hook, add the hook to
    core** — the core's job is to carry whatever seam makes the language module integrate
    seamlessly. Never special-case ja to avoid designing a seam.
  - [x] **7a — the seam, and the hooks that stand alone** — done 2026-08-03, see Session log.
    `app/platform/language_modules.py` (**not** `services/`: the engine needs the tokenizer hook
    and the services need the rest, so the seam sits below both, injected at the composition
    root). `modules/lang-ja/` is the first language module. Five leak sites converted: the
    Sudachi tokenizer (out of `engine/localtok.py` entirely), the TTS respell, the kana
    curriculum, the `kanji_bearing` unlock gate, and the scheduler's ja-only top-up.
  - [ ] **7b — the envelope conventions and the render policy** *(the rulebook surgery)*
    `engine/rulebook.py` is `ja-0.1` wearing a generic name, reached from 20 files and 55 call
    sites. Split what is actually generic (`is_punct_token`, `is_content_word` — they read
    `pos`) from what is ja (`HAS_KANJI`, `kata_to_hira`, `canonicalize_token`,
    `valid_reading_script`, `suru_verb_mwe`, `normalize_kana`, `RULEBOOK_VERSION`), and put the
    second half behind an `envelope_conventions()` hook. Then convert what remains:
    `engine/envelope.py` (3 branches), `engine/identity.py`, `words.decorate_envelope` (the
    furigana policy), `word_services` popover kanji rows (`popover_sections`, plus the
    `word_services.js` `=== "ja"`), the Atlas's kanji search, `dojo`/`islands`
    `normalize_kana` for STT comparison, and `basics_chat._tl_words` (which is a *script* fact —
    it may belong in `language_registry` rather than a hook; ko has one and has no module).
    `kanji_genesis._ja_only()` and `prompts/ja/` go with the room in Step 8.
  - **Done when:** no `== "ja"` branch remains outside the ja domain (gate it with a grep test,
    allowing the registry); ja behaves identically in preview (furigana, popover, TTS respell
    verified by STT round-trip if audio touched); ko still boots and plays a garden lesson.
    *(7a met the ja/ko halves for what it converted; the grep gate lands with 7b.)*

- [ ] **Step 8 — Pilot language module: lang-ja** *(size L)*
  - Move into `modules/lang-ja/`: `kanji_service`, the `kanji_genesis` room + template,
    `prompts/ja/`, the Sudachi tokenizer adapter, the furigana/respell/popover hook impls.
  - The `kanji`/`component`/`lexeme_kanji` tables become module-owned `models.py` —
    additive-only, own version key in app_state (Assumption A4). Core schema v-numbers stop
    covering them; document the split in `app/core/AGENTS.md`.
  - Word Services popover asks the active language's module for extra sections; without
    lang-ja, ja text renders with no kanji rows and no furigana (Assumption A3 — degradation
    Aaron accepted pending final say).
  - **Done when:** the without-module test covers lang-ja (app boots, ja chat works plain);
    with it, Genesis + popover kanji rows + furigana + respell all verified in preview on a
    real-DB copy; Aaron's 500+ kanji rows survive untouched; suite + e2e green.

### Phase D — roll it out and finish (Steps 9–10)

- [ ] **Step 9 — Migrate the remaining rooms** *(size L — split into batches, one commit each)*
  Suggested batches, refine as learned: ① `beginner-wing` (garden + games + wing dashboard
  pieces; basics_chat stays core per Assumption A1) ② audio rooms (listening, pimsleur,
  eavesdropper, dojo) ③ production rooms (journal, islands, roleplay, bidirectional, goldlist)
  ④ drills + daily-set + pitch. Extend the without-module test to every module. Play at least
  one room per batch; audio batch on a real-DB copy.
  - **Done when:** `app/web/routes/` contains only the core rooms listed in the target
    architecture; every module passes the deletion test; suite + e2e green.

- [ ] **Step 10 — Finale: perfect-core pass + docs + distribution story** *(size M)*
  - Sweep the core with fresh eyes: anything in `services/` now used by only one module moves
    into that module; the `WS.api` migration completes for core templates; the copy deck voice
    check still passes.
  - **Named by Step 6, single-consumer and still in core:** `authoring.reader_chapter` +
    `generators.draft_reader_chapter` + the `generate_reader` / `generate_reader_text` prompts
    (they stayed because `services/scheduler.py` pre-generates chapters), and
    `services/karaoke_audio.py` (only the Reader calls it). Moving the generator means the
    scheduler can no longer call it, so the buffer has to become something the manifest
    declares — the `BUFFERS` table's `rooms` field is the seam that already anticipates it.
  - **Also named by Step 4:** the mic is a core capability with no core seam — a mic helper in
    `ui.js` and an STT endpoint any room can call. Aaron wants speak-into-the-chat-box.
  - DOX restructure: a module `AGENTS.md` template documented; `wordhord/AGENTS.md` describes
    the module system as the architecture (not a plan); `docs/` updated where intent changed.
  - Distribution = folder drop-in: a short `modules/README.md` (what a module may touch, the
    manifest contract, versioning via the manifest, "delete the folder to uninstall").
  - Retire this plan: move it to `docs/history/PLAN-modules.md` with a closing log entry, and
    remove its exemption from `tests/test_dox.py`.
  - **Done when:** Aaron can (and does) delete a module folder of his choice and keeps using
    the app; full suite + e2e green; final commit message tells the story.

---

## Settled decisions (Aaron, 2026-08-01 — binding, do not revisit)

- **A1 — SETTLED: yes.** `basics_chat` stays **core** (same teacher persona as Chat — the
  relationship compounds through graduation). The Beginner Wing *module* is garden + the 11 games
  + the wing dashboard.
- **A2 — SETTLED, and it changed the design.** **Each module states its own unlock threshold in
  its manifest; the core reads it and does the unlocking.** Aaron's reason, which is binding on
  how you treat these numbers: *"each module knows its own requirements. The requirements aren't
  vanity, they are a necessity for the program to work as intended."* A threshold is a
  precondition for the activity to function, not a reward gate — so it belongs to the module, and
  `config.UNLOCK_THRESHOLDS` goes away rather than becoming an override table. Manifests also
  declare **which wing** they belong to. See Step 4 for the consequences, including the testing
  bypass that has to replace today's lowered numbers.
- **A3 — SETTLED: yes.** With lang-ja deleted, Japanese still works as a plain language: no
  furigana, no kanji popover rows, no Genesis. Furigana in core would leak the boundary, so it
  lives in the ja module — and **the core must carry whatever seams are needed to make that
  integration seamless** (that is the point of the hook protocol in Step 7; if a hook is missing,
  add it to core rather than special-casing ja).
- **A4 — SETTLED: yes.** Module-owned tables are additive-only with their own version key.
  Deleting a module leaves its tables dormant in the DB, data preserved for reinstall.
- **A5 — SETTLED: yes, drop them.** `Session` and `Interest` go in v8. `Memory`'s fate is decided
  in Step 3 once its last writer moves.
- **A6 — SETTLED: yes.** Distribution is a folder drop-in. No package manager, no pip.

## Decision Log

- **2026-08-03 (Step 7a session):** Three amendments.
  1. **Step 7 is L, not M, and is split 7a/7b.** Measured before acting, as the plan's own
     instructions require: `rulebook.py` is reached from **20 files at 55 call sites**, and it is
     `ja-0.1` wearing a generic name. Separating the genuinely generic token predicates from the
     Japanese conventions is a different job from plugging in a tokenizer, and it is the one where
     the e2e run is the point — the same reasoning that split 5c-2a from 5c-2b. 7a shipped whole;
     7b is the surgery.
  2. **The seam lives in `platform/`, not `services/`.** The plan said "`services/languages.py` or
     a new `services/language_modules.py`" — written before the layer chain existed. The engine
     needs the tokenizer hook and cannot import services, so the seam has to sit below both, with
     the implementations injected at the composition root. The code wins.
  3. **Unlock gates went general rather than ja-shaped.** Core counts `familiar_plus` and
     `queued`; **any other numeric key in a manifest** is a precondition only the language can
     measure, answered by the `unlock_gates` hook. That is stronger than a `kanji_bearing` hook
     would have been, and it is what A2 and A3 together imply: the room names its requirement, the
     language answers it, core knows neither.

- **2026-08-03 (Step 6 session):** Five amendments, none of them weakening a Definition of Done.
  1. **The module's `tests/` folder became real, and that cost a move.** The anatomy says a module
     carries its own tests; the suite's rule that no test touches the real database lives in
     `conftest.py`'s first two lines. So `conftest.py` moved to the repo root, where pytest imports
     it whichever directory the run is pointed at, and `pytest.ini` sets
     `testpaths = tests modules`. **The gate is now a bare `pytest`, not `pytest tests/`.**
  2. **Module prompts ADD; they never override.** The anatomy sketched "overrides/additions".
     Implemented as core-first with a **collision test**, because silent shadowing is how a prompt
     change stops taking effect for no visible reason. Same rule for templates, so a module cannot
     shadow `base.html`.
  3. **Only the canon prompts moved.** `generate_reader.md` / `generate_reader_text.md` stayed in
     core because their consumer — `generators.draft_reader_chapter`, via
     `authoring.reader_chapter` — is still core, called by the scheduler. A prompt lives with its
     consumer; moving the prompt without the generator would have been decorative. Logged into
     Step 10 with the generator, and it is why Step 10 now names the buffer seam.
  4. **`content/` is gone as a top-level directory.** It held exactly one file, the Reader's
     curated shelf, so it is `modules/reader/content/ja/canon.json` now. The rail's layer diagram
     lost a line.
  5. **The without-the-module test drives the real app, not the registry**, and that is the only
     reason it found anything: Home derives from manifests and was clean, while the Daily Set
     named `/reader` in a literal. A registry-level assertion would have passed.

- **2026-08-02 (Aaron, after Step 5b):** **Step 5c inserted, and five engineering rules adopted.**
  Step 5b's log reported that the engine imports services while both rails claimed it did not.
  Aaron's response sets the standard for the rest of this project: *"Architecture first… I want this
  project to be an example of good architecture. Getting the architecture right is more important
  than getting a feature to work first pass… This is a portfolio project so it is unacceptable for
  it to be spaghetti even if it gets the job done."*
  - **Both halves now, before Step 6** (his call, from three options). The cheap re-filing alone
    would have left the Reader module piloting a seam we already know is wrong.
  - **The five rules are binding and live in `AGENTS.md`** (Local Contracts → Engineering rules):
    architecture before code · one layer chain and one door per outside system · a 500-line file
    ceiling · one concept per file · label a spike as a spike. They came from another of Aaron's
    projects and were reworded for this one.
  - **No grandfather list for the size rule** (his call, over the recommendation): `games.js` (837)
    and `kanji_service.py` (630) get split *now* rather than being excused until Steps 8–9. His
    reasoning applies generally — a rule that ships with exceptions is a weaker rule.

- **2026-08-02 (Aaron, after Step 4):** Three corrections to what Step 4 recorded.
  1. **Sentence mining is a CORE feature**, not a footnote: mine any sentence in any room into a
     flashcard on the learn list. It is a verb of `word_services` (always on, `unlock: {}`), and
     the vestigial `sentence_mining` key dropped from the threshold table was a dead unlock entry
     nothing read — the feature itself is untouched. `docs/04` reworded so it never reads as
     dismissible again.
  2. **The mic is a core capability any room may use — never an unlock gate.** This confirms the
     Step 4 finding from the other direction: there is no server-side mic gate and there should
     not be one. **But it is not yet core in practice** — `getUserMedia`/`MediaRecorder` are
     hand-rolled separately in `dojo.html` and `settings.html`, and `providers.elevenlabs_stt` is
     only reachable from `routes/dojo.py`. Making it genuinely shared means a mic helper in
     `ui.js` beside `UI`/`WS` and an STT endpoint any room can call. **Wanted feature (Aaron):
     speak into the chat box and have it transcribed.** The plumbing exists; the seam does not.
     Logged for Step 10's perfect-core pass, or its own step if it comes sooner.
  3. **The pitch V-4 gate is unexamined, not settled** — Aaron has never tested the room. Leave
     it alone; it gets decided when its rooms are ironed out.

- **2026-08-01 (Aaron, mid-Step-2):** **Step 2a inserted — "never pay twice", app-wide.** Aaron
  read Step 2's single-flight note and made the scope explicit: *"please make sure the fix you
  make for it will ensure that this never happens again app wide. Double paying is a huge
  issue."* Step 2's guard only covered the five poll-based jobs; every synchronous paid handler
  was still unprotected. The guard moved to `providers.pay_once` at the provider boundary — the
  one place every paid call already crosses — so no room can forget it. Shipped before Step 3.
  Aaron also noted Pimsleur episodes should eventually **repair** a partial script rather than
  discard the episode; logged as a wanted follow-up, explicitly not now.
- **2026-08-01 (Aaron):** All six assumptions answered — see Settled decisions. **A2 came back
  different from the proposal and changed Step 4:** thresholds live in module manifests and
  `config.UNLOCK_THRESHOLDS` is deleted outright (not kept as an override table), because a
  threshold is a functional precondition the module owns, not a tuning knob. Manifests also gained
  a `wing` field. Two consequences folded into Step 4: the real thresholds must be restored from
  the `# was N` comments (today's are testing values), and a `DEV_UNLOCK_ALL` bypass has to
  replace the lowering so Aaron keeps his ability to test everything. A3's answer added a
  standing rule for Step 7: extend core with a new hook rather than special-case ja.
- **2026-08-01 (planning session, Fable):** Plan created from the measured baseline. Ordering
  rationale: debt first because every later step would otherwise copy the debt into module
  boundaries; hard pilots (Reader, lang-ja) before mass migration because the core API is only
  proven by the modules that consume it — core-first was explicitly rejected (the unused
  `language.settings.modules` field is prior evidence of what guess-first produces).

## Session log

*(append entries here: date · step · what shipped · surprises · guidance for the next session)*

- **2026-08-03 · Step 7a · The LanguageModule seam — SHIPPED. Core stops asking "is this ja?".**
  **What shipped.** `app/platform/language_modules.py` holds the protocol: `hook(language, name)`
  returns the active language's implementation or None, and **every absence has a documented
  fallback** written next to the call rather than hidden in a dispatcher. `modules/lang-ja/` is
  the first language module — `kind: "language"`, so no room, no tile, no unlock, and the registry
  keeps it out of every room list. Five leak sites converted: the Sudachi tokenizer (which left
  `engine/localtok.py` entirely — core now knows *one* segmenter, for spaced scripts, and asks for
  anything better), the kanji→kana TTS respell, the hand-built kana curriculum, the
  `kanji_bearing` unlock gate, and the scheduler's ja-only kanji top-up.
  **Three things fell out that were not the brief.**
  1. **Symbol ids are now stamped by core for every language.** The ja path computed its own and
     landed on the same numbers *by agreement* — and those are `knowledge_state.item_id` values, so
     a module could have collided with core's key space. The curriculum arrives as characters and
     sounds and comes back numbered. Verified on Aaron's data: hiragana still 1000–1056, katakana
     still 1100–1145, with his real evidence (`い` at familiar, p=0.8) still attached.
  2. **`tts_respell` is gone from the language registry.** A static flag beside the ja code that
     read it was two declarations of one fact; the module's presence is the honest one.
  3. **Seventeen Japanese tests silently became skips.** Nothing wired the provider outside
     `create_app`, so `skipif(not localtok.available("ja"))` — evaluated at test-module import —
     read as "sudachipy not installed" and the run still looked green at 204 passed. The wiring
     moved into `conftest.py` at import time, and `test_the_ja_module_is_wired_in_this_test_run`
     is the gate. **This is the failure mode to watch for in 7b**: a hook that goes unwired does
     not crash, it quietly makes the language ordinary.
  **The STT round-trip, with a control.** The respell claim is "ElevenLabs hallucinates kanji
  readings", so measuring only the respelled version proves nothing. Both were synthesized and
  heard back: respelled `けいにくのスムージーをのみました。` → STT heard **鶏肉**のスムージーを飲みました。
  (right); raw kanji → STT heard **筋肉**のスムージーを飲みました。 — *muscle* smoothie. The hook still
  earns its place, and now there is a measurement saying so rather than a comment.
  **Verification.** Suite **229 green**, no skips · pyflakes clean · e2e 20/20 with live calls ·
  on a **copy of the real DB** (port 8794, caps raised): 25 routes 200; Home's unlock tree
  identical to yesterday's including Kanji Genesis still open (so the gate, now measured through
  the hook, gives the same answer); a fresh ja annotation with Sudachi tokens, hiragana readings
  and lexeme ids resolved against the real hoard; a **full chat turn** — pass 1 coherent (it knew
  about his guitar), the ✎ rewrite suggesting のんびり, pass 2 annotating 2136 tokens with furigana
  and real statuses; then **ko**: the Garden's generated curriculum (three groups, ids 1000/1100/
  1200), a lesson serving four new symbols, and audio at 200 through the **no-hook** path. No
  console errors, no server errors, $0.0147.
  **For 7b.** The measurement that matters: `rulebook.py` is imported by 20 files at 55 call
  sites, but only three symbols are used widely — `is_content_word` (8 files), `is_punct_token`
  (4), `normalize_kana` (2). The first two read `pos` and are generic *except* that
  `is_content_word` excludes a hardcoded list of ja conjunctions; that list is the conventions
  hook's business and the predicate is not. Everything else (`HAS_KANJI`, `kata_to_hira`,
  `canonicalize_token`, `valid_reading_script`, `suru_verb_mwe`, `RULEBOOK_VERSION`) is used only
  by `envelope.py`, `identity.py`, `words.py`, `atlas.py` and the ja module — a small blast radius
  once the predicates are out of the way.
  **One Step 1 leftover, found and fixed here.** `dojo.py`'s wizard and attempt handlers took
  `lang: str = Form("ja")` — the exact lie Step 1 was written to kill, wearing a FastAPI wrapper
  its gate did not match. Both now resolve through `languages.resolve`, and the pattern catches
  `Form("ja")` / any `Wrapper("ja")` shape. Verified it bites.

- **2026-08-03 · Step 6 · Pilot room module: the Reader — SHIPPED. `modules/` exists.**
  **What shipped.** `modules/reader/` holds the room entirely: `manifest.py` (the whole
  declaration), `router.py`, `canon.py` and `shelf.py` (its behaviour), `templates/reader.html`,
  `static/reader.js`, `prompts/shared/generate_canon*.md`, `content/ja/canon.json`, its own
  `tests/`, and its own `AGENTS.md`. `app/web/routes/reader.py` is gone and **nothing in `app/`
  names the Reader.** Four platform seams carry it: registry discovery of `modules/*/manifest.py`
  (+ optional `router.py`, because a language module has hooks and no room), a `ChoiceLoader` over
  core-then-module templates, per-module static mounts at `/modules/<id>/static` inside
  `STATIC_VERSION`'s mtime scan, and `prompts.roots()`.
  **The 383-line route file was three concepts.** Splitting it was not tidying: the canon is a
  catalogue that calls a provider, the shelf is an assembly of what the learner has, and the
  router is neither. The router is 190 lines now and does what rule 2 says a route does.
  **The JS had to come out of the template to prove the static seam.** The Reader's script was
  inline Jinja, so a module static mount would have been mounted and never exercised. It is
  `static/reader.js` now, reading its config off `#reader-panel`'s data attributes the way
  `game.html` feeds `game-kit.js`.
  **Two real deletion defects, and only the right test found them.** The without-the-module case
  builds the **real app** and asserts no page still links to the room — Home was clean (it derives
  from manifests), but:
  1. **The Daily Set handed out a dead link.** Its 20-minute set named `/reader` as a literal.
     Steps now name the room id they send you to and are dropped when that room is not installed.
  2. **The scheduler would have kept paying for a deleted Reader.** `top_up` runs every ten
     minutes; with the folder gone it would still have generated chapters nothing could show,
     because the core generator and its prompts remain. Every `BUFFERS` entry now names its
     consuming rooms and is skipped when none are installed — invariant 7, not tidiness.
  **The gates, and proof they bite.** `app/` never imports `modules/`; a module never imports
  another module or a room (relative `from ..other` counted); the spine law and every hygiene gate
  (pyflakes, the 500-line ceiling, the append footgun, hardcoded `"ja"`) now run over `modules/`.
  Each was verified by breaking it deliberately and watching the suite go red. Plus the seams
  themselves: a module template resolves by plain name, core is searched first, module static is
  inside the cache-buster, a module prompt loads, and a name collision with a core prompt fails.
  **Verification.** Suite **205 green** · pyflakes clean · e2e 20/20 with live calls · played on a
  **copy of the real DB** (port 8793, caps raised): the shelf rendered from the moved seed file
  with Aaron's six real stories; 時そば opened at its saved page 4/4; a page turn back wrote 35
  `exposure` rows and the position; the Word Services popover opened on 食べる (seen 19× ·
  familiar) with furigana; **a retelling of 鶴の恩返し generated (849 chars, 206 tokens,
  `has_next`), then continued into a coherent chapter 2** (6 pages — the crane at the loom, so the
  prior-chapter context reached the model); karaoke prepared 236 word-level spans at 100% fitness,
  served a 1.1 MB mp3, highlighted tokens and **auto-turned the page while the document was
  hidden** (the `timeupdate` backbone, exactly as the contract requires); Home showed
  "🔒 📖 Reader — 36 words to go" off the module's own manifest; all 32 routes 200. No console
  errors, no server errors, $0.0036 of new spend across five DeepSeek calls.
  **Karaoke was verified on an already-cached chapter**, deliberately: the module change does not
  touch `karaoke_audio.py` and the route is verbatim, so a fresh ElevenLabs build would have spent
  ~$0.30 re-proving a provider rather than the wiring. The wiring — prepare, spans, the audio file
  served, the browser highlight and paging — was exercised end to end.
  **For the next session (Step 7).** `modules/AGENTS.md` is the contract; read it before adding
  the second module. Note that a language module needs **no `router.py`** and discovery already
  allows that. The six ja leak sites from the baseline are still exactly where Step 1 left them
  (`_ja_only()` in `kanji_genesis.py`, the `== "ja"` branches in `envelope.py` / `localtok.py` /
  `scheduler.top_up` / `word_services.js`, `basics_chat._tl_words`, `unlocks._kanji_bearing_count`
  which carries its own FLAGGED comment). And the hook protocol will want the same
  composition-root wiring `unlocks.set_rules_provider` uses — services must not import the web
  layer, and now must not import `modules/` either.

- **2026-08-01 · Step 1 · Language honesty pass — SHIPPED.**
  **What shipped.** 47 route query defaults → `lang: str = Depends(render.lang_param)` (a new
  FastAPI dependency in `render.py`); 71 POST-body reads → `languages.req_lang(b)`; services and
  the engine take `lang` as a **required** argument (they must never guess) — `envelope.validate`
  / `canonicalize` / `generate_validated`, both generators, `karaoke_audio`, `placement_items`,
  `words.decorate_envelope`, `scheduler`, and all of `kanji_service`. `languages.py` gained
  `resolve`, `req_lang`, `autonym`, `native_name`, `teacher_name`. The JS lost all 13 of its
  `|| "ja"` fallbacks: `base.html` stamps `data-tl` on the root and `WS`/`chat.js`/`games.js`/
  `ui.js` read it. New gate `test_hygiene.test_no_hardcoded_ja_language_defaults` over `app/` +
  `tests/`, exempting only the registry.
  **Three real bugs fell out, not just tidying.**
  1. `main.py` called `scheduler.start_idle_loop()` bare, so the idle pre-generation loop fed
     **Japanese forever** no matter which language was active. It now re-reads the active
     language every pass.
  2. Every page route that takes no `lang` (`/games`, `/daily-set`, `/dev`) and every API call
     the JS makes without one (`/api/notifications`, and — verified in the browser —
     `/api/cards/due`, `/api/chat/history`, `/api/atlas/truth`, `/api/reader/shelf`) returned
     **Aaron's Japanese data while the app was set to Korean**. Proven fixed live: with `ko`
     active, all of those return empty Korean-scoped results.
  3. `chat.html` hardcoded `ジョージ先生`, so a Korean learner's teacher was named in Japanese.
     Now `render.page()` supplies `teacher_name` from the language's own `Language` row.
  **Two judgment calls the next session should know about.**
  - The plan warned not to blind-merge the three `NATIVE_NAMES` dicts because `basics_chat` said
    `ja: "日本語"` where `chat` said `"Japanese"`. Checked all four call sites: every one injects
    into an **English** instruction prompt next to other English names (`generate_episode`,
    `converse_basics`, translate, explain), and `drill_sets` already used `languages.name_en`
    for the same variable. The autonym was drift, not intent — collapsed onto `name_en`.
    `autonym()` exists for UI chrome (the language switcher).
  - **A naming decision is waiting for Aaron.** Only `ja` has a `teacher_name` in its `Language`
    row; ko/de/es have none and the code fell back to the Japanese honorific `先生`. I would not
    invent teacher names for his other languages (that is a TOUR-style taste call), so the
    fallback is now the neutral `"Teacher"`. Naming them is a one-line settings edit each.
  **Verification.** Suite 99 green · pyflakes clean · `e2e_synthetic` 20/20 passed with live LLM
  calls · browser play on a **copy** of the real DB (`data/compendium.db` → scratch, caps raised,
  port 8791): Home/Chat/Flashcards/Atlas/Reader in ja including a real chat turn through the full
  two-pass round trip, a reader chapter, a flashcard flip and a Word Services popover; then the
  same rooms under an active **ko** profile (his real DB has one) with no explicit `lang`
  anywhere. No console errors, no server errors.
  **For the next session (Step 2).** `render.lang_param` is the pattern to copy for any new
  route. Note `_ja_only()` in `kanji_genesis.py`, the `== "ja"` branches in `envelope.py` /
  `localtok.py` / `scheduler.top_up` / `word_services.js`, and `basics_chat._tl_words` were left
  alone **on purpose** — those are genuine ja logic and belong to Step 7's hook protocol, which
  has its own grep gate. Step 1's gate targets *defaults* only, so it will not fight Step 7.
  Step 2's `episode_job:{user}` key bug is still there, untouched, as planned.

- **2026-08-01 · Step 2 · One background-job service — SHIPPED.**
  **What shipped.** `services/jobs.py`: `key(kind, user, lang, extra)` · `start(key, work)` ·
  `status(key)`. All five hand-rolled variants migrated — listening generate, pimsleur generate,
  pimsleur audio build, reader retell, reader continue — and the three duplicate `/job` endpoints
  now just return `jobs.status(key)`. `work()` returns a dict merged into the done state or
  `None` for a clean failure; an exception becomes `{"status": "failed", "detail": …}`.
  **Beyond the brief, because the five copies were hiding it.**
  - **Single-flight was missing everywhere**, not just the key bug. A double-click started a
    second identical LLM chain and paid for it twice. Verified in the browser: three concurrent
    POSTs to `/api/listening/generate` produced one episode and two `already_running: true`;
    same for the pimsleur audio build, which is the expensive one (that single build cost $1.54
    of ElevenLabs on its own).
  - `episode_job:{user}` losing the language is fixed and *demonstrated*: firing ja and ko
    episode generations together now yields `job:episode:1:ja` and `job:episode:1:ko` resolving
    independently (`failed` and `done` at the same time). Under the old key the second would have
    overwritten the first's status.
  - `audio_job:{content_id}` and both `retell_job:` keys also gained user+language. Reader
    continue moved to its own `chapter` kind so continuing story X cannot collide with retelling
    a work whose id reads the same.
  - `status()` now refuses keys without the `job:` prefix. The poll endpoints hand the client's
    key straight to `get_state`, which indexes *all* of `app_state`.
  **One pre-existing bug found while verifying, and fixed.** Pimsleur episode generation is flaky
  at its 8000-token ceiling: a long script truncates, `parse_llm_json` repairs the brackets, and
  `_generate_episode` returned `None` — so the job reported a bare `failed` **after paying for a
  full generation call**, telling the learner nothing. It now raises `EpisodeUnusable` with the
  segment count and character count, and `_script_from` is a small pure function so the reason is
  unit-testable. Three of my ja attempts failed this way and three succeeded; the LLM output size
  sits right at the ceiling. **Raising `max_tokens` or asking for shorter episodes is the real
  fix and I left it alone** — it changes episode length, which is a pedagogy call, not plumbing.
  **Verification.** Suite 109 green · pyflakes clean · `e2e_synthetic` 20/20 (it drives the
  reader retell job) · all five poll flows played on a **copy** of the real DB: a listening
  episode generated (12s), a かぐや姫 retelling plus a coherent chapter 2 on the same `story_id`,
  ja+ko pimsleur episodes, and an audio build producing a 41.8 MB WAV that serves at 200. Spend
  metered correctly throughout ($1.58 for the session). No console or server errors.
  **For the next session (Step 3).** Do not hand-roll another thread+poll pair; `jobs.start` is
  the only way in now, and `app/services/AGENTS.md` says so. The fire-and-forget threads
  (`chat.retro`, media warmers, `hoard_portrait`, `dev` image warm, `games`, `journal`,
  `word_services`) were deliberately left alone — they have no poll surface and nothing waits on
  them. `generators/eavesdrop.py` still generates synchronously (rail invariant 8 notes it);
  moving it to `jobs.start` is a small, obvious follow-up whenever it bites.

- **2026-08-01 · Step 2a · Never pay twice, app-wide — SHIPPED.**
  **Why.** Step 2's single-flight only covered the five poll-based jobs. Aaron made the scope
  explicit, so the guard moved to the provider boundary: `@pay_once` on `deepseek_chat`,
  `gemini_generate`, `gemini_image`, `elevenlabs_tts`, `elevenlabs_tts_timestamps`,
  `elevenlabs_sfx`, `elevenlabs_stt`.
  **The thing that made this harder than it looks.** In-flight coalescing alone *did not work*.
  Measured live: four identical `/api/chat/ask_teacher` posts still produced four distinct
  answers and four charges. The reason is rail invariant 8 — those handlers are `async def`
  running a blocking provider call, so uvicorn serialises them; the duplicates never overlap,
  they queue nose-to-tail. So `pay_once` catches both shapes: overlapping calls wait for the
  leader, and a call landing within `SETTLED_GRACE_S` (2s) of an identical result is answered
  from it. Re-measured after: **four requests, one answer, one charge.** A deliberate retry 4s
  later still pays and still regenerates. Three concurrent uncached TTS requests → one
  ElevenLabs charge, all three got audio.
  **The trap this introduces, and its fix.** A retry that reuses its prompt would be answered by
  the very reply it is retrying. `envelope.generate_validated`'s invalid-JSON branch used a
  *constant* feedback string, so two bad attempts in a row built byte-identical prompts. Each
  correction attempt is now numbered, and `test_retry_loop_converges` asserts no retry reuses a
  prompt. **Any future retry loop must vary its prompt** — it is written into the rail.
  **Left standing, deliberately.** `deepseek_stream` is not wrapped: it is a generator, so
  coalescing would mean two consumers sharing one stream. `chat.js` already guards it
  client-side (`if (streaming) return`), so the SSE path can't be double-fired from the UI.
  **Verification.** Suite 119 green · pyflakes clean · e2e 20/20 · live before/after spend-meter
  measurements on a copy of the real DB, quoted above.
  **The bigger fish this exposed.** Every paid `async def` handler freezes the whole app while it
  generates. That is invariant 8 broken across most of the rooms, it is a real responsiveness
  bug, and it is the reason double-clicks queue instead of overlapping. Recorded as an open item
  under Step 2a; it deserves its own step rather than being smuggled into Step 3.

- **2026-08-02 · Step 3 · Bloat removal — SHIPPED.**
  **The baseline was wrong in a way that mattered.** It called `Session` and `Interest` "dead
  tables". Nothing *writes* them — but both had live **readers**, so both silently returned
  nothing and their callers took a fallback path forever:
  - Home's welcome-back line read `Session.started`. Zero rows, so it could never appear. It now
    asks the evidence log (invariant 1: the source of truth). **It fires for the first time** —
    visible on Aaron's data in the browser, since his last session was ~2 weeks ago.
  - The eavesdropper and listening episodes read `Interest` for topics. Zero rows, so both always
    used a hardcoded `日常のできごと、食べ物、旅行` — which was also being handed to Korean and German.
    Topics now come from `memories.interest_topics()` (`kind="interest"`, so a topic still can
    never leak a personal fact — the rule in `routes/AGENTS.md` is finally true), and the fallback
    is English because the prompt around it is English.
  **`Memory` is KEPT — A5 left this call to Step 3, and the data decided it.** It holds **79 real
  rows** of Aaron's history (29 facts, 20 interests, 12 jokes, 18 summaries). It seeds the
  student-facts document, feeds journal and episode topics, and is editable in the Atlas.
  Deleting that to tidy a table would have been indefensible. Its last writer — the weather grid
  in `games.py` — now appends to the student-facts document, so the table is **read-only legacy**,
  documented as such on the model and in `app/core/AGENTS.md`.
  **Schema v8 was bigger than "drop two tables."** *Two* tables carried foreign keys into
  `session`: `memory.source_session` **and `evidence.session`** (with an index). SQLite keeps
  foreign keys in the table DDL, so neither could be ALTERed away — both had to be rebuilt.
  `evidence` is the source of truth, so the migration **row-counts the copy before dropping the
  original** and aborts with the original intact if a single row went missing.
  **Also gone:** `estimator.cefr_estimate`, `kanji_service.backfill_links`,
  `memories.list_memories`, `script_service.total_first_group` (all confirmed unreferenced); the
  empty `app/activities/` tree and its half of `test_architecture_law.py`; and `spike.py` — which
  shipped an SSE probe, a mic probe, a self-reporting `/spike` page, `main.py --spike`, and a
  `/dev/words` route that **imported the test suite into shipped app code**. What survives is
  `routes/health.py`, holding `/api/health` and nothing else.
  **Verification.** Suite 119 green · pyflakes clean · e2e 20/20 (it boots the schema fresh) ·
  **v8 run against a copy of the real DB**: v7→v8, `session`/`interest` gone, no leftover `_v7`
  tables, no FK violations, and every row preserved (evidence 2580, memory 79, knowledge_state
  1267, lexeme 1244, content 531, card 494). Idempotent across repeat `init_db` runs, auto-backup
  written. In the browser on that migrated DB: all 22 rooms 200, no console errors, the weather
  answer verified landing in the facts document, and interest topics verified coming from Aaron's
  real interests (chess, songwriting, *The Boyfriend*).
  **Not done, deliberately.** The optional `fetch()` → `WS.api` migration: this step already
  touched the schema and the evidence table, and mixing an unrelated 124-site JS sweep into that
  commit would make it unreviewable. Step 10 owns it.
  **For the next session (Step 4).** `config.UNLOCK_THRESHOLDS` is still the lowered testing
  table with the real numbers in `# was N` comments — Step 4 restores them and adds
  `DEV_UNLOCK_ALL`. Note `home.py` iterates `UNLOCK_THRESHOLDS` directly to build the tree, and
  `render.FEATURE_LABELS` is the second declaration site; the registry replaces both.

- **2026-08-02 · Step 4 · Room manifests + registry — SHIPPED. The module contract exists.**
  **What shipped.** Every route module carries a `MANIFEST`; `app/web/registry.py` discovers them.
  All four declaration sites are gone: `main.py`'s hardcoded 28-name list (rooms are *discovered*
  now), `render.FEATURE_LABELS` (deleted), `config.UNLOCK_THRESHOLDS` (deleted — `grep` is
  empty), and Home's hand-rolled tree. `drills.py` declares a **list** of four manifests, which is
  the honest shape for a file serving four rooms and the shape `modules/drills/` will keep.
  **The real thresholds are back**, restored from the `# was N` comments and cross-checked
  against the design table in `docs/04` — they match exactly. Visible on Aaron's data: Reader now
  says "37 words to go" (150 − 113), Eavesdropper 187, Islands/Journal 87. Before this, every gate
  was ≤50 and effectively everything was open.
  **The bypass that replaces lowering them:** `config.DEV_UNLOCK_ALL` (env `WORDHORD_DEV_UNLOCK_ALL`)
  plus a persisted toggle on `/dev`. Verified in the browser **both ways**: on → 0 locked / 17
  open; off → 5 locked again with the same word counts. The numbers never need editing again.
  **The layering problem the plan didn't call out.** `services/unlocks.py` had to read rules that
  now live in `app/web/`, and the rail forbids services importing web. Solved at the composition
  root: `main.py` calls `unlocks.set_rules_provider(registry.unlock_rules)`. The dependency points
  downward, and it is exactly the seam Step 6 needs when manifests move to `modules/<id>/` — only
  `registry._module_sources()` changes.
  **Declared gates, not special cases.** `pitch` carries `"gate": "audit_v4"` in its manifest;
  `unlocks.py` no longer has `if feature == "pitch"`. Note the gate is **not** bypassed by
  DEV_UNLOCK_ALL — verified: with the bypass on, Pitch still hides. That is deliberate. The
  bypass skips *grinding*; V-4 failing is a truth about the feature, and the room's own banner is
  the honest answer. Say so if Aaron wants to preview it anyway.
  **Two things the baseline got wrong.** `sentence_mining` was in the threshold table as "a verb,
  not a room" and had no route and no reader — dropped. And the Dojo's "mic gate at runtime",
  promised in a config comment and in `docs/04`, **does not exist in the code** — there is no
  server-side mic condition. I did not invent one; the doc now says plainly that it is a
  client-side fact of using the room.
  **Verification.** Suite 130 green (11 new in `tests/test_modules.py`) · pyflakes clean · e2e
  20/20 · on a copy of the real DB: 25 routes all 200, Home's tree showing the restored numbers,
  the bypass toggled both ways, `/dev` rendering it, plus Flashcards flipped and Cloze resumed.
  No console or server errors. The deletion test removes `reader`, `pimsleur`, `goldlist` and
  `drills` (all four of its rooms) from a temp copy of `routes/` and proves each leaves no
  manifest, no threshold, no Home tile and no dead link.
  **For the next session (Step 5).** The spine access law. Note `registry.routers()` already gives
  you the room list for any per-room analysis, and `MANIFEST["kind"] == "core"` marks the rooms
  that stay in `app/web/routes/` forever — useful for scoping the allowlist.

- **2026-08-02 · Step 5a · The spine access law — SHIPPED (5b is the migration).**
  **Measured first.** 22 rooms reach past the services into the ORM: **61 room→table pairs** after
  subtracting each room's own activity tables. Heaviest: `Content` (9 rooms), `Lexeme` (8),
  `Card` (7), `ChatMessage` (6).
  **The law is a ratchet, not a warning.** The plan allowed "test in warn mode"; a warning nobody
  fails on is a warning nobody reads. `test_no_room_reaches_past_services_into_the_spine` holds
  `SPINE_DEBT` — the exact current violations — and fails the moment a **new** room reaches into
  the spine or an existing one grows a table. A companion test fails if `SPINE_DEBT` lists an
  import that is already gone, so the list cannot rot into a lie. **Verified it bites**: adding
  `from app.core.models import Lexeme` to `garden.py` failed the suite immediately; removing it
  went green.
  **First service: `services/cards.py`.** `Card` was the clearest case — seven rooms, and Home and
  the Daily Set had **byte-identical** due-count queries. Migrated Home, Daily Set, Atlas and
  `/dev`; `Card` is out of all four.
  **It immediately found a real bug.** The two copies had drifted from what Flashcards serves:
  neither excluded the component deck. On Aaron's data Home advertised **492 cards ready** while
  Flashcards could only ever serve **91** — 401 of them belong to the Kanji wing's separate deck
  (`/api/kanji/component_cards`). `due_count` now counts exactly what `due()` hands over. Home
  reads **91**, verified in the browser, with the component deck still served separately (30 due).
  That is a visible number changing, and it is the honest one — "no fake precision" is binding.
  **Verification.** Suite 133 green · pyflakes clean · e2e 20/20 · on a copy of the real DB: Home,
  Daily Set, Atlas (41/198 carded, 64/65 on the learn list) and `/dev`'s make-all-due all correct,
  no console or server errors.
  **For 5b.** Work the `SPINE_DEBT` list, biggest table first. `cards.py` is the shape to copy:
  name the operations rooms actually perform, not the table. Watch for the same class of bug —
  two rooms with "the same" query that have quietly come to mean different things.

- **2026-08-02 · Step 5c-2b — SHIPPED. Step 5c is closed and the chain has no exceptions.**
  **`twopass.py` was two things wearing one coat**, and that is why it was the last hard one. Half
  of it was generation; the other half was the app deciding what a turn *means* — reading the
  transcript, storing the envelope back onto the message, posting exposure and produce evidence,
  crediting comprehension, moving the register ladder, checking unlocks. So the file split by what
  it actually does: the engine speaks (`build_converse_messages`, `stream_turn`,
  `draft_teacher_turn`, `draft_student_reply`, `annotate_batch`, and `register_step` — the ladder
  as pure arithmetic), and **`services/conversation.py` runs the turn**. Chat is the sun of the app
  and all of that orchestration had been living inside the engine.
  **`drill_sets.py`** now drafts against a `DrillContext` and returns `DraftedItem`s; `authoring`
  builds the context (including the hoard block, which is the expensive part) and stores them. The
  `target_lexeme_id` re-stamp stayed with the storer, because it can only be read *after* identity
  resolution happens inside `content_pool.store` — that ordering is the subtle bit.
  **Pimsleur's episode became a real generator.** It was being written inside the *room*: the
  route called the model, parsed the script, and built the content row. Now
  `engine/generators/episode.py` drafts and `authoring.pimsleur_episode` shelves; the room is 118
  lines and does nothing but start a job.
  **Two new seams fell out of doing it properly**, both of which the old code had inline:
  `evidence.revealed_item_ids` (with its "cheap over-approximation" honestly labelled — it has
  always been one) and `transcript.before` / `last_teacher_before`, which say in their names what
  `ChatMessage.id < msg_id` meant.
  **`INVERSION_DEBT` is deleted.** `test_layers_only_depend_downward` now has no exception list at
  all, and `tests/test_engine_is_pure.py` is the behavioural half: no engine file opens a database
  session (three named exceptions — `identity.py`, `generators/__init__.py` and `annotate.py`,
  each with its reason), the context types are frozen plain data so a generator *cannot* go
  fetching, a default context still produces a working prompt, and the register descends at once
  but climbs slowly. Verified both bite: adding `from app.services import memories` plus a
  `session_scope` to `twopass.py` failed both tests; removing it went green.
  **Verification.** Suite **192 green** · pyflakes clean · e2e 20/20 with live calls · played on a
  copy of the real DB: a real chat turn end to end — pass 1 streamed a contextually coherent reply
  (it picked up coffee *and* chess, so the dossier reached the prompt), pass 2 annotated 64 tokens
  with 5 known-word chips, the student reply got its ✎ rewrite, and the evidence landed exactly as
  before the split: 65 `exposure`, 70 `unclicked_comprehended`, 5 `produce_success`, with the
  register ladder moving. Also a 10-item cloze set through the inverted drill path (with
  `target_lexeme_id` resolved), a 377-segment Pimsleur episode, and all 31 routes. $0.22.
  **One thing in Aaron's data, not the code.** `User.native_language` is **`'ko'`** in the real
  database — so every prompt that injects NATIVE_NAME has been telling the model he is a Korean
  speaker (ask-teacher answers, ✎ explanations, journal replies, the Pimsleur narrator). Almost
  certainly a stray pick during ko testing. One field; his call, not mine.

- **2026-08-02 · Step 5c-1 + the size rule + 5c-2a — SHIPPED. The chain is enforced.**
  **`app/platform/` exists**, holding what was never a "capability the rooms reuse": the provider
  gateway, the spend meter, and the static language registry. `services/languages.py` kept its name
  and its learner-aware half — the split worked because **the engine only ever used the pure half**
  (`features` / `name_en` / `autonym`; the two DB-touching calls it made were prompt context, which
  is exactly what 5c-2 moved out anyway).
  **The gate is the deliverable.** `test_layers_only_depend_downward` walks every file in `app/`
  and asserts core → platform → engine → services → web, counting deferred imports inside
  functions. The chain had been prose since the beginning and the prose was wrong.
  **The 500-line ceiling landed with no grandfather list** (Aaron's call). The wing games went
  837 → four files (`game-kit.js` exposes `GameKit` the way `WS`/`UI` do; match games; turn games;
  and `games.js`, now only `GameKit.start()`, because load order is a contract worth seeing in the
  template). `kanji_service.py` went 630 → a package of three concepts. Splitting it surfaced
  something a single file had hidden: the LLM temperature and token ceiling were a private helper
  two concepts happened to share, so they are `_llm.py` now, owned by neither.
  **5c-2a inverted four of the five.** `engine/context.py` carries a frozen `LearnerContext`;
  `services/authoring.py` gathers it, runs the generator, and shelves the result. **Rooms call
  `authoring` and no longer import a generator** — that is the module seam Step 6 needs.
  `INVERSION_DEBT` is down to `drill_sets.py` and `twopass.py`, both with a `TODO(5c-2b)` at the
  site.
  **The miss worth remembering.** `render.py` reached for `languages.features` through an aliased
  import (`_l.features`) that the rewrite didn't catch. **Every page in the app returned 500 with
  the entire unit suite green** — the mirror image of the route-200 lesson already in the rail.
  `tests/test_pages_render.py` is the gate that would have caught it; verified it bites (39 of 41
  pages fail with the bug put back). It takes its paths from the manifests, so a new room is
  covered the day it is declared.
  **Verification.** Suite 183 green · pyflakes clean · e2e 20/20 with live calls · on a copy of the
  real DB: 31 routes, Sound Safari and Simon Says played (one game from each new file) with
  press-and-hold lookup working across the shared kit, and the inverted generators run for real —
  a 桃太郎 chapter (269 annotated tokens, known_rate 0.306 from the context's `known_ids`), a
  35-turn listening episode, a 17-turn eavesdrop. $0.21.
  **For 5c-2b.** `drill_sets._context_vars` is the same gathering problem in a fourth shape (facts,
  profile, targets, hoard, native name) — it wants fields on `LearnerContext`, not its own
  function. `twopass.py` is the delicate one: invert it in a commit where the e2e run is the point,
  and move its `ChatMessage` queries onto `services/transcript.py` at the same time. And Pimsleur's
  `_generate_episode` belongs in `authoring` — an episode is authored, not routed.

- **2026-08-02 · Step 5b · Migrate the rooms — SHIPPED. Step 5 is closed.**
  **What shipped**, in five commits, one per table family. 61 room→table pairs across 22 rooms →
  **zero**. Four new services plus reads added where the writes already lived:
  `content_pool` (grown to cover all nine Content rooms), **`lexicon.py`**, **`transcript.py`**,
  **`profiles.py`**, `cards.py` (absorbed `Queue` — it holds the intent that becomes a card and
  nothing else consumes it), `words.py` (the Black Book sets), `celebrations.clear_pending`,
  `identity.ensure_grammar`, and the knowledge/evidence reads on `core/estimator.py` and
  `core/evidence.py`.
  **The predicted bug class was there, five times.** Every one was two rooms sharing a query name
  that had come to mean two different things:
  1. **Chat's ✎ pattern card could never be reviewed.** `queue_pattern` built its `Card` by hand
     with no FSRS state and `due = NULL`, and `due <= now` never matches NULL. **Three of these
     rows are in Aaron's real database** (ids 1, 2, 20, from 12–13 July, `context_ref
     chatmsg:*`) — cards he deliberately kept that have never once come up. New ones are fine
     (`cards.create` is now the only way to make a card, verified live). **The three existing
     rows are still stranded, and repairing real data is Aaron's call** — flagged, not touched.
  2. **Flashcards had its own copy of the due query** that `cards.due` was written from in 5a —
     the exact drift that made Home advertise 492 cards against 91 servable.
  3. **The component-deck endpoint filtered by user but not language**, while
     `component_due_count` (which feeds Home's number) filtered by both.
  4. **Listening excluded flagged content from its queue and Pimsleur did not.** Nothing flags an
     episode today, so unifying changes nothing now and is what both rooms mean.
  5. **The Eavesdropper's decoder minted its own `GrammarPoint` rows** beside `identity`'s —
     two ids for one grammar point waiting to happen. Verified fixed: two identical decodes now
     produce one row and two evidence rows.
  Also: `words.tl_definition` was quietly using a *different* sense ordering from every other
  gloss surface. That is correct — a definition should describe the meaning actually being met —
  so `lexicon` spells out both (`primary_sense` / `commonest_sense`) instead of hiding it.
  **`/results` moved from `home.py` to `placement.py`.** It is the placement verdict screen and
  the only reason Home ever read `placement_record`; the alternative was a service so one room
  could count another room's table.
  **The ratchet became the law.** `SPINE_DEBT` is deleted. `OWN_TABLES` is the complete list of
  tables any room may name, anything else fails, and the check now reads attribute access
  (`models.Lexeme`) as well as imports — the obvious way around an import-only check. A companion
  test fails if an allowlisted table stops being used, so the allowlist can't rot either.
  Verified it bites: `models.Lexeme` in `garden.py` failed the suite; removing it went green.
  **Verification.** Suite **139 green** (6 new in `tests/test_spine_services.py`, one per defect
  above) · pyflakes clean · **e2e 20/20 with live LLM calls** · played on a **copy of the real
  DB** (port 8792, caps raised): all 30 routes 200; Flashcards flipped and rated (advanced 1→2);
  Atlas Words with its counts, 🗂/📓 markers, kanji search (single, multi-kanji AND, and
  learn+kanji combined) and the Truth tab computing off 959/746/546 real signals; Black Book
  suggestions from the leech query with the already-booked word correctly not re-suggested;
  Reader shelf → chapter → page turn → Word Services popover; Chat history verified ascending by
  id; ✎ keep-this-pattern producing a card with a real due date; Kanji Genesis component deck
  (1 of 30) and the Congress; `/dev` queue→make-cards→clear-celebrations; Home's heat map showing
  today at 51 moments and the welcome-back line correctly *disappearing* once evidence landed.
  No console errors, no server errors, $0.00 of new spend beyond the e2e.
  **Two things the next session should know.**
  - **The engine imports services in 9 files, 20 call sites**, while both the project rail and
    `app/engine/AGENTS.md` claimed "core only". The docs now say what is true and name it as
    debt. I deliberately left `twopass.py`'s own `ChatMessage` queries alone rather than deepen
    it in a commit about rooms — moving the two-pass machinery onto `transcript` deserves a
    commit where the e2e run is the point.
  - Services return ORM rows (the shape `cards.py` set in 5a). That is enough for the module
    boundary — a room no longer knows the schema — but it is not a hard wall. If Step 6 finds
    that a module needs plain dicts across the seam, that is a deliberate later change, not
    something 5b decided.
