"""Word Services backend — THE universal lookup (App Map §6.1).

words.popover(token_ref) -> PopoverData; decorate_envelope() stamps
per-token render policy (furigana visibility per-kanji, status) so every
screen renders identically from the same machinery.

mine_card / phrase_card manage their own sessions (unlike the rest of this
module) because they call the LLM — lock hygiene forbids holding a session
across that call.
"""
from __future__ import annotations

import re
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session as OrmSession

from app.platform import language_registry
from app.core.db import session_scope
from app.core.models import (BlackBook, Card, Evidence, KnowledgeState,
                             Lexeme, Queue)
from app.core import estimator, evidence
from app.engine import rulebook
from app.services import lexicon, profiles


def _kanji_known(s: OrmSession, user: int, language: str, chars: set[str]) -> dict:
    """P(read) per kanji char for furigana policy."""
    from app.core.models import Kanji
    out = {}
    if not chars:
        return out
    rows = s.execute(select(Kanji).where(Kanji.char.in_(chars))).scalars().all()
    by_char = {k.char: k.id for k in rows}
    if not by_char:
        return {c: 0.0 for c in chars}
    ks = s.execute(select(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.item_type == "kanji",
        KnowledgeState.item_id.in_(list(by_char.values())),
        KnowledgeState.channel == "read_kanji_ctx")).scalars().all()
    p_by_id = {k.item_id: estimator.p_known(k.alpha, k.beta) for k in ks}
    for c in chars:
        out[c] = p_by_id.get(by_char.get(c, -1), 0.0)
    return out


def decorate_envelope(s: OrmSession, user: int, env: dict,
                      language: str) -> dict:
    """Add render policy to each token: furigana_show, status, function_word."""
    prof = profiles.active(s, user, language)
    default_on = prof.furigana_default_on if prof else True
    tokens = env.get("tokens", [])
    chars = {ch for t in tokens for ch in t.get("surface", "")
             if rulebook.HAS_KANJI.match(ch)}
    kanji_p = _kanji_known(s, user, language, chars)

    lex_ids = [t.get("lexeme_id") for t in tokens if t.get("lexeme_id")]
    statuses = {}
    if lex_ids:
        rows = s.execute(select(KnowledgeState).where(
            KnowledgeState.user == user, KnowledgeState.item_type == "lexeme",
            KnowledgeState.item_id.in_(lex_ids),
            KnowledgeState.channel == estimator.OVERALL)).scalars().all()
        statuses = {r.item_id: r.status for r in rows}
    for t in tokens:
        t["status"] = statuses.get(t.get("lexeme_id"), "unseen")
        surf_kanji = [ch for ch in t.get("surface", "")
                      if rulebook.HAS_KANJI.match(ch)]
        if not surf_kanji:
            t["furigana_show"] = False
        elif default_on:
            # D3=on: furigana until the word's kanji prove known (p >= .8 all)
            t["furigana_show"] = not all(kanji_p.get(c, 0) >= 0.8
                                         for c in surf_kanji)
        else:
            # D3=off: appears only after a reveal showed a kanji is unknown
            t["furigana_show"] = any(0 < kanji_p.get(c, 0) < 0.5
                                     for c in surf_kanji)
    return env


def popover(s: OrmSession, user: int, language: str, lexeme_id: int,
            sense_id: int | None = None) -> dict:
    lx = s.get(Lexeme, lexeme_id)
    if lx is None:
        return {"error": "unknown word"}
    senses = lexicon.senses(s, lexeme_id)
    sense = next((x for x in senses if x.id == sense_id), senses[0] if senses else None)
    seen = s.execute(select(func.count()).select_from(Evidence).where(
        Evidence.user == user, Evidence.item_type == "lexeme",
        Evidence.item_id == lexeme_id)).scalar() or 0
    queued = s.execute(select(Queue.id).where(
        Queue.user == user, Queue.lexeme == lexeme_id,
        Queue.consumed == False)).first() is not None  # noqa: E712
    in_bb = s.execute(select(BlackBook.id).where(
        BlackBook.user == user, BlackBook.lexeme == lexeme_id,
        BlackBook.struck_ts.is_(None))).first() is not None
    overall = s.execute(select(KnowledgeState).where(
        KnowledgeState.user == user, KnowledgeState.item_type == "lexeme",
        KnowledgeState.item_id == lexeme_id,
        KnowledgeState.channel == estimator.OVERALL)).scalars().first()
    # Sense bridge: if this occurrence's sense is new but others are known.
    bridge = None
    if sense and len(senses) > 1 and seen > 1:
        first = senses[0]
        if first.id != sense.id:
            bridge = {"known_gloss": first.gloss_native,
                      "new_gloss": sense.gloss_native}
    return {
        "lexeme_id": lx.id, "lemma": lx.lemma, "reading": lx.lemma_reading,
        "pos": lx.pos_class, "gloss": sense.gloss_native if sense else "",
        "senses": [{"id": x.id, "gloss": x.gloss_native} for x in senses],
        "bridge": bridge,
        "mwe": lx.mwe, "mwe_parts": lx.mwe_components if lx.mwe else [],
        "seen": seen, "status": overall.status if overall else "unseen",
        "queued": queued, "in_black_book": in_bb,
        "band": lx.band, "non_study": lx.non_study,
    }


def reveal(s: OrmSession, user: int, language: str, lexeme_id: int,
           channel: str = "read_kanji_ctx", activity: str = "chat",
           context_ref: str = ""):
    """The click IS the flag — a click is only evidence, never a card."""
    evidence.post(s, user=user, language=language, item_type="lexeme",
                  item_id=lexeme_id, channel=channel, signal="reveal_click",
                  activity=activity, context_ref=context_ref)


def learn_this(s: OrmSession, user: int, language: str, lexeme_id: int,
               intent: str = "whole-word", intent_context: str = "",
               source: str = "click") -> bool:
    exists = s.execute(select(Queue.id).where(
        Queue.user == user, Queue.lexeme == lexeme_id,
        Queue.consumed == False)).first()  # noqa: E712
    if exists:
        return False
    s.add(Queue(user=user, language=language, lexeme=lexeme_id,
                intent=intent, intent_context=intent_context, source=source))
    evidence.refresh_item_status(s, user, language, "lexeme", lexeme_id)
    return True


def black_book_entries(s: OrmSession, user: int, language: str,
                       include_struck: bool = True) -> list[dict]:
    """The book's entries, struck-last then newest-first — shared by the
    Black Book room and the Home dashboard (rooms never import rooms)."""
    q = select(BlackBook).where(
        BlackBook.user == user, BlackBook.language == language)
    if not include_struck:
        q = q.where(BlackBook.struck_ts.is_(None))
    rows = s.execute(q.order_by(BlackBook.struck_ts.isnot(None),
                                BlackBook.id.desc())).scalars().all()
    out = []
    for b in rows:
        lx = s.get(Lexeme, b.lexeme)
        if not lx:
            continue
        out.append({"id": b.id, "lexeme_id": lx.id, "lemma": lx.lemma,
                    "reading": lx.lemma_reading,
                    "gloss": lexicon.gloss(s, lx.id),
                    "note": b.note, "struck": b.struck_ts is not None,
                    "entered": b.entered.strftime("%Y-%m-%d")})
    return out


def black_book_ids(s: OrmSession, user: int, language: str,
                   include_struck: bool = True) -> set[int]:
    """Which words are in the book. The Atlas wants the *unstruck* ones —
    those are the words still capped at familiar — while the leech query
    wants every word ever entered, so it never re-suggests a conquest."""
    q = select(BlackBook.lexeme).where(
        BlackBook.user == user, BlackBook.language == language)
    if not include_struck:
        q = q.where(BlackBook.struck_ts.is_(None))
    return set(s.execute(q).scalars())


def black_book_count(s: OrmSession, user: int, language: str) -> int:
    """Unstruck entries — the number Home shows."""
    return len(black_book_ids(s, user, language, include_struck=False))


def black_book_entry(s: OrmSession, entry_id: int | None) -> BlackBook | None:
    return s.get(BlackBook, entry_id or 0)


def add_black_book(s: OrmSession, user: int, language: str, lexeme_id: int,
                   note: str = "") -> bool:
    exists = s.execute(select(BlackBook.id).where(
        BlackBook.user == user, BlackBook.lexeme == lexeme_id,
        BlackBook.struck_ts.is_(None))).first()
    if exists:
        return False
    s.add(BlackBook(user=user, language=language, lexeme=lexeme_id, note=note))
    s.flush()
    # book membership caps status at familiar — re-derive now, not on the
    # next evidence event
    evidence.refresh_item_status(s, user, language, "lexeme", lexeme_id)
    return True


# ------------------------------------------------- mined & phrase cards
# Both run one small LLM call (own sessions; lock hygiene) and always
# produce a card — mechanical fallbacks when the model is unreachable.

Llm = Callable[[list[dict]], str]

# split after sentence enders, but never inside a closing quote/bracket
_SENTENCE_SPLIT = re.compile(r"(?<=[。．！？!?\n])(?![」』）)])")


def _containing_sentence(text: str, word: str) -> str:
    """Mechanical fallback: the sentence of `text` that holds `word`."""
    for piece in _SENTENCE_SPLIT.split(text):
        if word and word in piece:
            return piece.strip()
    return text.strip()


def _default_llm(messages: list[dict]) -> str:
    from app.platform import providers
    return providers.deepseek_chat(messages, json_mode=True, temperature=0.2,
                                   max_tokens=500)["text"]


def _card_exists(s: OrmSession, user: int, card_type: str, front: str) -> bool:
    return s.execute(select(Card.id).where(
        Card.user == user, Card.card_type == card_type,
        Card.front == front)).first() is not None


def mine_card(user: int, language: str, text: str, word: str,
              lexeme_id: int = 0, context_ref: str = "",
              llm: Llm | None = None) -> bool:
    """⛏ → cloze card. The LLM picks the ONE sentence containing the word
    out of the mined text (a whole paragraph otherwise becomes the card)
    and enriches the back: word gloss + reading, sentence translation,
    usage note. Fallback = mechanical sentence split, plain back."""
    from app.engine import envelope as eng_envelope
    from app.services import fsrs_adapter, languages
    with session_scope() as s:
        native = languages.native_name(s, user)
    sentence = _containing_sentence(text, word)
    back_extra = ""
    try:
        raw = (llm or _default_llm)([{"role": "user", "content":
            "A language student mined a word from a text to make a cloze "
            "flashcard.\n"
            f"TEXT: {text[:1200]}\n"
            f"MINED WORD: {word}\n"
            "Reply ONLY JSON: "
            '{"sentence": "<the ONE complete sentence from TEXT that '
            'contains the mined word, verbatim — no trimming, no '
            'paraphrase>", '
            f'"sentence_translation": "<that sentence in {native}>", '
            f'"word_gloss": "<what the mined word means in this context, '
            f'in {native}>", '
            '"word_reading": "<reading of the mined word, empty if the '
            'script needs none>", '
            '"usage_note": "<one short usage/collocation note, or empty>"}'}])
        data = eng_envelope.parse_llm_json(raw)
        cand = (data.get("sentence") or "").strip()
        if cand and word in cand and cand in text:
            # models sometimes hand back a multi-sentence span — trim it
            sentence = _containing_sentence(cand, word)
        reading = (data.get("word_reading") or "").strip()
        gloss = (data.get("word_gloss") or "").strip()
        lines = []
        if gloss:
            lines.append(f"{word}（{reading}）— {gloss}" if reading
                         else f"{word} — {gloss}")
        if data.get("sentence_translation"):
            lines.append(str(data["sentence_translation"]).strip())
        if data.get("usage_note"):
            lines.append(str(data["usage_note"]).strip())
        back_extra = "\n".join(x for x in lines if x)
    except Exception:
        pass  # fallback card still gets made
    front = sentence.replace(word, "＿＿", 1) if word else sentence
    back = sentence + ("\n" + back_extra if back_extra else "")
    with session_scope() as s:
        if _card_exists(s, user, "cloze", front):
            return False
        state, due = fsrs_adapter.new_state()
        s.add(Card(user=user, language=language, item_type="pattern",
                   item_id=lexeme_id or 0, card_type="cloze", front=front,
                   back=back, context_ref=context_ref,
                   fsrs_state=state, due=due))
    return True


def revise_card(user: int, language: str, card_id: int, request: str,
                llm: Llm | None = None) -> dict:
    """✎ in flashcard review: describe a change ('add a few example
    sentences'), the LLM rewrites the card, the student previews and
    confirms. NOTHING is written here — /api/cards/update applies exactly
    the previewed text after the student keeps it."""
    from app.engine import envelope as eng_envelope
    from app.services import languages
    request = (request or "").strip()[:300]
    if not request:
        return {"error": "empty"}
    with session_scope() as s:
        c = s.get(Card, card_id)
        if c is None or c.user != user:
            return {"error": "no card"}
        front, back, ctype = c.front, c.back, c.card_type
        native = languages.native_name(s, user)
    lang_name = language_registry.name_en(language)
    cloze_note = ""
    if ctype == "cloze":
        cloze_note = ("The front is a cloze: keep the ＿＿ blank and never "
                      "reveal the hidden word on the front. The back's FIRST "
                      "line must remain the full target-language sentence "
                      "(it is read aloud on flip).\n")
    try:
        raw = (llm or _default_llm)([{"role": "user", "content":
            f"You edit ONE {lang_name} flashcard to a student's request.\n"
            f"CARD TYPE: {ctype}\n"
            f"CURRENT FRONT:\n{front}\n"
            f"CURRENT BACK:\n{back}\n"
            f"THE STUDENT'S REQUEST: {request}\n"
            + cloze_note +
            "Apply the request; keep everything they did not ask to change. "
            f"Explanations and glosses in {native}; example sentences in "
            f"{lang_name}, each with a short {native} translation. Keep it "
            "a flashcard, not an essay.\n"
            'Reply ONLY JSON: {"front": "...", "back": "..."}'}])
        data = eng_envelope.parse_llm_json(raw)
        new_front = str(data.get("front") or "").strip()[:500]
        new_back = str(data.get("back") or "").strip()[:1500]
    except Exception:
        new_front = new_back = ""
    if not new_front or not new_back:
        return {"error": "revision unavailable — try wording it differently"}
    return {"ok": True, "front": new_front, "back": new_back}


def tl_definition(user: int, language: str, lexeme_id: int,
                  llm: Llm | None = None) -> dict:
    """📖 in the popover: define the word IN the target language, built
    from words the learner already knows (not strictly — ultra-common glue
    words are allowed). Cached per lexeme forever; lock hygiene as usual."""
    from app.core.db import get_state, set_state
    from app.engine import envelope as eng_envelope
    from app.services import frontier
    key = f"tl_def:{language}:{lexeme_id}"
    with session_scope() as s:
        cached = get_state(s, key)
        if cached:
            return {"definition": cached, "cached": True}
        lx = s.get(Lexeme, lexeme_id)
        if lx is None:
            return {"error": "unknown word"}
        lemma, reading = lx.lemma, lx.lemma_reading
        # the meaning most actually met, not the first one recorded
        sense = lexicon.commonest_sense(s, lx.id)
        gloss = sense.gloss_native if sense else ""
        known = "・".join(w.lemma for w in frontier.frontier(
            s, 80, "known-only", language, user))
    lang_name = language_registry.name_en(language)
    try:
        raw = (llm or _default_llm)([{"role": "user", "content":
            f"Write a learner's dictionary definition of the {lang_name} "
            f"word 「{lemma}」（{reading}） meaning \"{gloss}\" — IN "
            f"{lang_name} itself, 1–2 short simple sentences.\n"
            f"STRONGLY prefer words from this list the learner already "
            f"knows: {known or '(none yet — use only ultra-common words)'} "
            "— other very common words are allowed when needed, rare words "
            "are not.\n"
            f"Never use 「{lemma}」 itself inside the definition. No "
            "translations, no romanization.\n"
            'Reply ONLY JSON: {"definition": "..."}'}])
        definition = str(eng_envelope.parse_llm_json(raw)
                         .get("definition") or "").strip()[:300]
    except Exception:
        definition = ""
    if not definition:
        return {"error": "definition unavailable"}
    with session_scope() as s:
        set_state(s, key, definition)
    return {"definition": definition, "cached": False}


def custom_card(user: int, language: str, fragment: str, request: str,
                context_text: str = "", teacher_note: str = "",
                context_ref: str = "", llm: Llm | None = None) -> dict:
    """Point at a sentence and describe the card you want ('a card for the
    まるで…みたいに pattern') — the LLM designs it, it lands in the due
    queue, and a named grammar pattern registers in the grammar registry.
    Born from ask-teacher: its answers teach structures that are spans,
    not clickable words, so they had no capture path."""
    from app.engine import envelope as eng_envelope
    from app.services import fsrs_adapter, languages
    fragment = fragment.strip()[:200]
    request = request.strip()[:300]
    if not fragment and not request:
        return {"error": "empty"}
    with session_scope() as s:
        native = languages.native_name(s, user)
    lang_name = language_registry.name_en(language)
    front = fragment or request
    back = teacher_note or request
    grammar_id = ""
    try:
        raw = (llm or _default_llm)([{"role": "user", "content":
            f"You design ONE flashcard for a {lang_name} student, to their "
            "own spec.\n"
            + (f"They were reading this from their teacher: "
               f"{context_text[:600]}\n" if context_text else "")
            + (f"They highlighted: 「{fragment}」\n" if fragment else "")
            + (f"A teacher's assistant had explained: {teacher_note[:600]}\n"
               if teacher_note else "")
            + f"THE STUDENT'S REQUEST: {request or 'a useful card teaching what this fragment shows'}\n"
            "Make exactly the card they asked for. front = what they see "
            f"first (keep it in {lang_name} where possible; use ＿＿ for a "
            "cloze blank if that fits); back = the answer/explanation in "
            f"{native}, short and concrete, with the {lang_name} answer "
            "first if the front is a prompt to produce. If the card teaches "
            "a NAMED grammar pattern, give a canonical id for it.\n"
            "Reply ONLY JSON: {\"front\": \"...\", \"back\": \"...\", "
            "\"grammar_id\": \"<canonical-id like まるで-みたいに, or null>\"}"}])
        data = eng_envelope.parse_llm_json(raw)
        if (data.get("front") or "").strip() and (data.get("back") or "").strip():
            front = str(data["front"]).strip()[:500]
            back = str(data["back"]).strip()[:1000]
        gid = data.get("grammar_id")
        if isinstance(gid, str):
            grammar_id = gid.strip()[:60]
    except Exception:
        pass  # fallback card: fragment front, note/request back
    if not back:
        return {"error": "nothing to put on the card"}
    with session_scope() as s:
        if _card_exists(s, user, "custom", front):
            return {"ok": True, "duplicate": True, "front": front, "back": back}
        state, due = fsrs_adapter.new_state()
        s.add(Card(user=user, language=language, item_type="pattern",
                   item_id=0, card_type="custom", front=front, back=back,
                   context_ref=context_ref, fsrs_state=state, due=due))
        if grammar_id and grammar_id.lower() not in ("null", "none"):
            from app.engine.identity import _ensure_grammar
            _ensure_grammar(s, language,
                            {"id": grammar_id, "surface_span": fragment})
    return {"ok": True, "front": front, "back": back,
            "grammar_id": grammar_id or None}


def phrase_card(user: int, language: str, phrase: str, context_text: str = "",
                context_ref: str = "", llm: Llm | None = None) -> bool:
    """Highlighted phrase → recall card (front = the phrase, back = what it
    means). Replaces the popover's old 'this phrase' learn intent."""
    from app.engine import envelope as eng_envelope
    from app.services import fsrs_adapter
    from app.services import languages
    phrase = phrase.strip()
    if not phrase:
        return False
    with session_scope() as s:
        if _card_exists(s, user, "phrase", phrase):
            return False
        native = languages.native_name(s, user)
    reading_help = language_registry.features(language).get("reading_help", "")
    back = _containing_sentence(context_text, phrase) if context_text else ""
    try:
        raw = (llm or _default_llm)([{"role": "user", "content":
            "A language student highlighted a phrase to learn it as a "
            "flashcard.\n"
            f"PHRASE: {phrase}\n"
            + (f"IT APPEARED IN: {context_text[:600]}\n" if context_text else "")
            + "Reply ONLY JSON: "
            f'{{"translation": "<the phrase in {native}, natural>", '
            f'"reading": "<reading of the phrase as {reading_help}; NEVER '
            'romanization for non-Latin scripts; empty if the script needs '
            'none>", '
            '"note": "<one short note on nuance/register/when to use it, '
            'or empty>"}'}])
        data = eng_envelope.parse_llm_json(raw)
        lines = []
        if data.get("reading"):
            lines.append(str(data["reading"]).strip())
        if data.get("translation"):
            lines.append(str(data["translation"]).strip())
        if data.get("note"):
            lines.append(str(data["note"]).strip())
        if lines:
            back = "\n".join(x for x in lines if x)
    except Exception:
        pass  # fallback: back = the sentence it came from
    with session_scope() as s:
        if _card_exists(s, user, "phrase", phrase):
            return False
        state, due = fsrs_adapter.new_state()
        s.add(Card(user=user, language=language, item_type="pattern",
                   item_id=0, card_type="phrase", front=phrase, back=back,
                   context_ref=context_ref, fsrs_state=state, due=due))
    return True
