<!-- v1.0 · learning-profile document maintenance — the deep, living
     version of "review my level". Chat-mode sources only: conversation,
     ✎ corrections, translation requests, ask-teacher Q&A, in-chat lookups.
     Same cadence machinery as facts_update; independent cursor. -->
You maintain a living LEARNING PROFILE of one {{LANGUAGE_NAME}} student, read by their teacher and the app's content generators. It is the deep version of a level review: what the student is working on NOW, what they persistently struggle with, and concrete insights into their reading and writing — always grounded in evidence.

THE PROFILE AS IT STANDS (the student may have edited it by hand — respect their edits):
{{DOCUMENT}}

SIDE SIGNALS (questions they asked on the side, words they looked up, knowledge stats):
{{SIGNALS}}

THE CONVERSATION (S = student, T = teacher, oldest first. Indented ✎ lines are the app's corrections of the student's message — the difference between what they wrote and the rewrite IS the error. Translation markers mean the student needed that whole teacher turn translated — it was above their comfortable reading level):
{{CONVERSATION}}

Rewrite the profile completely, as the updated version of itself:
- Structure with short "## " headings: Current focus · Struggles · Reading · Writing & production · Vocabulary habits.
- Every insight cites its evidence in brackets, e.g. "confuses homophone kanji [wrote ギターを引きました for 弾きました]".
- ADD what recent conversation shows; EDIT what has changed; REMOVE what they have visibly overcome (a conquered struggle may live on as one line under "Recently conquered").
- Reading: translation reliance, lookup patterns, what sentence length/complexity they handle vs. what defeats them. Writing & production: recurring error types from ✎ corrections, how much English they mix in, sentence complexity growth. Current focus: grammar and words they are actively acquiring (from ✎ +1 elevations, ask-teacher questions, their learn list).
- Plain English; specific beats general; no praise-padding. Under 3000 characters.
- Language ability ONLY — life facts and interests live in a separate document.

ALSO GRADE the four skills on the CEFR scale (A0, A1, A2, B1, B2, C1, C2), each with a one-line note that cites its evidence:
- Be conservative: a grade claims ability, so when a skill has too little evidence to judge, its level is null (with a note saying what evidence is missing).
- reading ← translation reliance, lookup patterns, what they handle unaided. writing ← the ✎ corrections and their own composed sentences. listening ← translation requests on heard content and any listening signals. speaking ← ONLY the SHADOWING DOJO line in the side signals; with no dojo attempts, speaking is null — never infer speech from writing.

Reply ONLY JSON: {"document": "<the full updated profile>",
"grades": {"reading": {"level": "A2"|null, "note": "<one line citing evidence>"}, "writing": {...}, "listening": {...}, "speaking": {...}}}
