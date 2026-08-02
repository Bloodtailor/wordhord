"""The Atlas — the map made visible: Words · Truth · Spend · About you.
Always viewable from day one (the motivation engine is never locked).
'Demote this word' writes contrary evidence (ledger)."""
from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select

from app.core import estimator, evidence
from app.core.db import session_scope
from app.core.models import Evidence, KnowledgeState, Lexeme, Sense
from app.services import languages, memories, spend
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
        return render.page(request, s, "atlas.html", active="atlas")


def _deliberate_sets(s, user: int, lang: str) -> tuple[set, set, set]:
    """(queued, carded, black-booked) lexeme ids — the learn list."""
    from app.core.models import BlackBook, Card, Queue
    queued = set(s.execute(select(Queue.lexeme).where(
        Queue.user == user, Queue.language == lang,
        Queue.consumed == False)).scalars())  # noqa: E712
    carded = set(s.execute(select(Card.item_id).where(
        Card.user == user, Card.language == lang,
        Card.item_type == "lexeme",
        Card.suspended == False)).scalars())  # noqa: E712
    booked = set(s.execute(select(BlackBook.lexeme).where(
        BlackBook.user == user, BlackBook.language == lang,
        BlackBook.struck_ts.is_(None))).scalars())
    return queued, carded, booked


@router.get("/api/atlas/words")
def words(status: str = "", q: str = "", lang: str = Depends(render.lang_param), user: int = 1,
          limit: int = 200):
    """status filters: the ladder statuses, plus the virtual "learn" view —
    words the learner deliberately claimed (queue / flashcard / Black Book),
    as opposed to words merely encountered along the way. `q` searches the
    hoard: kanji characters match every word containing ALL of them (via
    the lexeme_kanji index); anything else matches lemma/reading/gloss."""
    from app.core.models import LexemeKanji
    from app.engine.rulebook import HAS_KANJI
    q_text = (q or "").strip()[:40]
    kanji_q = [ch for ch in q_text if HAS_KANJI.match(ch)]
    with session_scope() as s:
        queued, carded, booked = _deliberate_sets(s, user, lang)
        learn_ids = queued | carded | booked
        qy = select(KnowledgeState).where(
            KnowledgeState.user == user, KnowledgeState.language == lang,
            KnowledgeState.item_type == "lexeme",
            KnowledgeState.channel == estimator.OVERALL)
        if status == "learn":
            qy = qy.where(KnowledgeState.item_id.in_(learn_ids or {-1}))
        elif status:
            qy = qy.where(KnowledgeState.status == status)
        if kanji_q:
            match_ids: set[int] | None = None
            for ch in kanji_q:
                ids = set(s.execute(select(LexemeKanji.lexeme).where(
                    LexemeKanji.char == ch)).scalars())
                match_ids = ids if match_ids is None else (match_ids & ids)
            qy = qy.where(KnowledgeState.item_id.in_(match_ids or {-1}))
        # a text query filters in Python — scan wide, cap the output instead
        rows = s.execute(qy.order_by(KnowledgeState.last_seen.desc())
                         .limit(2000 if q_text else limit)).scalars().all()
        out = []
        for ks in rows:
            if len(out) >= limit:
                break
            lx = s.get(Lexeme, ks.item_id)
            if lx is None or lx.is_function_word or lx.non_study:
                continue
            sense = s.execute(select(Sense).where(Sense.lexeme == lx.id)
                              .order_by(Sense.id)).scalars().first()
            if q_text and not kanji_q:
                hay = f"{lx.lemma} {lx.lemma_reading} " + \
                    (sense.gloss_native if sense else "")
                if q_text.lower() not in hay.lower():
                    continue
            out.append({"lexeme_id": lx.id, "lemma": lx.lemma,
                        "reading": lx.lemma_reading, "band": lx.band,
                        "status": ks.status,
                        "queued": lx.id in queued,
                        "has_card": lx.id in carded,
                        "in_black_book": lx.id in booked,
                        "gloss": sense.gloss_native if sense else ""})
        counts = dict(s.execute(
            select(KnowledgeState.status, func.count()).where(
                KnowledgeState.user == user, KnowledgeState.language == lang,
                KnowledgeState.item_type == "lexeme",
                KnowledgeState.channel == estimator.OVERALL)
            .group_by(KnowledgeState.status)).all())
        counts["learn"] = len(learn_ids)
    return {"words": out, "counts": counts}


@router.get("/api/atlas/explain/{lexeme_id}")
def explain(lexeme_id: int, user: int = 1):
    with session_scope() as s:
        trail = evidence.explain(s, user, "lexeme", lexeme_id)
        lx = s.get(Lexeme, lexeme_id)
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
    with session_scope() as s:
        evidence.post(s, user=b.get("user", 1), language=languages.req_lang(b),
                      item_type="lexeme", item_id=b["lexeme_id"],
                      channel="read_kanji_ctx", signal="demote",
                      activity="atlas")
    return {"ok": True}


@router.get("/api/atlas/truth")
def truth(lang: str = Depends(render.lang_param), user: int = 1):
    """Calibration: per band, mean predicted P(known) vs observed positive
    rate over recent behavioral evidence. Shown even when unflattering."""
    with session_scope() as s:
        total_ev = s.execute(select(func.count()).select_from(Evidence).where(
            Evidence.user == user, Evidence.language == lang)).scalar() or 0
        if total_ev < 60:
            return {"calibrating": True,
                    "note": "calibrating — come back in a week"}
        bands = {}
        rows = s.execute(select(Evidence).where(
            Evidence.user == user, Evidence.language == lang,
            Evidence.item_type == "lexeme")).scalars().all()
        lex_band: dict[int, int] = {}
        for ev in rows:
            if ev.item_id not in lex_band:
                lx = s.get(Lexeme, ev.item_id)
                lex_band[ev.item_id] = lx.band if lx else 3
            band = lex_band[ev.item_id]
            slot = bands.setdefault(band, {"pos": 0, "neg": 0, "p_sum": 0.0,
                                           "p_n": 0})
            if ev.signal in POSITIVE:
                slot["pos"] += 1
            elif ev.signal in NEGATIVE:
                slot["neg"] += 1
        ks_rows = s.execute(select(KnowledgeState).where(
            KnowledgeState.user == user, KnowledgeState.language == lang,
            KnowledgeState.item_type == "lexeme",
            KnowledgeState.channel == estimator.OVERALL)).scalars().all()
        for ks in ks_rows:
            band = lex_band.get(ks.item_id)
            if band is None:
                lx = s.get(Lexeme, ks.item_id)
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
