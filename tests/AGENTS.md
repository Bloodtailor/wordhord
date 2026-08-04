# tests — the contract, executable

## Purpose

The suite is where this project's rules actually live. Prose can drift; a red test cannot. Every
gate here exists because the defect it catches already shipped once.

## Ownership

| File | Protects |
|---|---|
| `test_architecture_law.py` | The layer chain (core → platform → engine → services → web, deferred imports counted). Rooms never import rooms; rooms never reach past `services/` into spine ORM tables. `OWN_TABLES` is the complete list of SPINE tables a room may name — anything else fails, attribute access (`models.Lexeme`) counts as naming it, and a companion test fails if an allowlisted table stops being used. A module's OWN tables are not on it and never need to be: they are declared in its `models.py`, not in `app/core/models.py`, so this check cannot see them. A module may reach several packages deep, so what the relative-import check forbids is dots that CLIMB OUT of the module folder. **The module law**: nothing in `app/` imports `modules/`, and no module imports another module or a room — the two directions that would break "delete the folder and the app is fine". Also runs `voice_check` over every English string — banned copy is a failing test, not a review note. |
| `test_spine_services.py` | The promises the rooms now rely on instead of their own queries: transcript reads come back oldest-first, a new card is actually due, the component deck is counted and served alike, an archived run is never the active profile, flagged content leaves every listing, and primary vs commonest sense are different questions. Each one was a live defect found while migrating a room off the ORM. |
| `test_engine_is_pure.py` | The engine speaks; it does not run the app. No engine file opens a database session (three named exceptions, each with its reason), the context types are frozen plain data so a generator cannot go fetching, a default context still produces a working prompt, the director line says it is only a suggestion, and the register ladder descends at once but climbs slowly. |
| `test_pages_render.py` | Every page a learner can open actually renders. It exists because a refactor broke `render.py` and **every page returned 500 with the whole unit suite green** — the mirror image of the route-200 lesson. Paths come from the manifests, so a new room is covered the day it is declared. |
| `test_stage1_spine.py` | The envelope (concat-exact), the evidence bus, and `recompute == incremental`. |
| `test_estimator_gates.py` | The mastery gates: exposure excluded from the days gate, fast-track expiry, the Black Book cap. |
| `test_hygiene.py` | pyflakes-clean over `app/`, `tests/` and `modules/`; the `append(...).style` JS footgun that killed nine rooms at once; hardcoded `"ja"` language defaults, bare or wrapped — `Form("ja")` hid in two Dojo handlers through the whole Step 1 sweep because the pattern only looked for a bare literal (`services/languages.py` is the only place allowed a fallback); the **500-line ceiling**, which has no grandfather list — the two files that were over it when it landed were split the same day; and **no language special-cased outside its own domain**, which catches *branching* on a language (naming one is fine — the registry keys by code). `JA_DOMAIN` is **empty**: the two files on it went into `modules/lang-ja/` in Step 8, and a new entry means a hook was not designed. And **no file names another language's evidence channel** — a room writes the sense, the registry names the channel, and a companion test asserts every language names one for every sense that `CHANNEL_SKILLS` can map. |
| `test_dox.py` | The `AGENTS.md` hierarchy: index integrity, coverage, and — the important one — that paths, symbols, and the schema version named in any doc still exist. Declared archives (`DECISIONS-BUILD.md`, `docs/history/`) are exempt. |
| `test_modules.py` | The module contract: every room declares a complete `MANIFEST`, ids are unique, no route module is undeclared, the **real** unlock thresholds are the shipped ones, `DEV_UNLOCK_ALL` works both ways — and deleting a room (a file in `routes/`, or a whole folder in `modules/`) removes it from the manifests, the thresholds, Home's tree and the scheduler's buffers with nothing left dangling. The without-the-module case drives the **real app** and asserts no page still links to it; that is what found the Daily Set's literal `/reader`. The deletion cases run over **every** module, parametrized, and the folder name is deliberately not the room id (`listening/` serves `extensive_listening`) so a check that assumed they matched would pass while proving nothing. The case hides the folder from discovery rather than copying `modules/` — a copy is imported under a second dotted name and declares the module's tables twice, which SQLAlchemy refuses and a real install can never do. |
| `test_module_seams.py` | The machinery that lets a module be a folder: templates by plain name with core searched first, module static inside the cache-buster, module prompts loading and never shadowed at the same tier while a `{lang}/` pack still beats `shared/`, a module's `client.js` reaching every page, and **its tables being created by the module and not by core** (A4). Split out of `test_modules.py` when that file hit the 500-line ceiling — declaration and deletion are one concept, the seams under them are another. |
| `test_language_modules.py` | The LanguageModule seam, both halves: ja still behaves exactly as it did, and a language with no module degrades instead of breaking (the LLM annotates, the voice reads the text as written, an unmeasurable unlock gate stays shut). Includes the gate for a real miss — the seam landed with nothing wiring the provider outside `create_app`, and seventeen Japanese tests started reporting themselves as "sudachipy not installed". |
| `test_profile_archive.py` | Archive & restart, which touches **every** learner table at once and had no test at all until Step 9's batch ③ — the machinery most likely to be quietly broken by a table moving house, which is exactly what that batch did to four of them. The case that matters is the round trip on a table with CHILD rows: a restored parent gets a new primary key, and entries restored against the old one silently orphan a learner's whole goldlist. |
| `test_pay_once.py` | Never being charged twice for one generation: duplicate calls collapse whether they overlap or land back-to-back, regenerating still works, failures aren't held — and **every paid provider call carries the decorator**, which is the gate that keeps it fixed. |
| `test_jobs.py` | The background-job service: the key scheme carries the language, single-flight stops a double-click buying two generations, and a worker's exception reaches the poll state. |
| `test_local_annotate.py` | The local-first annotation path and its fallback. |
| `test_drill_sets.py` | The four set generators, fully network-patched. |
| `test_tts_respell.py` · `test_mine_phrase.py` · `test_learnlist_facts.py` · `test_lesson_audio.py` | Their named features. |
| `e2e_synthetic.py` | Two scripted students driven through the whole ladder on a fresh database. **Run manually** — `pytest` does not collect it. |
| `modules/*/tests/` | Each module's own, deleted with its folder: `lang-ja` carries the ja-0.1 rulebook rules, the tokenizer's concat-exactness, the respell, the kana lists, and Kanji Genesis. They import the module by name (`importlib.import_module("modules.lang-ja.hooks")`) because the folder name is not an identifier. |
| repo-root `conftest.py` | Shared fixtures — **and the data-directory move that keeps the suite off the real database.** It sits at the root, not here, so `modules/*/tests/` inherit the same guarantee. It also does the composition root's two module wirings at import time — the language provider, and importing each module's `models.py` so its tables are in the `db_session` fixture's metadata. Read its docstring before adding anything above those lines. |

## Local Contracts

- **No test touches the real database or the network**, and the ordering is what enforces it.
  `config.DATA_DIR` is bound when `app.core.config` is first imported, so `conftest.py` moves
  `WORDHORD_DATA` to a temp dir **on its first two lines, before any `app.*` import** — a test
  module that sets the variable in its own body is already too late, because conftest is imported
  first. That exact mistake ran `init_db()` against the sponsor's real database once; a
  session-scoped autouse fixture now asserts `DATA_DIR` is never the repo's `data/` and fails the
  whole run rather than write a row. A fixture that claims "no network" must also patch *every*
  module that could open a session — one that missed `wing_pool` would have hit the real DB and
  then a real LLM.
- **Every fix adds the gate that would have caught it.** That is the whole reason this folder is
  the contract rather than documentation of it.
- **New test files must be pyflakes-clean** — `test_hygiene.py` runs pyflakes over `tests/` too, so
  a sloppy test fails the suite globally.

## Work Guidance

```bash
pytest
```

Bare, not `pytest tests/` — `pytest.ini` sets `testpaths = tests modules`, so the run covers each
module's own tests too. Run it before every commit, and always after a multi-branch merge —
conflict-free is not the same as correct. Run `python tests/e2e_synthetic.py` after engine or
prompt changes; the unit suite has missed real breakage there twice.

When a gate is hard to write, ask whether the design is wrong. The room-imports-room law is easy to
test because the layering is real.

## Verification

The suite verifies itself. A green run plus pyflakes-clean is the gate.

## Child DOX Index

No children.
