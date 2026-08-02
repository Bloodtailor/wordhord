# Wordhord ⛰️

**A local-first AI language-learning platform.** A per-word, per-skill,
evidence-based map of what you actually know — and the classic techniques
(graded reading, shadowing, cloze, Pimsleur-style audio, eavesdropping on
natives…) generated fresh against it, about things you actually care about.

Japanese fully built; Korean, German, and Spanish generate their own
materials on first start. Your keys, your machine, your words. MIT.

## Quickstart (clone → keys → studying, ~15 minutes)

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

Every generated sentence passes a validated annotation envelope — the UI
knows what every word on screen is, which is why lookup, furigana, and
evidence tracking work everywhere for free.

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
.venv\Scripts\python -m pytest tests\           # fixtures + hygiene gates
.venv\Scripts\python -m tests.e2e_synthetic     # two synthetic students, fresh db
.venv\Scripts\python -m app.main --server-only  # browser dev mode
.venv\Scripts\python -m app.audits              # re-run content audits (V-1..V-9)
```

Hobby-maintained, no SLA, PRs welcome. MIT license.
