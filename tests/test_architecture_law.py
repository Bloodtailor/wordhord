"""The law of the layout: activities NEVER import each other — they import
services/ and engine/ only (App Map §8, enforced here)."""
from __future__ import annotations

import ast
from pathlib import Path

ACTIVITIES = Path(__file__).resolve().parents[1] / "app" / "activities"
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
    for base in (ACTIVITIES, ROUTES):
        for py in base.rglob("*.py"):
            if py.name == "__init__.py":
                continue
            for mod in _imports(py):
                if mod.startswith("app.activities") or \
                        mod.startswith("app.web.routes"):
                    # a room may import its own package helpers (games._foundation)
                    own = py.stem
                    if mod in (f"app.web.routes.{own}", f"app.activities.{own}") \
                            or mod.startswith(f"app.web.routes.{own}._"):
                        continue
                    offenders.append(f"{py.relative_to(base)} imports {mod}")
    assert not offenders, "rooms talking to rooms: " + "; ".join(offenders)


def test_copy_never_uses_banned_words():
    from app.services.localization import EN_STRINGS, voice_check
    bad = {k: voice_check(v) for k, v in EN_STRINGS.items() if voice_check(v)}
    assert not bad, bad
