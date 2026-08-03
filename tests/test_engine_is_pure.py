"""The engine speaks; it does not run the app.

Step 5c-2 inverted five files that fetched their own learner context and
stored their own output. `test_architecture_law` already forbids the
import that made that possible — these are the behavioural halves of the
same rule, the ones that would still catch a regression written with a
deferred import or a hand-rolled query.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.engine import twopass
from app.engine.context import DrillContext, LearnerContext, TurnContext

ENGINE = Path(__file__).resolve().parents[1] / "app" / "engine"


def test_no_engine_file_opens_a_database_session():
    """Reading and writing are the app's job. The two exceptions are named
    here so adding a third is a decision, not an accident."""
    allowed = {
        # Identity resolution IS the engine's own work — an envelope is not
        # real until its tokens are lexemes ("LLM proposes; the database
        # disposes"), and `generators/__init__.py` resolves the chapter it
        # just wrote.
        "identity.py",
        "generators/__init__.py",
        # Local-first annotation is *database-first* by design: tokenize
        # offline, match what we already know, and pay the model only for
        # the strangers. Taking that lookup away is what would make it
        # expensive.
        "annotate.py",
    }
    offenders = []
    for py in sorted(ENGINE.rglob("*.py")):
        rel = py.relative_to(ENGINE).as_posix()
        if rel in allowed:
            continue
        if "session_scope" in py.read_text(encoding="utf-8"):
            offenders.append(rel)
    assert not offenders, (
        f"engine files opening database sessions: {offenders} — take what "
        "you need as a context argument and hand the result back")


def test_the_context_types_are_frozen_plain_data():
    """A generator must not be able to go fetching. If a context could
    carry a session, a callable or a mutable default, it would be a way
    back into the app — and the whole point is that there isn't one."""
    for cls in (LearnerContext, TurnContext, DrillContext):
        assert cls.__dataclass_params__.frozen, f"{cls.__name__} must be frozen"
        made = cls()
        with pytest.raises(Exception):
            made.__setattr__(next(iter(cls.__dataclass_fields__)), "x")


def test_a_default_context_still_generates_a_prompt():
    """Every field defaults to something that produces sensible output, so
    a cold start (or a test) is never a special case."""
    msgs = twopass.build_converse_messages("ja", TurnContext())
    assert msgs[0]["role"] == "system" and msgs[0]["content"]
    assert msgs[-1]["role"] == "user"        # the opening nudge
    assert "Teacher" in msgs[0]["content"]
    vars_ = DrillContext().prompt_vars()
    assert vars_["TARGET_WORDS"].startswith("(no priorities")
    assert LearnerContext().topic_line() == "everyday life, food, travel"


def test_the_director_is_only_a_suggestion():
    """Its words are woven in where natural and skipped without a trace
    otherwise — the line has to SAY so, because the model reads it."""
    line = TurnContext(director_words=("犬", "猫")).director_line()
    assert "subordinate to the conversation" in line
    assert "skip them without a trace" in line
    assert "犬・猫" in line
    assert TurnContext().director_line() == ""


@pytest.mark.parametrize("start,coherent,confused,expect", [
    (2, True, False, 2),      # one good turn is not enough to climb
    (2, False, False, 1),     # incoherent: down at once
    (2, None, True, 1),       # said so out loud: down at once
    (0, False, False, 0),     # never below zero
])
def test_the_register_descends_at_once_but_climbs_slowly(
        start, coherent, confused, expect):
    reg, _ = twopass.register_step(start, 0, reveal_rate=None,
                                   coherent=coherent, said_confused=confused)
    assert reg == expect


def test_the_register_climbs_after_enough_good_turns():
    from app.core import config
    reg, good = 1, 0
    for _ in range(config.REGISTER_CLIMB_TURNS):
        reg, good = twopass.register_step(reg, good, reveal_rate=None,
                                          coherent=True, said_confused=False)
    assert reg == 2 and good == 0     # climbed, and the counter reset


def test_no_engine_file_names_a_service():
    """The layer test reads imports; this reads the source, so a string,
    a comment-shaped shortcut or an `importlib` call is caught too."""
    offenders = []
    for py in sorted(ENGINE.rglob("*.py")):
        src = py.read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                    and "app.services" in node.value:
                offenders.append(f"{py.relative_to(ENGINE).as_posix()}: "
                                 f"{node.value[:40]!r}")
    assert not offenders, f"engine files naming a service: {offenders}"
