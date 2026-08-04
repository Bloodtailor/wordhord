# modules/journal — the Journal

## Purpose

Write your day badly, and get it back the native way with **one** human reply. Not a correction
exercise: the teacher answers what you said, and the corrected version comes with the answer.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 200 familiar+ words, `wing: main`, on Home. |
| `models.py` | `JournalEntry` — this module's table (A4), created by its own `ensure_tables`. |
| `router.py` | The entry list, writing one, the teacher's reply, and the private toggle. |
| `templates/journal.html` | The page. |

## Local Contracts

- **One content reply per entry.** The teacher answers once; the room never turns into a chat. That
  is the rule the whole design rests on — a journal that replies twice is Chat with extra steps.
- **`private` skips memory extraction.** A diary deserves it: a private entry never reaches the
  student-facts document, and nothing generated later can quote it back.
- Prompts for what to write are drawn from the learner's own memories, so the page is never a blank
  box.
- The reply is generated off the request thread. Slow generation never runs inside `async def`
  (rail invariant 8).
- **The table is archived and restored automatically.** `services/profile_archive.py` finds every
  table carrying `user` + `language` by inspection, so a restart takes the journal with it without
  core naming this class — which it could not do anyway.

## Verification

```bash
pytest
```

Then write a real entry against a **copy** of the real database and read the reply.

## Child DOX Index

No children.
