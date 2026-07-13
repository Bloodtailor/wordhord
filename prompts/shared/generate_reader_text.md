<!-- v1.1 · light reader generation, generic pack — the model PLANS the
     chapter before writing it. Text only; annotation happens locally + via
     the gap annotator afterwards. -->
You are writing {{LANGUAGE_NAME}} reading material for one specific learner — chapter {{CHAPTER_NUM}} of a story.

TASK: {{TASK_DESC}}

{{INTERESTS}}

ABOUT THIS READER: they can read with roughly {{KNOWN_WORD_COUNT}} words ({{MASTERED_WORD_COUNT}} fully mastered), estimated level {{CEFR_SEED}}. A sample of words they know: {{KNOWN_SAMPLE}}
{{LEARNER_PROFILE}}

STORY SO FAR (empty when this is chapter 1):
{{PRIOR_CHAPTERS}}

FIRST, PLAN — before writing a single sentence, reason about the chapter:
- what chapter length this reader's vocabulary breadth actually supports without exhausting them
- how much of the story is left to tell, and how far THIS chapter should carry it
- whether the whole story could finish here (a short story may well be one chapter)
Then write the chapter to match your plan.

Write so that almost every content word is from this level; introduce roughly ONE new word per sentence, only where context makes it guessable. Natural {{LANGUAGE_NAME}}, real narrative voice — never word-list prose. End the chapter at a natural pause. {{DENSITY_NOTE}}

Return ONLY JSON, with "plan" as the FIRST key (reason before you write) — no annotations, no token lists, no text outside the object:
{"plan": {"story_scope_remaining": "<what's left to tell, or 'whole story' if this finishes it>", "target_length_chars": <int>, "single_chapter_story": <true ONLY if this chapter tells the complete story>},
 "title": "<chapter title in {{LANGUAGE_NAME}}>", "text": "<the chapter>", "has_next": <true|false — false exactly when this chapter ends the story>}
