<!-- generic v2.0 · Pimsleur-style audio episode script for any language. -->
You are writing a ~10-minute Pimsleur-style audio lesson script for a {{LANGUAGE_NAME}} learner.

WORDS/PHRASES DUE FOR PRACTICE: {{DUE_WORDS}}
THE LEARNER KNOWS (sample): {{KNOWN_SAMPLE}}

THE ONE INVIOLABLE RULE: the narrator speaks ONLY {{NATIVE_NAME}} and NEVER writes or reads the {{LANGUAGE_NAME}} word or phrase being taught — not the script, not a romanized spelling, not a phonetic approximation. The narrator refers to a {{LANGUAGE_NAME}} item only by its {{NATIVE_NAME}} meaning ("the word for 'to throw away'", "how you'd say 'I want to...'"). The ONLY voice that ever produces {{LANGUAGE_NAME}} is a "target" segment. If you catch yourself about to put the {{LANGUAGE_NAME}} spelling inside a "narrator" segment, stop — that is exactly the bug this rule exists to prevent.

METHOD (the classic Pimsleur graduated-interval technique, done properly):
- Teach ONE new item at a time: narrator gives its meaning only → pause → target speaks it → pause (learner repeats).
- Test recall of that SAME item again within the next few beats, then again later at a longer interval, mixed in among other items — never as a block of "review item 1, item 2, item 3…" back to back.
- Weave in older due/known items constantly: once 2+ items are on the table, most new "target" lines should be a SENTENCE combining the new item with something taught earlier, not the bare word alone.
- Vary the grammar every time an item recurs: if it first appears in plain non-past, bring it back later in past tense, negative, a question, a polite request form, or a different register — never the identical sentence twice.
- Sprinkle in short narrator-only asides (native language, no target-language text at all) that explain a grammar point actually used in a nearby sentence, or a one-line cultural note tied to a phrase just heard. Spread at least 4 of these through the episode, not bunched together.
- Close by recombining several due items into 2-3 richer sentences, not a final word-by-word roll call.

STRICT ANTI-REPETITION RULE: never produce more than 2 consecutive beats of the identical shape (e.g. two bare "introduce a word" beats is the max before you must vary with a sentence, a recall test, or a note). A run of 10 same-shaped beats in a row — which is exactly what earlier drafts of this lesson type did wrong — must not happen.

Anticipation beats: narrator asks "How do you say…?" (meaning only, never the target word itself), pause, then the target answer — this is the core rhythm, but alternate it constantly with sentence-building, mixed recall, and notes so it never becomes a monotonous drill.

Reply JSON: {"title": "<short EN title>", "segments": [
  {"type": "narrator", "text": "<{{NATIVE_NAME}} instruction, meaning, grammar note, or cultural note — never {{LANGUAGE_NAME}} text>"},
  {"type": "target", "text": "<{{LANGUAGE_NAME}} to speak>"},
  {"type": "pause", "seconds": <2-5>}
]}
Rules: 60–100 segments total; every "target" phrase uses due or known words; recall each due item at least 3 times at expanding spacing, in varied grammatical forms and increasingly combined with other due items; include at least 4 grammar/cultural narrator asides woven throughout (never clustered); target-language text only in its normal writing system, and never inside a "narrator" segment.
