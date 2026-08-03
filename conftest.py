"""Test fixtures: in-memory database, stub arbiter (no network in tests).

**The first thing this file does is move the data directory**, and it has
to happen before ANY `app.*` import: `config.DATA_DIR` is bound at import
time from `WORDHORD_DATA`, and pytest imports conftest before it imports a
test module. A test that set the variable in its own module body was
already too late — `config` had been imported by the lines below, so
`init_db()` ran against the sponsor's real database and migrated it. No
learner data was written or lost, and the migration took its own backup,
but "no test touches the real database" is the first rule in `tests/`'s
rail and the ordering is what enforces it.

This lives at the repo root rather than in `tests/` so it covers
`modules/*/tests/` too — a module carries its own tests, and they need the
same guarantee. pytest imports the rootdir conftest first, whichever
directory the run was pointed at.
"""
from __future__ import annotations

import os
import tempfile

os.environ["WORDHORD_DATA"] = tempfile.mkdtemp(prefix="wordhord-tests-")

import pytest                                                    # noqa: E402
from sqlalchemy import create_engine, event                      # noqa: E402
from sqlalchemy.orm import sessionmaker                          # noqa: E402

from app.core.models import Base, Language, User                 # noqa: E402
from app.core.db import JA_SETTINGS                              # noqa: E402
from app.platform import language_modules                        # noqa: E402
from app.web import registry                                     # noqa: E402

# The composition root's language wiring, which `app/main.py` does for the
# running app. It has to happen HERE, at import time, not in a fixture:
# `pytest.mark.skipif(not localtok.available("ja"))` is evaluated while the
# test module is being imported, and an unwired provider means "no language
# modules installed" — which silently skipped seventeen Japanese tests as
# "sudachipy not installed" the first time this seam landed.
language_modules.set_provider(registry.language_module)

# The other half of the composition root: importing each module's `models.py`
# registers its tables on `Base`, which is what puts them in the `db_session`
# fixture's `create_all`. `app/main.py` does the same and then calls
# `ensure_tables()`; a test's database is built from the metadata directly.
_MODULE_MODELS = registry.module_models()


@pytest.fixture(autouse=True, scope="session")
def never_the_real_database():
    """The gate for the rule above. If `DATA_DIR` ever resolves to the
    repo's own `data/`, every test in the run is pointed at the sponsor's
    database — fail the session rather than write a single row."""
    from pathlib import Path

    from app.core import config
    real = (Path(__file__).resolve().parent / "data").resolve()
    assert config.DATA_DIR.resolve() != real, (
        f"tests are pointed at the REAL data directory ({real}). "
        "WORDHORD_DATA must be set before any app import — see the top of "
        "conftest.py.")


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite://",
                           connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _pragma(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    s = Session()
    s.add(Language(code="ja", name="日本語", settings=JA_SETTINGS))
    s.add(Language(code="de", name="Deutsch", settings={"whitespace": "space"}))
    s.add(User(id=1))
    s.commit()
    yield s
    s.close()


@pytest.fixture()
def stub_arbiter():
    """Deterministic arbiter for identity tests: canned verdicts by payload."""
    def arbiter(kind: str, payload: dict) -> dict:
        if kind == "reading_variant":
            # 行く いく/ゆく merges; 辛い からい/つらい splits.
            if payload.get("lemma") == "行く":
                return {"verdict": "merge", "note": "ゆく literary variant"}
            return {"verdict": "split", "note": "different words"}
        if kind == "spelling_variant":
            if {payload.get("spelling_existing"), payload.get("spelling_new")} == \
                    {"わかる", "分かる"}:
                return {"verdict": "merge", "note": "spelling variants"}
            return {"verdict": "split", "note": ""}
        if kind == "sense_match":
            return {"verdict": "new", "sense_index": None, "note": ""}
        return {"verdict": "split", "note": ""}
    return arbiter
