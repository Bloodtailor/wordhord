"""Learn-list prioritization (frontier) + the student-facts document
(memories). No network — LLMs are fakes."""
from __future__ import annotations

import json
from contextlib import contextmanager

import pytest

from app.core import estimator
from app.core.models import (BlackBook, Card, ChatMessage, KnowledgeState,
                             Lexeme, Queue)
from app.services import frontier, memories


def _lex(s, lemma, reading="よみ", status="learning"):
    lx = Lexeme(language="ja", lemma=lemma, lemma_reading=reading,
                pos_class="noun", band=2, spellings=[lemma],
                verified_status="unverified")
    s.add(lx)
    s.flush()
    s.add(KnowledgeState(user=1, language="ja", item_type="lexeme",
                         item_id=lx.id, channel=estimator.OVERALL,
                         status=status))
    s.flush()
    return lx


def test_learn_list_weights(db_session):
    s = db_session
    a = _lex(s, "あ")   # queued
    b = _lex(s, "い")   # has a card
    c = _lex(s, "う")   # black book
    _lex(s, "え")       # merely encountered — not on the list
    s.add(Queue(user=1, language="ja", lexeme=a.id))
    s.add(Card(user=1, language="ja", item_type="lexeme", item_id=b.id,
               card_type="whole-word"))
    s.add(BlackBook(user=1, language="ja", lexeme=c.id))
    s.flush()
    ids = frontier.learn_list(s, 1, "ja")
    assert ids == [c.id, b.id, a.id]   # 黒本 > flashcard > queue


def test_learn_list_ignores_spent_claims(db_session):
    s = db_session
    a = _lex(s, "あ")
    b = _lex(s, "い")
    c = _lex(s, "う")
    s.add(Queue(user=1, language="ja", lexeme=a.id, consumed=True))
    s.add(Card(user=1, language="ja", item_type="lexeme", item_id=b.id,
               card_type="whole-word", suspended=True))
    import datetime as dt
    s.add(BlackBook(user=1, language="ja", lexeme=c.id,
                    struck_ts=dt.datetime.now(dt.timezone.utc)))
    s.flush()
    assert frontier.learn_list(s, 1, "ja") == []


def test_frontier_due_leads_with_learn_list(db_session):
    s = db_session
    bb = _lex(s, "黒", status="learning")
    card = _lex(s, "札", status="learning")
    q = _lex(s, "列", status="learning")
    _lex(s, "遇", status="encountered")   # probe, comes after
    s.add(BlackBook(user=1, language="ja", lexeme=bb.id))
    s.add(Card(user=1, language="ja", item_type="lexeme", item_id=card.id,
               card_type="whole-word"))
    s.add(Queue(user=1, language="ja", lexeme=q.id))
    s.flush()
    got = [lx.id for lx in frontier.frontier(s, 4, "due", "ja")]
    assert got[:3] == [bb.id, card.id, q.id]
    assert len(got) == 4


def test_frontier_reinforce_prioritizes_learn_list(db_session):
    s = db_session
    bb = _lex(s, "黒", status="familiar")
    for i in range(10):
        _lex(s, f"語{i}", status="learning")
    s.add(BlackBook(user=1, language="ja", lexeme=bb.id))
    s.flush()
    for _ in range(5):   # shuffled pool — must lead every time
        got = frontier.frontier(s, 5, "reinforce70/new30", "ja")
        assert got[0].id == bb.id


# ------------------------------------------------------- facts document

@pytest.fixture()
def mem_scope(db_session, monkeypatch):
    @contextmanager
    def scope():
        yield db_session
    monkeypatch.setattr(memories, "session_scope", scope)
    return db_session


def _say(s, role, text):
    m = ChatMessage(user=1, language="ja", chat="main", role=role, text=text)
    s.add(m)
    s.flush()
    return m.id


def test_conversation_fill_is_newest_first():
    msgs = [("student", "old " * 50), ("teacher", "middle"),
            ("student", "newest")]
    out = memories._conversation_fill(msgs, budget=6)
    assert "newest" in out and "old" not in out
    # chronological order preserved for what fits
    big = memories._conversation_fill(msgs, budget=10_000)
    assert big.index("old") < big.index("newest")


def test_update_facts_writes_document_and_cursor(mem_scope):
    _say(mem_scope, "student", "サッカーが好きです。毎日します。")
    last = _say(mem_scope, "teacher", "いいですね！")
    seen = {}

    def llm(messages):
        seen["prompt"] = messages[0]["content"]
        return json.dumps({"document": "- plays soccer daily"},
                          ensure_ascii=False)

    text = memories.update_facts(1, "ja", llm=llm)
    assert text == "- plays soccer daily"
    assert "サッカーが好きです" in seen["prompt"]   # conversation included
    f = memories.get_facts(mem_scope, 1, "ja")
    assert f["text"] == "- plays soccer daily"
    assert f["cursor"] == last
    assert memories.dossier(mem_scope, 1, "ja").endswith("- plays soccer daily")


def test_maybe_update_waits_for_enough_turns(mem_scope):
    calls = {"n": 0}

    def llm(_messages):
        calls["n"] += 1
        return '{"document": "- x"}'

    for k in range(3):
        _say(mem_scope, "student", f"turn {k}")
    assert memories.maybe_update_facts(1, "ja", every=4, llm=llm) is False
    _say(mem_scope, "teacher", "turn 4")
    assert memories.maybe_update_facts(1, "ja", every=4, llm=llm) is True
    assert calls["n"] == 1
    # cursor advanced — no re-run until 4 MORE messages land
    assert memories.maybe_update_facts(1, "ja", every=4, llm=llm) is False


# ---------------------------------------------------- learning profile

def test_ask_log_stores_and_caps(mem_scope):
    for i in range(memories.ASK_LOG_CAP + 5):
        memories.log_ask(mem_scope, 1, "ja", f"断片{i}", f"q{i}", f"a{i}")
    log = memories.ask_log(mem_scope, 1, "ja")
    assert len(log) == memories.ASK_LOG_CAP
    assert log[-1]["q"] == f"q{memories.ASK_LOG_CAP + 4}"   # newest kept


def test_update_profile_sees_all_signal_kinds(mem_scope):
    s = mem_scope
    # teacher turn the student needed translated
    t = ChatMessage(user=1, language="ja", chat="main", role="teacher",
                    text="今日は難しい話をしましょう。",
                    meta={"translation": "Let's talk about something hard."})
    s.add(t)
    # student turn with a ✎ correction
    st = ChatMessage(user=1, language="ja", chat="main", role="student",
                     text="ギターを引きました。",
                     pencil={"kind": "correction",
                             "rewrite": "ギターを弾きました。",
                             "why_en": "弾く for instruments"})
    s.add(st)
    s.flush()
    # an ask-teacher exchange and an in-chat lookup
    memories.log_ask(s, 1, "ja", "まるで夢みたいに",
                     "Is this a special phrase?", "Yes — まるで…みたいに.")
    lx = _lex(s, "難しい")
    from app.core.models import Evidence
    s.add(Evidence(user=1, language="ja", item_type="lexeme", item_id=lx.id,
                   channel="read_kanji_ctx", signal="reveal_click",
                   activity="chat:main"))
    s.flush()
    seen = {}

    def llm(messages):
        seen["prompt"] = messages[0]["content"]
        return json.dumps({"document":
                           "## Struggles\n- confuses 引く/弾く [✎]"},
                          ensure_ascii=False)

    text = memories.update_profile(1, "ja", llm=llm)
    assert text.startswith("## Struggles")
    p = seen["prompt"]
    assert "✎ correction: ギターを弾きました。" in p       # pencil marker
    assert "asked for a full translation" in p              # translate marker
    assert "まるで夢みたいに" in p                           # ask-teacher Q&A
    assert "難しい" in p and "LOOKED UP" in p               # lookups block
    assert "KNOWLEDGE COUNTS" in p
    prof = memories.get_profile(s, 1, "ja")
    assert prof["text"] == text and prof["cursor"] == st.id


def test_profile_cursor_is_independent_of_facts(mem_scope):
    for k in range(4):
        _say(mem_scope, "student", f"turn {k}")
    calls = {"facts": 0, "profile": 0}

    def facts_llm(_m):
        calls["facts"] += 1
        return '{"document": "- f"}'

    def prof_llm(_m):
        calls["profile"] += 1
        return '{"document": "## p"}'

    assert memories.maybe_update_facts(1, "ja", every=4, llm=facts_llm)
    # facts ran and advanced ITS cursor; the profile still sees 4 new turns
    assert memories.maybe_update_profile(1, "ja", every=4, llm=prof_llm)
    assert calls == {"facts": 1, "profile": 1}
    assert memories.maybe_update_profile(1, "ja", every=4, llm=prof_llm) is False


def test_user_edit_is_kept_and_fed_back(mem_scope):
    memories.set_facts_text(mem_scope, 1, "ja", "- edited by hand")
    _say(mem_scope, "student", "こんにちは")
    seen = {}

    def llm(messages):
        seen["prompt"] = messages[0]["content"]
        return '{"document": "- edited by hand\\n- greets in Japanese"}'

    memories.update_facts(1, "ja", llm=llm)
    assert "- edited by hand" in seen["prompt"]   # doc fed to the LLM
