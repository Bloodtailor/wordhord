# Wordhord — project rail

## Purpose

A local-first, open-source AI language-learning app. It keeps a per-word, per-skill, evidence-based
model of what the learner actually knows, and generates the classic study techniques fresh against
it. Japanese is fully built (every room, an authored Beginner Wing, its own kanji map and
rulebook); Korean adds an authored Hangul curriculum and nothing else; German and Spanish run the
core rooms off the shared prompt pack with no beginner content pack. Every language *generates*
against the shared pack — what differs is how much is **authored**, and a room with nothing for a
language says so (`prompts.pack_exists` is the gate). BYO API keys, MIT, single user, everything
on disk.

Product intent — the thesis, the pedagogy, the voice, the map — lives in [`docs/`](docs/). This
rail and its children own how the thing is built.

## Ownership

**Stack.** Python · FastAPI mounted in a **pywebview** window (`text_select=True`) · SQLite (WAL) ·
Jinja server-rendered pages + vanilla JS · DeepSeek / Gemini / ElevenLabs behind a thin adapter.
`run.bat` bootstraps a private venv and runs `python -m app.main`.

**Keys.** `.env` in this repo wins; the project-root `.env` one directory up is the fallback
(`config.ENV_SEARCH_PATHS`). `config.write_env_key` persists Settings edits back to the repo-local
file. A worktree checkout resolves `PROJECT_ROOT` to the worktrees dir, not the real project root —
copy `.env` in for live-key work and delete it after.

**Root-owned files.** `run.bat` · `requirements.txt` · `.env.example` · `.gitattributes` ·
`.gitignore` · `LICENSE` · `README.md` (the public quickstart, written for humans on GitHub) ·
`CLAUDE.md` (the DOX bootstrap pointer — points here, holds no rules) · `CONTRIBUTING.md` (the
same contract for human contributors: the five rules, the gate, the docs pass) · `SECURITY.md`
(the BYO-key threat model — the three provider hosts, what leaves the machine, what doesn't) ·
`.github/workflows/tests.yml` (CI: bare `pytest` on a Windows runner, no keys, no network) ·
`TOUR.md` (Aaron's taste-decision list) · `DECISIONS-BUILD.md` (append-only judgment log — a
deliberate exception to "no diary entries"; scars explain the invariants). The module-refactor
plan that used to live here as `PLAN.md` completed all ten steps on 2026-08-04 and is archived at
`docs/history/PLAN-modules.md`; **what comes next lives in [`docs/roadmap.md`](docs/roadmap.md)**
— Aaron's standing decisions (the move to eleven v3, the remaining authored-content surface), his
open questions (the furigana policy), and the queued small items. A session asked to "do the next
step" starts there now.

**Layers, and the law between them.**

```
app/main.py         FastAPI app factory + pywebview window; the composition
                    root — it mounts whatever rooms the registry discovers
                    and hands their unlock rules down to services/
app/audits.py       the V-* capability audits (V-4 gates the pitch room)
app/core/           the spine   — schema, evidence, beliefs. Imports nothing.
app/platform/       the ground  — the outside world (paid provider APIs, the
                                  spend meter), the static language registry,
                                  and the LanguageModule seam. Imports core.
app/engine/         content     — generation, the envelope, identity. Takes
                                  a context, hands back an envelope; never
                                  fetches or stores. Imports core+platform.
app/services/       capabilities— the behaviours rooms share, the only way
                                  to the spine's tables, and the side that
                                  gathers context and writes results down.
                                  Adds engine.
app/web/            delivery    — routes, templates, JS. Sits on top; rooms
                                  never import rooms, never name a spine
                                  table, and stay thin.
modules/<id>/       DROP-INS    — a room, or a language's own behaviour, or
                                  both, in a folder you can delete. Sits
                                  where a room sits. Nothing in app/ imports
                                  one; core finds them by name on disk, and
                                  a module may own its own tables (A4).
prompts/            versioned prompt artifacts, {lang}/ over shared/ — the
                    CORE set; a language's own pack ships in its module
data/               ALL runtime state, gitignored, portable
```

`tests/test_architecture_law.py` enforces all four laws. **The chain itself** — each layer may
import itself and everything below it, nothing above — over every file in `app/`, counting deferred
imports inside functions, because those are dependencies too. And over `app/web/routes/`: rooms
never import rooms, and rooms never name a spine table. A room may name its **own** activity table (the complete
allowlist is `OWN_TABLES`); everything else — lexicon, evidence, knowledge, content, cards, queues,
chat, profiles — is reached through `app/services/` (or `core/estimator.py` and `core/evidence.py`, where
the writes already live). That is what lets a room be lifted into its own module folder without dragging
the schema with it — and when the tables really are the module's, as Japanese's kanji map is, they
leave `app/core/models.py` altogether. And **the module law**: nothing in `app/` imports `modules/`, and no module imports
another module or a room — the two directions that would break "delete the folder and the app is fine".

## Local Contracts

### Engineering rules — binding (Aaron, 2026-08-02)

This is a portfolio project. The architecture is part of the work product, not scaffolding for it.
"It works" is not the bar.

1. **Architecture before code.** Before writing a fix, ask which layer owns it. If the right home
   doesn't exist yet, propose creating it — do not wedge the code where it happens to be reachable.
   A workaround that ships beats nothing only in an emergency, and this project has none.
2. **One chain, one door.** Request → **route** (thin: parse, resolve the language, call one
   service, shape the reply) → **service** (the behaviour, the transaction, the spine) → **engine**
   (produce validated content) → **platform** (the outside world) → **core** (schema, evidence,
   beliefs). Dependencies point one way only, and each outside system has exactly one door:
   every LLM / TTS / image call through `platform/providers.py`, every background job through
   `services/jobs.py`, every spine table through its owning service. Never open a second door —
   the whole point of a door is that you can put a guard on it (`@pay_once` lives on that one).
3. **500 lines, no exceptions.** Split before you reach it, not after — a file split under
   pressure gets split along the wrong seam. There is no grandfather list: the two files that were
   over the line when the rule landed (the wing games at 837 lines, the kanji service at 630) were
   split the same day, so nothing can point at them as precedent.
   `tests/test_hygiene.py` measures it.
4. **One concept per file.** When you add something, ask whether it is here because this is the
   concept's home, or because the file was already open. If describing a file needs the word "and",
   it is two files. Established pattern is not a reason on its own — say why the pattern is right
   here, or don't follow it.
5. **A spike is labelled a spike.** If a feature needs a large architectural change, stop and ask:
   make the change now, or ship a proof of concept? Either answer is fine. An unlabelled shortcut
   is not — a POC carries `# SPIKE:` at the top of the file saying what the real design is, and a
   line in `docs/roadmap.md`. Unlabelled shortcuts are how a portfolio project becomes spaghetti.

**And the rule that keeps these rules:** a rule without a gate is a wish. Every one of the above
that *can* be tested is (`tests/test_architecture_law.py` for the chain, `tests/test_hygiene.py`
for the ceiling). When you add a rule, add its test in the same commit.

### Invariants — if one of these is false, that is the bug

1. **The evidence log is the source of truth.** `knowledge_state` is a recomputable cache of it.
   `evidence.recompute(s, user, lang)` rebuilds all knowledge deterministically; a fixture asserts
   recompute == incremental.
2. **No raw target-language text.** Every generated string passes the envelope — tokens concatenate
   byte-exactly to the text. Broken lookup or furigana means a malformed envelope; find who stored
   it.
3. **Language is part of every learner key** — `knowledge_state`'s unique constraint, media paths,
   `app_state` suffixes, prompt resolution. Symbol ids repeat across languages by design
   (`config.SYMBOL_HIRA_BASE` / `SYMBOL_KATA_BASE`), so any language-less symbol query is a bug.
   It is also never *defaulted*: `services/languages.py` is the only file allowed to name a
   fallback language, and `tests/test_hygiene.py` fails the build over a hardcoded `"ja"`.
4. **Rooms never import rooms.** Shared logic goes to `app/services/`. When a room needs another
   room's constant, the constant was in the wrong place.
5. **Reveal is evidence, never a wall.** Suggestions never gate; navigation stays free; placement
   writes routing verdicts, never word-level evidence.
6. **Sessions are never held across LLM calls.** SQLite WAL + a long write transaction + a network
   call = deadlock. Pattern: read in one session → close it → call the model bare → write in a new
   one. `placement_items.ensure_items` is the reference implementation.
7. **Money is metered, visible, and never charged twice.** Every provider call records spend;
   audio degrades at the soft cap **with a banner**. Silent degradation is a bug — it has shipped
   twice. Every paid call in `platform/providers.py` carries `@pay_once`, which collapses
   duplicate identical calls — overlapping ones wait for the first, and one that lands within
   `SETTLED_GRACE_S` of an identical result is answered from it. That is what makes a
   double-click cost one generation instead of two. A new paid provider call without the
   decorator fails `tests/test_pay_once.py`. **A retry must therefore change its prompt** —
   see `envelope.generate_validated`, which numbers each correction attempt for this reason.
8. **Slow generation never runs inside `async def`.** A synchronous LLM chain in an async handler
   freezes the whole uvicorn event loop and the entire app goes unresponsive. Hand the work to
   `services/jobs.py` — `jobs.start(jobs.key(kind, user, lang, extra), work)` — and let the client
   poll `jobs.status`. It is single-flight, so a double-click cannot buy the same generation
   twice. `generators/eavesdrop.py`'s caller still runs synchronously — move it if it ever bites.

### Where state lives (all under `data/`, all gitignored, all portable)

| What | Where | Wiped by restart? | In archives? |
|---|---|---|---|
| Everything relational | `compendium.db` (SQLite WAL) | per-language rows only | learner tables yes |
| Generated pools/caches | `app_state` keys `wing_pool:{lang}`, `placement_items:{lang}`, `script_config:{lang}`, `game_rounds:*` | yes | no (regenerate) |
| Per-user-language state | `app_state` keys ending `:{user}:{lang}` | yes | yes |
| TTS audio | `content-cache/{lang}/*.mp3` | yes | no |
| Images | `content-cache/images/{lang}/*.png` | yes | no |
| Game SFX (shared chrome) | `content-cache/sfx/*.mp3` | no | no |
| Run archives | `archives/{lang}-{stamp}.json` | never | — |
| Whole-DB backups | `backups/compendium-*.db` | never | — |
| Dojo recordings | `recordings/` | no | no |

Client-side `localStorage` holds mic device, SFX mute, auto-read toggles, and toast dedupe.
Nothing important.

### Spend

`platform/spend.py` meters every provider call. `guard()` returns Allowed / Degraded / Halted:
soft cap degrades **audio to cache-only**, hard cap halts all paid calls. Caps live in
`config.SPEND_SOFT_CAP_USD` / `SPEND_HARD_CAP_USD`, are editable in Settings, and persist to
`.env` — **the running app must be restarted to pick up a new cap**. The meter resets monthly.
`spend_row` is insert-only on purpose (a read-modify-write meter raced across processes).

### Schema changes

Bump `config.SCHEMA_VERSION`, write `_migrate_vN` in `app/core/db.py`, auto-backup runs first.
Pattern: rename → `create_all` → copy → drop, and **drop the old indexes explicitly** (renamed
tables drag their indexes). Migrate against a *copy* of the real DB before touching the real one.

## Work Guidance

**Aaron's preferences, binding:**

- He curates; the app suggests. Suggestions are never gates, and nothing is hidden behind a grind.
- Honesty over flattery in all copy — no guilt, no streak pressure, no fake precision.
  `services/localization.py:voice_check` enforces the banned-word list and
  `tests/test_architecture_law.py` runs it over every English string.
- He publishes the repo. Agents never push and never commit unless asked.
- Confirm before rewriting durable docs; never hand over a first draft.

**Verify by playing it.** Route-200 checks and unit tests have repeatedly passed while rooms were
dead on screen. Drive the actual UI in the browser preview — click through the screens the change
touches.

**Never point a test run at the real database.** `config.DATA_DIR` is bound at import time, so
the repo-root `conftest.py` moves `WORDHORD_DATA` before any `app.*` import and asserts it worked. A test
that sets the variable in its own module body runs after conftest and is too late — that mistake
ran the migration chain against the live database once.

**Verify against a real-DB copy for anything touching spend, TTS, images, or LLM calls.** A scratch
DB has $0 spend and therefore never reproduces cap degradation — this has burned two sessions.
Copy `data/compendium.db` to a scratch dir and launch with `WORDHORD_DATA`,
`WORDHORD_SOFT_CAP`/`WORDHORD_HARD_CAP` raised, and `WORDHORD_PORT` set if another session holds
8765. Never point a test run at the live database.

**Known verification traps.**
- `requestAnimationFrame` is fully suspended in a hidden document, and the preview pane runs
  hidden. Time-based logic must be driven by `timeupdate` (~4 Hz even when hidden); treat rAF as
  cosmetic only.
- Generation caches (`game_rounds:*`, pools) will serve pre-change data and make a broken pipeline
  look like it worked. Clear or bypass the key when testing a generator change.
- Generation errors are swallowed as graceful degradation across this codebase. Empty output is
  the normal symptom of a hard failure — check the actual exception before believing "it just
  returned nothing."

**Concurrent sessions** use git worktrees (`git worktree list` before assuming master is free).
Close them out with commit → merge → **run the full suite** → remove. Conflict-free merges are not
correct merges; both bugs found in the last consolidation were invisible in the diffs.

## Verification

```bash
pytest
```

Bare — `pytest.ini` sets `testpaths = tests modules`, so each drop-in module's own tests run with
the core suite. Green suite plus pyflakes-clean is the gate for every change. `tests/e2e_synthetic.py` runs two
scripted students against a fresh DB and is run manually after engine or prompt changes. When you
fix a bug, ask which gate would have caught it and add that gate — that is why
`tests/test_hygiene.py` and `tests/test_dox.py` exist.

## Child DOX Index

- [`app/core/AGENTS.md`](app/core/AGENTS.md) — schema, migrations, the evidence log, the belief
  estimator, every tunable knob.
- [`app/platform/AGENTS.md`](app/platform/AGENTS.md) — the provider gateway, the spend meter, and
  the static language registry. The one door to every external API.
- [`app/engine/AGENTS.md`](app/engine/AGENTS.md) — the envelope contract, the rulebook, identity
  resolution, local-first annotation, chat two-pass, the set generators.
- [`app/services/AGENTS.md`](app/services/AGENTS.md) — providers, spend, TTS, word selection,
  the living documents, media, kanji, archive/restore, scheduler.
- [`app/web/AGENTS.md`](app/web/AGENTS.md) — page rendering, templates, the JS contracts. Owns
  `routes/` as a child.
- [`prompts/AGENTS.md`](prompts/AGENTS.md) — the prompt artifacts and the shared-fallback layer
  that *is* multi-language support.
- [`tests/AGENTS.md`](tests/AGENTS.md) — what each gate protects and how to add one.
- [`modules/AGENTS.md`](modules/AGENTS.md) — the drop-in modules: the anatomy, the deletion
  contract, and the seams core carries for them.
- [`docs/AGENTS.md`](docs/AGENTS.md) — the narrative docs: intent, pedagogy, voice, measurements,
  history. Explicitly not contracts.

Root-owned and deliberately without a child rail: `app/main.py`, `app/audits.py`, `data/`,
`conftest.py`, `pytest.ini`, and the root files listed under Ownership.
