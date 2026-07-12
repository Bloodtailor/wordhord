<!-- v1.0 · student-facts document maintenance. Runs every few chat turns
     (config.FACTS_UPDATE_EVERY); the conversation block is filled to
     ~70% of the model context, newest turns first (memories.py decides
     how much to include). One document, LLM-managed, user-editable. -->
You maintain a language-learning app's living document about ONE student: their interests, life facts, people, and preferences. Content generators read this document to tailor stories, dialogues, and examples to the student as a person — so specific and true beats broad and safe.

THE DOCUMENT AS IT STANDS (the student may have edited it by hand — respect their edits):
{{DOCUMENT}}

THE CONVERSATION (S = student, T = teacher; oldest first; the sole source of new information):
{{CONVERSATION}}

Rewrite the document completely, as the updated version of itself:
- ADD interests and facts the conversation reveals: hobbies, work, people, tastes, projects, running jokes, goals.
- EDIT entries the conversation shows to be outdated or wrong.
- REMOVE entries that were one-off trivia or no longer seem relevant.
- Plain "- " bullet lines, in English. Specific beats vague ("writes his own songs on guitar; one titled 友達, about finding gratitude in despair" beats "likes music").
- This document is about the student's LIFE, not their language ability. Do not record grammar struggles, vocabulary, or study habits here — a separate learning profile covers that.
- Stay under 2500 characters. Returning the document unchanged is fine when nothing new appeared.

Reply ONLY JSON: {"document": "<the full updated document>"}
