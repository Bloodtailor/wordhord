"""Second-generation drill sets: the engine drafts, `services/authoring.py`
gathers the context and shelves the result. The tests drive the real path
(authoring), because that is what a room calls. No network — the LLMs are
fakes and annotation runs local-first against the in-memory DB."""
from __future__ import annotations

import json
from contextlib import contextmanager

import pytest
from sqlalchemy import select

from app.core.models import Content
from app.engine import localtok
from app.engine.generators import drill_sets
from app.services import authoring

ja = pytest.mark.skipif(not localtok.available("ja"),
                        reason="sudachipy not installed")


@pytest.fixture()
def wired(db_session, monkeypatch):
    """Route every session_scope the generators touch to the test DB, and
    stub the gap-annotation LLM so no network is needed."""
    from app.engine import annotate
    from app.core.db import set_state
    from app.services import wing_pool
    import app.core.db as core_db

    @contextmanager
    def scope():
        yield db_session
    import app.engine.generators as gen_pkg
    # `twopass` is NOT in this list any more: the two-pass engine stopped
    # opening sessions when the turn moved to `services/conversation.py`.
    for mod in (authoring, annotate, gen_pkg, wing_pool):
        monkeypatch.setattr(mod, "session_scope", scope)
    monkeypatch.setattr(core_db, "session_scope", scope)
    # the known sample falls back to the wing pool when known words are thin
    # (true here — these fixtures seed no lexemes) — pre-cache an empty pool
    # so ensure_pool() never reaches for the real generation LLM.
    set_state(db_session, "wing_pool:ja", {"emoji": {}, "kana": {}, "ids": []})

    def gap_llm(messages):
        import re
        idxs = re.findall(r"^(\d+)\. 「(.+?)」", messages[0]["content"], re.M)
        toks = [{"i": int(i), "gloss_en": f"g-{s}", "band": 3}
                for i, s in idxs]
        return json.dumps({"tokens": toks, "grammar_points": []},
                          ensure_ascii=False)
    monkeypatch.setattr(annotate, "_default_llm", gap_llm)
    return db_session


def _rows(s, kind):
    return s.execute(select(Content).where(
        Content.kind == kind)).scalars().all()


@ja
def test_find_span_exact_and_containing():
    tiles = drill_sets._tiles("公園で犬と遊びました。", "ja")
    surfaces = [t["t"] for t in tiles]
    a, b = drill_sets._find_span(tiles, "犬")
    assert surfaces[a] == "犬" and a == b
    a, b = drill_sets._find_span(tiles, "犬と遊び")   # spans several tiles
    assert "".join(surfaces[a:b + 1]).find("犬と遊び") >= 0
    assert drill_sets._find_span(tiles, "存在しない") is None


@ja
def test_cloze_set_validates_and_stores(wired):
    def llm(_m):
        return json.dumps({"items": [
            {"sentence": "毎日公園で犬と遊びます。", "target": "犬",
             "distractors": ["猫", "山", "本"], "why": "dogs play"},
            {"sentence": "これは変です。", "target": "違うもの",   # not in sentence
             "distractors": ["a", "b"]},
        ]}, ensure_ascii=False)

    stored = authoring.drill_set("cloze", "ja", llm=llm)
    assert stored == 1
    row = _rows(wired, "drill2_cloze")[0]
    meta = row.envelope["meta"]["drill2"]
    assert meta["blanked"] == "毎日公園で＿＿と遊びます。"
    assert sorted(meta["choices"]) == sorted(["犬", "猫", "山", "本"])
    assert meta["target_lexeme_id"]        # resolved from the envelope


@ja
def test_stranger_set_marks_clickable_span(wired):
    def llm(_m):
        return json.dumps({"items": [
            {"correct": "学校に行きます。", "wrong": "学校で行きます。",
             "error_surface": "で", "corrected_surface": "に",
             "error_type": "wrong particle",
             "why": "に marks the destination."},
        ]}, ensure_ascii=False)

    assert authoring.drill_set("stranger", "ja", llm=llm) == 1
    meta = _rows(wired, "drill2_stranger")[0].envelope["meta"]["drill2"]
    tiles = [t["t"] for t in meta["tiles"]]
    assert tiles[meta["wrong_from"]] == "で"
    assert meta["corrected"] == "に"
    assert meta["correct_sentence"] == "学校に行きます。"
    assert "destination" in meta["why"]


@ja
def test_reorder_set_keeps_extras_out_of_order(wired):
    def llm(_m):
        return json.dumps({"items": [
            {"sentence": "毎日公園で犬と遊びます。", "gloss_en": "I play…",
             "extras": ["猫", "学校", "犬"]},   # 犬 IS in the sentence: dropped
        ]}, ensure_ascii=False)

    assert authoring.drill_set("reorder", "ja", llm=llm) == 1
    meta = _rows(wired, "drill2_reorder")[0].envelope["meta"]["drill2"]
    assert "犬" in meta["order"] and "犬" not in meta["extras"]
    assert set(meta["extras"]) == {"猫", "学校"}
    assert "。" not in meta["order"]           # punct never becomes a tile


@ja
def test_advice_set_requires_exactly_one_genuine(wired):
    def llm(_m):
        return json.dumps({"items": [
            {"setup": "最近眠れません。", "question": "どうしたらいいですか？",
             "setup_native": "I can't sleep lately.",
             "question_native": "What should I do?",
             "options": [
                 {"text": "寝る前にスマホを見ないでください。",
                  "native": "Don't look at your phone before bed.",
                  "genuine": True},
                 {"text": "コーヒーを十杯飲んでください。",
                  "native": "Drink ten cups of coffee.", "genuine": False},
                 {"text": "屋根で寝てください。",
                  "native": "Sleep on the roof.", "genuine": False}]},
            {"setup": "x", "question": "y", "options": [   # two genuine: reject
                {"text": "a", "genuine": True},
                {"text": "b", "genuine": True}]},
        ]}, ensure_ascii=False)

    assert authoring.drill_set("advice", "ja", llm=llm) == 1
    meta = _rows(wired, "drill2_advice")[0].envelope["meta"]["drill2"]
    assert len(meta["options"]) == 3
    assert meta["options"][meta["right"]]["text"] == \
        "寝る前にスマホを見ないでください。"
    assert meta["setup_native"] == "I can't sleep lately."


def test_hoard_block_lists_every_status(db_session):
    from app.core import estimator
    from app.core.models import BlackBook, KnowledgeState, Lexeme
    s = db_session
    made = {}
    for lemma, status in (("犬", "mastered"), ("猫", "familiar"),
                          ("鳥", "learning"), ("馬", "encountered")):
        lx = Lexeme(language="ja", lemma=lemma, lemma_reading="x",
                    pos_class="noun", band=1, spellings=[lemma],
                    verified_status="unverified")
        s.add(lx)
        s.flush()
        s.add(KnowledgeState(user=1, language="ja", item_type="lexeme",
                             item_id=lx.id, channel=estimator.OVERALL,
                             status=status))
        made[status] = lx
    s.add(BlackBook(user=1, language="ja", lexeme=made["learning"].id))
    s.flush()
    block = authoring._hoard_block(s, 1, "ja")
    assert "MASTERED (use freely): 犬" in block
    assert "FAMILIAR (good to reinforce): 猫" in block
    assert "LEARNING (actively acquiring — weave these in): 鳥" in block
    assert "ENCOUNTERED (met in passing only): 馬" in block
    assert "BLACK BOOK" in block and block.rindex("鳥") > block.index("BLACK BOOK")


@ja
def test_active_set_persists_and_resumes(wired, monkeypatch):
    from app.web.routes import drills as dr
    monkeypatch.setattr(dr, "session_scope",
                        authoring.session_scope)   # already routed to test DB
    monkeypatch.setattr(authoring, "kick_drill_refill_async",
                        lambda *a, **k: None)

    def llm(_m):
        return json.dumps({"items": [
            {"sentence": f"これは文{k}です。", "target": f"文{k}",
             "distractors": ["A", "B"]} for k in range(10)]},
            ensure_ascii=False)

    for _ in range(3):   # 30 buffered items: serve/serve-fresh never forge
        authoring.drill_set("cloze", "ja", llm=llm)

    first = dr.drill_set("cloze", "ja", 1)
    assert len(first["items"]) == 10 and first["resume"] is None
    ids = [it["content_id"] for it in first["items"]]

    # leaving unstarted and coming back: SAME set, no regeneration
    again = dr.drill_set("cloze", "ja", 1)
    assert [it["content_id"] for it in again["items"]] == ids
    assert again["resume"] == {"index": 0, "right": 0}

    # mid-set progress survives; resume offer carries position + score
    dr.save_progress("cloze", "ja", 1, index=4, right=3)
    back = dr.drill_set("cloze", "ja", 1)
    assert [it["content_id"] for it in back["items"]] == ids
    assert back["resume"] == {"index": 4, "right": 3}

    # explicit fresh start mid-set: a NEW set
    fresh = dr.drill_set("cloze", "ja", 1, fresh=1)
    assert fresh["resume"] is None
    assert [it["content_id"] for it in fresh["items"]] != ids

    # completing the set clears it: next visit serves another new one
    dr.save_progress("cloze", "ja", 1, index=10, right=8, done=True)
    nxt = dr.drill_set("cloze", "ja", 1)
    assert nxt["resume"] is None
    assert [it["content_id"] for it in nxt["items"]] != \
        [it["content_id"] for it in fresh["items"]]


@ja
def test_ensure_buffer_skips_when_full(wired):
    calls = {"n": 0}

    def llm(_m):
        calls["n"] += 1
        return json.dumps({"items": [
            {"sentence": f"これは文{k}です。", "target": f"文{k}",
             "distractors": ["A", "B"]} for k in range(10)]},
            ensure_ascii=False)

    assert authoring.ensure_drill_buffer("cloze", "ja", min_items=10, llm=llm) > 0
    assert calls["n"] == 1
    # buffer full now — no further generation
    assert authoring.ensure_drill_buffer("cloze", "ja", min_items=10, llm=llm) == 0
    assert calls["n"] == 1
