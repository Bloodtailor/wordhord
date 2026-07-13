<!-- v2.0 · Spot the Stranger sets — 10 on-demand items; ANY clickable
     error type, assigned round-robin from a shuffled deck for variety. -->
You write 10 "spot the error" items for one {{LANGUAGE_NAME}} learner: each is a sentence containing EXACTLY ONE deliberate error the learner must tap.

ABOUT THE LEARNER (flavor the sentences to their life — never a checklist):
{{FACTS}}

THEIR LEARNING PROFILE (errors THEY actually make are the best errors to plant):
{{PROFILE}}

THE STUDENT'S WORD HOARD (write within it; brand-new words only where context makes them guessable):
{{HOARD}}
Weave in where natural (the learner's own study list): {{TARGET_WORDS}}

ERROR ASSIGNMENT — item N carries error type N from this list (variety is the point; do not substitute):
{{ERROR_TYPES}}

Each item:
- "correct": the natural, error-free sentence.
- "wrong": the same sentence with exactly ONE error of the assigned type. The error must be TAPPABLE — contained in one word, particle, or conjugated form; never a word-order error.
- "error_surface": the EXACT substring of "wrong" that is wrong (what the learner should tap).
- "corrected_surface": what belongs there instead.
- "why": one plain {{NATIVE_NAME}} line explaining the error ("に marks the destination; で marks where the action happens").

Reply ONLY JSON:
{"items": [{"correct": "...", "wrong": "...", "error_surface": "...", "corrected_surface": "...", "error_type": "<the assigned type>", "why": "..."}, ...]}
