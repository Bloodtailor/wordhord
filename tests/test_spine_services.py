"""The spine services (Step 5b): the promises the rooms now rely on.

Each of these was a real defect found while migrating a room off the ORM —
two copies of "the same" query that had come to mean different things.
"""
from __future__ import annotations

import datetime as dt

from app.core.models import Content, Lexeme, Profile, Sense
from app.services import cards, content_pool, lexicon, profiles, transcript


def test_transcript_reads_come_back_oldest_first(db_session):
    """Every caller wants oldest-first, but the query has to run
    newest-first to take the last N. Five rooms each reversed it by hand."""
    s = db_session
    for text in ("one", "two", "three", "four"):
        transcript.add(s, 1, "ja", "main", "student", text)
    assert [m.text for m in transcript.recent(s, 1, "ja", "main", 3)] == \
        ["two", "three", "four"]
    assert [m.text for m in transcript.around(
        s, 1, "ja", "main", msg_id=3, limit=2)] == ["two", "three"]
    assert transcript.last_teacher(s, 1, "ja", "main") is None


def test_a_new_card_is_actually_due(db_session):
    """Chat's ✎ pattern card was built by hand with no FSRS state and a
    NULL due date, so `due <= now` never matched it: a card the learner
    deliberately made could never come up for review."""
    s = db_session
    card = cards.create(s, 1, "ja", item_type="pattern", item_id=0,
                        card_type="recall", front="a", back="b")
    s.flush()
    assert card.due is not None
    assert cards.due_count(s, 1, "ja") == 1
    assert [c.id for c in cards.due(s, 1, "ja")] == [card.id]


def test_the_component_deck_is_counted_and_served_alike(db_session):
    """Home counts the component deck with `component_due_count` and the
    Kanji wing serves it with `component_due` — same filters, or Home
    advertises cards the room will not show."""
    s = db_session
    cards.create(s, 1, "ja", item_type="component", item_id=1,
                 card_type="component", front="氵", back="water")
    cards.create(s, 1, "ja", item_type="lexeme", item_id=1,
                 card_type="whole-word", front="水", back="water")
    s.flush()
    assert cards.component_due_count(s, 1, "ja") == 1
    assert len(cards.component_due(s, 1, "ja")) == 1
    assert cards.due_count(s, 1, "ja") == 1          # the lexeme card only
    assert cards.due_count(s, 1, "ja") == len(cards.due(s, 1, "ja"))


def test_an_archived_run_is_never_the_active_profile(db_session):
    """An archived run's rows stay in the database forever so restore can
    be lossless — a profile read without the filter hands back a run the
    learner put away."""
    s = db_session
    s.add(Profile(user=1, language="ja", archived=True, onboarded=True))
    s.flush()
    assert profiles.active(s, 1, "ja") is None
    assert profiles.started(s, 1) == []
    assert len(profiles.all_runs(s, 1)) == 1     # Settings still sees it
    live = profiles.create(s, 1, "ja", onboarded=True)
    assert profiles.active(s, 1, "ja").id == live.id


def test_flagged_content_leaves_every_listing(db_session):
    """The Reader drops a book by flagging it; Listening excluded flagged
    rows from its queue and Pimsleur did not."""
    s = db_session
    for i in range(2):
        s.add(Content(language="ja", kind="episode", text=f"ep{i}",
                      envelope={}, created=dt.datetime.now()))
    s.flush()
    assert len(content_pool.recent(s, "episode", "ja")) == 2
    content_pool.flag(s, 1)
    s.flush()
    assert [c.text for c in content_pool.recent(s, "episode", "ja")] == ["ep1"]
    assert content_pool.all_of_kind(s, "episode", "ja") == \
        content_pool.recent(s, "episode", "ja")[::-1]


def test_primary_and_commonest_sense_are_different_questions(db_session):
    """The first-recorded meaning is what a gloss surface shows; the
    most-attested one is what a definition should describe. Both queries
    existed under one name."""
    s = db_session
    lx = Lexeme(language="ja", lemma="辛い", pos_class="adjective")
    s.add(lx)
    s.flush()
    s.add(Sense(lexeme=lx.id, gloss_native="spicy", occurrences=1))
    s.add(Sense(lexeme=lx.id, gloss_native="painful", occurrences=9))
    s.flush()
    assert lexicon.primary_sense(s, lx.id).gloss_native == "spicy"
    assert lexicon.commonest_sense(s, lx.id).gloss_native == "painful"
    assert lexicon.gloss(s, lx.id) == "spicy"
    assert lexicon.gloss(s, 99999) == ""
