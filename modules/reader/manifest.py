"""What the Reader declares about itself. The registry reads this file and
nothing else — no name list, no label table, no threshold table.

150 familiar+ words is not a reward gate: below it a generated chapter is
mostly words the reader has never met, and the room does not work. The
module owns the number (Aaron, A2). `/dev`'s "open every room" is how it
gets skipped for testing.
"""
from __future__ import annotations

MANIFEST = {
    "id": "reader",
    "title": "Reader",
    "emoji": "📖",
    "href": "/reader",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 150},
    "home": True,
}
