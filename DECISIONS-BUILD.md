# DECISIONS-BUILD — blocked-decision log (what · why · how to reverse)

One line per decision made where a spec was silent, per the ultracode protocol. Newest last.

- **.env resolution: repo-local `wordhord/.env` wins, else parent project-root `.env`.** Why: keys already live at project root ("existing .env at project root"); repo hygiene wants the repo itself keyless. Reverse: change `ENV_SEARCH_PATHS` in `app/core/config.py`.
- **Python: venv from `py -3` launcher (3.12 on this machine), floor 3.10.** Why: both present; 3.10 syntax used nowhere. Reverse: edit run.bat.
- **FSRS: pinned `fsrs` PyPI package (py-fsrs), per build-scrutiny "pinned Python library".** Reverse: swap `services/fsrs_adapter.py`.
- **TTS voice: resolved live from the account's ElevenLabs voice list (first voice) when language.settings.teacher_voice is unset; persisted to app_state.** Why: no voice IDs may be invented; voice *taste* is a TOUR item. Reverse: set teacher_voice in Settings.
