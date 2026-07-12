"""TTS respell (kanji→kana before synthesis) — per-language flag, ja only.
ElevenLabs hallucinates kanji readings (鶏肉→きにく, measured by STT
round-trip) but renders kana reliably. No network in these tests."""
from __future__ import annotations

import pytest

from app.engine import localtok
from app.services import tts_cache

ja = pytest.mark.skipif(not localtok.available("ja"),
                        reason="sudachipy not installed")


@ja
def test_kanji_tokens_become_kana():
    out = tts_cache.respell_for_tts("あはは、鶏肉のスムージー！", "ja")
    # 鶏肉 has two accepted readings; Sudachi's dictionary picks the formal
    # けいにく — either beats the hallucinated reading TTS invents from kanji
    assert out in ("あはは、とりにくのスムージー！",
                   "あはは、けいにくのスムージー！")


@ja
def test_kana_katakana_punct_pass_through():
    text = "こんにちは、スムージーですか？"  # no kanji at all
    assert tts_cache.respell_for_tts(text, "ja") == text


@ja
def test_mixed_sentence_keeps_structure():
    # every kanji word becomes its reading; particles/kana/punct intact
    out = tts_cache.respell_for_tts("今日は公園で犬と遊びました。", "ja")
    assert out == "きょうはこうえんでいぬとあそびました。"


def test_other_languages_untouched():
    for lang, text in (("ko", "안녕하세요"), ("de", "Der Hund läuft."),
                       ("es", "Hola, ¿qué tal?"), ("en", "Hello there")):
        assert tts_cache.respell_for_tts(text, lang) == text


@ja
def test_speak_sends_respelled_text(monkeypatch, tmp_path):
    sent = {}
    monkeypatch.setattr(tts_cache.config, "AUDIO_CACHE_DIR", tmp_path)
    monkeypatch.setattr(tts_cache, "resolve_voice", lambda lang: "voice-x")
    monkeypatch.setattr(tts_cache.spend, "guard",
                        lambda cost, kind="": tts_cache.spend.ALLOWED)

    def fake_tts(text, voice, language_code=None):
        sent["text"] = text
        return b"mp3"
    monkeypatch.setattr(tts_cache.providers, "elevenlabs_tts", fake_tts)

    path = tts_cache.speak("鶏肉が好きです。", "ja")
    assert path and sent["text"] in ("とりにくがすきです。",
                                     "けいにくがすきです。")
    # cache key matches the respelled text: cached_only finds the same clip
    assert tts_cache.cached_only("鶏肉が好きです。", "ja",
                                 voice="voice-x") == path
