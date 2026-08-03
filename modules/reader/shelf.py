"""The shelf — everything the learner can pick up right now.

The canon says what *could* be read; this says what has been written. Rows
are grouped into stories: `content.retelling_of` groups attempts at a work,
`content.story_id` groups the chapters of ONE attempt. Pre-v6 rows have no
story_id, so each becomes its own `legacy:` one-chapter story and is never
offered a continuation.
"""
from __future__ import annotations

from app.core.db import get_state, session_scope
from app.services import content_pool

from . import canon as canon_svc


def _chapter_no(row) -> int:
    return (row.envelope.get("meta") or {}).get("reader", {}).get("chapter", 1)


def _entry(story_id: str, rows: list, positions: dict) -> dict:
    """One line on the shelf: the story, at its latest chapter."""
    latest = rows[-1]
    meta = (latest.envelope.get("meta") or {}).get("reader") or {}
    return {"story_id": story_id, "content_id": latest.id, "kind": "story",
            "title": meta.get("story_title") or meta.get("chapter_title")
                     or meta.get("title", ""),
            "chapter": meta.get("chapter", 1), "chapter_count": len(rows),
            # pre-v6 rows have no story_id to chain from — no continue
            "has_next": bool(meta.get("has_next"))
            and not story_id.startswith("legacy:"),
            "position": positions.get(latest.id, {}).get("page", 0),
            "known_rate": (latest.difficulty_meta or {}).get("known_rate"),
            "created": latest.created.strftime("%Y-%m-%d")}


def _weaver_entry(row) -> dict:
    """A Weaver story from the wing — readable here, never continued."""
    return {"story_id": "", "content_id": row.id, "kind": "weaver",
            "title": row.text[:24] + "…", "chapter": None,
            "chapter_count": 1, "has_next": False, "position": 0,
            "known_rate": None,
            "created": row.created.strftime("%Y-%m-%d")}


def build(lang: str, user: int) -> dict:
    canon = canon_svc.get(lang)
    entries: list[dict] = []
    versions: dict[str, list[dict]] = {}
    with session_scope() as s:
        mine = content_pool.all_of_kind(s, "reader", lang)
        weaver = content_pool.query(s, "weaver_story", lang, limit=10)
        stories: dict[str, list] = {}
        for c in mine:
            stories.setdefault(c.story_id or f"legacy:{c.id}", []).append(c)
        positions = {c.id: (get_state(s, f"reading_pos:{user}:{c.id}") or {})
                     for c in mine}
        for story_id, rows in stories.items():
            rows.sort(key=lambda r: (_chapter_no(r), r.id))
            entry = _entry(story_id, rows, positions)
            if rows[-1].retelling_of:
                versions.setdefault(rows[-1].retelling_of, []).append(entry)
            entries.append(entry)
        entries += [_weaver_entry(w) for w in weaver]

    for g in canon.get("genres", []):
        for w in g.get("works", []):
            w["versions"] = versions.get(w["id"], [])
    entries.sort(key=lambda e: e["created"], reverse=True)
    return {"genres": canon.get("genres", []),
            "continue_reading": entries,
            "canon_failed": not canon.get("genres")
            and canon.get("generated") is False}
