"""Pitch Focus — V-4 data-gated. Tonight's measurement: 60% two-model
agreement (bar: 95%) ⇒ the room hides with its honest banner. If a future
re-audit passes, the minimal-pairs room opens (contour row in the popover
stays out until then — no unverified pitch data, ever)."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.db import get_state, session_scope
from app.services import localization
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "pitch",
    "title": "Pitch",
    "emoji": "🎵",
    "href": "/pitch",
    "kind": "room",
    "wing": "main",
    "unlock": {"familiar_plus": 50},
    "home": True,
    "gate": "audit_v4",
}


@router.get("/pitch", response_class=HTMLResponse)
def page(request: Request):
    with session_scope() as s:
        v4 = get_state(s, "audit_v4") or {}
        banner = localization.t(s, "pitch.hidden")
        return render.page(request, s, "pitch.html", active="pitch",
                           v4_pass=bool(v4.get("pass")),
                           v4_agreement=v4.get("agreement"),
                           banner=banner)
