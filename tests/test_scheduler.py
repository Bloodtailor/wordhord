"""The scheduler's top-up pass: core buffers, module-declared buffers,
and the language module's own turn — each isolated so one cannot take the
loop down, and money stays the scheduler's decision.

Split out of `test_language_modules.py` at the 500-line ceiling (rule 3):
the top-up pass is its own concept.
"""
from __future__ import annotations

from app.platform import language_modules



def test_the_module_gets_its_turn_on_the_top_up_pass(monkeypatch):
    from app.services import scheduler
    seen = []
    monkeypatch.setattr(scheduler, "ensure", lambda *a: 0)
    monkeypatch.setattr(scheduler, "_module_buffers", lambda: [])
    monkeypatch.setattr(language_modules, "_provider",
                        lambda lang: type("M", (), {"top_up": staticmethod(
                            lambda language: seen.append(language))})())
    scheduler.top_up("ja")
    assert seen == ["ja"]


def test_a_failing_module_never_takes_the_loop_down(monkeypatch):
    from app.services import scheduler

    def boom(_language):
        raise RuntimeError("dictionary on fire")

    monkeypatch.setattr(scheduler, "ensure", lambda *a: 0)
    monkeypatch.setattr(scheduler, "_module_buffers", lambda: [])
    monkeypatch.setattr(language_modules, "_provider",
                        lambda lang: type("M", (), {
                            "top_up": staticmethod(boom)})())
    scheduler.top_up("ja")      # must not raise


def test_a_module_declared_buffer_is_topped_up_and_guarded(db_session,
                                                           monkeypatch):
    """The Step-10 seam: a module's generator lives in its folder and the
    scheduler still fills its buffer — but the count check and the spend
    guard stay the scheduler's, so a module never decides to spend."""
    from app.platform import spend
    from app.services import content_pool, scheduler

    calls = []
    buffers = [("reader", 2, lambda lang, need: calls.append((lang, need)) or need)]
    monkeypatch.setattr(scheduler, "ensure", lambda *a: 0)
    monkeypatch.setattr(scheduler, "_module_buffers", lambda: buffers)
    monkeypatch.setattr(language_modules, "_provider", lambda lang: None)
    scheduler.top_up("ja")
    assert calls == [("ja", 2)], "an empty buffer is filled to target"

    calls.clear()
    monkeypatch.setattr(content_pool, "buffer_count", lambda s, k, lg: 2)
    scheduler.top_up("ja")
    assert calls == [], "a full buffer is not refilled"

    calls.clear()
    monkeypatch.setattr(content_pool, "buffer_count", lambda s, k, lg: 0)
    monkeypatch.setattr(spend, "guard", lambda cost: spend.HALTED)
    scheduler.top_up("ja")
    assert calls == [], "a halted meter stops module buffers too"
