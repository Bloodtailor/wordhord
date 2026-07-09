# Wordhord ⛰️

**A local-first AI language-learning platform.** A per-word, per-skill,
evidence-based map of what you actually know — and the classic techniques
(graded reading, shadowing, cloze, Pimsleur-style audio, eavesdropping on
natives…) generated fresh against it, about things you actually care about.

Japanese first. Multi-language by construction. Your keys, your machine,
your words. MIT.

## Quickstart (clone → keys → studying, ~15 minutes)

1. **Install Python 3.10+** (python.org — check "Add to PATH").
2. **Clone or download** this repository.
3. **Keys:** copy `.env.example` to `.env` and paste your keys.
   Only DeepSeek is required (≈ $1–2/month heavy use); ElevenLabs adds
   voice, Gemini adds cross-checking.
4. **Double-click `run.bat`.** First run builds a private Python
   environment (~a minute), then the window opens on onboarding: pick your
   languages, test your keys, take the short placement, start studying.

Everything lives in one portable folder (`data/`) — no cloud, no account,
no telemetry. Back it up from Settings whenever you like.

## What's inside

- **The Chat** — a teacher who remembers you, adapts from yes/no questions
  to real discussion, corrects quietly (✎), and suggests replies (💡).
- **The Beginner Wing** — Script Garden (sound↔symbol from zero), Basics
  Chat (your language walking you into the target language), and eleven
  comprehensible-input games.
- **The Hoard** — every word you master, with receipts: tap any word,
  anywhere, ever, and see what the app believes and why (the Atlas).
- **The rooms** — flashcards (FSRS), four drills, graded reader with a
  Canon Shelf (浦島太郎 retold at *your* level), karaoke reading, extensive
  listening, shadowing dojo, Pimsleur-style audio, the Eavesdropper,
  language islands, journal, roleplay, translation, goldlist, kanji genesis.

Every generated sentence passes a validated annotation envelope — the UI
knows what every word on screen is, which is why lookup, furigana, and
evidence tracking work everywhere for free.

## Costs & honesty

The app self-meters every call (Atlas → Spend) with soft/hard caps in
Settings. Content that can be cached is cached; games and drills play
offline from a pre-generated pool. Where a capability failed its audit
(pitch-accent data: 60% cross-model agreement vs a 95% bar), the room says
so honestly instead of shipping unverified data.

## Adding a language

The core is language-generic: `de`, `ko`, `es` ship as experimental stubs.
Each needs one bootstrap evening (native voice pick, rulebook conventions,
canon seed list, register prompts) — the protocol is documented in
`docs/pm/11-language-scrutiny.md` §5 of the design repo.

## Development

```
.venv\Scripts\python -m pytest tests\        # fixture suite
.venv\Scripts\python -m tests.e2e_synthetic  # two synthetic students, fresh db
.venv\Scripts\python -m app.main --server-only  # browser dev mode
.venv\Scripts\python -m app.audits           # re-run content audits (V-1..V-9)
```

Hobby-maintained, no SLA, PRs welcome. MIT license.
