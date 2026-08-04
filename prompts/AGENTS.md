# prompts — the model instructions

## Purpose

Every prompt is a versioned repo artifact, not a string in the code. `app/engine/prompts.py` looks
for `{lang}/{task}.md` and falls back to `shared/{task}.md`.

**That fallback IS multi-language support.** A new language needs a settings object in
`app/services/languages.py` and nothing else; it runs the shared set immediately. A language earns
hand-tuned overrides by needing them — and it ships them in its own module.

This folder is the **core** set. A drop-in module keeps its own prompts in `modules/*/prompts/`,
laid out identically, and the search runs on two axes:

- **`{lang}/` beats `shared/`, from ANY root.** That is the layering above, and it does not care
  which folder the language pack sits in — Japanese's is `modules/lang-ja/prompts/ja/`.
- **Within a tier, core is searched first and a module may not shadow.** A module prompt at the
  same tier and task name would silently never load, so the collision is a failing test
  (`tests/test_modules.py`), not a precedence rule to remember.

## Ownership

- `shared/` — the generic set every language runs, plus the two includes
  `_envelope_schema.md` and `_rulebook_generic.md`.
- **There is no `ja/` here.** Japanese's 19 overrides and its `_rulebook.md` moved to
  `modules/lang-ja/prompts/ja/` in Step 8, with the rest of the language. Tasks with no ja file
  still resolve to `shared/` on purpose — including `chips_only`, `facts_update`,
  `profile_update`, `hoard_portrait`, and the four drill-set prompts. (The three wing generators —
  `generate_script`, `generate_wing_pool`, `generate_wing_rounds` — were deleted in Step 9 ①: the
  wing's content is authored per language now, per `modules/beginner-wing/AUTHORING.md`.)

`app/engine/prompts.py` auto-fills `LANGUAGE_NAME` and `READING_HELP`; the rest of the variables are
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
- Adding a rulebook rule means editing **both** halves of the language module's rulebook — for
  Japanese, `modules/lang-ja/prompts/ja/_rulebook.md` and `modules/lang-ja/rulebook.py`. The prompt
  text and the post-processor are one contract.

## Work Guidance

Add new tasks to `shared/` first. Only create a language override when that language genuinely
needs different instructions — an override is a maintenance obligation in two places forever, and
it belongs in the language's module, not here.

Changing a prompt is a behavior change: re-run `tests/e2e_synthetic.py`, not just the unit suite.

## Verification

`pytest` covers prompt loading, the two-axis search order, and the collision gate. Prompt *output* quality is verified by running
the affected room live against a copy of the real database.

## Child DOX Index

No children. `shared/` is owned here directly. A language's own pack is owned by its module, whose
rail the project rail indexes.
