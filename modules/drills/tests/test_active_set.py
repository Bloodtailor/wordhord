"""The active-set contract: a drill set you walk away from is still there.

This lived in `tests/test_drill_sets.py` while the drills were a core route.
The GENERATOR is still core (`engine/generators/drill_sets.py`), and its
tests stayed there; what moved here is the room's own promise — serving a
set never forges one, an unfinished set resumes where you left it, and only
an explicit fresh start replaces it. Shipping an empty set is a race, not an
edge case.
"""
from __future__ import annotations

import importlib
import json
from contextlib import contextmanager

import pytest
from app.engine import localtok
from app.services import authoring

dr = importlib.import_module("modules.drills.router")

ja = pytest.mark.skipif(not localtok.available("ja"),
                        reason="sudachipy not installed")


@pytest.fixture()
def wired(db_session, monkeypatch):
    """Route every session_scope the generators touch to the test DB, and
    stub the gap-annotation LLM so no network is needed."""
    from app.engine import annotate
    from app.core.db import set_state
    from app.services import wing_pool
    import app.core.db as core_db

    @contextmanager
    def scope():
        yield db_session
    # `twopass` is NOT in this list any more: the two-pass engine stopped
    # opening sessions when the turn moved to `services/conversation.py`.
    # Neither is the generators package — its last session-opener was the
    # reader chapter, which lives in `modules/reader/chapters.py` now.
    for mod in (authoring, annotate, wing_pool):
        monkeypatch.setattr(mod, "session_scope", scope)
    monkeypatch.setattr(core_db, "session_scope", scope)
    # the known sample falls back to the wing pool when known words are thin
    # (true here — these fixtures seed no lexemes) — pre-cache an empty pool
    # so ensure_pool() never reaches for the real generation LLM.
    set_state(db_session, "wing_pool:ja", {"emoji": {}, "kana": {}, "ids": []})

    def gap_llm(messages):
        import re
        idxs = re.findall(r"^(\d+)\. 「(.+?)」", messages[0]["content"], re.M)
        toks = [{"i": int(i), "gloss_en": f"g-{s}", "band": 3}
                for i, s in idxs]
        return json.dumps({"tokens": toks, "grammar_points": []},
                          ensure_ascii=False)
    monkeypatch.setattr(annotate, "_default_llm", gap_llm)
    return db_session


@ja
def test_active_set_persists_and_resumes(wired, monkeypatch):
    monkeypatch.setattr(dr, "session_scope", authoring.session_scope)
    monkeypatch.setattr(authoring, "kick_drill_refill_async",
                        lambda *a, **k: None)

    def llm(_m):
        return json.dumps({"items": [
            {"sentence": f"これは文{k}です。", "target": f"文{k}",
             "distractors": ["A", "B"]} for k in range(10)]},
            ensure_ascii=False)

    for _ in range(3):   # 30 buffered items: serve/serve-fresh never forge
        authoring.drill_set("cloze", "ja", llm=llm)

    first = dr.drill_set("cloze", "ja", 1)
    assert len(first["items"]) == 10 and first["resume"] is None
    ids = [it["content_id"] for it in first["items"]]

    # leaving unstarted and coming back: SAME set, no regeneration
    again = dr.drill_set("cloze", "ja", 1)
    assert [it["content_id"] for it in again["items"]] == ids
    assert again["resume"] == {"index": 0, "right": 0}

    # mid-set progress survives; resume offer carries position + score
    dr.save_progress("cloze", "ja", 1, index=4, right=3)
    back = dr.drill_set("cloze", "ja", 1)
    assert [it["content_id"] for it in back["items"]] == ids
    assert back["resume"] == {"index": 4, "right": 3}

    # explicit fresh start mid-set: a NEW set
    fresh = dr.drill_set("cloze", "ja", 1, fresh=1)
    assert fresh["resume"] is None
    assert [it["content_id"] for it in fresh["items"]] != ids

    # completing the set clears it: next visit serves another new one
    dr.save_progress("cloze", "ja", 1, index=10, right=8, done=True)
    nxt = dr.drill_set("cloze", "ja", 1)
    assert nxt["resume"] is None
    assert [it["content_id"] for it in nxt["items"]] != \
        [it["content_id"] for it in fresh["items"]]
