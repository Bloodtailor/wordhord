"""The four drills — cloze, reorder, Spot the Stranger, and the Advice
Line (the listening game that replaced dictation). Every room serves sets
of 10 generated on demand from the student's own hoard (frontier
prioritization: learn list first) with the facts + learning-profile
documents as context; buffers refill in the background so the next set is
always preloaded."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from app.core import evidence
from app.core.db import get_state, session_scope, set_state
from app.core.models import Content
from app.engine import rulebook
from app.services import content_pool, languages
from app.web import render

router = APIRouter()

MANIFEST = [
    {
        "id": "cloze",
        "title": "Cloze",
        "emoji": "✏️",
        "href": "/drills/cloze",
        "kind": "room",
        "wing": "main",
        "unlock": {"familiar_plus": 30},
        "home": True,
    },
    {
        "id": "reorder",
        "title": "Reorder",
        "emoji": "🔀",
        "href": "/drills/reorder",
        "kind": "room",
        "wing": "main",
        "unlock": {"familiar_plus": 40},
        "home": True,
    },
    {
        "id": "stranger",
        "title": "Spot the Stranger",
        "emoji": "🕵️",
        "href": "/drills/stranger",
        "kind": "room",
        "wing": "main",
        "unlock": {"familiar_plus": 50},
        "home": True,
    },
    {
        "id": "dictation",
        "title": "Advice Line",
        "emoji": "🤝",
        "href": "/drills/dictation",
        "kind": "room",
        "wing": "main",
        "unlock": {"familiar_plus": 20},
        "home": True,
    },
]


DRILLS = {"cloze", "reorder", "stranger", "dictation"}
# route key → generator kind (the dictation path keeps its unlock key and
# URL; the room itself is the Advice Line now)
SERVER_KIND = {"cloze": "cloze", "reorder": "reorder",
               "stranger": "stranger", "dictation": "advice"}


@router.get("/drills/{kind}", response_class=HTMLResponse)
def page(kind: str, request: Request):
    if kind not in DRILLS:
        kind = "cloze"
    from app.engine.generators import drill_sets
    from app.services import languages
    with session_scope() as s:
        lang = languages.active_language(s)
        resp = render.page(request, s, "drills.html", active=kind, drill=kind)
    drill_sets.kick_refill_async(SERVER_KIND[kind], lang)  # preload ahead
    return resp


def _collect(kind: str, lang: str, limit: int, user: int = 1) -> list[dict]:
    """Serve unconsumed items (marking them consumed). Each item carries
    its decorated envelope so the answer reveal renders through Word
    Services — clickable words, furigana policy, learn-this, mining."""
    from app.services import words as words_svc
    with session_scope() as s:
        rows = content_pool.query(s, f"drill2_{kind}", lang,
                                  unconsumed_only=True, limit=limit)
        out = []
        for r in rows:
            meta = (r.envelope.get("meta") or {}).get("drill2") or {}
            out.append({"content_id": r.id, "sentence": r.text, **meta,
                        "envelope": words_svc.decorate_envelope(
                            s, user, dict(r.envelope), lang)})
            r.consumed = True
        return out


def _active_key(gen_kind: str, lang: str, user: int) -> str:
    return f"drill_active:{gen_kind}:{lang}:{user}"


@router.get("/api/drills/set")
def drill_set(kind: str = "cloze", lang: str = Depends(render.lang_param), user: int = 1,
              fresh: int = 0):
    """The ACTIVE set persists: leaving mid-set (or restarting the app)
    returns the same set with a resume offer; an unstarted set is simply
    re-served — nothing regenerates until the set is completed or the
    student explicitly asks to start fresh (?fresh=1).

    Serving a new set: buffer hit = instant; a drained buffer forges now.
    If another thread is mid-forge (the page load kicks one — that race
    shipped an empty set once), WAIT for its items instead of bailing."""
    import time
    from app.engine.generators import drill_sets
    gen_kind = SERVER_KIND.get(kind)
    if gen_kind is None:
        return {"error": "unknown drill"}
    key = _active_key(gen_kind, lang, user)
    if not fresh:
        with session_scope() as s:
            active = get_state(s, key) or {}
        if active.get("items") and \
                active.get("index", 0) < len(active["items"]):
            return {"items": active["items"], "kind": kind,
                    "resume": {"index": int(active.get("index") or 0),
                               "right": int(active.get("right") or 0)}}
    items = _collect(gen_kind, lang, 10, user)
    if len(items) < 10:
        drill_sets.ensure_buffer(gen_kind, lang, user, min_items=10)
        for _ in range(60):                    # a forge takes ~30-60s
            items += _collect(gen_kind, lang, 10 - len(items), user)
            if len(items) >= 10:
                break
            time.sleep(2)
    items = items[:10]
    if items:
        with session_scope() as s:
            set_state(s, key, {"items": items, "index": 0, "right": 0})
    drill_sets.kick_refill_async(gen_kind, lang, user)
    return {"items": items, "kind": kind, "resume": None,
            "note": "" if items else
            "Couldn't forge a set — check spend caps and try again."}


def save_progress(kind: str, lang: str, user: int, index: int, right: int,
                  done: bool = False):
    gen_kind = SERVER_KIND.get(kind)
    if gen_kind is None:
        return
    key = _active_key(gen_kind, lang, user)
    with session_scope() as s:
        if done:
            set_state(s, key, {})
        else:
            active = get_state(s, key) or {}
            active["index"] = int(index or 0)
            active["right"] = int(right or 0)
            set_state(s, key, active)


@router.post("/api/drills/progress")
async def progress(req: Request):
    """The client reports after every answered item; done=True clears the
    active set so the next visit serves a fresh one."""
    b = await req.json()
    save_progress(b.get("kind", ""), languages.req_lang(b), b.get("user", 1),
                  b.get("index", 0), b.get("right", 0),
                  done=bool(b.get("done")))
    return {"ok": True}


@router.post("/api/drills/answer")
async def answer(req: Request):
    b = await req.json()
    kind, user, lang = b.get("kind"), b.get("user", 1), languages.req_lang(b)
    lex_id = b.get("target_lexeme_id")
    correct = bool(b.get("correct"))
    if lex_id:
        signal_map = {
            "cloze": ("cloze_correct", "cloze_wrong", "produce"),
            "reorder": ("reorder_correct", "reorder_wrong", "produce"),
            "stranger": ("stranger_found", "stranger_missed", "produce"),
        }
        pos, neg, channel = signal_map.get(kind, signal_map["cloze"])
        strength = 0.5 if kind == "cloze" else 1.0  # picked, not typed
        with session_scope() as s:
            evidence.post(s, user=user, language=lang, item_type="lexeme",
                          item_id=lex_id, channel=channel,
                          signal=pos if correct else neg, strength=strength,
                          activity=f"drill:{kind}",
                          context_ref=f"content:{b.get('content_id', '')}")
            from app.services import unlocks
            unlocks.check_new_unlocks(s, user, lang)
    return {"ok": True, "correct": correct}


@router.post("/api/drills/advice_answer")
async def advice_answer(req: Request):
    """Advice Line: hearing credit for the friend's words — comprehension
    was proven (or not) by the advice the student chose."""
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    correct = bool(b.get("correct"))
    with session_scope() as s:
        row = s.get(Content, b.get("content_id") or 0)
        if row is not None:
            posted = 0
            for tok in (row.envelope.get("tokens") or []):
                if posted >= 15:
                    break
                if tok.get("lexeme_id") and rulebook.is_content_word(tok):
                    evidence.post(
                        s, user=user, language=lang, item_type="lexeme",
                        item_id=tok["lexeme_id"], channel="hear",
                        signal="dictation_exact" if correct
                        else "dictation_partial",
                        strength=0.6 if correct else 0.3,
                        activity="drill:advice",
                        context_ref=f"content:{row.id}")
                    posted += 1
        from app.services import unlocks
        unlocks.check_new_unlocks(s, user, lang)
    return {"ok": True}
