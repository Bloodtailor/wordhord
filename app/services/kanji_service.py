"""Kanji Genesis backend — a JAPANESE-ONLY module.

One service owns kanji knowledge: per-character kun/on readings, meanings,
component decomposition with student-named pieces (the Congress), and the
saved mnemonic story. A component rename marks every dependent story stale
until the student asks for a rewrite. Component flashcards are their own
deck: every component gets one automatically, and naming a component from
inside its card updates both the Congress and the card.

Sessions never span LLM calls (lock hygiene), same as everywhere.
"""
from __future__ import annotations

from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.core import evidence
from app.core.db import session_scope
from app.core.models import (Card, Component, Kanji, Lexeme, LexemeKanji)
from app.engine import envelope as eng_envelope
from app.engine.rulebook import HAS_KANJI

Llm = Callable[[list[dict]], str]


def _default_llm(messages: list[dict]) -> str:
    from app.platform import providers
    return providers.deepseek_chat(messages, json_mode=True, temperature=0.8,
                                   max_tokens=4000)["text"]


def kanji_chars(text: str) -> list[str]:
    seen: set[str] = set()
    return [c for c in text if HAS_KANJI.match(c)
            and not (c in seen or seen.add(c))]


def _complete(k: Kanji | None) -> bool:
    # split_version 0 = legacy flat component list (every nesting level in
    # one row, and a story woven from all of it) — regenerate on next touch
    return bool(k and k.core_meanings and k.components and
                (k.kun_readings or k.on_readings) and k.story and
                k.split_version >= 1)


def _ratified_names(s: OrmSession) -> dict[str, str]:
    return {c.glyph: c.ratified_name for c in
            s.execute(select(Component).where(
                Component.ratified_name.isnot(None))).scalars()}


def _component_card_back(comp: Component, used_in: list[str]) -> str:
    name = comp.ratified_name or "(unnamed — name it to make it yours)"
    lines = [name]
    if used_in:
        lines.append("seen inside: " + " ".join(used_in[:8]))
    return "\n".join(lines)


def ensure_component_card(s: OrmSession, comp: Component, lang: str,
                          user: int = 1):
    """Every component gets a flashcard automatically (its own deck)."""
    exists = s.execute(select(Card.id).where(
        Card.user == user, Card.item_type == "component",
        Card.item_id == comp.id)).first()
    if exists:
        return
    from app.services import fsrs_adapter
    used_in = [k.char for k in s.execute(select(Kanji)).scalars()
               if any(c.get("glyph") == comp.glyph
                      for c in (k.components or []))]
    state, due = fsrs_adapter.new_state()
    s.add(Card(user=user, language=lang, item_type="component",
               item_id=comp.id, card_type="component", front=comp.glyph,
               back=_component_card_back(comp, used_in),
               fsrs_state=state, due=due))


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
            raw = (llm or _default_llm)([{"role": "user", "content":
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
    return breakdown(chars, user)


def breakdown(chars: list[str], user: int = 1) -> dict[str, dict]:
    """Read-only per-character payload (no LLM)."""
    from app.core import estimator
    from app.core.models import KnowledgeState
    out: dict[str, dict] = {}
    with session_scope() as s:
        names = _ratified_names(s)
        comp_rows = {c.glyph: c for c in
                     s.execute(select(Component)).scalars()}
        comp_ids = {g: c.id for g, c in comp_rows.items()}
        for c in chars:
            k = s.execute(select(Kanji).where(
                Kanji.char == c)).scalars().first()
            if k is None:
                continue
            ks = s.execute(select(KnowledgeState).where(
                KnowledgeState.user == user, KnowledgeState.language == "ja",
                KnowledgeState.item_type == "kanji",
                KnowledgeState.item_id == k.id,
                KnowledgeState.channel == estimator.OVERALL)).scalars().first()
            has_card = s.execute(select(Card.id).where(
                Card.user == user, Card.item_type == "kanji",
                Card.item_id == k.id,
                Card.suspended == False)).first() is not None  # noqa: E712
            out[c] = {
                "char": c, "kanji_id": k.id,
                "meanings": k.core_meanings or [],
                "kun": k.kun_readings or [], "on": k.on_readings or [],
                "story": k.story or "", "story_stale": bool(k.story_stale),
                "stroke_note": k.stroke_note or "",
                "status": ks.status if ks else "unseen",
                "has_card": has_card,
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


def decompose_component(glyph: str, lang: str, user: int = 1,
                        llm: Llm | None = None) -> dict:
    """Dig one level into a component: its own immediate split (e.g.
    罙 → 穴 + 木), generated once and cached on Component.parts ([] means
    atomic — it splits no further). Every discovered part becomes a real
    Component (namable, cardable, and itself diggable)."""
    glyph = (glyph or "").strip()[:2]
    if not glyph:
        return {"error": "which component?"}
    with session_scope() as s:
        comp = s.execute(select(Component).where(
            Component.glyph == glyph)).scalars().first()
        cached = comp.parts if comp is not None else None
        names = _ratified_names(s)
    if cached is None:
        try:
            raw = (llm or _default_llm)([{"role": "user", "content":
                f"Split the kanji component 「{glyph}」 into its immediate "
                "sub-parts — ONLY the largest pieces it visually divides "
                "into, never the pieces of those pieces. If it is a basic "
                "shape that doesn't meaningfully split (a radical stroke "
                "group like 氵 or 八), reply with an empty parts list. "
                "For each sub-part, invent 2 ORIGINAL vivid names — never "
                "existing textbook/Heisig names. "
                'Reply ONLY JSON: {"parts": [{"glyph": "...", '
                '"name_candidates": ["...", "..."]}]}'}])
            data = eng_envelope.parse_llm_json(raw).get("parts")
        except Exception:
            return {"error": "couldn't take it apart — try again"}
        if not isinstance(data, list):
            return {"error": "couldn't take it apart — try again"}
        parts = [p for p in data if isinstance(p, dict) and p.get("glyph")
                 and p["glyph"] != glyph][:4]
        with session_scope() as s:
            comp = s.execute(select(Component).where(
                Component.glyph == glyph)).scalars().first()
            if comp is None:
                comp = Component(glyph=glyph)
                s.add(comp)
                s.flush()
            comp.parts = [p["glyph"] for p in parts]
            for p in parts:
                sub = s.execute(select(Component).where(
                    Component.glyph == p["glyph"])).scalars().first()
                if sub is None:
                    sub = Component(
                        glyph=p["glyph"],
                        candidates=[{"name": n, "author": "app"}
                                    for n in (p.get("name_candidates")
                                              or [])[:3]])
                    s.add(sub)
                    s.flush()
                ensure_component_card(s, sub, lang, user=user)
            cached = comp.parts
            names = _ratified_names(s)
    with session_scope() as s:
        rows = {c.glyph: c for c in s.execute(select(Component).where(
            Component.glyph.in_(cached or [glyph]))).scalars()}
    return {"glyph": glyph, "atomic": not cached,
            "parts": [{"glyph": g,
                       "component_id": rows[g].id if g in rows else None,
                       "name": names.get(g),
                       "candidates": [x.get("name") for x in
                                      (rows[g].candidates if g in rows
                                       else []) or [] if x.get("name")],
                       "parts": rows[g].parts if g in rows else None}
                      for g in (cached or [])]}


_STATUS_RANK = {"mastered": 0, "familiar": 1, "learning": 2,
                "encountered": 3, "unseen": 4}


def lexeme_ids_with(s: OrmSession, char: str) -> set[int]:
    """Which words contain this kanji — the Atlas's kanji search. Lives
    here, not in the Atlas, because `lexeme_kanji` is a ja-module table:
    with the module gone, searching by kanji is simply not a thing the
    language does."""
    return set(s.execute(select(LexemeKanji.lexeme).where(
        LexemeKanji.char == char).distinct()).scalars())


def kanji_gloss_line(s: OrmSession, lexeme_id: int) -> str:
    """`kanji: 食（eat）物（thing）` — the extra line on the back of a
    kanji-intent flashcard, in word order. Empty for a word with no kanji,
    which is also what a non-ja language gets."""
    parts = []
    for row in s.execute(select(LexemeKanji).where(
            LexemeKanji.lexeme == lexeme_id)
            .order_by(LexemeKanji.position)).scalars():
        k = s.execute(select(Kanji).where(
            Kanji.char == row.char)).scalars().first()
        meanings = "・".join((k.core_meanings or [])[:2]) if k else ""
        parts.append(f"{row.char}（{meanings}）" if meanings else row.char)
    return "\nkanji: " + " ".join(parts) if parts else ""


def words_with_kanji(char: str, lang: str, user: int = 1) -> list[dict]:
    """Every word in the hoard containing this kanji, with the learner's
    status — the detail card's 'seen in your words' section. Best-known
    words first: recognizing the kanji inside a mastered word is the hook."""
    from app.core import estimator
    from app.core.models import KnowledgeState
    from app.services import lexicon
    out: list[dict] = []
    with session_scope() as s:
        lex_ids = list(s.execute(
            select(LexemeKanji.lexeme).where(LexemeKanji.char == char)
            .distinct()).scalars())
        if not lex_ids:
            return []
        status_by = {r.item_id: r.status for r in s.execute(
            select(KnowledgeState).where(
                KnowledgeState.user == user, KnowledgeState.language == lang,
                KnowledgeState.item_type == "lexeme",
                KnowledgeState.item_id.in_(lex_ids),
                KnowledgeState.channel == estimator.OVERALL)).scalars()}
        for lx in s.execute(select(Lexeme).where(
                Lexeme.id.in_(lex_ids),
                Lexeme.language == lang)).scalars():
            if lx.is_function_word or lx.non_study:
                continue
            out.append({"lexeme_id": lx.id, "lemma": lx.lemma,
                        "reading": lx.lemma_reading,
                        "gloss": lexicon.gloss(s, lx.id),
                        "status": status_by.get(lx.id, "unseen")})
    out.sort(key=lambda w: (_STATUS_RANK.get(w["status"], 5), w["lemma"]))
    return out


def ensure_component_notes(glyphs: list[str],
                           llm: Llm | None = None) -> dict[str, str]:
    """Generate-once per component: the 'about this piece' paragraph for
    the Congress — what the shape depicts, what it contributes inside
    kanji, its traditional radical name(s), and the naming space (this
    app's candidates and the student's ratified name; never textbook/
    Heisig keywords — ledger: derivative-work hygiene). Stored in
    Component.canon_notes; one batched LLM call covers the missing ones."""
    glyphs = [g for g in dict.fromkeys(glyphs) if g][:12]
    if not glyphs:
        return {}
    with session_scope() as s:
        comps = {c.glyph: c for c in s.execute(select(Component).where(
            Component.glyph.in_(glyphs))).scalars()}
    missing = [g for g in glyphs if g in comps and not comps[g].canon_notes]
    if missing:
        hints = []
        for g in missing:
            c = comps[g]
            names = [x.get("name") for x in (c.candidates or [])
                     if x.get("name")]
            if c.ratified_name:
                hints.append(f"{g} (the student calls it "
                             f"「{c.ratified_name}」)")
            elif names:
                hints.append(f"{g} (name candidates: {', '.join(names[:3])})")
            else:
                hints.append(g)
        try:
            raw = (llm or _default_llm)([{"role": "user", "content":
                "For each kanji component below, write ONE short paragraph "
                "(3-4 sentences) for a learner: what the shape depicts or "
                "derives from, what meaning or sound it tends to contribute "
                "inside kanji, its traditional Japanese radical name(s) if "
                "it has any (e.g. さんずい), and the different ways a "
                "student might reasonably name it — weave in the names "
                "given in parentheses. NEVER use Heisig or other textbook "
                "keyword names.\n"
                "COMPONENTS: " + "; ".join(hints) + "\n"
                'Reply ONLY JSON: {"components": '
                '[{"glyph": "...", "note": "..."}]}'}])
            data = eng_envelope.parse_llm_json(raw).get("components", [])
        except Exception:
            data = []
        by_glyph = {d.get("glyph"): str(d.get("note") or "").strip()
                    for d in data if isinstance(d, dict)}
        with session_scope() as s:
            for g in missing:
                note = by_glyph.get(g)
                if note:
                    comp = s.execute(select(Component).where(
                        Component.glyph == g)).scalars().first()
                    if comp is not None:
                        comp.canon_notes = note[:800]
    with session_scope() as s:
        return {c.glyph: c.canon_notes for c in s.execute(
            select(Component).where(Component.glyph.in_(glyphs))).scalars()
            if c.canon_notes}


def learn_kanji(user: int, lang: str, char: str, llm: Llm | None = None) -> dict:
    """learn (this kanji) → a kanji flashcard + Genesis learning claim."""
    data = ensure_kanji_data([char], lang, user, llm=llm).get(char)
    if not data:
        return {"error": "couldn't take that kanji apart — try again"}
    from app.services import fsrs_adapter
    back_lines = ["・".join(data["meanings"])]
    if data["kun"]:
        back_lines.append("kun: " + "・".join(data["kun"]))
    if data["on"]:
        back_lines.append("on: " + "・".join(data["on"]))
    if data["story"]:
        back_lines.append(data["story"])
    with session_scope() as s:
        exists = s.execute(select(Card.id).where(
            Card.user == user, Card.item_type == "kanji",
            Card.item_id == data["kanji_id"])).first()
        if not exists:
            state, due = fsrs_adapter.new_state()
            s.add(Card(user=user, language=lang, item_type="kanji",
                       item_id=data["kanji_id"], card_type="kanji",
                       front=char, back="\n".join(back_lines),
                       fsrs_state=state, due=due))
        evidence.post(s, user=user, language=lang, item_type="kanji",
                      item_id=data["kanji_id"], channel="read_kanji_alone",
                      signal="exposure", activity="kanji_genesis",
                      context_ref=f"kanji:{char}")
    return {"ok": True, "added": True}


def combo_card(user: int, lang: str, lexeme_id: int,
               llm: Llm | None = None) -> dict:
    """A flashcard for the whole kanji combination of one word."""
    from app.services import fsrs_adapter
    with session_scope() as s:
        lx = s.get(Lexeme, lexeme_id)
        if lx is None:
            return {"error": "unknown word"}
        lemma, reading = lx.lemma, lx.lemma_reading
        from app.core.models import Sense
        sense = s.execute(select(Sense).where(Sense.lexeme == lx.id)
                          .order_by(Sense.id)).scalars().first()
        gloss = sense.gloss_native if sense else ""
    chars = kanji_chars(lemma)
    if not chars:
        return {"error": "no kanji in this word"}
    data = ensure_kanji_data(chars, lang, user, llm=llm)
    lines = [f"{reading} — {gloss}"]
    for c in chars:
        d = data.get(c)
        if d:
            reads = "・".join((d["kun"] + d["on"])[:4])
            lines.append(f"{c}（{reads}）— {'・'.join(d['meanings'][:2])}")
    with session_scope() as s:
        exists = s.execute(select(Card.id).where(
            Card.user == user, Card.card_type == "kanji-combo",
            Card.front == lemma)).first()
        if exists:
            return {"ok": True, "duplicate": True}
        state, due = fsrs_adapter.new_state()
        s.add(Card(user=user, language=lang, item_type="lexeme",
                   item_id=lexeme_id, card_type="kanji-combo", front=lemma,
                   back="\n".join(lines), fsrs_state=state, due=due))
    return {"ok": True}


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
        raw = (llm or _default_llm)([{"role": "user", "content":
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


def set_component_name(s: OrmSession, component_id: int, name: str,
                       user: int = 1) -> bool:
    """Ratify (from the Congress, the wing, or inside a flashcard):
    the name becomes law, dependent stories go stale, the component's
    own card updates."""
    comp = s.get(Component, component_id)
    if comp is None or not name.strip():
        return False
    name = name.strip()[:80]
    comp.ratified_name = name
    cands = list(comp.candidates or [])
    if not any(x.get("name") == name for x in cands):
        cands.append({"name": name, "author": "student"})
        comp.candidates = cands
    # dependent mnemonics now use an outdated name → flag them
    used_in = []
    for k in s.execute(select(Kanji)).scalars():
        if any(c.get("glyph") == comp.glyph for c in (k.components or [])):
            used_in.append(k.char)
            if k.story:
                k.story_stale = True
    card = s.execute(select(Card).where(
        Card.user == user, Card.item_type == "component",
        Card.item_id == comp.id)).scalars().first()
    if card is not None:
        card.back = _component_card_back(comp, used_in)
    return True


def missing_breakdowns(lang: str) -> list[str]:
    """Kanji seen in the student's words but not yet decomposed, most-used
    first — the top-up queue for the scheduler and the backfill."""
    with session_scope() as s:
        counts = dict(s.execute(
            select(LexemeKanji.char, func.count())
            .join(Lexeme, Lexeme.id == LexemeKanji.lexeme)
            .where(Lexeme.language == lang)
            .group_by(LexemeKanji.char)).all())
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


def wing(lang: str, user: int = 1) -> dict:
    """The Atlas-style tables: kanji by status + the component roster."""
    from app.core import estimator
    from app.core.models import KnowledgeState
    with session_scope() as s:
        ks_rows = s.execute(select(KnowledgeState).where(
            KnowledgeState.user == user, KnowledgeState.language == lang,
            KnowledgeState.item_type == "kanji",
            KnowledgeState.channel == estimator.OVERALL)).scalars().all()
        status_by_id = {r.item_id: r.status for r in ks_rows}
        carded = {c.item_id for c in s.execute(select(Card).where(
            Card.user == user, Card.item_type == "kanji",
            Card.suspended == False)).scalars()}  # noqa: E712
        kanji_rows = s.execute(select(Kanji)).scalars().all()
        by_id = {k.id: k for k in kanji_rows}
        # every kanji seen in the student's words counts, even pre-evidence
        word_counts = dict(s.execute(
            select(LexemeKanji.char, func.count())
            .join(Lexeme, Lexeme.id == LexemeKanji.lexeme)
            .where(Lexeme.language == lang)
            .group_by(LexemeKanji.char)).all())
        chars_out = []
        listed = set()
        for kid, status in status_by_id.items():
            k = by_id.get(kid)
            if k is None:
                continue
            listed.add(k.char)
            chars_out.append({"char": k.char, "status": status,
                              "has_card": kid in carded,
                              "story_stale": bool(k.story_stale),
                              "in_words": word_counts.get(k.char, 0)})
        for char, n in word_counts.items():
            if char not in listed:
                k = next((x for x in kanji_rows if x.char == char), None)
                chars_out.append({"char": char, "status": "unseen",
                                  "has_card": False,
                                  "story_stale": bool(k.story_stale) if k else False,
                                  "in_words": n})
        chars_out.sort(key=lambda x: -x["in_words"])
        counts: dict[str, int] = {}
        for c in chars_out:
            counts[c["status"]] = counts.get(c["status"], 0) + 1
        comp_status = {r.item_id: r.status for r in s.execute(
            select(KnowledgeState).where(
                KnowledgeState.user == user, KnowledgeState.language == lang,
                KnowledgeState.item_type == "component",
                KnowledgeState.channel == estimator.OVERALL)).scalars()}
        comps_out = []
        for comp in s.execute(select(Component)).scalars():
            used_in = [k.char for k in kanji_rows
                       if any(c.get("glyph") == comp.glyph
                              for c in (k.components or []))]
            comps_out.append({"id": comp.id, "glyph": comp.glyph,
                              "name": comp.ratified_name,
                              "candidates": comp.candidates or [],
                              "used_in": used_in,
                              "note": comp.canon_notes or "",
                              "status": comp_status.get(comp.id, "unseen")})
        import datetime as dt
        due_count = s.execute(select(func.count()).select_from(Card).where(
            Card.user == user, Card.item_type == "component",
            Card.suspended == False,  # noqa: E712
            Card.due <= dt.datetime.now(dt.timezone.utc))).scalar() or 0
    return {"kanji": chars_out, "counts": counts, "components": comps_out,
            "component_due": due_count}
