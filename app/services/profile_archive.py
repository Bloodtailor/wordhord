"""Archive & restart — the real thing.

"Archive, never delete" (X2) now means: on restart, every learner-owned row
for that language is exported to a JSON archive file, then removed, so a new
run truly starts from zero. "Bring back" imports the archive again. The
whole-database backup remains the belt-and-suspenders layer above this.

What counts as learner data: every table carrying BOTH user and language
columns, **plus every table that hangs off one of those by foreign key** and
so carries neither (goldlist entries are the only such table today). Both are
found by inspection, which is what makes this survive Step 9: a drop-in
module declares its tables on the same `Base`, so the journal, the islands,
the scene records and the goldlist are archived and restored without core
naming any of them. They used to be named here, and a module cannot be named
by `app/`.

Also personal content (stories, tutor turns, drill items — a new student has
none) and the app_state keys suffixed ":{user}:{lang}". Placement items and
the wing pool stay: they're invisible infrastructure caches, not progress.
"""
from __future__ import annotations

import datetime as dt
import json

from sqlalchemy import delete, inspect, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config
from app.core.models import AppState, Base, Content, Profile

ARCHIVE_DIR = config.DATA_DIR / "archives"
ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

# content kinds that are personal artifacts, not infrastructure caches
PERSONAL_CONTENT_KINDS = ("reader", "weaver_story", "tutor_turn", "drill_item",
                          "eavesdrop", "listening", "episode", "island")


def _learner_models():
    """Every mapped class with both `user` and `language` columns, except
    Profile (the archived row itself is the pointer users click)."""
    out = []
    for mapper in Base.registry.mappers:
        cls = mapper.class_
        cols = {c.key for c in mapper.columns}
        if "user" in cols and "language" in cols and cls is not Profile:
            out.append(cls)
    return out


def _child_models() -> list[tuple[type, str, type]]:
    """(child class, its foreign-key column, parent class) for every table
    that belongs to a learner table without carrying `user`/`language` of
    its own — `goldlist_entry` hanging off `goldlist` is the only one.

    Discovered rather than listed, for the same reason `_learner_models` is:
    the parent may live in a module now, and core must not name it.
    """
    learner = {c.__tablename__: c for c in _learner_models()}
    out = []
    for mapper in Base.registry.mappers:
        cls = mapper.class_
        if cls.__tablename__ in learner or cls is Profile:
            continue
        for col in cls.__table__.columns:
            for fk in col.foreign_keys:
                parent = learner.get(fk.column.table.name)
                if parent is not None:
                    out.append((cls, col.key, parent))
    return out


def _row_dict(obj) -> dict:
    d = {}
    for c in inspect(obj).mapper.columns:
        v = getattr(obj, c.key)
        if isinstance(v, dt.datetime):
            v = {"__dt__": v.isoformat()}
        d[c.key] = v
    return d


def _restore_value(v):
    if isinstance(v, dict) and "__dt__" in v:
        return dt.datetime.fromisoformat(v["__dt__"])
    return v


def export_learner_data(s: OrmSession, user: int, lang: str) -> dict:
    data: dict = {"user": user, "language": lang,
                  "exported": dt.datetime.now().isoformat(), "tables": {}}
    parent_ids: dict[str, list[int]] = {}
    for cls in _learner_models():
        rows = s.execute(select(cls).where(
            cls.user == user, cls.language == lang)).scalars().all()
        data["tables"][cls.__tablename__] = [_row_dict(r) for r in rows]
        parent_ids[cls.__tablename__] = [r.id for r in rows]
    for child, fk_col, parent in _child_models():
        ids = parent_ids.get(parent.__tablename__) or []
        if not ids:
            continue
        rows = s.execute(select(child).where(
            getattr(child, fk_col).in_(ids))).scalars().all()
        data["tables"][child.__tablename__] = [_row_dict(r) for r in rows]
    personal = s.execute(select(Content).where(
        Content.language == lang,
        Content.kind.in_(PERSONAL_CONTENT_KINDS))).scalars().all()
    data["tables"]["content"] = [_row_dict(r) for r in personal]
    states = s.execute(select(AppState).where(
        AppState.key.like(f"%:{user}:{lang}"))).scalars().all()
    data["app_state"] = {r.key: r.value for r in states}
    return data


def wipe_learner_data(s: OrmSession, user: int, lang: str):
    for child, fk_col, parent in _child_models():   # children first (FKs)
        ids = s.execute(select(parent.id).where(
            parent.user == user, parent.language == lang)).scalars().all()
        if ids:
            s.execute(delete(child).where(getattr(child, fk_col).in_(ids)))
    for cls in _learner_models():
        s.execute(delete(cls).where(cls.user == user, cls.language == lang))
    s.execute(delete(Content).where(
        Content.language == lang, Content.kind.in_(PERSONAL_CONTENT_KINDS)))
    s.execute(delete(AppState).where(AppState.key.like(f"%:{user}:{lang}")))


def archive_and_wipe(s: OrmSession, user: int, lang: str,
                     profile: Profile | None) -> str:
    """Export → file → wipe. Returns the archive filename (stored on the
    profile so 'bring back' knows where its life is kept)."""
    data = export_learner_data(s, user, lang)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    fname = f"{lang}-{stamp}.json"
    (ARCHIVE_DIR / fname).write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8")
    # a one-line fingerprint so multiple archived runs are tellable apart
    ks = data["tables"].get("knowledge_state", [])
    summary = {
        "words": sum(1 for r in ks if r.get("item_type") == "lexeme"
                     and r.get("channel") == "overall"
                     and r.get("status") in ("familiar", "mastered")),
        "chats": len(data["tables"].get("chat_message", [])),
        "cards": len(data["tables"].get("card", [])),
    }
    wipe_learner_data(s, user, lang)
    if profile is not None:
        snap = dict(profile.trigger_snapshot or {})
        snap["archive_file"] = fname
        snap["archive_summary"] = summary
        profile.trigger_snapshot = snap
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(profile, "trigger_snapshot")
    return fname


def purge_generated_caches(s: OrmSession, lang: str):
    """RESTART-only (restores keep caches — same words, same art): drop the
    language's generated content pools so a new run builds everything fresh:
    wing pool, placement items, script curriculum, cached game rounds, and
    this language's scene-prompt registrations."""
    from app.core.db import get_state, set_state
    for key in (f"wing_pool:{lang}", f"placement_items:{lang}",
                f"script_config:{lang}"):
        s.execute(delete(AppState).where(AppState.key == key))
    s.execute(delete(AppState).where(
        AppState.key.like(f"game_rounds:%:{lang}"),))
    s.execute(delete(AppState).where(
        AppState.key.like(f"game_rounds:%:{lang}:%"),))
    prompts = get_state(s, "media_scene_prompts") or {}
    kept = {k: v for k, v in prompts.items()
            if not (isinstance(v, dict) and v.get("lang") == lang)}
    if len(kept) != len(prompts):
        set_state(s, "media_scene_prompts", kept)


def import_archive(s: OrmSession, fname: str) -> bool:
    """Re-insert an archive's rows. New primary keys are assigned, so a
    child table's link to its parent is remapped. context_ref strings that
    pointed at old content ids go stale — the trail display degrades,
    nothing else.

    An archive written before a module was uninstalled still holds its
    tables; a table this build does not know is skipped rather than failing
    the restore, which is what "reinstall and your data is there" needs.
    """
    p = ARCHIVE_DIR / fname
    if not p.exists():
        return False
    data = json.loads(p.read_text(encoding="utf-8"))
    tables = data.get("tables", {})
    by_name = {m.class_.__tablename__: m.class_
               for m in Base.registry.mappers}
    children = _child_models()
    child_names = {c.__tablename__ for c, _fk, _p in children}
    # old id -> new id, per parent table, so children can be re-pointed
    id_map: dict[str, dict[int, int]] = {}
    parents = {p_.__tablename__ for _c, _fk, p_ in children}
    for tname in [t for t in tables if t not in child_names]:
        cls = by_name.get(tname)
        if cls is None:
            continue
        for row in tables[tname]:
            vals = {k: _restore_value(v) for k, v in row.items()}
            old_id = vals.pop("id", None)
            obj = cls(**vals)
            s.add(obj)
            if tname in parents and old_id is not None:
                s.flush()
                id_map.setdefault(tname, {})[old_id] = obj.id
    for child, fk_col, parent in children:
        mapping = id_map.get(parent.__tablename__) or {}
        for row in tables.get(child.__tablename__, []):
            vals = {k: _restore_value(v) for k, v in row.items()}
            vals.pop("id", None)
            # a self-referential link (goldlist_entry.distilled_to) points at
            # an id this pass is reassigning: not worth remapping, dropped
            for col in child.__table__.columns:
                if any(fk.column.table.name == child.__tablename__
                       for fk in col.foreign_keys):
                    vals.pop(col.key, None)
            vals[fk_col] = mapping.get(vals.get(fk_col))
            if vals[fk_col] is None:
                continue
            s.add(child(**vals))
    for key, value in (data.get("app_state") or {}).items():
        from app.core.db import set_state
        set_state(s, key, value)
    return True
