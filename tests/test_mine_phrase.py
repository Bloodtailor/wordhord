"""Mined & phrase flashcards (services/words) + the translate→register
signal. No network — the LLM is a fake."""
from __future__ import annotations

import json
from contextlib import contextmanager

import pytest
from sqlalchemy import select

from app.core.models import Card, Profile
from app.services import conversation
from app.services import words

PARAGRAPH = ("昨日は雨でした。今日は公園で犬と遊びました。とても楽しかったです。")


@pytest.fixture()
def local_scope(db_session, monkeypatch):
    @contextmanager
    def scope():
        yield db_session
    monkeypatch.setattr(words, "session_scope", scope)
    return db_session


def _cards(s):
    return s.execute(select(Card)).scalars().all()


def test_mine_llm_picks_the_sentence(local_scope):
    def llm(_messages):
        return json.dumps({
            "sentence": "今日は公園で犬と遊びました。",
            "sentence_translation": "Today I played with a dog in the park.",
            "word_gloss": "to play", "word_reading": "あそびました",
            "usage_note": "遊ぶ takes と for playmates."}, ensure_ascii=False)

    assert words.mine_card(1, "ja", PARAGRAPH, "遊びました", llm=llm)
    card = _cards(local_scope)[0]
    assert card.card_type == "cloze"
    assert card.front == "今日は公園で犬と＿＿。"          # sentence, not paragraph
    assert "昨日は雨でした" not in card.front
    lines = card.back.split("\n")
    assert lines[0] == "今日は公園で犬と遊びました。"      # speakable first line
    assert "to play" in card.back
    assert "Today I played" in card.back
    # repeat mining the same spot doesn't duplicate
    assert not words.mine_card(1, "ja", PARAGRAPH, "遊びました", llm=llm)
    assert len(_cards(local_scope)) == 1


def test_mine_fallback_still_makes_a_sentence_card(local_scope):
    def broken(_messages):
        raise RuntimeError("provider down")

    assert words.mine_card(1, "ja", PARAGRAPH, "犬", llm=broken)
    card = _cards(local_scope)[0]
    assert card.front == "今日は公園で＿＿と遊びました。"  # mechanical split
    assert card.back == "今日は公園で犬と遊びました。"


def test_mine_trims_multi_sentence_span(local_scope):
    def greedy(_messages):  # verbatim but grabbed TWO sentences (seen live)
        return json.dumps({"sentence": "今日は公園で犬と遊びました。とても楽しかったです。",
                           "word_gloss": "dog"}, ensure_ascii=False)

    assert words.mine_card(1, "ja", PARAGRAPH, "犬", llm=greedy)
    card = _cards(local_scope)[0]
    assert card.front == "今日は公園で＿＿と遊びました。"
    assert "楽しかった" not in card.front


def test_mine_rejects_llm_paraphrase(local_scope):
    def sneaky(_messages):  # paraphrased "sentence" not verbatim in the text
        return json.dumps({"sentence": "犬と遊んだ。", "word_gloss": "dog"},
                          ensure_ascii=False)

    assert words.mine_card(1, "ja", PARAGRAPH, "犬", llm=sneaky)
    card = _cards(local_scope)[0]
    assert card.front.startswith("今日は公園で＿＿")       # fell back to verbatim


def test_phrase_card_from_highlight(local_scope):
    def llm(_messages):
        return json.dumps({"translation": "it can't be helped",
                           "reading": "しかたがない",
                           "note": "Set phrase; resigned acceptance."},
                          ensure_ascii=False)

    assert words.phrase_card(1, "ja", "仕方がない",
                             context_text="まあ、仕方がないですね。", llm=llm)
    card = _cards(local_scope)[0]
    assert card.card_type == "phrase"
    assert card.front == "仕方がない"
    assert "it can't be helped" in card.back
    assert "しかたがない" in card.back
    # dedupe: highlighting the same phrase again makes nothing
    assert not words.phrase_card(1, "ja", "仕方がない", llm=llm)
    assert len(_cards(local_scope)) == 1


def test_phrase_card_fallback_keeps_context(local_scope):
    def broken(_messages):
        raise RuntimeError("down")

    assert words.phrase_card(1, "ja", "仕方がない",
                             context_text="まあ、仕方がないですね。今日は帰ります。",
                             llm=broken)
    card = _cards(local_scope)[0]
    assert card.back == "まあ、仕方がないですね。"          # the sentence it came from


def test_custom_card_from_description(local_scope):
    def llm(_messages):
        return json.dumps({
            "front": "「まるで夢＿＿」 — complete the 'as if' pattern",
            "back": "まるで夢みたいに — as if it were a dream.\n"
                    "まるで…みたいに frames a vivid comparison.",
            "grammar_id": "まるで-みたいに"}, ensure_ascii=False)

    res = words.custom_card(
        1, "ja", "まるで夢みたいに",
        "make a card for the まるで…みたいに structure",
        context_text="まるで夢みたいに楽しかったです。",
        teacher_note="まるで…みたいに means 'as if / just like'.", llm=llm)
    assert res["ok"] and res["grammar_id"] == "まるで-みたいに"
    card = _cards(local_scope)[0]
    assert card.card_type == "custom"
    assert "まるで夢＿＿" in card.front
    assert "vivid comparison" in card.back
    from app.core.models import GrammarPoint
    gp = local_scope.execute(select(GrammarPoint)).scalars().all()
    assert [g.canonical_id for g in gp] == ["まるで-みたいに"]
    # asking for the same card again doesn't duplicate
    res2 = words.custom_card(1, "ja", "まるで夢みたいに", "same again",
                             llm=llm)
    assert res2.get("duplicate")
    assert len(_cards(local_scope)) == 1


def test_custom_card_fallback_keeps_the_note(local_scope):
    def broken(_messages):
        raise RuntimeError("down")

    res = words.custom_card(1, "ja", "まるで夢みたいに", "card please",
                            teacher_note="means 'as if'", llm=broken)
    assert res["ok"]
    card = _cards(local_scope)[0]
    assert card.front == "まるで夢みたいに"
    assert card.back == "means 'as if'"


def _seed_word(s, lemma, reading, pos, gloss):
    from app.core.models import Lexeme, Sense
    lx = Lexeme(language="ja", lemma=lemma, lemma_reading=reading,
                pos_class=pos, band=1, spellings=[lemma],
                verified_status="unverified")
    s.add(lx)
    s.flush()
    s.add(Sense(lexeme=lx.id, gloss_native=gloss))
    s.flush()
    return lx


def test_revise_card_proposes_without_writing(local_scope):
    s = local_scope
    card = Card(user=1, language="ja", item_type="pattern", item_id=0,
                card_type="cloze",
                front="新しい曲の作り方に、＿＿ていないから？",
                back="新しい曲の作り方に、ハマっていないから？\n"
                     "ハマっ（はまっ）— to be into")
    s.add(card)
    s.flush()
    seen = {}

    def llm(messages):
        seen["prompt"] = messages[0]["content"]
        return json.dumps({
            "front": "新しい曲の作り方に、＿＿ていないから？",
            "back": "新しい曲の作り方に、ハマっていないから？\n"
                    "ハマっ（はまっ）— to be into\n"
                    "例: ゲームにハマっています。— I'm hooked on a game."},
            ensure_ascii=False)

    res = words.revise_card(1, "ja", card.id,
                            "add a few example sentences for ハマる", llm=llm)
    assert res["ok"] and "ゲームにハマっています" in res["back"]
    # the LLM saw the current card + the request, with the cloze guard
    assert "ハマっ（はまっ）— to be into" in seen["prompt"]
    assert "add a few example sentences" in seen["prompt"]
    assert "keep the ＿＿ blank" in seen["prompt"]
    # and NOTHING was written — only /api/cards/update applies it
    assert card.back.count("\n") == 1
    assert "例" not in card.back


def test_revise_card_guards(local_scope):
    assert "error" in words.revise_card(1, "ja", 999, "whatever")
    card = Card(user=1, language="ja", item_type="pattern", item_id=0,
                card_type="phrase", front="仕方がない", back="it can't be helped")
    local_scope.add(card)
    local_scope.flush()
    assert "error" in words.revise_card(1, "ja", card.id, "   ")

    def broken(_messages):
        raise RuntimeError("down")
    assert "error" in words.revise_card(1, "ja", card.id, "add nuance",
                                        llm=broken)


def test_tl_definition_prefers_known_and_caches(local_scope):
    lx = _seed_word(local_scope, "犬", "いぬ", "noun", "dog")
    calls = {"n": 0}

    def llm(_messages):
        calls["n"] += 1
        return json.dumps(
            {"definition": "よく「ワンワン」と鳴く動物です。"},
            ensure_ascii=False)

    res = words.tl_definition(1, "ja", lx.id, llm=llm)
    assert res["definition"] == "よく「ワンワン」と鳴く動物です。"
    # second ask is a cache hit — the LLM is never called again
    res2 = words.tl_definition(1, "ja", lx.id, llm=llm)
    assert res2.get("cached") and calls["n"] == 1


def test_tl_definition_unknown_word(local_scope):
    assert "error" in words.tl_definition(1, "ja", 999999)


def test_translate_descends_the_register(db_session):
    prof = Profile(user=1, language="ja", register=2, onboarded=True)
    db_session.add(prof)
    db_session.flush()
    # what /api/chat/translate posts on a fresh translation
    conversation.update_register(db_session, prof, reveal_rate=None,
                            coherent=None, said_confused=True)
    assert prof.register == 1
    assert (prof.trigger_snapshot or {}).get("reg_good_turns") == 0
