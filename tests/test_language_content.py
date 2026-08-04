"""Authored language content: the seam, and the wing pool built from it.

Q2 (Aaron): the Beginner Wing reads authored content from
`modules/lang-<code>/content/` and never generates its own. These tests pin
the three behaviours that make that safe: a missing file is an honest
absence, a changed file re-imports by itself, and a pool that predates
authored content (no fingerprint) is left exactly as the learner has it.
"""
from __future__ import annotations

import json

import pytest

from app.core.db import get_state, init_db, session_scope, set_state
from app.platform import language_content
from app.services import wing_pool


@pytest.fixture()
def content_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(language_content, "MODULES_DIR", tmp_path)
    return tmp_path


def _write_pool(content_dir, lang: str, words: list[dict]):
    d = content_dir / f"lang-{lang}" / "content" / "wing"
    d.mkdir(parents=True, exist_ok=True)
    p = d / "pool.json"
    p.write_text(json.dumps({"words": words}, ensure_ascii=False),
                 encoding="utf-8")
    return p


# ------------------------------------------------------------- the seam

def test_missing_content_is_none_not_an_error(content_dir):
    assert language_content.content_path("zz", "script.json") is None
    assert language_content.load_json("zz", "wing", "pool.json") is None
    assert language_content.fingerprint("zz", "wing", "pool.json") == ""


def test_a_malformed_file_raises_for_its_author(content_dir):
    """Authored content is a work product: a typo must reach its author,
    not be silently read as "not installed"."""
    d = content_dir / "lang-zz" / "content"
    d.mkdir(parents=True)
    (d / "script.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(Exception):
        language_content.load_json("zz", "script.json")


def test_the_fingerprint_tracks_the_file(content_dir):
    p = _write_pool(content_dir, "zz", [])
    fp1 = language_content.fingerprint("zz", "wing", "pool.json")
    assert fp1
    p.write_text(json.dumps({"words": [{"lemma": "extra"}]}),
                 encoding="utf-8")
    assert language_content.fingerprint("zz", "wing", "pool.json") != fp1


# ------------------------------------------------------------- the pool

WORDS = [
    {"lemma": "sol", "reading": "sol", "kana": "sol", "pos": "noun",
     "gloss_en": "sun", "emoji": "☀️"},
    {"lemma": "luna", "reading": "luna", "kana": "luna", "pos": "noun",
     "gloss_en": "moon", "emoji": "🌙"},
]


def test_no_pool_anywhere_is_an_honest_empty(content_dir):
    """No authored file, no cache: the games get an empty feed and show
    their empty state — nothing generates 60 unchecked words on demand."""
    init_db()
    pool = wing_pool.ensure_pool("zz")
    assert pool["ids"] == [] and pool["emoji"] == {}


def test_an_authored_pool_imports_once_and_reimports_on_change(content_dir):
    init_db()                      # "de" is a seeded language; "zz" is not
    p = _write_pool(content_dir, "de", WORDS)
    pool = wing_pool.ensure_pool("de")
    assert len(pool["ids"]) == 2
    assert set(pool["emoji"].values()) == {"☀️", "🌙"}
    assert pool["src"] == language_content.fingerprint(
        "de", "wing", "pool.json")

    # unchanged file → the cache answers (same ids, no re-import)
    assert wing_pool.ensure_pool("de")["ids"] == pool["ids"]

    # a revised file re-imports by itself; identity dedupes, so the
    # original words keep their lexeme ids and the new one is added
    data = {"words": WORDS + [{"lemma": "mar", "reading": "mar",
                               "kana": "mar", "pos": "noun",
                               "gloss_en": "sea", "emoji": "🌊"}]}
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    again = wing_pool.ensure_pool("de")
    assert len(again["ids"]) == 3
    assert set(pool["ids"]) <= set(again["ids"])


def test_a_pre_authored_cache_is_respected_as_is(content_dir):
    """A `wing_pool:*` cache with no fingerprint predates authored content
    — the learner's lexeme ids point into it. Even with an authored file
    present it is served untouched; re-importing under them is the
    author's decision (ship a file where none was), not a refactor's."""
    init_db()
    legacy = {"emoji": {"7": "🐟"}, "kana": {"7": "さかな"}, "ids": [7]}
    with session_scope() as s:
        set_state(s, "wing_pool:zu", legacy)
    _write_pool(content_dir, "zu", WORDS)
    assert wing_pool.ensure_pool("zu") == legacy
    with session_scope() as s:
        assert get_state(s, "wing_pool:zu") == legacy
