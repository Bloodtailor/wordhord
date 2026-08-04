# app/core — the spine

## Purpose

The schema, the database, the append-only evidence log, the belief model, and every tunable knob.
Everything else in the app is a view over what lives here.

## Ownership

| File | Owns |
|---|---|
| `config.py` | **Every** tunable: paths, provider models, price table, spend caps, `SIGNAL_WEIGHTS`, mastery gates, register knobs, symbol id bases, `DEV_UNLOCK_ALL`. Also `write_env_key`. Unlock thresholds are **not** here — each room states its own in its `MANIFEST` — and the wing's knobs (its games table, `GRADUATION`, lesson sizes) live in `modules/beginner-wing/` with the rooms that read them. |
| `models.py` | The SQLAlchemy schema — 31 tables, one portable `data/compendium.db`. |
| `db.py` | Engine, `session_scope`, `init_db`, the `_migrate_vN` chain, staged backup restore, and `get_state`/`set_state` over the `app_state` KV table. |
| `estimator.py` | Beta-belief knowledge model: `p_known`, `apply_signal`, `derive_item_status`, `familiar_plus_count`, `mastered_count`. Plus the knowledge **reads** the rooms use — `item_ids_with_status`, `seen_item_ids`, `status_counts`, `states`, `browse` — so no room selects from `knowledge_state` itself. (CEFR is graded by the LLM into the learning profile — the old counting estimate went in v8.) |
| `evidence.py` | The evidence bus: `post`, `refresh_item_status`, `recompute`, `explain`. Also the **reads**, because the log is the truth and the rooms have real questions for it: `total_count`, `for_item_type`, `all_for`, `daily_counts` (Home's heat map), `distinct_items_since`, `last_ts` (the welcome-back line), `fail_tallies` (the Black Book's leech query — failures across distinct *days*, so one bad evening is not a leech). |

**Imports nothing from `app/engine/`, `app/services/`, or `app/web/`.** Ever.

## Local Contracts

### Design test

Every activity must be able to read what it needs and write its evidence using these tables alone.
If an activity can't, the schema is wrong — not the activity.

**But a room never touches the tables.** Rooms reach `app/core/models.py` only for their own activity
table; the spine is read through `app/services/` (or through `estimator`/`evidence` for knowledge
and the log, which is where the writes already live). `tests/test_architecture_law.py` enforces it.
When a room needs a new question answered, add the function here or in the owning service — the
answer is then the same everywhere, which is how four copies of "the first sense of this word"
stopped meaning two different things.

### Who owns which table

`models.CORE_TABLES` is a snapshot of the tables **this file** declares, taken while its own body
runs, and `db.create_core_tables()` creates exactly those. A drop-in module may declare tables of
its own on the same `Base` — it has to, so they can carry real foreign keys into the spine — and
creates them itself through its `ensure_tables()`, with its own version key in `app_state`
(`module_schema:<id>`). Aaron, A4.

So **core's `SCHEMA_VERSION` does not cover module tables.** `kanji`, `component` and
`lexeme_kanji` were core's until Step 8 and are `modules/lang-ja/models.py`'s now; deleting that
folder leaves them in the database, dormant, with every row. `_migrate_v5` and `_migrate_v7` still
add columns to them because that is core's own upgrade history for every database written before
the split — both skip a database that never had the table.

Nothing can register a table ahead of the snapshot: a module's `models.py` must import `Base` from
here, and importing runs this file to the end first.

### Identity and knowledge

- **Lexeme identity** = (language, lemma, pos_class, disambiguator), where the disambiguator is
  `lemma_reading` for ja and a homograph index elsewhere. Unique constraint on
  (`language`, `lemma`, `pos_class`, `lemma_reading`).
- **`surface_map` is many-to-many by design** — unique on (language, surface, reading, lexeme_id).
  Kana homophones legitimately map one (surface, reading) pair to several lexemes; the memo stores
  the verified candidate set and each occurrence picks from it.
- **`sense` is accretive.** New senses append when arbitration says "not the same meaning."
- **A channel is named by the LANGUAGE, never by the room.** A room records the *sense* in which
  the learner met the item — `read` (in context), `read_alone`, `hear`, `produce` — and
  `platform/language_registry.channel(lang, sense)` says what that channel is called: ja reads a
  word as `read_kanji_ctx`, ko as `read_hangul`, de/es as `read`. Ten core call sites used to write
  `read_kanji_ctx` outright and one wing game wrote `read` against Japanese; nothing computed a
  wrong number, because `estimator.CHANNEL_SKILLS` maps every name to a skill — which is why it
  needed a gate (`tests/test_hygiene.py`) rather than a bug report.
- **`knowledge_state` is unique on (user, language, item_type, item_id, channel).** `language` is
  load-bearing — symbol ids repeat across languages by design. Omitting it let Korean garden
  practice overwrite the Japanese kana rows (fixed in v4).
- **`evidence` is append-only and is the truth.** Every other belief is a view. Signals and their
  Beta increments live in `config.SIGNAL_WEIGHTS`; `evidence.recompute(s, user, lang)` rebuilds
  everything deterministically and is the universal healer for wrong-looking counts.

### Mastery gates

`familiar` = P(known) ≥ `FAMILIAR_P` with ≥ `FAMILIAR_MIN_OBS` observations. `mastered`
additionally needs evidence across `MASTERY_DISTINCT_DAYS` distinct days and at least one
production-leg positive (`MASTERY_NEEDS_PRODUCE`). Three rules keep it honest:

- **`exposure` is excluded from the days gate** (`estimator.DAYS_GATE_SIGNALS`). Being shown a word
  on three days is not knowing it.
- **The D2 calibration fast-track expires** at `CALIBRATION_EVIDENCE_CAP` and self-heals
  `Profile.calibrating`. Nothing else ever unset that flag.
- **An unstruck Black Book word caps at `familiar`.** Striking it lifts the cap.

### app_state keys

A small `key → JSON` store. The `:{lang}` and `:{user}:{lang}` suffixes carry the isolation
required by invariant 3.

| Key pattern | Holds |
|---|---|
| `student_facts:{user}:{lang}` | the living student-facts document |
| `learning_profile:{user}:{lang}` | the living learning-profile document, plus skill grades |
| `ask_log:{user}:{lang}` | ask-teacher Q&A history (cap 100), feeds the profile |
| `wing_pool:{lang}` · `placement_items:{lang}` · `script_config:{lang}` | the wing pool's import cache (fingerprinted against the authored file), placement's generate-once items, and legacy pre-authored curricula |
| `game_rounds:{kind}:{lang}` · `drill_active:{gen_kind}:{lang}:{user}` | round state · active-set persistence |
| `reader_canon:{lang}` | the Canon Shelf blob |
| `weather:{user}:{lang}` · `tl_def:{lang}:{lexeme_id}` | weather answers · cached target-language definitions |
| `hoard_portrait:{user}:{lang}` | the generated hoard portrait |
| `job:{kind}:{user}:{lang}[:{extra}]` | poll state for background generators, written only by `services/jobs.py` |
| `audit_v4` · `unlocks_seen:{user}:{lang}` | pitch-accent audit result · unlock-celebration dedupe |

### Gotchas that have already cost a session

- **JSON columns need `flag_modified`.** SQLAlchemy skips the UPDATE when a mutated object compares
  equal to its loaded value. Any in-place mutation of a JSON column must flag it.
- **Renamed tables drag their indexes.** Drop them explicitly inside a migration or `create_all`
  collides.
- **Never hold a session across an LLM call** (rail invariant 6).

## Work Guidance

Schema change procedure: bump `config.SCHEMA_VERSION`, add `_migrate_vN`, run it against a **copy**
of the real database first. Current version is **9** (v4 put `language` in the `knowledge_state`
key; v5 added the kanji reading/story columns (to what are now module tables); v6 added `content.story_id` for reader chapter
chaining; v7 added `component.parts` and `kanji.split_version` for hierarchical kanji components,
where `split_version = 0` means legacy-flat and forces one regeneration on next touch; v8 dropped
the `session` and `interest` tables, which nothing ever wrote, and rebuilt `memory` and `evidence`
without their foreign keys into `session`; **v9 is a data repair, not a schema change** — it heals
cards saved with a NULL `due`, which every due query silently skipped, so the card was kept and
could never come up).

**A migration may repair data, not just shape.** v9 is the precedent: the defect was in code that
has since been fixed, but the rows it wrote are still wrong, and a one-off script the sponsor has
to remember to run is not a fix. The chain already auto-backs up and runs exactly once, so it is
the right place — provided the repair is idempotent and stated in one sentence in its docstring.

**`memory` is legacy and read-only.** It holds real learner history (facts, interests, jokes,
summaries), seeds the student-facts document, and stays editable in the Atlas — but nothing writes
new rows: facts go to the living documents. Kept rather than dropped in v8 precisely because the
rows are real. Do not resurrect it as a write target.

New tunables go in `config.py`, never inline in a room or service — that is also how two rooms
share a fact without importing each other.

## Verification

`tests/test_stage1_spine.py` (envelope, evidence, recompute == incremental) and
`tests/test_estimator_gates.py` (the mastery gates above). Run `pytest tests/`.

## Child DOX Index

No children. `app/core/` is flat and owns all five modules directly.
