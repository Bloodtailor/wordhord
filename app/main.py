"""Wordhord entrypoint — FastAPI mounted in a pywebview window.

Modes:
  python -m app.main                → windowed app (the product)
  python -m app.main --server-only  → dev server for browser verification
  python -m app.main --spike        → stage-2 plumbing spike: opens the spike
                                      page in the real WebView2 window, waits
                                      for self-reported results, prints them.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core import config
from app.core.db import init_db, session_scope, get_state, set_state


def create_app() -> FastAPI:
    init_db()
    app = FastAPI(title="Wordhord")

    from app.web.routes import spike
    app.include_router(spike.router)

    # Activity routers land per build stage; import guarded so a broken room
    # never takes the whole house down.
    for name in ("word_services", "chat", "onboarding", "placement", "home",
                 "garden", "basics_chat", "games", "drills", "flashcards",
                 "black_book", "reader", "atlas", "settings", "dojo",
                 "pimsleur", "listening", "eavesdropper", "kanji_genesis",
                 "islands", "journal", "roleplay", "bidirectional", "goldlist",
                 "daily_set", "pitch", "karaoke", "media", "dev"):
        try:
            mod = __import__(f"app.web.routes.{name}", fromlist=["router"])
            app.include_router(mod.router)
        except ModuleNotFoundError:
            continue

    app.mount("/static", StaticFiles(
        directory=str(config.REPO_ROOT / "app" / "web" / "static")), name="static")

    from app.services import scheduler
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


def spike_mode():
    start_background_server()
    with session_scope() as s:
        set_state(s, "spike_results", {})

    done = threading.Event()

    def watch():
        for _ in range(120):
            time.sleep(1)
            with session_scope() as s:
                res = get_state(s, "spike_results", {})
            if res.get("sse") and res.get("mic"):
                break
        done.set()
        import webview
        for w in webview.windows:
            w.destroy()

    threading.Thread(target=watch, daemon=True).start()
    open_window("/spike")
    done.wait(timeout=125)
    with session_scope() as s:
        res = get_state(s, "spike_results", {})
    print("SPIKE RESULTS:", json.dumps(res, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server-only", action="store_true")
    ap.add_argument("--spike", action="store_true")
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()
    if args.port:
        config.PORT = args.port
    if args.spike:
        spike_mode()
    elif args.server_only:
        run_server(create_app())
    else:
        start_background_server()
        open_window("/")


if __name__ == "__main__":
    sys.exit(main())
