"""The kana curriculum — Japanese's hand-built Garden inventory.

Every other language generates its symbol inventory once from the shared
`generate_script` prompt. Japanese does not, and the reason is worth
keeping: the order is frequency-ordered by hand.

**Ids are not set here.** `services/script_service.py` stamps them for
every language alike, because `knowledge_state.item_id` is core's key space
and a module must not be able to collide with it. The generated path was
already doing that; the ja path used to compute its own and land on the
same numbers by agreement, which is one agreement too many.
"""
from __future__ import annotations

HIRAGANA = list("いんかしたとのうてになはこるきですまれおありさもをけやらせだ"
                "ろめつわえくみよそばひほふねむゆげじびずぶへぜどぐちぬ")
KATAKANA = list("アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホ"
                "マミムメモヤユヨラリルレロワヲン")


def _sound(c: str) -> str:
    """TTS text for a lone kana. A bare kana makes the voice guess the
    language (い came back as English 'eye', ん as near-silence — measured
    via STT round-trip, session 5). The elongated 「Xー。」 form forces a
    sustained Japanese mora: いー, んー, かー all verified correct."""
    return f"{c}ー。"


def curriculum() -> dict:
    return {"learner_knows_script": False,
            "groups": [
                {"name": "Hiragana", "name_native": "ひらがな",
                 "symbols": [{"char": c, "sound": _sound(c)}
                             for c in HIRAGANA]},
                {"name": "Katakana", "name_native": "カタカナ",
                 "symbols": [{"char": c, "sound": _sound(c)}
                             for c in KATAKANA]},
            ]}
