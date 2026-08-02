# Wordhord — Project Overview

*The single source for what this project is, why it exists, what counts as success, and who
it's for. For the design behind it, see the rest of this folder; for how it's built, see the
`AGENTS.md` chain starting at [`../AGENTS.md`](../AGENTS.md).*

---

## What Wordhord is

**Wordhord is an open-source, local-first AI language-learning platform.** It keeps a
per-word, per-skill, evidence-based model of exactly what you know — and generates every
piece of study material fresh against that model, about things you actually care about. It
runs on your own machine with your own API keys; nothing leaves your computer except calls to
the providers you configured. Japanese is fully built out (including a kanji/radical/furigana
module); Korean, German, and Spanish generate their own materials the first time you start
them. MIT-licensed, no accounts, no telemetry, no cloud.

## Why it exists

**The thesis:** the real advantage of AI for language learning is that the AI can know
*exactly* what vocabulary and grammar you know and your mastery of each, and can create
content you're *genuinely interested in*.

Every graded commercial product guesses at the learner from a syllabus, and the guess is
wrong in both directions: it re-teaches words you've owned for years and never uses the
advanced words you happen to know, and it never drills your specific weaknesses. General
chatbots converse well but remember nothing durable. Nothing on the market maintains a
per-word, per-skill, evidence-backed model of one specific learner and generates *all* its
content against it.

Wordhord doesn't guess. It **measures** — through conversation worth having anyway — remembers
per word and per skill, generates everything it teaches to fit, and **proves its own accuracy
in public**: a calibration chart that would convict the app if its map lied.

## Goals & objectives

| # | Goal | How it's measured | Target |
|---|---|---|---|
| G1 | Map the learner's vocabulary | lexemes with confident per-channel estimates | ≥3,000 within 30 days of real use |
| G2 | Prove the map is honest | calibration: predicted vs. observed, per confidence band | within ±5 points by ~day 30 |
| G3 | Fit content correctly | generated sentences respecting the +1 budget (≈1 new inferable item) | ≥90% of generated sentences |
| G4 | Sustain use without guilt mechanics | freely-chosen sessions per week | a durable habit, not a streak |
| G5 | Move queued words forward | queued words reaching *familiar*+ | steady weekly throughput |
| G6 | Stay cheap | total provider spend, self-metered | a few dollars/month at heavy use; hard cap enforced in-app |
| G7 | Be genuinely usable by strangers | clone → keys → studying | ≤15 minutes |

These are aims, not guarantees; the numbers are the yardsticks the project measures itself
against, and most are tunable knobs in `app/core/config.py`.

## Success criteria

The project is a success if, at ~60 days of real use:

1. **It's still wanted.** The primary learner still *chooses* to open it — no streak, no guilt,
   no obligation doing the work.
2. **The map tells the truth.** The calibration chart shows predicted ≈ observed; a month of
   evidence mostly *confirms* the model rather than correcting it.
3. **The fit moment happened.** At least once, the app used a word it learned about *you* — an
   interest, a name, a story you told it — that no commercial product would have known to use.
4. **A stranger actually used it.** Someone cloned the public repo, added their own keys, and
   was studying within 15 minutes, with no support from us.
5. **It's honest where it's weak.** Where a capability failed its audit (pitch-accent data), the
   app says so plainly instead of shipping something unverified.

## Who it's for (user types)

Wordhord is built for **any self-motivated learner with real history in a language** (coursework,
travel, media) who is served badly by syllabus-graded products — plus absolute beginners, via
the Beginner Wing. Five representative types (full first-week narratives in
[`personas.md`](personas.md)):

- **The false intermediate** — coursework years ago, strong reading, weak listening, hates flashcard
  grind; wants to be *known*. (The primary learner.)
- **The non-English-native beginner** — comfortable with tech, zero coursework in the target
  language, learning through their *own* native language (e.g. a Japanese speaker learning German).
  Stresses full localization and core-only (no language modules).
- **The absolute-zero, new-script learner** — can't read the target script at all (e.g. hangul
  from nothing); starts in the Script Garden and Basics Chat.
- **The returner** — weeks away, no streak to break; wants a warm re-entry, not an audit.
- **The 15-minute stranger** — skeptical, technical, times things; clones from a GitHub link with
  only a DeepSeek key and expects to be studying fast.

## Scope

**Built and shipping (Japanese fully; KO/DE/ES generate their own materials on first start):**

- **The spine** — the learner model (Compendium), the append-only evidence log, the content
  engine (self-annotating envelope + rulebook + identity), Word Services (the universal lookup
  popover), the student-facts and learning-profile documents, celebrations, the spend meter.
- **The Chat** — the target-language-only teacher and primary assessment instrument, with a
  register ladder, ✎ rewrite cards, 🎓 ask-teacher, 🌐 translate, and ⛏ mining.
- **The Beginner Wing** — Script Garden, Basics Chat, and eleven comprehensible-input games.
- **Memory & drills** — FSRS flashcards (four card types), the Black Book, four drills
  (cloze, reorder, Spot the Stranger, and The Advice Line), bidirectional translation, goldlist.
- **Reading** — one unified Reader: Canon Shelf, +1 retellings, chapter chaining, intensive
  annotation, and native karaoke.
- **Listening & speech** — extensive listening, the Eavesdropper, the Shadowing Dojo (with
  chorusing), Pimsleur-style audio sessions. (Pitch-accent room is *hidden* — see Status.)
- **Production** — journal, language islands, roleplay.
- **JA module** — Kanji Genesis + Component Congress.
- **The Atlas** — the map of what you know, every estimate explainable, the calibration chart,
  the spend ledger, and the editable "about you" documents.
- **Platform** — BYO keys, per-language isolation, restart/restore any language, whole-DB
  backups, JSON-portable data, `/dev` tools.

**Permanently out of scope:** selling or hosting a service; accounts and cloud sync; telemetry;
mobile app stores; covert gamification (streaks, shame); certification/JLPT-prep as a product
claim. Desktop packaging is a convenience, not an architecture driver.

## Principles & constraints

The design principles the whole product answers to (full form in
[`00-vision.md`](00-vision.md)):

1. **Assessment disguised as value** — every measurement moment is worth having on its own; no
   naked exams, and no covert testing inside earnest study material.
2. **Curation agency** — the AI proposes, the learner ratifies (radical names, mnemonics, the
   learning queue, interests); choices become canon and are never silently changed.
3. **Every activity is a sensor** — all interactions write to one append-only evidence log; the
   model gets truer every session, whichever room you touched.
4. **Channels, not scores** — a word isn't "73% known"; it's known *per skill* (hear /
   read-kana / read-kanji-in-context / read-kanji-alone / produce, per language).
5. **LLM proposes, the database disposes** — generation is never trusted: identity is checked
   token-by-token, difficulty is *computed* not guessed, and every arbitration is memoized once.
6. **+1, precisely** — roughly one new item per sentence (a new word *or* a known word in a new
   sense), placed only where known context makes it guessable.
7. **No guilt mechanics** — no streaks, no shame, warm re-entry after any gap, any-length
   sessions count.
8. **Honest statistics, in public** — estimates carry confidence; `explain()` shows the evidence
   behind any claim; the calibration chart keeps the whole thesis accountable.
9. **Cheap and owned** — BYO keys, pennies per session, all data in one portable local folder,
   JSON export, MIT code. No accounts, no telemetry, no lock-in — including to us.

**Hard constraints:** local-first (localhost only; no network calls except to configured
providers); BYO API keys (only DeepSeek is required; ElevenLabs and Gemini add capability);
Python + SQLite + browser UI in a pywebview window; MIT license.

## Cost & sustainability posture

- **Self-metering.** Every provider call records its exact cost to an append-only spend ledger
  (visible in Atlas → Spend). Spend is *computed* from token/character usage × a price table,
  not queried from providers.
- **Caps degrade gracefully.** A soft cap (default $10) degrades *audio* to cache-only with a
  visible banner; a hard cap (default $20) halts paid calls entirely. Both are set in Settings
  and persist to `.env`; the meter resets monthly. Silent degradation is treated as a bug.
- **Cache forever.** Anything cacheable is cached permanently (audio by content hash, images,
  SFX); games and drills play offline from a pre-generated pool. Typical heavy use runs a few
  dollars a month; a chat turn is fractions of a cent.
- **Hobby-maintained.** No SLA. PRs welcome, security reports taken seriously. Future users are
  welcome with their own keys and no support promise (stated in the README).

## Risks worth remembering

- **Motivation decay (the boss fight).** Every learner has a shelf of abandoned tools. The
  design removes every ounce of friction and shame it can — no streaks, warm re-entry,
  any-length sessions, interest-themed content — and the residual wanting belongs to the learner.
- **Content trust without dictionaries.** All content is LLM-generated, so a wrong-but-plausible
  gloss or reading is the standing danger. Defended by structured (envelope) annotation,
  cross-model verification, memoized identity (an error can't multiply), audits with numeric
  thresholds, and a per-item flag button — not by hoping.
- **Provider/model drift.** The whole content pipeline is prompt-shaped and providers retire
  models under you. Defended by an adapter layer, versioned prompts with golden fixtures,
  runtime envelope validators, and a rolling model alias (`gemini-flash-latest`).

## Status

**Built, verified, and in daily use by the primary learner.** The content audits were measured
on real generation:

- **PASS** — V-1 gloss accuracy, V-2 difficulty banding, V-5 envelope-at-scale readings, V-8
  vision sanity, V-9 emoji fitness.
- **Runs live** — V-3 (ASR on the learner's own voice) executes at first Dojo use by design.
- **FAIL** — V-4 pitch-accent cross-model agreement measured 60% against a 95% bar; the models
  genuinely don't know it reliably, so **the pitch room hides itself behind an honest banner**
  and no pitch data is stored.

Known honest gaps live in `../DECISIONS-BUILD.md` and `../TOUR.md`. The repo is not
yet public — publishing is the primary learner's call.
