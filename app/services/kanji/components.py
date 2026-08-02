"""The Component Congress: naming the pieces, and the deck they form.

A component is a piece of a kanji that the student names themselves — the
candidates are original proposals only, never textbook names verbatim.
Ratified names are canon forever, with authorship recorded, and renaming
one marks every dependent story stale until the student asks for a rewrite.

Components are a **tree**: every piece digs into its own pieces
(`decompose_component`), and each one gets a flashcard automatically in a
deck of its own.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.core.db import session_scope
from app.core.models import Card, Component, Kanji
from app.engine import envelope as eng_envelope
from app.services.kanji._llm import Llm, default_llm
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
            raw = (llm or default_llm)([{"role": "user", "content":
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
            raw = (llm or default_llm)([{"role": "user", "content":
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
