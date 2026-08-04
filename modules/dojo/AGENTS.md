# modules/dojo — the Shadowing Dojo

## Purpose

Chase your own voice: hear a line, say it, compare. The app's **only** source of speaking evidence,
and the only room that records the learner. **No scores, ever** — observations only.

## Ownership

| File | What it is |
|---|---|
| `manifest.py` | The whole declaration. 50 familiar+ words, `wing: main`, on Home. |
| `router.py` | The setup wizard (which runs V-3 live), the voice setting, the practice set, one take, and the mine-into-the-Dojo writer. |
| `content/` | One `wizard.json` per language: the three setup lines, **authored**. Japanese's is `content/ja/wizard.json`. |
| `templates/dojo.html` | The screen, the mic, and the take-by-take feedback. |

## Local Contracts

- **The wizard lines are authored, never generated.** Three short sentences the learner reads once
  so V-3 can measure ASR accuracy on *this* voice; the words are whitespace-separated because the
  accuracy check splits on spaces. They were three Japanese sentences hardcoded in the router until
  Step 9, which meant a Korean learner was asked to read Japanese aloud and then had their
  microphone judged on the result. **A language with no wizard file has no Dojo**, and the room
  says exactly that rather than measuring nonsense.
- **V-3 runs live, at first entry, and it decides the feedback mode**: ≥80% word accuracy →
  `full_asr`, below → `verified_transcript` (the learner confirms what they said, and matching runs
  against that). The result is stored as `audit_v3` — a room measuring a capability for the whole
  app.
- **Answer matching goes through `language_modules.normalize_for_compare`**, never a kana-specific
  helper. Japanese folds katakana onto hiragana; every other language gets NFKC + casefold.
- **`PronArchive` is NOT this room's own table.** The Dojo writes it and the learning-profile pass
  reads it — it is the app's speaking record — so it stays in core and both sides go through
  `app/services/pronunciation.py`. With this folder deleted the table simply stops being written,
  `recent_hit_rates` returns empty, and the speaking grade is honestly null rather than zero.
- **Recordings are kept** under `data/recordings/user{n}/` and are never wiped by a restart.
- The coaching observations are a Gemini multimodal call made **inline in the router**, not a
  `prompts/` artifact — the one prompt in this module that is a string in code. Left as it is; the
  prompt loader serves the DeepSeek path.

## Work Guidance

Adding a language: author a `wizard.json` under `content/` for its code — three short, common, unambiguous sentences
with spaces between words, and **verify them by STT round-trip** before shipping. A setup line the
recognizer mishears sets the wrong feedback mode permanently.

## Verification

```bash
pytest
```

Then, on a **copy** of the real database, run the wizard with a real microphone and take one line.
Route-200s say nothing here — the room is a microphone, an upload and a round-trip.

## Child DOX Index

No children.
