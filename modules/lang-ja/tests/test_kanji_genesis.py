"""Kanji Genesis — breakdown, learn, combo cards, the Congress
rename→stale-story chain, and the auto component deck. No network.

Moved here with the room in Step 8: it tests this module’s own behaviour
and goes when the folder does. `Kanji`, `Component` and `LexemeKanji` come
from the module now; `Card`, `Lexeme`, `Sense` and `Evidence` are the
spine’s, and the code under test only reaches them through services.
"""
from __future__ import annotations

import importlib
import json
from contextlib import contextmanager

import pytest
from sqlalchemy import select

from app.core.models import Card, Evidence, Lexeme, Sense

ja_models = importlib.import_module("modules.lang-ja.models")
characters = importlib.import_module("modules.lang-ja.kanji.characters")
components = importlib.import_module("modules.lang-ja.kanji.components")
study = importlib.import_module("modules.lang-ja.kanji.study")
Kanji, Component, LexemeKanji = (ja_models.Kanji, ja_models.Component,
                                 ja_models.LexemeKanji)

KANJI_MODULES = (characters, components, study)


@pytest.fixture()
def wired(db_session, monkeypatch):
    @contextmanager
    def scope():
        yield db_session
    for mod in KANJI_MODULES:   # each file opens its own session
        monkeypatch.setattr(mod, "session_scope", scope)
    return db_session


def _llm_for(char="毎", comp="毋"):
    def llm(_messages):
        return json.dumps({"kanji": [{
            "char": char, "meanings": ["every", "each"],
            "kun": ["ごと"], "on": ["マイ"],
            "components": [{"glyph": comp, "role": "semantic",
                            "name_candidates": ["the sealed jar",
                                                "the barred window"]}],
            "story": f"The {comp} appears every single day.",
            "stroke_note": "top stroke first"}]}, ensure_ascii=False)
    return llm


def test_ensure_kanji_data_generates_once(wired):
    calls = {"n": 0}
    base = _llm_for()

    def counting(messages):
        calls["n"] += 1
        return base(messages)

    data = characters.ensure_kanji_data(["毎"], "ja", llm=counting)
    k = data["毎"]
    assert k["kun"] == ["ごと"] and k["on"] == ["マイ"]
    assert k["meanings"] == ["every", "each"]
    assert "every single day" in k["story"] and not k["story_stale"]
    assert k["components"][0]["glyph"] == "毋"
    assert k["components"][0]["candidates"] == ["the sealed jar",
                                                "the barred window"]
    # the component got its automatic flashcard (the separate deck)
    comp = wired.execute(select(Component).where(
        Component.glyph == "毋")).scalars().first()
    card = wired.execute(select(Card).where(
        Card.item_type == "component", Card.item_id == comp.id)).scalars().first()
    assert card is not None and card.front == "毋"
    assert "unnamed" in card.back
    # complete data → the second ask never touches the LLM
    characters.ensure_kanji_data(["毎"], "ja", llm=counting)
    assert calls["n"] == 1


def test_rename_flags_stories_and_updates_card(wired):
    characters.ensure_kanji_data(["毎"], "ja", llm=_llm_for())
    comp = wired.execute(select(Component).where(
        Component.glyph == "毋")).scalars().first()
    assert components.set_component_name(wired, comp.id, "the sealed jar")
    k = wired.execute(select(Kanji).where(Kanji.char == "毎")).scalars().first()
    assert k.story_stale is True                 # story used the old world
    card = wired.execute(select(Card).where(
        Card.item_type == "component", Card.item_id == comp.id)).scalars().first()
    assert card.back.startswith("the sealed jar")
    assert "毎" in card.back                      # seen-inside line


def test_learn_kanji_cards_once_and_posts_evidence(wired):
    llm = _llm_for()
    assert study.learn_kanji(1, "ja", "毎", llm=llm)["ok"]
    assert study.learn_kanji(1, "ja", "毎", llm=llm)["ok"]   # idempotent card
    cards = wired.execute(select(Card).where(
        Card.item_type == "kanji")).scalars().all()
    assert len(cards) == 1
    assert cards[0].front == "毎" and "kun: ごと" in cards[0].back
    ev = wired.execute(select(Evidence).where(
        Evidence.item_type == "kanji")).scalars().all()
    assert len(ev) == 2 and ev[0].activity == "kanji_genesis"


def test_combo_card_lists_each_kanji(wired):
    def llm(_messages):
        return json.dumps({"kanji": [
            {"char": "毎", "meanings": ["every"], "kun": ["ごと"], "on": ["マイ"],
             "components": [], "story": "s1", "stroke_note": ""},
            {"char": "日", "meanings": ["day", "sun"], "kun": ["ひ"], "on": ["ニチ"],
             "components": [], "story": "s2", "stroke_note": ""}]},
            ensure_ascii=False)

    lx = Lexeme(language="ja", lemma="毎日", lemma_reading="まいにち",
                pos_class="noun", band=1, spellings=["毎日"],
                verified_status="unverified")
    wired.add(lx)
    wired.flush()
    wired.add(Sense(lexeme=lx.id, gloss_native="every day"))
    wired.flush()
    res = study.combo_card(1, "ja", lx.id, llm=llm)
    assert res["ok"]
    card = wired.execute(select(Card).where(
        Card.card_type == "kanji-combo")).scalars().first()
    assert card.front == "毎日"
    assert "まいにち — every day" in card.back
    assert "毎（" in card.back and "日（" in card.back
    assert study.combo_card(1, "ja", lx.id, llm=llm).get("duplicate")


def test_refresh_story_uses_new_names(wired):
    characters.ensure_kanji_data(["毎"], "ja", llm=_llm_for())
    comp = wired.execute(select(Component).where(
        Component.glyph == "毋")).scalars().first()
    components.set_component_name(wired, comp.id, "the sealed jar")

    def llm(messages):
        assert "the sealed jar" in messages[0]["content"]   # names fed in
        return '{"story": "The sealed jar opens every morning."}'

    res = characters.refresh_story("毎", "ja", llm=llm)
    assert res["ok"]
    k = wired.execute(select(Kanji).where(Kanji.char == "毎")).scalars().first()
    assert k.story == "The sealed jar opens every morning."
    assert k.story_stale is False


def test_words_with_kanji_lists_hoard_words(wired):
    lx = Lexeme(language="ja", lemma="毎日", lemma_reading="まいにち",
                pos_class="noun", band=1)
    wired.add(lx)
    wired.flush()
    wired.add(Sense(lexeme=lx.id, gloss_native="every day"))
    wired.add(LexemeKanji(lexeme=lx.id, char="毎", position=0))
    wired.add(LexemeKanji(lexeme=lx.id, char="日", position=1))
    wired.flush()
    words = study.words_with_kanji("毎", "ja")
    assert [w["lemma"] for w in words] == ["毎日"]
    assert words[0]["reading"] == "まいにち"
    assert words[0]["gloss"] == "every day"
    assert words[0]["status"] == "unseen"
    assert study.words_with_kanji("水", "ja") == []


def test_component_notes_generate_once_and_reach_the_wing(wired):
    characters.ensure_kanji_data(["毎"], "ja", llm=_llm_for())
    calls = {"n": 0}

    def llm(messages):
        calls["n"] += 1
        assert "毋" in messages[0]["content"]
        assert "the sealed jar" in messages[0]["content"]   # candidates fed in
        return json.dumps({"components": [{
            "glyph": "毋",
            "note": "A sealed jar shape; inside kanji it whispers 'do not'."}]},
            ensure_ascii=False)

    notes = components.ensure_component_notes(["毋"], llm=llm)
    assert "sealed jar" in notes["毋"]
    comp = wired.execute(select(Component).where(
        Component.glyph == "毋")).scalars().first()
    assert comp.canon_notes.startswith("A sealed jar")
    # stored → the second ask never touches the LLM
    components.ensure_component_notes(["毋"], llm=llm)
    assert calls["n"] == 1
    comps = {c["glyph"]: c for c in study.wing("ja", 1)["components"]}
    assert "sealed jar" in comps["毋"]["note"]


def test_wing_counts_and_components(wired):
    study.learn_kanji(1, "ja", "毎", llm=_llm_for())
    w = study.wing("ja", 1)
    chars = {k["char"]: k for k in w["kanji"]}
    assert "毎" in chars and chars["毎"]["has_card"]
    comps = {c["glyph"]: c for c in w["components"]}
    assert "毋" in comps and "毎" in comps["毋"]["used_in"]
    assert w["component_due"] >= 1               # the auto card is due now
