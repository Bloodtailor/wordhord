"""What islands declares about itself.

Language Islands: polished personal scripts you can always reach for,
drilled until automatic and watched for in real conversation.

The folder is the module; this dict is the whole declaration — the
tile, the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "islands",
    "title": "Islands",
    "emoji": "🏝",
    "href": "/islands",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 200},
    "home": True,
}
