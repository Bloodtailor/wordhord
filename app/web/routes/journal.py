"""The Journal — write in Japanese; the teacher replies ONCE with content
(the one-content-reply rule). Prompts drawn from memories; per-entry
'keep this private' toggle skips memory extraction (a diary deserves it)."""
from __future__ import annotations

import threading

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.core.db import session_scope
from app.core.models import JournalEntry, Memory
from app.services import languages, memories, providers
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "journal",
    "title": "Journal",
    "emoji": "📔",
    "href": "/journal",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 200},
    "home": True,
}


@router.get("/journal", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        return render.page(request, s, "journal.html", active="journal")


@router.get("/api/journal/list")
def list_entries(user: int = 1, lang: str = Depends(render.lang_param)):
    with session_scope() as s:
        rows = s.execute(select(JournalEntry).where(
            JournalEntry.user == user, JournalEntry.language == lang)
            .order_by(JournalEntry.id.desc()).limit(30)).scalars().all()
        out = []
        for e in rows:
            reply = None
            if e.reply_content_id:
                from app.core.models import Content
                c = s.get(Content, e.reply_content_id)
                reply = c.text if c else None
            out.append({"id": e.id, "text": e.text, "reply": reply,
                        "private": e.private,
                        "ts": e.ts.strftime("%Y-%m-%d")})
        # a prompt from memories
        mems = [m.text for m in s.execute(select(Memory).where(
            Memory.user == user, Memory.language == lang,
            Memory.deleted == False,  # noqa: E712
            Memory.private == False,  # noqa: E712
            Memory.kind == "interest")).scalars()][:5]
    prompt = None
    if mems:
        import random
        prompt = f"きょうは「{random.choice(mems)[:40]}」について書いてみませんか？"
    return {"entries": out, "prompt": prompt}


@router.post("/api/journal/write")
async def write(req: Request):
    b = await req.json()
    user, lang = b.get("user", 1), languages.req_lang(b)
    text = (b.get("text") or "").strip()
    private = bool(b.get("private"))
    if not text:
        return {"error": "empty"}
    with session_scope() as s:
        entry = JournalEntry(user=user, language=lang, text=text,
                             private=private)
        s.add(entry)
        s.flush()
        entry_id = entry.id

    def worker():
        from app.engine import twopass
        from app.services import content_pool
        # retro-annotate for produce credit (the writing IS production)
        envs = twopass.annotate_batch([text], lang)
        with session_scope() as s2:
            e = s2.get(JournalEntry, entry_id)
            if envs and envs[0]:
                from app.engine import identity, rulebook
                from app.core import evidence
                identity.resolve_envelope(s2, envs[0], lang,
                                          context_ref=f"journal:{entry_id}")
                e.envelope = envs[0]
                for tok in envs[0].get("tokens", []):
                    if tok.get("lexeme_id") and rulebook.is_content_word(tok) \
                            and tok.get("pos") != "foreign":
                        evidence.post(s2, user=user, language=lang,
                                      item_type="lexeme",
                                      item_id=tok["lexeme_id"],
                                      channel="produce",
                                      signal="produce_success",
                                      activity="journal",
                                      context_ref=f"journal:{entry_id}")
        # ONE content reply (never a correction lecture)
        try:
            reply = providers.deepseek_chat([{"role": "user", "content":
                "A Japanese learner wrote this journal entry. Reply ONCE as "
                "their warm teacher — respond to the SUBSTANCE (one short "
                "paragraph of simple Japanese), never correct or grade. "
                f"ENTRY:\n{text[:1500]}"}],
                temperature=1.0, max_tokens=400)["text"].strip()
        except Exception:
            reply = ""
        if reply:
            r_envs = twopass.annotate_batch([reply], lang)
            with session_scope() as s2:
                if r_envs and r_envs[0]:
                    row = content_pool.store(s2, r_envs[0], "journal_reply",
                                             lang)
                    e = s2.get(JournalEntry, entry_id)
                    e.reply_content_id = row.id
        # facts extraction — appends lines to the facts document (the next
        # periodic maintenance pass tidies them), unless private
        if not private:
            try:
                with session_scope() as s2:
                    existing = memories.dossier(s2, user, lang)
                items = memories.extract_items(lang, existing,
                                               f"S (journal): {text}")
                with session_scope() as s2:
                    memories.append_facts(s2, user, lang,
                                          [it.get("text", "") for it in items])
            except Exception:
                pass

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "id": entry_id}


@router.get("/api/journal/entry/{entry_id}")
def entry(entry_id: int):
    with session_scope() as s:
        e = s.get(JournalEntry, entry_id)
        if not e:
            return {"error": "not found"}
        reply = None
        if e.reply_content_id:
            from app.core.models import Content
            c = s.get(Content, e.reply_content_id)
            reply = c.text if c else None
        return {"id": e.id, "text": e.text, "reply": reply}
