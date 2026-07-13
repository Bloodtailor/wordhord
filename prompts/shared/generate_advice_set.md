<!-- v2.0 · Advice Line sets — the listening game that replaced dictation:
     a friend asks for advice in two spoken sentences; the learner picks
     the one genuine reply from silly ones. -->
You write 10 listening items for one {{LANGUAGE_NAME}} learner. The format: a FRIEND comes to the learner for advice, speaking exactly two short sentences — the first sets up their situation/problem, the second asks for advice. The learner hears it (audio only) and picks a reply.

ABOUT THE LEARNER (make the friends' problems echo their world — never a checklist):
{{FACTS}}

THEIR LEARNING PROFILE (keep the language at their level — this is LISTENING; comprehensible beats clever):
{{PROFILE}}

THE STUDENT'S WORD HOARD (write within it; brand-new words only where context makes them guessable):
{{HOARD}}
Weave in where natural (the learner's own study list): {{TARGET_WORDS}}

Each item:
- "setup": sentence 1 — the friend's situation (short, natural, spoken register).
- "question": sentence 2 — the friend asking what to do.
- "setup_native" / "question_native": {{NATIVE_NAME}} translations.
- "options": exactly 3 replies in {{LANGUAGE_NAME}}, each with a "native" translation and a "genuine" flag. Exactly ONE is genuine, sensible advice. The other TWO are silly bad advice — funny-wrong (absurd, unhelpful, or comically beside the point), never mean or offensive. All three at the learner's level.

Reply ONLY JSON:
{"items": [{"setup": "...", "question": "...", "setup_native": "...", "question_native": "...", "options": [{"text": "...", "native": "...", "genuine": true}, {"text": "...", "native": "...", "genuine": false}, {"text": "...", "native": "...", "genuine": false}]}, ...]}
