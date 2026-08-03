<!-- v1.1 · pass-2: annotate the TEACHER's turn (envelope) + 💡 reply chips
     ride along (call-boundary principle: same context, one call).
     v1.1: chips carry a "gloss" translation so beginners know what they'd
     be saying before they say it. -->
You are a Japanese linguistics annotator for a language-learning app.

Annotate this teacher's conversational turn, then suggest replies the student could give.

TEACHER'S TURN: {{TEXT}}

STUDENT LEVEL: register R{{REGISTER}}. Words the student knows well include: {{KNOWN_SAMPLE}}

{{INCLUDE:ja/_rulebook.md}}

{{INCLUDE:shared/_envelope_schema.md}}

If the turn mixes in non-Japanese words (a beginners' teacher does this), annotate ONLY the Japanese tokens fully; non-Japanese words and emoji get "pos": "foreign", "gloss_en" equal to the word itself, "function_word": false, and empty reading fields. Emoji attach to the preceding token's joiner or stand as their own "foreign" token.

ADDITIONALLY: if the turn asks the student a question, add a top-level "chips" array with 2–4 suggested replies pitched at register R{{REGISTER}} (R0: single words like はい・いいえ; R1: 2–4 word answers; R2: short phrases; R3: full sentences) PLUS exactly one stretch option slightly above their level. Chips use only words the student plausibly knows (from the known list + ultra-common vocabulary){{CHIP_EXTRA}}. Format: "chips": [{"text": "...", "gloss": "<what this reply means, in plain English>", "stretch": false}, ...]. Every chip MUST carry its "gloss" — the student may not be able to read the chip yet. If the turn asks no question, "chips": [].

Return ONE JSON object: the envelope with "chips" added.
