"""The 11 wing games — thin rooms over the Foundation (frontier words via
wing_pool, Word Services everywhere, audio on everything, evidence through
the bus). Prototypes are the ratified interaction contracts; these serve
real data to the same interactions.

The content is AUTHORED, per language, in the language module's
`content/wing/` folder (Aaron, Q2 — see this module's AUTHORING.md): the
pool, Simon's verbs, the Weather questions, the games' target-language
chrome, and the round batches for Odd One Out, Word Rush and Fork in the
Road. A language with no file gets an honest "not installed" state. The
two deliberate exceptions still call the model live, because they are
interactive by nature: Picture Talk (a real generated image, questions
grounded in what vision actually sees) and Story Weaver (a story that
follows the learner's picks).
"""
from __future__ import annotations

import datetime as dt
import random

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core import evidence
from app.core.db import get_state, session_scope, set_state
from app.engine import envelope as eng_envelope
from app.engine import identity
from app.platform import language_content, language_registry, providers
from app.services import authoring, celebrations, content_pool, languages, wing_pool
from app.web import render

router = APIRouter()

# id -> (emoji, name, one-line what-it-is, min familiar+ words)
# Sponsor decision 2026-07-09: every game is open from day one (min = 0) —
# a game that needs words the student lacks says so inside, not with a lock.
GAMES = {
    "safari":  ("🦁", "Sound Safari", "hear a word, find it in the scene", 0),
    "pairs":   ("🃏", "Pairs", "match the voice to the picture", 0),
    "karuta":  ("🎴", "Karuta", "hear it — slap the right card, fast", 0),
    "oddout":  ("🔍", "Odd One Out", "four pictures, one impostor", 0),
    "weather": ("⛅", "Weather Report", "one tiny question about today", 0),
    "simon":   ("🎏", "Simon Says", "the dog obeys your words", 0),
    "rush":    ("👾", "Word Rush", "tap the sentence in order — beat the monster", 0),
    "picture": ("🖼️", "Picture Talk", "a scene, and questions about it", 0),
    "fork":    ("🔀", "Fork in the Road", "a story where you choose the path", 0),
    "hidden":  ("🔎", "Hidden Object", "hear it, find it in the busy scene", 0),
    "weaver":  ("🧶", "Story Weaver", "grow a story one word at a time", 0),
}

GENERATE_IMAGES = False   # emoji is the art; Picture Talk is the exception

AUTHORED_ROUNDS = ("oddout", "rush", "fork")


def _not_installed(lang: str, what: str) -> str:
    return (f"No {what} are installed for {language_registry.name_en(lang)} "
            f"yet — a language module supplies them (see "
            f"modules/beginner-wing/AUTHORING.md).")


def game_ui(lang: str) -> dict:
    """The games' target-language chrome (hear-again, counters, the
    surprised interjection). Missing file → English fallbacks client-side."""
    return language_content.load_json(lang, "wing", "ui.json") or {}


@router.get("/games", response_class=HTMLResponse)
def hub(request: Request, user: int = 1, lang: str = Depends(render.lang_param)):
    from app.core import estimator
    with session_scope() as s:
        fam = estimator.familiar_plus_count(s, user, lang)
        games = []
        for gid, (emoji, name, blurb, min_words) in GAMES.items():
            games.append({"id": gid, "emoji": emoji, "name": name,
                          "blurb": blurb, "locked": fam < min_words,
                          "to_go": max(0, min_words - fam)})
        return render.page(request, s, "games_hub.html", active="games",
                           games=games)


@router.get("/games/{gid}", response_class=HTMLResponse)
def game_page(gid: str, request: Request, lang: str = Depends(render.lang_param)):
    if gid not in GAMES:
        return RedirectResponse("/games")
    import json as _json
    emoji, name, _, _ = GAMES[gid]
    with session_scope() as s:
        return render.page(request, s, "game.html", active="games",
                           gid=gid, gname=f"{emoji} {name}",
                           game_ui=_json.dumps(game_ui(lang),
                                               ensure_ascii=False),
                           generate_images=GENERATE_IMAGES)


@router.get("/api/games/words")
def words(n: int = 9, known_only: bool = False,
          lang: str = Depends(render.lang_param), user: int = 1):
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
            name = GAMES.get(game, ("", game, "", 0))[1]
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
    data = language_content.load_json(lang, "wing", "simon.json") or {}
    verbs = data.get("verbs") or []
    if not verbs:
        return {"verbs": [],
                "unavailable": _not_installed(lang, "Simon Says commands")}
    with session_scope() as s:
        out = []
        for v in verbs:
            tok = {"surface": v["lemma"], "reading": v.get("reading", ""),
                   "lemma": v["lemma"], "lemma_reading": v.get("reading", ""),
                   "pos": "verb", "gloss_en": v.get("anim", ""), "band": 1}
            lex_id = identity.resolve_token(
                s, lang, tok, arbiter=lambda k, p: {"verdict": "split"})
            out.append({**v, "lexeme_id": lex_id})
    return {"verbs": out}


# ---------------------------------------------------------------- weather

def _weather_content(lang: str) -> dict:
    return language_content.load_json(lang, "wing", "weather.json") or {}


def _weather_week(state: dict, today: dt.date, labels: list[str],
                  n_questions: int) -> list[dict]:
    """Monday-start week, so the report reads like a real weekly forecast."""
    monday = today - dt.timedelta(days=today.weekday())
    out = []
    for i in range(7):
        d = monday + dt.timedelta(days=i)
        answers = state.get(d.isoformat(), {})
        out.append({
            "label": labels[i], "today": d == today, "future": d > today,
            "answers": [answers.get(str(qi), {}).get("emoji")
                        for qi in range(n_questions)],
        })
    return out


@router.get("/api/games/weather")
def weather(lang: str = Depends(render.lang_param), user: int = 1):
    content = _weather_content(lang)
    questions = content.get("questions") or []
    if not questions:
        return {"unavailable": _not_installed(lang, "Weather Report questions")}
    labels = (content.get("weekdays") or
              ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"])
    today = dt.date.today()
    with session_scope() as s:
        state = get_state(s, f"weather:{user}:{lang}") or {}
    today_answers = state.get(today.isoformat(), {})
    next_qi = next((i for i in range(len(questions))
                    if str(i) not in today_answers), None)
    return {"week": _weather_week(state, today, labels, len(questions)),
            "icons": [q["icon"] for q in questions],
            "done_today": next_qi is None,
            "question": None if next_qi is None
            else {"qi": next_qi, **questions[next_qi]}}


@router.post("/api/games/weather")
async def weather_answer(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    qi = int(b.get("qi", -1))
    if not 0 <= qi < len(_weather_content(lang).get("questions") or []):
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


# ------------------------------------------- authored rounds (per language)

def _attach_scene_images(game: str, data: dict, lang: str):
    """Fork scenes get a generated-illustration key; the client shows the
    emoji tableau instantly and swaps in the art when the image endpoint has
    it (emoji is the permanent fallback). Off by default (GENERATE_IMAGES) —
    Fork wasn't asked to change, unlike Picture Talk (_gen_picture_scene)."""
    if not GENERATE_IMAGES or game != "fork":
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


def _authored_rounds(game: str, lang: str, hero: str) -> dict:
    """One random batch from the language's authored rounds file. A serve
    is a fresh read, so a revised file takes effect immediately."""
    data = language_content.load_json(lang, "wing", "rounds", f"{game}.json")
    if not data or not data.get("batches"):
        return {"unavailable": _not_installed(lang, f"{GAMES[game][1]} rounds")}
    if game == "fork" and not hero:
        # the client asks once for the hero picker, then again with a hero
        return {"hero_prompt": data.get("hero_prompt") or {}}
    batch = random.choice(data["batches"])
    if game == "oddout":
        return {"rounds": batch}
    if game == "rush":
        return {"sentences": batch}
    # fork: the learner's chosen companion rides into the story
    out = {"scenes": [
        {**sc, "line": sc.get("line", "").replace("HERO", hero),
         "opts": [{**o, "text": o.get("text", "").replace("HERO", hero),
                   "comic": o.get("comic", "").replace("HERO", hero)}
                  for o in sc.get("opts", [])]}
        for sc in batch.get("scenes", [])],
        "end_line": (batch.get("end_line") or "").replace("HERO", hero)}
    _attach_scene_images("fork", out, lang)
    return out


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

    name = language_registry.name_en(lang)
    try:
        brief_raw = providers.deepseek_chat(
            [{"role": "user", "content":
              f"From these {name} words a beginner knows: {word_list}\n"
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
              f'Write 3 beginner {name} questions ANSWERABLE FROM THE '
              'PICTURE ALONE, most concrete/easy first, every option in '
              f'{name} only: '
              '{"lad": "yes/no", "q": "<beginner question>", "opts": '
              f'[{{"text": "<yes in {name}>", "ok": true}}, '
              f'{{"text": "<no in {name}>", "ok": false}}]}}, '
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
def rounds(game: str, lang: str = Depends(render.lang_param), user: int = 1,
           hero: str = ""):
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
    if game not in AUTHORED_ROUNDS:
        return {"error": "unknown game"}
    return _authored_rounds(game, lang, hero)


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
    if not ws:
        return {"line": "", "done": True, "options": [],
                "unavailable": _not_installed(lang, "word-pool words")}
    options = random.sample(ws, min(3, len(ws)))
    story_text = " ".join(story)
    name = language_registry.name_en(lang)
    ask = (f"You are weaving a tiny story with a beginner, one line at a time, "
           f"in very simple {name} written the way a first-year learner reads "
           f"it.\nSTORY SO FAR: {story_text or '(none)'}\n"
           + (f"The student picked the word: {picked} — write the next story "
              f"line (ONE short sentence) that uses it naturally."
              if picked else "Write the OPENING line — a folk-tale opening, "
                             "one short sentence.")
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
