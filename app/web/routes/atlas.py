"""The Atlas — the map made visible: Words · Truth · Spend · About you.
Always viewable from day one (the motivation engine is never locked).
'Demote this word' writes contrary evidence (ledger)."""
from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from app.core import estimator, evidence
from app.core.db import session_scope
from app.services import cards as cards_svc
from app.services import languages, lexicon, memories
from app.platform import language_modules, language_registry, spend
from app.services import words as words_svc
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": 'atlas',
    "title": 'Atlas',
    "emoji": '🗺',
    "href": '/atlas',
    "kind": 'core',
    "wing": 'both',
    "unlock": {},
    "home": False,
}


POSITIVE = estimator.POSITIVE_SIGNALS
NEGATIVE = {"reveal_click", "produce_fail", "cloze_wrong", "teacher_check_fail",
            "fsrs_again", "translation_fail", "stranger_missed", "game_wrong",
            "symbol_wrong", "reorder_wrong"}


@router.get("/atlas", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        lang = languages.active_language(s, 1)
        # the search box says what this language can be searched BY; the
        # placeholder used to read "kanji / word / meaning" for a Korean
        # learner, which is the same leak as the search itself had.
        hint = language_modules.hook(lang, "search_hint")
        return render.page(request, s, "atlas.html", active="atlas",
                           search_hint=hint() if hint else "word / meaning…")


def _deliberate_sets(s, user: int, lang: str) -> tuple[set, set, set]:
    """(queued, carded, black-booked) lexeme ids — the learn list."""
    queued = cards_svc.queued_item_ids(s, user, lang)
    carded = cards_svc.carded_item_ids(s, user, lang)
    booked = words_svc.black_book_ids(s, user, lang, include_struck=False)
    return queued, carded, booked


@router.get("/api/atlas/words")
def words(status: str = "", q: str = "", lang: str = Depends(render.lang_param), user: int = 1,
          limit: int = 200):
    """status filters: the ladder statuses, plus the virtual "learn" view —
    words the learner deliberately claimed (queue / flashcard / Black Book),
    as opposed to words merely encountered along the way. `q` searches the
    hoard: kanji characters match every word containing ALL of them (via
    the lexeme_kanji index); anything else matches lemma/reading/gloss."""
    q_text = (q or "").strip()[:40]
    with session_scope() as s:
        queued, carded, booked = _deliberate_sets(s, user, lang)
        learn_ids = queued | carded | booked
        ids: set[int] | None = learn_ids if status == "learn" else None
        # The language may read the query in a way core cannot — Japanese
        # takes its kanji and returns every word containing all of them.
        # None means "nothing special here", and the text search below runs.
        by_script = language_modules.hook(lang, "search_item_ids")
        match = by_script(s, lang, q_text) if by_script else None
        if match is not None:
            ids = match if ids is None else (ids & match)
        # a text query filters in Python — scan wide, cap the output instead
        rows = estimator.browse(
            s, user, lang, status="" if status == "learn" else status,
            item_ids=ids, limit=2000 if q_text else limit)
        out = []
        for ks in rows:
            if len(out) >= limit:
                break
            lx = lexicon.get(s, ks.item_id)
            if lx is None or lx.is_function_word or lx.non_study:
                continue
            gloss = lexicon.gloss(s, lx.id)
            if q_text and match is None:
                hay = f"{lx.lemma} {lx.lemma_reading} " + gloss
                if q_text.lower() not in hay.lower():
                    continue
            out.append({"lexeme_id": lx.id, "lemma": lx.lemma,
                        "reading": lx.lemma_reading, "band": lx.band,
                        "status": ks.status,
                        "queued": lx.id in queued,
                        "has_card": lx.id in carded,
                        "in_black_book": lx.id in booked,
                        "gloss": gloss})
        counts = estimator.status_counts(s, user, lang)
        counts["learn"] = len(learn_ids)
    return {"words": out, "counts": counts}


@router.get("/api/atlas/explain/{lexeme_id}")
def explain(lexeme_id: int, user: int = 1):
    with session_scope() as s:
        trail = evidence.explain(s, user, "lexeme", lexeme_id)
        lx = lexicon.get(s, lexeme_id)
        if lx:
            trail["lemma"] = lx.lemma
            trail["reading"] = lx.lemma_reading
        # plain-words rendering of beliefs
        plain = []
        for ch, b in (trail.get("beliefs") or {}).items():
            p = b["p_known"]
            word = ("almost certainly known" if p > 0.9 else
                    "probably known" if p > 0.7 else
                    "uncertain" if p > 0.4 else "probably not yet known")
            conf = ("well-tested" if b["observations"] >= 8 else
                    "lightly tested" if b["observations"] >= 3 else "barely tested")
            plain.append(f"{ch}: {word} ({conf})")
        trail["plain"] = plain
    return trail


@router.post("/api/atlas/demote")
async def demote(req: Request):
    """'You overestimate me' — one button, contrary evidence."""
    b = await req.json()
    lang = languages.req_lang(b)
    with session_scope() as s:
        evidence.post(s, user=b.get("user", 1), language=lang,
                      item_type="lexeme", item_id=b["lexeme_id"],
                      channel=language_registry.channel(lang), signal="demote",
                      activity="atlas")
    return {"ok": True}


@router.get("/api/atlas/truth")
def truth(lang: str = Depends(render.lang_param), user: int = 1):
    """Calibration: per band, mean predicted P(known) vs observed positive
    rate over recent behavioral evidence. Shown even when unflattering."""
    with session_scope() as s:
        total_ev = evidence.total_count(s, user, lang)
        if total_ev < 60:
            return {"calibrating": True,
                    "note": "calibrating — come back in a week"}
        bands = {}
        rows = evidence.for_item_type(s, user, lang, "lexeme")
        lex_band: dict[int, int] = {}
        for ev in rows:
            if ev.item_id not in lex_band:
                lx = lexicon.get(s, ev.item_id)
                lex_band[ev.item_id] = lx.band if lx else 3
            band = lex_band[ev.item_id]
            slot = bands.setdefault(band, {"pos": 0, "neg": 0, "p_sum": 0.0,
                                           "p_n": 0})
            if ev.signal in POSITIVE:
                slot["pos"] += 1
            elif ev.signal in NEGATIVE:
                slot["neg"] += 1
        ks_rows = estimator.states(s, user, lang)
        for ks in ks_rows:
            band = lex_band.get(ks.item_id)
            if band is None:
                lx = lexicon.get(s, ks.item_id)
                band = lx.band if lx else 3
            slot = bands.setdefault(band, {"pos": 0, "neg": 0, "p_sum": 0.0,
                                           "p_n": 0})
            slot["p_sum"] += estimator.p_known(ks.alpha, ks.beta)
            slot["p_n"] += 1
    out = []
    defect = False
    for band in sorted(bands):
        b = bands[band]
        obs_n = b["pos"] + b["neg"]
        if obs_n < 5 or b["p_n"] == 0:
            out.append({"band": band, "unmeasured": True})
            continue
        predicted = b["p_sum"] / b["p_n"]
        observed = b["pos"] / obs_n
        gap = abs(predicted - observed)
        if gap > 0.25:
            defect = True
        out.append({"band": band, "predicted": round(predicted, 2),
                    "observed": round(observed, 2), "n": obs_n,
                    "gap": round(gap, 2)})
    return {"calibrating": False, "bands": out, "defect": defect}


@router.get("/api/atlas/spend")
def spend_tab():
    return spend.summary()


@router.get("/api/atlas/about")
def about(lang: str = Depends(render.lang_param), user: int = 1):
    """Both living documents: interests & facts, and the learning profile
    (the deep, living version of a level review). LLM-maintained every few
    chat turns, user-editable here."""
    with session_scope() as s:
        f = memories.get_facts(s, user, lang)
        p = memories.get_profile(s, user, lang)
        g = memories.get_grades(s, user, lang)
    return {"facts": f["text"], "updated": f["updated"],
            "profile": p["text"], "profile_updated": p["updated"],
            "grades": g["grades"], "graded_at": g["graded_at"]}


@router.post("/api/atlas/about")
async def save_about(req: Request):
    b = await req.json()
    with session_scope() as s:
        memories.set_facts_text(s, b.get("user", 1), languages.req_lang(b),
                                b.get("text", ""))
    return {"ok": True}


@router.post("/api/atlas/profile")
async def save_profile(req: Request):
    b = await req.json()
    with session_scope() as s:
        memories.set_profile_text(s, b.get("user", 1), languages.req_lang(b),
                                  b.get("text", ""))
    return {"ok": True}
