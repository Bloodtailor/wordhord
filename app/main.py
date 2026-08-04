"""Wordhord entrypoint — FastAPI mounted in a pywebview window.

Modes:
  python -m app.main                → windowed app (the product)
  python -m app.main --server-only  → dev server for browser verification
"""
from __future__ import annotations

import argparse
import sys
import threading
import time

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core import config
from app.core.db import init_db


def create_app() -> FastAPI:
    init_db()
    app = FastAPI(title="Wordhord")

    # Rooms are DISCOVERED, not listed: the registry finds every route
    # module that carries a MANIFEST, so deleting a room's file removes it
    # from the app entirely — no tile, no threshold, no dead link.
    from app.web import registry

    # A module owns its tables (A4): `init_db` created core's, each module
    # creates its own, additively, and keeps its own version key. With the
    # folder gone the tables simply stay in the database with their rows.
    for models in registry.module_models():
        models.ensure_tables()

    for _name, router in registry.routers():
        app.include_router(router)

    # Composition root: the rooms own their unlock preconditions, and the
    # services layer is not allowed to import the web layer to read them.
    from app.services import unlocks
    unlocks.set_rules_provider(registry.unlock_rules)

    # Same shape for the language modules: `modules/lang-<code>/hooks.py`
    # sits on top of everything, and the engine and services reach it
    # through the seam in `app/platform/`, never by importing it.
    from app.platform import language_modules
    language_modules.set_provider(registry.language_module)

    # And for module-declared pre-generation buffers (the Reader's chapter
    # pipeline lives in its own folder; the scheduler still tops it up).
    from app.services import scheduler
    scheduler.set_buffers_provider(registry.module_buffers)

    app.mount("/static", StaticFiles(
        directory=str(config.REPO_ROOT / "app" / "web" / "static")), name="static")

    # A module's own JS/CSS, at /modules/<id>/static. `render.STATIC_VERSION`
    # scans these directories too, so a module's fixes bust the cache like
    # core's do.
    for static_dir in sorted((config.REPO_ROOT / "modules").glob("*/static")):
        module_id = static_dir.parent.name
        app.mount(f"/modules/{module_id}/static",
                  StaticFiles(directory=str(static_dir)),
                  name=f"static-{module_id}")

    scheduler.start_idle_loop()
    return app


def run_server(app: FastAPI):
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="warning")


def start_background_server() -> threading.Thread:
    app = create_app()
    t = threading.Thread(target=run_server, args=(app,), daemon=True)
    t.start()
    # wait for readiness
    import httpx
    for _ in range(100):
        try:
            httpx.get(f"http://{config.HOST}:{config.PORT}/api/health", timeout=1)
            return t
        except Exception:
            time.sleep(0.1)
    raise RuntimeError("server did not start")


def open_window(path: str = "/"):
    import os
    # Local single-user app: auto-grant mic permission in WebView2 so the Dojo
    # doesn't hit a Chromium permission dialog (DECISIONS-BUILD).
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                          "--use-fake-ui-for-media-stream "
                          "--autoplay-policy=no-user-gesture-required")
    import webview
    webview.create_window(
        "Wordhord", f"http://{config.HOST}:{config.PORT}{path}",
        width=1200, height=820, min_size=(900, 640),
        # pywebview blocks text selection by default — highlight-to-ask
        # (and copying anything at all) needs it on
        text_select=True)
    webview.start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server-only", action="store_true")
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()
    if args.port:
        config.PORT = args.port
    if args.server_only:
        run_server(create_app())
    else:
        start_background_server()
        open_window("/")


if __name__ == "__main__":
    sys.exit(main())
