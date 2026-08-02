"""PRE-GENERATION scheduler — the feel-critical subsystem (build bible).

Runs at session close + idle: for each unlocked consuming activity, tops up
its buffer within spend.guard. Priority: cheapest-per-minute-of-use first.
Everything it makes is envelope-validated before shelving. No activity ever
blocks on generation except Chat (streamed) and on-demand retellings.
"""
from __future__ import annotations

import threading
import time

from app.core.db import session_scope
from app.services import content_pool
from app.platform import spend

_lock = threading.Lock()
_running = False

BUFFERS = [
    # (kind, target_count, generator) — cheapest-per-minute first
    ("drill2_cloze", 10, "drill2"),    # one full set preloaded per drill
    ("drill2_stranger", 10, "drill2"),
    ("drill2_reorder", 10, "drill2"),
    ("drill2_advice", 10, "drill2"),
    ("drill_item", 20, "drills"),      # dojo + bidirectional still consume
    ("reader", 2, "reader"),           # 2 original stories shelved
    ("eavesdrop", 1, "eavesdrop"),     # stage 9 wires the generator
    ("episode", 0, "episode"),         # stage 8: only when >= 15 due
]


def ensure(kind: str, lang: str, count: int) -> int:
    """Top up one buffer to `count`. Returns how many were added."""
    with session_scope() as s:
        have = content_pool.buffer_count(s, kind, lang)
    if have >= count:
        return 0
    if spend.guard(0.01) != spend.ALLOWED:
        return 0
    from app.engine import generators
    added = 0
    if kind.startswith("drill2_"):
        from app.engine.generators import drill_sets
        added = drill_sets.ensure_buffer(kind.removeprefix("drill2_"),
                                         lang, min_items=count)
    elif kind == "drill_item":
        added = generators.gen_drill_batch(lang, n=min(10, count - have))
    elif kind == "reader":
        for _ in range(count - have):
            if generators.gen_reader_chapter(lang, topic="") is not None:
                added += 1
    elif kind == "eavesdrop":
        try:
            from app.engine.generators import eavesdrop as gen_e
            added = gen_e.generate(lang, n=count - have)
        except (ImportError, AttributeError):
            pass
    return added


def top_up(lang: str):
    """One pass over all buffers (idempotent, budget-aware, non-reentrant)."""
    global _running
    with _lock:
        if _running:
            return
        _running = True
    try:
        for kind, target, _gen in BUFFERS:
            if target <= 0:
                continue
            try:
                ensure(kind, lang, target)
            except Exception:
                continue  # a failed buffer never takes the loop down
        if lang == "ja":
            # Kanji Genesis keeps pace with the hoard: every kanji met in a
            # word gets decomposed without waiting to be tapped (Aaron,
            # 2026-07-13 — retroactive backfill + this keeps it continuous)
            try:
                from app.services.kanji import characters as kanji_characters
                kanji_characters.ensure_missing_kanji_data(lang, limit=24)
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
