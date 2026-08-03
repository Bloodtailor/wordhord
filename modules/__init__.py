"""Drop-in modules. Delete a folder here and the app carries on without it.

A module is discovered by `app/web/registry.py` (its `manifest.py`), mounted
by `app/main.py` (its `router.py` and `static/`), rendered through
`app/web/render.py` (its `templates/`) and read by `app/engine/prompts.py`
(its `prompts/`). Nothing in `app/` imports a module — that is the gate that
makes deletion safe, and `tests/test_architecture_law.py` holds it.

See `modules/AGENTS.md` for the contract.
"""
