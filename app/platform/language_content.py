"""Authored content shipped inside a language module's folder.

The Beginner Wing does not generate its own content on demand (Aaron, Q2):
lessons, curricula and game material are authored out of band — by a human,
or by an LLM outside the app — and dropped into
`modules/lang-<code>/content/`. This is the one door that content is read
through.

Discovery is by name off the filesystem, exactly like manifests, templates
and prompts: nothing here imports a module, so deleting the folder
uninstalls its content with it. A missing file means "not installed", and
every caller surfaces that honestly — an empty state, a skipped probe —
rather than generating around it. (`modules/dojo/content/<lang>/` is the
same idea one level down: that is a ROOM's per-language content; this is
the LANGUAGE module's own.)

`language_modules.py` next door holds the *behaviour* a language plugs in;
this holds its *data*. A language module may exist for its content alone —
`modules/lang-ko/` starts as a manifest and a curriculum, no hooks at all.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.core import config

MODULES_DIR = config.REPO_ROOT / "modules"


def content_path(language: str, *parts: str) -> Path | None:
    """The authored file at `modules/lang-<code>/content/<parts...>`, or
    None when no such file is installed."""
    p = MODULES_DIR / f"lang-{language}" / "content"
    for part in parts:
        p = p / part
    return p if p.is_file() else None


def load_json(language: str, *parts: str):
    """The parsed file, or None when it is not installed. A malformed file
    raises — authored content is a work product, and silently treating a
    typo as "not installed" would hide the mistake from its author."""
    p = content_path(language, *parts)
    if p is None:
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def fingerprint(language: str, *parts: str) -> str:
    """Changes when the authored file changes; "" when it is missing.

    This is how a cache built FROM authored content knows to rebuild —
    Aaron drops in a revised file and the import runs again, no reset
    button involved. Stat-based (mtime + size): cheap, and a re-import is
    idempotent so a false positive costs nothing.
    """
    p = content_path(language, *parts)
    if p is None:
        return ""
    st = p.stat()
    return f"{int(st.st_mtime)}:{st.st_size}"
