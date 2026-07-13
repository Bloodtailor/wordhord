"""Full-episode audio stitching (app/services/lesson_audio) — PCM
concatenation + WAV write, no network, no ffmpeg."""
from __future__ import annotations

import wave
from contextlib import contextmanager

import pytest

from app.core.db import get_state
from app.core.models import Content
from app.services import lesson_audio, tts_cache


@pytest.fixture()
def local_scope(db_session, monkeypatch):
    @contextmanager
    def scope():
        yield db_session
    monkeypatch.setattr(lesson_audio, "session_scope", scope)
    return db_session


def _make_episode(s, segments) -> int:
    c = Content(language="ja", kind="episode", text="", envelope={
        "meta": {"episode_title": "Test", "segments": segments,
                 "language": "ja", "narrator_lang": "en"}})
    s.add(c)
    s.flush()
    return c.id


def test_build_writes_one_wav_with_expected_frames(local_scope, monkeypatch, tmp_path):
    monkeypatch.setattr(lesson_audio, "LESSON_AUDIO_DIR", tmp_path)

    seen_texts = []

    def fake_pcm(text, lang, voice=None):
        seen_texts.append((text, lang))
        # 1 second of silence-shaped PCM at the fixture sample rate
        return b"\x01\x00" * tts_cache.PCM_SAMPLE_RATE

    monkeypatch.setattr(tts_cache, "speak_pcm", fake_pcm)

    segments = [
        {"type": "narrator", "text": "Let's learn a word."},
        {"type": "target", "text": "感覚"},
        {"type": "pause", "seconds": 2},
        {"type": "narrator", "text": "Now a sentence."},
        {"type": "target", "text": "私は変な感覚がある。"},
    ]
    cid = _make_episode(local_scope, segments)

    path = lesson_audio.build(cid)
    assert path is not None
    assert path.endswith(f"{cid}.wav")

    # narrator segments used the episode's narrator_lang, not the target lang
    assert ("Let's learn a word.", "en") in seen_texts
    assert ("感覚", "ja") in seen_texts

    with wave.open(path, "rb") as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getframerate() == tts_cache.PCM_SAMPLE_RATE
        # 4 spoken beats (1s each) + 1 scripted 2s pause + 4 inter-beat gaps
        expected_seconds = 4 * 1 + 2 + 4 * lesson_audio.BEAT_GAP_SECONDS
        assert w.getnframes() == pytest.approx(
            expected_seconds * tts_cache.PCM_SAMPLE_RATE, abs=1)

    info = get_state(local_scope, f"pimsleur_audio:{cid}")
    assert info == {"path": path}


def test_build_returns_none_when_a_segment_has_no_audio(local_scope, monkeypatch, tmp_path):
    monkeypatch.setattr(lesson_audio, "LESSON_AUDIO_DIR", tmp_path)
    monkeypatch.setattr(tts_cache, "speak_pcm", lambda text, lang, voice=None: None)

    cid = _make_episode(local_scope, [{"type": "target", "text": "感覚"}])
    assert lesson_audio.build(cid) is None


def test_build_returns_none_for_missing_episode(local_scope, tmp_path, monkeypatch):
    monkeypatch.setattr(lesson_audio, "LESSON_AUDIO_DIR", tmp_path)
    assert lesson_audio.build(999999) is None
