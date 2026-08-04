"""Script inventories — the Garden's curriculum, per language.

A curriculum is AUTHORED, never generated here (Aaron, Q2). It arrives one
of two ways: a language module hands it over ready-made in code (Japanese
does — hand-ordered by frequency), or it ships as authored data in
`modules/lang-<code>/content/script.json` (Korean's is the first). A
language with neither gets `ScriptUnavailable`, which callers surface as an
honest empty state — the Garden says no curriculum is installed, placement
skips the script probe. The generate-once path that used to fill the gap is
gone: the Korean curriculum it produced taught 그 with a sound that
synthesized as Japanese, and nobody had checked it.

A curriculum a pre-authored build generated and cached (`script_config:*`)
is still served — it is the learner's data, and their symbol evidence
points into it — but nothing writes new ones. Authored content beats the
legacy cache, so dropping in a real curriculum replaces a generated one.

**Symbol ids are stamped here, for every path.** They are
`knowledge_state.item_id` values, so the key space is core's and a module
must not be able to collide with it: a curriculum arrives as characters and
sounds, and comes back numbered. Ids are stable offsets within a language;
knowledge_state is (user, language, item)-keyed, so they may repeat across
languages without collision. They are also POSITIONAL: reordering an
authored curriculum re-points existing symbol evidence, so revise one by
appending, not by reshuffling.
"""
from __future__ import annotations

from app.core.db import get_state, session_scope
from app.platform import language_content, language_modules

BASE_ID = 1000
GROUP_STRIDE = 100        # group n starts at BASE_ID + n*stride (ja legacy)


class ScriptUnavailable(RuntimeError):
    """No script curriculum is installed for this language."""

    def __init__(self, language: str):
        super().__init__(
            f"no script curriculum is installed for {language!r} — a "
            f"language module supplies one (script_curriculum hook or "
            f"content/script.json)")
        self.language = language


def _numbered(data: dict) -> dict:
    for gi, g in enumerate(data.get("groups", [])[:3]):
        for i, sym in enumerate(g.get("symbols", [])):
            sym["id"] = BASE_ID + gi * GROUP_STRIDE + i
    return data


def ensure_script(language: str) -> dict:
    """The language's script curriculum: the module's hook, its authored
    content file, or what a pre-authored build left cached — never
    generated. An authored curriculum is not cached: it costs nothing to
    read and caching it would outlive the module that supplied it."""
    fn = language_modules.hook(language, "script_curriculum")
    if fn is not None:
        own = fn()
        if own:
            return _numbered(own)
    authored = language_content.load_json(language, "script.json")
    if authored and authored.get("groups"):
        return _numbered(authored)
    with session_scope() as s:
        cached = get_state(s, f"script_config:{language}")
    if cached:
        return cached
    raise ScriptUnavailable(language)


def first_group_symbols(language: str, n: int = 20) -> list[dict]:
    """The early, common symbols — placement P1 draws from these. Empty
    when no curriculum is installed, which skips the probe upstream."""
    try:
        script = ensure_script(language)
    except ScriptUnavailable:
        return []
    groups = script.get("groups") or []
    if not groups:
        return []
    return groups[0]["symbols"][:n]


def learner_knows_script(language: str) -> bool:
    try:
        return bool(ensure_script(language).get("learner_knows_script"))
    except Exception:
        return False
