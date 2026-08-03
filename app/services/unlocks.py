"""Unlock tree — each room's OWN precondition (D1: counts familiar+), plus
declared data gates. Suggestions are never gates: this controls visibility
and celebration only; navigation stays free once a room is open.

The rules come FROM the rooms. `app/web/registry.py` collects every room's
`MANIFEST["unlock"]`, and `app/main.py` — the composition root — hands the
collector to `set_rules_provider`. Services must not import the web layer,
so the wiring points downward and this module never needs to know where a
room lives. When rooms become `modules/<id>/`, only the provider changes.
"""
from __future__ import annotations

from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config, estimator
from app.core.db import get_state
from app.core.models import Queue
from app.platform import language_modules

from app.services import celebrations

DEV_UNLOCK_STATE_KEY = "dev_unlock_all"

_rules_provider: Callable[[], dict[str, dict]] = dict


def set_rules_provider(fn: Callable[[], dict[str, dict]]):
    """Wired once, by the composition root."""
    global _rules_provider
    _rules_provider = fn


def rules() -> dict[str, dict]:
    return _rules_provider()


def dev_unlock_all(s: OrmSession) -> bool:
    """The testing bypass that replaced lowering the real thresholds.
    Env sets the launch default; the /dev toggle persists an override."""
    stored = get_state(s, DEV_UNLOCK_STATE_KEY)
    if stored is None:
        return config.DEV_UNLOCK_ALL
    return bool(stored.get("on"))


CORE_GATES = ("familiar_plus", "queued", "gate", "language")


def _module_gates(s: OrmSession, user: int, language: str) -> dict[str, int]:
    """Preconditions core cannot measure, measured by the language that
    can. `kanji_bearing` is Japanese's — 75 familiar+ words is not enough
    for Kanji Genesis if none of them are written in kanji.

    A gate whose module is not installed reads zero, so the room stays
    shut. That is the honest answer: the requirement is unmet, not waived.
    """
    fn = language_modules.hook(language, "unlock_gates")
    return fn(s, user, language) if fn is not None else {}


def _for_language(known: dict[str, dict], language: str) -> dict[str, dict]:
    """Rooms this learner's language actually has.

    A room that lives inside a language module belongs to that language
    (Kanji Genesis is Japanese's). For anyone else it is **absent**, not
    locked — the same answer as an uninstalled module, because "switch to
    日本語 to use it" is not a tile worth showing a Korean learner.
    """
    return {f: req for f, req in known.items()
            if req.get("language") in (None, language)}


def unlocked(s: OrmSession, user: int, language: str) -> dict[str, bool]:
    known = _for_language(rules(), language)
    if dev_unlock_all(s):
        return {feature: True for feature in known}
    fam = estimator.familiar_plus_count(s, user, language)
    queued = s.execute(select(func.count()).select_from(Queue).where(
        Queue.user == user, Queue.language == language)).scalar() or 0
    gates: dict[str, int] | None = None      # measured lazily: it costs a query
    out = {}
    for feature, req in known.items():
        ok = True
        if "familiar_plus" in req:
            ok = ok and fam >= req["familiar_plus"]
        if "queued" in req:
            ok = ok and queued >= req["queued"]
        # Any other numeric key is a precondition only the language can
        # measure. The room names it, the language module answers it, and
        # core neither knows nor cares what `kanji_bearing` means.
        extra = {k: v for k, v in req.items() if k not in CORE_GATES}
        if extra:
            if gates is None:
                gates = _module_gates(s, user, language)
            ok = ok and all(gates.get(k, 0) >= v for k, v in extra.items())
        # A data gate the room DECLARES, rather than an `if feature ==` here:
        # pitch names `audit_v4`, which failed at 60% against a 95% bar, so
        # the room stays hidden until a passing audit — not a code change.
        if req.get("gate"):
            ok = ok and bool((get_state(s, req["gate"]) or {}).get("pass"))
        out[feature] = ok
    return out


def check_new_unlocks(s: OrmSession, user: int, language: str):
    """Called after evidence lands: enqueue celebrations for fresh unlocks."""
    state = unlocked(s, user, language)
    from app.core.db import set_state
    known = rules()
    seen = get_state(s, f"unlocks_seen:{user}:{language}") or {}
    for feature, ok in state.items():
        # a room with no precondition was never locked, so it never "opens"
        if ok and not seen.get(feature) and known.get(feature):
            celebrations.enqueue(s, user, language, "unlock",
                                 {"feature": feature}, dedupe_key=feature)
            seen[feature] = True
    set_state(s, f"unlocks_seen:{user}:{language}", seen)
