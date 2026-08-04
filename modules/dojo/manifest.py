"""What the Shadowing Dojo declares about itself.

Shadowing practice against your own recorded voice.

The folder is the module; this dict is the whole declaration
— the tile, the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "dojo",
    "title": "Shadowing Dojo",
    "emoji": "🥋",
    "href": "/dojo",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 50},
    "home": True,
}
