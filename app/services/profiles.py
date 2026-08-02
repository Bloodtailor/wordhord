"""Who the learner is — **every room's way in to `User` and `Profile`**.

One `User` (this is a single-user app) and one `Profile` per language they
have started. A profile carries the run: onboarded, placed, wing stage,
register, furigana default, and the trigger snapshot.

`active(s, user, language)` is the important one, and it was hand-written
in four places. The `archived == False` filter is the whole point: an
archived run's rows stay in the database forever (restore has to be
lossless), so a profile query without it can hand back a run the learner
put away months ago.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import Language, Profile, User


def user(s: OrmSession, user_id: int = 1) -> User | None:
    return s.get(User, user_id)


def native_language(s: OrmSession, user_id: int = 1) -> str:
    """The learner's own language code — `languages.native_name` turns it
    into something a prompt can read."""
    u = user(s, user_id)
    return u.native_language if u else "en"


def active(s: OrmSession, user_id: int, language: str) -> Profile | None:
    """The live profile for one language. Never an archived run."""
    return s.execute(select(Profile).where(
        Profile.user == user_id, Profile.language == language,
        Profile.archived == False)).scalars().first()  # noqa: E712


def started(s: OrmSession, user_id: int = 1) -> list[Profile]:
    """Every language actually under way — live and past onboarding. This
    is the set Home decides between and the language switcher lists."""
    return list(s.execute(select(Profile).where(
        Profile.user == user_id, Profile.archived == False,  # noqa: E712
        Profile.onboarded == True)).scalars())  # noqa: E712


def all_runs(s: OrmSession, user_id: int = 1) -> list[Profile]:
    """Every profile including archived runs — Settings lists these so a
    put-away run can be brought back."""
    return list(s.execute(select(Profile).where(
        Profile.user == user_id)).scalars())


def by_id(s: OrmSession, profile_id: int | None) -> Profile | None:
    return s.get(Profile, profile_id or 0)


def create(s: OrmSession, user_id: int, language: str, **fields) -> Profile:
    """A new run. Flushed, so the caller has its id."""
    prof = Profile(user=user_id, language=language, **fields)
    s.add(prof)
    s.flush()
    return prof


# ------------------------------------------------------- language rows
# `Language` is the per-language settings row (teacher name, teacher
# voice). `services/languages.py` owns what a language *is*; these are the
# stored rows Settings and onboarding edit.

def language_rows(s: OrmSession) -> list[Language]:
    return list(s.execute(select(Language)).scalars())


def language_row(s: OrmSession, code: str) -> Language | None:
    return s.get(Language, code)
