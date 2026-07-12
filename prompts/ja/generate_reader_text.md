<!-- v1.0 · light reader generation — text only. Tokenization is local
     (engine/localtok) and annotation is DB-first (engine/annotate), so the
     old 450-char annotation ceiling is gone: chapters run longer. -->
You are writing Japanese reading material for one specific learner.

TASK: {{TASK_DESC}}

{{INTERESTS}}

THE LEVEL CONTRACT: the reader knows roughly these words (sample): {{KNOWN_SAMPLE}}
Write so that almost every content word is from this level; introduce roughly ONE new word per sentence, only where context makes it guessable. Natural Japanese, real narrative voice — never word-list prose. {{DENSITY_NOTE}}

LENGTH: one chapter of 400–600 Japanese characters. If the story needs more chapters, end this one at a natural pause and set "has_next": true.

Return ONLY JSON — no annotations, no token lists, no text outside the object:
{"title": "<chapter title in Japanese>", "text": "<the chapter>", "has_next": <true|false>}
