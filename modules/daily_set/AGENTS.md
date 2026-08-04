# modules/daily_set — the Daily Set

## Purpose

A **composer, not a room**: one tap assembles today's micro-routine — 5, 10 or 20 minutes — out of
whatever is actually installed and unlocked. Wing students get the mini-set variant. It writes
nothing of its own.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 30 familiar+ words, `wing: main`, on Home. |
| `router.py` | The sets, and the filter that drops a step whose room is gone. |
| `templates/daily_set.html` | The three chips. |

## Local Contracts

- **Every step names the ROOM ID it sends you to**, and a step whose room is not installed is
  dropped before the page renders. This is the one room in the app that can hand out a dead link:
  it named `/reader` in a literal while the Reader lived in a folder anyone may delete, and that
  is what the without-the-module test caught in Step 6. `registry.by_id(room) is not None` is the
  whole guard.
- **Chat is always last** (ledger). The routine ends in conversation, never in a drill.
- It reads the due count through `services/cards.py` and nothing else. No evidence, no state.

## Verification

```bash
pytest
```

`tests/test_modules.py` is the one that matters: with any module removed, no page — this one
included — may still link to it.

## Child DOX Index

No children.
