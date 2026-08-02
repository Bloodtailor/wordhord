"""A room is declared ONCE, and deleting it removes it completely.

This is the module contract, tested before there are modules: a room's file
carries its own manifest, so the app has no list to fall out of step with.
Delete the file and the room leaves no tile, no threshold, no dead link, and
nothing 500s.

The deletion cases run the registry against a temporary copy of the routes
package rather than deleting Aaron's files.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

from app.web import registry

REPO = Path(__file__).resolve().parents[1]
ROUTES = REPO / "app" / "web" / "routes"


@pytest.fixture(autouse=True)
def fresh_registry():
    registry.reset()
    yield
    registry.reset()


# ------------------------------------------------------- the manifests hold

def test_every_room_declares_a_complete_manifest():
    for m in registry.manifests():
        for key in registry.REQUIRED:
            assert m.get(key) is not None or key == "unlock", \
                f"{m['module']}: MANIFEST[{key!r}] is missing"
        assert m["kind"] in ("room", "core", "language"), m
        assert m["wing"] in ("beginner", "main", "both"), m
        assert isinstance(m["unlock"], dict), m


def test_room_ids_are_unique():
    ids = [m["id"] for m in registry.manifests()]
    assert len(ids) == len(set(ids)), f"duplicate room ids: {ids}"


def test_every_route_module_is_declared():
    """A route file with a router but no manifest is invisible to Home, the
    unlock tree and the deletion test — the exact drift this replaced."""
    declared = {m["module"] for m in registry.manifests()}
    loaded = {name for name, _ in registry.routers()}
    assert loaded - declared == set(), \
        f"route modules with no MANIFEST: {sorted(loaded - declared)}"


def test_the_real_thresholds_are_in_force():
    """These were lowered to ≤50 for testing and survived only in `# was N`
    comments. The design values (docs/04) are the shipped values now; the
    way to skip them is DEV_UNLOCK_ALL, not editing them."""
    rules = registry.unlock_rules()
    for room, expected in (("reader", 150), ("eavesdropper", 300),
                           ("islands", 200), ("journal", 200),
                           ("roleplay", 150), ("pimsleur", 100),
                           ("bidirectional", 100), ("extensive_listening", 100),
                           ("kanji_genesis", 75), ("dojo", 50),
                           ("goldlist", 50), ("stranger", 50), ("pitch", 50),
                           ("reorder", 40), ("cloze", 30), ("daily_set", 30),
                           ("dictation", 20)):
        assert rules[room]["familiar_plus"] == expected, \
            f"{room} should unlock at {expected} familiar+"
    assert rules["flashcards"]["queued"] == 10
    assert rules["kanji_genesis"]["kanji_bearing"] == 25
    assert rules["pitch"]["gate"] == "audit_v4"
    for always_open in ("atlas", "black_book", "chat"):
        assert rules[always_open] == {}, f"{always_open} must never gate"


# --------------------------------------------------- the testing bypass

def test_dev_unlock_all_opens_everything(db_session, monkeypatch):
    """The switch that replaced editing thresholds down. With it on, every
    room reports open however few words the learner has."""
    from app.core import config
    from app.core.db import set_state
    from app.services import unlocks

    monkeypatch.setattr(unlocks, "_rules_provider", registry.unlock_rules)
    monkeypatch.setattr(config, "DEV_UNLOCK_ALL", False)

    shut = unlocks.unlocked(db_session, 1, "ja")
    assert shut["reader"] is False and shut["eavesdropper"] is False
    assert shut["atlas"] is True          # no precondition, always open

    set_state(db_session, unlocks.DEV_UNLOCK_STATE_KEY, {"on": True})
    wide = unlocks.unlocked(db_session, 1, "ja")
    assert all(wide.values()), "every room should be open"
    assert wide["eavesdropper"] is True   # the 300-word room, with 0 words

    set_state(db_session, unlocks.DEV_UNLOCK_STATE_KEY, {"on": False})
    assert unlocks.unlocked(db_session, 1, "ja")["reader"] is False


def test_the_env_var_sets_the_launch_default(db_session, monkeypatch):
    from app.core import config
    from app.services import unlocks
    monkeypatch.setattr(unlocks, "_rules_provider", registry.unlock_rules)
    monkeypatch.setattr(config, "DEV_UNLOCK_ALL", True)
    assert unlocks.unlocked(db_session, 1, "ja")["reader"] is True


# ------------------------------------------------ deleting a room's file

def _registry_without(tmp_path, monkeypatch, drop: str):
    """Point the registry at a copy of routes/ with one room removed."""
    pkg = tmp_path / "routes_copy"
    shutil.copytree(ROUTES, pkg, ignore=shutil.ignore_patterns("__pycache__"))
    (pkg / f"{drop}.py").unlink()
    monkeypatch.syspath_prepend(str(tmp_path))
    for name in list(sys.modules):
        if name.startswith("routes_copy"):
            del sys.modules[name]

    import pkgutil
    def sources():
        return [(n, f"routes_copy.{n}")
                for _, n, _ in pkgutil.iter_modules([str(pkg)])]

    monkeypatch.setattr(registry, "_module_sources", sources)
    registry.reset()
    return registry


@pytest.mark.parametrize("room", ["reader", "pimsleur", "goldlist", "drills"])
def test_a_deleted_room_disappears_everywhere(tmp_path, monkeypatch, room):
    reg = _registry_without(tmp_path, monkeypatch, room)
    gone = {"reader": ["reader"], "pimsleur": ["pimsleur"],
            "goldlist": ["goldlist"],
            "drills": ["cloze", "reorder", "stranger", "dictation"]}[room]

    ids = {m["id"] for m in reg.manifests()}
    rules = reg.unlock_rules()
    tiles = {m["id"] for m in reg.home_rooms()}
    for room_id in gone:
        assert room_id not in ids, f"{room_id} still declared"
        assert room_id not in rules, f"{room_id} still has a threshold"
        assert room_id not in tiles, f"{room_id} still shows a Home tile"
        # no dead link: the label falls back rather than pointing nowhere
        assert reg.label(room_id) == (room_id, "#")

    # and the rest of the app is untouched
    assert "chat" in ids and "atlas" in ids
    assert len(reg.routers()) > 20


def test_the_app_still_builds_with_a_room_missing(tmp_path, monkeypatch):
    """The whole point: no crash, and the unlock evaluation simply has one
    fewer room in it."""
    reg = _registry_without(tmp_path, monkeypatch, "reader")
    from app.services import unlocks
    monkeypatch.setattr(unlocks, "_rules_provider", reg.unlock_rules)
    assert "reader" not in unlocks.rules()
    assert "cloze" in unlocks.rules()


# ------------------------------------------------- the card deck is shared

def test_home_never_promises_cards_flashcards_will_not_serve(db_session):
    """Home and the Daily Set each ran their own due-count query, and
    neither excluded the component deck — Home advertised 492 cards while
    Flashcards could serve 91. One query, one meaning."""
    import datetime as dt

    from app.core.models import Card
    from app.services import cards

    past = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
    for item_type, n in (("lexeme", 3), ("component", 7), ("pattern", 1)):
        for i in range(n):
            db_session.add(Card(user=1, language="ja", item_type=item_type,
                                item_id=i, card_type="recall", front="x",
                                back="y", fsrs_state={}, due=past))
    db_session.commit()

    assert cards.due_count(db_session, 1, "ja") == 4      # 3 lexeme + 1 pattern
    assert cards.component_due_count(db_session, 1, "ja") == 7
    served = cards.due(db_session, 1, "ja")
    assert len(served) == cards.due_count(db_session, 1, "ja")
    assert all(c.item_type != "component" for c in served)
