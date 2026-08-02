"""The student-facts document — ONE editable text, LLM-maintained.

Replaces the old per-item memory table (which grew a row-pile because
extraction fired on every session close): every FACTS_UPDATE_EVERY chat
messages, a maintenance pass rewrites the whole document from the raw
student+teacher conversation — appending new facts, editing stale ones,
dropping what stopped mattering. The prompt fills the model context up to
config.FACTS_CONTEXT_FILL with conversation, newest turns first.

The document exists so content generators can tailor stories/dialogues to
the student as a PERSON, not just to their word list. It records life and
interests only — a parallel learning-profile document (language struggles,
skill insights) is planned and gets its own app_state key namespace.

Legacy Memory rows still seed the first document and journal extraction
still appends lines (the next LLM pass tidies them).
"""
from __future__ import annotations

import datetime as dt
import json
import threading

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config
from app.core.db import get_state, session_scope, set_state
from app.core.models import ChatMessage, Memory, User
from app.engine import prompts

_inflight: set[str] = set()
_inflight_lock = threading.Lock()


def _key(user: int, language: str) -> str:
    return f"student_facts:{user}:{language}"


def _legacy_lines(s: OrmSession, user: int, language: str) -> str:
    rows = s.execute(select(Memory).where(
        Memory.user == user, Memory.language == language,
        Memory.deleted == False)  # noqa: E712
        .order_by(Memory.id)).scalars().all()
    seen: set[str] = set()
    lines = []
    for m in rows:
        if m.text not in seen:
            seen.add(m.text)
            lines.append(f"- {m.text}")
    return "\n".join(lines[:60])


def get_facts(s: OrmSession, user: int, language: str) -> dict:
    """{'text','updated','cursor'} — seeded from legacy memories when the
    document doesn't exist yet (the first LLM pass then owns it)."""
    doc = get_state(s, _key(user, language)) or {}
    text = doc.get("text", "")
    if not text:
        text = _legacy_lines(s, user, language)
    return {"text": text, "updated": doc.get("updated", ""),
            "cursor": int(doc.get("cursor") or 0)}


def set_facts_text(s: OrmSession, user: int, language: str, text: str,
                   cursor: int | None = None):
    doc = get_state(s, _key(user, language)) or {}
    doc["text"] = (text or "").strip()[:4000]
    doc["updated"] = dt.datetime.now(dt.timezone.utc).isoformat()
    if cursor is not None:
        doc["cursor"] = cursor
    set_state(s, _key(user, language), doc)


def append_facts(s: OrmSession, user: int, language: str, lines: list[str]):
    """Direct append (journal path) — the next maintenance pass tidies."""
    lines = [ln.strip() for ln in lines if ln and ln.strip()]
    if not lines:
        return
    doc = get_facts(s, user, language)
    text = (doc["text"] + "\n" if doc["text"] else "") + \
        "\n".join(f"- {ln}" for ln in lines)
    set_facts_text(s, user, language, text)


def interest_topics(s: OrmSession, user: int, language: str,
                    limit: int = 5) -> list[str]:
    """What the student is INTERESTED in — never facts about them.

    The eavesdropper and the listening episodes are peopled by strangers,
    so they may borrow a topic but must never touch a personal fact; `kind`
    keeps that line. They used to read the `interest` table, which nothing
    ever wrote, so both silently fell back to a fixed topic list.
    """
    rows = s.execute(select(Memory).where(
        Memory.user == user, Memory.language == language,
        Memory.kind == "interest",
        Memory.private == False,  # noqa: E712
        Memory.deleted == False)  # noqa: E712
        .order_by(Memory.id.desc())).scalars().all()
    seen: set[str] = set()
    out = []
    for m in rows:
        t = (m.text or "").strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out[:limit]


def dossier(s: OrmSession, user: int, language: str) -> str:
    """Prompt-ready block: the student as the teacher knows them."""
    u = s.get(User, user)
    name = (f"- Student's name: {u.name}" if u and u.name
            else "- (name not given yet)")
    facts = get_facts(s, user, language)["text"]
    return name + ("\n" + facts if facts else "")


# ------------------------------------------------------ maintenance pass

def _est_tokens(text: str) -> int:
    """Cheap estimate: CJK-ish chars ≈ 1 token, everything else ≈ 4/token."""
    return int(sum(1.0 if ord(ch) > 0x2E80 else 0.26 for ch in text)) + 1


def _fill_lines(lines: list[str], budget: int) -> str:
    """Newest-first fill to the token budget, emitted chronologically —
    this is where 'how much of the conversation to include' is decided."""
    keep: list[str] = []
    used = 0
    for line in reversed(lines):
        cost = _est_tokens(line)
        if used + cost > budget:
            break
        keep.append(line)
        used += cost
    return "\n".join(reversed(keep))


def _conversation_fill(msgs: list[tuple[str, str]], budget: int) -> str:
    return _fill_lines(
        [f"{'T' if role == 'teacher' else 'S'}: {text}"
         for role, text in msgs], budget)


def update_facts(user: int, language: str, llm=None) -> str | None:
    """One full maintenance pass. Sessions never span the LLM call."""
    with session_scope() as s:
        doc = get_facts(s, user, language)
        msgs = s.execute(select(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == language,
            ChatMessage.role.in_(("student", "teacher")))
            .order_by(ChatMessage.id)).scalars().all()
        if not msgs:
            return None
        latest_id = msgs[-1].id
        pairs = [(m.role, m.text) for m in msgs]
    current = doc["text"] or "(empty — this is the first pass)"
    skeleton = prompts.load(language, "facts_update",
                            DOCUMENT=current, CONVERSATION="")
    budget = int(config.LLM_CONTEXT_TOKENS * config.FACTS_CONTEXT_FILL) \
        - _est_tokens(skeleton) - 2200   # reply + headroom
    convo = _conversation_fill(pairs, max(budget, 2000))
    prompt = prompts.load(language, "facts_update",
                          DOCUMENT=current, CONVERSATION=convo)

    def _default(messages):
        from app.platform import providers
        return providers.deepseek_chat(messages, json_mode=True,
                                       temperature=0.3,
                                       max_tokens=2000)["text"]
    try:
        from app.engine import envelope as eng_envelope
        raw = (llm or _default)([{"role": "user", "content": prompt}])
        text = str(eng_envelope.parse_llm_json(raw)
                   .get("document") or "").strip()
    except Exception:
        return None
    if not text:
        return None
    with session_scope() as s:
        set_facts_text(s, user, language, text, cursor=latest_id)
    return text


def maybe_update_facts(user: int, language: str, every: int | None = None,
                       llm=None) -> bool:
    """The periodic trigger: runs a pass once `every` new chat messages
    have landed since the last one. Single-flight per user+language."""
    every = every or config.FACTS_UPDATE_EVERY
    with session_scope() as s:
        doc = get_facts(s, user, language)
        new = s.execute(select(func.count()).select_from(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == language,
            ChatMessage.id > doc["cursor"],
            ChatMessage.role.in_(("student", "teacher")))).scalar() or 0
    if new < every:
        return False
    key = f"{user}:{language}"
    with _inflight_lock:
        if key in _inflight:
            return False
        _inflight.add(key)
    try:
        return update_facts(user, language, llm=llm) is not None
    finally:
        with _inflight_lock:
            _inflight.discard(key)


# --------------------------------------------------- learning profile
# The facts document's sibling: language ABILITY instead of life. Fed only
# by chat mode — conversation + ✎ corrections + translation requests +
# ask-teacher questions + in-chat lookups. The deep, living version of
# "review my level".

ASK_LOG_CAP = 100


def log_ask(s: OrmSession, user: int, language: str, fragment: str,
            question: str, answer: str):
    """Ask-teacher Q&A — kept so the learning profile can see what the
    student needed explained."""
    key = f"ask_log:{user}:{language}"
    log = get_state(s, key) or []
    log.append({"ts": dt.datetime.now(dt.timezone.utc).isoformat(),
                "fragment": (fragment or "")[:120],
                "q": (question or "")[:200], "a": (answer or "")[:400]})
    set_state(s, key, log[-ASK_LOG_CAP:])


def ask_log(s: OrmSession, user: int, language: str) -> list[dict]:
    return get_state(s, f"ask_log:{user}:{language}") or []


def _pkey(user: int, language: str) -> str:
    return f"learning_profile:{user}:{language}"


def get_profile(s: OrmSession, user: int, language: str) -> dict:
    doc = get_state(s, _pkey(user, language)) or {}
    return {"text": doc.get("text", ""), "updated": doc.get("updated", ""),
            "cursor": int(doc.get("cursor") or 0)}


def set_profile_text(s: OrmSession, user: int, language: str, text: str,
                     cursor: int | None = None):
    doc = get_state(s, _pkey(user, language)) or {}
    doc["text"] = (text or "").strip()[:5000]
    doc["updated"] = dt.datetime.now(dt.timezone.utc).isoformat()
    if cursor is not None:
        doc["cursor"] = cursor
    set_state(s, _pkey(user, language), doc)


GRADE_SKILLS = ("reading", "writing", "listening", "speaking")


def set_profile_grades(s: OrmSession, user: int, language: str, grades: dict):
    doc = get_state(s, _pkey(user, language)) or {}
    doc["grades"] = grades
    doc["graded_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    set_state(s, _pkey(user, language), doc)


def get_grades(s: OrmSession, user: int, language: str) -> dict:
    doc = get_state(s, _pkey(user, language)) or {}
    return {"grades": doc.get("grades") or {},
            "graded_at": doc.get("graded_at", "")}


def _valid_grades(raw) -> dict:
    """Keep only well-formed skill grades; a malformed grades field must
    never sink the document write."""
    from app.core import estimator
    out = {}
    if not isinstance(raw, dict):
        return out
    for skill in GRADE_SKILLS:
        g = raw.get(skill)
        if not isinstance(g, dict):
            continue
        level = g.get("level")
        if level is not None and level not in estimator.CEFR_ORDER:
            continue
        out[skill] = {"level": level,
                      "note": str(g.get("note") or "").strip()[:160]}
    return out


def _profile_evidence(s: OrmSession, user: int,
                      language: str) -> tuple[list[str], str, int]:
    """(chronological chat lines with ✎/translation markers, the side-signal
    block, latest message id)."""
    from app.core.models import Evidence, KnowledgeState, Lexeme
    from app.core import estimator
    from app.services import frontier
    msgs = s.execute(select(ChatMessage).where(
        ChatMessage.user == user, ChatMessage.language == language,
        ChatMessage.role.in_(("student", "teacher")))
        .order_by(ChatMessage.id)).scalars().all()
    lines: list[str] = []
    latest = 0
    for m in msgs:
        latest = m.id
        line = f"{'T' if m.role == 'teacher' else 'S'}: {m.text}"
        if m.role == "teacher" and (m.meta or {}).get("translation"):
            line += "\n   [the student asked for a full translation of this turn]"
        p = m.pencil or {}
        if m.role == "student" and p.get("rewrite"):
            line += f"\n   ✎ {p.get('kind', 'correction')}: {p['rewrite']}"
            if p.get("why_en"):
                line += f" ({p['why_en']})"
        lines.append(line)

    sig: list[str] = []
    for e in ask_log(s, user, language)[-30:]:
        sig.append(f"ASK-TEACHER: 「{e['fragment']}」 Q: {e['q']} → A: {e['a']}")
    looked_ids = list(dict.fromkeys(s.execute(select(Evidence.item_id).where(
        Evidence.user == user, Evidence.language == language,
        Evidence.item_type == "lexeme",
        Evidence.signal.in_(("reveal_click", "furigana_peek")),
        Evidence.activity.like("chat%"))
        .order_by(Evidence.id.desc()).limit(80)).scalars()))[:40]
    if looked_ids:
        lemmas = [lx.lemma for i in looked_ids
                  if (lx := s.get(Lexeme, i)) is not None]
        sig.append("WORDS LOOKED UP IN CHAT (recent first): " + "・".join(lemmas))
    counts = dict(s.execute(
        select(KnowledgeState.status, func.count()).where(
            KnowledgeState.user == user, KnowledgeState.language == language,
            KnowledgeState.item_type == "lexeme",
            KnowledgeState.channel == estimator.OVERALL)
        .group_by(KnowledgeState.status)).all())
    sig.append("KNOWLEDGE COUNTS: " + ", ".join(
        f"{k}={v}" for k, v in sorted(counts.items()))
        + f"; deliberate learn-list size={len(frontier.learn_list(s, user, language))}")
    # the ONLY speaking evidence in the app — the grades pass may not grade
    # speaking from anything else
    from app.core.models import PronArchive
    metas = s.execute(select(PronArchive.meta).where(
        PronArchive.user == user, PronArchive.language == language,
        PronArchive.kind == "dojo")
        .order_by(PronArchive.id.desc()).limit(50)).scalars().all()
    hits = [m.get("hit_rate") for m in metas
            if isinstance(m, dict) and m.get("hit_rate") is not None]
    sig.append(f"SHADOWING DOJO: {len(hits)} recent attempts, mean hit rate "
               f"{round(100 * sum(hits) / len(hits))}%" if hits else
               "SHADOWING DOJO: no attempts yet — there is NO speaking "
               "evidence; the speaking grade must be null")
    return lines, "\n".join(sig), latest


def update_profile(user: int, language: str, llm=None) -> str | None:
    """One full profile maintenance pass (chat-mode sources only)."""
    with session_scope() as s:
        doc = get_profile(s, user, language)
        lines, signals, latest = _profile_evidence(s, user, language)
    if not lines:
        return None
    current = doc["text"] or "(empty — this is the first pass)"
    skeleton = prompts.load(language, "profile_update", DOCUMENT=current,
                            SIGNALS=signals, CONVERSATION="")
    budget = int(config.LLM_CONTEXT_TOKENS * config.FACTS_CONTEXT_FILL) \
        - _est_tokens(skeleton) - 2500   # reply + headroom
    convo = _fill_lines(lines, max(budget, 2000))
    prompt = prompts.load(language, "profile_update", DOCUMENT=current,
                          SIGNALS=signals, CONVERSATION=convo)

    def _default(messages):
        from app.platform import providers
        return providers.deepseek_chat(messages, json_mode=True,
                                       temperature=0.3,
                                       max_tokens=2500)["text"]
    try:
        from app.engine import envelope as eng_envelope
        raw = (llm or _default)([{"role": "user", "content": prompt}])
        parsed = eng_envelope.parse_llm_json(raw)
        text = str(parsed.get("document") or "").strip()
    except Exception:
        return None
    if not text:
        return None
    grades = _valid_grades(parsed.get("grades"))
    with session_scope() as s:
        set_profile_text(s, user, language, text, cursor=latest)
        if grades:
            set_profile_grades(s, user, language, grades)
    return text


def maybe_update_profile(user: int, language: str, every: int | None = None,
                         llm=None) -> bool:
    """Periodic trigger — same cadence machinery as the facts document,
    independent cursor, single-flight."""
    every = every or config.FACTS_UPDATE_EVERY
    with session_scope() as s:
        doc = get_profile(s, user, language)
        new = s.execute(select(func.count()).select_from(ChatMessage).where(
            ChatMessage.user == user, ChatMessage.language == language,
            ChatMessage.id > doc["cursor"],
            ChatMessage.role.in_(("student", "teacher")))).scalar() or 0
    if new < every:
        return False
    key = f"profile:{user}:{language}"
    with _inflight_lock:
        if key in _inflight:
            return False
        _inflight.add(key)
    try:
        return update_profile(user, language, llm=llm) is not None
    finally:
        with _inflight_lock:
            _inflight.discard(key)


# ------------------------------------------------------------ legacy API
# (journal extraction still uses extract_items; old Memory rows remain
# readable and seed the first document)

def extract_items(language: str, existing_dossier: str,
                  transcript: str) -> list[dict]:
    """LLM extraction pass (no DB session — lock hygiene)."""
    from app.platform import providers
    raw = providers.deepseek_chat([
        {"role": "user", "content": prompts.load(
            language, "memory_extract", EXISTING=existing_dossier,
            TRANSCRIPT=transcript[:6000])},
    ], json_mode=True, temperature=0.2, max_tokens=800)["text"]
    try:
        return json.loads(raw).get("memories", [])
    except json.JSONDecodeError:
        return []


def edit(s: OrmSession, memory_id: int, text: str | None = None,
         delete: bool = False):
    m = s.get(Memory, memory_id)
    if not m:
        return
    if delete:
        m.deleted = True
    elif text is not None:
        m.text = text[:400]
        m.edited = True
