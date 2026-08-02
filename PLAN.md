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
  manifest.py      MANIFEST = {id, title, emoji, nav path, kind: "room"|"language",
                   unlock defaults, provides: [...]}   ← the only required file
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

- [ ] **Step 1 — Language honesty pass** *(size M)*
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

- [ ] **Step 2 — One background-job service** *(size S)*
  - New `services/jobs.py`: `start(key, fn)` (thread + single-flight + error capture into the
    poll state) and `status(key)`; standard key scheme `job:{kind}:{user}:{lang}[:{extra}]`.
  - Migrate the five hand-rolled variants: `routes/listening.py:71`, `routes/pimsleur.py:52`
    (**fix: key lacks language**), `routes/pimsleur.py:154`, `routes/reader.py:246` and `:292`.
    Leave fire-and-forget threads (retro annotate, media warmers) alone unless trivial.
  - **Done when:** all five poll flows work in preview (generate a listening episode, a reader
    retell + continue, a pimsleur episode + audio build on a real-DB copy); suite green; a small
    test covers single-flight and error surfacing.

- [ ] **Step 3 — Bloat removal** *(size M)*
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

### Phase B — one room declaration, one access law (Steps 4–5)

- [ ] **Step 4 — Room manifests + registry** *(size M)*
  - Each route module gains a `MANIFEST` dict: id, title, emoji, href, unlock defaults, home
    placement, `kind`. A new `app/web/registry.py` discovers manifests (scan
    `app/web/routes/*`, later also `modules/*/manifest.py`) and becomes the single source.
  - `app/main.py`'s hardcoded name list, `render.FEATURE_LABELS`, and Home's unlock tree all
    derive from the registry. `config.UNLOCK_THRESHOLDS` becomes overrides layered on manifest
    defaults (config stays the one tuning file Aaron edits — see Assumption A2).
  - `services/unlocks.py` iterates the registry, and unknown/absent rooms simply don't appear.
  - **Done when:** deleting any non-core route file leaves Home rendering with that room absent
    (no dead tile, no crash) — proven by a new test that builds the app minus one room; suite
    green; play Home + two rooms.

- [ ] **Step 5 — The spine access law** *(size L — pre-authorized split: 5a services+test-in-
  warn-mode, 5b migrate rooms)*
  - Rooms may import their **own** activity tables (journal → `JournalEntry`, etc.) but spine
    tables (`Lexeme`, `Sense`, `KnowledgeState`, `Content`, `Card`, `Queue`, `Evidence`,
    `ChatMessage`, `User`, `Profile`…) only via services. Add the missing service functions the
    migration reveals (content queries, card CRUD, knowledge reads — most already half-exist in
    `words`/`content_pool`/`estimator`).
  - Extend `tests/test_architecture_law.py` with an AST check + per-room own-table allowlist.
  - **Done when:** the law test is green in enforce mode; suite green; e2e green; the rooms
    with the heaviest ORM use (atlas, home, flashcards, dev) played in preview.

### Phase C — prove the module shape on hard cases (Steps 6–8)

- [ ] **Step 6 — Pilot room module: the Reader** *(size L)*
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
    module has its own `AGENTS.md`; the rail's Child DOX Index gains `modules/`.

- [ ] **Step 7 — LanguageModule hook protocol** *(size M)*
  - Define the protocol (hooks listed in the target architecture) in `services/languages.py` or
    a new `services/language_modules.py`, every hook defaulting to no-op.
  - Convert the six leak sites (baseline item 4) into hook calls. `engine/localtok.py`'s
    Sudachi path becomes the ja tokenizer plug; `rulebook.py` stays where it is for now but is
    reached through the hook.
  - **Done when:** no `== "ja"` branch remains outside the ja domain (gate it with a grep test,
    allowing the registry); ja behaves identically in preview (furigana, popover, TTS respell
    verified by STT round-trip if audio touched); ko still boots and plays a garden lesson.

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
  - DOX restructure: a module `AGENTS.md` template documented; `wordhord/AGENTS.md` describes
    the module system as the architecture (not a plan); `docs/` updated where intent changed.
  - Distribution = folder drop-in: a short `modules/README.md` (what a module may touch, the
    manifest contract, versioning via the manifest, "delete the folder to uninstall").
  - Retire this plan: move it to `docs/history/PLAN-modules.md` with a closing log entry, and
    remove its exemption from `tests/test_dox.py`.
  - **Done when:** Aaron can (and does) delete a module folder of his choice and keeps using
    the app; full suite + e2e green; final commit message tells the story.

---

## Assumptions awaiting Aaron (executing sessions: do not resolve silently)

- **A1** — `basics_chat` stays **core** (same teacher persona as Chat, per the docs' "the
  relationship compounds"); the Beginner Wing *module* is garden + the 11 games + wing dashboard.
- **A2** — unlock thresholds: manifests declare defaults, `config.py` keeps a small override
  table so tuning stays in one file.
- **A3** — with lang-ja deleted, Japanese still works as a plain language: no furigana, no kanji
  popover rows, no Genesis. (The alternative — furigana stays core — means the module boundary
  leaks. Recommend accepting the degradation.)
- **A4** — module-owned tables are additive-only with their own version key; deleting a module
  leaves its tables dormant in the DB (data preserved for reinstall) rather than dropped.
- **A5** — `Session` and `Interest` tables are dropped in v8 (both have zero writers). `Memory`'s
  fate decided in Step 3 after the last writer moves.
- **A6** — distribution is a folder/zip drop-in, no package manager, no pip.

## Decision Log

- **2026-08-01 (planning session, Fable):** Plan created from the measured baseline. Ordering
  rationale: debt first because every later step would otherwise copy the debt into module
  boundaries; hard pilots (Reader, lang-ja) before mass migration because the core API is only
  proven by the modules that consume it — core-first was explicitly rejected (the unused
  `language.settings.modules` field is prior evidence of what guess-first produces).

## Session log

*(append entries here: date · step · what shipped · surprises · guidance for the next session)*
