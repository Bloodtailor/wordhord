"""lang-ja's own tests — deleted with the folder.

The seam itself is `tests/test_language_modules.py`; what belongs here is
the behaviour only Japanese has.
"""
from __future__ import annotations

import importlib

import pytest

hooks = importlib.import_module("modules.lang-ja.hooks")
ja_script = importlib.import_module("modules.lang-ja.script")

sudachi = pytest.mark.skipif(not hooks.tokenizer_ready(),
                             reason="sudachipy not installed")


@sudachi
def test_tokens_rebuild_the_text_exactly():
    """Concat-exactness (D4) is what the whole envelope contract rests on."""
    for text in ("昨日、友達と散歩しました。", "３対０で勝った！",
                 "Hello、元気ですか？ 😊"):
        toks = hooks.tokenize(text)
        assert "".join(t["surface"] + t.get("joiner", "") for t in toks) == text


@sudachi
def test_readings_are_hiragana_except_where_rule_11_says_otherwise():
    toks = {t["surface"]: t["reading"] for t in hooks.tokenize("公園でスマホ")}
    assert toks["公園"] == "こうえん"        # kanji → hiragana
    assert toks["スマホ"] == "スマホ"        # katakana keeps katakana


@sudachi
def test_kanji_become_kana_for_the_voice():
    """ElevenLabs guesses kanji readings and hallucinates on uncommon
    compounds; it renders kana reliably. Measured by STT round-trip."""
    assert hooks.tts_preprocess("今日は公園で犬と遊びました。") \
        == "きょうはこうえんでいぬとあそびました。"


@sudachi
def test_text_with_no_kanji_is_untouched():
    """Kana-only texts must keep their existing TTS cache keys."""
    text = "こんにちは、スムージーですか？"
    assert hooks.tts_preprocess(text) == text


def test_the_kana_curriculum_carries_no_ids():
    """Core stamps them — `knowledge_state.item_id` is core's key space."""
    groups = hooks.script_curriculum()["groups"]
    assert [g["name"] for g in groups] == ["Hiragana", "Katakana"]
    assert all("id" not in sym for g in groups for sym in g["symbols"])
    assert groups[0]["symbols"][0]["char"] == "い"


def test_a_lone_kana_is_elongated_for_the_voice():
    """A bare kana makes the voice guess the language — い came back as
    English 'eye', ん as near-silence."""
    assert ja_script._sound("い") == "いー。"


def test_the_kana_lists_are_the_ones_the_ids_were_built_from():
    """These lists are load-bearing: their order IS the id order, and a
    learner's symbol evidence is keyed on it."""
    assert len(ja_script.HIRAGANA) == 57
    assert ja_script.HIRAGANA[0] == "い" and ja_script.HIRAGANA[-1] == "ぬ"
    assert len(ja_script.KATAKANA) == 46
    assert ja_script.KATAKANA[0] == "ア" and ja_script.KATAKANA[-1] == "ン"
    # and both fit inside their group stride, so ids never collide
    assert len(ja_script.HIRAGANA) < 100 and len(ja_script.KATAKANA) < 100
