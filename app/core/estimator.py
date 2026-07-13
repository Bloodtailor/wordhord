"""Beta beliefs, status ladder, mastery gates (D1/D2), CEFR aggregates.

knowledge_state carries one row per (item, channel) plus one synthetic
channel="overall" row per item whose status field holds the item-level
status — that makes unlock counting (D1: familiar+) a single indexed query.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config
from app.core.models import BlackBook, Evidence, KnowledgeState, Profile, Queue

OVERALL = "overall"
POSITIVE_SIGNALS = {s for s, (a, b) in config.SIGNAL_WEIGHTS.items() if a > 0}
# The mastery days-gate demands PROOF, not sightings: passive exposure
# (posted for up to 80 words per reader page-turn) must not count a day.
DAYS_GATE_SIGNALS = POSITIVE_SIGNALS - {"exposure"}
PRODUCE_POSITIVE = {"produce_success", "cloze_correct", "dictation_exact",
                    "translation_pass", "shadow_pass", "reorder_correct"}

CEFR_ANCHORS = [("A0", 0), ("A1", 500), ("A2", 1000), ("B1", 2500),
                ("B2", 4000), ("C1", 8000)]
CEFR_ORDER = ["A0", "A1", "A2", "B1", "B2", "C1", "C2"]


def p_known(alpha: float, beta: float) -> float:
    return alpha / (alpha + beta)


def observations(alpha: float, beta: float) -> float:
    pa, pb = config.BELIEF_PRIOR
    return (alpha - pa) + (beta - pb)


def get_or_create_ks(s: OrmSession, user: int, language: str, item_type: str,
                     item_id: int, channel: str) -> KnowledgeState:
    # language MUST be part of the key: symbol ids deliberately repeat across
    # languages (base 1000), and without this filter Korean garden practice
    # updated the Japanese kana rows (found live, session 4).
    ks = s.execute(select(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.language == language,
        KnowledgeState.item_type == item_type,
        KnowledgeState.item_id == item_id, KnowledgeState.channel == channel,
    )).scalar_one_or_none()
    if ks is None:
        pa, pb = config.BELIEF_PRIOR
        ks = KnowledgeState(user=user, language=language, item_type=item_type,
                            item_id=item_id, channel=channel, alpha=pa, beta=pb)
        s.add(ks)
        s.flush()
    return ks


def apply_signal(ks: KnowledgeState, signal: str, strength: float,
                 ts: dt.datetime | None = None):
    da, db = config.SIGNAL_WEIGHTS.get(signal, (0.0, 0.0))
    ks.alpha += da * strength
    ks.beta += db * strength
    ks.exposures += 1
    ks.last_seen = ts or dt.datetime.now(dt.timezone.utc)


def _fasttrack_active(s: OrmSession, user: int, language: str) -> bool:
    """D2 fast-track relaxes mastery's days-gate DURING CALIBRATION ONLY.
    It expires at CALIBRATION_EVIDENCE_CAP observed events — nothing used
    to unset Profile.calibrating, which left the gate relaxed forever
    (found live: Black Book words reaching 'mastered' same-day)."""
    prof = s.execute(select(Profile).where(
        Profile.user == user, Profile.language == language,
        Profile.archived == False)).scalar_one_or_none()  # noqa: E712
    if not (prof and prof.calibrating and prof.cefr_seed in
            ("B1", "B2", "C1", "C2")):
        return False
    n = s.execute(select(func.count()).select_from(Evidence).where(
        Evidence.user == user, Evidence.language == language)).scalar() or 0
    if n >= config.CALIBRATION_EVIDENCE_CAP:
        prof.calibrating = False   # self-healing: this count never runs again
        return False
    return True


def derive_item_status(s: OrmSession, user: int, language: str,
                       item_type: str, item_id: int) -> str:
    """The status ladder for one item, from its channel rows + evidence gates."""
    rows = s.execute(select(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.language == language,
        KnowledgeState.item_type == item_type,
        KnowledgeState.item_id == item_id,
        KnowledgeState.channel != OVERALL)).scalars().all()
    if not rows:
        return "unseen"
    best_p, total_obs = 0.0, 0.0
    channels_seen = set()
    for r in rows:
        obs = observations(r.alpha, r.beta)
        if obs > 0:
            channels_seen.add(r.channel)
            total_obs += obs
            best_p = max(best_p, p_known(r.alpha, r.beta))
    if total_obs <= 0:
        return "unseen"

    queued = item_type == "lexeme" and s.execute(select(Queue.id).where(
        Queue.user == user, Queue.lexeme == item_id,
        Queue.consumed == False)).first() is not None  # noqa: E712

    familiar = best_p >= config.FAMILIAR_P and total_obs >= config.FAMILIAR_MIN_OBS
    if not familiar:
        return "queued" if queued else ("learning" if total_obs >= 2 else "encountered")

    # An unstruck Black Book entry caps at familiar: a word that keeps
    # slipping and a mastered word can't be the same word. Striking it out
    # (conquered) lifts the cap.
    if item_type == "lexeme" and s.execute(select(BlackBook.id).where(
            BlackBook.user == user, BlackBook.language == language,
            BlackBook.lexeme == item_id,
            BlackBook.struck_ts.is_(None))).first() is not None:
        return "familiar"

    # Mastery gates: distinct days + production leg (D2 fast-track may relax days).
    need_days = config.MASTERY_DISTINCT_DAYS
    if (_fasttrack_active(s, user, language)
            and len(channels_seen) >= config.CALIBRATION_FASTTRACK_MIN_CHANNELS
            and total_obs >= config.CALIBRATION_FASTTRACK_MIN_OBS):
        need_days = 1
    days = s.execute(select(func.count(distinct(func.date(Evidence.ts)))).where(
        Evidence.user == user, Evidence.language == language,
        Evidence.item_type == item_type,
        Evidence.item_id == item_id,
        Evidence.signal.in_(DAYS_GATE_SIGNALS))).scalar() or 0
    if days < need_days:
        return "familiar"
    if config.MASTERY_NEEDS_PRODUCE:
        produced = s.execute(select(Evidence.id).where(
            Evidence.user == user, Evidence.language == language,
            Evidence.item_type == item_type,
            Evidence.item_id == item_id,
            Evidence.signal.in_(PRODUCE_POSITIVE))).first() is not None
        if not produced:
            return "familiar"
    return "mastered"


def familiar_plus_count(s: OrmSession, user: int, language: str,
                        item_type: str = "lexeme") -> int:
    return s.execute(select(func.count()).select_from(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.language == language,
        KnowledgeState.item_type == item_type,
        KnowledgeState.channel == OVERALL,
        KnowledgeState.status.in_(("familiar", "mastered")))).scalar() or 0


def mastered_count(s: OrmSession, user: int, language: str,
                   item_type: str = "lexeme") -> int:
    return s.execute(select(func.count()).select_from(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.language == language,
        KnowledgeState.item_type == item_type,
        KnowledgeState.channel == OVERALL,
        KnowledgeState.status == "mastered")).scalar() or 0


CHANNEL_SKILLS = {
    "read_kana": "reading", "read_kanji_ctx": "reading",
    "read_kanji_alone": "reading", "read": "reading", "read_hangul": "reading",
    "hear": "listening", "produce": "writing",
}


def cefr_estimate(s: OrmSession, user: int, language: str) -> dict:
    """Per-skill CEFR from channel-weighted familiar+ counts. Honest about
    being an estimate: returns confidence + calibrating flag."""
    counts: dict[str, int] = {"reading": 0, "listening": 0, "writing": 0, "speaking": 0}
    rows = s.execute(select(KnowledgeState.channel, func.count()).where(
        KnowledgeState.user == user, KnowledgeState.language == language,
        KnowledgeState.item_type == "lexeme",
        KnowledgeState.channel != OVERALL,
        (KnowledgeState.alpha / (KnowledgeState.alpha + KnowledgeState.beta))
        >= config.FAMILIAR_P,
    ).group_by(KnowledgeState.channel)).all()
    for channel, n in rows:
        skill = CHANNEL_SKILLS.get(channel)
        if skill:
            counts[skill] += n
    counts["speaking"] = counts["writing"] // 2  # no voice evidence yet: shadow of produce

    def level(n: int) -> str:
        lvl = "A0"
        for name, anchor in CEFR_ANCHORS:
            if n >= anchor:
                lvl = name
        return lvl

    total_obs = s.execute(select(func.count()).select_from(Evidence).where(
        Evidence.user == user, Evidence.language == language)).scalar() or 0
    return {
        "skills": {k: level(v) for k, v in counts.items()},
        "counts": counts,
        "calibrating": total_obs < 200,
        "confidence": min(1.0, total_obs / 1000),
    }
