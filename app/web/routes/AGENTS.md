# app/web/routes — the rooms

## Purpose

One file per room. Each owns its page, its API surface, and its own evidence writing.

**Rooms are moving out.** The core rooms — Home, Chat, Basics Chat, Flashcards, the Black Book,
the Atlas, Word Services, and the plumbing (onboarding, placement, settings, dev, media, health) —
stay here forever. Everything else becomes a folder in [`modules/`](../../../modules/AGENTS.md),
starting with the Reader; the rules below apply there unchanged. `PLAN.md` has the running order.

This replaces what were 27 separate activity specs; the pedagogy behind them is
[`docs/01-assessment-design.md`](../../../docs/01-assessment-design.md) and
[`docs/04-experience-and-progression.md`](../../../docs/04-experience-and-progression.md).

## Ownership

**The law: rooms never import rooms.** `tests/test_architecture_law.py` enforces it. When a room
needs something another room has, it goes to `services/` (behavior) or `core/config.py` (facts) —
`register_scene` lives in `services/media.py` and `WEATHER_QUESTIONS_PER_DAY` lives in config for
exactly this reason.

### Spine and first run

| Room | What it is | Notes that bite |
|---|---|---|
| `onboarding.py` | native language → why a key → keys → target language → placement. No demo mode; DeepSeek is the one hard requirement. | Languages without a prompt pack are locked out here. |
| `placement.py` | Routing only, one probe at a time. P1 script, P2–P5 generated. Owns `/results`, the verdict screen (it lived in `home.py`, which is the only reason Home ever read `placement_record`). | **Writes routing verdicts, never word-level evidence.** The payload must carry the answer, and generated emoji fields can arrive as arrays — `_flat_emoji` normalizes. Seeds `cefr_seed` (marked calibrating) and the furigana cold-start. |
| `home.py` | The dashboard and the only door to every activity. Basics/Hoard toggle, heat map, hoard portrait, Black Book inline, unlock tree. | Reads everything, writes only `celebration.shown_ts`. Prefers *placed* profiles — an active-but-unplaced profile once bounced Home to onboarding forever. |
| `settings.py` | Keys, caps, voices, mic, prefs, backups, restart/restore, export. | Cap edits persist to `.env`; **the app must restart to pick them up.** Voices load async (`/api/settings/voices`, cached) — an inline call froze the page. |
| `word_services.py` | Not a room, a verb: popover, reveal, furigana peek, learn intents, **mine**, learn-phrase, define, custom card, annotate, audio. | Every target-language surface in the app funnels here. **Sentence mining is core** — any sentence in any room becomes a flashcard on the learn list; it is never gated and never room-specific. Popover 🔊 must speak the *reading*, never bare kanji. |
| `dev.py` | `/dev` control room — grant words/symbols, fire ceremonies, jump stages, reset placement, warm media. Writes real state through real services. | Keep it working; it is how sessions reach deep states cheaply. |
| `health.py` | `/api/health`, and nothing else. `main.py` and the e2e poll it for readiness. | All that remains of the stage-2 spike; its SSE/mic probes, self-reporting page, `--spike` mode and a `/dev/words` check that imported the test suite into shipped code went in the v8 bloat pass. |
| `media.py` | Serves generated word images, scene images, SFX. | |

### The core loop

| Room | What it is | Notes that bite |
|---|---|---|
| `chat.py` | **The sun.** Streamed pass-1 conversation, pass-2 annotation, ✎ rewrite card, 💡 chips, 🌐 translate, 🎓 ask-teacher, ⛏ pickaxe drag. | Annotation failure must leave text readable and offer a retry, never blank the turn. A fresh (non-cached) translate is a confusion signal and descends the register; cached re-looks are not. Ask-teacher answers in the native language and **never enters the transcript**. |
| `basics_chat.py` | The wing's chat — same teacher persona, sandwiched sentence by sentence. | Reply chips are filtered to known words only (`tests/test_wing_rules.py`). Word candidates come from the registry's `tl_regex`, not a private per-language branch. |
| `atlas.py` | Words / Truth / Spend / About-you. Always open from day one — the motivation engine is never locked. | The two living documents are editable here. Thin data says "calibrating", never plots noise. Hoard search asks the language's `search_item_ids` hook first — ja returns every word containing ALL the query's kanji — and falls back to lemma/reading/gloss text when it returns None. |
| `flashcards.py` | FSRS review of words the learner chose. Describe-an-edit (✎) proposes, the learner keeps or discards. | `revise_card` **writes nothing** — applying is a separate call. Review keyboard shortcuts must skip when focus is in an input. |
| `black_book.py` | The learner's ritual object: suggest, keep, get out of the way. | No scheduler, no ratings, no evidence rows. An unstruck entry caps a word at `familiar`. |
| `drills.py` | Cloze · Reorder · Spot the Stranger · The Advice Line. Sets of 10, generated ahead by the scheduler, playable offline. | The route **waits for an in-flight forge** — shipping an empty set is a race, not an edge case. Active sets persist per `drill_active:` key; only completion or an explicit `?fresh=1` regenerates. |
| `daily_set.py` | A composer, not a room: one tap assembles today's micro-routine from what's unlocked. | Writes nothing of its own. Each step names the **room id** it sends you to and is dropped if that room is not installed — it is the one place that can hand out a dead link to a deleted module. |

### Reading, listening, speech

| Room | What it is | Notes that bite |
|---|---|---|
| `listening.py` | Extensive listening — long fitted audio at +1. | **The reference background-job caller** — `jobs.start(...)` plus a `/api/listening/job` endpoint that just returns `jobs.status(key)`. Its synchronous version froze the entire event loop. |
| `eavesdropper.py` | Two natives at real speed; a reveal ladder from blur to caught. Decoding is tap-per-contraction. | Topics come from *interests*, never personal facts. `make()` still generates synchronously — convert it if it ever freezes the app. |
| `pimsleur.py` | Hands-free ten-minute audio lessons with expanding pauses. | Production evidence is tagged self-reported-weak, honestly. Whole-episode WAV is stitched by `services/lesson_audio.py`. |
| `dojo.py` | Shadowing and chorusing against a model voice. No scores — observations. | Runs the V-3 ASR audit **live at first use** by design. The stock native voice is always available; a trained voice id is optional. **The mic is a core capability, not a Dojo feature and never an unlock gate** — it is only heaviest here. Capture is still hand-rolled in `dojo.html` and `settings.html`, and `elevenlabs_stt` is still reachable only from this file; making it genuinely shared is a known open item. STT comparison folds through `language_modules.normalize_for_compare`. |
| `pitch.py` | **HIDDEN.** Data-gated on the V-4 audit, which failed at 60% against a 95% bar. | The room shows an honest banner. No pitch field is stored anywhere. Reopening it requires a passing audit, not a code change. |

### The Beginner Wing

| Room | What it is | Notes that bite |
|---|---|---|
| `garden.py` | Script Garden — symbol bound directly to sound, audio only, **no romanization ever**. | Lone-kana clips synthesize as elongated mora forms (いー/んー); a bare い once came out as noise. A group opens at 90% of the previous group or on touch. |
| `games.py` | All 11 wing games plus the weather grid. Every game is open from day one (`WING_GAMES` min = 0). | `config.GAMES_GENERATE_IMAGES` is **off** — emoji is the art. Picture Talk is the one deliberate exception and generates its image synchronously, then grounds its questions in what Gemini vision actually sees. Hidden Object places 3 copies of each target and requires all 3, with a legend — the one-real-instance version was unfair. |

### Production and immersion

| Room | What it is | Notes that bite |
|---|---|---|
| `journal.py` | Write your day badly; get it back the native way with one human reply. | Appends lines to the student-facts document; entries can be marked private. |
| `islands.py` | Small islands of scripted fluency, drilled until automatic, with live-use detection in chat. | Answer matching folds through `language_modules.normalize_for_compare`, not a kana-specific helper. |
| `roleplay.py` | Transactional scenes against a stranger whose patience dials. | A thin layer over the chat engine. |
| `bidirectional.py` | Both-directions translation of material already comprehended. | The judge's uncertainty **counts as a pass** — false negatives sour production practice. |
| `goldlist.py` | Anti-SRS by design, offered honestly as an optional mode. | Striking writes one *light* `self_assessed_known` row that does not move the mastery gate. |
| `kanji_genesis.py` | JA only. Kanji map · Component Congress · component card deck. Components are a **tree** — every piece digs into its own pieces. | Ratified names are canon forever, with authorship recorded; renaming marks dependent stories stale. Component cards are a separate deck excluded from `/api/cards/due`. The room is absent entirely for non-JA. |

## Local Contracts

- **Every room declares itself.** A `MANIFEST` at the top of the file is the room's only
  declaration — `../registry.py` finds it, and there is no name list, label table or threshold
  table to keep in step. The `unlock` value is the room's **own** precondition (Aaron, A2): a
  threshold is what the activity needs to work, not a reward, so it belongs to the room. A data
  gate that isn't a word count is declared too (`"gate": "audit_v4"`), never as an `if feature ==`
  somewhere else.
- **Rooms reach the spine through services, never through the ORM.** A room may name its OWN
  activity table (journal → `JournalEntry`); the shared spine — lexicon, evidence, knowledge,
  content, cards, queues, chat, profiles — goes through `app/services/` (or `core/estimator.py` and
  `core/evidence.py`, where the writes already live). A room that queries spine tables by hand cannot
  be lifted into its own module folder without dragging the schema with it.
  `tests/test_architecture_law.py` enforces this outright: `OWN_TABLES` is the complete list of
  tables any room may name, anything else fails, and the check reads attribute access
  (`models.Lexeme`) as well as imports. A companion test fails if an allowlisted table stops being
  used, so the allowlist cannot rot either. `cards.py` / `content_pool.py` / `lexicon.py` /
  `transcript.py` / `profiles.py` are the shape to copy: **name the operation the room performs,
  not the table.**
- **Suggestions are never gates.** The manifest decides what is *suggested*; navigation stays
  free. `/dev`'s "open every room" bypasses every threshold — that switch exists so the real
  numbers never get edited down for testing again.
- **Every room writes its own evidence** through `evidence.post`. A room that reads knowledge but
  never writes it is either a reader by design (Home, Atlas, the wing dashboard) or incomplete.
- **Slow generation runs in a thread with a poll key.** Never inside `async def`.
- **Room-specific constants go to `core/config.py`** the moment a second room needs them.

## Work Guidance

Adding a room: route file here **with its `MANIFEST`**, template in `../templates/`, prompt in
`prompts/shared/` (plus a `prompts/ja/` override only if Japanese genuinely needs one), generation
through `services/jobs.py` if it is slow and through the scheduler buffer if it costs money, and a
row in the tables above. Nothing else — the manifest is what puts it on Home and in the unlock
tree.

Play the room end to end before calling it done — the full sweep that found nine dead rooms found
none of them through tests.

## Verification

`tests/test_architecture_law.py` (the import law and the copy voice-check) ·
`tests/test_wing_rules.py` · `tests/test_drill_sets.py` · `tests/test_kanji_genesis.py` ·
`tests/e2e_synthetic.py` drives two scripted students through the whole ladder.

## Child DOX Index

No children. Every module in this folder is owned directly here.
