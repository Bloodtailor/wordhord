# modules/pimsleur — Audio Sessions

## Purpose

Pimsleur-mode audio lessons: ~10-minute generated episodes built on graduated recall — prompt,
pause, answer, confirm — assembled from the words that are actually due. Hands-free study, and the
only room designed to be used without looking at the screen.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 100 familiar+ words, `wing: main`, on Home. |
| `router.py` | The episode list, generation and audio build (both background jobs), the script, the audio file, and the finished-episode evidence. |
| `templates/pimsleur.html` | The player. |

## Local Contracts

- **The narrator speaks the learner's native language.** This is the app's one documented audio
  exception — everywhere else, target-language-only. A Pimsleur lesson without an L1 narrator is
  not a Pimsleur lesson.
- **Two background jobs, not one**: `jobs.key("episode", …)` generates the script,
  `jobs.key("audio", …, content_id)` stitches the clip. The audio build is the expensive one — a
  single build measured **$1.54** of ElevenLabs — so its single-flight guard is load-bearing, not
  tidiness.
- **Episode generation is flaky at the token ceiling.** A long script truncates, `parse_llm_json`
  repairs the brackets, and the result is unusable — `EpisodeUnusable` carries the segment and
  character counts so the failure says why instead of reporting a bare `failed` after paying for a
  full call. **Raising `max_tokens` or asking for shorter episodes is the real fix and it is a
  pedagogy call, not plumbing** (logged 2026-08-01).
- **Aaron wants a partial script REPAIRED rather than the episode discarded** — a wanted follow-up,
  explicitly not yet built (2026-08-01).
- Evidence lands on the episode's own `due_lexeme_ids`, not on every word it happened to contain.
- The episode is authored by core — `authoring.pimsleur_episode` → `generators/episode.py` —
  single-consumer and logged for Step 10.

## Verification

```bash
pytest
```

Then, on a **copy** of the real database: generate an episode, build its audio, and play it. The
build is genuinely expensive, so verify the wiring on an already-built episode unless the change
touches the builder itself.

## Child DOX Index

No children.
