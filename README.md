# Wordhord ⛰️

**A local-first AI language-learning platform.** A per-word, per-skill,
evidence-based map of what you actually know — and the classic techniques
(graded reading, shadowing, cloze, Pimsleur-style audio, eavesdropping on
natives…) generated fresh against it, about things you actually care about.

Your keys, your machine, your words. MIT.

![The Hoard — the home screen, showing a portrait of what you can talk
about, per-skill CEFR estimates, and the unlock
tree](docs/screenshots/home-hoard.png)

## Languages, honestly

**Japanese is fully built** — every room, an authored Beginner Wing, its
own kanji map and rulebook. **Korean** adds a hand-written Hangul
curriculum for the Script Garden; its Beginner Wing games are unauthored
and the app says so rather than faking them. **German and Spanish** run
the core rooms — chat, cards, drills, reader, listening, placement — off
the shared prompt pack, with no beginner content pack yet.

Every language generates its own material against your own evidence; what
differs is how much is *authored* rather than generated. Where a language
has nothing for a room, that room tells you so instead of serving
something hollow.

## Quickstart (clone → keys → studying, ~15 minutes)

**Built and tested on Windows** — `run.bat` is the supported path. macOS
and Linux should work (Python, FastAPI, and pywebview are all
cross-platform) but are untested, and pywebview needs a system webview
backend there; use `python -m app.main --server-only` and a browser if the
window won't open.

1. **Install Python 3.10+** (python.org — check "Add to PATH").
2. **Clone or download** this repository.
3. **Keys:** copy `.env.example` to `.env` and paste your keys.
   Only DeepSeek is required (≈ $1–2/month heavy use); ElevenLabs adds
   voice and sound effects, Gemini adds cross-checking and illustrations.
4. **Double-click `run.bat`.** First run builds a private Python
   environment (~a minute), then the window opens on onboarding: pick your
   languages, test your keys, take the short placement, start studying.

Everything lives in one portable folder (`data/`) — no cloud, no account,
no telemetry. Back it up from Settings whenever you like.

## What's inside

- **The Chat** — a teacher who remembers you, adapts from yes/no questions
  to real discussion, and never interrupts. Every message you send earns a
  rewrite card: mistakes get **✔ fixed up**, clean messages get **✨ +1**
  (one reachable step above your level). 🌐 translates any teacher turn;
  highlight any fragment and **🎓 ask about it** on the side.
- **The Beginner Wing** — Script Garden (sound↔symbol from zero, generated
  per language), Basics Chat (your language walking you into the target
  language, with translated reply chips), and eleven comprehensible-input
  games with generated illustrations, sound effects, and lookup on every
  word (press-and-hold, or the 🔍 look-up toggle).
- **The Hoard** — every word you master, with receipts: tap any word,
  anywhere, ever, and see what the app believes and why (the Atlas).
- **The rooms** — flashcards (FSRS, four genuinely different card types),
  four drills, graded reader with a Canon Shelf (浦島太郎 retold at *your*
  level), karaoke reading with word-level sync, extensive listening,
  shadowing dojo (with mic picker and test in Settings), Pimsleur-style
  audio, the Eavesdropper, language islands, journal, roleplay,
  translation, goldlist, kanji genesis.
- **Multiple languages, fully isolated** — switch from the sidebar; each
  language has its own hoard, teacher, garden, and media. **Restart any
  language from scratch** (everything archived first) and **restore any
  archived run exactly as it was** — flip between runs freely.
- **Dev Tools** (`/dev`) — trigger any event (words, unlocks, ceremonies,
  stage jumps) without the hours; every button writes real state.

## A look at it

![The Chat — furigana over the kanji you don't know yet, and a rewrite
card turning 好きです into 大好きです with the reason
why](docs/screenshots/chat-rewrite-and-furigana.png)

*The Chat. Furigana appears over what you haven't learned and drops off
what you have. Your own message earned a **✨ +1** rewrite — one reachable
step up, with the reason, not a correction.*

![Ask the teacher — a side panel explaining why there is no particle
between 音 and 合, without interrupting the
conversation](docs/screenshots/chat-ask-the-teacher.png)

*Highlight any fragment and ask about it on the side. The conversation
doesn't see this, so the lesson never derails the chat.*

![The Atlas — the full hoard as a grid of words, filtered by encountered,
learning, queued, familiar and mastered](docs/screenshots/atlas-words.png)

*The Atlas. Every word you have met, bucketed by what the app actually
believes — and every one of them clickable down to the evidence.*

![The Black Book — suggestions listing words that have slipped past you,
each with a count and an Add button](docs/screenshots/black-book.png)

*The Black Book: your nemesis words. The app **suggests** — "偶然 has
slipped past you 10 times" — and you decide. Suggestions never gate
anything.*

Every generated sentence passes a validated annotation envelope — the UI
knows what every word on screen is, which is why lookup, furigana, and
evidence tracking work everywhere for free.

![A word popover over 気持ち showing the reading, the meaning, "seen 11× ·
learning", and a "why this?" link](docs/screenshots/chat-word-popover.png)

*That is what "with receipts" means: tap any word anywhere and you get the
reading, the meaning, how many times you've met it, what the app believes
about it, and **why this?** — the evidence behind the belief.*

## Costs & honesty

The app self-meters every call (Atlas → Spend) with soft/hard caps in
Settings (persisted; a visible banner tells you when audio pauses at the
soft cap). Content that can be cached is cached forever; games and drills
play offline from a pre-generated pool. Where a capability failed its
audit (pitch-accent data: 60% cross-model agreement vs a 95% bar), the
room says so honestly instead of shipping unverified data.

## If something breaks

Read **[AGENTS.md](AGENTS.md)** — it maps the whole system, says where
every kind of state lives on disk, and lists the invariants. Each layer
has its own `AGENTS.md` with the traps specific to it; `docs/` holds the
design intent behind all of it.

## Development

```
.venv\Scripts\python -m pytest                  # the gate: 298 tests, ~16s
.venv\Scripts\python -m tests.e2e_synthetic     # two synthetic students, fresh db
.venv\Scripts\python -m app.main --server-only  # browser dev mode
.venv\Scripts\python -m app.audits              # re-run content audits (V-1..V-9)
```

Run `pytest` bare — `pytest.ini` sets `testpaths = tests modules`, so each
drop-in module's own tests run with the core suite. `pytest tests/` skips
them.

Hobby-maintained, no SLA, PRs welcome — see
[CONTRIBUTING.md](CONTRIBUTING.md). MIT license.
