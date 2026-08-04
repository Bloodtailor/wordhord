"""What Pitch Focus declares about itself.

Minimal-pair pitch practice — **data-gated and currently hidden**. The
`gate` field is the room's own declaration that it needs a passing V-4
audit, not a word count.

The folder is the module; this is the whole declaration — the tile,
the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "pitch",
    "title": "Pitch",
    "emoji": "🎵",
    "href": "/pitch",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 50},
    "home": True,
    "gate": "audit_v4",
}
