# modules/bidirectional — Translation

## Purpose

Both-directions translation over sentences the learner has **already comprehended** — the classic
Birkenbihl loop. L2→L1 proves understanding; L1→L2 is production practice against material that is
already known, so the difficulty is recall, never comprehension.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 100 familiar+ words, `wing: main`, on Home. |
| `router.py` | Serving a pair, judging an attempt, and writing the evidence. |
| `templates/bidirectional.html` | The page. |

**No `models.py`** — the room owns no table. Its material is pool content and its output is
evidence, both spine, both through services. That is the cheapest module shape there is.

## Local Contracts

- **The judge's uncertainty counts as a PASS** (ledger). False negatives sour production practice
  faster than false positives flatter it, and the learner is the one who knows.
- **Direction decides the channel**: `produce` for L1→L2, and the language's own reading channel
  for L2→L1 — `language_registry.channel(lang, …)`, never a literal. It wrote `read_kanji_ctx` for
  every language until Step 8b.
- Its material comes from `drill_item` pool content, which the scheduler keeps topped up and which
  the Dojo shares.

## Verification

```bash
pytest
```

Then translate in both directions on a **copy** of the real database and check the evidence landed
on the right channel for the direction.

## Child DOX Index

No children.
