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
| `canon.py` | The catalogue of what there *could* be to read: seed file or one-time LLM bootstrap, cached in `app_state` under `reader_canon:{lang}`, grown by "suggest more". The only file here that calls a provider. |
| `shelf.py` | What *has* been written: chapters grouped into stories, versions hung off the work they retell, weaver stories from the wing. |
| `templates/reader.html` | The screen. Carries `#reader-panel` with `data-lang` / `data-sentence-end` — an external script has no Jinja. |
| `static/reader.js` | The screen's behaviour. Served at `/modules/reader/static/`. |
| `prompts/shared/generate_canon*.md` | Bootstrap the shelf, add a genre, add works. No `ja/` overrides — Japanese is seeded from a curated file instead. |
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
- **The chapter itself is authored by core**: `authoring.reader_chapter` →
  `generators.draft_reader_chapter`, against the `generate_reader` prompts in `prompts/`. It is
  still core because `services/scheduler.py` pre-generates chapters into the buffer. **This is the
  one part of the Reader that does not live here**, and it is logged in `PLAN.md` for Step 10.
- **Karaoke audio** is `services/karaoke_audio.py`, also still core and also single-consumer.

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
