"""A room is declared ONCE, and deleting it removes it completely.

This is the module contract. A room carries its own manifest, so the app has
no list to fall out of step with — whether the room is a core one in
`app/web/routes/` or a drop-in folder in `modules/`. Delete it and the room
leaves no tile, no threshold, no dead link, and nothing 500s.

The deletion cases run the registry against a temporary copy of the routes
package (or of `modules/`) rather than deleting Aaron's files.
"""
from __future__ import annotations

import importlib
import shutil
import sys
from pathlib import Path

import pytest

from app.web import registry

REPO = Path(__file__).resolve().parents[1]
ROUTES = REPO / "app" / "web" / "routes"
MODULES = REPO / "modules"


@pytest.fixture(autouse=True)
def fresh_registry():
    registry.reset()
    yield
    registry.reset()


# ------------------------------------------------------- the manifests hold

def test_every_room_declares_a_complete_manifest():
    for m in registry.manifests():
        for key in registry.REQUIRED:
            assert m.get(key) is not None or key == "unlock", \
                f"{m['module']}: MANIFEST[{key!r}] is missing"
        assert m["kind"] in ("room", "core", "language"), m
        assert m["wing"] in ("beginner", "main", "both"), m
        assert isinstance(m["unlock"], dict), m


def test_room_ids_are_unique():
    ids = [m["id"] for m in registry.manifests()]
    assert len(ids) == len(set(ids)), f"duplicate room ids: {ids}"


def test_every_route_module_is_declared():
    """A route file with a router but no manifest is invisible to Home, the
    unlock tree and the deletion test — the exact drift this replaced."""
    declared = {m["module"] for m in registry.manifests()}
    loaded = {name for name, _ in registry.routers()}
    assert loaded - declared == set(), \
        f"route modules with no MANIFEST: {sorted(loaded - declared)}"


def test_the_real_thresholds_are_in_force():
    """These were lowered to ≤50 for testing and survived only in `# was N`
    comments. The design values (docs/04) are the shipped values now; the
    way to skip them is DEV_UNLOCK_ALL, not editing them."""
    rules = registry.unlock_rules()
    for room, expected in (("reader", 150), ("eavesdropper", 300),
                           ("islands", 200), ("journal", 200),
                           ("roleplay", 150), ("pimsleur", 100),
                           ("bidirectional", 100), ("extensive_listening", 100),
                           ("kanji_genesis", 75), ("dojo", 50),
                           ("goldlist", 50), ("stranger", 50), ("pitch", 50),
                           ("reorder", 40), ("cloze", 30), ("daily_set", 30),
                           ("dictation", 20)):
        assert rules[room]["familiar_plus"] == expected, \
            f"{room} should unlock at {expected} familiar+"
    assert rules["flashcards"]["queued"] == 10
    assert rules["kanji_genesis"]["kanji_bearing"] == 25
    assert rules["pitch"]["gate"] == "audit_v4"
    for always_open in ("atlas", "black_book", "chat"):
        assert rules[always_open] == {}, f"{always_open} must never gate"


# --------------------------------------------------- the testing bypass

def test_dev_unlock_all_opens_everything(db_session, monkeypatch):
    """The switch that replaced editing thresholds down. With it on, every
    room reports open however few words the learner has."""
    from app.core import config
    from app.core.db import set_state
    from app.services import unlocks

    monkeypatch.setattr(unlocks, "_rules_provider", registry.unlock_rules)
    monkeypatch.setattr(config, "DEV_UNLOCK_ALL", False)

    shut = unlocks.unlocked(db_session, 1, "ja")
    assert shut["reader"] is False and shut["eavesdropper"] is False
    assert shut["atlas"] is True          # no precondition, always open

    set_state(db_session, unlocks.DEV_UNLOCK_STATE_KEY, {"on": True})
    wide = unlocks.unlocked(db_session, 1, "ja")
    assert all(wide.values()), "every room should be open"
    assert wide["eavesdropper"] is True   # the 300-word room, with 0 words

    set_state(db_session, unlocks.DEV_UNLOCK_STATE_KEY, {"on": False})
    assert unlocks.unlocked(db_session, 1, "ja")["reader"] is False


def test_the_env_var_sets_the_launch_default(db_session, monkeypatch):
    from app.core import config
    from app.services import unlocks
    monkeypatch.setattr(unlocks, "_rules_provider", registry.unlock_rules)
    monkeypatch.setattr(config, "DEV_UNLOCK_ALL", True)
    assert unlocks.unlocked(db_session, 1, "ja")["reader"] is True


# ------------------------------------------------ deleting a room's file

def _registry_without_room(tmp_path, monkeypatch, drop: str):
    """Point the registry at a copy of routes/ with one core room removed."""
    pkg = tmp_path / "routes_copy"
    shutil.copytree(ROUTES, pkg, ignore=shutil.ignore_patterns("__pycache__"))
    (pkg / f"{drop}.py").unlink()
    monkeypatch.syspath_prepend(str(tmp_path))
    for name in list(sys.modules):
        if name.startswith("routes_copy"):
            del sys.modules[name]

    import pkgutil
    def sources():
        return [(n, f"routes_copy.{n}", f"routes_copy.{n}")
                for _, n, _ in pkgutil.iter_modules([str(pkg)])]

    monkeypatch.setattr(registry, "_room_sources", sources)
    registry.reset()
    return registry


def _registry_without_module(tmp_path, monkeypatch, drop: str):
    """Discovery with one module's folder gone — which is exactly how a
    module is uninstalled (Aaron, A6).

    It hides the folder from discovery rather than copying `modules/` to a
    temp tree, and that changed in Step 8 for a reason worth keeping: a
    module may own tables, and a copied tree gets imported under a second
    dotted name, so its models declare `kanji` on the metadata a second
    time and SQLAlchemy refuses. One install, one declaration — the copy
    was simulating something that cannot happen. The globs that back
    templates, static and prompts always pointed at the real `modules/`
    anyway, so the copy never covered them either.
    """
    from app.web import render

    def sources():
        return [(p.name, f"modules.{p.name}.manifest",
                 f"modules.{p.name}.router")
                for p in sorted(MODULES.iterdir())
                if (p / "manifest.py").exists() and p.name != drop]

    monkeypatch.setattr(registry, "_module_sources", sources)
    # The one seam that is a filesystem glob rather than discovery: with the
    # folder really gone there is no `client.js` to find, so `base.html`
    # renders no tag. Reproduced here, because a dangling <script> is a dead
    # link with a different shape.
    monkeypatch.setitem(
        render.templates.env.globals, "module_client",
        [u for u in render.MODULE_CLIENT if f"/modules/{drop}/" not in u])
    registry.reset()
    return registry


@pytest.mark.parametrize("room", ["pimsleur", "goldlist", "drills"])
def test_a_deleted_room_disappears_everywhere(tmp_path, monkeypatch, room):
    reg = _registry_without_room(tmp_path, monkeypatch, room)
    gone = {"pimsleur": ["pimsleur"], "goldlist": ["goldlist"],
            "drills": ["cloze", "reorder", "stranger", "dictation"]}[room]

    ids = {m["id"] for m in reg.manifests()}
    rules = reg.unlock_rules()
    tiles = {m["id"] for m in reg.home_rooms()}
    for room_id in gone:
        assert room_id not in ids, f"{room_id} still declared"
        assert room_id not in rules, f"{room_id} still has a threshold"
        assert room_id not in tiles, f"{room_id} still shows a Home tile"
        # no dead link: the label falls back rather than pointing nowhere
        assert reg.label(room_id) == (room_id, "#")

    # and the rest of the app is untouched
    assert "chat" in ids and "atlas" in ids and "reader" in ids
    assert len(reg.routers()) > 20


def test_the_app_still_builds_with_a_room_missing(tmp_path, monkeypatch):
    """The whole point: no crash, and the unlock evaluation simply has one
    fewer room in it."""
    reg = _registry_without_room(tmp_path, monkeypatch, "pimsleur")
    from app.services import unlocks
    monkeypatch.setattr(unlocks, "_rules_provider", reg.unlock_rules)
    assert "pimsleur" not in unlocks.rules()
    assert "cloze" in unlocks.rules()


# ------------------------------------------- deleting a module's FOLDER

def test_a_module_is_discovered_from_its_folder():
    """`modules/reader/manifest.py` is the only declaration the Reader has —
    no entry in `app/`, nothing importing it by name."""
    reader = registry.by_id("reader")
    assert reader is not None and reader["module"] == "reader"
    assert reader["unlock"] == {"familiar_plus": 150}
    assert dict(registry.routers())["reader"] is not None


def test_deleting_the_module_folder_removes_the_room(tmp_path, monkeypatch):
    reg = _registry_without_module(tmp_path, monkeypatch, "reader")
    ids = {m["id"] for m in reg.manifests()}
    assert "reader" not in ids
    assert "reader" not in reg.unlock_rules()
    assert "reader" not in {m["id"] for m in reg.home_rooms()}
    assert reg.label("reader") == ("reader", "#")
    assert "reader" not in dict(reg.routers())
    # the core rooms are untouched
    assert {"chat", "atlas", "home"} <= ids


def test_a_language_declaration_is_not_a_room():
    """The `kind: "language"` entry has no tile, no href and no unlock, and
    must not turn up in any room list — it is reached only through the seam.

    `lang-ja` also SERVES a room (Kanji Genesis, since Step 8): one folder,
    two declarations. What must never happen is the language declaration
    itself being treated as a room, which is what this pins."""
    assert registry.by_id("lang-ja") is None
    assert registry.language_module("ja") is not None
    assert registry.language_module("de") is None


def test_a_language_module_may_also_serve_a_room():
    """Kanji Genesis is declared exactly like any other room and lives in
    the module of the only language that can have it. Home shows it, the
    unlock rules carry it, and its router is mounted."""
    genesis = registry.by_id("kanji_genesis")
    assert genesis is not None and genesis["module"] == "lang-ja"
    assert genesis["href"] == "/kanji" and genesis["home"] is True
    assert registry.unlock_rules()["kanji_genesis"]["kanji_bearing"] == 25
    assert dict(registry.routers())["lang-ja"] is not None


def test_a_language_modules_room_belongs_to_that_language(db_session,
                                                          monkeypatch):
    """Kanji Genesis is Japanese's. For a Korean learner it is **absent**,
    not locked — the same answer as an uninstalled module, because a tile
    that opens onto "switch to 日本語" is not worth showing. The room says
    nothing about this: the language is inherited from the folder's own
    language declaration."""
    from app.services import unlocks

    assert registry.unlock_rules()["kanji_genesis"]["language"] == "ja"
    assert "language" not in registry.unlock_rules()["flashcards"]

    monkeypatch.setattr(unlocks, "_rules_provider", registry.unlock_rules)
    assert "kanji_genesis" in unlocks.unlocked(db_session, 1, "ja")
    assert "kanji_genesis" not in unlocks.unlocked(db_session, 1, "de")
    # and the bypass does not resurrect it — it skips grinding, not languages
    from app.core.db import set_state
    set_state(db_session, unlocks.DEV_UNLOCK_STATE_KEY, {"on": True})
    assert "kanji_genesis" not in unlocks.unlocked(db_session, 1, "de")
    assert unlocks.unlocked(db_session, 1, "ja")["kanji_genesis"] is True


def test_deleting_the_language_module_leaves_the_language_working(
        tmp_path, monkeypatch):
    """A3: with lang-ja gone, Japanese is a plain language. The pages still
    render and the hooks are simply absent — no crash, no half-state."""
    from fastapi.testclient import TestClient

    from app.core.db import init_db
    from app.engine import localtok
    from app.main import create_app
    from app.platform import language_modules

    reg = _registry_without_module(tmp_path, monkeypatch, "lang-ja")
    assert reg.language_module("ja") is None

    init_db()
    client = TestClient(create_app())     # rewires the provider from `reg`
    assert language_modules.for_language("ja") is None
    assert localtok.available("ja") is False      # falls back to the LLM
    assert "kanji_genesis" not in reg.unlock_rules()
    assert client.get("/kanji").status_code == 404
    for path in ("/", "/chat", "/garden", "/atlas", "/flashcards"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code in (200, 302, 307), f"{path} → {r.status_code}"
        if r.status_code == 200:
            # no dead tile, no dead link, and no dangling <script> for the
            # popover view that left with the folder
            assert "/kanji" not in r.text, f"{path} still links to /kanji"
            assert "lang-ja" not in r.text, f"{path} still loads lang-ja"


def test_a_module_adds_its_own_client_code_to_every_page():
    """The popover is a shared surface. Japanese's Genesis view used to be
    150 lines inside `word_services.js` behind a `sec.id !== "kanji"` test;
    it is the module's `static/client.js` now, loaded by name."""
    from fastapi.testclient import TestClient

    from app.core.db import init_db
    from app.main import create_app
    from app.web import render

    assert "/modules/lang-ja/static/client.js" in render.MODULE_CLIENT
    assert "/modules/lang-ja/static/client.css" in render.MODULE_CLIENT

    init_db()
    client = TestClient(create_app())
    page = client.get("/chat")
    assert "/modules/lang-ja/static/client.js" in page.text
    assert client.get("/modules/lang-ja/static/client.js").status_code == 200
    # and core carries none of it
    core_js = (REPO / "app" / "web" / "static" / "word_services.js").read_text(
        encoding="utf-8")
    assert "kanjiView" not in core_js and "componentRow" not in core_js


def test_a_missing_module_is_never_pre_generated_for(tmp_path, monkeypatch):
    """The scheduler tops buffers up every ten minutes and each top-up is a
    paid LLM call. With the Reader's folder gone there is nothing to read
    what it makes, so it must not run — money spent on content no room can
    show is the invariant-7 failure, not a tidiness point."""
    from app.services import scheduler, unlocks

    reg = _registry_without_module(tmp_path, monkeypatch, "reader")
    monkeypatch.setattr(unlocks, "_rules_provider", reg.unlock_rules)
    asked: list[str] = []
    monkeypatch.setattr(scheduler, "ensure",
                        lambda kind, lang, count: asked.append(kind) or 0)

    scheduler.top_up("de")             # not ja: skips the kanji top-up
    assert "reader" not in asked
    assert "drill2_cloze" in asked      # the rooms that are still here do run


def test_the_app_serves_every_page_without_the_module(tmp_path, monkeypatch):
    """No dead tile, no dead link, nothing 500s — driven through the real
    app rather than the registry, because the dead link Home and the Daily
    Set could each have shown lives in a template, not in a manifest."""
    from fastapi.testclient import TestClient

    from app.core.db import init_db
    from app.main import create_app

    _registry_without_module(tmp_path, monkeypatch, "reader")
    init_db()
    client = TestClient(create_app())

    assert client.get("/reader").status_code == 404
    for path in ("/", "/daily-set", "/atlas", "/chat"):
        r = client.get(path, follow_redirects=False)
        assert r.status_code in (200, 302, 307), f"{path} → {r.status_code}"
        if r.status_code == 200:
            assert "/reader" not in r.text, f"{path} still links to /reader"


# ------------------------------------------- the module owns its tables

def test_core_does_not_create_a_modules_tables(tmp_path):
    """A4, made real rather than promised. `init_db` creates exactly the
    tables `app/core/models.py` declares. A module's would otherwise ride in
    on core's `create_all` merely because something imported them first, and
    core's schema version would silently be covering them."""
    from sqlalchemy import create_engine, inspect

    import app.core.db as core_db
    from app.core.models import CORE_TABLES

    ja_models = importlib.import_module("modules.lang-ja.models")
    for m in ja_models.TABLES:
        assert m.__tablename__ not in CORE_TABLES

    engine = create_engine(f"sqlite:///{tmp_path / 'x.db'}")
    original, core_db.engine = core_db.engine, engine
    try:
        core_db.create_core_tables()
        made = set(inspect(engine).get_table_names())
    finally:
        core_db.engine = original
    assert "lexeme" in made and "evidence" in made
    assert {"kanji", "component", "lexeme_kanji"} & made == set()


def test_the_module_creates_its_own_tables_and_records_its_own_version():
    """`ensure_tables` is the door, and it is additive: it never drops or
    rewrites, so installing the module over a database that already holds
    Aaron's 500 kanji rows leaves every one of them alone."""
    from sqlalchemy import inspect

    from app.core.db import engine, get_state, init_db, session_scope

    ja_models = importlib.import_module("modules.lang-ja.models")
    init_db()
    ja_models.ensure_tables()
    ja_models.ensure_tables()          # idempotent

    assert {"kanji", "component", "lexeme_kanji"} <= \
        set(inspect(engine).get_table_names())
    with session_scope() as s:
        assert get_state(s, ja_models.STATE_KEY) == \
            {"version": ja_models.SCHEMA_VERSION}


# ------------------------------------- the seams a module folder needs

def test_a_module_template_resolves_by_plain_name():
    """`render.page(..., "reader.html")` must not care where the room
    lives — the ChoiceLoader is what makes a room liftable."""
    from app.web import render
    tpl = render.templates.env.get_template("reader.html")
    assert MODULES.as_posix() in Path(tpl.filename).as_posix()


def test_core_templates_are_searched_before_module_ones():
    """A module adds screens; it must not shadow `base.html`."""
    from app.web import render
    first = render.templates.env.loader.loaders[0]
    assert first.searchpath == [str(REPO / "app" / "web" / "templates")]


def test_module_static_is_in_the_cache_buster():
    """WebView2 caches static hard, so a module left out of the mtime scan
    would ship its fixes to a cache that never expires."""
    from app.web import render
    newest = max(p.stat().st_mtime
                 for d in MODULES.glob("*/static") for p in d.glob("*"))
    assert int(render.STATIC_VERSION) >= int(newest)


def test_a_module_prompt_loads():
    from app.engine import prompts
    assert "json" in prompts.load("ja", "generate_canon").lower()


def test_no_module_prompt_shadows_a_core_one():
    """Core is searched first WITHIN A TIER, so a module prompt sitting at
    the same `<tier>/<task>.md` as a core one would silently never load.
    Fail loudly instead.

    The tier is part of the identity: `modules/lang-ja/prompts/ja/converse.md`
    and `prompts/shared/converse.md` are not a collision, they are the
    language layer doing its job (see the next test). Comparing bare stems,
    as this did while every `{lang}/` pack was still in core, calls that a
    collision and would forbid a language module from shipping its
    language.
    """
    core = {p.relative_to(REPO / "prompts").as_posix()
            for p in (REPO / "prompts").rglob("*.md")}
    clashes = {p.relative_to(d).as_posix()
               for d in MODULES.glob("*/prompts")
               for p in d.rglob("*.md")} & core
    assert not clashes, (
        f"module prompts shadowed by core prompts at the same path: "
        f"{sorted(clashes)} — a module ADDS tasks, it does not override them")


def test_a_language_pack_beats_the_generic_prompt_wherever_it_lives():
    """`{lang}/` over `shared/` IS multi-language support, and it has to
    keep working now that Japanese's pack lives in its module. Searching
    root-by-root instead of tier-by-tier made `prompts/shared/converse.md`
    answer for ja — every ja task with a generic fallback would quietly
    have started using the generic one."""
    from app.engine import prompts
    ja = prompts._find("ja", "converse")
    assert ja is not None and MODULES.as_posix() in ja.as_posix()
    ko = prompts._find("ko", "converse")
    assert ko is not None and ko.parent.name == "shared"


# ------------------------------------------------- the card deck is shared

def test_home_never_promises_cards_flashcards_will_not_serve(db_session):
    """Home and the Daily Set each ran their own due-count query, and
    neither excluded the component deck — Home advertised 492 cards while
    Flashcards could serve 91. One query, one meaning."""
    import datetime as dt

    from app.core.models import Card
    from app.services import cards

    past = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
    for item_type, n in (("lexeme", 3), ("component", 7), ("pattern", 1)):
        for i in range(n):
            db_session.add(Card(user=1, language="ja", item_type=item_type,
                                item_id=i, card_type="recall", front="x",
                                back="y", fsrs_state={}, due=past))
    db_session.commit()

    assert cards.due_count(db_session, 1, "ja") == 4      # 3 lexeme + 1 pattern
    assert cards.component_due_count(db_session, 1, "ja") == 7
    served = cards.due(db_session, 1, "ja")
    assert len(served) == cards.due_count(db_session, 1, "ja")
    assert all(c.item_type != "component" for c in served)
