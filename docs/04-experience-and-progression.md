# 04 — Experience & Progression: First Run, Placement, Unlocks, CEFR

*The learner's arc: first run, the Beginner Wing, placement, the unlock tree, the Hoard home, and
CEFR. Routing and the room map are [app-map](app-map.md); the Chat's conduct is
[01-assessment-design](01-assessment-design.md) and [`app/web/routes/AGENTS.md`](../app/web/routes/AGENTS.md).*

## Design pillars

1. **The chat is the sun.** Everything else orbits it: placement exists to route you into it,
   unlocks are fueled by it, activities drill what it surfaces.
2. **No instructions in any language.** Onboarding and placement teach themselves through
   interaction (audio plays, choices pulse, taps give instant visual verdicts). If a screen needs
   a paragraph to explain, the screen is wrong.
3. **Unlock by hoard.** Features start locked and open as familiar+ word counts (and skill levels)
   cross thresholds. Unlocks celebrate accumulation; nothing punishes absence.
4. **Four skills, always visible.** Reading · Writing · Listening · Speaking bars (from the channel
   model) + CEFR badges, on the home screen and in chat.
5. **All languages, strictly separated.** Every record carries a language key and every query
   filters to one language; there is never a cross-language search, and no cross-language linkage
   layer exists. Placement/garden items and their images are generated fresh per language. Base
   functionality is language-universal; each language brings a **settings object** (text direction,
   script config, channel set, rulebook version, teacher voice, optional per-language model
   overrides) plus optional **modules** (Japanese: kanji/radicals/furigana — the only modules
   built). No grammar textbook per language — comprehensible input + (+1) carry the load; learn a
   point elsewhere and come back, the Compendium notices.

## First-run flow

**Onboarding.** Pick native language (sets UI chrome + gloss language), test your keys (a live
per-provider check with plain-language results and a capability summary of what each key adds),
pick a target language. One tap each, no account. Onboarding locks languages that have no prompt
pack. Then straight into placement.

**Placement — the probe ladder.** A staircase of self-teaching mini-games, instruction-free, with a
statistical gate per rung (with k choices, require a streak whose luck-probability is < 1%).
Confident passes **skip ahead aggressively** — a competent learner clears placement in ~5–8 minutes.

| Rung | Skill probed | Interaction | Gate |
|---|---|---|---|
| P1 script × sound | reading (script) | audio autoplays; characters pulse; tap the match; instant green/red. **P1 items come from the language's script config** | 5-streak |
| P2 word × picture (audio) | listening vocab | hear word → tap 1 of 4 pictures | 5-streak |
| P3 word × picture (text) | reading vocab | written word → tap picture; band ratchets up | adaptive |
| P4 sentence × picture | comprehension | short sentence (text/audio) → pick the matching scene; **scene emojis may arrive as arrays — flattened server-side** | adaptive |
| P5 micro-dialogue | chat readiness | a scripted exchange; tap a reply — **exactly ONE option is sensible in context**, distractors are grammatical but contextually absurd | pragmatic pass |

**Placement is routing, not harvesting:** it writes a routing verdict and a CEFR *seed* (the badge
reads "calibrating…" until real sessions accumulate) — **not** word-level evidence. The payload must
carry the answer index (a dropped answer once scored every tap wrong — the "impossible placement
test" bug). Re-checkups are available anytime, and auto-suggested when live signals drift.
Placement reading strength seeds the JA furigana cold-start (D3).

**Routing:** P1 fails (can't map script to sound) → **Script Garden / Beginner Wing**; otherwise →
**Main app**, welcomed as if graduated. Placement sets the teacher's opening register.

There are no user-facing chat tiers — one Chat, where the user can always type and the teacher
adapts downward as far as yes/no questions and climbs only as comprehension shows. (An earlier
"Guided Chat: suggestion-only input" design was cut when it shipped: the words were approved but
never captured the intent — the reason activity specs are now written moment-by-moment.)

## Script Garden (the basics pipeline)

Instruction-free sound↔symbol curriculum generated from the language's script config:
`GARDEN_LESSON_NEW` (4) new symbols per micro-lesson + ~`GARDEN_LESSON_REVIEW` (7) spaced reviews
(hangul: jamo → syllable blocks; Japanese: kana in frequency order), audio-matching, visible garden
coverage. **Pronunciation is AUDIO ONLY — no romanization or transliteration into the student's
native script, anywhere, ever** (the symbol binds to its sound directly). A symbol group opens at
90% of the previous group's coverage OR once touched. Works for any language from its script config
alone (`services/script_service.py`: ja hand-built with stable ids 1000/1100; others LLM-generate
grouped inventories once).

## Graduation (from the Wing to the Main app)

Ready = the teacher can speak entirely in the target language and the student writes their own
replies. Multiple tunable signals (`GRADUATION` in `modules/beginner-wing/dashboard.py`, all knobs):

- **garden_coverage** ≥ 0.8 (script coverage from the Garden — one strong signal on its own).
- **words** ≥ 50 familiar+ (the seed hoard).
- **tl_share** ≥ 0.75 (teacher's target-language share in Basics Chat trending up).
- **typed_share** ≥ 0.25 (student self-typed replies share rising).

The dashboard shows these as a progress panel. A self-serve door ("I'm ready") enters the main app
without a ceremony; the student can return to the Wing anytime. There is no graduation *exam* — the
Wing's activities already produced the evidence.

## Home screen — the Hoard

The Hoard — the student's familiar+ words — is the emotional center, and the home screen is its
shrine. Home lands on: the **Hoard card** (size, this week's growth, the hoard's own CEFR level,
topic composition — "rich in: food · games · folklore; thin in: work · travel"), **per-skill
badges** (R/W/L/S, confidence-shaded, "calibrating…" early), a **stepper / suggested-next-card** and
explained meters, the **unlock tree** as silhouettes with thresholds, and a Black Book peek if
occupied. The primary button continues the conversation. Milestone ceremonies (100th word, 500th,
first B-band word…), a shareable Hoard card, and topic-strength titles are the vanity layer —
celebration always, comparison and shame never, no streaks anywhere.

## The unlock tree

Each room states its own threshold in its own `MANIFEST` (counted over **familiar+** words per
D1); `app/web/registry.py` collects them. A threshold is a precondition for the activity to work,
not a reward gate, so it belongs to the room it gates — there is no central table.
The values, which are the design values:

| Feature | Unlocks at |
|---|---|
| Atlas / Compendium · **sentence mining** · **the mic** | always — core capabilities, never gated |
| Chat | placement or Garden graduation |
| Flashcards (FSRS) | 10 words queued |
| Black Book | first auto-nominated leech (manual add: always) |
| Dictation → **The Advice Line** | 20 familiar+ |
| Cloze · Daily Set | 30 familiar+ |
| Reorder | 40 familiar+ |
| Spot the Stranger · Goldlist · Dojo (+mic gate) · Pitch (+V-4 gate) | 50 familiar+ |
| Bidirectional · Pimsleur · Extensive Listening | 100 familiar+ |
| Reader · Roleplay | 150 familiar+ |
| Kanji Genesis (JA) | 75 familiar+ incl. 25 kanji-bearing |
| Islands · Journal | 200 familiar+ |
| Eavesdropper | 300 familiar+ |

> **Testing:** these are the real numbers now — they were lowered to ≤50 for months, which is how
> they came to survive only in `# was N` comments. To reach everything without grinding
> vocabulary, flip **open every room** on `/dev` (or launch with `WORDHORD_DEV_UNLOCK_ALL=1`).
> The thresholds stay honest; the bypass is the thing that moves.

**Sentence mining and the mic are core, not room features.** Mining works on any sentence in any
room — highlight it and it becomes a flashcard on the learn list (`/api/words/mine`,
`/api/words/learn_phrase`, reached through the `WS`/`UI` highlight tools). The mic is the same
kind of thing: a capability any room may use, never an unlock condition. The Dojo happens to be
its heaviest user today, and a config comment used to claim a "mic gate at runtime" — there has
never been one, and there should not be.

The **Pitch** room declares a V-4 data gate in its manifest and, because V-4 failed, hides itself
behind an honest banner. That audit has never been reviewed in practice, so treat the gate as
unexamined rather than settled. Unlocks are one-time celebrations that
*introduce* the feature; suggestions are never gates — navigation stays free once a room is open.

## CEFR system

- **Continuous estimate:** per-skill CEFR from channel-weighted compendium stats (rough vocab
  anchors: A1 ≈ 500, A2 ≈ 1,000–1,500, B1 ≈ 2,500–3,000, B2 ≈ 4,000+) + live conversation signals.
- **On-demand review** ("review my level"): an LLM pass over recent transcripts returns a CEFR
  judgment per skill **with quoted evidence** from the learner's own messages, and one concrete
  next step; stored for the progress chart.
- Displayed with confidence shading and the "calibrating…" label until enough real sessions land.

## Mastery & the estimator

Belief is Beta-distributed per (item, channel): P(known) = α/(α+β), confidence from α+β, with the
per-signal increments in `config.SIGNAL_WEIGHTS`. Status thresholds: **familiar** at P(known) ≥
`FAMILIAR_P` (0.70) with ≥ `FAMILIAR_MIN_OBS` (3) observations; **mastered** requires evidence
across `MASTERY_DISTINCT_DAYS` (3) distinct days AND at least one production-leg positive
(`MASTERY_NEEDS_PRODUCE`). A calibration fast-track (D2) relaxes distinct-days to 1 for
densely-evidenced words while the CEFR seed is ≥ B1 and still calibrating. Contrary evidence
demotes; the Atlas has an explicit "demote this word" control.
