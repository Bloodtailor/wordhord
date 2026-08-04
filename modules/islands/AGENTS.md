# modules/islands — Language Islands

## Purpose

Polished personal scripts you can always reach for — the self-introduction first, then whatever you
keep needing to say. Drilled until automatic, and then **watched for in real use**.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 200 familiar+ words, `wing: main`, on Home. |
| `models.py` | `Island` — this module's table (A4). Sentences and a per-sentence fluency meter. |
| `router.py` | The island list, building one, practising a sentence, and the fluency update. |
| `templates/islands.html` | The page. |

## Local Contracts

- **Live-use detection is the point.** An island sentence matched lemma-level against the learner's
  own chat replies is what moves its meter — practising it in the room counts for less than
  actually using it. The transcript read is read-only, through `services/transcript.py`.
- **Answer matching folds through `language_modules.normalize_for_compare`**, never a kana-specific
  helper: Japanese folds katakana onto hiragana, everything else gets NFKC + casefold.
- The self-introduction is auto-offered at unlock, because it is the one script every learner needs
  and nobody thinks to write.
- **The table is archived and restored automatically** — see the Journal's rail for why that needs
  no declaration here.

## Verification

```bash
pytest
```

Then build an island and practise a sentence on a **copy** of the real database.

## Child DOX Index

No children.
