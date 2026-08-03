"""The background-job service: one key scheme, single-flight, and errors
that reach the screen instead of being swallowed.

The five hand-rolled versions this replaced had none of it — a double-click
started a second identical LLM chain and paid for it twice, and two of the
key schemes left the language out so a Korean job and a Japanese one
overwrote each other's status.

Threads write through `session_scope`, so this file needs a database that
several connections can reach at once — a throwaway file under pytest's
tmp_path, never the real one. (An in-memory SQLite with a StaticPool looks
tempting and is wrong: every session shares the single connection, so the
worker thread and the polling test interleave transactions on it.)
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.models import Base
from app.services import jobs


@pytest.fixture()
def wired(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'jobs.db'}",
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    @contextmanager
    def scope():
        s = Session()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    monkeypatch.setattr(jobs, "session_scope", scope)
    jobs._live.clear()
    yield
    jobs._live.clear()


def _finish(job_key: str, timeout: float = 5.0) -> dict:
    """Poll like the client does, until the job stops working."""
    deadline = threading.Event()
    threading.Timer(timeout, deadline.set).start()
    while not deadline.is_set():
        st = jobs.status(job_key)
        if st.get("status") != "working":
            return st
        deadline.wait(0.01)
    raise AssertionError(f"job {job_key} never finished")


# ------------------------------------------------------------------- keys

def test_key_always_carries_user_and_language():
    assert jobs.key("episode", 1, "ja") == "job:episode:1:ja"
    assert jobs.key("episode", 1, "ko") == "job:episode:1:ko"
    # the bug this replaced: ja and ko episodes shared one key
    assert jobs.key("episode", 1, "ja") != jobs.key("episode", 1, "ko")
    assert jobs.key("retell", 2, "de", "faust") == "job:retell:2:de:faust"


# ---------------------------------------------------------------- outcomes

def test_payload_reaches_the_poll_state(wired):
    k = jobs.key("retell", 1, "ja", "momotaro")
    started = jobs.start(k, lambda: {"content_id": 42})
    assert started == {"ok": True, "job": k, "already_running": False}
    assert _finish(k) == {"status": "done", "content_id": 42}


def test_none_means_a_clean_failure(wired):
    k = jobs.key("listening", 1, "ja")
    jobs.start(k, lambda: None)
    assert _finish(k) == {"status": "failed"}


def test_an_exception_surfaces_instead_of_being_swallowed(wired):
    k = jobs.key("episode", 1, "ja")

    def boom():
        raise RuntimeError("provider fell over")

    jobs.start(k, boom)
    st = _finish(k)
    assert st["status"] == "failed"
    assert "provider fell over" in st["detail"]


def test_status_of_an_unknown_job(wired):
    assert jobs.status(jobs.key("episode", 9, "ja")) == {"status": "unknown"}


def test_status_refuses_keys_that_are_not_jobs(wired):
    """The poll endpoints hand the client's key straight through, and that
    key indexes all of app_state."""
    with jobs.session_scope() as s:
        from app.core.db import set_state
        set_state(s, "wing_pool:ja", {"secret": "not a job"})
    assert jobs.status("wing_pool:ja") == {"status": "unknown"}


# ------------------------------------------------------------ single-flight

def test_a_second_start_never_duplicates_a_running_job(wired):
    k = jobs.key("retell", 1, "ja", "momotaro")
    hold, runs = threading.Event(), []

    def slow():
        runs.append(1)
        hold.wait(5)
        return {"content_id": 7}

    first = jobs.start(k, slow)
    second = jobs.start(k, slow)      # the impatient double-click
    assert first["already_running"] is False
    assert second["already_running"] is True
    assert second["job"] == k
    assert jobs.status(k) == {"status": "working"}
    hold.set()
    assert _finish(k) == {"status": "done", "content_id": 7}
    assert len(runs) == 1             # one LLM chain, one bill


def test_single_flight_releases_once_the_job_is_done(wired):
    k = jobs.key("listening", 1, "ja")
    jobs.start(k, lambda: {"content_id": 1})
    _finish(k)
    again = jobs.start(k, lambda: {"content_id": 2})
    assert again["already_running"] is False
    assert _finish(k) == {"status": "done", "content_id": 2}


def test_a_truncated_episode_script_says_why(wired):
    """Found while verifying this step: a Pimsleur episode could fail after
    a full-price generation call and report a bare "failed". The generation
    is flaky at the token ceiling, so the job must at least say so."""
    import json as _json

    from app.engine.generators.episode import (EpisodeUnusable,
                                               _script_from)

    short = _json.dumps({"title": "T", "segments": [{"type": "narrator",
                                                     "text": "x"}] * 3})
    with pytest.raises(EpisodeUnusable) as short_err:
        _script_from(short)
    assert "3 segments" in str(short_err.value)

    with pytest.raises(EpisodeUnusable) as junk_err:
        _script_from("not json at all, cut off mid-")
    assert "unreadable" in str(junk_err.value)

    # and the reason has to survive the trip into the poll state
    k = jobs.key("episode", 1, "ja")
    jobs.start(k, lambda: _script_from(short))
    assert "3 segments" in _finish(k)["detail"]


def test_different_languages_do_not_block_each_other(wired):
    hold = threading.Event()
    ja, ko = jobs.key("episode", 1, "ja"), jobs.key("episode", 1, "ko")
    jobs.start(ja, lambda: (hold.wait(5), {"content_id": 1})[1])
    assert jobs.start(ko, lambda: {"content_id": 2})["already_running"] is False
    assert _finish(ko) == {"status": "done", "content_id": 2}
    hold.set()
    _finish(ja)
