# REBUILD BRIEF — read this first in the next session

**Date:** 2026-07-10 · **Status: the agenda.** The sponsor is deleting `wordhord/` and restarting fresh, keeping only `.env` and `docs/`. This document is the honest inventory of why, and what must exist before code is written again.

## Why the restart

The v0.2 skeleton proved the idea works and the parts are all buildable — and it proved the **documents cannot yet support building**. The defining failure: doc 04 specified chat "tiers" with a suggestion-only Guided mode; the sponsor approved the *words*; the skeleton faithfully built the words; and the rendering revealed the words never captured his intent (there is ONE chat; typing is always available; the *teacher* simplifies, down to yes/no questions). The docs describe features as **capabilities**. They must describe **experiences, moment by moment** — because that's the level at which the sponsor's design lives, and the level at which every one of his corrections has landed.

Sponsor's assessment of Claude, recorded because it's true and actionable: Claude implements excellently against exact instructions, but its open-ended design drafts converge fast to plausible-and-shallow; the depth in this project has come from the sponsor's probing (+1 correction, plants veto, identity questions, conversation coldness, the tier misunderstanding). **Countermeasure: make the thinking inspectable before it calcifies — journey-first specs and wireframes, ratified one at a time, before any code.**

## What must be written (the missing document layer)

1. **Activity Specs — one document per activity**, written experience-first. Template:
   *Purpose (one line) → who arrives here and how → THE LOOP, moment by moment (what the user sees, what they can do, what happens for each action — every screen state) → wireframe (low-fi HTML mock or sketch, ratified before code) → data: reads/writes to the Compendium → interconnections (what unlocks it, what it feeds, where its words go next) → edge cases (empty states, errors, provider down) → copy deck (the actual sentences on screen).*
   Order: **Chat first** (the corrected one-chat model, including how the teacher's register ladder works turn-by-turn and what a session-0 with a complete beginner looks like verbatim), then Onboarding, Placement, Hoard, then each drill.
2. **Onboarding spec** (sponsor's requirements, 07-10, verbatim intent): a walkthrough that **asks for the API keys** and explains what they are and why (BYO-keys product — this was never specced anywhere); tells the user **they are being tested** on their language skills before the test begins; runs each probe **one at a time** with framing; ends with a **results screen** that states the results, **what they mean for this user**, what to do to move up, and **how the activities work**.
3. **Golden-path narratives** — three personas walked step-by-step through their first week: (a) complete beginner, Korean (can't read hangul); (b) false intermediate, Japanese (the sponsor); (c) a returning user after three weeks away. Written as stories; every sentence must be implementable. These force every undesigned moment into the open.
4. **The word-lifecycle map** — one word traced through the entire system: met in chat → clicked → queued → surfaces in cards → drilled in cloze → passes the mastery gate → furigana drops → counts toward unlocks → appears in the Hoard's celebration. One diagram/table; this IS the interconnection spec the sponsor asked for.
5. **Session-start logic** — what the app decides each time it opens (where to send the user, what's due, what's celebrated).
6. **Copy deck** — the app's actual voice (Hoard-love tone is a stated principle with zero written sentences behind it).
7. **Chat register ladder spec** — how the one-chat teacher scales from yes/no questions to the Candidate-A register; observable triggers for climbing and descending; where (if anywhere) native-language help enters, as restraint.

## Platform decision (asked 07-10, answer for ratification)

Everything is already Python — the browser is only the **renderer**, kept because HTML is the best Japanese-text engine on the machine: native `<ruby>` furigana, token-level clickable/hoverable text, audio and future microphone, CJK fonts — all free in a browser, all genuinely painful in Tkinter/Qt (Qt's rich text has no ruby support). **Recommendation for the rebuild: same Python core, but launch windowed via pywebview from day one** (own window, own icon, no browser chrome — the Reading Pacer maneuver) so it feels like an application, not a tab. No other language earns its keep here: a TypeScript stack would suit a hosted product we deliberately aren't building, and no desktop toolkit renders furigana better than the web engine does.

## What survives the deletion

- `docs/` — everything, including this brief, the corrected docs 01/04, doc 03 (content engine — its measured findings all still hold), doc 07 (architecture record: the two-pass design, migration pattern, and punch list remain valid learnings; V-6 image-gen blocked on free tier, V-7 per-language native voices needed).
- `.env` — the keys.
- `demos/` — voice clips (outside wordhord/).
- **Note:** `wordhord/data/compendium.db` (130 tracked words from the sponsor's real conversations) dies with the folder unless copied out first — sponsor's call, one file; the rebuild re-collects quickly either way.
- Memory files carry the full decision history into the next session.

## Standing decisions that remain ratified (do not re-litigate)

DeepSeek + Candidate-A register · two-pass generation (call-boundary principle) · LLM-only content + envelope + rulebook + memoized identity · one Chat, always-typeable, teacher-simplifies (07-10 correction) · audio-only script learning, romanization banned · placement = routing only, announced as a test, results explained · unlock-by-hoard, no streaks, Hoard treated with love · MIT, open source, BYO keys, no selling · Python · JA first on multi-language schema (ja/es/ko/de) · docs before code, journey-first, wireframes ratified before build.

**The sponsor has more design input he hasn't given yet ("I have a lot more to say"). The next session's first job is to receive it, then write the Chat activity spec together — not to generate anything ahead of him.**
