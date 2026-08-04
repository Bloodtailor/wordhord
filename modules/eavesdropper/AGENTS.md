# modules/eavesdropper — The Eavesdropping Machine

## Purpose

Overheard native-speed conversation, behind a **reveal ladder**: cold listen → anchors →
transcript → decoder → one honest check. The room that teaches what real speech does to words —
contractions, elisions, the things a textbook sentence never shows.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 300 familiar+ words — the highest gate in the app — `wing: main`, on Home. |
| `router.py` | The drop list and codex, making one, serving it with its anchors and contractions, the decode moment, and the finished-listen evidence. |
| `templates/eavesdropper.html` | The ladder. |

## Local Contracts

- **The rung you stop at IS the evidence strength**: cold 1.0, anchors 0.7, transcript 0.4. A
  learner who needed the transcript understood less, and the model must say so.
- **Two distinct NATIVE voices** (V-7), same rule and same helper as Listening.
- **A decode writes grammar evidence through `identity.ensure_grammar`**, never a `GrammarPoint`
  row of its own. The decoder used to mint its own beside identity's — two ids for one grammar
  point waiting to happen (fixed in Step 5b).
- **The decoder codex is charm, and small on purpose** (`decoder_codex:{user}:{lang}` in
  `app_state`): the contractions this learner has personally decoded, kept as a collection.
- **The single comprehension check is stashed in the envelope** and reused. That is deliberate and
  the opposite of Listening's four fresh questions: here the check is part of the authored drop.
- The drop is authored by core — `authoring.eavesdrop` → `generators/eavesdrop.py`. Its caller
  still runs **synchronously** (rail invariant 8 notes it); moving it to `services/jobs.py` is a
  small, obvious follow-up whenever it bites.

## Verification

```bash
pytest
```

Then play the whole ladder on a **copy** of the real database — make a drop, listen cold, climb to
anchors, decode a contraction, and check the codex kept it.

## Child DOX Index

No children.
