# Wordhord — Architecture & Repair Manual

Written for whoever opens this repo at midnight because something broke.
Map first, invariants second, then the playbook of every real incident so
far and how it was found.

## The map

```
run.bat                 venv bootstrap → python -m app.main
app/main.py             FastAPI app factory + pywebview window (text_select=True!)
│
├── app/core/           the spine — no imports from services/ or web/
│   ├── config.py       EVERY tunable knob: caps, thresholds, models, paths.
│   │                   write_env_key() persists settings to .env.
│   ├── models.py       schema (versioned by config.SCHEMA_VERSION). One DB: data/compendium.db
│   ├── db.py           engine, session_scope, migrations, staged backup restore,
│   │                   get_state/set_state (the app_state key-value table)
│   ├── estimator.py    Beta-belief knowledge model. get_or_create_ks keys on
│   │                   (user, LANGUAGE, item_type, item_id, channel) — language
│   │                   is load-bearing, symbol ids repeat across languages.
│   └── evidence.py     the append-only evidence log + incremental belief updates.
│                       recompute(s, user, lang) rebuilds ALL knowledge from the
│                       log — the universal healer.
│
├── app/engine/         content machinery — imports core only
│   ├── prompts.py      loads prompts/{lang}/{task}.md, falls back to
│   │                   prompts/shared/ (this fallback IS multi-language support).
│   │                   Auto-fills LANGUAGE_NAME / READING_HELP vars.
│   ├── envelope.py     the no-raw-text law: validate → concat-exact → canonicalize.
│   │                   generate_validated() = bounded retry loop with feedback.
│   ├── rulebook.py     ja conventions enforced in code (readings, function words,
│   │                   rule 11: digits may read katakana). Mirrors prompts/ja/_rulebook.md.
│   ├── twopass.py      chat pass-2: annotate teacher turns (envelope+chips) and
│   │                   student replies (produce credit + the rewrite card).
│   ├── localtok.py     local (non-LLM) tokenization: ja via SudachiPy, spaced
│   │                   Latin scripts via regex; ko reports unavailable.
│   ├── annotate.py     local-first annotation: tokenize offline, match tokens
│   │                   against SurfaceMap/Lexeme (read-only identity steps 1–2),
│   │                   ONE small LLM call for only the unmatched tokens —
│   │                   zero LLM calls when everything is already in the hoard.
│   └── identity.py     token → lexeme resolution (senses accrete, near-misses split).
│
├── app/services/       shared capabilities — import core + engine, never web
│   ├── languages.py    registry (ja/ko/de/es), active_language on user.settings,
│   │                   per-script target-language detection
│   ├── script_service.py  garden curricula: ja hand-built (ids 1000/1100 stable),
│   │                   others generated once → app_state script_config:{lang}
│   ├── profile_archive.py restart/restore: exports every learner table (found by
│   │                   inspection: any model with user+language columns) to
│   │                   data/archives/, wipes, reimports. purge_generated_caches
│   │                   is RESTART-only (restores keep caches).
│   ├── providers.py    DeepSeek (text/JSON/SSE), Gemini (referee/vision/images),
│   │                   ElevenLabs (TTS/timestamps/STT/SFX/voices). Every call
│   │                   reports to the spend meter.
│   ├── spend.py        self-metering; guard() gates paid calls. Soft cap degrades
│   │                   AUDIO to cache-only; hard cap halts paid calls.
│   ├── tts_cache.py    content-hash audio cache; native-voice resolution (V-7:
│   │                   no English voice ever speaks the target language)
│   ├── frontier.py     THE word selector; learn_list() ranks deliberate
│   │                   claims (Black Book > flashcard > queue) ahead of
│   │                   words merely encountered — every generating mode
│   │                   leads with them
│   ├── memories.py     the student-facts document: ONE editable text in
│   │                   app_state (student_facts:{user}:{lang}), rewritten
│   │                   by an LLM pass every FACTS_UPDATE_EVERY chat
│   │                   messages (fills FACTS_CONTEXT_FILL of the model
│   │                   window with conversation). dossier() feeds it to
│   │                   converse; gen_reader flavors originals with it.
│   │                   A learning-profile sibling doc (learning_profile:
│   │                   {user}:{lang}) tracks struggles/focus from chat.
│   ├── media.py        generated images (per-language dirs!) + SFX palette +
│   │                   purge_language_media
│   ├── wing_pool.py    beginner word pool per language (generate-once)
│   ├── placement_items.py  P1 from script config; P2–P5 generated per language
│   ├── frontier.py / fsrs_adapter.py / content_pool.py / scheduler.py
│   ├── unlocks.py      thresholds from config; suggestions are never gates
│   └── celebrations.py one queue; rooms enqueue, Home fires, toasts mirror
│
└── app/web/
    ├── render.py       Jinja env + nav + ACTIVE-LANGUAGE RESOLUTION for every
    │                   page + static cache-buster (?v=mtime — WebView2 caches
    │                   hard; without this, users run last week's JS)
    ├── routes/         one file per room. LAW: rooms import services/engine/core,
    │                   NEVER each other (tests/test_architecture_law.py enforces)
    ├── templates/      Jinja; base.html = shell (sidebar, language switcher,
    │                   toasts, help ?, health banner)
    └── static/         word_services.js (THE popover/envelope renderer),
                        chat.js, games.js, ui.js (toasts/help/SFX), app.css
```

## Where state lives (all under `data/`, all portable, all gitignored)

| What | Where | Wiped by restart? | In archives? |
|---|---|---|---|
| Everything relational | `compendium.db` (SQLite WAL) | per-language rows only | learner tables yes |
| Generated pools/caches | `app_state` table keys: `wing_pool:{lang}`, `placement_items:{lang}`, `script_config:{lang}`, `game_rounds:*` | yes | no (regenerate) |
| Per-user-language state | `app_state` keys ending `:{user}:{lang}` | yes | yes |
| TTS audio | `content-cache/{lang}/*.mp3` | yes | no |
| Images | `content-cache/images/{lang}/*.png` | yes | no |
| Game SFX (shared chrome) | `content-cache/sfx/*.mp3` | no | no |
| Run archives | `archives/{lang}-{stamp}.json` | never | — |
| Whole-DB backups | `backups/compendium-*.db` | never | — |
| Dojo recordings | `recordings/` | no | no |

Client-side (localStorage): mic device, SFX mute, auto-read toggles,
toast/intro dedupe. Nothing important.

## Invariants — if one of these is false, that's the bug

1. **The evidence log is the source of truth.** `knowledge_state` is a cache
   of it. They must agree: `evidence.recompute(s, user, lang)` rebuilds and
   there's a fixture asserting recompute == incremental.
2. **No raw target-language text.** Every generated string passes the
   envelope (tokens concat byte-exactly to text). If lookup/furigana breaks
   on some content, its envelope is malformed — find who stored it.
3. **Language is part of every learner key.** knowledge_state's unique key,
   media paths, app_state suffixes, prompts. Symbol ids REPEAT across
   languages by design (base 1000) — any language-less query on symbols is
   a bug (this exact bug shipped once; schema v4 fixed it).
4. **Rooms never import rooms** (`test_no_room_imports_room`). Shared logic
   goes to services/. When a room needs another room's constant, the
   constant was in the wrong place.
5. **Reveal is evidence, never a wall.** Suggestions are never gates;
   navigation stays free; placement writes routing verdicts, never
   word-level evidence.
6. **Sessions are never held across LLM calls** (SQLite WAL + a long write
   transaction + a network call = deadlock; measured on build night).
   Pattern: read in one session → call the model bare → write in a new one.
7. **Money is metered and visible.** Every provider call records spend;
   audio degrades at the soft cap WITH a banner. Silent degradation is a
   bug (it shipped once — "the app stopped making audio").

## Troubleshooting playbook (every entry = a real incident)

**"Audio stopped generating (but some clips play)."**
Spend hit the soft cap — cached clips play, new ones 503. The 🔇 banner
says so now; raise the target in Settings (persists to `.env`). Also check
the ElevenLabs quota: `GET /v1/user/subscription`. Verify what a clip
actually SAYS without ears: TTS it, then run it through
`providers.elevenlabs_stt` (the STT round-trip found い reading as "eye").

**"TTS mispronounces kanji words (鶏肉 came out as いごみち)."**
ElevenLabs has no Japanese reading dictionary — it guesses kanji readings
neurally and hallucinates on uncommon compounds (proven by STT round-trip;
the text itself was clean, no invisible characters). Fix in place:
`tts_cache.respell_for_tts` swaps kanji tokens for their Sudachi kana
readings before synthesis, gated by `languages.LANGS[lang]["tts_respell"]`
(ja only — ko "readings" are romanization and must never be spoken).
Karaoke bypasses it on purpose (timestamps align to the original text).
If mispronunciation returns, check `localtok.available("ja")` — respell
falls back to raw text when the analyzer is missing. Sudachi may pick a
formal-but-valid reading (鶏肉→けいにく): correct, just not colloquial.

**"Word counts / statuses look wrong."**
`evidence.recompute(s, user, lang)` in a `session_scope()`. If ja and
another language look cross-contaminated, check invariant 3 first.

**"A screen renders half and stops."**
Almost certainly a JS exception mid-render. Open the console. The classic:
`parent.append(h(...)).style...` — append() returns undefined; this killed
nine rooms at once. `tests/test_hygiene.py` greps for it now.

**"I fixed the JS but the window still runs the old behavior."**
It used to be WebView2's cache — every static URL now carries
`?v=<mtime>` (render.py). If it recurs: did the server actually restart?
STATIC_VERSION is computed at import.

**"App opens to onboarding every launch / a language walled everything off."**
An active-but-unplaced profile. Home prefers placed profiles now; check
`profile` rows (`archived`, `placed`, `wing_stage`) and
`user.settings.active_language`.

**"Restart didn't feel fresh / restore lost something."**
Restart = archive JSON + wipe learner rows + purge that language's
generated caches & media. Restore = re-import the archive (caches stay,
media regenerates lazily). Archives live in `data/archives/` — they're
plain JSON, read them. Profiles predating the archive system restore empty
and say so in Settings.

**"Placement scores everything wrong / a rung shows no buttons."**
Both happened. The payload must carry the answer (`answer` /
`answer_emoji`) and generated emoji fields can arrive as ARRAYS —
`_flat_emoji` in routes/placement.py normalizes. Drive it honestly:
`/api/placement/next` and click through in a browser.

**"Chat annotation (tokenization) fails or takes forever."**
For ja/de/es/en the fast path (engine/annotate) tokenizes locally and only
asks the LLM about tokens the database has never seen — a fully-known turn
costs zero LLM calls (a chips micro-call rides along when the turn asks a
question). If annotation is suddenly slow again, suspect the FALLBACK
firing: `localtok.available(lang)` false (sudachipy import broken?) or the
gap call failing, which drops to the old full annotate_bundle prompt —
one DeepSeek call emitting ~50 JSON tokens per word of text at ~25 tok/s,
30–90s for long turns, 2 retries with feedback. One fullwidth digit once
killed whole turns (rulebook rule 11). The UI auto-retries once then shows
a retry control. ko has no local tokenizer yet (kiwipiepy would be the
plugin) and always uses the fallback. Envelopes stamped
`meta.annotator: "local"` came through the fast path.

**"The database is ruined, restore a backup."**
Settings → Data → backups → "restore this". It stages
`data/restore-pending.db`; the swap happens on next launch (db.py, before
the engine opens), and the current db is backed up first. Manual
equivalent: copy a `backups/compendium-*.db` over `data/compendium.db`
with the app CLOSED (delete `-wal`/`-shm` siblings).

**Schema changes.**
Bump `SCHEMA_VERSION` in config, write `_migrate_vN` in db.py
(rename → create_all → copy → drop; renamed tables DRAG their indexes —
drop them explicitly), auto-backup happens first. Current version: **6**.
History: v4 put `language` in the `knowledge_state` key (ko garden collided
with ja kana); v5 added the kanji reading/story/`story_stale` columns; v6
added `content.story_id` (reader chapter-chaining — the Reader now unifies
graded/intensive/karaoke into one activity, so `routes/karaoke.py` is gone
and karaoke prep lives in `services/karaoke_audio.py`).

## The test suite is the contract

```
tests/test_architecture_law.py   rooms never import rooms
tests/test_stage1_spine.py       envelope, evidence, recompute==incremental
tests/test_wing_rules.py         basics chips use known words only
tests/test_hygiene.py            pyflakes-clean + the append() JS footgun
tests/e2e_synthetic.py           two scripted students on a fresh db (run manually)
```

Run `pytest tests/` before every commit. When you fix a bug, ask: which
gate would have caught it? Add that gate.

## Deeper design context

The full design history (specs per activity, the decisions ledger,
scrutiny docs) lives in the sibling `docs/` repo one directory up.
`DECISIONS-BUILD.md` here is the running log of every judgment call made
during build and repair — newest entries explain the freshest scars.
