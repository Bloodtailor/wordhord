# 00 — Vision & Principles

*What the product is and the nine principles it answers to. For goals, success criteria, and
scope, see [`project-overview.md`](project-overview.md).*

## The thesis

> The main benefit of using AI for language learning is that the AI can know **exactly** what
> vocabulary and grammar you know and your mastery level of them, and can create content you are
> **genuinely interested in**.

Every commercial product guesses at the student from a syllabus, and the guess is wrong in both
directions: it re-teaches words you've owned for years and never uses the advanced words you
happen to know. Wordhord doesn't guess. It measures — through conversation worth having anyway —
remembers per-word and per-skill, generates everything it teaches fitted to that model, and
**proves its own accuracy in public** (the calibration chart: when it claims you know a word with
95% confidence, your actual behavior has to agree).

## What it is

An **open-source, local-first language-learning platform** (Python; runs in a pywebview window;
anyone runs it with their own API keys):

- **The Compendium** — the learner model: every word, sense, kanji, and grammar point, tracked
  across per-language skill channels with confidence and an auditable evidence trail
  ([app/core/AGENTS.md](../app/core/AGENTS.md)).
- **The Content Engine** — all study material is LLM-generated *and self-annotated*: every token
  on screen already knows its dictionary identity, so reveals, furigana, and evidence are lookups,
  not guesses ([app/engine/AGENTS.md](../app/engine/AGENTS.md)).
- **The Tutor** — a target-language-only conversational teacher, and simultaneously the assessment
  instrument: click-to-reveal flagging, a student-controlled learning queue, +1 content
  ([01-assessment-design](01-assessment-design.md)). The core of the program.
- **A family of classic techniques as activities** — flashcards (FSRS), the Black Book, cloze,
  the drills, graded reading, shadowing, kanji canon curation… all thin views over the same
  shared services ([technique-catalog](technique-catalog.md)).
- **The Atlas** — the map of what you know, each estimate explainable, the calibration chart
  keeping the whole thesis honest.

**Japanese is fully built** — with its kanji/radical/furigana machinery as the flagship specialty
module — on a schema that is multi-language by construction. Korean, German, and Spanish run on
the same core and generate their own materials on first start.

## Design principles

1. **Assessment disguised as value.** Every measurement moment must be worth having on its own — a
   conversation, a correction, a story. No naked exams, and no covert testing inside earnest study
   material.
2. **Curation agency.** The AI proposes; the learner ratifies — radical names, mnemonics, the
   learning queue, interests. Choices become canon and are never silently changed.
3. **Every activity is a sensor.** All interactions write evidence to one append-only log; the
   model gets truer every session, whichever activity you touched.
4. **Channels, not scores.** A word isn't "73% known" — it's known per skill: hear / read-kana /
   read-kanji-in-context / read-kanji-alone / produce (per-language channel sets).
5. **LLM proposes, database disposes.** Generation is never trusted: identity is checked
   token-by-token against the registry, difficulty is *computed* (never estimated), violations
   bounce back with named offenders, and every arbitration is memoized once-forever.
6. **+1, precisely.** Roughly one new item per sentence — a new word *or a known word in a new
   sense* — placed only where known context makes it guessable. Density and inferability, not
   difficulty grades.
7. **No guilt mechanics.** No streaks, no shame copy, warm re-entry after any gap, any-length
   sessions count. The system's job is to make returning frictionless; the wanting belongs to the
   learner.
8. **Honest statistics, in public.** Estimates carry confidence; `explain()` shows the evidence
   behind any claim; the calibration chart would convict us if the map lied.
9. **Cheap and owned.** BYO API keys, measured pennies per session; all data in one portable local
   folder; JSON export; MIT-licensed. No accounts, no telemetry, no lock-in — including to us.

## Non-goals

Selling or hosting a service; accounts and sync; certification/JLPT prep as a product claim;
mobile app stores; covert gamification. Desktop packaging is a convenience (Python → wrapped app),
not an architecture driver.

## Success criteria

The four tests the vision is held to (consolidated in
[`project-overview.md`](project-overview.md)):

- **The 15-minute stranger:** someone clones the repo, adds their keys, and is studying inside
  15 minutes.
- **Calibration:** per-band predictions within ±5 points of observed behavior by ~day 30 of use.
- **The fit moment:** within a month, the system uses a word it learned about *you* that no
  commercial product would have known to use.
- **Durability:** the learner still *wants* to open it at day 60; a month of evidence mostly
  confirms predictions rather than correcting them.
