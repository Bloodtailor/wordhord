"""Liveness. `main.py` polls this to know the server is up before it opens
the window, and `tests/e2e_synthetic.py` does the same before it starts.

This is what remains of the stage-2 plumbing spike (SSE + mic probes, the
self-reporting /spike page, and a /dev/words render check that imported the
test suite into shipped code). The spike answered its questions in stage 2
and shipped for months afterwards; the answers live in DECISIONS-BUILD.
`/dev` is the room for reaching real state now.
"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()

MANIFEST = {
    "id": "health",
    "title": "Health",
    "emoji": "❤",
    "href": "/api/health",
    "kind": "core",
    "wing": "both",
    "unlock": {},
    "home": False,
}


@router.get("/api/health")
def health():
    return {"ok": True}
