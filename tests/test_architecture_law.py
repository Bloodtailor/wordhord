"""The law of the layout, enforced.

Three laws live here, and every one of them was prose that turned out to be
false before it was a test:

1. **The layer chain.** Dependencies point one way. This was written in the
   rail as "the engine imports core only" while the engine imported
   `app/services/` at twenty call sites, for years.
2. **Rooms never import rooms.**
3. **Rooms never name a spine table** — they go through a service.
"""
from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
ROUTES = APP / "web" / "routes"

# --------------------------------------------------------- the layer chain
# Each layer may import itself and everything BELOW it. Nothing else.
# `main.py` and `audits.py` are the composition root and sit above all of
# it, which is exactly why they are not in a layer.
LAYERS = ["core", "platform", "engine", "services", "web"]
ALLOWED = {name: set(LAYERS[:i + 1]) for i, name in enumerate(LAYERS)}


def _layer_of(path: Path) -> str | None:
    rel = path.relative_to(APP).parts
    return rel[0] if rel and rel[0] in ALLOWED else None


def _app_imports(tree: ast.AST) -> set[str]:
    """Which app layers this file reaches for, at any depth — a deferred
    import inside a function is still a dependency."""
    found = set()
    for node in ast.walk(tree):
        mods = []
        if isinstance(node, ast.ImportFrom) and node.module:
            mods = [node.module]
            if node.module == "app":
                mods = [f"app.{a.name}" for a in node.names]
        elif isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        for m in mods:
            parts = m.split(".")
            if len(parts) >= 2 and parts[0] == "app" and parts[1] in ALLOWED:
                found.add(parts[1])
    return found


# The engine still reaches up into services in these files: they fetch
# their own learner context and persist their own output, which is
# orchestration and belongs to a service. Step 5c-2 of the module plan is
# emptying this list — the reader, the drill batch, the eavesdrop and the
# listening episode now take a `LearnerContext` and hand an envelope back,
# with `services/authoring.py` doing the gathering and the storing.
#
# What is left is the two hardest: the drill SET generators (which build
# their own four-part prompt context) and the two-pass chat machinery. The
# list may only shrink — a new file fails immediately, and a file that has
# been fixed must be struck off.
INVERSION_DEBT = {
    "engine/generators/drill_sets.py": {"services"},
    "engine/twopass.py": {"services"},
}


def _upward_imports() -> dict[str, set[str]]:
    found = {}
    for py in sorted(APP.rglob("*.py")):
        layer = _layer_of(py)
        if layer is None:
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"))
        up = _app_imports(tree) - ALLOWED[layer]
        if up:
            found[py.relative_to(APP).as_posix()] = up
    return found


def test_layers_only_depend_downward():
    actual = _upward_imports()
    offenders = {f: sorted(up - INVERSION_DEBT.get(f, set()))
                 for f, up in actual.items()
                 if up - INVERSION_DEBT.get(f, set())}
    assert not offenders, (
        "the layer chain runs core → platform → engine → services → web, and "
        f"these imports point back up it: {offenders}")


def test_the_inversion_debt_is_honest():
    """A file that has been inverted must be struck from the list, or the
    ratchet stops meaning anything."""
    actual = _upward_imports()
    stale = {f: sorted(up - actual.get(f, set()))
             for f, up in INVERSION_DEBT.items()
             if up - actual.get(f, set())}
    assert not stale, (
        f"INVERSION_DEBT lists imports that are already gone: {stale}")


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
# Step 5a made this a ratchet over 61 measured violations. Step 5b cleared
# every one of them, so it is now simply the law: the allowlist below is
# the complete set of tables any room may name, and anything else fails.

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


def _model_names(tree: ast.AST) -> set[str]:
    """Every model a file names, however it reached for it: a direct
    `from app.core.models import X`, or an `import app.core.models` /
    `from app.core import models` followed by `models.X` — the obvious way
    around an import-only check."""
    names: set[str] = set()
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "app.core.models":
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module == "app.core":
            aliases |= {a.asname or a.name for a in node.names
                        if a.name == "models"}
        elif isinstance(node, ast.Import):
            aliases |= {a.asname for a in node.names
                        if a.name == "app.core.models" and a.asname}
    if aliases:
        names |= {n.attr for n in ast.walk(tree)
                  if isinstance(n, ast.Attribute)
                  and isinstance(n.value, ast.Name) and n.value.id in aliases}
    return names


def _spine_tables() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for py in sorted(ROUTES.glob("*.py")):
        if py.name == "__init__.py":
            continue
        tables = _model_names(ast.parse(py.read_text(encoding="utf-8")))
        tables -= OWN_TABLES.get(py.stem, set())
        if tables:
            found[py.stem] = sorted(tables)
    return found


def test_no_room_reaches_past_services_into_the_spine():
    offenders = _spine_tables()
    assert not offenders, (
        f"rooms reaching past the services into the spine: {offenders} — go "
        f"through app/services/ instead. `cards.py`, `content_pool.py`, "
        f"`lexicon.py`, `transcript.py` and `profiles.py` are the shape: "
        f"name the operation the room performs, not the table.")


def test_every_own_table_is_still_owned():
    """The allowlist is the room's own activity table — if a room stops
    using one, the entry goes, or the law quietly loosens."""
    stale = {}
    for room, tables in OWN_TABLES.items():
        py = ROUTES / f"{room}.py"
        used = _model_names(ast.parse(py.read_text(encoding="utf-8"))) \
            if py.exists() else set()
        if tables - used:
            stale[room] = sorted(tables - used)
    assert not stale, (
        f"OWN_TABLES allows tables these rooms no longer name: {stale}")
