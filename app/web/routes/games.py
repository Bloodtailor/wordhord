"""The 11 wing games — thin rooms over the Foundation (frontier words via
wing_pool, Word Services everywhere, audio on everything, evidence through
the bus, rounds pre-generated & cached). Prototypes are the ratified
interaction contracts; these serve real data to the same interactions."""
from __future__ import annotations

import datetime as dt
import random

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core import config, evidence
from app.core.db import get_state, session_scope, set_state
from app.engine import envelope as eng_envelope
from app.engine import identity, prompts
from app.services import (authoring, celebrations, content_pool, languages,
                          wing_pool)
from app.platform import language_registry, providers
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "games",
    "title": "Wing Games",
    "emoji": "🎲",
    "href": "/games",
    "kind": "room",
    "wing": "beginner",
    "unlock": {},
    "home": False,
}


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
    {"icon": "🌡️", "q": "きょうは あついですか？", "opts": [["🥵", "あつい"], ["🥶", "さむい"],
                                              ["😊", "ちょうどいい"]]},
    {"icon": "🍞", "q": "あさごはんを たべましたか？", "opts": [["🍞", "たべました"],
                                                  ["❌", "たべて いません"],
                                                  ["☕", "コーヒーだけ"]]},
    {"icon": "😊", "q": "きょうの きぶんは どうですか？", "opts": [["😄", "げんき"],
                                                     ["😴", "ねむい"],
                                                     ["😐", "まあまあ"]]},
]
assert len(WEATHER_QS) == config.WEATHER_QUESTIONS_PER_DAY, \
    "home.py's suggestion cascade reads the count from config, not this list"
WEEKDAY_JA = ["月", "火", "水", "木", "金", "土", "日"]  # date.weekday(): Mon=0


@router.get("/games", response_class=HTMLResponse)
def hub(request: Request, user: int = 1, lang: str = Depends(render.lang_param)):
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
                           gid=gid, gname=f"{emoji} {name}",
                           generate_images=config.GAMES_GENERATE_IMAGES)


@router.get("/api/games/words")
def words(n: int = 9, known_only: bool = False, lang: str = Depends(render.lang_param), user: int = 1):
    with session_scope() as s:
        return {"words": wing_pool.game_words(s, lang, n, user,
                                              known_only=known_only)}


@router.post("/api/games/evidence")
async def post_evidence(req: Request):
    b = await req.json()
    with session_scope() as s:
        lang = languages.req_lang(b)
        evidence.post(s, user=b.get("user", 1), language=lang,
                      item_type="lexeme", item_id=b["lexeme_id"],
                      # the game says whether the word was heard or read;
                      # one of them used to send `read`, which is the STUB
                      # languages' channel name, for a Japanese learner
                      channel=language_registry.channel(
                          lang, b.get("sense", "hear")),
                      signal="game_correct" if b.get("correct") else "game_wrong",
                      strength=float(b.get("strength", 1.0)),
                      activity=f"game:{b.get('game', '?')}")
    return {"ok": True}


@router.post("/api/games/complete")
async def complete(req: Request):
    """End screens show what grew; first completions may celebrate
    (small per-game; big banner only for the first game ever — ledger)."""
    b = await req.json()
    user, lang, game = b.get("user", 1), languages.req_lang(b), b.get("game", "")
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
def simon(lang: str = Depends(render.lang_param), user: int = 1):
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

def _weather_week(state: dict, today: dt.date) -> list[dict]:
    """Monday-start week, so the report reads like a real weekly forecast."""
    monday = today - dt.timedelta(days=today.weekday())
    out = []
    for i in range(7):
        d = monday + dt.timedelta(days=i)
        answers = state.get(d.isoformat(), {})
        out.append({
            "label": WEEKDAY_JA[i], "today": d == today, "future": d > today,
            "answers": [answers.get(str(qi), {}).get("emoji")
                        for qi in range(len(WEATHER_QS))],
        })
    return out


@router.get("/api/games/weather")
def weather(lang: str = Depends(render.lang_param), user: int = 1):
    today = dt.date.today()
    with session_scope() as s:
        state = get_state(s, f"weather:{user}:{lang}") or {}
    today_answers = state.get(today.isoformat(), {})
    next_qi = next((i for i in range(len(WEATHER_QS))
                    if str(i) not in today_answers), None)
    return {"week": _weather_week(state, today),
            "icons": [q["icon"] for q in WEATHER_QS],
            "done_today": next_qi is None,
            "question": None if next_qi is None
            else {"qi": next_qi, **WEATHER_QS[next_qi]}}


@router.post("/api/games/weather")
async def weather_answer(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    qi = int(b.get("qi", -1))
    if not 0 <= qi < len(WEATHER_QS):
        return {"ok": False}
    today = dt.date.today().isoformat()
    with session_scope() as s:
        state = get_state(s, f"weather:{user}:{lang}") or {}
        day = state.setdefault(today, {})
        if str(qi) not in day:
            day[str(qi)] = {"emoji": b.get("emoji", ""), "text": b.get("text", "")}
            set_state(s, f"weather:{user}:{lang}", state)
            # weather answers are facts about the student, so they go where
            # every other fact lives now — the student-facts document. This
            # was the last writer to the legacy `memory` table.
            from app.services import memories
            memories.append_facts(s, user, lang,
                                  [f"[{today}] {b.get('q', '')} → "
                                   f"{b.get('text', '')}"])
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
    texts = []
    if game == "rush":
        texts = ["".join(x["words"]) for x in data.get("sentences", [])]
    elif game == "fork":
        for sc in data.get("scenes", []):
            texts.append(sc.get("line", ""))
            for o in sc.get("opts", []):
                texts.append(o.get("text", ""))
        texts.append(data.get("end_line", ""))
    texts = [t for t in texts if t]
    if texts:
        import threading

        def worker():
            try:
                authoring.annotate_and_store(texts, lang, f"wing_{game}")
            except Exception:
                pass  # rounds still playable; batch re-annotates on refresh

        threading.Thread(target=worker, daemon=True).start()


def _attach_scene_images(game: str, data: dict, lang: str):
    """Fork scenes get a generated-illustration key; the client shows the
    emoji tableau instantly and swaps in the art when the image endpoint has
    it (emoji is the permanent fallback). Off by default (config flag) — Fork
    wasn't asked to change, unlike Picture Talk (see _gen_picture_scene)."""
    if not config.GAMES_GENERATE_IMAGES or game != "fork":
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


# --------------------------------------------------- picture talk (image-first)
# Aaron's ask (2026-07-13): the picture IS the scene now, not an emoji
# tableau with art bolted on. Pipeline per scene: (1) pick a natural word
# combo + an illustrator brief, (2) generate the image FOR REAL (synchronous
# — the question-writer needs the actual pixels), (3) Gemini vision describes
# what the image actually shows (ground truth), (4) questions are written
# from that description, so they're always answerable from the picture.

def _gen_picture_scene(word_list: str, lang: str) -> dict | None:
    import base64
    from pathlib import Path

    from app.services import media

    try:
        brief_raw = providers.deepseek_chat(
            [{"role": "user", "content":
              f"From these {lang} words a beginner knows: {word_list}\n"
              "Pick 3-5 that combine naturally and describe, in English, in "
              "one sentence for a children's-picture-book illustrator, a "
              "simple coherent scene using them. "
              'Reply JSON: {"subject": "<scene for the illustrator>"}'}],
            json_mode=True, temperature=0.9, max_tokens=200)["text"]
        subject = eng_envelope.parse_llm_json(brief_raw).get("subject", "")
    except Exception:
        return None
    if not subject:
        return None

    key = media.scene_key(subject, lang)
    media.register_scene(subject, lang)
    path = media.scene_image(key, subject, lang)
    if not path:
        return None

    try:
        img_b64 = base64.b64encode(Path(path).read_bytes()).decode()
        desc_raw = providers.gemini_generate(
            "Describe this children's-picture-book illustration for a "
            "language-learning app: the concrete visible objects, animals, "
            "people, colors, and any action, in plain English, so a teacher "
            "can write comprehension questions about exactly what is drawn. "
            'Reply JSON: {"description": "<1-2 sentences>", '
            '"elements": ["<visible element>", "..."]}',
            image_b64=img_b64, json_mode=True)["text"]
        desc = eng_envelope.parse_llm_json(desc_raw)
    except Exception:
        return None
    if not desc.get("description"):
        return None

    try:
        q_raw = providers.deepseek_chat(
            [{"role": "user", "content":
              f'A picture shows: {desc["description"]} '
              f'(visible: {", ".join(desc.get("elements", []))}). '
              f'Write 3 beginner {lang} questions ANSWERABLE FROM THE '
              'PICTURE ALONE, most concrete/easy first: '
              '{"lad": "yes/no", "q": "<beginner question>", "opts": '
              '[{"text": "はい", "ok": true}, {"text": "いいえ", "ok": false}]}, '
              '{"lad": "either/or", "q": "<either/or question about a '
              'visible element>", "opts": [2 options, exactly one ok]}, '
              '{"lad": "wh-", "q": "<what/where/how-many question>", '
              '"opts": [3 options, exactly one ok]}. '
              'Reply JSON: {"steps": [...]}'}],
            json_mode=True, temperature=0.8, max_tokens=800)["text"]
        steps = eng_envelope.parse_llm_json(q_raw).get("steps", [])
    except Exception:
        return None
    if not steps:
        return None
    return {"image_key": key, "steps": steps}


def _gen_picture_rounds(lang: str, user: int) -> dict:
    with session_scope() as s:
        ws = wing_pool.game_words(s, lang, 12, user, require_emoji=False)
    word_list = "・".join(w["kana"] or w["lemma"] for w in ws)
    scenes = [sc for sc in (_gen_picture_scene(word_list, lang)
                            for _ in range(2)) if sc]
    if scenes:
        _envelope_picture_scenes(lang, scenes)
    return {"scenes": scenes}


def _envelope_picture_scenes(lang: str, scenes: list[dict]):
    """No-raw-text law: every multi-word TL string enters the pool."""
    texts = [t for sc in scenes for st in sc.get("steps", [])
             if (t := st.get("q", ""))]
    if not texts:
        return
    import threading

    def worker():
        try:
            authoring.annotate_and_store(texts, lang, "wing_picture")
        except Exception:
            pass  # rounds still playable; batch re-annotates on refresh

    threading.Thread(target=worker, daemon=True).start()


@router.get("/api/games/rounds/{game}")
def rounds(game: str, lang: str = Depends(render.lang_param), user: int = 1, hero: str = ""):
    if game == "picture":
        cache_key = f"game_rounds:picture:{lang}"
        with session_scope() as s:
            cached = get_state(s, cache_key)
            if cached and cached.get("_used", 0) < 2:  # serve twice, then refresh
                cached["_used"] = cached.get("_used", 0) + 1
                set_state(s, cache_key, cached)
                return cached
        data = _gen_picture_rounds(lang, user)
        if data.get("scenes"):
            data["_used"] = 1
            with session_scope() as s:
                set_state(s, cache_key, data)
        return data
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
    user, lang = b.get("user", 1), languages.req_lang(b)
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
    lang = languages.req_lang(b)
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
