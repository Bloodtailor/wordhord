# DECISIONS-BUILD — blocked-decision log (what · why · how to reverse)

One line per decision made where a spec was silent, per the ultracode protocol. Newest last.

- **.env resolution: repo-local `wordhord/.env` wins, else parent project-root `.env`.** Why: keys already live at project root ("existing .env at project root"); repo hygiene wants the repo itself keyless. Reverse: change `ENV_SEARCH_PATHS` in `app/core/config.py`.
- **Python: venv from `py -3` launcher (3.12 on this machine), floor 3.10.** Why: both present; 3.10 syntax used nowhere. Reverse: edit run.bat.
- **FSRS: pinned `fsrs` PyPI package (py-fsrs), per build-scrutiny "pinned Python library".** Reverse: swap `services/fsrs_adapter.py`.
- **TTS voice: resolved live from the account's ElevenLabs voice list (first voice) when language.settings.teacher_voice is unset; persisted to app_state.** Why: no voice IDs may be invented; voice *taste* is a TOUR item. Reverse: set teacher_voice in Settings.
- **No-raw-text law, batch form: multi-word generated strings (game rounds, placement sentences/dialogues, weaver stories) pass `annotate_batch` (one LLM call per cached batch → validated envelopes → pool). Single-word items (pool words, placement vocab, garden symbols) resolve identity directly via `identity.resolve_token` — a one-token envelope's degenerate case.** Why: full per-string annotate calls would multiply latency/cost for content whose identity work is already done at the word level. Reverse: route singles through annotate_batch too (one-line change in each generator).
- **✎ "queue this pattern" creates a recall Card directly (front=student sentence, back=native way).** Why: queue table is lexeme-keyed; the sentence pair IS the reviewable artifact. Reverse: add a pattern queue table.
- **WebView2 launches with `--use-fake-ui-for-media-stream` (mic permission auto-granted with the real device).** Why: local single-user app; Chromium's permission dialog inside pywebview is fiddly (the known YELLOW risk). Reverse: drop the flag in app/main.py open_window.
- **In-session identity arbiter is heuristic-only (senses accrete, near-misses split flagged-unverified); LLM arbitration lives in `identity.llm_arbiter` for offline/batch use.** Why: an LLM call inside an open SQLite write transaction deadlocks the spend ledger (measured live). Reverse: pass `llm_arbiter` explicitly where a session isn't held.
- **spend.record buffers in memory on lock collision, flushes on next call.** Why: the meter must never block or lose a row. Reverse: none needed.
