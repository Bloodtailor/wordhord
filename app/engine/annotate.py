"""Local-first annotation: tokenize locally (localtok), match every token
against the database (a read-only mirror of identity steps 1–2), then make
ONE small LLM call covering only the tokens the database has never seen.
Zero LLM calls when everything matches — annotation gets faster as the
hoard grows. Returns None when no local tokenizer exists for the language,
so callers fall back to the full LLM annotation path.

Lock hygiene as everywhere: the DB session closes before the LLM runs.
"""
from __future__ import annotations

from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.platform import language_registry
from app.core.db import session_scope
from app.core.models import Lexeme, Sense, SurfaceMap
from app.engine import envelope as eng_envelope
from app.engine import localtok, prompts
from app.engine.identity import _find_lexeme, normalize_pos
from app.engine.rulebook import is_punct_token

Llm = Callable[[list[dict]], str]  # messages -> raw JSON text


def available(language: str) -> bool:
    return localtok.available(language)


# ---------------------------------------------------------------- matching

def _pick_sense(s: OrmSession, row: SurfaceMap | None, lx: Lexeme) -> Sense | None:
    if row is not None and row.sense_id:
        sense = s.get(Sense, row.sense_id)
        if sense is not None:
            return sense
    return s.execute(select(Sense).where(Sense.lexeme == lx.id)
                     .order_by(Sense.occurrences.desc(), Sense.id)
                     ).scalars().first()


def _fill_from_db(s: OrmSession, tok: dict, lx: Lexeme,
                  row: SurfaceMap | None = None) -> bool:
    """Stamp the DB's columns onto the token. A lexeme without a glossed
    sense can't be annotated locally — send it to the gap call instead."""
    sense = _pick_sense(s, row, lx)
    if sense is None or not sense.gloss_native:
        return False
    tok["lemma"] = lx.lemma
    tok["lemma_reading"] = lx.lemma_reading or tok.get("lemma_reading", "")
    if not tok.get("pos"):
        tok["pos"] = lx.pos_class
    if not tok.get("reading"):
        tok["reading"] = (row.reading if row else "") or tok["surface"]
    tok["gloss_en"] = sense.gloss_native
    tok["band"] = lx.band
    if lx.is_function_word:
        tok["function_word"] = True
    if lx.non_study:
        tok["non_study"] = True
    return True


def match_token(s: OrmSession, language: str, tok: dict) -> bool:
    """Read-only identity steps 1–2. True = the token is fully annotated
    (from the DB, or needs nothing); False = stranger, goes to the LLM."""
    if is_punct_token(tok) or (tok.get("pos") or "").lower() == "foreign":
        return True
    surface, reading = tok["surface"], tok.get("reading", "")
    declared = tok.get("lemma") or ""
    caseless = bool(language_registry.features(language).get("learner_knows_script"))

    def rows_for(surf: str, read: str) -> list[SurfaceMap]:
        return s.execute(select(SurfaceMap).where(
            SurfaceMap.language == language, SurfaceMap.surface == surf,
            SurfaceMap.reading == read)).scalars().all()

    rows = rows_for(surface, reading)
    if not rows and caseless and surface.lower() != surface:
        rows = rows_for(surface.lower(), reading.lower())
    picked: list[tuple[SurfaceMap, Lexeme]] = []
    for row in rows:
        lx = s.get(Lexeme, row.lexeme_id)
        if lx is None:
            continue
        if declared and not (lx.lemma == declared
                             or declared in (lx.spellings or [])):
            continue  # candidate disagreeing with the analyzer's lemma
        picked.append((row, lx))
    # only an unambiguous pick counts — homograph doubt goes to the LLM
    if len({lx.id for _, lx in picked}) == 1:
        row, lx = picked[0]
        if _fill_from_db(s, tok, lx, row):
            return True
    # step 2: known lexeme, new surface form (memoized at store time)
    if declared:
        lx = _find_lexeme(s, language, declared,
                          normalize_pos(tok.get("pos", "")),
                          tok.get("lemma_reading", ""))
        if lx is not None and _fill_from_db(s, tok, lx):
            return True
    return False


# ---------------------------------------------------------------- gap call

def _default_llm(messages: list[dict]) -> str:
    from app.platform import providers
    return providers.deepseek_chat(messages, json_mode=True, temperature=0.2,
                                   max_tokens=6000)["text"]


# a gap GROUP is every occurrence of one unknown form: (text_idx, [tokens])
Gap = tuple[int, list[dict]]


def _group_gaps(gaps: list[tuple[int, dict]]) -> list[Gap]:
    """Repeated unknown forms get ONE prompt line; columns fan back out."""
    groups: dict[tuple, Gap] = {}
    for ti, tok in gaps:
        key = (tok["surface"], tok.get("reading", ""), tok.get("lemma", ""),
               tok.get("pos", ""))
        groups.setdefault(key, (ti, []))[1].append(tok)
    return list(groups.values())


def _gap_prompt(texts: list[str], groups: list[Gap], language: str) -> str:
    numbered = "\n".join(f"TEXT {i}: {t}" for i, t in enumerate(texts))
    lines = []
    for gi, (ti, toks) in enumerate(groups):
        tok = toks[0]
        hint = ""
        if tok.get("lemma"):
            hint = (f" (analyzer guess: reading={tok.get('reading', '')}, "
                    f"lemma={tok['lemma']}, pos={tok.get('pos', '')})")
        lines.append(f"{gi}. 「{tok['surface']}」 in TEXT {ti}{hint}")
    return prompts.load(language, "annotate_gaps",
                        TEXTS=numbered, GAP_TOKENS="\n".join(lines))


def _apply_gap_columns(groups: list[Gap], data: dict) -> dict[int, list]:
    """Merge LLM columns into gap tokens; returns grammar points by text."""
    for item in data.get("tokens", []) or []:
        gi = item.get("i")
        if not isinstance(gi, int) or not 0 <= gi < len(groups):
            continue
        for tok in groups[gi][1]:
            for k in ("reading", "lemma", "lemma_reading", "pos", "gloss_en",
                      "sense_hint"):
                if item.get(k):
                    tok[k] = item[k]
            if "function_word" in item:
                tok["function_word"] = bool(item["function_word"])
            if item.get("band") is not None:
                try:
                    tok["band"] = max(1, min(5, int(item["band"])))
                except (TypeError, ValueError):
                    pass
    grammar: dict[int, list] = {}
    for gp in data.get("grammar_points", []) or []:
        ti = gp.get("text")
        if isinstance(ti, int) and gp.get("id"):
            grammar.setdefault(ti, []).append(
                {"id": gp["id"], "surface_span": gp.get("surface_span", "")})
    return grammar


GAP_CHUNK = 32   # groups per LLM call — MEASURED ~90 output tokens per group
                 # (deepseek spells out every JSON field), so 32 stays well
                 # under the 6000-token reply budget; one oversized call
                 # truncates and fails EVERY token (a fresh DB annotating a
                 # whole chapter is 150+ groups)


def _annotate_gap_chunk(texts: list[str], groups: list[Gap], language: str,
                        llm: Llm, max_retries: int = 2) -> dict[int, list]:
    prompt = _gap_prompt(texts, groups, language)
    grammar: dict[int, list] = {}
    feedback = None
    for _attempt in range(max_retries + 1):
        messages = [{"role": "user", "content": prompt}]
        if feedback:
            messages.append({"role": "user", "content": feedback})
        try:
            data = eng_envelope.parse_llm_json(llm(messages))
        except Exception:
            feedback = ("Your previous reply was not valid JSON. "
                        "Return ONLY the JSON object.")
            continue
        grammar = _apply_gap_columns(groups, data)
        missing = [
            f"listed token {gi} 「{toks[0]['surface']}」 still lacks {f}"
            for gi, (_ti, toks) in enumerate(groups)
            for f in eng_envelope.REQUIRED_TOKEN_FIELDS if not toks[0].get(f)]
        if not missing:
            break
        feedback = ("Some listed tokens are still unannotated — return the "
                    "corrected full JSON: " + "; ".join(missing[:8]))
    return grammar


def _annotate_gaps(texts: list[str], gaps: list[tuple[int, dict]],
                   language: str, llm: Llm | None,
                   max_retries: int = 2) -> dict[int, list]:
    llm = llm or _default_llm
    groups = _group_gaps(gaps)
    grammar: dict[int, list] = {}
    seen_gp: set[tuple] = set()
    for start in range(0, len(groups), GAP_CHUNK):
        part = _annotate_gap_chunk(texts, groups[start:start + GAP_CHUNK],
                                   language, llm, max_retries)
        # every chunk sees the full texts, so grammar points can repeat
        for ti, gps in part.items():
            for gp in gps:
                key = (ti, gp.get("id"))
                if key not in seen_gp:
                    seen_gp.add(key)
                    grammar.setdefault(ti, []).append(gp)
    return grammar


# --------------------------------------------------------------- orchestrate

def annotate_texts(texts: list[str], language: str, *,
                   llm: Llm | None = None) -> list[dict | None] | None:
    """Envelope per text (None for a text whose envelope won't validate),
    or None overall when the language has no local tokenizer."""
    if not localtok.available(language):
        return None
    if not texts:
        return []
    token_lists: list[list[dict]] = []
    for t in texts:
        toks = localtok.tokenize(t, language)
        if not toks:
            return None
        token_lists.append(toks)

    gaps: list[tuple[int, dict]] = []
    with session_scope() as s:
        for ti, toks in enumerate(token_lists):
            for tok in toks:
                if not match_token(s, language, tok):
                    gaps.append((ti, tok))
    grammar = _annotate_gaps(texts, gaps, language, llm) if gaps else {}

    out: list[dict | None] = []
    for ti, (text, toks) in enumerate(zip(texts, token_lists)):
        env = {"text": text, "tokens": toks,
               "grammar_points": grammar.get(ti, []),
               "meta": {"language": language, "annotator": "local"}}
        problems = eng_envelope.validate(env, language)
        out.append(eng_envelope.canonicalize(env, language)
                   if not problems else None)
    return out


def annotate_text(text: str, language: str, *,
                  llm: Llm | None = None) -> dict | None:
    envs = annotate_texts([text], language, llm=llm)
    return envs[0] if envs else None
