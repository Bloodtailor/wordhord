"""The law of the layout: activities NEVER import each other — they import
services/ and engine/ only (App Map §8, enforced here)."""
from __future__ import annotations

import ast
from pathlib import Path

ACTIVITIES = Path(__file__).resolve().parents[1] / "app" / "activities"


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
    for py in ACTIVITIES.rglob("*.py"):
        if py.name == "__init__.py":
            continue
        for mod in _imports(py):
            if mod.startswith("app.activities"):
                # a room may import its own package helpers (games._foundation)
                own_pkg = py.parent.name
                if mod.startswith(f"app.activities.{own_pkg}._") or \
                        mod == f"app.activities.{own_pkg}":
                    continue
                offenders.append(f"{py.relative_to(ACTIVITIES)} imports {mod}")
    assert not offenders, "rooms talking to rooms: " + "; ".join(offenders)


def test_copy_never_uses_banned_words():
    from app.services.localization import EN_STRINGS, voice_check
    bad = {k: voice_check(v) for k, v in EN_STRINGS.items() if voice_check(v)}
    assert not bad, bad
