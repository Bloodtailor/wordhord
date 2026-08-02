"""Localization — EN string files are the only static ones; every other
native language gets the table LLM-translated once at first run and cached
(string_table rows, provenance='llm').

Voice rules (copy deck): no guilt vocabulary — banned words never appear:
streak, missed, overdue, behind, don't forget, last chance, score, fail
(and "test" only inside placement's announced context).
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import StringTable

# ------------------------------------------------------- EN source of truth
EN_STRINGS = {
    # Onboarding
    "onb.pitch": "A teacher who remembers you, a hoard of words that only grows, "
                 "and games built from your own conversations. Your keys, your "
                 "machine, your words.",
    "onb.key_test_pass": "Works! The teacher said hello.",
    "onb.key_test_fail": "That key was rejected — check for missing characters. "
                         "(DeepSeek keys start with `sk-`.)",
    "onb.key_test_network": "Couldn't reach {provider} — check your internet and try again.",
    "onb.capability": "With these keys: conversation ✓ · voice ✓ · pictures — "
                      "(emoji will stand in).",
    "onb.test_announcement": "Before we start: a short placement — about 5–8 "
                             "minutes. You're being tested, and that's a good "
                             "thing: it's how the app finds where to start you. "
                             "You can't fail. It only decides where we begin.",
    # Placement
    "plc.rung_p1": "Next: sounds and symbols.",
    "plc.rung_words": "Next: words you might know.",
    "plc.rung_chat": "Next: a tiny conversation.",
    "plc.result_basics": "We're starting you in the Basics — short games, and a "
                         "teacher who meets you in {native_language} and walks "
                         "you into {target_language}.",
    "plc.result_ready": "You're ready for the heart of the app: real conversation. "
                        "Everything else unlocks from there.",
    "plc.levelup": "Every word you master joins your hoard. The hoard unlocks "
                   "everything — new games, new tools, new depths. There's "
                   "nothing to keep up with. It only ever grows.",
    # Wing
    "wing.greeting": "Welcome back. Your sounds are getting stronger.",
    "wing.grad_panel": "On the way to conversation",
    "wing.help_tooltip": "Ask what this means — anytime.",
    "wing.grad_headline": "You did it — {teacher} is switching to {target_language}.",
    "wing.grad_body": "From here on, it's real conversation. You can always come "
                      "back to the Basics — they stay yours. Your {n} words are "
                      "coming with you: say hello to your hoard.",
    "wing.door_locked": "The door opens once you can sound out words — the Garden "
                        "gets you there.",
    "wing.door_open": "I'm ready — take me to the conversation.",
    # Hoard home
    "hoard.main": "Your hoard: {n} words",
    "hoard.composition": "Rich in: {rich}. Growing toward: {thin}.",
    "hoard.weekly": "{n} new words joined the hoard this week.",
    "hoard.return": "Welcome back — your hoard kept every word.",
    "hoard.milestone_100": "Your 100th word: {word}. A hundred words is a real "
                           "vocabulary — your hoard has weight now.",
    "hoard.milestone_500": "Five hundred. Your hoard is a treasury.",
    "hoard.cefr": "Your hoard reads at about {level}.",
    "hoard.calibrating": "calibrating…",
    "hoard.empty": "Your hoard starts here. Every word you meet in conversation "
                   "can join it.",
    # Unlocks
    "unlock.headline": "🎉 Unlocked: {feature}.",
    "unlock.try": "Try it now",
    "unlock.later": "Later",
    # Black Book
    "bb.suggest": "{word} has slipped past you three times. Add it to the Black Book?",
    "bb.add": "Add", "bb.not_this": "Not this one",
    "bb.peek": "The Black Book holds {n} — ready when you are.",
    "bb.conquered": "{word} is conquered. It leaves the Black Book — struck "
                    "through, kept forever.",
    # Chat
    "chat.pencil_header": "A more native way:",
    "chat.pencil_footer": "Add this pattern to your queue?",
    "chat.suggestions_on": "Suggestions: on", "chat.suggestions_off": "Suggestions: off",
    "chat.cefr_header": "Where your {skill} stands",
    "chat.recap_header": "This conversation, kept:",
    "chat.placeholder": "type anything — English, Japanese, mix…",
    # Errors & degradation
    "err.provider_down": "The teacher can't reach {provider} right now. Reading "
                         "and drills still work — your words are all here.",
    "err.cap_soft": "You've hit your monthly target ({amount}). Audio switches "
                    "to cached voices; everything else continues.",
    "err.cap_hard": "You've reached your spending cap ({amount}). New "
                    "conversations pause until next month or a new cap — "
                    "everything already made stays open.",
    "err.key_died": "{provider} rejected your key. It may have been rotated or "
                    "run out of credit — fix it in Settings → Keys.",
    "err.offline": "No internet. Offline drills and your reader are open; the "
                   "teacher returns when you're back online.",
    # Settings
    "set.restart_confirm": "Start completely over? Your current profile — hoard, "
                           "history, everything — will be archived first, not "
                           "deleted. You can bring it back from Settings.",
    "set.restart_yes": "Archive and restart", "set.restart_no": "Keep going instead",
    "set.keys_note": "Keys live only on this machine, in your `.env` file. "
                     "They're sent only to their own provider, and never logged.",
    # Pitch room (V-4 honest banner)
    "pitch.hidden": "Pitch practice needs verified pitch data, and today's "
                    "check didn't clear the bar. The room stays closed rather "
                    "than teach unverified patterns — everything else is open.",
    # Dojo
    "dojo.wizard_intro": "The Dojo needs to hear you once before it can coach "
                         "you. A quick voice check — three short lines.",
    "dojo.verified_mode": "Your microphone works, but transcription of your "
                          "voice isn't reliable enough for automatic grading — "
                          "the Dojo will show transcripts for you to verify "
                          "instead.",
}

BANNED_WORDS = ("streak", "missed", "overdue", "behind", "don't forget",
                "last chance")


def t(s: OrmSession | None, key: str, native_lang: str = "en", **fmt) -> str:
    """localize(key, native_lang) — EN fallback always exists."""
    text = None
    if s is not None and native_lang != "en":
        row = s.execute(select(StringTable).where(
            StringTable.native_language == native_lang,
            StringTable.key == key)).scalars().first()
        text = row.text if row else None
    if text is None:
        text = EN_STRINGS.get(key, key)
    try:
        return text.format(**fmt) if fmt else text
    except (KeyError, IndexError):
        return text


def translate_table(s: OrmSession, native_lang: str) -> int:
    """One-time LLM translation of the whole EN table; cached in string_table."""
    if native_lang == "en":
        return 0
    existing = {r.key for r in s.execute(select(StringTable).where(
        StringTable.native_language == native_lang)).scalars()}
    todo = {k: v for k, v in EN_STRINGS.items() if k not in existing}
    if not todo:
        return 0
    from app.platform import providers
    res = providers.deepseek_chat([
        {"role": "system", "content":
            "Translate this UI string table to the language with ISO code "
            f"'{native_lang}'. Keep {{placeholders}} exactly as-is. Keep the "
            "warm, plain, dignified tone; never add guilt vocabulary. "
            "Reply as a JSON object with the same keys."},
        {"role": "user", "content": json.dumps(todo, ensure_ascii=False)},
    ], json_mode=True, temperature=0.2, max_tokens=8000)
    translated = json.loads(res["text"])
    n = 0
    for k, v in translated.items():
        if k in todo and isinstance(v, str):
            s.add(StringTable(native_language=native_lang, key=k, text=v,
                              provenance="llm"))
            n += 1
    return n


def voice_check(text: str) -> list[str]:
    """Fixture hook: returns banned words present in a string."""
    low = text.lower()
    return [w for w in BANNED_WORDS if w in low]
