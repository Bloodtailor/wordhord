"""The 11 wing games — thin rooms over the Foundation (frontier words via
wing_pool, Word Services everywhere, audio on everything, evidence through
the bus, rounds pre-generated & cached). Prototypes are the ratified
interaction contracts; these serve real data to the same interactions."""
from __future__ import annotations

import datetime as dt
import json
import random

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select

from app.core import config, evidence
from app.core.db import get_state, session_scope, set_state
from app.core.models import Memory
from app.engine import envelope as eng_envelope
from app.engine import identity, prompts
from app.services import celebrations, content_pool, providers, wing_pool
from app.web import render

router = APIRouter()

SIMON_VERBS = [
    {"lemma": "ジャンプする", "reading": "じゃんぷする", "cmd": "ジャンプして！",
     "emoji": "🦘", "anim": "jump"},
    {"lemma": "座る", "reading": "すわる", "cmd": "すわって！", "emoji": "🪑",
     "anim": "sit"},
    {"lemma": "回る", "reading": "まわる", "cmd": "まわって！", "emoji": "🔄",
     "anim": "spin"},
    {"lemma": "叩く", "reading": "たたく", "cmd": "たたいて！", "emoji": "👏",
     "anim": "clap"},
    {"lemma": "飲む", "reading": "のむ", "cmd": "みずを のんで！", "emoji": "💧",
     "anim": "drink"},
    {"lemma": "食べる", "reading": "たべる", "cmd": "パンを たべて！", "emoji": "🍞",
     "anim": "eat"},
]

WEATHER_QS = [
    {"q": "きょうは あついですか？", "opts": [["🥵", "あつい"], ["🥶", "さむい"],
                                              ["😊", "ちょうどいい"]]},
    {"q": "あさごはんを たべましたか？", "opts": [["🍞", "たべました"],
                                                  ["❌", "たべて いません"],
                                                  ["☕", "コーヒーだけ"]]},
    {"q": "きょうの きぶんは どうですか？", "opts": [["😄", "げんき"],
                                                     ["😴", "ねむい"],
                                                     ["😐", "まあまあ"]]},
    {"q": "きょうは そとに いきますか？", "opts": [["🚶", "いきます"],
                                                   ["🏠", "いえに います"],
                                                   ["🤷", "わかりません"]]},
]


@router.get("/games", response_class=HTMLResponse)
def hub(request: Request, user: int = 1, lang: str = "ja"):
    from app.core import estimator
    with session_scope() as s:
        fam = estimator.familiar_plus_count(s, user, lang)
        games = []
        for gid, (emoji, name, blurb, min_words) in config.WING_GAMES.items():
            games.append({"id": gid, "emoji": emoji, "name": name,
                          "blurb": blurb, "locked": fam < min_words,
                          "to_go": max(0, min_words - fam)})
        return render.page(request, s, "games_hub.html", active="games",
                           games=games)


@router.get("/games/{gid}", response_class=HTMLResponse)
def game_page(gid: str, request: Request):
    if gid not in config.WING_GAMES:
        return RedirectResponse("/games")
    emoji, name, _, _ = config.WING_GAMES[gid]
    with session_scope() as s:
        return render.page(request, s, "game.html", active="games",
                           gid=gid, gname=f"{emoji} {name}")


@router.get("/api/games/words")
def words(n: int = 9, known_only: bool = False, lang: str = "ja", user: int = 1):
    with session_scope() as s:
        return {"words": wing_pool.game_words(s, lang, n, user,
                                              known_only=known_only)}


@router.post("/api/games/evidence")
async def post_evidence(req: Request):
    b = await req.json()
    with session_scope() as s:
        evidence.post(s, user=b.get("user", 1), language=b.get("lang", "ja"),
                      item_type="lexeme", item_id=b["lexeme_id"],
                      channel=b.get("channel", "hear"),
                      signal="game_correct" if b.get("correct") else "game_wrong",
                      strength=float(b.get("strength", 1.0)),
                      activity=f"game:{b.get('game', '?')}")
    return {"ok": True}


@router.post("/api/games/complete")
async def complete(req: Request):
    """End screens show what grew; first completions may celebrate
    (small per-game; big banner only for the first game ever — ledger)."""
    b = await req.json()
    user, lang, game = b.get("user", 1), b.get("lang", "ja"), b.get("game", "")
    with session_scope() as s:
        done = get_state(s, f"games_done:{user}:{lang}") or {}
        first_ever = not done
        if game and not done.get(game):
            done[game] = dt.datetime.now().isoformat()
            set_state(s, f"games_done:{user}:{lang}", done)
            name = config.WING_GAMES.get(game, ("", game, "", 0))[1]
            if first_ever:
                celebrations.enqueue(s, user, lang, "game_first",
                                     {"text": f"Your first game — {name} — complete. "
                                              f"They all feed the same hoard."},
                                     dedupe_key=f"first:{game}")
        from app.services import unlocks
        unlocks.check_new_unlocks(s, user, lang)
    return {"ok": True}


# ------------------------------------------------------------ simon verbs

@router.get("/api/games/simon")
def simon(lang: str = "ja", user: int = 1):
    with session_scope() as s:
        out = []
        for v in SIMON_VERBS:
            tok = {"surface": v["lemma"], "reading": v["reading"],
                   "lemma": v["lemma"], "lemma_reading": v["reading"],
                   "pos": "verb", "gloss_en": v["anim"], "band": 1}
            lex_id = identity.resolve_token(
                s, lang, tok, arbiter=lambda k, p: {"verdict": "split"})
            out.append({**v, "lexeme_id": lex_id})
    return {"verbs": out}


# ---------------------------------------------------------------- weather

@router.get("/api/games/weather")
def weather(lang: str = "ja", user: int = 1):
    today = dt.date.today().isoformat()
    with session_scope() as s:
        state = get_state(s, f"weather:{user}:{lang}") or {}
    days = sorted(state.keys())[-8:]
    if today in state:
        return {"answered": True,
                "strip": [{"day": d[5:], "emoji": state[d]["emoji"]} for d in days]}
    q = WEATHER_QS[dt.date.today().toordinal() % len(WEATHER_QS)]
    return {"answered": False, "question": q,
            "strip": [{"day": d[5:], "emoji": state[d]["emoji"]} for d in days]}


@router.post("/api/games/weather")
async def weather_answer(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), b.get("lang", "ja")
    today = dt.date.today().isoformat()
    with session_scope() as s:
        state = get_state(s, f"weather:{user}:{lang}") or {}
        if today not in state:
            state[today] = {"emoji": b.get("emoji", ""), "text": b.get("text", "")}
            set_state(s, f"weather:{user}:{lang}", state)
            # ledger: weather answers are facts about the student — the one
            # non-chat memory writer, by exception
            s.add(Memory(user=user, language=lang, kind="fact",
                         text=f"[{today}] {b.get('q', '')} → {b.get('text', '')}"))
    return {"ok": True}


# ------------------------------------------- generated rounds (cached in pool)

GAME_TASKS = {
    "oddout": (
        'Build 5 odd-one-out rounds. Each: {"cat": "<category word in kana, '
        'e.g. たべもの>", "cat_reading": "<hiragana>", "items": ["<3 emoji '
        'that belong>"], "item_words": ["<their Japanese words, kana>"], '
        '"odd": "<1 emoji that does NOT belong>", "odd_word": "<its word>"}. '
        'Categories must be words a beginner meets (たべもの、どうぶつ、のりもの、'
        'いろ、そらのもの…). Reply {"rounds": [...]}'),
    "fork": (
        'Write a 4-scene choose-your-path micro-story for hero HERO (the '
        'student picked it). Each scene: {"art": "<2-4 emoji>", "line": '
        '"<short beginner Japanese question ending in どうしますか？ or '
        'similar>", "opts": [{"text": "<sensible choice, beginner Japanese>", '
        '"ok": true, "comic": ""}, {"text": "<grammatical but absurd choice>", '
        '"ok": false, "comic": "<one gentle comic line in beginner Japanese>"}]}. '
        'Exactly one sensible option per scene (shuffle which position). '
        'End: {"end_line": "<happy ending line>"}. '
        'Reply {"scenes": [...], "end_line": "..."}'),
    "picture": (
        'Build 2 Picture-Talk scenes FROM the given words. Each: {"art": '
        '"<4-6 emoji tableau using the words>", "steps": [{"lad": "yes/no", '
        '"q": "<beginner Japanese yes/no question about the scene>", "opts": '
        '[{"text": "はい", "ok": true}, {"text": "いいえ", "ok": false}]}, '
        '{"lad": "either/or", "q": "<either/or question>", "opts": [2 options, '
        'one ok]}, {"lad": "wh-", "q": "<what/where question>", "opts": [3 '
        'options with emoji, one ok]}]}. Questions must be answerable from '
        'the emoji alone. Reply {"scenes": [...]}'),
    "rush": (
        'Write 6 very short natural Japanese sentences (3-6 words each) using '
        'the given words, all in kana with spaces between words. Each: '
        '{"words": ["<the sentence, split word by word>"], "gloss": "<EN>"}. '
        'Reply {"sentences": [...]}'),
}


def _gen_rounds(game: str, lang: str, user: int, extra: str = "") -> dict:
    with session_scope() as s:
        ws = wing_pool.game_words(s, lang, 12, user, require_emoji=False)
    word_list = "・".join(w["kana"] or w["lemma"] for w in ws)
    task = GAME_TASKS[game]
    if extra:
        task = task.replace("HERO", extra)
    data = {}
    for _ in range(3):
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(
                lang, "generate_wing_rounds", WORDS=word_list, GAME_TASK=task)}],
            json_mode=True, temperature=0.8, max_tokens=4000)["text"]
        try:
            data = eng_envelope.parse_llm_json(raw)
            break
        except Exception:
            continue
    if data:
        _envelope_rounds(game, lang, data)
    return data


def _envelope_rounds(game: str, lang: str, data: dict):
    """No-raw-text law: every multi-word TL string in a round batch passes
    the envelope and enters the pool (DECISIONS-BUILD batch form)."""
    from app.engine import twopass
    texts = []
    if game == "rush":
        texts = ["".join(x["words"]) for x in data.get("sentences", [])]
    elif game == "fork":
        for sc in data.get("scenes", []):
            texts.append(sc.get("line", ""))
            for o in sc.get("opts", []):
                texts.append(o.get("text", ""))
        texts.append(data.get("end_line", ""))
    elif game == "picture":
        for sc in data.get("scenes", []):
            for st in sc.get("steps", []):
                texts.append(st.get("q", ""))
    texts = [t for t in texts if t]
    if texts:
        import threading

        def worker():
            try:
                twopass.annotate_batch(texts, lang, store_kind=f"wing_{game}")
            except Exception:
                pass  # rounds still playable; batch re-annotates on refresh

        threading.Thread(target=worker, daemon=True).start()


def _attach_scene_images(game: str, data: dict, lang: str = "ja"):
    """Picture Talk / Fork scenes get a generated-illustration key; the
    client shows the emoji tableau instantly and swaps in the art when the
    image endpoint has it (emoji is the permanent fallback)."""
    if game not in ("picture", "fork"):
        return
    from app.services import media
    for sc in data.get("scenes", []):
        if sc.get("image_key") or not sc.get("art"):
            continue
        try:
            desc = media.emoji_scene_description(sc["art"])
            sc["image_key"] = media.register_scene(desc, lang)
        except Exception:
            continue


@router.get("/api/games/rounds/{game}")
def rounds(game: str, lang: str = "ja", user: int = 1, hero: str = ""):
    if game not in GAME_TASKS:
        return {"error": "unknown game"}
    cache_key = f"game_rounds:{game}:{lang}" + (f":{hero}" if hero else "")
    with session_scope() as s:
        cached = get_state(s, cache_key)
        if cached and cached.get("_used", 0) < 2:  # serve twice, then refresh
            _attach_scene_images(game, cached, lang)
            cached["_used"] = cached.get("_used", 0) + 1
            set_state(s, cache_key, cached)
            return cached
    data = _gen_rounds(game, lang, user, extra=hero)
    if data:
        _attach_scene_images(game, data, lang)
        data["_used"] = 1
        with session_scope() as s:
            set_state(s, cache_key, data)
    return data


# ------------------------------------------------------------- story weaver

@router.post("/api/games/weaver")
async def weaver(req: Request):
    """Live weave: story so far + picked word → next line + 3 new options."""
    b = await req.json()
    user, lang = b.get("user", 1), b.get("lang", "ja")
    story = b.get("story", [])
    picked = b.get("picked", "")
    with session_scope() as s:
        ws = wing_pool.game_words(s, lang, 9, user, require_emoji=True)
    options = random.sample(ws, min(3, len(ws)))
    story_text = " ".join(story)
    ask = (f"You are weaving a tiny story with a beginner, one line at a time, "
           f"in very simple kana-heavy Japanese.\nSTORY SO FAR: {story_text or '(none)'}\n"
           + (f"The student picked the word: {picked} — write the next story "
              f"line (ONE short sentence) that uses it naturally."
              if picked else "Write the OPENING line (むかしむかし…, one short sentence).")
           + ' Reply JSON: {"line": "<the line>"}')
    raw = providers.deepseek_chat([{"role": "user", "content": ask}],
                                  json_mode=True, temperature=0.9,
                                  max_tokens=200)["text"]
    try:
        line = eng_envelope.parse_llm_json(raw).get("line", "")
    except Exception:
        line = ""
    done = len(story) >= 5
    return {"line": line, "done": done,
            "options": [] if done else
            [{"lexeme_id": w["lexeme_id"], "word": w["kana"] or w["lemma"],
              "emoji": w["emoji"]} for w in options]}


@router.post("/api/games/weaver_save")
async def weaver_save(req: Request):
    """Finished stories enter the pool (envelope-validated) — re-readable in
    the wing, offered to the Reader after graduation (ledger)."""
    b = await req.json()
    lang = b.get("lang", "ja")
    story = [ln for ln in b.get("story", []) if ln]
    if not story:
        return {"ok": False}
    from app.engine import twopass
    try:
        envs = twopass.annotate_batch([" ".join(story)], lang)
        if envs and envs[0]:
            with session_scope() as s:
                content_pool.store(s, envs[0], "weaver_story", lang,
                                   topics=["weaver"])
    except Exception:
        pass
    return {"ok": True}
