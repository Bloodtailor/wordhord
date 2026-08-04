"""The speaking record — every room's way in to `PronArchive`.

The Shadowing Dojo writes it and the learning-profile pass reads it, which
is what makes it **spine** rather than the Dojo's own activity table: the
one place in the app that holds evidence of the learner speaking. When the
Dojo became a drop-in folder in Step 9, a module-owned table would have put
it out of `app/services/memories.py`'s reach entirely — and the speaking
grade would have gone quietly null for a reason nobody could see.

So the table stays in core and both sides come through here. With the Dojo
uninstalled nothing writes it, `recent_hit_rates` returns empty, and the
profile pass says what is true: there is no speaking evidence.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import PronArchive

DOJO = "dojo"


def record(s: OrmSession, user: int, language: str, *, text: str,
           audio_path: str, kind: str = DOJO, meta: dict | None = None):
    """One take, kept. The audio file itself lives under `data/recordings/`
    and this is the row that says what it was an attempt at."""
    s.add(PronArchive(user=user, language=language, text=text,
                      audio_path=audio_path, kind=kind, meta=meta or {}))


def recent_hit_rates(s: OrmSession, user: int, language: str,
                     kind: str = DOJO, limit: int = 50) -> list[float]:
    """How well the learner's recent attempts matched, newest first.

    **The only speaking evidence in the app.** The grades pass may not grade
    speaking from anything else, so an empty list means the speaking grade
    is null — never zero, and never inferred from reading.
    """
    metas = s.execute(select(PronArchive.meta).where(
        PronArchive.user == user, PronArchive.language == language,
        PronArchive.kind == kind)
        .order_by(PronArchive.id.desc()).limit(limit)).scalars().all()
    return [m["hit_rate"] for m in metas
            if isinstance(m, dict) and m.get("hit_rate") is not None]
