"""Background jobs — ONE implementation of thread + poll state.

Rail invariant 8: slow generation never runs inside `async def`, because a
synchronous LLM chain in an async handler freezes uvicorn's event loop and
the whole app goes unresponsive. The pattern is a thread plus a poll key
the client reads until it says done.

That pattern was hand-rolled five times with four incompatible key schemes,
and two of them left the language out — so a Korean episode and a Japanese
one shared `episode_job:1` and overwrote each other's status. Keys are built
here now, and they always carry user AND language:

    job:{kind}:{user}:{lang}[:{extra}]

None of the five had single-flight either: a double-click started a second
identical LLM chain and paid for it twice. `start()` refuses to run a job
that is already running.

    def work():
        cid = generate(...)
        return {"content_id": cid} if cid else None   # None = failed

    return jobs.start(jobs.key("episode", user, lang), work)
"""
from __future__ import annotations

import threading
from typing import Callable

from app.core.db import get_state, session_scope, set_state

PREFIX = "job:"

# In-process, deliberately: the DB row is the poll surface, but liveness
# can't be. A `working` row left behind by a killed process would block its
# key forever if single-flight trusted the database.
_lock = threading.Lock()
_live: dict[str, threading.Thread] = {}

Work = Callable[[], dict | None]


def key(kind: str, user: int, lang: str, extra: str = "") -> str:
    """The one key scheme. `extra` scopes a job to one story, episode…"""
    k = f"{PREFIX}{kind}:{user}:{lang}"
    return f"{k}:{extra}" if extra else k


def _write(job_key: str, state: dict):
    with session_scope() as s:
        set_state(s, job_key, state)


def _run(job_key: str, work: Work):
    try:
        result = work()
    except Exception as e:
        # Generation failures are swallowed as graceful degradation all over
        # this codebase; a job's exception must still reach the screen.
        _write(job_key, {"status": "failed", "detail": str(e)[:200]})
    else:
        _write(job_key, {"status": "done", **result} if result
               else {"status": "failed"})
    finally:
        with _lock:
            if _live.get(job_key) is threading.current_thread():
                del _live[job_key]


def start(job_key: str, work: Work) -> dict:
    """Run `work` in a thread; the client polls `status(job_key)`.

    `work` returns a dict merged into the done state, or None for a clean
    failure. Returns the poll key, and says so if the job was already
    running rather than starting a duplicate.
    """
    with _lock:
        running = _live.get(job_key)
        if running is not None and running.is_alive():
            return {"ok": True, "job": job_key, "already_running": True}
        # `working` is written before the thread starts, so a client that
        # polls immediately never sees "unknown" and gives up.
        _write(job_key, {"status": "working"})
        t = threading.Thread(target=_run, args=(job_key, work), daemon=True)
        _live[job_key] = t
        t.start()
    return {"ok": True, "job": job_key, "already_running": False}


def status(job_key: str) -> dict:
    """Poll state for a job key. Only job keys — the poll endpoints take
    the key straight from the client, and this is all of `app_state`."""
    if not job_key.startswith(PREFIX):
        return {"status": "unknown"}
    with session_scope() as s:
        return get_state(s, job_key) or {"status": "unknown"}
