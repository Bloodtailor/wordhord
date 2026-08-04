"""What the Eavesdropper declares about itself.

The Eavesdropping Machine: overheard native-speed talk behind a
reveal ladder.

The folder is the module; this dict is the whole declaration
— the tile, the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "eavesdropper",
    "title": "Eavesdropper",
    "emoji": "🍜",
    "href": "/eavesdropper",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 300},
    "home": True,
}
