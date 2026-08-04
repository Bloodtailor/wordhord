# modules/listening — Extensive Listening

## Purpose

Self-contained two-voice episodes for **gist** listening: hear it through, answer four questions,
move on. Not intensive study — nothing here asks the learner to decode a line. Episodes are kept
and can be revisited freely.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 100 familiar+ words, `wing: main`, on Home. |
| `router.py` | The queue, on-demand generation (a background job), one episode, its questions, and the finished-listening evidence. |
| `templates/listening.html` | The screen and its behaviour. |

## Local Contracts

- **Two distinct NATIVE voices** (V-7): `tts_cache.resolve_voice_pair`, cached per language in
  `VOICE_CACHE`. Never an accented speaker — a learner cannot un-hear a wrong model.
- **Speeds are client-side `playbackRate`** (0.8 / 1.0 / 1.2). The server cache key must never fork
  by speed: doing that once silently doubled ElevenLabs spend for clips that never slowed.
- **The four comprehension questions are generated fresh every listen and never cached.** That is
  the difference from the Eavesdropper, which stashes its single check in the envelope: re-reading
  the same four answers is not comprehension.
- **Evidence scales with how many landed** — ≥75% is a full `listen_understood`, ≥50% a weak one,
  below that plain `exposure`. Capped at the first 80 content words of the episode.
- **Generation is a background job** (`services/jobs.py`), never inside `async def`: the chain runs
  about a minute and would freeze the whole app (rail invariant 8).
- The episode itself is authored by core — `authoring.listening_episode` →
  `generators/extensive_listening.py`, against `prompts/shared/generate_extensive_listening.md`.
  Single-consumer and logged for Step 10, like the Reader's chapter generator.

## Verification

```bash
pytest
```

Then play it against a **copy** of the real database: generate an episode, listen through, answer
the four questions, and check the evidence landed on the `hear` channel. Anything touching TTS is
verified on a real-DB copy — a scratch database has $0 spend and cannot reproduce cap degradation.

## Child DOX Index

No children.
