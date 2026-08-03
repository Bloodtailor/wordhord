"""The canon — the catalogue of what there is to read, per language.

Genres and their famous works are generated once per language (seeded from
this module's own `content/<lang>/canon.json` where a hand-curated file
exists) and cached in `app_state`. "Suggest more" grows the same cache.

This is the module's service half: the router parses and returns, this file
holds the behaviour and is the only thing here that talks to a provider. No
session is held across a provider call (rail invariant 6) — the spend
ledger writes during one.
"""
from __future__ import annotations

import json
from pathlib import Path

from app.core.db import get_state, session_scope, set_state
from app.engine import envelope as eng_envelope
from app.engine import prompts
from app.platform import providers

SEED_DIR = Path(__file__).resolve().parent / "content"


def _key(lang: str) -> str:
    return f"reader_canon:{lang}"


def _draft(lang: str) -> dict | None:
    """One-time LLM bootstrap for a language with no seed file."""
    try:
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(lang, "generate_canon")}],
            json_mode=True, temperature=0.6, max_tokens=4000)["text"]
        data = eng_envelope.parse_llm_json(raw)
    except Exception:
        return None
    genres = data.get("genres") or []
    if not genres:
        return None
    return {"language": lang, "generated": True, "genres": genres}


def get(lang: str) -> dict:
    with session_scope() as s:
        cached = get_state(s, _key(lang))
    if cached is not None:
        return cached
    seed_path = SEED_DIR / lang / "canon.json"
    if seed_path.exists():
        canon = json.loads(seed_path.read_text(encoding="utf-8"))
    else:
        canon = _draft(lang) or \
            {"language": lang, "generated": False, "genres": []}
    save(lang, canon)
    return canon


def save(lang: str, canon: dict):
    with session_scope() as s:
        set_state(s, _key(lang), canon)


def regenerate(lang: str) -> dict:
    """Retry affordance for a failed first bootstrap — never fires when a
    real shelf already exists."""
    canon = get(lang)
    if canon.get("genres"):
        return {"ok": True, "genres": canon["genres"]}
    fresh = _draft(lang)
    if not fresh:
        return {"ok": False}
    save(lang, fresh)
    return {"ok": True, "genres": fresh["genres"]}


def add_works(lang: str, genre_id: str) -> dict:
    """LLM appends a few more works to one genre (dedupe by title/id)."""
    canon = get(lang)
    genre = next((g for g in canon.get("genres", [])
                  if g.get("id") == genre_id), None)
    if genre is None:
        return {"error": "unknown genre"}
    note = ("this genre has no safe named works — give ONE more original-in-"
            "spirit work, \"original\": true"
            if genre.get("original_spirit") else
            "named, safely public-domain works only (author dead 70+ years, "
            "or traditional/anonymous)")
    existing = "、".join(w.get("title", "") for w in genre.get("works", []))
    try:
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(
                lang, "generate_canon_works", N="4",
                GENRE_NAME=genre.get("name", ""),
                GENRE_NAME_EN=genre.get("name_en", ""),
                ORIGINAL_SPIRIT_NOTE=note, EXISTING_TITLES=existing)}],
            json_mode=True, temperature=0.7, max_tokens=1500)["text"]
        works = eng_envelope.parse_llm_json(raw).get("works") or []
    except Exception:
        return {"error": "suggestions did not come together — try again"}
    have_titles = {w.get("title") for w in genre.get("works", [])}
    have_ids = {w.get("id") for g in canon.get("genres", [])
                for w in g.get("works", [])}
    added = []
    for w in works:
        if not w.get("title") or w["title"] in have_titles:
            continue
        w["id"] = _unique(w.get("id") or "work", have_ids)
        have_ids.add(w["id"])
        have_titles.add(w["title"])
        genre.setdefault("works", []).append(w)
        added.append(w)
    if added:
        save(lang, canon)
    return {"ok": True, "genre": genre, "added": len(added)}


def add_genre(lang: str) -> dict:
    """LLM appends one genre not already on the shelf."""
    canon = get(lang)
    existing = "、".join(f"{g.get('name', '')} ({g.get('name_en', '')})"
                         for g in canon.get("genres", []))
    try:
        raw = providers.deepseek_chat(
            [{"role": "user", "content": prompts.load(
                lang, "generate_canon_genre", EXISTING_GENRES=existing)}],
            json_mode=True, temperature=0.8, max_tokens=1500)["text"]
        genre = eng_envelope.parse_llm_json(raw).get("genre") or {}
    except Exception:
        return {"error": "that one did not come together — try again"}
    if not genre.get("name") or not genre.get("works"):
        return {"error": "that one did not come together — try again"}
    if genre["name"] in {g.get("name") for g in canon.get("genres", [])}:
        return {"error": "the shelf already has that genre — try again"}
    genre["id"] = _unique(genre.get("id") or "genre",
                          {g.get("id") for g in canon.get("genres", [])})
    canon.setdefault("genres", []).append(genre)
    save(lang, canon)
    return {"ok": True, "genre": genre}


def _unique(wanted: str, taken: set) -> str:
    """The model reuses slugs; the shelf keys off them."""
    candidate, n = wanted, 2
    while candidate in taken:
        candidate = f"{wanted}_{n}"
        n += 1
    return candidate
