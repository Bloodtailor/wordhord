"""Two-pass conversation engine (doc 03 v0.3):
pass 1 converse (streamed, persona context) →
pass 2 annotate-bundle (envelope + 💡 chips; ✎ rides the student-reply pass).

Also owns: the register ladder (climb slow, descend NOW), the director
payload (probes + due items, subordinate to the conversation), and evidence
crediting (exposure at annotate-complete; produce via retroactive annotation).
"""
from __future__ import annotations

import re
from typing import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core import config, estimator, evidence
from app.core.db import session_scope
from app.core.models import ChatMessage, Language, Profile
from app.engine import annotate as eng_annotate
from app.engine import envelope as eng_envelope
from app.engine import identity, prompts, rulebook
from app.services import content_pool, frontier, memories, providers, unlocks


# ------------------------------------------------------------ register ladder

def update_register(s: OrmSession, prof: Profile, *, reveal_rate: float | None,
                    coherent: bool | None, said_confused: bool):
    """Descend immediately; climb after N consecutive good turns."""
    good_turns = (prof.trigger_snapshot or {}).get("reg_good_turns", 0)
    if said_confused or (coherent is False) or \
            (reveal_rate is not None and reveal_rate > config.REVEAL_RATE_CONFUSED):
        prof.register = max(0, prof.register - 1)
        good_turns = 0
    else:
        ok = (coherent is True) and \
             (reveal_rate is None or reveal_rate < config.REVEAL_RATE_CLIMB)
        good_turns = good_turns + 1 if ok else 0
        if good_turns >= config.REGISTER_CLIMB_TURNS and prof.register < 4:
            prof.register += 1
            good_turns = 0
    snap = dict(prof.trigger_snapshot or {})
    snap["reg_good_turns"] = good_turns
    prof.trigger_snapshot = snap


# ---------------------------------------------------------------- director

def director_payload(s: OrmSession, user: int, language: str) -> str:
    due = frontier.frontier(s, 3, "due", language, user)
    probes = []
    for lx in frontier.frontier(s, 12, "reinforce70/new30", language, user):
        ks = s.execute(select(estimator.KnowledgeState).where(
            estimator.KnowledgeState.user == user,
            estimator.KnowledgeState.item_type == "lexeme",
            estimator.KnowledgeState.item_id == lx.id,
            estimator.KnowledgeState.channel == estimator.OVERALL,
        )).scalars().first()
        if ks and 0.35 <= estimator.p_known(ks.alpha, ks.beta) <= 0.65:
            probes.append(lx)
        if len(probes) >= 3:
            break
    if not due and not probes:
        return ""
    words = "・".join(dict.fromkeys(
        [x.lemma for x in due] + [x.lemma for x in probes]))
    return ("DIRECTOR (subordinate to the conversation — weave these words in "
            "ONLY where topically natural; if they don't fit, skip them "
            f"without a trace): {words}")


# ------------------------------------------------------------------ pass 1

def _lang_settings(s: OrmSession, language: str) -> dict:
    row = s.get(Language, language)
    return row.settings if row else {}


def build_converse_messages(s: OrmSession, user: int, language: str,
                            chat: str = "main") -> list[dict]:
    prof = s.execute(select(Profile).where(
        Profile.user == user, Profile.language == language,
        Profile.archived == False)).scalars().first()  # noqa: E712
    register = prof.register if prof else 0
    settings = _lang_settings(s, language)
    bridge_exc = ""
    bridge_note = ""
    if register == 0:
        bridge_exc = (" — with ONE narrow exception at R0: if the student has "
                      "failed to understand the SAME point after two rephrases, "
                      "you may include a single English word inside an "
                      "otherwise-Japanese sentence; never more")
        bridge_note = ("If two rephrases of the same point have failed, one "
                       "English word may be sandwiched in. Otherwise never.")
    formality = ""
    if register >= 3:
        formality = ("; you may drift casual ONLY if the student has already "
                     "written to you casually")
    summary_row = (prof.trigger_snapshot or {}).get("last_summary", "") if prof else ""
    dossier_block = memories.dossier(s, user, language)
    profile_text = memories.get_profile(s, user, language)["text"]
    if profile_text:
        dossier_block += ("\n\nLEARNING PROFILE (calibrate difficulty, "
                          "targets, and corrections to this):\n"
                          + profile_text[:1500])
    system = prompts.load(language, "converse",
                          TEACHER_NAME=settings.get("teacher_name", "先生"),
                          REGISTER=register,
                          BRIDGE_EXCEPTION=bridge_exc, BRIDGE_NOTE=bridge_note,
                          FORMALITY_NOTE=formality,
                          DIRECTOR=director_payload(s, user, language),
                          DOSSIER=dossier_block,
                          SESSION_SUMMARY=(f"LAST SESSION: {summary_row}"
                                           if summary_row else ""))
    history = s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.chat == chat).order_by(ChatMessage.id.desc())
        .limit(24)).scalars().all()[::-1]
    msgs = [{"role": "system", "content": system}]
    for m in history:
        msgs.append({"role": "assistant" if m.role == "teacher" else "user",
                     "content": m.text})
    if not history:
        msgs.append({"role": "user", "content":
                     "(the student just opened the app — greet them and start)"})
    return msgs


def converse_stream(user: int, language: str, chat: str = "main",
                    model: str | None = None) -> Iterator[dict]:
    """Yields deltas from pass 1. Caller persists the final text."""
    with session_scope() as s:
        msgs = build_converse_messages(s, user, language, chat)
        overrides = _lang_settings(s, language).get("model_overrides", {})
    yield from providers.deepseek_stream(
        msgs, temperature=1.1, max_tokens=1000,
        model=model or overrides.get("converse"))


# ------------------------------------------------------------------ pass 2

def _known_sample(s: OrmSession, user: int, language: str, n: int = 30) -> str:
    words = frontier.frontier(s, n, "known-only", language, user)
    return "・".join(w.lemma for w in words) or "（まだ少ない — ultra-common words only）"


_QUESTION_RE = re.compile(r"[?？]|(?:か|かな|でしょう)[。｡]?\s*$")


def _suggest_chips(text: str, language: str, register: int, known: str) -> list:
    """Chips micro-call beside the local fast path (annotate_bundle carried
    chips when the LLM did full annotation). Skipped for non-questions;
    chip failures never block the annotation itself."""
    if not _QUESTION_RE.search(text.strip()):
        return []
    prompt = prompts.load(language, "chips_only", TEXT=text,
                          REGISTER=register, KNOWN_SAMPLE=known)
    try:
        raw = providers.deepseek_chat([{"role": "user", "content": prompt}],
                                      json_mode=True, temperature=0.5,
                                      max_tokens=600)["text"]
        chips = eng_envelope.parse_llm_json(raw).get("chips", [])
        return [c for c in chips if isinstance(c, dict) and c.get("text")]
    except Exception:
        return []


def annotate_teacher_turn(user: int, language: str, msg_id: int) -> dict:
    """Pass 2: envelope + chips; exposure evidence fires HERE (punch #4).
    Local-first: tokenize offline, match the DB, LLM only for strangers;
    the full annotate_bundle prompt is the fallback for languages without
    a local tokenizer (or a failed gap call). Sessions are NOT held across
    LLM calls (lock hygiene): phase A reads, model calls run bare, phase B
    writes."""
    with session_scope() as s:
        msg = s.get(ChatMessage, msg_id)
        if msg is None:
            return {"error": "not found"}
        if msg.envelope:
            return {"envelope": _decorate(s, user, msg.envelope, language),
                    "chips": msg.chips or []}
        text, chat = msg.text, msg.chat
        prof = s.execute(select(Profile).where(
            Profile.user == user, Profile.language == language,
            Profile.archived == False)).scalars().first()  # noqa: E712
        register = prof.register if prof else 0
        known = _known_sample(s, user, language)

    env = chips = None
    fast = eng_annotate.annotate_texts([text], language)
    if fast and fast[0] is not None:
        env = fast[0]
        chips = _suggest_chips(text, language, register, known)

    if env is None:
        prompt = prompts.load(language, "annotate_bundle", TEXT=text,
                              REGISTER=register, KNOWN_SAMPLE=known,
                              CHIP_EXTRA="")

        def call(feedback):
            m = [{"role": "user", "content": prompt}]
            if feedback:
                m.append({"role": "user", "content": feedback})
            return providers.deepseek_chat(m, json_mode=True, temperature=0.3,
                                           max_tokens=4000)["text"]

        env, _ = eng_envelope.generate_validated(call, language=language)
        chips = env.pop("chips", [])

    with session_scope() as s:
        msg = s.get(ChatMessage, msg_id)
        row = content_pool.store(s, env, "tutor_turn", language,
                                 provenance={"chat": chat, "msg": msg_id})
        env = _decorate(s, user, env, language)
        msg.envelope = env
        msg.chips = chips
        # exposure evidence at annotate-completion, not next-reply (punch #4)
        for tok in env.get("tokens", []):
            if tok.get("lexeme_id") and rulebook.is_content_word(tok):
                evidence.post(s, user=user, language=language, item_type="lexeme",
                              item_id=tok["lexeme_id"], channel="read_kanji_ctx",
                              signal="exposure", activity=f"chat:{chat}",
                              context_ref=f"content:{row.id}")
        unlocks.check_new_unlocks(s, user, language)
    return {"envelope": env, "chips": chips}


def annotate_student_reply(user: int, language: str, msg_id: int,
                           prev_teacher_text: str) -> dict:
    """Retro pass: produce credit + ✎ + coherence; updates the register.
    Same lock hygiene: no session held during the model call."""
    with session_scope() as s:
        msg = s.get(ChatMessage, msg_id)
        if msg is None:
            return {"error": "not found"}
        text, chat = msg.text, msg.chat
        recent = s.execute(select(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == language,
            ChatMessage.chat == chat, ChatMessage.id < msg_id)
            .order_by(ChatMessage.id.desc()).limit(6)).scalars().all()[::-1]
        recent_turns = "\n".join(
            f"{'T' if m.role == 'teacher' else 'S'}: {m.text[:200]}"
            for m in recent) or "(start of conversation)"

    prompt = prompts.load(language, "retro_annotate", TEXT=text,
                          RECENT_TURNS=recent_turns,
                          PREV_TEACHER=prev_teacher_text[:500])

    def call(feedback):
        m = [{"role": "user", "content": prompt}]
        if feedback:
            m.append({"role": "user", "content": feedback})
        return providers.deepseek_chat(m, json_mode=True, temperature=0.3,
                                       max_tokens=4000)["text"]

    try:
        env, _ = eng_envelope.generate_validated(call, language=language)
    except eng_envelope.EnvelopeError:
        with session_scope() as s:
            msg = s.get(ChatMessage, msg_id)
            # underdetermined fragments are flagged, not guessed
            msg.meta = {**(msg.meta or {}), "annotate": "skipped"}
        return {"coherent": None, "pencil": None}
    coherent = env.pop("coherent", None)
    pencil = env.pop("pencil", None)

    with session_scope() as s:
        msg = s.get(ChatMessage, msg_id)
        identity.resolve_envelope(s, env, language,
                                  context_ref=f"chatmsg:{msg_id}")
        msg.envelope = env
        if pencil and pencil.get("rewrite"):
            pencil["why_en"] = (pencil.get("why_en") or "")[:90]  # punch #6 cap
            msg.pencil = pencil
        # produce-channel credit for correctly-used Japanese (retroactive path)
        for tok in env.get("tokens", []):
            if tok.get("lexeme_id") and rulebook.is_content_word(tok) \
                    and tok.get("pos") != "foreign":
                sig = "produce_success" if tok.get("used_correctly", True) \
                    else "produce_fail"
                evidence.post(s, user=user, language=language, item_type="lexeme",
                              item_id=tok["lexeme_id"], channel="produce",
                              signal=sig, activity=f"chat:{chat}",
                              context_ref=f"chatmsg:{msg_id}")
        # comprehension credit: coherent reply upgrades the previous turn's
        # unclicked content words (behavioral evidence, doc 01)
        if coherent:
            prev = s.execute(select(ChatMessage).where(
                ChatMessage.user == user, ChatMessage.language == language,
                ChatMessage.chat == chat, ChatMessage.role == "teacher",
                ChatMessage.id < msg_id)
                .order_by(ChatMessage.id.desc())).scalars().first()
            if prev and prev.envelope:
                revealed = _revealed_ids(s, user, prev)
                for tok in prev.envelope.get("tokens", []):
                    lid = tok.get("lexeme_id")
                    if lid and rulebook.is_content_word(tok) and lid not in revealed:
                        evidence.post(s, user=user, language=language,
                                      item_type="lexeme", item_id=lid,
                                      channel="read_kanji_ctx",
                                      signal="unclicked_comprehended",
                                      activity=f"chat:{chat}",
                                      context_ref=f"chatmsg:{prev.id}")
        # register ladder
        prof = s.execute(select(Profile).where(
            Profile.user == user, Profile.language == language,
            Profile.archived == False)).scalars().first()  # noqa: E712
        if prof:
            low = text.lower()
            confused = "わからない" in text or "wakaranai" in low or \
                       "don't understand" in low or "no idea" in low
            update_register(s, prof, reveal_rate=None, coherent=coherent,
                            said_confused=confused)
        unlocks.check_new_unlocks(s, user, language)
        result_pencil = msg.pencil
    return {"coherent": coherent, "pencil": result_pencil}


def _revealed_ids(s: OrmSession, user: int, teacher_msg: ChatMessage) -> set[int]:
    from app.core.models import Evidence
    rows = s.execute(select(Evidence.item_id).where(
        Evidence.user == user, Evidence.signal == "reveal_click",
        Evidence.context_ref.like("%content:%"))).scalars().all()
    # cheap over-approximation: any recently revealed word counts as revealed
    return set(rows)


def _decorate(s, user, env, language):
    from app.services import words
    return words.decorate_envelope(s, user, env, language)


# --------------------------------------------------------- batch annotation

def annotate_batch(texts: list[str], language: str,
                   store_kind: str | None = None) -> list[dict | None]:
    """No-raw-text law for generated batches (game rounds, placement items):
    one LLM call annotates several short texts; each envelope validates
    independently; failures return None (flagged, not guessed). If
    store_kind is given, valid envelopes enter the content pool."""
    if not texts:
        return []
    # Local-first: one small gap call across ALL texts instead of a full
    # LLM annotation of everything (None = no local tokenizer, fall through).
    fast = eng_annotate.annotate_texts(texts, language)
    if fast is not None:
        if store_kind:
            with session_scope() as s:
                for env in fast:
                    if env is not None:
                        content_pool.store(s, env, store_kind, language)
        return fast
    numbered = "\n".join(f"{i}: {t}" for i, t in enumerate(texts))
    prompt = (prompts.load(language, "retro_annotate", TEXT="(see numbered list)",
                           PREV_TEACHER="")
              .replace("STUDENT'S MESSAGE: (see numbered list)",
                       "TEXTS (annotate EACH as its own envelope):\n" + numbered)
              + '\nReply JSON: {"envelopes": [<one envelope per text, in order>]}'
              + " — omit coherent/pencil fields.")
    try:
        raw = providers.deepseek_chat([{"role": "user", "content": prompt}],
                                      json_mode=True, temperature=0.2,
                                      max_tokens=8000)["text"]
        envs = eng_envelope.parse_llm_json(raw).get("envelopes", [])
    except Exception:
        envs = []
    out: list[dict | None] = []
    for i, text in enumerate(texts):
        env = envs[i] if i < len(envs) else None
        if isinstance(env, dict):
            env.setdefault("text", text)
            problems = eng_envelope.validate(env, language)
            if not problems:
                env = eng_envelope.canonicalize(env, language)
                if store_kind:
                    with session_scope() as s:
                        content_pool.store(s, env, store_kind, language)
                out.append(env)
                continue
        out.append(None)
    return out


# ------------------------------------------------------------ session close

def close_session(user: int, language: str, chat: str = "main",
                  turns_window: int = 30):
    """Session close: keep the last-summary snapshot and flush the facts
    document if turns accumulated. (The old per-close memory extraction
    wrote rows on EVERY page unload — that's why the About-you table kept
    growing; the facts pass is periodic and single-flight instead.)"""
    with session_scope() as s:
        history = s.execute(select(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == language,
            ChatMessage.chat == chat).order_by(ChatMessage.id.desc())
            .limit(turns_window)).scalars().all()[::-1]
        if not history:
            return
        transcript = "\n".join(
            f"{'T' if m.role == 'teacher' else 'S'}: {m.text}" for m in history)
        prof = s.execute(select(Profile).where(
            Profile.user == user, Profile.language == language,
            Profile.archived == False)).scalars().first()  # noqa: E712
        if prof:
            snap = dict(prof.trigger_snapshot or {})
            snap["last_summary"] = transcript[-1200:]
            prof.trigger_snapshot = snap
    memories.maybe_update_facts(user, language, every=4)
    memories.maybe_update_profile(user, language, every=4)
