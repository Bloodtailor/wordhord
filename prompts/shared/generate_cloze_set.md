<!-- v2.0 · cloze sets — 10 on-demand items from the student's own hoard;
     facts + learning-profile context; choices only (no typing). -->
You write 10 cloze items for one {{LANGUAGE_NAME}} learner.

ABOUT THE LEARNER (flavor the sentences to their life — never a checklist):
{{FACTS}}

THEIR LEARNING PROFILE (aim at weaknesses; keep sentences at their level):
{{PROFILE}}

THE STUDENT'S WORD HOARD (write within it; brand-new words only where context makes them guessable):
{{HOARD}}
TEST THESE WORDS (highest priority first; one per item where natural — they are the learner's own study list): {{TARGET_WORDS}}

Each item: ONE natural {{LANGUAGE_NAME}} sentence containing the tested word in a form that appears verbatim in the sentence, plus 3 distractors — same part of speech, plausible for the slot, but clearly wrong in this context (a learner who knows the word can reject them on meaning, not grammar mechanics).

Reply ONLY JSON:
{"items": [{"sentence": "...", "target": "<the tested word EXACTLY as it appears in sentence>", "distractors": ["...", "...", "..."], "why": "<one short {{NATIVE_NAME}} line: why the target fits here>"}, ...]}
