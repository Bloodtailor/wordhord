# modules/roleplay — Roleplay

## Purpose

Transactional scenes against **a stranger, not your teacher**: five launch scenarios, a patience
dial, and a partner who stays in character. The rehearsal for using the language with someone who
has no reason to be kind to you.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 150 familiar+ words, `wing: main`, on Home. |
| `models.py` | `SceneRecord` — this module's table (A4): the scenario, its dials, stars, transcript. |
| `router.py` | Starting a scene, a turn, and saving the record. |
| `templates/roleplay.html` | The page. |

## Local Contracts

- **The partner is never ジョージ先生.** The teacher relationship is Chat's and it compounds; a
  stranger who can be impatient is the whole pedagogical point of this room.
- **Stars inform, they never lock** (ledger). Nothing in the app gates on a scene's score.
- A scene is a thin layer over the chat engine — the room's job is the persona and the dials, not
  a second conversation implementation.
- **The scene record is written and never read back.** That is worth knowing before building on it:
  the history is kept for the learner and for a future review surface, and nothing consumes it
  today. Flagged rather than removed — deleting a learner's saved scenes is not a refactor.
- **The table is archived and restored automatically** — see the Journal's rail.

## Verification

```bash
pytest
```

Then play a scene through on a **copy** of the real database.

## Child DOX Index

No children.
