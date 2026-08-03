"""Identity, matching & deduplication — the 200-word-passage problem
(doc 03 §5). Steps: 0 disambiguation-at-generation (tokens arrive declared),
1 surface_map memo hit, 2 known-lexeme-new-form, 3 guarded creation with
near-miss arbitration. Every adjudication lands in the database, so each
judgment happens once — then it's an index lookup.

LLM proposes; the database disposes.
"""
from __future__ import annotations

import json
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.models import (GrammarPoint, Kanji, Lexeme, LexemeKanji, Sense,
                             SurfaceMap)
from app.engine.tokens import is_punct_token
from app.engine import rulebook

POS_MAP = {
    "verb": "verb", "v": "verb", "noun": "noun", "n": "noun",
    "adjective": "adjective", "adj": "adjective", "i-adjective": "adjective",
    "na-adjective": "adjective", "adverb": "adverb", "adv": "adverb",
    "particle": "particle", "auxiliary": "auxiliary", "aux": "auxiliary",
    "copula": "auxiliary", "conjunction": "conjunction",
    "pronoun": "pronoun", "interjection": "interjection",
    "proper_noun": "proper_noun", "propn": "proper_noun", "name": "proper_noun",
    "counter": "counter", "number": "number", "numeral": "number",
    "prefix": "affix", "suffix": "affix", "expression": "expression",
}

Arbiter = Callable[[str, dict], dict]


def normalize_pos(pos: str) -> str:
    return POS_MAP.get((pos or "").lower(), "other")


def default_arbiter(kind: str, payload: dict) -> dict:
    """The IN-SESSION arbiter is heuristic-only (no network): LLM calls must
    never run inside an open write transaction (lock hygiene). Conservative
    verdicts: senses accrete (auto-merge later per ledger), near-misses split
    flagged-unverified. llm_arbiter (below) serves offline/batch contexts."""
    return {"verdict": "split" if kind != "sense_match" else "new",
            "note": "heuristic default — offline LLM arbitration may revise"}


def llm_arbiter(kind: str, payload: dict) -> dict:
    """One-time LLM adjudication (memoized by its effect on the database).
    Use ONLY outside DB sessions (scheduler/batch paths)."""
    from app.platform import providers
    prompts = {
        "reading_variant": (
            "Two Japanese dictionary entries share lemma and part of speech but "
            "differ in reading. Are they ONE word with variant readings (like "
            "行く いく/ゆく) or TWO different words (homographs, like 辛い からい "
            "'spicy' vs つらい 'painful')? Reply JSON: "
            '{"verdict":"merge"|"split","note":"..."}'),
        "spelling_variant": (
            "Two Japanese entries share reading and part of speech but differ in "
            "spelling. Are they spelling variants of ONE word (わかる/分かる) or "
            "different words that happen to share a reading? Reply JSON: "
            '{"verdict":"merge"|"split","note":"..."}'),
        "sense_match": (
            "A Japanese word appeared with a contextual gloss. Decide whether it "
            "matches one of the word's known senses or is a NEW sense. Reply "
            'JSON: {"verdict":"match"|"new","sense_index":<int or null>,'
            '"note":"..."}'),
    }
    try:
        res = providers.deepseek_chat(
            [{"role": "system", "content": prompts[kind]},
             {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            json_mode=True, temperature=0.0, max_tokens=200)
        return json.loads(res["text"])
    except Exception:
        return {"verdict": "split" if kind != "sense_match" else "new",
                "note": "arbiter unavailable — conservative default, unverified"}


def _find_lexeme(s: OrmSession, language: str, lemma: str, pos: str,
                 lemma_reading: str) -> Lexeme | None:
    # Direct identity hit, or a variant-reading / spelling-variant hit.
    lx = s.execute(select(Lexeme).where(
        Lexeme.language == language, Lexeme.lemma == lemma,
        Lexeme.pos_class == pos, Lexeme.lemma_reading == lemma_reading,
    )).scalars().first()
    if lx:
        return lx
    for cand in s.execute(select(Lexeme).where(
            Lexeme.language == language, Lexeme.lemma == lemma,
            Lexeme.pos_class == pos)).scalars():
        if lemma_reading in (cand.variant_readings or []):
            return cand
    for cand in s.execute(select(Lexeme).where(
            Lexeme.language == language, Lexeme.pos_class == pos,
            Lexeme.lemma_reading == lemma_reading)).scalars():
        if lemma in (cand.spellings or []):
            return cand
    return None


def _near_miss_create(s: OrmSession, language: str, tok: dict, pos: str,
                      arbiter: Arbiter) -> Lexeme:
    lemma = tok["lemma"]
    reading = tok.get("lemma_reading", "")
    # Near-miss A: same lemma+pos, different reading → merge (variant) or split.
    a = s.execute(select(Lexeme).where(
        Lexeme.language == language, Lexeme.lemma == lemma,
        Lexeme.pos_class == pos)).scalars().first()
    if a is not None:
        verdict = arbiter("reading_variant", {
            "lemma": lemma, "pos": pos,
            "reading_existing": a.lemma_reading, "reading_new": reading,
            "gloss_existing": _first_gloss(s, a), "gloss_new": tok.get("gloss_en")})
        if verdict.get("verdict") == "merge":
            if reading and reading not in (a.variant_readings or []):
                a.variant_readings = (a.variant_readings or []) + [reading]
            return a
        return _insert_lexeme(s, language, tok, pos,
                              homograph_index=_next_homograph(s, language, lemma, pos))
    # Near-miss B: same reading+pos, different spelling → spelling variant?
    b = s.execute(select(Lexeme).where(
        Lexeme.language == language, Lexeme.lemma_reading == reading,
        Lexeme.pos_class == pos)).scalars().first() if reading else None
    if b is not None and b.lemma != lemma:
        verdict = arbiter("spelling_variant", {
            "reading": reading, "pos": pos, "spelling_existing": b.lemma,
            "spelling_new": lemma, "gloss_existing": _first_gloss(s, b),
            "gloss_new": tok.get("gloss_en")})
        if verdict.get("verdict") == "merge":
            if lemma not in (b.spellings or []):
                b.spellings = (b.spellings or []) + [lemma]
            return b
    return _insert_lexeme(s, language, tok, pos)


def _next_homograph(s: OrmSession, language: str, lemma: str, pos: str) -> int:
    rows = s.execute(select(Lexeme.homograph_index).where(
        Lexeme.language == language, Lexeme.lemma == lemma,
        Lexeme.pos_class == pos)).scalars().all()
    return (max(rows) + 1) if rows else 0


def _insert_lexeme(s: OrmSession, language: str, tok: dict, pos: str,
                   homograph_index: int = 0) -> Lexeme:
    lx = Lexeme(
        language=language, lemma=tok["lemma"],
        lemma_reading=tok.get("lemma_reading", ""), pos_class=pos,
        homograph_index=homograph_index,
        is_function_word=bool(tok.get("function_word")),
        non_study=bool(tok.get("non_study")),
        band=int(tok.get("band") or 3),
        spellings=[tok["lemma"]],
        verified_status="unverified")
    s.add(lx)
    s.flush()
    if HAS_KANJI_CACHE.search(tok["lemma"]):
        _register_kanji(s, lx)
    return lx


HAS_KANJI_CACHE = rulebook.HAS_KANJI


def _register_kanji(s: OrmSession, lx: Lexeme):
    for pos_i, ch in enumerate(lx.lemma):
        if rulebook.HAS_KANJI.match(ch):
            k = s.execute(select(Kanji).where(Kanji.char == ch)).scalars().first()
            if k is None:
                s.add(Kanji(char=ch))
            s.add(LexemeKanji(lexeme=lx.id, char=ch, position=pos_i))


def _first_gloss(s: OrmSession, lx: Lexeme) -> str:
    sense = s.execute(select(Sense).where(Sense.lexeme == lx.id)
                      .order_by(Sense.id)).scalars().first()
    return sense.gloss_native if sense else ""


def _resolve_sense(s: OrmSession, lx: Lexeme, tok: dict,
                   arbiter: Arbiter, context_ref: str = "") -> Sense:
    gloss = (tok.get("gloss_en") or "").strip()
    senses = s.execute(select(Sense).where(Sense.lexeme == lx.id)
                       .order_by(Sense.id)).scalars().all()
    if not senses:
        sense = Sense(lexeme=lx.id, gloss_native=gloss,
                      first_context_ref=context_ref)
        s.add(sense)
        s.flush()
        return sense
    norm = gloss.lower().strip(" .")
    for sense in senses:  # cheap-first: string containment either way
        g = sense.gloss_native.lower().strip(" .")
        if norm == g or (len(norm) > 3 and (norm in g or g in norm)):
            return sense
    # Memoized collocation-pattern hit? (電話をかける judged once, ever)
    hint = tok.get("sense_hint") or ""
    for sense in senses:
        if hint and hint in (sense.collocation_patterns or []):
            return sense
    verdict = arbiter("sense_match", {
        "lemma": lx.lemma, "reading": lx.lemma_reading, "gloss_new": gloss,
        "senses": [se.gloss_native for se in senses]})
    if verdict.get("verdict") == "match" and \
            verdict.get("sense_index") is not None and \
            0 <= int(verdict["sense_index"]) < len(senses):
        chosen = senses[int(verdict["sense_index"])]
        if hint and hint not in (chosen.collocation_patterns or []):
            chosen.collocation_patterns = (chosen.collocation_patterns or []) + [hint]
        return chosen
    sense = Sense(lexeme=lx.id, gloss_native=gloss, first_context_ref=context_ref,
                  collocation_patterns=[hint] if hint else [])
    s.add(sense)
    s.flush()
    tok["new_sense"] = True  # a known word in a new sense IS the +1 item
    return sense


def resolve_token(s: OrmSession, language: str, tok: dict,
                  arbiter: Arbiter | None = None, count: bool = False,
                  context_ref: str = "") -> int | None:
    """Steps 0–3 for one token. Attaches tok['lexeme_id']/tok['sense_id'];
    returns the lexeme id (None for punctuation)."""
    if is_punct_token(tok) or (tok.get("pos") or "").lower() == "foreign":
        return None  # punctuation and learner-mixed foreign words: no lexeme
    arbiter = arbiter or default_arbiter
    surface, reading = tok["surface"], tok.get("reading", "")
    declared_lemma = tok.get("lemma", surface)
    pos = normalize_pos(tok.get("pos", ""))

    # Step 1 — memo hit (many-to-many: the declared lemma selects among the
    # verified candidate set; a candidate whose lemma disagrees is NOT taken —
    # that's how the second ひく (引く after 弾く) creates its own row).
    rows = s.execute(select(SurfaceMap).where(
        SurfaceMap.language == language, SurfaceMap.surface == surface,
        SurfaceMap.reading == reading)).scalars().all()
    chosen: SurfaceMap | None = None
    for row in rows:
        lx = s.get(Lexeme, row.lexeme_id)
        if lx and (lx.lemma == declared_lemma
                   or declared_lemma in (lx.spellings or [])
                   or not declared_lemma):
            chosen = row
            break
    if chosen is not None:
        lx = s.get(Lexeme, chosen.lexeme_id)
        if lx:
            if count:
                chosen.occurrences += 1
                lx.occurrences += 1
            sense = _resolve_sense(s, lx, tok, arbiter, context_ref)
            if count:
                sense.occurrences += 1
            tok["lexeme_id"], tok["sense_id"] = lx.id, sense.id
            return lx.id

    # Step 2 — known lexeme, new form.
    lx = _find_lexeme(s, language, declared_lemma, pos,
                      tok.get("lemma_reading", ""))
    # Step 3 — creation, guarded by near-miss adjudication.
    if lx is None:
        lx = _near_miss_create(s, language, tok, pos, arbiter)
    s.add(SurfaceMap(language=language, surface=surface, reading=reading,
                     lexeme_id=lx.id, occurrences=1 if count else 0))
    if count:
        lx.occurrences += 1
    sense = _resolve_sense(s, lx, tok, arbiter, context_ref)
    if count:
        sense.occurrences += 1
    tok["lexeme_id"], tok["sense_id"] = lx.id, sense.id
    return lx.id


def resolve_envelope(s: OrmSession, env: dict, language: str,
                     arbiter: Arbiter | None = None, count: bool = False,
                     context_ref: str = "") -> dict:
    """Run every token through steps 0–3; register suru-verb MWEs and
    grammar points. count=True increments corpus counters (store-time)."""
    tokens = env.get("tokens", [])
    for tok in tokens:
        resolve_token(s, language, tok, arbiter, count, context_ref)
    for i, j in rulebook.suru_verb_mwe(tokens):
        _register_mwe(s, language, tokens[i], tokens[j], arbiter, count)
    for gp in env.get("grammar_points", []):
        _ensure_grammar(s, language, gp)
    return env


def _register_mwe(s: OrmSession, language: str, noun_tok: dict, suru_tok: dict,
                  arbiter: Arbiter | None, count: bool):
    lemma = noun_tok["lemma"] + "する"
    reading = (noun_tok.get("lemma_reading", "") or "") + "する"
    lx = s.execute(select(Lexeme).where(
        Lexeme.language == language, Lexeme.lemma == lemma,
        Lexeme.pos_class == "verb", Lexeme.lemma_reading == reading,
    )).scalars().first()
    if lx is None:
        components = [x for x in (noun_tok.get("lexeme_id"),
                                  suru_tok.get("lexeme_id")) if x]
        lx = Lexeme(language=language, lemma=lemma, lemma_reading=reading,
                    pos_class="verb", mwe=True, mwe_components=components,
                    band=int(noun_tok.get("band") or 3),
                    spellings=[lemma], verified_status="unverified")
        s.add(lx)
        s.flush()
        if HAS_KANJI_CACHE.search(lemma):
            _register_kanji(s, lx)  # MWEs join Kanji Genesis like any word
    if count:
        lx.occurrences += 1
    noun_tok["mwe_lexeme_id"] = suru_tok["mwe_lexeme_id"] = lx.id


def ensure_grammar(s: OrmSession, language: str, canonical_id: str, *,
                   display_name: str = "", pattern: str = "",
                   register_tags: list | None = None) -> GrammarPoint:
    """Find-or-create one grammar point. Identity is
    (language, canonical_id) and it is decided here — the Eavesdropper's
    decoder used to make its own rows, which is how two ids for one point
    become possible."""
    row = s.execute(select(GrammarPoint).where(
        GrammarPoint.language == language,
        GrammarPoint.canonical_id == canonical_id)).scalars().first()
    if row is None:
        row = GrammarPoint(language=language, canonical_id=canonical_id,
                           display_name=display_name or canonical_id,
                           pattern=pattern,
                           register_tags=register_tags or [])
        s.add(row)
        s.flush()
    return row


def _ensure_grammar(s: OrmSession, language: str, gp: dict) -> GrammarPoint:
    row = ensure_grammar(s, language, gp["id"],
                         display_name=gp.get("name", gp["id"]),
                         pattern=gp.get("surface_span", ""))
    gp["grammar_id"] = row.id
    return row
