"""What Audio Sessions declares about itself.

Pimsleur-mode audio sessions: 10-minute generated episodes with
graduated recall.

The folder is the module; this dict is the whole declaration
— the tile, the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "pimsleur",
    "title": "Audio Sessions",
    "emoji": "📻",
    "href": "/pimsleur",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 100},
    "home": True,
}
