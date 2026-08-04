# The App Map — Master Experience & Interconnection Spec

*The one map that holds the whole product: every place a user can be (rooms), the rules for moving
between them (doors), and the shared machinery every room uses (the spine). Activity specs zoom into
single rooms; this map guarantees they compose into one building. The schema and service layer are
designed against this map so no activity forces a retroactive change.*

## 1. The shape of the whole

```
                    +---------------------------------------------+
 FIRST RUN          |                 THE SPINE                   |
 ---------          |  Compendium · evidence log · content pool   |
 Onboarding         |  Word Services · dossier docs · celebrations|
    |               |  spend meter · localization · scheduler     |
 Placement          +---------------------------------------------+
    |                        ^                      ^
    +-- fails P1 -----> BEGINNER WING               |
    |                   dashboard:                   |
    |                   · Script Garden              |
    |                   · Basics Chat                |
    |                   · 11 CI games                |
    |                       |      ^                 |
    |                   GRADUATION  | (return         |
    |                       |       |  anytime)       |
    +-- passes --------> MAIN APP --+-----------------+
                         Hoard home (the shrine)
                         · Chat (the sun)
                         · unlock tree: cards, Black Book, drills,
                           Reader, Dojo, Kanji Genesis, …
```

Two wings, one spine. Everything in the spine is built **once** and used by every room — that's
where the code reuse and the clean separation live.

## 2. Top-level routing (the doors)

| From | Condition | To |
|---|---|---|
| App open | no profile at all | Onboarding |
| App open | one placed language | that language's home (per §3) |
| App open | active-but-unplaced profile | Home prefers a placed profile; placement can't strand the user |
| App open | multiple languages | sidebar switcher; continue one, or onboard a new one |
| Onboarding | keys tested, native+target picked | Placement (announced) |
| Placement | can't map script to sound (P1 fails) | **Beginner Wing** |
| Placement | clears the chat floor | **Main app**, welcomed as if graduated |
| Beginner Wing | graduation triggers met (§5) | **Graduation ceremony** → Main app |
| Beginner Wing | self-serve door: "I'm ready" | Main app without ceremony |
| Main app | anytime | back to the Beginner Wing to finish sounds/words |
| Anywhere | user choice | any unlocked room — suggestions are never gates |
| Settings | Restart from scratch (archives first) | Onboarding, fresh profile for that language |
| Settings | Restore an archived run | that language's exact prior state (switches active language) |
| Settings | add language | that language's onboarding-lite → Placement (strict per-language separation) |

## 3. Session-start logic (what the app decides every open)

A fixed decision cascade, cheap, no LLM call, reading only the `profile` flags:

1. **No profile** → Onboarding. **Active-but-unplaced language** → Home prefers a placed profile so
   a pack-less/unplaced language never walls everything off.
2. **Celebrations pending** → fire the queue one at a time, each introducing its feature.
3. **Pre-graduation** → Beginner Wing dashboard: greeting + one suggested step + graduation progress.
4. **Graduated** → Hoard home: warm gap-aware greeting, Black Book peek if occupied, due-card count,
   primary button = continue the conversation.
5. **Long absence** (≥ `LONG_ABSENCE_DAYS` = 14) → same as 4, plus the teacher opens easy and
   interest-themed, one register lower.

## 4. Room inventory

| Room | Wing | Available when | One line |
|---|---|---|---|
| Onboarding | spine | first run / restart / new language | keys explained & tested, native/target pick |
| Placement | spine | first run per language; re-test anytime | announced, instruction-free, ≤8 min, routing only |
| Beginner Wing dashboard | wing | pre-graduation (+ revisits) | choose among basics activities; graduation progress |
| Script Garden | wing | always in wing | audio-only sound↔symbol from the script config |
| Basics Chat | wing | always in wing | native language walking you into the target; known-word chips |
| The 11 CI games | wing | always in wing | emoji/image-grounded games, audio, lookup on every word |
| Graduation | door | triggers met | ceremony + what changes + how Chat works |
| Hoard home | main | graduated | the shrine: hoard card, skills, unlock tree, stepper, continue |
| Chat | main | graduated | THE core; one chat, register ladder, ✎/💡, 🎓 ask, 🌐, ⛏ |
| Flashcards · Black Book · the four drills · Reader · Bidirectional · Goldlist | main | unlock tree | memory, drills, reading, production |
| Extensive Listening · Eavesdropper · Shadowing Dojo · Pimsleur · (Pitch, hidden) | main | unlock tree (+ mic/V-4 gates) | listening & speech |
| Journal · Islands · Roleplay | main | unlock tree | production |
| Kanji Genesis + Component Congress | main | JA only | the specialty module |
| Atlas | spine | always | the map: Words, Truth (calibration), Spend, About you |
| Settings | spine | always | keys, caps, languages, voices, mic, restart/restore, backups |
| `/dev` Dev Tools | spine | always (dev) | grant words/symbols, fire ceremonies, jump stages, reset |

## 5. Graduation triggers (all tunable — `GRADUATION` in `modules/beginner-wing/dashboard.py`)

Ready = the teacher speaks entirely in the target language and the student writes their own replies.
Signals: garden coverage (≥0.8), familiar+ words (≥50), the teacher's target-language share (≥0.75),
the student's self-typed share (≥0.25). Shown as a progress panel. No graduation *exam* — the wing's
activities already produced the evidence.

## 6. The spine services (built once, used everywhere)

1. **Word Services** — the universal popover. Any envelope-rendered word, anywhere — **including
   inside every wing game** — opens the same actions: reveal/define (a known-words target-language
   definition when the hoard supports it) · hear it (cached TTS) · **learn this** (with the reason
   captured: whole word / kanji / reading / collocation) · add to Black Book · evidence trail. JA:
   a furigana-dropped word shows the furigana on first tap, the full popover on second. One
   component (`static/word_services.js`); no other way text renders.
2. **Evidence bus** — one append-only writer; every room posts observations; beliefs recompute
   centrally; nothing writes belief state directly.
3. **Content pool** — everything generated is stored (feeds corpus counters, offline drills,
   re-reads). Prompt context flows one way, **out of Chat**: Chat seeds topics for other activities;
   other activities never inject into Chat's context. The lexicon is the universal channel — a word
   met anywhere updates the Compendium and thereby everything.
4. **The dossier** — two living documents (student-facts + learning-profile), maintained by LLM
   passes and fully editable in the Atlas; read by content-generating activities.
5. **Celebration service** — one queue; rooms enqueue (unlock crossed, milestone, graduation); Home
   fires them one at a time; every unlock celebration introduces its feature.
6. **Spend meter** — self-computed from token/character usage × prices; caps degrade audio first,
   with a banner.
7. **Localization** — English string files are the only static ones; every other native language is
   LLM-translated once and cached.
8. **The scheduler** — pre-generates each unlocked activity's buffer so nothing but Chat and
   on-demand retellings ever blocks on generation.

## 7. The word lifecycle (one word through the whole machine)

> **What "evidence" means.** One evidence row = one observed learning event: *(when, item, channel,
> what happened, how strong)*. Beliefs like P(known) are *computed from* these rows, so `explain()`
> can always show its receipts and the whole map is recomputable.

いぬ, met in the wild:

| # | Moment | Room | Spine writes |
|---|---|---|---|
| 1 | appears in a teacher turn, envelope-annotated | Chat | content pool row |
| 2a | read past, turn answered sensibly | Chat | evidence: `unclicked_comprehended` (+) |
| 2b | …or clicked → popover | Word Services | evidence: `reveal_click` (−) — a click is only evidence, never a card |
| 3 | student chooses **learn this** with a reason | Word Services | queue row (intent captured) |
| 4 | card generated from the intent, due tomorrow | Flashcards | card row (FSRS is its own system) |
| 5 | met again in a story | Reader | evidence: exposure |
| 6 | blanked in a cloze, answered right | Cloze | evidence: `cloze_correct` (the production leg) |
| 7 | gate passes (~3 distinct days + ≥1 production) | estimator | status → mastered |
| 8 | furigana drops off いぬ (JA); thereafter first-tap = furigana, second = reveal | every renderer | render policy change |
| 9 | hoard crosses an unlock threshold | Celebration service | celebration + feature intro |
| 10 | fails repeatedly later | Black Book suggestions | (student-confirmed entry) |
| 11 | topic tag enriches hoard composition | Hoard home | display only |

Wing edition: a word met in **Basics Chat** enters the same Compendium at step 1 — the wing builds
the seed hoard; graduation reveals what was already accumulating.

## 8. Interconnection matrix (what each room reads / writes)

| Room | Reads from spine | Writes to spine |
|---|---|---|
| Onboarding | — | user, profile, keys(.env), native/target langs |
| Placement | script config | routing verdict + CEFR seed — **no word evidence** |
| Script Garden | script config, symbol progress | evidence(item_type=symbol), coverage |
| Basics Chat | dossier, known words, symbol coverage | evidence, queue, chat_message, facts |
| CI games | known words, wing pool, game rounds | evidence, queue |
| Chat | dossier docs, knowledge_state, queue, interests | evidence, queue, chat_message, content, facts, learning-profile |
| Flashcards | queue (explicit intents), cards, senses | card state, evidence(fsrs) |
| Black Book | leech query → suggestions | its own list; student-managed |
| Drills | content pool, knowledge_state, dossier docs | evidence (the production/perception gates), active-set state |
| Reader | content pool (story_id chain), furigana policy, canon, learning-profile | evidence, queue, content rows |
| Kanji Genesis | kanji, component, lexeme_kanji, knowledge_state | component ratification, kanji stories, evidence |
| Listening / Dojo / Pimsleur | pool, TTS/voice, due items | evidence(hear/produce), pron archive, job state |
| Hoard home / Atlas | everything | facts/learning-profile edits (else display + celebration firing) |

Rule enforced by this table and by `test_architecture_law.py`: **no room talks to another room
directly** — everything flows through the spine, and prompt-context flows out of Chat only.

## 9. What this map demands of the schema

All settled in the built schema (see [app/core/AGENTS.md](../app/core/AGENTS.md)): `knowledge_state`
gains **symbol** and carries **language** in its key; `content` carries topics + `retelling_of` +
`story_id`; `memory` plus the two app_state dossier documents; a `celebration` queue; `string_table`;
graduation/wing flags on `profile`; `queue.intent`; the JA kanji/component tables with v5 fields;
and the German non-contiguous-MWE span design lives in the envelope (unused by ja).
