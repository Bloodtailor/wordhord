# modules/goldlist — the Goldlist

## Purpose

Longhand lists and two-week distillations: the Goldlist method, **anti-SRS by design** and offered
honestly as an optional mode for people who prefer it. The app does not believe it is better; it
believes the learner gets to choose.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 50 familiar+ words, `wing: main`, on Home. |
| `models.py` | `GoldList` and `GoldListEntry` — this module's tables (A4). Generation 0 is the headlist; each distillation is a generation above it. |
| `router.py` | The lists, making one, and distilling a generation. |
| `templates/goldlist.html` | The page. |

## Local Contracts

- **Striking writes ONE light `self_assessed_known` row that does not move the mastery gate**
  (ledger). The learner saying "I know this" is evidence, not proof, and the estimator treats it
  that way.
- **Distillation never deletes.** A struck entry gets a `distilled_to` pointer to its child in the
  next generation; the parent row stays, so the history of what was dropped and when survives.
- **`GoldListEntry` is the app's only child table** — it carries no `user` or `language` of its
  own and belongs to the app because its parent does. `services/profile_archive.py` finds it by
  **foreign key** and remaps `list_id` on restore, since a re-inserted list gets a new primary key.
  It used to be named there by hand, and core cannot name a module's table. If you add a child
  table to any module, that machinery already covers it — and `tests/test_profile_archive.py` is
  the round trip that proves it.

## Verification

```bash
pytest
```

`tests/test_profile_archive.py` is the one that matters here: make a list, archive, wipe, restore,
and check the entries came back pointing at the list's **new** id.

## Child DOX Index

No children.
