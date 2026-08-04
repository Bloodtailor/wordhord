# modules/beginner-wing — the playroom

## Purpose

The true-zero learner's whole world: the Script Garden (audio-only sound↔symbol binding), the 11
wing games, and Home's Basics view. The **framework** lives here; the **content** is authored per
language in the language module's `content/wing/` folder and read through
`app/platform/language_content.py` (Aaron, Q2). Nothing in this module generates content on
demand, with two deliberate exceptions (below). [`AUTHORING.md`](AUTHORING.md) is the brief that
replaced the generators — it is how a new language gets its wing content written.

## Ownership

| Path | What it is |
|---|---|
| `manifest.py` | Two rooms: `garden` and `games`, both always-on, both `home: False` (they live on the Basics view, not the unlock tree). |
| `router.py` | Composes the three sub-routers; the only thing the registry mounts. |
| `garden.py` | Script Garden. Symbols ride `knowledge_state` (`item_type='symbol'`); curriculum from `script_service` (hook → authored `script.json` → legacy cache). Lesson sizes (`LESSON_NEW`/`LESSON_REVIEW`) are the room's own. |
| `games.py` | The 11 games' API: pool words, evidence (client sends a SENSE), Simon, Weather, authored rounds, Picture Talk, Story Weaver, the `GAMES` table (id → emoji/name/blurb/min). |
| `dashboard.py` | `/api/wing/home` — Home's Basics view as a rendered fragment. Owns `GRADUATION` (the wing's own preconditions for opening the main app, per the A2 reasoning). |
| `templates/` | `garden.html`, `games_hub.html`, `game.html`, and `wing_dashboard_body.html` (the fragment — no `<script>` tags; injected scripts never run, so Home wires the door by delegation). |
| `static/` | `game-kit.js` (shared machinery + `UIW`, the authored TL chrome off `game.html`'s `data-ui`), `games-match.js`, `games-turns.js`, `games.js`. **Load order is the contract** — kit, game files, then `games.js`; `game.html` is where it is written down. |
| `AUTHORING.md` | The content brief: every file a language ships, schemas, quality rules. |

## Local Contracts

- **Content is authored, never generated (Q2).** A language with no `wing/*` files gets an honest
  empty state: `notInstalled(...)` in the client, `unavailable` from the API, never invented
  content. The two exceptions are **Picture Talk** (a real generated image, questions grounded in
  what Gemini vision actually sees — Aaron's 2026-07-13 ask) and **Story Weaver** (a story that
  follows the learner's picks); both are interactive by nature and still call the model live.
- **Every game is open from day one** (`GAMES` min = 0, sponsor 2026-07-09): a game that needs
  words the student lacks says so inside (`needWords`), never with a lock.
- **No romanization in the Garden, ever.** Lone-symbol TTS is a trap: the authored `sound` fields
  carry elongated/carrier forms (see AUTHORING.md and `modules/lang-ko/AGENTS.md`).
- **The dashboard is a fragment, not a page.** Home fetches `/api/wing/home` into its mount point;
  tiles use inline `onclick` (attributes survive `innerHTML`), and `#grad-door`/`#self-serve` are
  wired by delegation in `home.html`. Graduation itself stays core (`/api/home/graduate` flips
  `Profile.wing_stage`); this module only decides when the door shows.
- **Weather answers are facts about the student** — they append to the student-facts document.
  The day's question count is the length of the authored `questions` list, nothing else.
- **Hidden Object places 3 copies of each target and requires all 3, with a legend** — the
  one-real-instance version was unfair. Picture Talk generates its image synchronously because
  the question-writer needs the actual pixels.
- **Rounds are served fresh from disk** (random batch per play), so a revised content file takes
  effect without a reset. Fork's `HERO` placeholder is substituted server-side with the learner's
  chosen companion.

## Verification

`pytest` (deletion coverage for both rooms is in `tests/test_modules.py`; the content seam in
`tests/test_language_content.py`). Then play it: a Garden lesson end-to-end, one match game and
one turn game under ja, and the same under a language with no wing content — every game must show
its honest empty state, never a blank panel. `tests/e2e_synthetic.py` drives placement → garden →
basics chat → a wing game on a fresh DB, which is exactly the authored-content path.

## Child DOX Index

No children.
