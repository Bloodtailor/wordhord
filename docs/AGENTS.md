# docs — intent, not contracts

## Purpose

Why the app is the way it is: the thesis, the pedagogy, the voice, the map, the evidence, and the
history. These documents explain and constrain judgment. They are **not** the build contract — that
is the `AGENTS.md` chain starting at [`../AGENTS.md`](../AGENTS.md).

The split is deliberate. Docs that describe *how the code works* rot within days, because the code
moves and nobody rereads them. Docs that describe *what we are trying to build and why* stay true
for months. Only the second kind lives here.

## Ownership

| Doc | What it is | Binding? |
|---|---|---|
| `project-overview.md` | What the project is, its goals, success criteria, who it's for, scope, principles, cost posture. Read first. | Intent |
| `00-vision.md` | The thesis and the nine design principles. | Intent |
| `01-assessment-design.md` | **The pedagogy contract.** How the Chat teaches and measures at the same time: stance, the conversation loop, conduct rules, the register ladder, director mode, calibration, the evidence taxonomy. | **Yes** — binds `engine/twopass.py` and the `converse` prompts. Change this document before changing that behavior. |
| `04-experience-and-progression.md` | First run, placement, the Wing, the unlock tree, CEFR display, mastery. | Intent, with gates implemented in `core/config.py` |
| `app-map.md` | The master map: two wings and a spine, routing, the word lifecycle, the interconnection matrix. | Intent |
| `technique-catalog.md` | Every classic study method → how Wordhord realizes it. | Intent |
| `personas.md` | Five first-week narratives — acceptance tests in story form. | Intent |
| `copy-deck.md` | The voice: principles, banned words, actual strings. | **Partly** — the banned-word list is enforced by `services/localization.py:voice_check` and tested. |
| `measured-audits.md` | What the models can and cannot actually do, measured. The evidence behind the engine's design. | Evidence |
| `roadmap.md` | Queued decisions and standing work, carried out of the retired module plan: Aaron's taken-but-unbuilt decisions, his open questions, the small items. A session asked for "the next step" starts here. | Intent — decisions marked DECIDED are binding; OPEN ones are Aaron's |
| `history/` | The pre-build design record, and the retired module-refactor plan (`PLAN-modules.md`) with its full session log. Kept for context. | **No — archive.** May contradict the shipped app. |
| `screenshots/` | The images `README.md` embeds, captured from the real app. Kebab-case, named for the screen (`home-hoard.png`, `atlas-words.png`). | Evidence — see below |

## Local Contracts

- **Nothing here describes current code structure, file layout, function names, or schema.** That
  belongs in the owning `AGENTS.md`, next to the thing it describes, where the same edit touches
  both. A doc in this folder that starts naming modules has drifted into being a spec and should be
  moved or cut.
- **`history/` is never cited as law.** No `AGENTS.md` links to it as a rule. It describes intent
  during the build and does not match the shipped app.
- **`measured-audits.md` grows, it does not get rewritten.** It is a record of measurements. If a
  new measurement contradicts an old one, add it with what changed — do not quietly overwrite the
  old number.
- **`screenshots/` is public, and it is real.** These are the first thing a stranger sees on
  GitHub, so they are captured from the working app, never mocked up. Two consequences: a screen
  that changes shape leaves its screenshot lying, so re-capture it in the same change; and a
  capture carries whatever is on screen — check for keys, spend figures, file paths and anything
  personal **before** it is committed, because a public repo's history keeps it. Replace an image
  by overwriting the same filename so `README.md` never needs editing.

## Work Guidance

Before adding a document here, ask whether it is intent or mechanism. Mechanism goes in an
`AGENTS.md`. If the answer is "both," split it — that is what happened to the old architecture and
data-model docs.

The ratified game prototypes (`sound-safari.html`, `wing-arcade.html`) live in `prototypes/` one
directory *above* this repo and are outside version control. They are historical; the built games
supersede them.

## Verification

`tests/test_dox.py` checks that the schema version and repo paths named in any doc still exist.
It cannot check whether the intent is still true — that is a reading job, and it is the reason this
folder is small.

## Child DOX Index

No children. `history/` is owned here as an archive.
