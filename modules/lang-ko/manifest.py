"""What lang-ko declares about itself.

A language module that is content alone — the first of its kind, and the
shape Q2 (Aaron) predicted: no `hooks.py`, no room, no tables. It exists to
carry authored content in `content/` — the hand-written Hangul curriculum
the Script Garden teaches from, replacing the generated one whose sounds
nobody had checked (the measured defect: 그 synthesized as Japanese).

Delete the folder and Korean degrades to a plain language with no script
curriculum: the Garden says so honestly, and placement skips the script
probe.
"""
from __future__ import annotations

MANIFEST = {
    "id": "lang-ko",
    "kind": "language",
    "language": "ko",
    "title": "Korean",
}
