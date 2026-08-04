"""What the Beginner Wing declares about itself.

Two rooms in one folder — the Script Garden and the Wing Games (all eleven
live behind the games router, like the drills' four behind theirs). Both
are always-on (`unlock: {}`): the wing is the true-zero learner's whole
world, so nothing in it may gate. Neither shows in Home's unlock tree —
they live on Home's Basics view, which this module also serves
(`/api/wing/home`).

The wing's CONTENT is not here: lessons, pools and rounds are authored per
language in `modules/lang-<code>/content/wing/` (see `AUTHORING.md`). This
folder is the framework — delete it and the wing is gone whole; delete a
language module instead and the wing stays, honestly empty for that
language.
"""
from __future__ import annotations

MANIFEST = [
    {
        "id": "garden",
        "title": "Script Garden",
        "emoji": "🌱",
        "href": "/garden",
        "kind": "room",
        "wing": "beginner",
        "unlock": {},
        "home": False,
    },
    {
        "id": "games",
        "title": "Wing Games",
        "emoji": "🎲",
        "href": "/games",
        "kind": "room",
        "wing": "beginner",
        "unlock": {},
        "home": False,
    },
]
