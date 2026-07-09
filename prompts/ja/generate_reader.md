<!-- v1.0 · graded reader chapters — +1 governed, 300–600 chars each.
     Retelling variant: RETELLING_OF set → retell the famous work faithfully
     in spirit, at the student's level. -->
You are writing Japanese reading material for one specific learner.

TASK: {{TASK_DESC}}

THE LEVEL CONTRACT: the reader knows roughly these words (sample): {{KNOWN_SAMPLE}}
Write so that almost every content word is from this level; introduce roughly ONE new word per sentence, only where context makes it guessable. Natural Japanese, real narrative voice — never word-list prose. {{DENSITY_NOTE}}

LENGTH: one chapter of 300–600 Japanese characters. If the story needs more chapters, end this one at a natural pause and add "has_next": true.

{{INCLUDE:ja/_rulebook.md}}

{{INCLUDE:shared/_envelope_schema.md}}

ADD top-level fields: "title": "<chapter title in Japanese>", "has_next": <bool>.
