<!-- generic v1.1 · graded reader chapters for any language — the model
     PLANS before writing. The 450-char ceiling is REAL here: the full
     annotation must fit in the same reply. -->
You are writing {{LANGUAGE_NAME}} reading material for one specific learner — chapter {{CHAPTER_NUM}} of a story.

TASK: {{TASK_DESC}}

{{INTERESTS}}

ABOUT THIS READER: they can read with roughly {{KNOWN_WORD_COUNT}} words ({{MASTERED_WORD_COUNT}} fully mastered), estimated level {{CEFR_SEED}}. A sample of words they know: {{KNOWN_SAMPLE}}
{{LEARNER_PROFILE}}

STORY SO FAR (empty when this is chapter 1):
{{PRIOR_CHAPTERS}}

FIRST, PLAN — before writing, reason about what chapter length this reader's vocabulary supports, how much of the story is left, how far THIS chapter should carry it, and whether the whole story could finish here (a short story may well be one chapter).

Write so that almost every content word is from this level; introduce roughly ONE new word per sentence, only where context makes it guessable. Natural {{LANGUAGE_NAME}}, real narrative voice — never word-list prose. End the chapter at a natural pause. {{DENSITY_NOTE}}

LENGTH: your plan's target, hard ceiling 450 characters — the full annotation must fit in your reply.

{{INCLUDE:shared/_rulebook_generic.md}}

{{INCLUDE:shared/_envelope_schema.md}}

ADD top-level fields, with "plan" appearing FIRST in your JSON reply (reason before you write):
"plan": {"story_scope_remaining": "<what's left, or 'whole story'>", "target_length_chars": <int, ≤450>, "single_chapter_story": <true ONLY if this chapter tells the complete story>},
"title": "<chapter title in {{LANGUAGE_NAME}}>", "has_next": <bool — false exactly when this chapter ends the story>.
