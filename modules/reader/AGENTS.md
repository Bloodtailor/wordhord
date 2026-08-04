# modules/reader — the Reader

## Purpose

**One** reading room: graded reading, the annotation layer, and karaoke listen-along, unified.
A genre rail of famous works → a personal retelling of one → chapter-by-chapter continuation, plus
originals written to a topic. Reading is offline once shelved; generation runs in background jobs
with progress shown (~1 min).

It is also the pilot for the module system — deliberately the hard case (background jobs, karaoke
audio, a curated canon, chapter chains). If the seams in [`../AGENTS.md`](../AGENTS.md) hold here,
they hold.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The room's whole declaration. 150 familiar+ words, `wing: main`, on Home. |
| `router.py` | The routes. Thin: parse, resolve the language, call one thing, shape the reply. |
| `canon.py` | The catalogue of what there *could* be to read: seed file or one-time LLM bootstrap, cached in `app_state` under `reader_canon:{lang}`, grown by "suggest more". |
| `shelf.py` | What *has* been written: chapters grouped into stories, versions hung off the work they retell, weaver stories from the wing. |
| `chapters.py` | Chapter generation, whole (Step 10): draft against a `LearnerContext`, shelve through `content_pool`. `reader_chapter` is what the router's jobs and the buffer call. |
| `buffers.py` | `BUFFERS = [("reader", 2, fill)]` — the scheduler discovers it (`registry.module_buffers`), keeps the count check and the spend guard, and calls `fill`. Delete the folder and nothing pre-generates for it. |
| `karaoke_audio.py` | Whole-chapter TTS with character timestamps mapped to token spans (Step 10 — it was single-consumer in services). Word-sync at ≥95% fitness, sentence-level fallback. Bypasses the TTS respell on purpose: timestamps must align to the ORIGINAL text. |
| `templates/reader.html` | The screen. Carries `#reader-panel` with `data-lang` / `data-sentence-end` — an external script has no Jinja. |
| `static/reader.js` | The screen's behaviour. Served at `/modules/reader/static/`. |
| `prompts/shared/` | `generate_canon*.md`, plus `generate_reader.md` / `generate_reader_text.md` — the chapter prompts moved here with their consumer. No `ja/` overrides — Japanese is seeded from a curated file instead. |
| `content/ja/canon.json` | The one hand-curated shelf. Every other language generates its own. |
| `tests/` | The module's own tests. Deleting the folder deletes them. |

## Local Contracts

- **`content.retelling_of` groups attempts at a work; `content.story_id` groups the chapters of ONE
  attempt.** Pre-v6 rows have neither, so each is a singleton `legacy:` story and **must never be
  offered a continuation** — the chain has nothing to continue from.
- **Chapter generation and karaoke prep are background jobs**, through `services/jobs.py`. Never
  inside `async def`.
- **A page turn is exposure evidence** for the page's content words (capped at 80), through
  `evidence.post`. That is the room's only write to the learner model.
- **The whole pipeline lives here now** (Step 10). Learner context still comes from
  `authoring.learner_context` and shelving still goes through `content_pool` — gather and shelve
  are services' verbs; drafting is this module's.
- **The module says what to make, never whether money may be spent.** `buffers.py` declares; the
  scheduler counts, guards the meter, and calls.

## Work Guidance

Play it, do not poll it. The shelf, a retelling, a continuation and a karaoke run are four
different paths, and karaoke is the one that costs real money — verify it against a **copy** of the
real database with the caps raised, never the live one.

`requestAnimationFrame` is suspended in a hidden document and the preview pane runs hidden: the
karaoke highlight is driven by `timeupdate` (~4 Hz) and rAF only makes it glide. If page-turning
stops when the window is hidden, that contract was broken.

## Verification

```bash
pytest modules/reader
```

Then the whole suite, then the room in the browser. `tests/e2e_synthetic.py` drives a reader
retell job and is the gate for prompt or generator changes.

## Child DOX Index

No children. `templates/`, `static/`, `prompts/`, `content/` and `tests/` are owned here directly.
