# modules/drills — the four drills

## Purpose

Cloze · Reorder · Spot the Stranger · the Advice Line. **Four rooms, one folder**, because they
are one mechanism with four faces: a set of 10 items built from the learner's own hoard, generated
ahead by the scheduler so a round is always ready to play offline.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | A **LIST** of four declarations — cloze 30, reorder 40, stranger 50, dictation 20. The shape Step 4 chose for exactly this: four rooms declared from one file, each carrying its own unlock precondition, and the folder moves as one thing. |
| `router.py` | One `/drills/{kind}` page and the set/answer/progress API for all four. |
| `templates/drills.html` | All four rounds; the kind is a data attribute. |
| `tests/test_active_set.py` | The room's own promise: serving never forges, an unfinished set resumes, only an explicit fresh start replaces it. |

## Local Contracts

- **The route WAITS for an in-flight forge.** Shipping an empty set is a race, not an edge case —
  the buffer may be mid-refill when the learner taps.
- **An active set persists** under a `drill_active:` key and resumes with its position and score.
  Only completion or an explicit `?fresh=1` replaces it. Walking away from a half-finished round
  and coming back to a *different* one is the defect this guards.
- **`dictation` is the id and the URL; the room is the Advice Line.** The listening game replaced
  dictation and kept the unlock key, so the name survives in three places that must not drift —
  the manifest id, `/drills/dictation`, and the `drill2_advice` buffer.
- The set generators are **core**: `engine/generators/drill_sets.py` drafts against a
  `DrillContext` and `services/authoring.py` gathers and shelves. Their tests stayed in
  `tests/test_drill_sets.py`; only the room's own contract moved here. `services/scheduler.py`
  keeps one full set preloaded per drill, and each `BUFFERS` row names the room id that consumes
  it, so a deleted drill stops costing money.

## Verification

```bash
pytest
```

Then play a round of each on a **copy** of the real database, and leave one half-finished to prove
it comes back.

## Child DOX Index

No children.
