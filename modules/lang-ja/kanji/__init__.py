"""The kanji package — Japanese's own, and nothing else's.

Three concepts, three files:

- `characters.py` — the per-character data and its mnemonic story
- `components.py` — the Congress: naming the pieces, and their card deck
- `study.py` — the wing tables, learning a kanji, and the questions core
  rooms ask about one (always through a hook — core never imports this)

There is deliberately no re-export here: a caller imports the concept it
needs, so the import line says which part of the module it depends on.

The three tables it reads are `../models.py` — this module's, not core's
(Aaron, A4). Everything else it needs from the spine (cards, words, glosses,
beliefs, evidence) it asks `app/services/` for, exactly as a room does. That
is what let the package be lifted out of `app/services/` at all.

**Kanji statuses track kanji-level study only** — meeting a word does not
mark its kanji encountered. Changing that is an evidence-model design
change, not a bug fix.
"""
