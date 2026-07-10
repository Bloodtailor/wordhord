"""Script inventories — the Garden's curriculum, per language.

Japanese keeps its hand-built kana lists (and their stable knowledge_state
ids). Every other language generates its inventory once via the shared
generate_script prompt and caches it. Symbol ids are stable offsets within
a language; knowledge_state is (user, language, item)-keyed, so ids may
repeat across languages without collision.
"""
from __future__ import annotations

from app.core.db import get_state, session_scope, set_state
from app.engine import envelope as eng_envelope
from app.engine import prompts

# ja stays hand-built: frequency order, ids preserved from the build
JA_HIRAGANA = list("いんかしたとのうてになはこるきですまれおありさもをけやらせだ"
                   "ろめつわえくみよそばひほふねむゆげじびずぶへぜどぐちぬ")
JA_KATAKANA = list("アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホ"
                   "マミムメモヤユヨラリルレロワヲン")
BASE_ID = 1000
GROUP_STRIDE = 100        # group n starts at BASE_ID + n*stride (ja legacy)


def _ja_sound(c: str) -> str:
    """TTS text for a lone kana. A bare kana makes the voice guess the
    language (い came back as English 'eye', ん as near-silence — measured
    via STT round-trip, session 5). The elongated 「Xー。」 form forces a
    sustained Japanese mora: いー, んー, かー all verified correct."""
    return f"{c}ー。"


def _ja_script() -> dict:
    return {"learner_knows_script": False,
            "groups": [
                {"name": "Hiragana", "name_native": "ひらがな",
                 "symbols": [{"id": BASE_ID + i, "char": c,
                              "sound": _ja_sound(c)}
                             for i, c in enumerate(JA_HIRAGANA)]},
                {"name": "Katakana", "name_native": "カタカナ",
                 "symbols": [{"id": BASE_ID + GROUP_STRIDE + i, "char": c,
                              "sound": _ja_sound(c)}
                             for i, c in enumerate(JA_KATAKANA)]},
            ]}


def ensure_script(language: str) -> dict:
    """The language's script curriculum: generate-once-and-cache."""
    if language == "ja":
        return _ja_script()
    key = f"script_config:{language}"
    with session_scope() as s:
        cached = get_state(s, key)
    if cached:
        return cached
    from app.services import providers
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
    for gi, g in enumerate(data["groups"][:3]):
        for i, sym in enumerate(g["symbols"]):
            sym["id"] = BASE_ID + gi * GROUP_STRIDE + i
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


def total_first_group(language: str) -> int:
    script = ensure_script(language)
    groups = script.get("groups") or []
    return len(groups[0]["symbols"]) if groups else 0


def learner_knows_script(language: str) -> bool:
    try:
        return bool(ensure_script(language).get("learner_knows_script"))
    except Exception:
        return False
