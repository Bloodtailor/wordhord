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

REPO = Path(__file__).resolve().parents[1]
APP = REPO / "app"
ROUTES = APP / "web" / "routes"
MODULES = REPO / "modules"


def _module_files() -> list[Path]:
    return [p for p in sorted(MODULES.rglob("*.py"))
            if "__pycache__" not in p.parts and "tests" not in p.parts]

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


def _upward_imports() -> dict[str, list[str]]:
    found = {}
    for py in sorted(APP.rglob("*.py")):
        layer = _layer_of(py)
        if layer is None:
            continue
        tree = ast.parse(py.read_text(encoding="utf-8"))
        up = _app_imports(tree) - ALLOWED[layer]
        if up:
            found[py.relative_to(APP).as_posix()] = sorted(up)
    return found


def test_layers_only_depend_downward():
    """No exceptions, and there is no list to add one to.

    Step 5c-1 built the chain and started this as a ratchet over five
    engine files that reached up into `app/services/` to fetch their own
    context and store their own output. Step 5c-2 inverted all five, so
    the ratchet is gone and this is simply the law.
    """
    offenders = _upward_imports()
    assert not offenders, (
        "the layer chain runs core → platform → engine → services → web, and "
        f"these imports point back up it: {offenders}\n"
        "A generator takes a context and returns an envelope; the service "
        "that called it does the gathering and the storing "
        "(see app/services/authoring.py).")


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


# ------------------------------------------------------- the module law
# A drop-in module sits where a room sits: on top of the whole chain. It may
# use `app/`, it may use itself, and that is all. The two directions that
# would break "delete the folder and the app is fine" are the ones tested.

def test_app_never_imports_a_module():
    """The core must not depend on a drop-in. Discovery is by NAME —
    `registry._module_sources()` builds dotted paths from what is on disk —
    precisely so that nothing in `app/` has a module in its import graph."""
    offenders = []
    for py in sorted(APP.rglob("*.py")):
        for mod in _imports(py):
            if mod == "modules" or mod.startswith("modules."):
                offenders.append(f"{py.relative_to(REPO).as_posix()} -> {mod}")
    assert not offenders, (
        "app/ imports a drop-in module, so deleting its folder would break "
        f"the core: {offenders}")


def test_a_module_never_imports_a_room_or_another_module():
    """Rooms never import rooms — the law does not weaken because a room
    moved into its own folder."""
    offenders = []
    for py in _module_files():
        parts = py.relative_to(MODULES).parts
        own = parts[0]
        rel = py.relative_to(REPO).as_posix()
        for mod in _imports(py):
            if mod.startswith("app.web.routes"):
                offenders.append(f"{rel} -> {mod}")
            if mod.startswith("modules.") and mod.split(".")[1] != own:
                offenders.append(f"{rel} -> {mod}")
        # `from ..other import x` is the same reach with a shorter spelling.
        # A module may be several packages deep (lang-ja carries a `kanji/`
        # package), so what counts is whether the dots CLIMB OUT of the
        # module folder: from `modules/<id>/a/b.py`, level 2 reaches
        # `modules/<id>` and is fine; level 3 reaches `modules/` and is not.
        inside = len(parts) - 1        # packages between the module and here
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level > inside:
                offenders.append(f"{rel} -> {'.' * node.level}"
                                 f"{node.module or ''}")
    assert not offenders, "modules talking to rooms or to each other: " + \
        "; ".join(offenders)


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
    "placement": {"PlacementRecord"},
}
# The list is down to one. The Journal, the Islands, Roleplay and the Goldlist
# each declare their table in their own `modules/<id>/models.py` now (A4), so
# this check — which reads names imported from `app.core.models` — cannot see
# them and does not need to allow them. `placement` is core and stays.
#
# `PronArchive` used to be listed here as the Dojo's own. It is not: the
# Dojo writes it and the learning-profile pass reads it, which makes it the
# app's speaking record rather than one room's activity table — so it stays
# in core and both sides go through `services/pronunciation.py`. That is the
# law working, not an exception to it.
#
# `kanji`, `component` and `lexeme_kanji` used to be listed above as Kanji
# Genesis's own. Step 8 moved them out of `app/core/models.py` entirely, into
# `modules/lang-ja/models.py` (A4) — so there is nothing to allow: this check
# reads names imported from the SPINE, and a module's own tables are not
# there to be named. That is a stronger answer than an allowlist entry.

# `Base` is the declarative base and `now` is a timestamp helper — neither is
# a table. A module's `models.py` needs both to declare its own tables, which
# is the whole of A4; allowing them ONLY there keeps a room from using them as
# a side door back into the spine.
NOT_TABLES = {"Base", "now"}
BASE_IMPORTERS = {"models.py"}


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
    """Core rooms and drop-in modules alike — the law is what makes a room
    liftable, so it does not stop applying once the room has been lifted."""
    found: dict[str, set[str]] = {}
    rooms = [(py.stem, py) for py in sorted(ROUTES.glob("*.py"))
             if py.name != "__init__.py"]
    rooms += [(py.relative_to(MODULES).parts[0], py) for py in _module_files()]
    for room, py in rooms:
        tables = _model_names(ast.parse(py.read_text(encoding="utf-8")))
        tables -= OWN_TABLES.get(room, set())
        if py.name in BASE_IMPORTERS and MODULES in py.parents:
            tables -= NOT_TABLES
        if tables:
            found.setdefault(py.relative_to(REPO).as_posix(), set())
            found[py.relative_to(REPO).as_posix()] |= tables
    return {k: sorted(v) for k, v in found.items()}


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
        files = [ROUTES / f"{room}.py"] + \
            [p for p in _module_files()
             if p.relative_to(MODULES).parts[0] == room]
        used: set[str] = set()
        for py in files:
            if py.exists():
                used |= _model_names(ast.parse(py.read_text(encoding="utf-8")))
        if tables - used:
            stale[room] = sorted(tables - used)
    assert not stale, (
        f"OWN_TABLES allows tables these rooms no longer name: {stale}")
