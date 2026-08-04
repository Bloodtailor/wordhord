"""What the learner does with kanji, and what other rooms ask about it.

The wing's tables, the words a kanji appears in, learning a character,
building a combo card — plus the two questions core rooms have: which
words contain this kanji (the Atlas's search) and what the kanji line on a
card back should say. Those two are here rather than in a core service
because they travel with the ja module.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.core import estimator, evidence
from app.core.db import session_scope
from app.platform import language_registry
from app.services import cards, lexicon

from ..models import Component, Kanji, LexemeKanji
from ._llm import Llm
from .characters import char_counts, ensure_kanji_data, kanji_chars

_STATUS_RANK = {"mastered": 0, "familiar": 1, "learning": 2,
                "encountered": 3, "unseen": 4}


def lexeme_ids_with(s: OrmSession, char: str) -> set[int]:
    """Which words contain this kanji — the Atlas's kanji search. Lives
    here, not in the Atlas, because `lexeme_kanji` is a ja-module table:
    with the module gone, searching by kanji is simply not a thing the
    language does."""
    return set(s.execute(select(LexemeKanji.lexeme).where(
        LexemeKanji.char == char).distinct()).scalars())


def index_kanji(s: OrmSession, lexeme) -> None:
    """One `lexeme_kanji` row per kanji in the lemma, minting the `kanji`
    row if this is the character's first sighting. Called from the module's
    `index_lexeme` hook at word creation — `engine/identity.py` used to do
    this itself, which meant the engine knew `kanji` was a table."""
    from ..rulebook import HAS_KANJI
    for position, ch in enumerate(lexeme.lemma):
        if not HAS_KANJI.match(ch):
            continue
        if s.execute(select(Kanji).where(Kanji.char == ch)).scalars().first() \
                is None:
            s.add(Kanji(char=ch))
        s.add(LexemeKanji(lexeme=lexeme.id, char=ch, position=position))


def read_probability(s: OrmSession, user: int, language: str, chars) -> dict:
    """P(read) per kanji character — what the furigana policy asks before
    deciding whether a word still needs its reading shown.

    The sense is `read` — reading the character inside a word, which is
    exactly the question furigana answers — and the registry says what that
    channel is called. The query used to leave the language off; kanji
    beliefs are only ever written under `ja`, but invariant 3 says a learner
    key carries its language, so it does now.

    **⛑ KNOWN OPEN ISSUE (2026-08-03): nothing writes that row.** Kanji
    evidence is only ever posted on the `read_alone` channel, by Genesis;
    chat and the Reader post `read` for LEXEMES. So every kanji reads 0.0
    here and the furigana policy above can never fade. Fixing it means
    deciding whether meeting a word is evidence about its kanji — an
    evidence-model change, Aaron's call. See PLAN.md, QUEUED NEXT → Q3."""
    chars = set(chars)
    if not chars:
        return {}
    by_char = {k.char: k.id for k in s.execute(
        select(Kanji).where(Kanji.char.in_(chars))).scalars()}
    if not by_char:
        return {c: 0.0 for c in chars}
    p_by_id = estimator.p_known_by_item(
        s, user, language, "kanji", by_char.values(),
        language_registry.channel(language))
    return {c: p_by_id.get(by_char.get(c), 0.0) for c in chars}


def kanji_bearing_count(s: OrmSession, lexeme_ids) -> int:
    """How many of these words are written with kanji — Kanji Genesis's
    own unlock gate, measured through the ja module's `unlock_gates` hook.
    Core counts `familiar_plus`; only Japanese can count this."""
    ids = list(lexeme_ids)
    if not ids:
        return 0
    return s.execute(select(func.count(func.distinct(LexemeKanji.lexeme)))
                     .where(LexemeKanji.lexeme.in_(ids))).scalar() or 0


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
    out: list[dict] = []
    with session_scope() as s:
        lex_ids = sorted(lexeme_ids_with(s, char))
        if not lex_ids:
            return []
        status_by = {r.item_id: r.status for r in
                     estimator.browse(s, user, lang, item_ids=set(lex_ids),
                                      limit=len(lex_ids))}
        for lx in lexicon.by_ids(s, lex_ids):
            if lx.language != lang or lx.is_function_word or lx.non_study:
                continue
            out.append({"lexeme_id": lx.id, "lemma": lx.lemma,
                        "reading": lx.lemma_reading,
                        "gloss": lexicon.gloss(s, lx.id),
                        "status": status_by.get(lx.id, "unseen")})
    out.sort(key=lambda w: (_STATUS_RANK.get(w["status"], 5), w["lemma"]))
    return out


def learn_kanji(user: int, lang: str, char: str, llm: Llm | None = None) -> dict:
    """learn (this kanji) → a kanji flashcard + Genesis learning claim."""
    data = ensure_kanji_data([char], lang, user, llm=llm).get(char)
    if not data:
        return {"error": "couldn't take that kanji apart — try again"}
    back_lines = ["・".join(data["meanings"])]
    if data["kun"]:
        back_lines.append("kun: " + "・".join(data["kun"]))
    if data["on"]:
        back_lines.append("on: " + "・".join(data["on"]))
    if data["story"]:
        back_lines.append(data["story"])
    with session_scope() as s:
        if cards.for_item(s, user, "kanji", data["kanji_id"]) is None:
            cards.create(s, user, lang, item_type="kanji",
                         item_id=data["kanji_id"], card_type="kanji",
                         front=char, back="\n".join(back_lines))
        evidence.post(s, user=user, language=lang, item_type="kanji",
                      item_id=data["kanji_id"],
                      channel=language_registry.channel(lang, "read_alone"),
                      signal="exposure", activity="kanji_genesis",
                      context_ref=f"kanji:{char}")
    return {"ok": True, "added": True}


def combo_card(user: int, lang: str, lexeme_id: int,
               llm: Llm | None = None) -> dict:
    """A flashcard for the whole kanji combination of one word."""
    with session_scope() as s:
        lx = lexicon.get(s, lexeme_id)
        if lx is None:
            return {"error": "unknown word"}
        lemma, reading = lx.lemma, lx.lemma_reading
        gloss = lexicon.gloss(s, lx.id)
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
        # keyed on the WORD, not on the spelling. The hand-written query
        # this replaced matched `front == lemma`, which made 辛い(からい)
        # and 辛い(つらい) one card — two words the engine went to the
        # trouble of telling apart.
        if cards.exists(s, user, "lexeme", lexeme_id, "kanji-combo"):
            return {"ok": True, "duplicate": True}
        cards.create(s, user, lang, item_type="lexeme", item_id=lexeme_id,
                     card_type="kanji-combo", front=lemma,
                     back="\n".join(lines))
    return {"ok": True}


def wing(lang: str, user: int = 1) -> dict:
    """The Atlas-style tables: kanji by status + the component roster."""
    with session_scope() as s:
        status_by_id = {r.item_id: r.status for r in
                        estimator.states(s, user, lang, item_type="kanji")}
        carded = cards.carded_item_ids(s, user, lang, item_type="kanji")
        kanji_rows = s.execute(select(Kanji)).scalars().all()
        by_id = {k.id: k for k in kanji_rows}
        # every kanji seen in the student's words counts, even pre-evidence
        word_counts = char_counts(s, lang, lexicon.ids_for(s, lang))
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
        comp_status = {r.item_id: r.status for r in
                       estimator.states(s, user, lang, item_type="component")}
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
        due_count = cards.component_due_count(s, user, lang)
    return {"kanji": chars_out, "counts": counts, "components": comps_out,
            "component_due": due_count}
