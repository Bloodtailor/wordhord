"""Mastery-gate fixes (2026-07-13): passive exposure can't buy the days
gate, an unstruck Black Book entry caps at familiar, and the D2 calibration
fast-track expires at the evidence cap (self-healing calibrating flag)."""
from __future__ import annotations

import datetime as dt

import pytest

from app.core import config, estimator, evidence
from app.core.models import BlackBook, Lexeme, Profile


def _lexeme(s, lemma="犬"):
    lx = Lexeme(language="ja", lemma=lemma, lemma_reading="いぬ",
                pos_class="noun")
    s.add(lx)
    s.flush()
    return lx


def _make_familiar(s, lex_id, days=3):
    """Positive proof (non-passive) across `days` distinct days + produce."""
    base = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    for i in range(days):
        ev = evidence.post(s, user=1, language="ja", item_type="lexeme",
                           item_id=lex_id, channel="read_kanji_ctx",
                           signal="teacher_check_pass", activity="test")
        ev.ts = base + dt.timedelta(days=i)
    ev = evidence.post(s, user=1, language="ja", item_type="lexeme",
                       item_id=lex_id, channel="produce",
                       signal="cloze_correct", activity="test")
    ev.ts = base
    s.flush()
    evidence.refresh_item_status(s, 1, "ja", "lexeme", lex_id)


def test_exposure_days_do_not_buy_mastery(db_session):
    s = db_session
    lx = _lexeme(s)
    # strong SAME-DAY proof (familiar + produce leg), then exposure-only
    # sightings on two more days — the days gate must not count them
    ev1 = evidence.post(s, user=1, language="ja", item_type="lexeme",
                        item_id=lx.id, channel="read_kanji_ctx",
                        signal="teacher_check_pass", activity="test")
    ev2 = evidence.post(s, user=1, language="ja", item_type="lexeme",
                        item_id=lx.id, channel="read_kanji_ctx",
                        signal="teacher_check_pass", activity="test")
    ev3 = evidence.post(s, user=1, language="ja", item_type="lexeme",
                        item_id=lx.id, channel="produce",
                        signal="cloze_correct", activity="test")
    now = dt.datetime.now(dt.timezone.utc)
    for ev in (ev1, ev2, ev3):
        ev.ts = now
    for back in (1, 2):
        ev = evidence.post(s, user=1, language="ja", item_type="lexeme",
                           item_id=lx.id, channel="read_kanji_ctx",
                           signal="exposure", activity="reader")
        ev.ts = now - dt.timedelta(days=back)
    s.flush()
    status = estimator.derive_item_status(s, 1, "ja", "lexeme", lx.id)
    assert status == "familiar"   # one PROOF day, not three


def test_real_proof_days_do_reach_mastery(db_session):
    s = db_session
    lx = _lexeme(s, "猫")
    _make_familiar(s, lx.id, days=3)
    assert estimator.derive_item_status(s, 1, "ja", "lexeme", lx.id) == "mastered"


def test_black_book_caps_at_familiar_until_struck(db_session):
    s = db_session
    lx = _lexeme(s, "難")
    _make_familiar(s, lx.id, days=3)
    assert estimator.derive_item_status(s, 1, "ja", "lexeme", lx.id) == "mastered"
    bb = BlackBook(user=1, language="ja", lexeme=lx.id)
    s.add(bb)
    s.flush()
    assert estimator.derive_item_status(s, 1, "ja", "lexeme", lx.id) == "familiar"
    bb.struck_ts = dt.datetime.now(dt.timezone.utc)   # conquered
    s.flush()
    assert estimator.derive_item_status(s, 1, "ja", "lexeme", lx.id) == "mastered"


def test_fasttrack_expires_and_heals_calibrating(db_session, monkeypatch):
    s = db_session
    prof = Profile(user=1, language="ja", onboarded=True, placed=True,
                   calibrating=True, cefr_seed="B1")
    s.add(prof)
    s.flush()
    assert estimator._fasttrack_active(s, 1, "ja") is True
    monkeypatch.setattr(config, "CALIBRATION_EVIDENCE_CAP", 5)
    lx = _lexeme(s, "早")
    for _ in range(5):
        evidence.post(s, user=1, language="ja", item_type="lexeme",
                      item_id=lx.id, channel="read_kanji_ctx",
                      signal="teacher_check_pass", activity="test")
    assert estimator._fasttrack_active(s, 1, "ja") is False
    assert prof.calibrating is False   # healed: the flag finally turns off


def test_grades_parsing_keeps_only_wellformed():
    from app.services import memories
    raw = {"reading": {"level": "A2", "note": "x" * 500},
           "writing": {"level": "Z9", "note": "bogus level"},
           "speaking": {"level": None, "note": "no dojo evidence"},
           "poetry": {"level": "A1", "note": "not a skill"},
           "listening": "not a dict"}
    out = memories._valid_grades(raw)
    assert set(out) == {"reading", "speaking"}
    assert out["reading"]["level"] == "A2" and len(out["reading"]["note"]) == 160
    assert out["speaking"]["level"] is None
    assert memories._valid_grades("garbage") == {}


def test_black_book_entries_helper(db_session):
    from app.services import words as words_svc
    s = db_session
    lx = _lexeme(s, "滑")
    assert words_svc.add_black_book(s, 1, "ja", lx.id, note="slippery") is True
    entries = words_svc.black_book_entries(s, 1, "ja", include_struck=False)
    assert len(entries) == 1 and entries[0]["lemma"] == "滑"
    assert entries[0]["note"] == "slippery" and entries[0]["struck"] is False


@pytest.fixture()
def portrait_env(db_session, monkeypatch):
    """Route hoard_portrait's sessions to the test DB."""
    from contextlib import contextmanager
    from app.services import hoard_portrait

    @contextmanager
    def scope():
        yield db_session
    monkeypatch.setattr(hoard_portrait, "session_scope", scope)
    return db_session


def test_portrait_refresh_parses_and_caches(portrait_env):
    import json
    from app.core.db import get_state
    from app.services import hoard_portrait
    s = portrait_env
    lx = _lexeme(s, "音楽")
    _make_familiar(s, lx.id, days=3)

    def llm(_msgs):
        return json.dumps({"portrait": "Your hoard already carries real "
                                       "conversations about music.",
                           "tags": ["music", "AI"]})

    cache = hoard_portrait.refresh(1, "ja", llm=llm)
    assert cache and cache["tags"] == ["music", "AI"]
    stored = get_state(s, "hoard_portrait:1:ja")
    assert stored["text"].startswith("Your hoard")


def test_portrait_rejects_guilt_copy(portrait_env):
    import json
    from app.services import hoard_portrait
    s = portrait_env
    lx = _lexeme(s, "映画")
    _make_familiar(s, lx.id, days=3)

    def llm(_msgs):
        return json.dumps({"portrait": "Don't forget your streak!",
                           "tags": ["guilt"]})

    assert hoard_portrait.refresh(1, "ja", llm=llm) is None
