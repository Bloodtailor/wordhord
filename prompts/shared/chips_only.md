<!-- v1.0 · chips micro-call: rides beside the local annotation fast path.
     (annotate_bundle carried chips when the LLM did full annotation;
     locally annotated turns get this small call instead.) -->
A {{LANGUAGE_NAME}} teacher in a language-learning app just wrote this to the student:

{{TEXT}}

STUDENT LEVEL: register R{{REGISTER}}. Words the student knows well include: {{KNOWN_SAMPLE}}

If the turn asks the student a question, suggest 2–4 replies pitched at register R{{REGISTER}} (R0: single words; R1: 2–4 word answers; R2: short phrases; R3: full sentences) PLUS exactly one stretch option slightly above their level. Use only words the student plausibly knows (the list above + ultra-common vocabulary).

Reply ONLY JSON: {"chips": [{"text": "...", "gloss": "<what this reply means, in plain English>", "stretch": false}, ...]} — every chip MUST carry its "gloss"; the student may not be able to read the chip yet. If the turn asks no question: {"chips": []}.
