# app/web — delivery

## Purpose

Turn services into pages. Server-rendered Jinja plus vanilla JS — no build step, no framework, no
bundler. Imports `app/services/`, `app/engine/`, `app/core/`.

## Ownership

- `render.py` — the Jinja environment, `build_nav`, `get_profile` (language resolution plus
  `services.profiles.active` — the query itself lives there), and `page()`, which **resolves
  the active language for every page** (and hands templates `lang`, `lang_features`,
  `teacher_name`). Also `lang_param`, the FastAPI dependency every route uses for its `lang`
  query parameter, and `STATIC_VERSION`, computed at import from the newest mtime in `static/`
  **and every `modules/*/static`**. The template loader is a `ChoiceLoader` over `templates/`
  then every `modules/*/templates`, so a room's page is found by plain name wherever the room
  lives — **core first**, so a module cannot shadow `base.html`. And `MODULE_CLIENT`: every
  `modules/*/static/client.js` (and `client.css`), which `base.html` loads on every page — the
  seam by which a module adds to a shared surface, found by name like everything else.
- `templates/` — 28 Jinja templates. `base.html` is the shell: sidebar, language switcher, toasts,
  the `？` help overlay, and the health banner. `_hoard_guide.html` is a partial.
- `static/` — `word_services.js`, `chat.js`, `ui.js`, `app.css`, and the wing games in four
  files: `game-kit.js` (everything the 11 games share, exposed as `GameKit` the way `WS` and `UI`
  are), `games-match.js` (point at the thing a word means: safari, pairs, karuta, odd-one-out,
  rush, hidden object), `games-turns.js` (a run of exchanges that builds something: weather, simon,
  picture talk, fork, weaver), and `games.js`, which is only `GameKit.start()`. **Load order is the
  contract** — kit, game files, then `games.js` — and `game.html` is where it is written down.
- `registry.py` — **a room is declared once, in its own file.** Every route module carries a
  `MANIFEST` (id, title, emoji, href, kind, wing, unlock, home, optional `gate`) and the registry
  discovers them; nothing lists the rooms. `main.py` mounts what it finds, Home builds its tree
  from it, and `services/unlocks.py` is handed `unlock_rules()` at the composition root. Deleting
  a room's file removes it everywhere — `tests/test_modules.py` proves it. A module serving
  several rooms (drills serves four) declares a list. Discovery is lazy because route modules
  import the registry back. Two places carry rooms and this is the only file that knows both:
  `routes/` for the core rooms, and `modules/*/` for the drop-ins, where `manifest.py` is
  required and `router.py` optional. Discovery there is by **name off the filesystem**, never an
  import in `app/` — that is what makes a folder deletable. A manifest with `kind: "language"` is
  not a room at all: it declares the language it serves and is reached through
  `language_module(code)`, which `main.py` hands to `platform/language_modules.py`. One folder may
  declare both: `modules/lang-ja/manifest.py` is a list holding the language AND Kanji Genesis.
  `module_models()` is the same discovery for a module's own tables — `main.py` calls
  `ensure_tables()` on each right after `init_db()` (A4), keyed by module id because a table can
  only be declared once on the metadata.
- `routes/` — one file per room. Has its own rail.

## Local Contracts

### Cache-busting is not optional

WebView2 caches static assets hard. Every asset tag must carry `?v={{ static_v }}`. Without it,
shipped fixes never run and the app silently serves last week's JS — this consumed an entire
session where every fix "didn't work" because none of them ever loaded. `STATIC_VERSION` is
computed at import, so **the server must actually restart** for a JS change to be picked up.
It scans module static directories too; a module left out of that scan would ship its fixes into
a cache that never expires, and `tests/test_modules.py` asserts it is in.

### `Element.append()` returns undefined

```js
parent.append(h("div")).style.color = "red";   // throws, kills the rest of the render
```

This broke nine rooms at once. Create the element, configure it, **then** append.
`tests/test_hygiene.py` greps for the pattern across `static/` and `templates/`.

### The page knows its language

`base.html` stamps it on the root as `data-tl`, and the JS reads it — `WS`'s internal `L(opts)`,
plus `chat.js` / `game-kit.js` / `ui.js`. Nothing falls back to a literal `"ja"` any more (that is a
failing test now); a surface that needs the language reads the page's, and a route that needs it
declares `lang: str = Depends(render.lang_param)`.

### The JS surface

- **The renderer is language-blind.** Two server-supplied fields do what a `=== "ja"` used to do
  inside it: a token's **`ruby`** says it has a reading layer (the `<ruby>` element is built) while
  **`furigana_show`** says whether the `<rt>` starts visible — both must exist, because the first
  tap on a hidden reading reveals it and the second opens the popover. And the popover's
  **`sections`** are the extra actions the *language* offers for that word (ja: "the kanji ▸"),
  decided server-side by `words.popover` asking the language module — and **drawn** by whichever
  module registered a renderer for that section id through `WS.registerSection`. Core knows no
  section by name: the 150-line Genesis view that used to sit inside `word_services.js` behind a
  `sec.id !== "kanji"` test is `modules/lang-ja/static/client.js` now.
- **`word_services.js` exports `WS`** — the renderer everything consumes:
  `renderEnvelope(el, envelope, opts)` for annotated content, `renderAnnotated(el, text, opts)`
  for plain strings (annotates once ever via the `ui_text` content-pool cache), `playAudio`,
  `closePopover`, `api`, `h`, and the section seam — `registerSection(id, draw)` plus
  `clearPopoverBody(pop)`, which is all a module needs to draw inside the popover.
  **Any surface that shows target-language text goes through `WS`** — that is how popover,
  furigana, mining, and evidence come for free.
- **The client sends a SENSE, never a channel name.** `{sense: "read" | "read_alone" | "hear" |
  "produce"}` on `/api/words/reveal` and `/api/games/evidence`; the server asks
  `language_registry.channel(lang, sense)`. `word_services.js` used to default to
  `read_kanji_ctx` — Japanese's name — for every language, and one wing game sent `read`, the
  stub languages', for a Japanese learner.
- **A room's name and href reach the client from the manifest**, never from a map in the JS.
  `home.py:_celebration` attaches them to every pending celebration; `home.html` and `ui.js` had
  three separate id→title/URL tables between them, which is a dead link waiting for the day a
  module folder is deleted.
- **`ui.js` exports `UI`** — toasts, the `？` overlays, `SFX`, `askAbout`, the health banner, the
  shared highlight tools (`data-hl` gives any element the 🎓 ask and 📇 learn-phrase floats), and
  the silent WebAudio keep-alive.
- **Audio plays through WebAudio at normal speed**, scheduled slightly ahead on the keep-alive
  context, because the Windows output pipeline wakes late and swallows the first ~0.5s. Slow
  replays keep `<audio>` for pitch preservation and set a real `playbackRate` — do not fork the
  server cache key by speed, which silently doubled ElevenLabs spend for clips that never actually
  slowed.

### Rendering rules

- Move nothing between DOM parents that other tabs re-render; **clone** shared partials into place.
  Sibling tabs run `innerHTML = ""` and will destroy a moved node.
- Token clicks inside interactive surfaces need `stopPropagation` so the surface's own handler
  (tap-to-speak, flip) still works.

## Work Guidance

Verify by driving the UI, not by checking that routes return 200. Every systemic breakage in this
app's history passed its route checks. Click through the screens the change touches, and read the
console — a half-rendered screen is almost always a JS exception mid-render.

`requestAnimationFrame` is suspended in a hidden document and the preview pane runs hidden. Drive
time-based logic from `timeupdate`; rAF is cosmetic only.

## Verification

`tests/test_hygiene.py` (the append footgun, plus pyflakes over `app/`). Browser preview for
anything visual.

## Child DOX Index

- [`routes/AGENTS.md`](routes/AGENTS.md) — every room: what it is, what it reads and writes, and
  the traps specific to it.

`render.py`, `templates/`, and `static/` are owned here directly.
