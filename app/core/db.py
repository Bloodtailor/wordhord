"""Engine, migrations, session factory.

Migration policy: PRAGMA user_version gates the schema; any upgrade
auto-backs-up compendium.db first. v3 is the founding version of this repo.
"""
from __future__ import annotations

import datetime as dt
import shutil
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm import sessionmaker

from app.core import config
from app.core.models import CORE_TABLES, Base, Language, User

# Staged backup restore: Settings can't swap the live database while the
# engine holds it, so it stages a copy; the swap happens here, before the
# engine opens, on the next launch. The current db is backed up first.
_PENDING_RESTORE = config.DATA_DIR / "restore-pending.db"
if _PENDING_RESTORE.exists():
    _stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    if config.DB_PATH.exists():
        shutil.copy2(config.DB_PATH,
                     config.BACKUP_DIR / f"compendium-prerestore-{_stamp}.db")
    for _suffix in ("-wal", "-shm"):
        _side = config.DB_PATH.with_name(config.DB_PATH.name + _suffix)
        if _side.exists():
            _side.unlink()
    shutil.copy2(_PENDING_RESTORE, config.DB_PATH)
    _PENDING_RESTORE.unlink()

engine = create_engine(
    f"sqlite:///{config.DB_PATH}",
    connect_args={"check_same_thread": False, "timeout": 30},
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _record):
    cur = dbapi_connection.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=30000")
    cur.close()


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope():
    s: OrmSession = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


# `channels` used to be declared here per language and was read by NOTHING;
# the names were hardcoded at the call sites instead. They are facts about a
# language, so they live in `platform/language_registry.py` with the rest —
# same call `tts_respell` got in Step 7a: two declarations of one fact, and
# the one the code actually consults is the honest one.
JA_SETTINGS = {
    "text_direction": "ltr",
    "script": {"furigana": True, "romanization_banned": True,
               "garden": True, "scripts": ["hiragana", "katakana"]},
    "rulebook_version": "ja-0.1",
    "teacher_voice": None,        # picked at onboarding; TOUR item
    "teacher_name": "ジョージ先生",
    "register_system": "keigo",   # です/ます ladder
    "model_overrides": {},
    "modules": ["kanji", "components", "furigana"],
    "whitespace": "none",         # D4: ja tokens carry empty joiners
}

# The language layer is genuinely generic: de/ko/es are config away (§5
# Bootstrap Protocol) — seeded here as experimental stubs with no content.
STUB_LANGS = {
    "de": {"name": "Deutsch",
           "whitespace": "space", "register_system": "du-sie",
           "script": {"furigana": False, "garden": True, "scripts": ["latin"]}},
    "ko": {"name": "한국어",
           "whitespace": "space", "register_system": "banmal-jondaetmal",
           "script": {"furigana": False, "garden": True, "scripts": ["hangul"]}},
    "es": {"name": "Español",
           "whitespace": "space", "register_system": "tu-usted",
           "script": {"furigana": False, "garden": True, "scripts": ["latin"]}},
}


def _user_version(conn) -> int:
    return conn.execute(text("PRAGMA user_version")).scalar() or 0


def create_core_tables():
    """Create the tables CORE owns, and only those.

    A drop-in module puts its tables on the same `Base` so they can carry
    real foreign keys into the spine — but they are the module's, not
    core's (A4). Scoping this to `CORE_TABLES` is what stops a module's
    schema from being created by core's migration path merely because
    something imported it first; `module_tables.ensure` is its door.
    """
    Base.metadata.create_all(
        engine, tables=[Base.metadata.tables[n] for n in CORE_TABLES])


def _backup():
    if config.DB_PATH.exists():
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.copy2(config.DB_PATH, config.BACKUP_DIR / f"compendium-{stamp}.db")


def init_db():
    """Create-or-migrate. Fresh db → current version direct; older → backup
    then migrate."""
    fresh = not config.DB_PATH.exists()
    with engine.connect() as conn:
        ver = _user_version(conn)
        if ver < config.SCHEMA_VERSION and not fresh:
            conn.close()
            _backup()
    create_core_tables()
    if not fresh:
        _migrate_v4()
        _migrate_v5()
        _migrate_v6()
        _migrate_v7()
        _migrate_v8()
        _migrate_v9()
    with engine.connect() as conn:
        conn.execute(text(f"PRAGMA user_version={config.SCHEMA_VERSION}"))
        conn.commit()
    _seed()


def _migrate_v4():
    """v3→v4: knowledge_state's unique key gains `language` — symbol ids
    repeat across languages by design, and the v3 key made cross-language
    rows collide (ko garden practice landed on ja kana rows)."""
    with engine.connect() as conn:
        if _user_version(conn) >= 4:
            return
        row = conn.execute(text(
            "SELECT sql FROM sqlite_master WHERE type='table' "
            "AND name='knowledge_state'")).scalar()
        import re as _re
        has_v4_key = bool(row) and bool(_re.search(
            r'UNIQUE\s*\(\s*"?user"?\s*,\s*"?language"?', row, _re.I))
        if not row or has_v4_key:
            return  # already has the v4 constraint
        conn.execute(text("ALTER TABLE knowledge_state RENAME TO ks_v3"))
        # the rename drags named indexes along — free the names for create_all
        conn.execute(text("DROP INDEX IF EXISTS ix_knowledge_user_lang"))
        conn.commit()
    create_core_tables()               # recreates knowledge_state at v4
    with engine.connect() as conn:
        conn.execute(text(
            "INSERT INTO knowledge_state (id, user, language, item_type, "
            "item_id, channel, alpha, beta, status, exposures, last_seen) "
            "SELECT id, user, language, item_type, item_id, channel, alpha, "
            "beta, status, exposures, last_seen FROM ks_v3"))
        conn.execute(text("DROP TABLE ks_v3"))
        conn.commit()


def _has_table(conn, name: str) -> bool:
    return bool(conn.execute(text(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=:n"),
        {"n": name}).first())


def _migrate_v5():
    """v4→v5: kanji gains kun/on readings, the saved mnemonic (story), a
    stroke note, and story_stale (set when a component is renamed).
    Purely additive — create_all doesn't ALTER existing tables.

    `kanji` belongs to `modules/lang-ja/` now (A4). This stays here because
    it is core's own upgrade history — every database written before the
    split has the table — but it must not run against a database that never
    had the module installed, so it skips when the table is absent. From
    here on the module's `ensure_tables` owns that schema.
    """
    with engine.connect() as conn:
        if not _has_table(conn, "kanji"):
            return
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(kanji)"))}
        for name, ddl in (("kun_readings", "TEXT DEFAULT '[]'"),
                          ("on_readings", "TEXT DEFAULT '[]'"),
                          ("story", "TEXT DEFAULT ''"),
                          ("stroke_note", "TEXT DEFAULT ''"),
                          ("story_stale", "INTEGER DEFAULT 0")):
            if name not in cols:
                conn.execute(text(f"ALTER TABLE kanji ADD COLUMN {name} {ddl}"))
        conn.commit()


def _migrate_v6():
    """v5→v6: content gains story_id — the chapter-chaining key that lets an
    ORIGINAL story (no retelling_of) group its own chapters, and keeps two
    different retellings of the same canon work from interleaving.
    Purely additive — create_all doesn't ALTER existing tables."""
    with engine.connect() as conn:
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(content)"))}
        if "story_id" not in cols:
            conn.execute(text(
                "ALTER TABLE content ADD COLUMN story_id TEXT DEFAULT ''"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_content_story "
                          "ON content(language, story_id)"))
        conn.commit()


def _migrate_v7():
    """v6→v7: hierarchical kanji components. component.parts holds a
    component's own immediate split (null = unknown, [] = atomic);
    kanji.split_version marks rows whose component list is top-level-only
    (0 = legacy flat lists, which regenerate on next touch).
    Purely additive — create_all doesn't ALTER existing tables.

    Both tables are `modules/lang-ja/`'s now; see `_migrate_v5` for why this
    stayed in core and why it skips a database that never had them."""
    with engine.connect() as conn:
        if not _has_table(conn, "kanji"):
            return
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(component)"))}
        if "parts" not in cols:
            conn.execute(text("ALTER TABLE component ADD COLUMN parts TEXT"))
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(kanji)"))}
        if "split_version" not in cols:
            conn.execute(text(
                "ALTER TABLE kanji ADD COLUMN split_version INTEGER DEFAULT 0"))
        conn.commit()


def _migrate_v8():
    """v7→v8: drop `session` and `interest`, which nothing ever wrote.

    Both had live *readers* — Home's welcome-back check and the two episode
    generators' topic lists — so both always saw an empty table and silently
    took their fallback path. Those readers now use the evidence log and the
    student's interest memories instead.

    `memory` STAYS: it holds real learner history (facts, interests, jokes,
    summaries) and still seeds the living documents. But two tables carried
    a foreign key into `session` — `memory.source_session` and
    `evidence.session` — and every value in both was NULL. SQLite keeps
    foreign keys in the table DDL, so those columns can't be ALTERed away;
    both tables are rebuilt without them.

    `evidence` is the source of truth (invariant 1), so its rebuild is
    row-counted before the old copy is dropped — a short copy aborts the
    migration with the original still in place. `init_db` has already taken
    a full backup by the time this runs.
    """
    with engine.connect() as conn:
        if _user_version(conn) >= 8:
            return
        names = {r[0] for r in conn.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table'"))}

        def points_at_session(table: str) -> bool:
            sql = conn.execute(text(
                "SELECT sql FROM sqlite_master WHERE type='table' "
                f"AND name='{table}'")).scalar() or ""
            return table in names and "REFERENCES session" in sql

        rebuild = [t for t in ("memory", "evidence") if points_at_session(t)]
        for t in rebuild:
            conn.execute(text(f"ALTER TABLE {t} RENAME TO {t}_v7"))
        # a rename drags named indexes with it — free the names for create_all
        conn.execute(text("DROP INDEX IF EXISTS ix_evidence_item"))
        conn.execute(text("DROP INDEX IF EXISTS ix_evidence_session"))
        # drop the dead tables only once nothing points at them
        for dead in ("session", "interest"):
            if dead in names:
                conn.execute(text(f"DROP TABLE IF EXISTS {dead}"))
        conn.commit()
    if not rebuild:
        return
    create_core_tables()                  # recreates them without the FK
    columns = {
        "memory": "id, user, language, kind, text, private, created, edited, "
                  "deleted",
        "evidence": "id, ts, user, language, activity, item_type, item_id, "
                    "channel, signal, strength, context_ref",
    }
    with engine.connect() as conn:
        for t in rebuild:
            cols = columns[t]
            conn.execute(text(
                f"INSERT INTO {t} ({cols}) SELECT {cols} FROM {t}_v7"))
            before = conn.execute(text(f"SELECT count(*) FROM {t}_v7")).scalar()
            after = conn.execute(text(f"SELECT count(*) FROM {t}")).scalar()
            if before != after:
                conn.rollback()
                raise RuntimeError(
                    f"v8 migration would have lost {t} rows "
                    f"({before} -> {after}); the original is untouched and a "
                    f"backup is in {config.BACKUP_DIR}")
            conn.execute(text(f"DROP TABLE {t}_v7"))
        conn.commit()


def _migrate_v9():
    """v8→v9: heal cards that were created without a due date.

    Not a schema change — a data repair. `Card.due` is nullable, and Chat's
    ✎ "keep this pattern" used to build its row by hand instead of going
    through `services/cards.create`, so it set neither the FSRS state nor a
    due date. Every due query is `due <= now`, which NULL never satisfies:
    the card was saved, the learner was told "kept ✓", and it could never
    once come up for review.

    The empty `fsrs_state` is harmless — `fsrs_adapter.review` treats it as
    a fresh card — so only the missing date needs fixing. `created` is the
    honest value: the card has been due since the moment it was made, and
    dating it now would pretend otherwise.
    """
    with engine.connect() as conn:
        conn.execute(text("UPDATE card SET due = created WHERE due IS NULL"))
        conn.commit()


def _seed():
    with session_scope() as s:
        if s.get(Language, "ja") is None:
            s.add(Language(code="ja", name="日本語", settings=JA_SETTINGS))
        for code, extra in STUB_LANGS.items():
            if s.get(Language, code) is None:
                base = {"text_direction": "ltr", "rulebook_version": f"{code}-0.0",
                        "teacher_voice": None, "model_overrides": {}, "modules": []}
                base.update(extra)
                name = base.pop("name")
                s.add(Language(code=code, name=name, settings=base, experimental=True))
        if s.query(User).count() == 0:
            s.add(User(id=1))


def get_state(s: OrmSession, key: str, default=None):
    from app.core.models import AppState
    row = s.get(AppState, key)
    return row.value if row else default


def set_state(s: OrmSession, key: str, value):
    from sqlalchemy.orm.attributes import flag_modified
    from app.core.models import AppState
    row = s.get(AppState, key)
    if row:
        # value may be the same (mutated) object we handed out — SQLAlchemy's
        # equality check would skip the UPDATE; force it.
        row.value = value
        flag_modified(row, "value")
    else:
        s.add(AppState(key=key, value=value))
