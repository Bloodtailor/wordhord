"""The Reader's own tests — they live in the module and are deleted with it.

What is worth pinning here is the shelf's grouping, because it is the one
piece of reader logic with two different keys that look alike:
`retelling_of` groups attempts at a work, `story_id` groups the chapters of
one attempt, and a pre-v6 row has neither and must never be offered a
continuation.
"""
from __future__ import annotations

import datetime as dt
import types

from modules.reader import shelf


def _row(cid, story_id, chapter, *, has_next=True, retelling_of="",
         title="桃太郎"):
    return types.SimpleNamespace(
        id=cid, story_id=story_id, retelling_of=retelling_of,
        text="むかしむかし", difficulty_meta={"known_rate": 0.3},
        created=dt.datetime(2026, 8, 2),
        envelope={"meta": {"reader": {"chapter": chapter, "has_next": has_next,
                                      "story_title": title,
                                      "chapter_title": f"第{chapter}章"}}})


def test_a_story_shows_its_latest_chapter():
    rows = [_row(2, "abc", 2), _row(1, "abc", 1)]
    entry = shelf._entry("abc", sorted(rows, key=shelf._chapter_no), {})
    assert entry["chapter"] == 2 and entry["chapter_count"] == 2
    assert entry["content_id"] == 2
    assert entry["title"] == "桃太郎"
    assert entry["has_next"] is True


def test_a_legacy_row_is_never_offered_a_continuation():
    """Pre-v6 rows have no story_id, so there is no chain to continue —
    offering it would generate chapter 2 of nothing."""
    entry = shelf._entry("legacy:7", [_row(7, None, 1, has_next=True)], {})
    assert entry["has_next"] is False
    assert entry["chapter_count"] == 1


def test_the_reading_position_comes_back_with_the_entry():
    entry = shelf._entry("abc", [_row(3, "abc", 1)], {3: {"page": 4}})
    assert entry["position"] == 4
    assert shelf._entry("abc", [_row(3, "abc", 1)], {})["position"] == 0
