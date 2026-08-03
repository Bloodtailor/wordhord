# prompts — the model instructions

## Purpose

Every prompt is a versioned repo artifact, not a string in the code. `engine/prompts.py` loads
`prompts/{lang}/{task}.md` and falls back to `prompts/shared/{task}.md`.

**That fallback IS multi-language support.** A new language needs a settings object in
`services/languages.py` and nothing else; it runs the shared set immediately. Japanese has
hand-tuned overrides only where it has earned them.

This folder is the **core** set. A drop-in module keeps its own prompts in
`modules/*/prompts/`, laid out identically; `prompts.roots` searches here first and the modules
after. A module **adds** tasks and never shadows one of these — a same-named module prompt would
silently never load, so the collision is a failing test (`tests/test_modules.py`).

## Ownership

- `shared/` — the generic set every language runs, plus the two includes
  `_envelope_schema.md` and `_rulebook_generic.md`.
- `ja/` — 19 Japanese overrides, plus `_rulebook.md` (the ja-0.1 conventions, mirrored in code by
  `engine/rulebook.py`). Tasks with no `ja/` file resolve to `shared/` on purpose — including
  `chips_only`, `facts_update`, `profile_update`, `hoard_portrait`, the four drill-set prompts,
  and `generate_script`.

`engine/prompts.py` auto-fills `LANGUAGE_NAME` and `READING_HELP`; the rest of the variables are
the caller's.

## Local Contracts

- **Any prompt used with DeepSeek `json_mode=True` must literally contain the word "json"**
  (case-insensitive) or the API returns HTTP 400. The failure is invisible — generation errors are
  swallowed as graceful degradation, so the only symptom is empty output. Grep before shipping.
- **Every generating prompt emits an envelope**, per `_envelope_schema.md`. There is no
  write-plain-text task.
- **Reasoning fields come first.** Where a prompt asks the model to plan (the reader prompts'
  `plan` field), the plan is required *before* the prose — autoregressive models must reason before
  they produce.
- **Reading help is never romanization.** Prompts must ask for the language's own reading system;
  a phrase-card prompt once returned romaji because it wasn't explicit.
- Adding a rulebook rule means editing **both** `ja/_rulebook.md` and `engine/rulebook.py`. They
  are two halves of one contract.

## Work Guidance

Add new tasks to `shared/` first. Only create a `ja/` override when Japanese genuinely needs
different instructions — an override is a maintenance obligation in two places forever.

Changing a prompt is a behavior change: re-run `tests/e2e_synthetic.py`, not just the unit suite.

## Verification

`pytest tests/` covers prompt loading and fallback. Prompt *output* quality is verified by running
the affected room live against a copy of the real database.

## Child DOX Index

No children. `ja/` and `shared/` are owned here directly.
