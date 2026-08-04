# Wordhord modules

Every activity that is not the core of the app is a folder in this directory, and the folder is
the whole story:

- **Install** a module by dropping its folder here and restarting the app.
- **Uninstall** it by deleting the folder. The app boots, Home shows no tile, no link points at
  it, nothing pre-generates for it, and nothing crashes.
- **Your data survives.** A module that owns tables leaves them dormant in the database when the
  folder goes; reinstall the folder and everything is still there. Learner evidence never lived
  in the module to begin with.

There is no package manager and no install step on purpose — a module is code you can read,
carried in a folder you can see.

## What a module is

```
modules/<id>/              the folder name IS the module id
  manifest.py              the ONLY required file — the module's declaration
  router.py                its FastAPI routes (room modules)
  hooks.py                 a language's behaviour (language modules)
  models.py                its own tables + ensure_tables() (additive-only)
  buffers.py               pre-generation it wants the scheduler to keep full
  templates/  static/      its screens; static/client.js loads on EVERY page
  prompts/                 its prompt pack ({lang}/ over shared/)
  content/                 its authored data
  tests/                   run by a bare `pytest`
  AGENTS.md                its working contract
```

A **room** manifest declares id, title, emoji, href, and its own unlock precondition — the
threshold is what the activity needs to function, so it belongs to the activity, and there is no
central table to edit. A **language** manifest declares `language: "<code>"` and ships behaviour
(`hooks.py`) and/or authored content (`content/`) — `lang-ja` is a full language with its own
room; `lang-ko` is a curriculum in a folder. One manifest may be a list and declare several
things.

Nothing in the app imports a module. Discovery is by name off the filesystem — manifests,
templates, static, prompts, content, buffers — which is exactly what makes deletion safe.

## The rules that keep it safe

Binding versions live in [`AGENTS.md`](AGENTS.md); the shape:

- A module never imports another module, and never imports a core room.
- Shared spine tables are reached through `app/services/` only; a module may own its OWN tables.
- A module adds to shared surfaces through seams (popover sections, `client.js`, buffers) — never
  by patching core.
- A module says what to generate; core decides whether money may be spent.

Versioning is the manifest: a module that needs to say what it is says it there. Updating a
module is replacing its folder.
