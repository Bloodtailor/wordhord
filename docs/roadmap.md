# Roadmap — queued decisions and standing work

What comes next and why, carried out of the retired module-refactor plan
(`docs/history/PLAN-modules.md`) per its own final step. Two kinds of entry: **decisions Aaron has
already taken** that await their build session, and **questions that are his to answer** before
anyone builds. Sessions may execute the first kind; the second kind is flagged, never resolved
silently.

## Q1 — Move to eleven v3 across the board (Aaron, 2026-08-03 — DECIDED, unbuilt)

*"We have to move to V3 across the board then. Since this is a language learning app, we need the
pronunciation to be correct (high priority). That is one of the main selling points of the whole
app. I don't mind the increased cost, but it's the latency that bothers me."*

Measured (2026-08-03, `measured-audits.md` → "TTS pronunciation"): turbo v2.5 read 鶏肉 as 筋肉;
v3 read raw kanji correctly. Character timestamps identical on both, so karaoke does not block.

What the switch entails:
- `config.ELEVENLABS_MODEL` → `eleven_v3`, chosen **per call** if latency ever needs a fast path
  (v3 is ~500–800 ms to first audio; 5,000-char cap; more expensive). Most synthesis is
  disk-cached and pre-generated — the exceptions that would feel it are the popover 🔊 on an
  uncached word and chat auto-read.
- **`spend.tts_cost` must become per-model in the same change**, or the meter under-reports and
  invariant 7 quietly breaks.
- The ja kana respell (`tts_preprocess`) stops being the default path — keep as degraded fallback
  or delete; it costs accuracy of its own (`一日中` → いちにちちゅう).
- `word_services.js` reverts to speaking the word, not `data.reading` — speaking kana throws away
  pitch accent.
- **The carrier rule stays** (bare `い` → 「一」 on every model; elongated forms fix it).
- The readings pipeline stays — `token.reading` is furigana, the popover, card backs, identity
  arbitration. Only the respell is TTS-only.
- Verify with a real battery (~30 ambiguous sentences), recorded in `measured-audits.md`. Pitch
  accent is still unmeasured on any model.

## Q2 — Authored Beginner Wing content: what remains (Aaron, 2026-08-03 — shipped for the wing)

The wing reads authored content from the language modules and the three generators are gone
(Step 9 ①; the brief is `modules/beginner-wing/AUTHORING.md`). Remaining surface, Aaron's call:
- **Picture Talk and Story Weaver still call the model live** — they are interactive by nature (a
  real generated image; a story that follows the learner's picks) and were kept as the two
  deliberate exceptions. If "no on-demand generation in the wing" is meant absolutely, these two
  need an authored redesign.
- **Basics Chat lessons**: the wing's chat still generates its conversation (it is core, A1). If
  precrafted lessons should reach it too, that is a new authoring surface, not a small edit.
- Korean has a curriculum; its games are honestly empty until someone authors
  `content/wing/*` for `modules/lang-ko/` per the brief. German/Spanish/French have neither and
  say so.

## Q3 — The furigana policy has never worked (2026-08-03 — OPEN, Aaron's call)

*"Leave this one be and document that we still need to do it. We will fix it later."*

`modules/lang-ja/`'s `furigana` hook asks P(read) per kanji on the `read` channel,
`item_type="kanji"` — and nothing ever writes that row (Genesis posts `read_kanji_alone`; chat
posts `read_kanji_ctx` for lexemes). Every kanji reads 0.0: furigana never fades with D3 on, never
appears with D3 off. Fixing it is a pedagogy decision — each option changes what the kanji map
means (the standing note: meeting a word does not mark its kanji encountered):
1. Meeting a word is evidence about its kanji — post per-kanji `read` on comprehension. Furigana
   fades as he reads; statuses move on the map. The evidence-model change the rail forbids
   without his say.
2. Derive at read time, write nothing — map unchanged, fading starts immediately.
3. Use the Genesis belief (`read_alone`) — smallest change; only the 16 deliberately-studied
   kanji lose readings.

Documented at the call site too (`modules/lang-ja/kanji/study.py:read_probability`).

## Smaller standing items

- **Slow generation still freezes the loop** (rail invariant 8, noted at Step 2a): most paid
  handlers are `async def` running a blocking provider call, so one slow generation makes the
  whole app unresponsive — it is why the e2e once watched a garden request die behind two blocked
  placement calls. `pay_once` covers the money; the freeze wants its own step
  (`asyncio.to_thread` or `jobs.start` per handler).
- **The `？` help overlay lives in core `ui.js`** with per-room copy (including module rooms, with
  ja examples shown to every language). Pre-existing seam gap; wants a per-module help seam.
- **The dead `kanji` card intent**: no surface queues it; `flashcards.make`'s entry and the
  `card_back_extra` hook serve only legacy queue rows. Deleting is Aaron's call.
- **"Mine this sentence into the Dojo"** has a server endpoint and no surface that sends it —
  wiring the ⛏ menu to it is a small wanted follow-up (Step 9 ②).
- **Pimsleur episodes should repair a partial script** rather than discard the episode (Aaron,
  2026-08-01 — wanted, explicitly not now).
- **The pitch room's V-4 gate is unexamined, not settled** — decided when its room is ironed out.
- **`SceneRecord` is written and never read** (roleplay history) — noted in that module's rail.
- **The Dojo and Settings still hand-roll mic capture**; `UI.mic` (Step 10) is the seam they
  could migrate to. The Dojo's record-alongside stays specialized either way.
