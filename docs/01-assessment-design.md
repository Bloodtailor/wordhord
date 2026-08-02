# 01 — Assessment Design: The Tutor

*How the Chat teaches and, simultaneously, measures. The room's moment-by-moment UX is
[`app/web/routes/AGENTS.md`](../app/web/routes/AGENTS.md); the estimator and evidence tables are
[app/core/AGENTS.md](../app/core/AGENTS.md); CEFR display is [04-experience-and-progression](04-experience-and-progression.md).*

## Goal

Measure per-word, per-channel knowledge across the learner's working vocabulary through
conversation that is genuinely worth having — while the Compendium fills itself in the
background. The Tutor is **the core of the program**: every other activity orbits it.

## Pedagogical stance

- **Comprehensible input, immersion-first** (Jeff Brown's method): the teacher speaks the target
  language, establishing meaning through context, simplification, and rephrasing. There are no
  chat tiers — there is **one Chat**. The learner can always type freely, and the teacher's
  register adapts downward as far as needed — to yes/no questions for a complete beginner —
  climbing only as comprehension is demonstrated. Native-language help, if used at all, is a
  restraint-prompted governor behavior at the lowest register (R0), never a user-selected mode.
- **Level +1** (Krashen's i+1): content sits at the learner's level plus one — new material
  appears exactly where context makes it guessable, which is where acquisition happens fastest.
- **No grades exist.** The student is here voluntarily; there is nothing to game. Assessment
  assumes good faith and never tests covertly inside earnest material.

## The conversation loop

1. **Teacher turn (target language only).** Short, natural, difficulty-governed text — questions,
   reactions, stories, opinions. The teacher is interested in the learner: their life, media,
   opinions (this doubles as the interest interview, editable forever).
2. **Reading interaction.** Every word is clickable. **Click = reveal the meaning, and the click
   itself is the flag** — evidence the word wasn't known. No separate marking step.
3. **The queue decision.** After a reveal, the learner chooses **"learn this"** (with a reason:
   whole word / kanji / reading / this collocation) → the word enters the learning queue and the
   director weaves it into future turns; or just closes it → recorded as a lookup, not queued.
   The learner curates their own curriculum.
4. **The reply — any language or mix.** Comprehension is the target; production is welcome but
   never forced. Spoken replies (a later channel) are transcribed and shown for one-tap
   verification before becoming evidence.
5. **Teacher response, always earning its keep:** answers the substance; gently recasts errors;
   supplies the word the learner reached for; or restates the sentence *the native way* with the
   difference highlighted.

**Why this measures well without tricks:** the teacher's questions require comprehension to
answer. A sensible reply proves the load-bearing words of that turn were understood — behavioral
evidence, far stronger than silent reading. If the reply goes sideways, the teacher simplifies
(never translates first) and the estimator marks that turn's uncertain words for follow-up. Words
that recur across turns without ever being clicked accumulate exposure evidence toward
**mastered**, and the top ~1,000 words race there through sheer conversational frequency.

## Conduct — warmth engineering

The conversation must be *warm and deep*, not correct-but-cold. Binding rules, enforced in the
`converse` prompt and honored in shipped conversations:

1. **Depth over breadth.** Stay on the student's topic while it has energy. When the student
   volunteers a thought, the next turn ENGAGES it — the highest-priority signal in the
   conversation. Topic changes require natural bridges.
2. **Substance scales with level.** Turn length (up to ~6 sentences) and intellectual register
   ratchet with demonstrated ability; adult learners get adult conversations, not perpetual small
   talk.
3. **One real question per turn**, built on what the student just said — never a non-sequitur.
4. **Director mode is subordinate.** Probe/queue words appear only where topically natural; a
   probe never steers the conversation.
5. **Escalate against the governor.** Complexity climbs while comprehension signals allow and
   throttles when they don't — hold the frontier, don't run past it.
6. **The dossier.** A persistent student profile (canonical name spelling copied *verbatim* —
   アーロン never becomes アロン — plus facts, interests, running jokes, and past-session summaries)
   is injected every session. The relationship compounds; the teacher never re-meets the student.
   The dossier is two living documents — a **student-facts** doc and a **learning-profile** doc —
   both editable in the Atlas ([app/core/AGENTS.md](../app/core/AGENTS.md), [app/engine/AGENTS.md](../app/engine/AGENTS.md)).
7. **Corrections aside.** Errors never interrupt flow: the student's own message gets a quiet ✎
   rewrite card (a `correction` when there's an error, a `+1` when the message is already clean),
   with a word-level diff and one-line why. (Loves corrections; refuses sidetracking.)
8. **Suggested replies.** 💡 chips under a teacher question offer 2–4 level-pitched candidate
   replies (+1 stretch), inserted into the input box for editing. Also the response ladder that
   admits near-zero beginners into the same chat.

## The register ladder (the teacher's core skill)

One chat; the *teacher* moves across five registers, each with observable, tunable triggers
(`config.py`):

- **Climb** after `REGISTER_CLIMB_TURNS` (3) consecutive comprehension turns — sensible reply,
  reveal rate under `REVEAL_RATE_CLIMB` (15% of content words), any self-typed target language.
- **Descend immediately** (not gradually) on a confused reply, a reveal spike above
  `REVEAL_RATE_CONFUSED` (40%), or an explicit "I don't understand" — drop one register and
  rephrase the same content simpler. A lost student is rescued now; a bored one can wait a turn.
- **Native-language restraint** exists only at R0, after two failed rephrases of the same point:
  the teacher may sandwich a single native word into an otherwise target-language sentence. The
  prompt frames this as a *limit*, never encouragement.

The +1 governor (`NEW_ITEMS_PER_SENTENCE` = 1) runs under every register: ≈1 new inferable item
per sentence, computed against the learner model, not guessed.

## Director mode (per-turn payload, invisible)

Each request carries: ≤3 due queue items · ≤3 probe words (P(known) ≈ 0.5 or high variance) · the
student's volunteered topic marked MUST-ENGAGE · register + new-item budget · dossier + last-session
summary. A coverage ledger tracks unsampled frequency bands and domains and retires those debts
over sessions. Items the teacher couldn't weave naturally return to the ledger unspent — unplaced
beats forced. The student experiences small talk; the estimator runs an adaptive measurement campaign.

## Calibration — honest by construction

There are **no planted fake words** in tutoring material: deliberate errors hiding in earnest text
corrode trust, and with no grades there's no overclaiming incentive to police. Unnoticed unknowns
are handled without deception:

1. **Response-contingent evidence** — understanding is verified by the conversation itself; the
   primary signal, and free.
2. **The teacher may simply ask** — 「『財布』って分かる？」 — occasional, honest, in character, mainly on
   probe words behavior can't settle.
3. **Ask-teacher (🎓)** — the student highlights any fragment of a teacher turn and asks about it in
   a side panel; the answer is in the native language, uses conversation context, and never enters
   the chat. Ask-teacher Q&A is logged and feeds the learning-profile document.
4. **Spot the Stranger** — a separate, opt-in drill that measures per-band anomaly sensitivity (the
   job the vetoed plants would have done, moved into a game that's honest about being a game).
5. **Cross-activity mastery gates** — no word reaches **mastered** on Tutor exposure alone;
   promotion requires a production-side confirmation (cloze, reorder, usage). Exposure inflation
   self-corrects at the gate.

## Channels probed over time

Text sessions mostly measure *read-kanji-in-context*. Furigana renders only on low-confidence
kanji (separating word knowledge from kanji reading); occasional audio-first teacher turns (native
voice, text behind a tap) probe the *hear* channel; isolated-kanji measurement belongs to Kanji
Genesis, not the Tutor.

## Evidence taxonomy

Every interaction posts one or more evidence rows through the bus; beliefs are recomputed from
them. The full signal set and its Beta-belief weights live in `config.SIGNAL_WEIGHTS`; the
conversation-facing signals:

| Event | Channel(s) | Signal → effect |
|---|---|---|
| Word displayed, not clicked, turn answered sensibly | read-kanji-in-context (read-kana if kana/furigana) | `unclicked_comprehended` — weak positive, scaled by load |
| Word merely displayed | channel-appropriate | `exposure` — faint positive |
| **Word clicked (reveal)** | same | `reveal_click` — strong negative |
| Furigana-dropped kanji, first tap shows furigana | read-kanji | `furigana_peek` — small negative |
| Clicked + "learn this" | — | enters learning queue (priority boost) |
| Teacher asks directly, learner knows / doesn't | meaning | `teacher_check_pass` / `teacher_check_fail` |
| Word used correctly in a target-language reply (reply annotated retroactively) | produce | `produce_success` — strong positive |
| Known word met in a NEW sense (bridge-reveal) | sense exposure; counts as that sentence's +1 | `sense_bridge_shown` |
| Audio-first turn understood without *show text* | hear | `listen_understood` |
| Spot the Stranger result | — | `stranger_found` / `stranger_missed` (calibration) |

Production credit comes from **retroactive annotation** of the learner's own reply — the same
identity pipeline that annotates authored content, run on text the model didn't write
([app/engine/AGENTS.md](../app/engine/AGENTS.md)).

## Two-pass generation

The conversation pass carries no annotation duty: one model converses at full attention, and a
second pass annotates the reply retroactively (the ✎ rewrite card and 💡 chips ride along in that
annotation call — the call-boundary principle in [app/engine/AGENTS.md](../app/engine/AGENTS.md)). This is why the
conversation reads naturally where a single annotate-and-converse call measured mechanical.

## Session shape

A first long sitting is welcome but nothing is required; sessions are any length, whenever the
learner wants. Fatigue is watched via click-latency and reply-quality drift; late-session evidence
is down-weighted if drift appears. No streaks, no session minimums, warm re-entry after any gap.
