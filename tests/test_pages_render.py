"""Every page actually renders.

This gate exists because of a specific miss: a refactor moved
`languages.features` to the platform registry, `render.py` reached for it
through an aliased import (`_l.features`) that the sweep didn't catch, and
**every page in the app returned 500** — with the whole unit suite green.
The rail already says route-200 checks have passed while rooms were dead on
screen; this is the other half of that lesson, where the unit tests passed
while nothing rendered at all.

It is deliberately shallow: it asks for each page a learner can open and
asserts the template rendered. A 200 here does not mean the room works —
only that it is not broken in the way that is cheap to catch.
"""
from __future__ import annotations

import pytest

# NB: this module used to set WORDHORD_DATA itself, which was too late —
# `config.DATA_DIR` is bound when `app.core.config` is first imported, and
# conftest imports it. `init_db()` below therefore ran against the real
# database. conftest now moves the data directory before any app import,
# and asserts it worked.


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from app.core.db import init_db
    from app.main import create_app
    init_db()
    return TestClient(create_app())


def _page_paths() -> list[str]:
    """Every GET page route the registry mounts, with path params filled in
    from the manifests themselves — so a new room is covered the day it is
    declared, without anyone remembering to add it here."""
    from app.web import registry
    hrefs = {m["href"] for m in registry.manifests()
             if m.get("href") and not m["href"].startswith("/api/")}
    hrefs |= {"/", "/games", "/results", "/onboarding", "/placement"}
    hrefs |= {f"/games/{g}" for g in ("safari", "pairs", "karuta", "oddout",
                                      "weather", "simon", "rush", "picture",
                                      "fork", "hidden", "weaver")}
    return sorted(h for h in hrefs if h.startswith("/"))


@pytest.mark.parametrize("path", _page_paths())
def test_page_renders(client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code in (200, 302, 307), \
        f"{path} → {r.status_code}\n{r.text[:400]}"
    if r.status_code == 200:
        assert "<html" in r.text.lower() or "<!doctype" in r.text.lower(), \
            f"{path} returned 200 but no page"
