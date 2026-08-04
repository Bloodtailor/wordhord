"""What journal declares about itself.

A daily writing habit with a teacher's reply: write what you did,
get it back gently corrected and answered.

The folder is the module; this dict is the whole declaration — the
tile, the href, and the room's own unlock precondition (A2).
"""
from __future__ import annotations

MANIFEST = {
    "id": "journal",
    "title": "Journal",
    "emoji": "📔",
    "href": "/journal",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 200},
    "home": True,
}
