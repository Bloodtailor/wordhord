"""What the four drills declares about itself.

Cloze, Reorder, Spot the Stranger and the Advice Line — four rooms,
one folder, because they are one mechanism with four faces.

The manifest is a LIST, which is the shape Step 4 chose for exactly this:
four declarations from one file, so the folder moves as one thing and each
room still carries its own unlock precondition.

The folder is the module; this is the whole declaration — the tile,
the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = [
    {
        "id": "cloze",
        "title": "Cloze",
        "emoji": "✏️",
        "href": "/drills/cloze",
        "kind": "room",
        "wing": "main",
        "unlock": {"familiar_plus": 30},
        "home": True,
    },
    {
        "id": "reorder",
        "title": "Reorder",
        "emoji": "🔀",
        "href": "/drills/reorder",
        "kind": "room",
        "wing": "main",
        "unlock": {"familiar_plus": 40},
        "home": True,
    },
    {
        "id": "stranger",
        "title": "Spot the Stranger",
        "emoji": "🕵️",
        "href": "/drills/stranger",
        "kind": "room",
        "wing": "main",
        "unlock": {"familiar_plus": 50},
        "home": True,
    },
    {
        "id": "dictation",
        "title": "Advice Line",
        "emoji": "🤝",
        "href": "/drills/dictation",
        "kind": "room",
        "wing": "main",
        "unlock": {"familiar_plus": 20},
        "home": True,
    },
]
