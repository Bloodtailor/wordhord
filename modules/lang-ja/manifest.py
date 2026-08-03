"""What lang-ja declares about itself.

Two declarations, because this folder is two things at once — the shape the
module system always anticipated:

- a **language module**: no tile, no href, no unlock. It says which language
  it serves, and the registry hands its `hooks.py` to
  `platform/language_modules.py` at the composition root.
- a **room**: Kanji Genesis, which is a room like any other and is declared
  exactly like any other. It happens to be one only Japanese can have.

Delete the folder and both go: the language degrades to plain Japanese and
the room disappears from Home with no dead tile behind it.
"""
from __future__ import annotations

MANIFEST = [
    {
        "id": "lang-ja",
        "kind": "language",
        "language": "ja",
        "title": "Japanese",
    },
    {
        "id": "kanji_genesis",
        "title": "Kanji Genesis",
        "emoji": "㊙️",
        "href": "/kanji",
        "kind": "room",
        "wing": "main",
        # `kanji_bearing` is not a number core can count — it is answered by
        # this module's own `unlock_gates` hook (A2 + A3).
        "unlock": {"familiar_plus": 75, "kanji_bearing": 25},
        "home": True,
    },
]
