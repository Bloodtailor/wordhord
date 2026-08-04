# modules — the drop-ins

## Purpose

Every activity that is not the core of the app lives here as a folder you can delete. Core is Home,
Chat, Basics Chat, Flashcards, the Black Book, the Atlas and Word Services, plus the platform
plumbing; everything else is a module. Delete a folder and the app still boots, Home shows no tile
for it, no link points at it, and nothing 500s — `tests/test_modules.py` is the gate.

This is the shipped architecture — the refactor that built it is archived at
`docs/history/PLAN-modules.md`, and what comes next is [`docs/roadmap.md`](../docs/roadmap.md).

## Ownership

| Path | What it is | Status |
|---|---|---|
| `beginner-wing/` | The playroom: Script Garden + the 11 games + Home's Basics view. Framework only — content is authored per language (its `AUTHORING.md` is the brief). Has its own rail. | Live |
| `reader/` | The Reader — the pilot **room** module. Has its own rail. | Live |
| `lang-ja/` | Japanese — the pilot **language** module: the hooks, the rulebook, the kanji tables, AND the Kanji Genesis room. Has its own rail. | Live |
| `lang-ko/` | Korean — a language module that is **content alone**: the authored Hangul curriculum, no hooks, no room. Has its own rail. | Live |
| `listening/` | Extensive Listening — two-voice episodes for gist. Has its own rail. | Live |
| `pimsleur/` | Audio Sessions — graduated-recall audio lessons. Has its own rail. | Live |
| `eavesdropper/` | The Eavesdropping Machine — the reveal ladder. Has its own rail. | Live |
| `dojo/` | The Shadowing Dojo — the app's only speaking evidence. Has its own rail. | Live |
| `journal/` | The Journal — write your day, one teacher reply. Has its own rail. | Live |
| `islands/` | Language Islands — personal scripts, watched for in real use. Has its own rail. | Live |
| `roleplay/` | Roleplay — scenes against a stranger. Has its own rail. | Live |
| `bidirectional/` | Translation both ways. No table of its own. Has its own rail. | Live |
| `goldlist/` | The Goldlist — anti-SRS distillation. Has its own rail. | Live |
| `drills/` | Cloze · Reorder · Spot the Stranger · Advice Line — four rooms, one folder. Has its own rail. | Live |
| `daily_set/` | The Daily Set — a composer, not a room. Has its own rail. | Live |
| `pitch/` | Pitch Focus — hidden behind its own data gate. Has its own rail. | Live |

### Two kinds of module

A **room module** serves screens: `kind: "room"`, a manifest with a tile and an unlock, a
`router.py`. A **language module** serves one language's behaviour: `kind: "language"` plus
`language: "<code>"`, a `hooks.py`, and no room of its own — the language declaration never
appears in the registry's room list, and `app/main.py` hands the module's `hooks.py` to
`app/platform/language_modules.py` at the composition root.

**One folder can be both**, and `lang-ja` is: its `manifest.py` declares a LIST — the language,
and Kanji Genesis, which is a room like any other that only Japanese can have.

### Module anatomy

```
modules/<id>/                 the folder name IS the module id
  manifest.py    MANIFEST — the ONLY required file. id, title, emoji, href,
                 kind ("room"|"language"), wing, unlock, home, optional gate.
                 A language manifest needs only id, kind, language, title.
                 A LIST when the folder declares more than one thing.
  router.py      the FastAPI `router`. Optional: a pure language module
                 has none.
  hooks.py       language modules: the LanguageModule implementation
  models.py      optional: the module's own tables + `ensure_tables()`
  buffers.py     optional: pre-generation the scheduler keeps full —
                 BUFFERS = [(kind, target, fill)]. The scheduler owns the
                 count check and the spend guard; the module only says
                 what to make. Deleted folder → no buffer → no spend.
  templates/     Jinja, found by plain name through render.py's ChoiceLoader
  static/        JS/CSS, served at /modules/<id>/static, versioned by the
                 same ?v= cache-buster as core static. `client.js` and
                 `client.css` are special: base.html loads them on EVERY
                 page, which is how a module adds to a shared surface.
  prompts/       laid out like prompts/ — {lang}/ then shared/
  content/       the module's own seed data
  tests/         collected by a bare `pytest` (pytest.ini: testpaths)
  AGENTS.md      the module's rail
```

Anything else the module needs is its own business — the Reader keeps `canon.py` and `shelf.py`
beside its router, which is where its behaviour lives.

## Local Contracts

- **Nothing in `app/` imports a module.** Discovery is by name off the filesystem
  (`registry._module_sources`, `render.py`'s template and static globs, `prompts.roots`), so no
  core file has a module in its import graph. That is what makes deletion safe, and
  `tests/test_architecture_law.py` fails if it is ever untrue.
- **A module never imports another module, and never imports `app/web/routes/`.** "Rooms never
  import rooms" does not weaken because a room moved into a folder. Shared behaviour belongs in
  `app/services/`.
- **A module reaches the spine through services**, exactly as a core room does. `OWN_TABLES` in
  `tests/test_architecture_law.py` is the complete list of tables it may name.
- **A room declared inside a language module belongs to that language.** The registry stamps it
  from the folder's own language declaration, and `services/unlocks.py` leaves it out entirely for
  a learner studying something else — **absent, not locked**, the same answer an uninstalled module
  gets. A Korean learner is not offered a Kanji Genesis tile that opens onto "switch to 日本語".
  The room says nothing about this; there is nothing to keep in step.
- **The module owns its unlock threshold** (Aaron, A2). A threshold is what the activity needs to
  work, not a reward — so it is declared in `manifest.py` and nowhere else. A precondition core
  cannot measure (ja's `kanji_bearing`) is named by the room and answered by the language module's
  `unlock_gates` hook; core neither knows nor cares what it means.
- **Core never asks "is this Japanese?".** It asks the active language's module for a hook and
  falls back when there isn't one — and **every absence has a documented fallback** (A3). When a
  leak site fits no existing hook, **add the hook to core**; never leave a special case behind.
  `app/platform/language_modules.py` is the protocol and the list of fallbacks.
- **A module owns its tables** (A4), declared in `models.py` on core's `Base` and created only by
  its own `ensure_tables()`. `init_db` creates `models.CORE_TABLES` and nothing else, so core's
  schema version never silently covers a module's schema. Deleting the folder leaves the tables
  dormant with their rows, so reinstalling keeps the data.
- **A module ADDS prompts; it never shadows a core one at the same tier.** Core is searched first
  within a tier, so a module prompt at the same tier-and-task path would silently never load, and
  that is a failing test. Across tiers is different and intended: `{lang}/` beats `shared/`
  wherever either lives, which is how a language module ships its language's pack.
- **A module adds templates; core is searched first**, so `base.html` cannot be shadowed either.
- **A module adds to a shared surface through a seam, never by patching core.** `static/client.js`
  is loaded on every page and registers what it draws — lang-ja's registers the popover's Kanji
  Genesis view against the section id its own `popover_sections` hook offers. Core renders the
  sections the server sends and knows none of them by name.
- **Module static must stay inside the cache-buster scan.** WebView2 caches hard; a module left out
  of `render.STATIC_VERSION` ships its fixes into a cache that never expires. The scan already
  globs `modules/*/static`, and a test asserts it.
- **The whole app's rules still apply**: pyflakes-clean, the 500-line ceiling, no
  `append(...).style`, no hardcoded `"ja"`, slow generation through `services/jobs.py`.
  `tests/test_hygiene.py` runs over `modules/` too.

## Work Guidance

Adding a module: create the folder, write `manifest.py`, and that is the declaration — nothing
lists modules. Give it an `AGENTS.md` and add it to the Child DOX Index below. Prove the deletion
case before calling it done: `tests/test_modules.py` builds the app with the folder removed and
asserts no page links to it.

Uninstalling is deleting the folder (Aaron, A6 — no package manager). Module-owned tables are
additive-only and stay dormant in the database, so reinstalling keeps the data (A4).

## Verification

```bash
pytest
```

Bare, so each module's own `tests/` run too. Then play the module's rooms in the browser preview
against a copy of the real database — route-200s have repeatedly lied in this codebase.

## Child DOX Index

- [`beginner-wing/AGENTS.md`](beginner-wing/AGENTS.md) — the playroom: the Garden, the 11 games,
  the Basics view, and the authored-content contract.
- [`reader/AGENTS.md`](reader/AGENTS.md) — the Reader: canon shelf, chapter chains, karaoke.
- [`lang-ja/AGENTS.md`](lang-ja/AGENTS.md) — Japanese: the hooks, the ja-0.1 rulebook, the kanji
  tables and map, and Kanji Genesis.
- [`lang-ko/AGENTS.md`](lang-ko/AGENTS.md) — Korean: the authored Hangul curriculum; the module
  that is content alone.
- [`listening/AGENTS.md`](listening/AGENTS.md) — Extensive Listening: two voices, four questions.
- [`pimsleur/AGENTS.md`](pimsleur/AGENTS.md) — Audio Sessions: the L1-narrator exception, two jobs.
- [`eavesdropper/AGENTS.md`](eavesdropper/AGENTS.md) — the reveal ladder and the decoder codex.
- [`dojo/AGENTS.md`](dojo/AGENTS.md) — shadowing, V-3 live, and the authored setup lines.
- [`journal/AGENTS.md`](journal/AGENTS.md) — one reply per entry, and the private toggle.
- [`islands/AGENTS.md`](islands/AGENTS.md) — personal scripts and live-use detection.
- [`roleplay/AGENTS.md`](roleplay/AGENTS.md) — a stranger with a patience dial.
- [`bidirectional/AGENTS.md`](bidirectional/AGENTS.md) — the Birkenbihl loop; the module with no
  table at all.
- [`goldlist/AGENTS.md`](goldlist/AGENTS.md) — distillation, and the app's only child table.
- [`drills/AGENTS.md`](drills/AGENTS.md) — four rooms from one manifest list.
- [`daily_set/AGENTS.md`](daily_set/AGENTS.md) — the composer, and the dead-link guard.
- [`pitch/AGENTS.md`](pitch/AGENTS.md) — a room that declares its own data gate and stays shut.
