"""The wing's one router, composed from its three concepts (rule 4):
the Garden binds sounds, the games grow words, the dashboard is Home's
Basics view. The registry mounts this and nothing else."""
from __future__ import annotations

from fastapi import APIRouter

from . import dashboard, games, garden

router = APIRouter()
for _sub in (garden.router, games.router, dashboard.router):
    router.include_router(_sub)
