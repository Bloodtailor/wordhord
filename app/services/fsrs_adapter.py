"""FSRS wrapper — the pinned py-fsrs library owns due dates ENTIRELY.
No external event moves a due date (sponsor r3: separate systems)."""
from __future__ import annotations

import datetime as dt

from fsrs import Card as FCard
from fsrs import Rating, Scheduler

_scheduler = Scheduler()
RATINGS = {1: Rating.Again, 2: Rating.Hard, 3: Rating.Good, 4: Rating.Easy}


def new_state() -> tuple[dict, dt.datetime]:
    c = FCard()
    return c.to_dict(), c.due


def review(state: dict, rating: int) -> tuple[dict, dt.datetime]:
    card = FCard.from_dict(state) if state else FCard()
    card, _log = _scheduler.review_card(card, RATINGS.get(rating, Rating.Good))
    return card.to_dict(), card.due


def lapses(state: dict) -> int:
    return int(state.get("lapses", 0) or 0)
