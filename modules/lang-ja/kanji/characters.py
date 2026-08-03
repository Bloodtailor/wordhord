"""Kanji characters: the generate-once data and the mnemonic story.

Readings, core meanings, the top-level component split, and a story woven
only from ratified component names. One batched LLM call covers every
missing character; `split_version = 0` marks legacy flat rows, which
regenerate on next touch.

Splits are LLM judgment; the *mechanism* is what is guaranteed.
"""
from __future__ import annotations

from sqlalchemy import func, select

from app.core.db import session_scope
from app.engine import envelope as eng_envelope

from ..models import Component, Kanji, LexemeKanji
from ..rulebook import HAS_KANJI
from ._llm import Llm, default_llm
from .components import _ratified_names, ensure_component_card


def kanji_chars(text: str) -> list[str]:
    seen: set[str] = set()
    return [c for c in text if HAS_KANJI.match(c)
            and not (c in seen or seen.add(c))]


def char_counts(s, lang: str, lexeme_ids) -> dict[str, int]:
    """How often each kanji turns up across the learner's words.

    `lexeme_kanji` is this module's own table, but *which* words belong to
    the language is the spine's answer — so the filter arrives as a set of
    ids from `services/lexicon.ids_for` instead of the join onto `Lexeme`
    this used to write by hand. `lang` is carried for the reader's sake:
    the ids already encode it.
    """
    ids = list(lexeme_ids)
    if not ids:
        return {}
    return dict(s.execute(
        select(LexemeKanji.char, func.count())
        .where(LexemeKanji.lexeme.in_(ids))
        .group_by(LexemeKanji.char)).all())


def _complete(k: Kanji | None) -> bool:
    # split_version 0 = legacy flat component list (every nesting level in
    # one row, and a story woven from all of it) — regenerate on next touch
    return bool(k and k.core_meanings and k.components and
                (k.kun_readings or k.on_readings) and k.story and
                k.split_version >= 1)


def ensure_kanji_data(chars: list[str], lang: str, user: int = 1,
                      llm: Llm | None = None) -> dict[str, dict]:
    """Generate-once per character: readings, meanings, components (with
    ORIGINAL name candidates — never textbook names), the mnemonic story.
    One batched LLM call covers every missing character; existing ratified
    component names are fed in so new stories use the student's words."""
    chars = [c for c in chars if HAS_KANJI.match(c)][:12]
    if not chars:
        return {}
    with session_scope() as s:
        rows = {k.char: k for k in s.execute(select(Kanji).where(
            Kanji.char.in_(chars))).scalars()}
        missing = [c for c in chars if not _complete(rows.get(c))]
        names = _ratified_names(s)
    if missing:
        name_note = "; ".join(f"{g}={n}" for g, n in names.items())
        try:
            raw = (llm or default_llm)([{"role": "user", "content":
                "Break down each kanji below for a learner. Components are "
                "ONLY the immediate top-level split — the 2-3 LARGEST pieces "
                "the character visually divides into (e.g. 深 = 氵 + 罙). "
                "NEVER list the pieces of a piece; those are reached by "
                "taking the piece itself apart later. For each component, "
                "invent 2 ORIGINAL vivid names — never existing "
                "textbook/Heisig names. "
                + (f"The student has already named some components — use "
                   f"their names VERBATIM in stories: {name_note}. "
                   if name_note else "")
                + "The story is a 1-2 line mnemonic image built ONLY from "
                "those top-level component names (one image per component, "
                "short and clean), tying them to the kanji's meaning.\n"
                "KANJI: " + " ".join(missing) + "\n"
                'Reply ONLY JSON: {"kanji": [{"char": "...", '
                '"meanings": ["<2-3 core meanings, EN>"], '
                '"kun": ["<kun readings in hiragana, may be several or none>"], '
                '"on": ["<on readings in katakana, may be several or none>"], '
                '"components": [{"glyph": "...", "role": "<semantic|phonetic>", '
                '"name_candidates": ["...", "..."]}], '
                '"story": "...", "stroke_note": "<one line>"}]}'}])
            data = eng_envelope.parse_llm_json(raw).get("kanji", [])
        except Exception:
            data = []
        by_char = {d.get("char"): d for d in data if isinstance(d, dict)}
        with session_scope() as s:
            for c in missing:
                d = by_char.get(c)
                if not d:
                    continue
                k = s.execute(select(Kanji).where(
                    Kanji.char == c)).scalars().first()
                if k is None:
                    k = Kanji(char=c)
                    s.add(k)
                    s.flush()
                k.core_meanings = [str(m)[:60] for m in
                                   (d.get("meanings") or [])][:4]
                k.kun_readings = [str(r)[:20] for r in (d.get("kun") or [])][:5]
                k.on_readings = [str(r)[:20] for r in (d.get("on") or [])][:5]
                k.components = [c2 for c2 in (d.get("components") or [])
                                if isinstance(c2, dict) and c2.get("glyph")][:4]
                k.story = str(d.get("story") or "")[:400]
                k.stroke_note = str(d.get("stroke_note") or "")[:200]
                k.story_stale = False
                k.split_version = 1
                for c2 in k.components:
                    comp = s.execute(select(Component).where(
                        Component.glyph == c2["glyph"])).scalars().first()
                    if comp is None:
                        comp = Component(
                            glyph=c2["glyph"],
                            candidates=[{"name": n, "author": "app"}
                                        for n in (c2.get("name_candidates")
                                                  or [])[:3]])
                        s.add(comp)
                        s.flush()
                    ensure_component_card(s, comp, lang, user=user)
    return breakdown(chars, lang, user)


def breakdown(chars: list[str], lang: str, user: int = 1) -> dict[str, dict]:
    """Read-only per-character payload (no LLM)."""
    from app.core import estimator
    from app.services import cards
    out: dict[str, dict] = {}
    with session_scope() as s:
        names = _ratified_names(s)
        comp_rows = {c.glyph: c for c in
                     s.execute(select(Component)).scalars()}
        comp_ids = {g: c.id for g, c in comp_rows.items()}
        status_by_id = {r.item_id: r.status for r in
                        estimator.states(s, user, lang, item_type="kanji")}
        carded = cards.carded_item_ids(s, user, lang, item_type="kanji")
        for c in chars:
            k = s.execute(select(Kanji).where(
                Kanji.char == c)).scalars().first()
            if k is None:
                continue
            out[c] = {
                "char": c, "kanji_id": k.id,
                "meanings": k.core_meanings or [],
                "kun": k.kun_readings or [], "on": k.on_readings or [],
                "story": k.story or "", "story_stale": bool(k.story_stale),
                "stroke_note": k.stroke_note or "",
                "status": status_by_id.get(k.id, "unseen"),
                "has_card": k.id in carded,
                "components": [
                    {"glyph": c2.get("glyph", ""),
                     "role": c2.get("role", ""),
                     "component_id": comp_ids.get(c2.get("glyph", "")),
                     "name": names.get(c2.get("glyph", "")),
                     "candidates": c2.get("name_candidates") or [],
                     # null = never dug, [] = atomic, [...] = its own split
                     "parts": (comp_rows[g].parts
                               if (g := c2.get("glyph", "")) in comp_rows
                               else None)}
                    for c2 in (k.components or [])]}
    return out


def refresh_story(char: str, lang: str, user: int = 1,
                  llm: Llm | None = None) -> dict:
    """Rewrite a stale mnemonic using the CURRENT ratified names."""
    with session_scope() as s:
        k = s.execute(select(Kanji).where(Kanji.char == char)).scalars().first()
        if k is None:
            return {"error": "unknown kanji"}
        legacy = k.split_version < 1
    if legacy:
        # a legacy flat component list would rebuild the same everything-
        # at-once mnemonic — regenerate the breakdown wholesale instead
        d = ensure_kanji_data([char], lang, user, llm=llm).get(char)
        if d and d.get("story"):
            return {"ok": True, "story": d["story"]}
        return {"error": "story unavailable — try again"}
    with session_scope() as s:
        k = s.execute(select(Kanji).where(Kanji.char == char)).scalars().first()
        names = _ratified_names(s)
        comps = [(c.get("glyph", ""), names.get(c.get("glyph", "")))
                 for c in (k.components or [])]
        meanings = k.core_meanings or []
    comp_note = ", ".join(f"{g}「{n}」" if n else g for g, n in comps)
    try:
        raw = (llm or default_llm)([{"role": "user", "content":
            f"Write a NEW 1-2 line mnemonic story for the kanji 「{char}」 "
            f"(meanings: {', '.join(meanings)}). Its components and the "
            f"student's own names for them: {comp_note}. Use those names "
            "VERBATIM; make the image vivid and tie it to the meaning. "
            'Reply ONLY JSON: {"story": "..."}'}])
        story = str(eng_envelope.parse_llm_json(raw).get("story") or "").strip()
    except Exception:
        story = ""
    if not story:
        return {"error": "story unavailable — try again"}
    with session_scope() as s:
        k = s.execute(select(Kanji).where(Kanji.char == char)).scalars().first()
        k.story = story[:400]
        k.story_stale = False
    return {"ok": True, "story": story}


def missing_breakdowns(lang: str) -> list[str]:
    """Kanji seen in the student's words but not yet decomposed, most-used
    first — the top-up queue for the scheduler and the backfill."""
    from app.services import lexicon
    with session_scope() as s:
        counts = char_counts(s, lang, lexicon.ids_for(s, lang))
        done = {k.char for k in s.execute(select(Kanji)).scalars()
                if _complete(k)}
    todo = [c for c in counts if c not in done and HAS_KANJI.match(c)]
    todo.sort(key=lambda c: -counts[c])
    return todo


def ensure_missing_kanji_data(lang: str, limit: int = 24,
                              user: int = 1, llm: Llm | None = None) -> int:
    """Decompose up to `limit` not-yet-broken-down kanji from the student's
    words (batches of 12 per LLM call), budget-guarded. Called by the
    scheduler so every word's kanji reach Genesis without being tapped."""
    from app.platform import spend
    todo = missing_breakdowns(lang)[:max(0, limit)]
    done = 0
    for i in range(0, len(todo), 12):
        if spend.guard(0.01) != spend.ALLOWED:
            break
        batch = todo[i:i + 12]
        got = ensure_kanji_data(batch, lang, user, llm=llm)
        done += sum(1 for c in batch if (got.get(c) or {}).get("components"))
    return done
