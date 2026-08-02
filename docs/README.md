# Wordhord — design documentation

**Wordhord** is an open-source, local-first AI language-learning platform: a per-word, per-skill,
evidence-based model of what you actually know, and the classic study techniques generated fresh
against it. Japanese is fully built; Korean, German, and Spanish generate their own materials on
first start. Python · BYO API keys · MIT.

This folder holds **intent** — what the project is, why it exists, and how it thinks. How the code
is actually built lives in the `AGENTS.md` chain, starting at [`../AGENTS.md`](../AGENTS.md).

## Start here

- **[project-overview.md](project-overview.md)** — what the project is, its goals, success
  criteria, who it's for, scope, principles, cost posture, and status.
- **[00-vision.md](00-vision.md)** — the thesis and the nine design principles.
- **[app-map.md](app-map.md)** — the master map: two wings and a spine, routing, the word
  lifecycle, the interconnection matrix.

## The design

| Doc | Contents |
|---|---|
| [01-assessment-design](01-assessment-design.md) | The Tutor as instrument: pedagogy, conduct, the register ladder, director mode, the evidence taxonomy. **Binding on the chat engine.** |
| [04-experience-and-progression](04-experience-and-progression.md) | First run, placement, the Wing, the unlock tree, CEFR, mastery. |
| [technique-catalog](technique-catalog.md) | Every classic method → how Wordhord realizes it. |
| [personas](personas.md) | Five first-week narratives — acceptance tests in story form. |
| [copy-deck](copy-deck.md) | The voice: principles, banned words, actual strings. |
| [measured-audits](measured-audits.md) | What the models can and cannot actually do, measured. |

## How the code works

Not here — it lives next to the code, so it changes in the same commit:

- [`../AGENTS.md`](../AGENTS.md) — the rail: stack, layering law, the eight invariants, state on
  disk, spend, verification rules
- [`../app/core/AGENTS.md`](../app/core/AGENTS.md) — schema, evidence log, estimator, knobs
- [`../app/engine/AGENTS.md`](../app/engine/AGENTS.md) — envelope, rulebook, identity, annotation
- [`../app/services/AGENTS.md`](../app/services/AGENTS.md) — providers, spend, TTS, media, kanji
- [`../app/web/AGENTS.md`](../app/web/AGENTS.md) → [`routes/`](../app/web/routes/AGENTS.md) — every room
- [`../prompts/AGENTS.md`](../prompts/AGENTS.md) · [`../tests/AGENTS.md`](../tests/AGENTS.md)

## `history/` — how we got here

The pre-build design record: [REBUILD-BRIEF](history/REBUILD-BRIEF.md),
[sponsor-input-friend-journey](history/sponsor-input-friend-journey.md),
[beginner-wing-proposals](history/beginner-wing-proposals.md). **Archive.** These describe intent
during the build and may not match the shipped app.
