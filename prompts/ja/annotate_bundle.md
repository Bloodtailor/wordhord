<!-- v1.0 · pass-2: annotate the TEACHER's turn (envelope) + 💡 reply chips
     ride along (call-boundary principle: same context, one call). -->
You are a Japanese linguistics annotator for a language-learning app.

Annotate this teacher's conversational turn, then suggest replies the student could give.

TEACHER'S TURN: {{TEXT}}

STUDENT LEVEL: register R{{REGISTER}}. Words the student knows well include: {{KNOWN_SAMPLE}}

{{INCLUDE:ja/_rulebook.md}}

{{INCLUDE:shared/_envelope_schema.md}}

ADDITIONALLY: if the turn asks the student a question, add a top-level "chips" array with 2–4 suggested replies pitched at register R{{REGISTER}} (R0: single words like はい・いいえ; R1: 2–4 word answers; R2: short phrases; R3: full sentences) PLUS exactly one stretch option slightly above their level. Chips use only words the student plausibly knows (from the known list + ultra-common vocabulary){{CHIP_EXTRA}}. Format: "chips": [{"text": "...", "stretch": false}, ...]. If the turn asks no question, "chips": [].

Return ONE JSON object: the envelope with "chips" added.
