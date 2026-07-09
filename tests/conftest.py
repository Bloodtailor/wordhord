"""Test fixtures: in-memory database, stub arbiter (no network in tests)."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.models import Base, Language, User
from app.core.db import JA_SETTINGS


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
