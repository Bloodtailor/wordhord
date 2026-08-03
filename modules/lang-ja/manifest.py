"""What lang-ja declares about itself.

A language module is not a room: no tile, no href, no unlock. It says which
language it serves, and the registry hands its `hooks.py` to
`platform/language_modules.py` at the composition root.
"""
from __future__ import annotations

MANIFEST = {
    "id": "lang-ja",
    "kind": "language",
    "language": "ja",
    "title": "Japanese",
}
