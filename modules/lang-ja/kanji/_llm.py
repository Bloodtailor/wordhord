"""How the kanji module calls the model.

One temperature and one token ceiling, in one place, because the character
data and the Component Congress both need it and neither owns it. Splitting
kanji into files made this visible — it had been a private helper that two
concepts happened to share.
"""
from __future__ import annotations

from typing import Callable

Llm = Callable[[list[dict]], str]


def default_llm(messages: list[dict]) -> str:
    from app.platform import providers
    return providers.deepseek_chat(messages, json_mode=True, temperature=0.8,
                                   max_tokens=4000)["text"]
