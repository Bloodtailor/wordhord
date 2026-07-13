"""Wordhord configuration — every tunable knob lives here, in one place.

Docs contract: unlock thresholds, register knobs, mastery gates, and spend
caps are [TARGET] numbers, deliberately editable without touching logic.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]          # wordhord/
PROJECT_ROOT = REPO_ROOT.parent                           # holds the sponsor's .env

# Repo-local .env wins; the pre-existing project-root .env is the fallback.
ENV_SEARCH_PATHS = [REPO_ROOT / ".env", PROJECT_ROOT / ".env"]
for _p in ENV_SEARCH_PATHS:
    if _p.exists():
        load_dotenv(_p, override=False)

DATA_DIR = Path(os.getenv("WORDHORD_DATA") or (REPO_ROOT / "data"))
DB_PATH = DATA_DIR / "compendium.db"
AUDIO_CACHE_DIR = DATA_DIR / "content-cache"
BACKUP_DIR = DATA_DIR / "backups"
RECORDINGS_DIR = DATA_DIR / "recordings"

for _d in (DATA_DIR, AUDIO_CACHE_DIR, BACKUP_DIR, RECORDINGS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

SCHEMA_VERSION = 7   # v7: hierarchical kanji components (parts, split_version)

# ---------------------------------------------------------------- providers
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")

DEEPSEEK_BASE = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_MODEL = "gemini-flash-latest"   # rolling alias — survives model retirements
ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"
# turbo v2.5 honors language_code — multilingual_v2 GUESSES the language per
# clip (kanji → Mandarin readings on short text; measured live on tour).
ELEVENLABS_MODEL = "eleven_turbo_v2_5"
GEMINI_IMAGE_MODEL = "gemini-2.5-flash-image"  # word/scene illustrations

# Student-facts document (Atlas → About you): the maintenance prompt fills
# the model context up to FILL with conversation. NOTE: deepseek-chat's real
# window is 128K tokens (not 1M) — raise LLM_CONTEXT_TOKENS if the provider
# changes; the 70% fill target scales with it.
LLM_CONTEXT_TOKENS = int(os.getenv("LLM_CONTEXT_TOKENS") or "131072")
FACTS_CONTEXT_FILL = 0.7
FACTS_UPDATE_EVERY = 8   # chat messages between automatic facts passes

# Off by default (Aaron's call, 2026-07-12): the 11 wing games no longer
# trigger Gemini image generation for word tiles or picture/fork scenes —
# emoji is the only art. Flip per-surface when he asks for images back.
GAMES_GENERATE_IMAGES = False

WEATHER_QUESTIONS_PER_DAY = 3   # rooms/games.py owns the questions themselves;
                                # rooms/home.py needs only the count (no room-
                                # imports-room — see tests/test_architecture_law.py)

IMAGE_CACHE_DIR = DATA_DIR / "content-cache" / "images"
SFX_CACHE_DIR = DATA_DIR / "content-cache" / "sfx"
for _d in (IMAGE_CACHE_DIR, SFX_CACHE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# $/1M tokens — [ESTIMATE] price table; spend is computed usage × these.
PRICES = {
    "deepseek-chat": {"input": 0.28, "output": 0.42},
    "gemini-flash-latest": {"input": 0.30, "output": 2.50},
    # ElevenLabs: dollars per 1k characters on the starter tier [ESTIMATE].
    "elevenlabs_per_1k_chars": 0.30,
    # Gemini 2.5 flash image: ~1290 output tokens/image @ $30/1M [ESTIMATE].
    "gemini_image_per_image": 0.04,
    # ElevenLabs sound-generation: rough per-clip estimate [ESTIMATE].
    "elevenlabs_per_sfx": 0.10,
}

# ------------------------------------------------------------------- spend
# Defaults raised after the $5 soft cap silently killed audio while image
# generation ate half the budget (session 5). Settings edits persist to .env.
SPEND_SOFT_CAP_USD = float(os.getenv("WORDHORD_SOFT_CAP", "10.0"))  # audio degrades
SPEND_HARD_CAP_USD = float(os.getenv("WORDHORD_HARD_CAP", "20.0"))  # paid calls halt

# --------------------------------------------------------------- estimator
# Beta-belief increments per evidence signal: signal -> (d_alpha, d_beta).
SIGNAL_WEIGHTS = {
    "reveal_click":            (0.0, 2.0),   # strong negative
    "furigana_peek":           (0.0, 0.5),   # JA module: first-tap furigana
    "unclicked_comprehended":  (0.4, 0.0),   # weak positive, scaled by load
    "exposure":                (0.1, 0.0),   # displayed, no comprehension proof
    "teacher_check_pass":      (2.0, 0.0),
    "teacher_check_fail":      (0.0, 2.0),
    "produce_success":         (2.0, 0.0),
    "produce_fail":            (0.0, 1.5),
    "dictation_exact":         (2.0, 0.0),
    "dictation_partial":       (0.5, 0.5),
    "cloze_correct":           (2.0, 0.0),
    "cloze_wrong":             (0.0, 1.5),
    "reorder_correct":         (1.5, 0.0),
    "reorder_wrong":           (0.0, 1.0),
    "stranger_found":          (1.0, 0.0),
    "stranger_missed":         (0.0, 0.5),
    "fsrs_again":              (0.0, 1.5),
    "fsrs_hard":               (0.3, 0.5),
    "fsrs_good":               (1.0, 0.0),
    "fsrs_easy":               (1.5, 0.0),
    "game_correct":            (1.0, 0.0),   # wing games
    "game_wrong":              (0.0, 0.8),
    "listen_understood":       (1.0, 0.0),
    "shadow_pass":             (1.5, 0.0),
    "translation_pass":        (1.5, 0.0),
    "translation_fail":        (0.0, 1.0),
    "self_assessed_known":     (0.5, 0.0),   # goldlist: light, gates unaffected
    "sense_bridge_shown":      (0.0, 0.3),
    "demote":                  (0.0, 3.0),   # Atlas "demote this word"
    "symbol_correct":          (1.5, 0.0),   # Script Garden
    "symbol_wrong":            (0.0, 1.2),
}

BELIEF_PRIOR = (1.0, 1.0)          # Beta(1,1) — flat prior
FAMILIAR_P = 0.70                  # P(known) >= this
FAMILIAR_MIN_OBS = 3.0             # alpha+beta-2 >= this many observations
MASTERY_DISTINCT_DAYS = 3          # evidence across >= N distinct days
MASTERY_NEEDS_PRODUCE = True       # >= 1 production-leg positive
# D2 — calibration fast-track: while CEFR seed >= B1 and calibrating,
# distinct-days relaxes to 1 for densely-evidenced words.
CALIBRATION_FASTTRACK_MIN_CHANNELS = 2
CALIBRATION_FASTTRACK_MIN_OBS = 4.0
CALIBRATION_EVIDENCE_CAP = 200    # fast-track ends here; calibrating flips off

# ------------------------------------------------------- unlocks (D1: familiar+)
# TESTING (2026-07-13, Aaron's ask): every familiar_plus gate capped under 50
# so all activities are reachable without grinding vocabulary first. Restore
# the original numbers (in comments) before this goes back in front of him.
UNLOCK_THRESHOLDS = {
    "flashcards":   {"queued": 10},
    "black_book":   {},                       # first auto leech OR manual: always
    "cloze":        {"familiar_plus": 30},
    "reorder":      {"familiar_plus": 40},
    "stranger":     {"familiar_plus": 45},    # was 50
    "dictation":    {"familiar_plus": 20},
    "reader":       {"familiar_plus": 45},    # was 150
    "kanji_genesis": {"familiar_plus": 45, "kanji_bearing": 25},  # was 75
    "dojo":         {"familiar_plus": 45},    # was 50; + mic gate at runtime
    "pimsleur":     {"familiar_plus": 45},    # was 100
    "eavesdropper": {"familiar_plus": 45},    # was 300
    "islands":      {"familiar_plus": 45},    # was 200
    "journal":      {"familiar_plus": 45},    # was 200
    "roleplay":     {"familiar_plus": 45},    # was 150
    "bidirectional": {"familiar_plus": 45},   # was 100
    "goldlist":     {"familiar_plus": 45},    # was 50
    "extensive_listening": {"familiar_plus": 45},  # was 100
    "pitch":        {"familiar_plus": 45},    # was 50; + V-4 data gate
    "daily_set":    {"familiar_plus": 30},
    "atlas":        {},                       # always visible
    "sentence_mining": {},                    # a verb, not a room
}

# ------------------------------------------------------------ chat register
REGISTER_CLIMB_TURNS = 3          # consecutive comprehension turns to climb
REVEAL_RATE_CLIMB = 0.15          # reveal rate under this = comprehension
REVEAL_RATE_CONFUSED = 0.40       # over this = descend now
NEW_ITEMS_PER_SENTENCE = 1        # the +1 budget
MEMORY_EXTRACT_EVERY_TURNS = 10

# ------------------------------------------------------------------- gates
BLACK_BOOK_LEECH_FAILS = 3        # >=3 fails across >=3 days
BLACK_BOOK_LEECH_DAYS = 3
BLACK_BOOK_AUTO_SUGGESTIONS = 7   # suggestion list cap; manual adds uncapped
LONG_ABSENCE_DAYS = 14

# -------------------------------------------------------------------- wing
# The 11 games: id -> (emoji, name, one-line what-it-is, min familiar+ words)
# Sponsor decision 2026-07-09: every game is open from day one (min = 0) —
# a game that needs words the student lacks says so inside, not with a lock.
WING_GAMES = {
    "safari":  ("🦁", "Sound Safari", "hear a word, find it in the scene", 0),
    "pairs":   ("🃏", "Pairs", "match the voice to the picture", 0),
    "karuta":  ("🎴", "Karuta", "hear it — slap the right card, fast", 0),
    "oddout":  ("🔍", "Odd One Out", "four pictures, one impostor", 0),
    "weather": ("⛅", "Weather Report", "one tiny question about today", 0),
    "simon":   ("🎏", "Simon Says", "the dog obeys your Japanese", 0),
    "rush":    ("👾", "Word Rush", "tap the sentence in order — beat the monster", 0),
    "picture": ("🖼️", "Picture Talk", "a scene, and questions about it", 0),
    "fork":    ("🔀", "Fork in the Road", "a story where you choose the path", 0),
    "hidden":  ("🔎", "Hidden Object", "hear it, find it in the busy scene", 0),
    "weaver":  ("🧶", "Story Weaver", "grow a story one word at a time", 0),
}

# Graduation triggers (ALL tunable — sponsor: multiple signals)
GRADUATION = {
    "garden_coverage": 0.8,   # script coverage from the Garden
    "words": 50,              # familiar+ words (the seed hoard)
    "tl_share": 0.75,         # teacher's target-language share in Basics Chat
    "typed_share": 0.25,      # student self-typed replies share
}
GARDEN_LESSON_NEW = 4         # new symbols per micro-lesson
GARDEN_LESSON_REVIEW = 7      # ~7 review items per lesson (ledger)
SYMBOL_HIRA_BASE = 1000       # knowledge_state item_id base for hiragana
SYMBOL_KATA_BASE = 1100       # …and katakana

def write_env_key(var: str, value: str):
    """Upsert one var into wordhord/.env AND the live process. Never logged."""
    import re as _re
    env_path = REPO_ROOT / ".env"
    lines = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()
    pattern = _re.compile(rf"^{_re.escape(var)}=")
    lines = [ln for ln in lines if not pattern.match(ln)]
    lines.append(f"{var}={value}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[var] = value


# ------------------------------------------------------------------ server
HOST = "127.0.0.1"
# PORT: dev harnesses (preview) inject PORT; WORDHORD_PORT overrides; 8765 default.
PORT = int(os.getenv("WORDHORD_PORT") or os.getenv("PORT") or "8765")
