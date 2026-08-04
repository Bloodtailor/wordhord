"""The seams core carries so a module can be a folder you drop in.

`test_modules.py` next door is the declaration and the deletion contract —
what a module SAYS and what happens when it goes. This is the machinery that
lets it say it: templates found by plain name, static inside the cache-buster,
prompts that add without shadowing, a `client.js` that reaches every page, and
tables the module creates itself.

Each of these was built for the Reader (Step 6) or lang-ja (Step 8), and each
would fail silently rather than loudly if it broke — a module template that
does not resolve is a 500, but a module static file left out of the
cache-buster just ships stale JavaScript forever.
"""
from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from app.web import registry

REPO = Path(__file__).resolve().parents[1]
MODULES = REPO / "modules"


@pytest.fixture(autouse=True)
def fresh_registry():
    registry.reset()
    yield
    registry.reset()


# ------------------------------------------- the module owns its tables

def test_core_does_not_create_a_modules_tables(tmp_path):
    """A4, made real rather than promised. `init_db` creates exactly the
    tables `app/core/models.py` declares. A module's would otherwise ride in
    on core's `create_all` merely because something imported them first, and
    core's schema version would silently be covering them."""
    from sqlalchemy import create_engine, inspect

    import app.core.db as core_db
    from app.core.models import CORE_TABLES

    for mod in ("modules.lang-ja", "modules.journal", "modules.islands",
                "modules.roleplay", "modules.goldlist"):
        for m in importlib.import_module(mod + ".models").TABLES:
            assert m.__tablename__ not in CORE_TABLES,                 f"{m.__tablename__} is a module's, but core still creates it"

    engine = create_engine(f"sqlite:///{tmp_path / 'x.db'}")
    original, core_db.engine = core_db.engine, engine
    try:
        core_db.create_core_tables()
        made = set(inspect(engine).get_table_names())
    finally:
        core_db.engine = original
    assert "lexeme" in made and "evidence" in made
    assert {"kanji", "component", "lexeme_kanji", "journal_entry", "island",
            "scene_record", "goldlist", "goldlist_entry"} & made == set()
    # PronArchive is NOT on that list: the Dojo writes it and the profile
    # pass reads it, so it is spine and core must create it
    assert "pron_archive" in made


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
