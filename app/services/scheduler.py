"""PRE-GENERATION scheduler — the feel-critical subsystem (build bible).

Runs at session close + idle: for each buffer whose room is installed, tops
it up within spend.guard. Priority: cheapest-per-minute-of-use first.
Everything it makes is envelope-validated before shelving. No activity ever
blocks on generation except Chat (streamed) and on-demand retellings.

It does NOT check whether the room is *unlocked* yet — buffers fill ahead of
the threshold on purpose, so a room is stocked the moment it opens.
"""
from __future__ import annotations

import threading
import time

from app.core.db import session_scope
from app.services import content_pool
from app.platform import language_modules, spend

_lock = threading.Lock()
_running = False

BUFFERS = [
    # (kind, target_count, the rooms that consume it) — cheapest-per-minute
    # first. A buffer no installed room consumes is not generated: a module
    # is a folder anyone may delete, and pre-generating for a room that is
    # gone would quietly spend real money every ten minutes on content
    # nothing can show (rail invariant 7).
    #
    # Only buffers whose GENERATOR is core belong here. A module whose
    # generator lives in its own folder declares the buffer itself in
    # `modules/<id>/buffers.py` (the Reader does), discovered through the
    # provider below — a deleted folder takes its buffer with it.
    ("drill2_cloze", 10, ("cloze",)),   # one full set preloaded per drill
    ("drill2_stranger", 10, ("stranger",)),
    ("drill2_reorder", 10, ("reorder",)),
    ("drill2_advice", 10, ("dictation",)),   # the Advice Line's unlock key
    ("drill_item", 20, ("dojo", "bidirectional")),
    ("eavesdrop", 1, ("eavesdropper",)),
    ("episode", 0, ("pimsleur",)),     # stage 8: only when >= 15 due
]

# Module-declared buffers: (kind, target, fill(lang, need) -> int). Wired
# by `main.py` from `registry.module_buffers()` — services may not import
# the web layer, so the composition root points this downward, exactly
# like `unlocks.set_rules_provider`.
_module_buffers = lambda: []           # noqa: E731 — replaced at startup


def set_buffers_provider(fn) -> None:
    global _module_buffers
    _module_buffers = fn


def ensure(kind: str, lang: str, count: int) -> int:
    """Top up one buffer to `count`. Returns how many were added."""
    with session_scope() as s:
        have = content_pool.buffer_count(s, kind, lang)
    if have >= count:
        return 0
    if spend.guard(0.01) != spend.ALLOWED:
        return 0
    from app.services import authoring
    added = 0
    if kind.startswith("drill2_"):
        added = authoring.ensure_drill_buffer(kind.removeprefix("drill2_"),
                                              lang, min_items=count)
    elif kind == "drill_item":
        added = authoring.drill_items(lang, n=min(10, count - have))
    elif kind == "eavesdrop":
        added = authoring.eavesdrop(lang, n=count - have)
    return added


def ensure_module_buffer(fill, kind: str, lang: str, target: int) -> int:
    """Top up one module-declared buffer. The count check and the spend
    guard stay HERE: a module says what to make, never whether money may
    be spent."""
    with session_scope() as s:
        have = content_pool.buffer_count(s, kind, lang)
    if have >= target:
        return 0
    if spend.guard(0.01) != spend.ALLOWED:
        return 0
    return fill(lang, target - have)


def top_up(lang: str):
    """One pass over all buffers (idempotent, budget-aware, non-reentrant)."""
    global _running
    with _lock:
        if _running:
            return
        _running = True
    try:
        from app.services import unlocks
        installed = unlocks.rules()      # the registry's room ids
        for kind, target, rooms in BUFFERS:
            if target <= 0 or not any(r in installed for r in rooms):
                continue
            try:
                ensure(kind, lang, target)
            except Exception:
                continue  # a failed buffer never takes the loop down
        for kind, target, fill in _module_buffers():
            if target <= 0:
                continue
            try:
                ensure_module_buffer(fill, kind, lang, target)
            except Exception:
                continue  # same rule: one module never takes the loop down
        # Whatever else this language pre-generates for itself — ja keeps
        # the kanji map level with the hoard. Core does not know what that
        # means, only that the module gets its turn on the same pass.
        own = language_modules.hook(lang, "top_up")
        if own is not None:
            try:
                own(lang)
            except Exception:
                pass
    finally:
        _running = False


def kick_async(lang: str):
    threading.Thread(target=top_up, args=(lang,), daemon=True).start()


def start_idle_loop(interval_s: int = 600):
    """Background top-up every `interval_s` while the app runs.

    Re-reads the ACTIVE language every pass. It used to take a `lang="ja"`
    default and `main.py` called it bare, so the idle loop pre-generated
    Japanese forever no matter which language the learner had switched to.
    """
    def loop():
        time.sleep(90)  # let first-run flows finish before spending
        while True:
            from app.services import languages
            with session_scope() as s:
                lang = languages.active_language(s)
            top_up(lang)
            time.sleep(interval_s)
    threading.Thread(target=loop, daemon=True).start()
