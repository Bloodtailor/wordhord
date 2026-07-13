"""Schema v3 — the Compendium (doc 02 v0.3 + build-bible additions).

Every record carries a language key; every query filters to exactly one
language. The evidence table is append-only and is the source of truth;
knowledge_state is a recomputable view of it.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    pass


# ------------------------------------------------------------ language & user

class Language(Base):
    __tablename__ = "language"
    code: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    # channel set, script config, direction, rulebook_version, teacher_voice,
    # model_overrides, modules, register_system — the per-language plug surface.
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    experimental: Mapped[bool] = mapped_column(Boolean, default=False)


class User(Base):
    __tablename__ = "user"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), default="")
    native_language: Mapped[str] = mapped_column(String(8), default="en")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class Profile(Base):
    __tablename__ = "profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    mode: Mapped[str] = mapped_column(String(16), default="assisted")  # |purist
    band_ceiling: Mapped[int] = mapped_column(Integer, default=1)
    target_known_rate: Mapped[float] = mapped_column(Float, default=0.95)
    register: Mapped[int] = mapped_column(Integer, default=0)          # R0–R4
    onboarded: Mapped[bool] = mapped_column(Boolean, default=False)
    placed: Mapped[bool] = mapped_column(Boolean, default=False)
    wing_stage: Mapped[str] = mapped_column(String(24), default="")    # ""|wing|graduated
    graduated_ts: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    cefr_seed: Mapped[str] = mapped_column(String(8), default="")      # from placement
    calibrating: Mapped[bool] = mapped_column(Boolean, default=True)
    furigana_default_on: Mapped[bool] = mapped_column(Boolean, default=True)  # D3
    trigger_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)  # graduation progress
    archived: Mapped[bool] = mapped_column(Boolean, default=False)     # X2: archive, never delete
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    __table_args__ = (Index("ix_profile_user_lang", "user", "language"),)


class Interest(Base):
    __tablename__ = "interest"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)  # null = global
    topic: Mapped[str] = mapped_column(String(120))
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    notes: Mapped[str] = mapped_column(Text, default="")
    specific_titles: Mapped[list] = mapped_column(JSON, default=list)


# ------------------------------------------------------------------- lexicon

class Lexeme(Base):
    """Identity = (language, lemma, pos_class, disambiguator);
    disambiguator = lemma_reading for ja/zh, homograph_index elsewhere."""
    __tablename__ = "lexeme"
    id: Mapped[int] = mapped_column(primary_key=True)
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    lemma: Mapped[str] = mapped_column(String(120))
    lemma_reading: Mapped[str] = mapped_column(String(120), default="")
    variant_readings: Mapped[list] = mapped_column(JSON, default=list)  # 行く: ゆく
    pos_class: Mapped[str] = mapped_column(String(24))
    homograph_index: Mapped[int] = mapped_column(Integer, default=0)
    is_function_word: Mapped[bool] = mapped_column(Boolean, default=False)
    non_study: Mapped[bool] = mapped_column(Boolean, default=False)     # proper nouns
    mwe: Mapped[bool] = mapped_column(Boolean, default=False)
    mwe_components: Mapped[list] = mapped_column(JSON, default=list)    # lexeme ids
    variant_group: Mapped[str] = mapped_column(String(64), default="")  # 見る/観る
    spellings: Mapped[list] = mapped_column(JSON, default=list)         # わかる/分かる
    band: Mapped[int] = mapped_column(Integer, default=3)
    band_source: Mapped[str] = mapped_column(String(16), default="llm")  # |emergent
    band_confidence: Mapped[float] = mapped_column(Float, default=0.5)
    occurrences: Mapped[int] = mapped_column(Integer, default=0)        # corpus counter
    verified_status: Mapped[str] = mapped_column(String(16), default="unverified")
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    __table_args__ = (
        UniqueConstraint("language", "lemma", "pos_class", "lemma_reading",
                         "homograph_index", name="uq_lexeme_identity"),
        Index("ix_lexeme_lang_lemma", "language", "lemma"),
    )


class Sense(Base):
    __tablename__ = "sense"
    id: Mapped[int] = mapped_column(primary_key=True)
    lexeme: Mapped[int] = mapped_column(ForeignKey("lexeme.id"))
    gloss_native: Mapped[str] = mapped_column(String(240))
    gloss_simple_target: Mapped[str | None] = mapped_column(String(240), nullable=True)
    register_notes: Mapped[str] = mapped_column(String(240), default="")
    collocation_patterns: Mapped[list] = mapped_column(JSON, default=list)  # memoized
    first_context_ref: Mapped[str] = mapped_column(String(64), default="")
    occurrences: Mapped[int] = mapped_column(Integer, default=0)
    verified_status: Mapped[str] = mapped_column(String(16), default="unverified")


class SurfaceMap(Base):
    """The memoization of identity — many-to-many by design (kana homophones)."""
    __tablename__ = "surface_map"
    id: Mapped[int] = mapped_column(primary_key=True)
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    surface: Mapped[str] = mapped_column(String(120))
    reading: Mapped[str] = mapped_column(String(120), default="")
    lexeme_id: Mapped[int] = mapped_column(ForeignKey("lexeme.id"))
    sense_id: Mapped[int | None] = mapped_column(ForeignKey("sense.id"), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    first_seen: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    occurrences: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        UniqueConstraint("language", "surface", "reading", "lexeme_id",
                         name="uq_surface_map"),
        Index("ix_surface_lookup", "language", "surface", "reading"),
    )


class GrammarPoint(Base):
    __tablename__ = "grammar_point"
    id: Mapped[int] = mapped_column(primary_key=True)
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    canonical_id: Mapped[str] = mapped_column(String(64))   # "te-sequential"
    display_name: Mapped[str] = mapped_column(String(120), default="")
    pattern: Mapped[str] = mapped_column(String(240), default="")
    band: Mapped[int] = mapped_column(Integer, default=3)
    notes: Mapped[str] = mapped_column(Text, default="")
    register_tags: Mapped[list] = mapped_column(JSON, default=list)  # eavesdropper decoder
    __table_args__ = (UniqueConstraint("language", "canonical_id", name="uq_grammar"),)


# --------------------------------------------------------------- JA module

class Kanji(Base):
    __tablename__ = "kanji"
    id: Mapped[int] = mapped_column(primary_key=True)
    char: Mapped[str] = mapped_column(String(4), unique=True)
    core_meanings: Mapped[list] = mapped_column(JSON, default=list)
    components: Mapped[list] = mapped_column(JSON, default=list)
    kun_readings: Mapped[list] = mapped_column(JSON, default=list)
    on_readings: Mapped[list] = mapped_column(JSON, default=list)
    story: Mapped[str] = mapped_column(Text, default="")        # the mnemonic
    stroke_note: Mapped[str] = mapped_column(Text, default="")
    # a component rename makes dependent stories stale (schema v5)
    story_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    # v7: 0 = legacy flat component list (every nesting level mixed in);
    # 1 = top-level-only split — legacy rows regenerate on next touch
    split_version: Mapped[int] = mapped_column(Integer, default=0)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class Component(Base):
    __tablename__ = "component"
    id: Mapped[int] = mapped_column(primary_key=True)
    glyph: Mapped[str] = mapped_column(String(4), unique=True)
    ratified_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    candidates: Mapped[list] = mapped_column(JSON, default=list)  # {name, author, note}
    phonetic_hint: Mapped[str] = mapped_column(String(80), default="")
    canon_notes: Mapped[str] = mapped_column(Text, default="")
    # v7: this component's own immediate split (list of glyphs) —
    # null = never computed, [] = atomic (splits no further)
    parts: Mapped[list | None] = mapped_column(JSON, nullable=True)


class LexemeKanji(Base):
    __tablename__ = "lexeme_kanji"
    id: Mapped[int] = mapped_column(primary_key=True)
    lexeme: Mapped[int] = mapped_column(ForeignKey("lexeme.id"))
    char: Mapped[str] = mapped_column(String(4))
    position: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (Index("ix_lexkanji_char", "char"),)


# ------------------------------------------------------- knowledge & evidence

class KnowledgeState(Base):
    __tablename__ = "knowledge_state"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    item_type: Mapped[str] = mapped_column(String(12))  # lexeme|kanji|grammar|symbol
    item_id: Mapped[int] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(24))
    alpha: Mapped[float] = mapped_column(Float, default=1.0)
    beta: Mapped[float] = mapped_column(Float, default=1.0)
    status: Mapped[str] = mapped_column(String(16), default="unseen")
    exposures: Mapped[int] = mapped_column(Integer, default=0)
    last_seen: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    __table_args__ = (
        # language IS part of the key — symbol ids repeat across languages
        # by design (schema v4; v3 omitted it and ko practice collided with ja)
        UniqueConstraint("user", "language", "item_type", "item_id", "channel",
                         name="uq_knowledge"),
        Index("ix_knowledge_user_lang", "user", "language", "item_type"),
    )


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    session: Mapped[int | None] = mapped_column(ForeignKey("session.id"), nullable=True)
    activity: Mapped[str] = mapped_column(String(32))
    item_type: Mapped[str] = mapped_column(String(12))
    item_id: Mapped[int] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(24))
    signal: Mapped[str] = mapped_column(String(32))
    strength: Mapped[float] = mapped_column(Float, default=1.0)
    context_ref: Mapped[str] = mapped_column(String(120), default="")  # content:id:tok
    __table_args__ = (
        Index("ix_evidence_item", "user", "item_type", "item_id"),
        Index("ix_evidence_session", "session"),
    )


# ----------------------------------------------------------- cards & queues

class Card(Base):
    __tablename__ = "card"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    item_type: Mapped[str] = mapped_column(String(12), default="lexeme")
    item_id: Mapped[int] = mapped_column(Integer)
    card_type: Mapped[str] = mapped_column(String(16))  # recognition|recall|cloze|audio|collocation
    front: Mapped[str] = mapped_column(Text, default="")
    back: Mapped[str] = mapped_column(Text, default="")
    context_ref: Mapped[str] = mapped_column(String(120), default="")
    fsrs_state: Mapped[dict] = mapped_column(JSON, default=dict)
    due: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    suspended: Mapped[bool] = mapped_column(Boolean, default=False)
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    __table_args__ = (Index("ix_card_due", "user", "language", "due"),)


class Queue(Base):
    __tablename__ = "queue"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    lexeme: Mapped[int] = mapped_column(ForeignKey("lexeme.id"))
    priority: Mapped[float] = mapped_column(Float, default=1.0)
    source: Mapped[str] = mapped_column(String(16), default="click")  # |longpress|activity
    intent: Mapped[str] = mapped_column(String(24), default="whole-word")  # |kanji|reading|collocation
    intent_context: Mapped[str] = mapped_column(String(120), default="")
    added: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)  # card generated


class BlackBook(Base):
    __tablename__ = "black_book"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    lexeme: Mapped[int] = mapped_column(ForeignKey("lexeme.id"))
    note: Mapped[str] = mapped_column(Text, default="")
    entered: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    exit_progress: Mapped[dict] = mapped_column(JSON, default=dict)
    struck_ts: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)  # conquered, kept forever


# ------------------------------------------------------------------ content

class Content(Base):
    __tablename__ = "content"
    id: Mapped[int] = mapped_column(primary_key=True)
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    kind: Mapped[str] = mapped_column(String(24))  # tutor_turn|reader|drill_item|eavesdrop|episode|...
    text: Mapped[str] = mapped_column(Text)
    envelope: Mapped[dict] = mapped_column(JSON, default=dict)
    difficulty_meta: Mapped[dict] = mapped_column(JSON, default=dict)
    topics: Mapped[list] = mapped_column(JSON, default=list)
    retelling_of: Mapped[str] = mapped_column(String(120), default="")  # canon work id
    story_id: Mapped[str] = mapped_column(String(40), default="")  # chapter-chaining key
    audio_path: Mapped[str | None] = mapped_column(String(240), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)   # scheduler buffer state
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    __table_args__ = (Index("ix_content_kind", "language", "kind", "consumed"),
                      Index("ix_content_story", "language", "story_id"))


class Session(Base):
    __tablename__ = "session"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    activity: Mapped[str] = mapped_column(String(32))
    started: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    ended: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    summary_for_persona: Mapped[str] = mapped_column(Text, default="")
    spend: Mapped[dict] = mapped_column(JSON, default=dict)


class ChatMessage(Base):
    """Chat transcript (main + basics). Envelope lands at annotate time."""
    __tablename__ = "chat_message"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    chat: Mapped[str] = mapped_column(String(16), default="main")  # main|basics
    role: Mapped[str] = mapped_column(String(8))  # teacher|student
    text: Mapped[str] = mapped_column(Text)
    envelope: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    pencil: Mapped[dict | None] = mapped_column(JSON, nullable=True)      # ✎ card
    chips: Mapped[list | None] = mapped_column(JSON, nullable=True)       # 💡
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    __table_args__ = (Index("ix_chatmsg", "user", "language", "chat", "id"),)


# ------------------------------------------------- memories / celebrations / ui

class Memory(Base):
    __tablename__ = "memory"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    kind: Mapped[str] = mapped_column(String(12))  # fact|interest|joke|summary
    text: Mapped[str] = mapped_column(Text)
    source_session: Mapped[int | None] = mapped_column(ForeignKey("session.id"), nullable=True)
    private: Mapped[bool] = mapped_column(Boolean, default=False)  # journal opt-out
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)


class Celebration(Base):
    __tablename__ = "celebration"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    kind: Mapped[str] = mapped_column(String(32))  # unlock|milestone|graduation|game_first
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    fired_ts: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)


class StringTable(Base):
    __tablename__ = "string_table"
    id: Mapped[int] = mapped_column(primary_key=True)
    native_language: Mapped[str] = mapped_column(String(8))
    key: Mapped[str] = mapped_column(String(80))
    text: Mapped[str] = mapped_column(Text)
    provenance: Mapped[str] = mapped_column(String(8), default="static")  # |llm
    __table_args__ = (UniqueConstraint("native_language", "key", name="uq_string"),)


# ------------------------------------------------------- activity-owned rows

class JournalEntry(Base):
    __tablename__ = "journal_entry"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    text: Mapped[str] = mapped_column(Text)
    envelope: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reply_content_id: Mapped[int | None] = mapped_column(ForeignKey("content.id"), nullable=True)
    private: Mapped[bool] = mapped_column(Boolean, default=False)
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class Island(Base):
    __tablename__ = "island"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    name: Mapped[str] = mapped_column(String(120))
    sentences: Mapped[list] = mapped_column(JSON, default=list)  # [{text, envelope_content_id}]
    fluency: Mapped[dict] = mapped_column(JSON, default=dict)    # per-sentence meter + live-use hits
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class GoldList(Base):
    __tablename__ = "goldlist"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class GoldListEntry(Base):
    __tablename__ = "goldlist_entry"
    id: Mapped[int] = mapped_column(primary_key=True)
    list_id: Mapped[int] = mapped_column(ForeignKey("goldlist.id"))
    generation: Mapped[int] = mapped_column(Integer, default=0)   # 0=headlist, 1+=distills
    text: Mapped[str] = mapped_column(String(240))
    gloss: Mapped[str] = mapped_column(String(240), default="")
    lexeme: Mapped[int | None] = mapped_column(ForeignKey("lexeme.id"), nullable=True)
    distilled_to: Mapped[int | None] = mapped_column(ForeignKey("goldlist_entry.id"), nullable=True)
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class SceneRecord(Base):
    __tablename__ = "scene_record"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    scenario: Mapped[str] = mapped_column(String(64))
    dials: Mapped[dict] = mapped_column(JSON, default=dict)
    stars: Mapped[int] = mapped_column(Integer, default=0)
    transcript: Mapped[list] = mapped_column(JSON, default=list)
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class PronArchive(Base):
    __tablename__ = "pron_archive"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    text: Mapped[str] = mapped_column(String(240))
    lexeme: Mapped[int | None] = mapped_column(ForeignKey("lexeme.id"), nullable=True)
    audio_path: Mapped[str] = mapped_column(String(240))
    kind: Mapped[str] = mapped_column(String(16), default="dojo")  # dojo|chat
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class PlacementRecord(Base):
    __tablename__ = "placement_record"
    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[int] = mapped_column(ForeignKey("user.id"))
    language: Mapped[str] = mapped_column(ForeignKey("language.code"))
    rung_results: Mapped[dict] = mapped_column(JSON, default=dict)
    verdict: Mapped[str] = mapped_column(String(16))  # wing|main
    cefr_seed: Mapped[str] = mapped_column(String(8), default="")
    reading_strength: Mapped[str] = mapped_column(String(8), default="")  # D3 furigana prior
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class AppState(Base):
    """Small key/value store: audit results, wizard states, misc flags."""
    __tablename__ = "app_state"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)


class SpendRow(Base):
    """Append-only spend ledger — insert-only kills cross-process races."""
    __tablename__ = "spend_row"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    month: Mapped[str] = mapped_column(String(7), index=True)
    provider: Mapped[str] = mapped_column(String(24))
    usd: Mapped[float] = mapped_column(Float)
    detail: Mapped[str] = mapped_column(String(80), default="")
