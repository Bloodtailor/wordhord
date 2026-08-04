"""What the Daily Set declares about itself.

A composer, not a room: one tap assembles today's micro-routine out of
whatever is actually installed and unlocked.

The folder is the module; this is the whole declaration — the tile,
the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "daily_set",
    "title": "Daily Set",
    "emoji": "📅",
    "href": "/daily-set",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 30},
    "home": True,
}
