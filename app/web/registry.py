"""The room registry — a room is declared ONCE, in its own file.

A room used to be declared in four places: the name list in `main.py`, the
label table in `render.py`, the threshold table in `config.py`, and Home's
unlock tree. Four places to keep in step, and a room could be half-deleted
in three of them.

Now each route module carries a `MANIFEST` and this module finds it. Nothing
lists the rooms; deleting a room's file removes it from the app — no tile,
no threshold, no dead link, no crash.

    MANIFEST = {
        "id": "reader",          # the unlock/celebration key
        "title": "Reader",
        "emoji": "📖",
        "href": "/reader",
        "kind": "room",          # "room" | "core" | "language"
        "wing": "main",          # "beginner" | "main" | "both"
        "unlock": {"familiar_plus": 150},   # the module's OWN precondition
        "home": True,            # shows in Home's unlock tree
        "gate": "audit_v4",      # optional: a data gate beyond word counts
    }

A module that serves several rooms (drills serves four) declares a LIST of
manifests.

Two places carry rooms, and this file is the only thing that knows both:
`app/web/routes/<room>.py` for the core rooms that never leave, and
`modules/<id>/` for the drop-ins, where `manifest.py` is required and
`router.py` is optional (a language module has hooks and no room). Nothing
in `app/` imports a module — discovery is by name, which is what lets a
folder be deleted.

**The unlock threshold is the module's own** (Aaron, A2): a threshold is a
precondition for the activity to work, not a reward gate, so it belongs to
the thing it gates. There is no central override table any more.

Discovery is lazy: route modules import this registry back, and importing
them from this module's body would deadlock the import.
"""
from __future__ import annotations

import importlib
import pkgutil
import sys

from app.core import config

_cache: list[dict] | None = None
_routers: list[tuple[str, object]] | None = None
_languages: dict[str, str] | None = None      # language code -> hooks module
_model_modules: dict[str, object] = {}        # module id -> its models.py

REQUIRED = ("id", "title", "emoji", "href", "kind", "wing", "unlock")

MODULES_DIR = config.REPO_ROOT / "modules"


def _room_sources():
    """The core rooms: one file per room, MANIFEST and router together."""
    from app.web import routes
    return [(name, f"app.web.routes.{name}", f"app.web.routes.{name}")
            for _, name, _ in pkgutil.iter_modules(routes.__path__)]


def _module_sources():
    """The drop-ins: `modules/<id>/manifest.py`, plus `router.py` if the
    module serves a room. The folder name IS the module id."""
    if not MODULES_DIR.is_dir():
        return []
    # `modules/` is a folder you drop things into, not something installed:
    # make sure it is importable however the app was started.
    if str(config.REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(config.REPO_ROOT))
    return [(p.name, f"modules.{p.name}.manifest", f"modules.{p.name}.router")
            for p in sorted(MODULES_DIR.iterdir())
            if (p / "manifest.py").exists()]


def _import(dotted: str):
    """None if it isn't there — a missing or broken module never takes the
    house down, and an absent `router.py` is a legal module shape."""
    try:
        return importlib.import_module(dotted)
    except ModuleNotFoundError:
        return None


def _discover():
    global _cache, _routers, _languages
    if _cache is not None:
        return
    found: list[dict] = []
    routers: list[tuple[str, object]] = []
    languages: dict[str, str] = {}
    for name, manifest_at, router_at in _room_sources() + _module_sources():
        mod = _import(manifest_at)
        if mod is None:
            continue
        router_mod = mod if router_at == manifest_at else _import(router_at)
        router = getattr(router_mod, "router", None) if router_mod else None
        if router is not None:
            routers.append((name, router))
        raw = getattr(mod, "MANIFEST", None)
        if raw is None:
            continue
        entries = raw if isinstance(raw, list) else [raw]
        # A room declared inside a LANGUAGE module belongs to that language.
        # Kanji Genesis is Japanese's, and a Korean learner should not be
        # offered a tile that opens onto "switch to 日本語". Inherited from
        # the folder's own language declaration rather than repeated on the
        # room, so there is nothing to keep in step.
        owner = next((m.get("language") for m in entries
                      if m.get("kind") == "language"), None)
        for m in entries:
            # A language module is not a room: no tile, no href, no unlock.
            # It declares which language it serves and is reached through
            # `platform/language_modules.py`, never through this list.
            if m.get("kind") == "language":
                if not m.get("language"):
                    raise ValueError(
                        f"{manifest_at}: a language MANIFEST needs 'language'")
                # derived from where the manifest was found, not rebuilt
                # from a literal prefix — tests point discovery at a copy
                languages[m["language"]] = \
                    manifest_at.rsplit(".", 1)[0] + ".hooks"
                continue
            missing = [k for k in REQUIRED if k not in m]
            if missing:
                raise ValueError(
                    f"{manifest_at}: MANIFEST is missing {missing}")
            found.append({**m, "module": name,
                          **({"language": owner} if owner else {})})
    _cache = found
    _routers = routers
    _languages = languages


def reset():
    """Forget what was discovered — for tests that build a modified app."""
    global _cache, _routers, _languages
    _cache = _routers = _languages = None


def language_module(language: str):
    """The `hooks` module of the installed language module for `language`,
    or None. This is what `main.py` hands to `platform.language_modules`
    at the composition root — the platform layer may not import the web
    layer, so the wiring points downward."""
    _discover()
    dotted = (_languages or {}).get(language)
    return _import(dotted) if dotted else None


def module_models() -> list:
    """Every installed module's `models.py`, imported by name.

    A module may own tables (Aaron, A4): additive, versioned by the module
    itself, and left dormant in the database when the folder goes. Core's
    `init_db` creates `models.CORE_TABLES` and nothing else, so this is the
    only path by which a module's schema comes into existence — `main.py`
    calls `ensure_tables()` on each of these right after `init_db()`.

    Kept per module id rather than per dotted path, because **a table can
    only be declared once on the metadata**: `registry.reset()` and the
    tests that point discovery at a copy of `modules/` would otherwise
    import a second declaration of the same tables and SQLAlchemy would
    refuse. In the running app the two are the same thing.
    """
    out = []
    for name, manifest_at, _router_at in _module_sources():
        if name not in _model_modules:
            _model_modules[name] = \
                _import(f"{manifest_at.rsplit('.', 1)[0]}.models")
        mod = _model_modules[name]
        if mod is not None and hasattr(mod, "ensure_tables"):
            out.append(mod)
    return out


def module_buffers() -> list[tuple]:
    """Every installed module's pre-generation buffers, discovered from its
    `buffers.py`: `(kind, target, fill)` where `fill(lang, need) -> int`.

    This is what lets a generator live INSIDE the module it feeds (the
    Reader's chapter pipeline, since Step 10) while the scheduler still
    tops the buffer up: `main.py` hands this to
    `scheduler.set_buffers_provider` at the composition root, the same
    shape as `unlock_rules`. A deleted folder takes its buffers with it,
    so nothing pre-generates for a room that cannot show the result —
    no installed-room check needed, the absence IS the check.
    """
    out: list[tuple] = []
    for _name, manifest_at, _router_at in _module_sources():
        mod = _import(manifest_at.rsplit(".", 1)[0] + ".buffers")
        if mod is not None:
            out.extend(getattr(mod, "BUFFERS", []))
    return out


def manifests() -> list[dict]:
    _discover()
    return list(_cache or [])


def routers() -> list[tuple[str, object]]:
    """(module_name, APIRouter) for every room that loaded."""
    _discover()
    return list(_routers or [])


def by_id(room_id: str) -> dict | None:
    return next((m for m in manifests() if m["id"] == room_id), None)


def label(room_id: str) -> tuple[str, str]:
    """(display label, href) — what Home and the celebrations show."""
    m = by_id(room_id)
    if m is None:
        return (room_id, "#")
    return (f"{m['emoji']} {m['title']}", m["href"])


def unlock_rules() -> dict[str, dict]:
    """{room id: its own precondition} — replaces config.UNLOCK_THRESHOLDS.
    This is what `main.py` hands to `services.unlocks`; services must not
    import the web layer, so the composition root wires them together.

    `language` rides along for a room that belongs to one, so `unlocks` can
    leave it out entirely for a learner studying something else — absent,
    not locked, exactly as a deleted room is.
    """
    return {m["id"]: dict(m["unlock"],
                          **({"gate": m["gate"]} if m.get("gate") else {}),
                          **({"language": m["language"]} if m.get("language")
                             else {}))
            for m in manifests()}


def home_rooms() -> list[dict]:
    """Rooms that belong in Home's unlock tree, in declaration order."""
    return [m for m in manifests() if m.get("home")]
