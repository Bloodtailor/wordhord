# Beginner Wing — Comprehensible-Input Activity Proposals

**Status: v0.4 — ALL GAMES RATIFIED** (sponsor, round 4: "I love all these games so much… we should definitely include all of them"). Emoji-everywhere approach explicitly endorsed.
**Prototypes:** Sound Safari: https://claude.ai/code/artifact/fdbe9dc2-1e6b-404c-8a6e-e1071e446db4 · **The Arcade** (all nine others): https://claude.ai/code/artifact/746844e6-c944-49a1-a0f1-d7cc2e7fa184 · both saved locally at `prototypes/`.
**Universal requirement added [SPONSOR r4]:** every game must let the student **look up any word they don't understand** — comprehensible input first, but no student ever just sits there confused. Implementation: the Word Services popover (app-map §6.1) mounts inside every game; any word/kana label/option text is tappable for reveal + hear + learn-this. The V-8/V-9/V-10 spikes remain as *quality* gates for the LLM-generated versions, no longer as inclusion gates.

**Imagery policy [SPONSOR r3]:** emoji-first for simple concepts, **emoji composition** for simple scenes (👦+💧 = *young man drinking water* — skeleton-proven, loved), generated images (Gemini, billing live) for complicated ideas and full scenes. Images are also pure *enjoyment* value even where not load-bearing (the cat picture helps the visual learner; "the bear with the hat is walking on two feet" next to its picture teaches the words the student can't parse).
**Audio rule [SPONSOR r3]:** essentially everything written in the wing is spoken/tap-to-hear — wing students can't read yet.
**Design freedoms [SPONSOR r3]:** activities may pipeline (teach a word in one, drill it in another — chains that reinforce); and **repetition-until-right is legitimate** — a wrong first guess on an unknown word IS the first exposure; they'll get it right eventually, then recognize it in the next game.

## Capability spikes required before any of this ships

| # | Spike | Question | Pass bar |
|---|---|---|---|
| V-8 | **Vision fidelity** | Can the LLM answer attribute questions about a generated image with ~zero error? (The scarf test: if the app says the scarf is red and it's blue, it's worse than nothing [SPONSOR]) | sampled Q&A audit on ~20 generated scenes, ~0 attribute errors — else image-based circling activities wait |
| V-9 | **Emoji fitness** | Can the LLM reliably pick sensible emoji / compositions for target words, and know when to escalate to a real image? | human-judged sample, ~90%+ sensible |
| V-10 | **Playability try-outs** | Each activity below prototyped cheap (Sound-Safari-style mock or one-evening slice) and judged fun/comprehensible by the sponsor | sponsor verdict per activity |

## The menu

| # | Activity | The loop | Status after round 3 |
|---|---|---|---|
| 1 | **Picture Talk** [SPONSOR seed, revised r3] | App generates/composes a scene → teacher asks yes/no → either/or → wh- questions about it (TPRS circling). **No student-driven image subject** (would require native language); optionally, once a few words are known, compose scenes *from* them (blue + dog → blue dog) — but default is: show scene, circle it | Revised per sponsor; gated on V-8 |
| 2 | **Story Weaver** [SPONSOR seed] | Teacher writes a sentence; student picks the next story word from illustrated known-word options; story grows, illustrated | **Risk flagged [SPONSOR]:** student may have no fitting word, or not understand the options — needs a design answer (e.g., only unlocks after ~20 known words; options always audio+emoji) before try-out |
| 3 | **Fork in the Road** [SPONSOR seed] | Illustrated micro-story, 5–8 scenes; at each fork 2–3 options, exactly one sensible (P5's rule); the story visibly obeys — 犬 or 猫 as the hero: you must *know the word* to get the story you want, which is a reason to remember it [SPONSOR] | **Sponsor favorite.** Gated on V-8 (LLM must understand its own pictures well enough to ask questions) |
| 4 | **Sound Safari** (Claude) | A scene of objects; a word plays; tap the thing; misses requeue (spacing built into the game) | **Prototype built** — see the Sound Safari artifact (browser-voice demo; real version uses ElevenLabs) |
| 5 | **Pairs** (Claude) [SPONSOR seed: memory games] | Concentration board: match spoken word ↔ image; later written word ↔ image; audio on every flip | Sponsor: normal classroom fare, unsure of value, **worth building and trying** |
| 6 | **Odd One Out, beginner edition** (Claude) | Four images + one word — tap the image that does NOT belong | Sponsor wants to see how good the AI actually is at it → V-10 |
| 7 | **Weather Report / daily three-choice** (Claude) | One real question about *today* answered each visit; answers accumulate into a "my days" strip | Standing; cheap |
| 8 | **Echo Chamber** (Claude) | Hear it, record yourself, hear both back | **Deferred [SPONSOR r3]** — better once words are known; possible cost concern per-word |
| 9 | **Word Rush** [SPONSOR seed, r3] | 2D game: run around as a character, assemble words in the right order while monsters chase — fun first, language as the mechanic | New; needs a playable-slice try-out (pure client-side game, no LLM in the loop — cheap to run, harder to build well) |
| 10 | **Hidden Object scene** (Claude, new) | One busy generated scene (Wimmelbild-style), audio says a word, find-and-tap it among dozens of objects; one image serves ~15 words | Gated on V-8/V-9; very image-efficient |
| 11 | **Karuta** (Claude, new) | Cards spread on the table; audio plays; slap the right card fast — the classic Japanese game, digitized; speed pressure makes repetition exciting | Culturally on-theme for JA; basically Sound Safari with adrenaline |
| 12 | **Simon Says** (Claude, new) | Teacher gives simple commands in TL; student makes a little character obey (jump, turn, sit) — TPR with the character's body standing in for the student's | The closest an app gets to TPR without theater |

## Launch lineup — CLOSED (round 4)

**All ten games ship** (sponsor ruling — supersedes the pick-2–4 recommendation). Build-order nuance retained: the emoji-only tier (Safari, Pairs, Karuta, Odd One Out, Weather, Simon Says, Word Rush) has no vision dependency and can go live immediately; the image-based tier (Picture Talk, Fork in the Road, Hidden Object) ships with emoji scenes first and upgrades to generated images as V-8 passes.

## Interconnection note (updated to chat-centric rule)

Wing activities write **evidence and queue rows only** — their products (a woven story, a finished safari) stay local to their room and are never injected into Chat's context [SPONSOR r3]. The words themselves flow to the Compendium from everywhere — that is the channel by which the wing feeds the sun.
