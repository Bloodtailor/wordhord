"""The kanji module (JAPANESE ONLY — every entry point guards on the
language, and every one takes `lang` explicitly rather than assuming it).

Three concepts, three files:

- `characters.py` — the per-character data and its mnemonic story
- `components.py` — the Congress: naming the pieces, and their card deck
- `study.py` — the wing tables, learning a kanji, and the questions core
  rooms ask about one

There is deliberately no re-export here: a caller imports the concept it
needs, so the import line says which part of the module it depends on.
This whole package moves to the ja language module in Step 8 of the module
plan, which is why it is already shaped like one.

**Kanji statuses track kanji-level study only** — meeting a word does not
mark its kanji encountered. Changing that is an evidence-model design
change, not a bug fix.
"""
