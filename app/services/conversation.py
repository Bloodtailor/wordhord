"""Running a conversation turn — the orchestration around the chat engine.

Chat is the sun of this app, and it used to live entirely in
`engine/twopass.py`: reading the transcript, gathering the living
documents, storing the envelope back onto the message, posting evidence,
checking unlocks and moving the register ladder. That is not generation —
it is the app deciding what a turn *means* — and doing it inside the engine
is what made the engine reach up into the services.

So the turn is here and the speaking is there:

    room  →  conversation  →  twopass (draft)  →  envelope
                          ←  write it down     ←

**Lock hygiene throughout** (rail invariant 6): read in one session, close
it, call the model bare, write in a new one. Every function here is shaped
by that and it is not a style preference — it is a measured SQLite WAL
deadlock.
"""
from __future__ import annotations

from typing import Iterator

from sqlalchemy.orm import Session as OrmSession

from app.core import estimator, evidence
from app.core.db import session_scope
from app.core.models import Profile
from app.engine.tokens import is_content_word
from app.engine import identity, twopass
from app.engine.context import TurnContext
from app.platform import language_registry
from app.services import (content_pool, frontier, languages, memories,
                          profiles, transcript, unlocks, words)

HISTORY_TURNS = 24
DIRECTOR_MAX = 3


# ----------------------------------------------------------- the context

def _director_words(s: OrmSession, user: int, language: str) -> tuple[str, ...]:
    """Words worth steering toward: what is due, plus a few the model is
    genuinely uncertain about (p between .35 and .65 — the band where an
    answer actually tells us something)."""
    due = frontier.frontier(s, 3, "due", language, user)
    probes = []
    for lx in frontier.frontier(s, 12, "reinforce70/new30", language, user):
        p = estimator.p_known_for(s, user, language, "lexeme", lx.id)
        if p is not None and 0.35 <= p <= 0.65:
            probes.append(lx)
        if len(probes) >= DIRECTOR_MAX:
            break
    return tuple(dict.fromkeys([x.lemma for x in due] +
                               [x.lemma for x in probes]))


def turn_context(s: OrmSession, user: int, language: str,
                 chat: str = "main", *, with_history: bool = True,
                 with_director: bool = True) -> TurnContext:
    """Everything the engine needs to speak, read in one session."""
    prof = profiles.active(s, user, language)
    snap = (prof.trigger_snapshot or {}) if prof else {}
    row = profiles.language_row(s, language)
    known = frontier.frontier(s, 30, "known-only", language, user)
    return TurnContext(
        register=prof.register if prof else 0,
        teacher_name=languages.teacher_name(s, language),
        dossier=memories.dossier(s, user, language) if with_history else "",
        profile_text=memories.get_profile(s, user, language)["text"],
        last_summary=snap.get("last_summary", ""),
        director_words=(_director_words(s, user, language)
                        if with_director else ()),
        known_sample="・".join(w.lemma for w in known)
                     or "（まだ少ない — ultra-common words only）",
        history=tuple((m.role, m.text) for m in
                      transcript.recent(s, user, language, chat, HISTORY_TURNS))
                if with_history else (),
        model=((row.settings or {}).get("model_overrides", {}) or {})
              .get("converse", "") if row else "",
    )


# ------------------------------------------------------------------ pass 1

def converse_stream(user: int, language: str,
                    chat: str = "main") -> Iterator[dict]:
    """Pass 1, streamed. The caller persists the finished text."""
    with session_scope() as s:
        ctx = turn_context(s, user, language, chat)
    yield from twopass.stream_turn(language, ctx)


# ------------------------------------------------------------------ pass 2

def annotate_teacher_turn(user: int, language: str, msg_id: int) -> dict:
    """Pass 2 on a teacher turn: envelope, chips, and the exposure evidence
    that fires HERE rather than on the next reply (punch #4)."""
    with session_scope() as s:
        msg = transcript.get(s, msg_id)
        if msg is None:
            return {"error": "not found"}
        if msg.envelope:            # already annotated — just re-decorate
            return {"envelope": words.decorate_envelope(
                s, user, msg.envelope, language), "chips": msg.chips or []}
        text, chat = msg.text, msg.chat
        ctx = turn_context(s, user, language, chat, with_history=False,
                           with_director=False)

    env, chips = twopass.draft_teacher_turn(language, text, ctx)

    with session_scope() as s:
        msg = transcript.get(s, msg_id)
        row = content_pool.store(s, env, "tutor_turn", language,
                                 provenance={"chat": chat, "msg": msg_id})
        env = words.decorate_envelope(s, user, env, language)
        msg.envelope = env
        msg.chips = chips
        for tok in env.get("tokens", []):
            if tok.get("lexeme_id") and is_content_word(tok):
                evidence.post(s, user=user, language=language,
                              item_type="lexeme", item_id=tok["lexeme_id"],
                              channel=language_registry.channel(language),
                              signal="exposure",
                              activity=f"chat:{chat}",
                              context_ref=f"content:{row.id}")
        unlocks.check_new_unlocks(s, user, language)
    return {"envelope": env, "chips": chips}


def annotate_student_reply(user: int, language: str, msg_id: int,
                           prev_teacher_text: str) -> dict:
    """The retro pass: produce credit, the ✎ rewrite, coherence, and the
    register ladder."""
    with session_scope() as s:
        msg = transcript.get(s, msg_id)
        if msg is None:
            return {"error": "not found"}
        text, chat = msg.text, msg.chat
        recent = transcript.before(s, user, language, chat, msg_id, 6)
        recent_turns = "\n".join(
            f"{'T' if m.role == 'teacher' else 'S'}: {m.text[:200]}"
            for m in recent) or "(start of conversation)"

    drafted = twopass.draft_student_reply(
        language, text, recent_turns=recent_turns,
        prev_teacher=prev_teacher_text)
    if drafted is None:
        with session_scope() as s:
            msg = transcript.get(s, msg_id)
            msg.meta = {**(msg.meta or {}), "annotate": "skipped"}
        return {"coherent": None, "pencil": None}
    env, coherent, pencil = drafted

    with session_scope() as s:
        msg = transcript.get(s, msg_id)
        identity.resolve_envelope(s, env, language,
                                  context_ref=f"chatmsg:{msg_id}")
        msg.envelope = env
        if pencil and pencil.get("rewrite"):
            pencil["why_en"] = (pencil.get("why_en") or "")[:90]  # punch #6 cap
            msg.pencil = pencil
        _credit_production(s, user, language, chat, msg_id, env)
        if coherent:
            _credit_comprehension(s, user, language, chat, msg_id)
        prof = profiles.active(s, user, language)
        if prof:
            update_register(s, prof, reveal_rate=None, coherent=coherent,
                            said_confused=_said_confused(text))
        unlocks.check_new_unlocks(s, user, language)
        result_pencil = msg.pencil
    return {"coherent": coherent, "pencil": result_pencil}


def _said_confused(text: str) -> bool:
    low = text.lower()
    return ("わからない" in text or "wakaranai" in low
            or "don't understand" in low or "no idea" in low)


def _credit_production(s: OrmSession, user: int, language: str, chat: str,
                       msg_id: int, env: dict):
    """Produce-channel credit for target language the student wrote."""
    for tok in env.get("tokens", []):
        if tok.get("lexeme_id") and is_content_word(tok) \
                and tok.get("pos") != "foreign":
            evidence.post(s, user=user, language=language, item_type="lexeme",
                          item_id=tok["lexeme_id"], channel="produce",
                          signal="produce_success" if tok.get(
                              "used_correctly", True) else "produce_fail",
                          activity=f"chat:{chat}",
                          context_ref=f"chatmsg:{msg_id}")


def _credit_comprehension(s: OrmSession, user: int, language: str, chat: str,
                          msg_id: int):
    """A coherent reply upgrades the previous turn's UNCLICKED content
    words — behavioral evidence (doc 01): answering sensibly is proof you
    read it, and not clicking is proof you did not need help."""
    prev = transcript.last_teacher_before(s, user, language, chat, msg_id)
    if not (prev and prev.envelope):
        return
    revealed = evidence.revealed_item_ids(s, user)
    for tok in prev.envelope.get("tokens", []):
        lid = tok.get("lexeme_id")
        if lid and is_content_word(tok) and lid not in revealed:
            evidence.post(s, user=user, language=language, item_type="lexeme",
                          item_id=lid,
                          channel=language_registry.channel(language),
                          signal="unclicked_comprehended",
                          activity=f"chat:{chat}",
                          context_ref=f"chatmsg:{prev.id}")


# ------------------------------------------------------- register ladder

def update_register(s: OrmSession, prof: Profile, *,
                    reveal_rate: float | None, coherent: bool | None,
                    said_confused: bool):
    """Apply the ladder to a profile. The rule itself is
    `twopass.register_step`, which is pure and testable without a row."""
    snap = dict(prof.trigger_snapshot or {})
    prof.register, snap["reg_good_turns"] = twopass.register_step(
        prof.register, snap.get("reg_good_turns", 0),
        reveal_rate=reveal_rate, coherent=coherent,
        said_confused=said_confused)
    prof.trigger_snapshot = snap


# ------------------------------------------------------------ session close

def close_session(user: int, language: str, chat: str = "main",
                  turns_window: int = 30):
    """Keep the last-session snapshot and nudge the living documents.

    The old per-close memory extraction wrote rows on EVERY page unload —
    that is why the About-you table kept growing. The facts pass is
    periodic and single-flight instead.
    """
    with session_scope() as s:
        history = transcript.recent(s, user, language, chat, turns_window)
        if not history:
            return
        script = "\n".join(
            f"{'T' if m.role == 'teacher' else 'S'}: {m.text}" for m in history)
        prof = profiles.active(s, user, language)
        if prof:
            snap = dict(prof.trigger_snapshot or {})
            snap["last_summary"] = script[-1200:]
            prof.trigger_snapshot = snap
    memories.maybe_update_facts(user, language, every=4)
    memories.maybe_update_profile(user, language, every=4)
