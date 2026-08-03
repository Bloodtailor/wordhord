"""The card deck — every room's way in to `Card` and to the `Queue` of
intents that feeds it.

Seven rooms reached past the services into this table and wrote the same
queries by hand; Home and the Daily Set had byte-identical due-count
queries, which is the rooms-share-behavior-through-services law broken in
the smallest possible way.

Rooms own their OWN activity tables. `Card` is spine: the deck is shared by
Flashcards, Home, the Daily Set, the Atlas, Chat's ✎ patterns and Kanji
Genesis's component deck, and each of them wants a different slice of it.

The component deck is deliberately excluded from the main due list — it is
the Kanji wing's own deck (the kanji module builds it), and mixing it into
review was a real defect.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import Card, Queue

COMPONENT = "component"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def due_count(s: OrmSession, user: int, language: str) -> int:
    """How many cards are ready right now — the number Home and the Daily
    Set show.

    It counts exactly what `due()` will serve. Home and the Daily Set used
    to run this query themselves WITHOUT excluding the component deck, so
    Home advertised 492 cards while Flashcards could only ever show 91 —
    401 of them belonged to the Kanji wing's separate deck. Two copies of
    one query that had quietly come to mean two different things.
    """
    return s.execute(select(func.count()).select_from(Card).where(
        Card.user == user, Card.language == language,
        Card.item_type != COMPONENT,
        Card.suspended == False,  # noqa: E712
        Card.due <= _now())).scalar() or 0


def component_due_count(s: OrmSession, user: int, language: str) -> int:
    """The Kanji wing's own deck, counted separately because it is served
    separately (`/api/kanji/component_cards`)."""
    return s.execute(select(func.count()).select_from(Card).where(
        Card.user == user, Card.language == language,
        Card.item_type == COMPONENT,
        Card.suspended == False,  # noqa: E712
        Card.due <= _now())).scalar() or 0


def due(s: OrmSession, user: int, language: str, limit: int = 50) -> list[Card]:
    """The review queue, soonest first. Excludes the component deck."""
    return list(s.execute(select(Card).where(
        Card.user == user, Card.language == language,
        Card.item_type != COMPONENT,
        Card.suspended == False,  # noqa: E712
        Card.due <= _now()).order_by(Card.due).limit(limit)).scalars())


def component_due(s: OrmSession, user: int, language: str,
                  limit: int = 30) -> list[Card]:
    """The Kanji wing's own review queue. It is counted by
    `component_due_count`, so it is served by the same filters — the room
    used to leave the language off and would have shown another language's
    component cards the moment one existed."""
    return list(s.execute(select(Card).where(
        Card.user == user, Card.language == language,
        Card.item_type == COMPONENT,
        Card.suspended == False,  # noqa: E712
        Card.due <= _now()).order_by(Card.due).limit(limit)).scalars())


def get(s: OrmSession, card_id: int) -> Card | None:
    return s.get(Card, card_id or 0)


def carded_item_ids(s: OrmSession, user: int, language: str,
                    item_type: str = "lexeme") -> set[int]:
    """Which items already have a live card — the Atlas's 🗂 marker."""
    return set(s.execute(select(Card.item_id).where(
        Card.user == user, Card.language == language,
        Card.item_type == item_type,
        Card.suspended == False)).scalars())  # noqa: E712


def exists(s: OrmSession, user: int, item_type: str, item_id: int,
           card_type: str) -> bool:
    return s.execute(select(Card.id).where(
        Card.user == user, Card.item_type == item_type,
        Card.item_id == item_id,
        Card.card_type == card_type)).first() is not None


def for_item(s: OrmSession, user: int, item_type: str,
             item_id: int) -> Card | None:
    """The card standing for one item, if there is one.

    Wanted where a card's face has to follow the thing it describes: the
    Component Congress ratifies a name and the component's own card must
    say the new one. The room holds the row and edits it; it still does not
    know the table.
    """
    return s.execute(select(Card).where(
        Card.user == user, Card.item_type == item_type,
        Card.item_id == item_id)).scalars().first()


def create(s: OrmSession, user: int, language: str, *, item_type: str,
           item_id: int, card_type: str, front: str, back: str,
           context_ref: str = "") -> Card:
    """A new card with a fresh FSRS state — the one place that is decided."""
    from app.services import fsrs_adapter
    state, first_due = fsrs_adapter.new_state()
    card = Card(user=user, language=language, item_type=item_type,
                item_id=item_id, card_type=card_type, front=front, back=back,
                context_ref=context_ref, fsrs_state=state, due=first_due)
    s.add(card)
    return card


def delete(s: OrmSession, card_id: int) -> bool:
    """🗑 in review. The row goes; the review history already in the
    evidence log stays — that is the invariant, not the card."""
    card = get(s, card_id)
    if card is None:
        return False
    s.delete(card)
    return True


# ----------------------------------------------------------- the queue
# Queue holds *intent*: the learner claimed a word, and turning that into
# a card is a separate, visible, cancellable step. It belongs with the
# deck because nothing else consumes it.

def pending(s: OrmSession, user: int, language: str) -> list[Queue]:
    """Claimed words with no card yet — '{n} new cards ready to make'."""
    return list(s.execute(select(Queue).where(
        Queue.user == user, Queue.language == language,
        Queue.consumed == False)).scalars())  # noqa: E712


def queued_item_ids(s: OrmSession, user: int, language: str) -> set[int]:
    """Which words are claimed but not yet carded — the Atlas's marker,
    beside `carded_item_ids`."""
    return {q.lexeme for q in pending(s, user, language)}


def all_queued(s: OrmSession, user: int, language: str) -> list[Queue]:
    """Every queue row, consumed or not — the dev room's blunt view."""
    return list(s.execute(select(Queue).where(
        Queue.user == user, Queue.language == language)).scalars())


def all_for(s: OrmSession, user: int, language: str) -> list[Card]:
    """Every card, suspended or not — the dev room's blunt instrument."""
    return list(s.execute(select(Card).where(
        Card.user == user, Card.language == language)).scalars())


def make_all_due(s: OrmSession, user: int, language: str) -> int:
    """Drag the whole deck to now (dev: reach a review session instantly)."""
    cards = all_for(s, user, language)
    now = _now()
    for c in cards:
        c.due = now
    return len(cards)
