"""The Reader's pre-generation buffer — declared by the module it feeds.

The scheduler used to carry a `("reader", 2, ("reader",))` row and call the
generator by name, which is why the generator had to stay core. Now the
module declares its own buffer and the scheduler discovers it exactly the
way everything else about a module is discovered — delete the folder and
the buffer goes with it, so nothing pre-generates (and pays) for a room
that cannot show the result (invariant 7).

Shape: `BUFFERS = [(kind, target, fill)]`, where `fill(lang, need) -> int`
adds up to `need` items and reports how many landed. The scheduler still
owns the count check and the spend guard — a module says what to make,
never whether money may be spent.
"""
from __future__ import annotations

from . import chapters


def _fill(lang: str, need: int) -> int:
    added = 0
    for _ in range(need):
        if chapters.reader_chapter(lang, topic="") is not None:
            added += 1
    return added


BUFFERS = [("reader", 2, _fill)]   # 2 original stories shelved
