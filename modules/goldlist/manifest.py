"""What goldlist declares about itself.

The Goldlist: long-interval distillation, offered honestly as an
optional mode. Anti-SRS by design.

The folder is the module; this dict is the whole declaration — the
tile, the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "goldlist",
    "title": "Goldlist",
    "emoji": "✒️",
    "href": "/goldlist",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 50},
    "home": True,
}
