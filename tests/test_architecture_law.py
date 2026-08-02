"""The law of the layout: rooms NEVER import each other — they import
services/ and engine/ only (App Map §8, enforced here)."""
from __future__ import annotations

import ast
from pathlib import Path

ROUTES = Path(__file__).resolve().parents[1] / "app" / "web" / "routes"


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_no_room_imports_room():
    offenders = []
    for py in ROUTES.rglob("*.py"):
        if py.name == "__init__.py":
            continue
        for mod in _imports(py):
            if mod.startswith("app.web.routes"):
                # a room may import its own package helpers (games._foundation)
                own = py.stem
                if mod == f"app.web.routes.{own}" or \
                        mod.startswith(f"app.web.routes.{own}._"):
                    continue
                offenders.append(f"{py.relative_to(ROUTES)} imports {mod}")
    assert not offenders, "rooms talking to rooms: " + "; ".join(offenders)


def test_copy_never_uses_banned_words():
    from app.services.localization import EN_STRINGS, voice_check
    bad = {k: voice_check(v) for k, v in EN_STRINGS.items() if voice_check(v)}
    assert not bad, bad


# --------------------------------------------------------- the spine law
# A room may reach into its OWN activity table. The spine — the lexicon, the
# evidence log, knowledge, content, cards, queues, chat, profiles — is shared,
# so it is reached through `app/services/` and never through the ORM directly.
# The reason is the module plan: a room that queries spine tables by hand
# cannot be lifted into `modules/<id>/` without dragging the schema with it.
#
# This is a RATCHET, not a wish. The rooms below still reach past the
# services; they are listed so the number can only shrink. Migrating a room
# means deleting its entry — and a room that appears here for the first time,
# or grows a new table, fails immediately.

OWN_TABLES = {
    "goldlist": {"GoldList", "GoldListEntry"},
    "islands": {"Island"},
    "journal": {"JournalEntry"},
    "roleplay": {"SceneRecord"},
    "dojo": {"PronArchive"},
    "placement": {"PlacementRecord"},
    # ja-module tables; they move with the room in Step 8 of the module plan
    "kanji_genesis": {"Kanji", "Component"},
}

# Step 5a baseline, measured 2026-08-02. Shrink it; never extend it.
SPINE_DEBT = {
    "atlas": {"BlackBook", "Evidence", "KnowledgeState", "Lexeme",
              "LexemeKanji", "Queue", "Sense"},
    "basics_chat": {"ChatMessage", "KnowledgeState", "Lexeme"},
    "bidirectional": {"Content"},
    "black_book": {"BlackBook", "Evidence", "Lexeme"},
    "chat": {"Card", "ChatMessage", "Profile"},
    "dev": {"Celebration", "ChatMessage", "KnowledgeState", "Lexeme",
            "Queue", "Sense"},
    "dojo": {"Content"},
    "drills": {"Content"},
    "eavesdropper": {"Content", "GrammarPoint"},
    "flashcards": {"Card", "Kanji", "Lexeme", "LexemeKanji", "Queue", "Sense"},
    "home": {"BlackBook", "Evidence", "KnowledgeState", "PlacementRecord",
             "Profile", "User"},
    "islands": {"ChatMessage"},
    "journal": {"Content", "Memory"},
    "kanji_genesis": {"Card", "Lexeme"},
    "listening": {"Content"},
    "media": {"Lexeme", "Sense"},
    "onboarding": {"Language", "Profile", "User"},
    "pimsleur": {"Content", "User"},
    "placement": {"Profile"},
    "reader": {"Content"},
    "settings": {"Evidence", "Language", "Lexeme", "Profile", "User"},
    "word_services": {"ChatMessage", "Content"},
}


def _spine_imports() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for py in sorted(ROUTES.glob("*.py")):
        if py.name == "__init__.py":
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"))
        tables = {a.name for node in ast.walk(tree)
                  if isinstance(node, ast.ImportFrom)
                  and node.module == "app.core.models"
                  for a in node.names}
        tables -= OWN_TABLES.get(py.stem, set())
        if tables:
            found[py.stem] = tables
    return found


def test_no_room_reaches_past_services_into_the_spine():
    actual = _spine_imports()
    new_rooms = sorted(set(actual) - set(SPINE_DEBT))
    grew = {room: sorted(actual[room] - SPINE_DEBT[room])
            for room in actual if room in SPINE_DEBT
            and actual[room] - SPINE_DEBT[room]}
    assert not new_rooms, (
        f"rooms newly reaching into the spine: {new_rooms} — go through "
        f"app/services/ instead (see app/services/cards.py for the shape)")
    assert not grew, (
        f"rooms reaching into MORE spine tables than before: {grew} — go "
        f"through app/services/ instead")


def test_the_spine_debt_list_is_honest():
    """A room that has been migrated must be struck from the list, or the
    ratchet stops meaning anything."""
    actual = _spine_imports()
    stale = {room: sorted(SPINE_DEBT[room] - actual.get(room, set()))
             for room in SPINE_DEBT
             if SPINE_DEBT[room] - actual.get(room, set())}
    assert not stale, (
        "SPINE_DEBT lists imports that are already gone — delete them so the "
        f"ratchet keeps its teeth: {stale}")
