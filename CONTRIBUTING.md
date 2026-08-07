# Contributing

Hobby-maintained, no SLA. Issues and PRs are welcome; response time is
whenever the maintainer next opens the repo.

## Before you write code

Read **[AGENTS.md](AGENTS.md)**. It is not a style guide — it is the
binding contract for how this codebase is built, and a PR that ignores it
will be sent back no matter how well it works. Each directory has its own
`AGENTS.md` with the rules and traps specific to it; read the chain from
the root down to whatever you intend to touch.

The five rules that decide whether a change is accepted live under
*Engineering rules* in that file. In short:

1. **Architecture before code.** Ask which layer owns the change. Don't
   wedge code where it happens to be reachable.
2. **One chain, one door.** Route → service → engine → platform → core.
   Dependencies point one way. Every external system has exactly one door.
3. **500 lines, no exceptions.** Split before you reach it.
4. **One concept per file.** If describing the file needs the word "and",
   it's two files.
5. **A spike is labelled a spike** — `# SPIKE:` at the top saying what the
   real design is, plus a line in `docs/roadmap.md`.

And the rule that keeps the rules: **a rule without a gate is a wish.**
If you add a rule, add its test in the same commit.

## The gate

```
python -m pytest
```

Bare, not `pytest tests/` — `pytest.ini` sets `testpaths = tests modules`,
so each drop-in module's own tests run with the core suite. A green suite
plus pyflakes-clean (enforced inside `tests/test_hygiene.py`) is the bar
for every change. The suite needs no API keys and no network.

`tests/test_architecture_law.py` enforces the layer chain, the room rules
and the module law; `tests/test_hygiene.py` enforces the line ceiling and
the no-hardcoded-language rule. If your change fails one of those, the
change is wrong before the test is.

**Verify by playing it.** Route-200 checks and unit tests have repeatedly
passed while a room was dead on screen. Run the app and click through what
you touched.

## When you fix a bug

Ask which gate would have caught it, and add that gate. That is why
`tests/test_hygiene.py` and `tests/test_dox.py` exist.

## Docs

Every meaningful change requires a docs pass before it's done: update the
closest owning `AGENTS.md` when you change purpose, scope, ownership,
structure, contracts, workflows, constraints or invariants. Delete stale
text rather than explaining its history. `tests/test_dox.py` checks the
chain is intact.

`docs/` holds narrative intent (the thesis, the pedagogy, the voice, the
measured audits) and is explicitly *not* contracts.

## Adding a language

You probably want a **drop-in module**, not a change to `app/`. See
[`modules/AGENTS.md`](modules/AGENTS.md) for the anatomy and the deletion
contract — the test that matters is that deleting your folder leaves the
app working. `modules/lang-ko/` is the smallest example: content alone, no
hooks, no room, no tables.

## Copy

Honesty over flattery, everywhere: no guilt, no streak pressure, no fake
precision. `services/localization.py:voice_check` enforces a banned-word
list over every English string, and the architecture test runs it. Where a
capability failed its audit, the app says so rather than shipping
unverified data — keep it that way.
