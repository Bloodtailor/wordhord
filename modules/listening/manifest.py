"""What the Listening room declares about itself.

Extensive listening: self-contained two-voice episodes, generated on
demand and revisited freely.

The folder is the module; this dict is the whole declaration
— the tile, the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "extensive_listening",
    "title": "Listening",
    "emoji": "🎧",
    "href": "/listening",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 100},
    "home": True,
}
