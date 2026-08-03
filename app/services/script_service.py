"""Script inventories — the Garden's curriculum, per language.

A language module may hand its inventory over ready-made (Japanese does —
hand-ordered by frequency). Every other language generates one once via the
shared generate_script prompt and caches it.

**Symbol ids are stamped here, for both paths.** They are
`knowledge_state.item_id` values, so the key space is core's and a module
must not be able to collide with it: a curriculum arrives as characters and
sounds, and comes back numbered. Ids are stable offsets within a language;
knowledge_state is (user, language, item)-keyed, so they may repeat across
languages without collision.
"""
from __future__ import annotations

from app.core.db import get_state, session_scope, set_state
from app.engine import envelope as eng_envelope
from app.engine import prompts
from app.platform import language_modules

BASE_ID = 1000
GROUP_STRIDE = 100        # group n starts at BASE_ID + n*stride (ja legacy)


def _numbered(data: dict) -> dict:
    for gi, g in enumerate(data.get("groups", [])[:3]):
        for i, sym in enumerate(g.get("symbols", [])):
            sym["id"] = BASE_ID + gi * GROUP_STRIDE + i
    return data


def ensure_script(language: str) -> dict:
    """The language's script curriculum: the module's, or generate-once-
    and-cache. A hand-built one is not cached — it costs nothing to build
    and caching it would outlive the module that supplied it."""
    fn = language_modules.hook(language, "script_curriculum")
    if fn is not None:
        own = fn()
        if own:
            return _numbered(own)
    key = f"script_config:{language}"
    with session_scope() as s:
        cached = get_state(s, key)
    if cached:
        return cached
    from app.platform import providers
    data = None
    for _ in range(3):
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(language, "generate_script")}],
            json_mode=True, temperature=0.3, max_tokens=6000)["text"]
        try:
            cand = eng_envelope.parse_llm_json(raw)
        except Exception:
            continue
        groups = cand.get("groups") or []
        if groups and all(g.get("symbols") for g in groups):
            data = cand
            break
    if data is None:
        raise RuntimeError(f"script generation failed for {language}")
    _numbered(data)
    with session_scope() as s:
        set_state(s, key, data)
    return data


def first_group_symbols(language: str, n: int = 20) -> list[dict]:
    """The early, common symbols — placement P1 draws from these."""
    script = ensure_script(language)
    groups = script.get("groups") or []
    if not groups:
        return []
    return groups[0]["symbols"][:n]


def learner_knows_script(language: str) -> bool:
    try:
        return bool(ensure_script(language).get("learner_knows_script"))
    except Exception:
        return False
