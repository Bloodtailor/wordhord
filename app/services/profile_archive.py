"""Archive & restart — the real thing.

"Archive, never delete" (X2) now means: on restart, every learner-owned row
for that language is exported to a JSON archive file, then removed, so a new
run truly starts from zero. "Bring back" imports the archive again. The
whole-database backup remains the belt-and-suspenders layer above this.

What counts as learner data: every table carrying BOTH user and language
columns (found by inspection, so new tables are covered automatically),
plus goldlist entries (child rows), personal content (stories, tutor turns,
drill items — a new student has none), and the app_state keys suffixed
":{user}:{lang}". Placement items and the wing pool stay: they're invisible
infrastructure caches, not progress.
"""
from __future__ import annotations

import datetime as dt
import json

from sqlalchemy import delete, inspect, select
from sqlalchemy.orm import Session as OrmSession

from app.core import config
from app.core.models import (AppState, Base, Content, GoldList, GoldListEntry,
                             Profile)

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
    goldlist_ids = []
    for cls in _learner_models():
        rows = s.execute(select(cls).where(
            cls.user == user, cls.language == lang)).scalars().all()
        data["tables"][cls.__tablename__] = [_row_dict(r) for r in rows]
        if cls is GoldList:
            goldlist_ids = [r.id for r in rows]
    if goldlist_ids:
        entries = s.execute(select(GoldListEntry).where(
            GoldListEntry.list_id.in_(goldlist_ids))).scalars().all()
        data["tables"]["goldlist_entry"] = [_row_dict(r) for r in entries]
    personal = s.execute(select(Content).where(
        Content.language == lang,
        Content.kind.in_(PERSONAL_CONTENT_KINDS))).scalars().all()
    data["tables"]["content"] = [_row_dict(r) for r in personal]
    states = s.execute(select(AppState).where(
        AppState.key.like(f"%:{user}:{lang}"))).scalars().all()
    data["app_state"] = {r.key: r.value for r in states}
    return data


def wipe_learner_data(s: OrmSession, user: int, lang: str):
    goldlist_ids = s.execute(select(GoldList.id).where(
        GoldList.user == user, GoldList.language == lang)).scalars().all()
    if goldlist_ids:
        s.execute(delete(GoldListEntry).where(
            GoldListEntry.list_id.in_(goldlist_ids)))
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
    """Re-insert an archive's rows. New primary keys are assigned; goldlist
    parent/child links are remapped. context_ref strings that pointed at old
    content ids go stale — the trail display degrades, nothing else."""
    p = ARCHIVE_DIR / fname
    if not p.exists():
        return False
    data = json.loads(p.read_text(encoding="utf-8"))
    tables = data.get("tables", {})
    by_name = {m.class_.__tablename__: m.class_
               for m in Base.registry.mappers}
    goldlist_map: dict[int, int] = {}
    ordered = [t for t in tables if t not in ("goldlist_entry",)]
    for tname in ordered:
        cls = by_name.get(tname)
        if cls is None:
            continue
        for row in tables[tname]:
            vals = {k: _restore_value(v) for k, v in row.items()}
            old_id = vals.pop("id", None)
            obj = cls(**vals)
            s.add(obj)
            if cls is GoldList and old_id is not None:
                s.flush()
                goldlist_map[old_id] = obj.id
    for row in tables.get("goldlist_entry", []):
        vals = {k: _restore_value(v) for k, v in row.items()}
        vals.pop("id", None)
        vals.pop("distilled_to", None)  # self-FK: not worth remapping
        vals["list_id"] = goldlist_map.get(vals.get("list_id"), None)
        if vals["list_id"] is None:
            continue
        s.add(GoldListEntry(**vals))
    for key, value in (data.get("app_state") or {}).items():
        from app.core.db import set_state
        set_state(s, key, value)
    return True
