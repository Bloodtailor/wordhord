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
manifests. When these move to `modules/<id>/manifest.py` in Step 6, only
`_module_sources()` changes.

**The unlock threshold is the module's own** (Aaron, A2): a threshold is a
precondition for the activity to work, not a reward gate, so it belongs to
the thing it gates. There is no central override table any more.

Discovery is lazy: route modules import this registry back, and importing
them from this module's body would deadlock the import.
"""
from __future__ import annotations

import importlib
import pkgutil

_cache: list[dict] | None = None
_routers: list[tuple[str, object]] | None = None

REQUIRED = ("id", "title", "emoji", "href", "kind", "wing", "unlock")


def _module_sources():
    """Where manifests live. Step 6 adds `modules/*/manifest.py` here."""
    from app.web import routes
    return [(name, f"app.web.routes.{name}")
            for _, name, _ in pkgutil.iter_modules(routes.__path__)]


def _discover():
    global _cache, _routers
    if _cache is not None:
        return
    found: list[dict] = []
    routers: list[tuple[str, object]] = []
    for name, dotted in _module_sources():
        try:
            mod = importlib.import_module(dotted)
        except ModuleNotFoundError:
            continue          # a broken room never takes the house down
        router = getattr(mod, "router", None)
        if router is not None:
            routers.append((name, router))
        raw = getattr(mod, "MANIFEST", None)
        if raw is None:
            continue
        for m in (raw if isinstance(raw, list) else [raw]):
            missing = [k for k in REQUIRED if k not in m]
            if missing:
                raise ValueError(
                    f"{dotted}: MANIFEST is missing {missing}")
            found.append({**m, "module": name})
    _cache = found
    _routers = routers


def reset():
    """Forget what was discovered — for tests that build a modified app."""
    global _cache, _routers
    _cache = _routers = None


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
    import the web layer, so the composition root wires them together."""
    return {m["id"]: dict(m["unlock"], **({"gate": m["gate"]} if m.get("gate")
                                          else {}))
            for m in manifests()}


def home_rooms() -> list[dict]:
    """Rooms that belong in Home's unlock tree, in declaration order."""
    return [m for m in manifests() if m.get("home")]
