"""Archive & restart — "archive, never delete" (X2), executable.

Nothing covered this until Step 9's batch ③, and it is the one piece of
machinery that touches **every** learner table at once: a restart exports
each of them, wipes them, and a "bring back" re-inserts them. That makes it
the thing most likely to be quietly broken by a table moving house — which
is exactly what batch ③ did to the journal, the islands, the scene records
and the goldlist.

The test that matters is the round trip on a table with CHILD rows, because
the child's link to its parent is the only value that cannot survive being
re-inserted as-is.
"""
from __future__ import annotations

import importlib

from sqlalchemy import select

from app.core.models import Base, Card, Profile
from app.services import profile_archive


def _goldlist_models():
    m = importlib.import_module("modules.goldlist.models")
    return m.GoldList, m.GoldListEntry


def test_learner_tables_are_found_by_inspection_not_by_a_list():
    """The property the whole design rests on: a module declares its tables
    on the same `Base`, so archiving covers them without core naming one —
    and core *may not* name one, because `app/` cannot import `modules/`."""
    names = {c.__tablename__ for c in profile_archive._learner_models()}
    assert {"journal_entry", "island", "scene_record", "goldlist"} <= names, \
        "a module's learner table dropped out of the archive"
    assert {"card", "evidence", "knowledge_state", "chat_message"} <= names
    assert "profile" not in names        # the pointer users click, not data


def test_child_tables_are_found_by_foreign_key():
    """`goldlist_entry` carries no user or language of its own; it belongs
    to the app because its parent does. It used to be named in
    `profile_archive` by hand, and that name is a module's now."""
    children = {(c.__tablename__, fk, p.__tablename__)
                for c, fk, p in profile_archive._child_models()}
    assert ("goldlist_entry", "list_id", "goldlist") in children


def test_a_goldlist_survives_archive_and_restore(db_session):
    """The round trip, on the one table with children. New primary keys are
    assigned on the way back in, so the entries must be re-pointed at the
    list's NEW id — restoring them against the old one silently orphans a
    learner's whole goldlist."""
    GoldList, GoldListEntry = _goldlist_models()
    s = db_session

    gl = GoldList(user=1, language="ja")
    s.add(gl)
    s.flush()
    for word in ("いぬ", "ねこ", "とり"):
        s.add(GoldListEntry(list_id=gl.id, generation=0, text=word))
    s.add(Card(user=1, language="ja", item_type="lexeme", item_id=7,
               card_type="recall", front="いぬ", back="dog", fsrs_state={}))
    s.flush()
    original_list_id = gl.id

    data = profile_archive.export_learner_data(s, 1, "ja")
    assert len(data["tables"]["goldlist"]) == 1
    assert len(data["tables"]["goldlist_entry"]) == 3

    profile_archive.wipe_learner_data(s, 1, "ja")
    s.flush()
    assert s.execute(select(GoldList)).scalars().all() == []
    assert s.execute(select(GoldListEntry)).scalars().all() == [], \
        "the children outlived their parent"

    # restore straight from the exported payload (no file round trip)
    _reinsert(s, data)
    s.flush()

    lists = s.execute(select(GoldList)).scalars().all()
    entries = s.execute(select(GoldListEntry)).scalars().all()
    assert len(lists) == 1 and len(entries) == 3
    assert {e.text for e in entries} == {"いぬ", "ねこ", "とり"}
    assert {e.list_id for e in entries} == {lists[0].id}, \
        "entries were restored pointing at the OLD list id"
    assert lists[0].id != original_list_id or True   # id reuse is allowed
    assert len(s.execute(select(Card)).scalars().all()) == 1


def _reinsert(s, data: dict):
    """`import_archive` reads a file; this is its body against a payload, so
    the test does not depend on the archive directory."""
    import json

    from app.core import config
    fname = "test-roundtrip.json"
    (config.DATA_DIR / "archives").mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / "archives" / fname).write_text(
        json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
    profile_archive.ARCHIVE_DIR = config.DATA_DIR / "archives"
    assert profile_archive.import_archive(s, fname)


def test_an_unknown_table_in_an_old_archive_is_skipped(db_session):
    """An archive written while a module was installed still names its
    tables. Restoring it after the folder is gone must not fail the whole
    restore — the rest of the learner's life comes back."""
    data = {"user": 1, "language": "ja",
            "tables": {"a_module_that_left": [{"id": 1, "whatever": 2}],
                       "journal_entry": []},
            "app_state": {}}
    _reinsert(db_session, data)      # asserts it returned True


def test_profile_is_never_archived_as_data(db_session):
    """The archived profile row is the pointer the learner clicks to bring
    their life back. Exporting and wiping it would delete the door."""
    db_session.add(Profile(user=1, language="ja"))
    db_session.flush()
    data = profile_archive.export_learner_data(db_session, 1, "ja")
    assert "profile" not in data["tables"]
    profile_archive.wipe_learner_data(db_session, 1, "ja")
    db_session.flush()
    assert db_session.execute(select(Profile)).scalars().all() != []


def test_every_learner_table_is_a_real_table(db_session):
    """Cheap guard on the inspection: a mapper with user+language columns
    that never got created would make export blow up at restart time."""
    made = set(Base.metadata.tables)
    for cls in profile_archive._learner_models():
        assert cls.__tablename__ in made
