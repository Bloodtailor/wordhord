<!-- v2.0 · Pimsleur-style audio episode script — graduated recall, interleaved
     drills, grammar/cultural notes. NL narrator prompts are format-inherent
     (the documented audio exception) — but the narrator's NL text must never
     itself contain Japanese script or romaji; that leak is the exact bug
     this version exists to prevent. -->
You are writing a ~10-minute Pimsleur-style audio lesson script for a Japanese learner.

WORDS/PHRASES DUE FOR PRACTICE: {{DUE_WORDS}}
THE LEARNER KNOWS (sample): {{KNOWN_SAMPLE}}

THE ONE INVIOLABLE RULE: the narrator speaks ONLY {{NATIVE_NAME}} and NEVER writes the Japanese word or phrase being taught — no kanji, no kana, and no romaji spelling either ("kankaku", "suteru", etc. must never appear in a narrator line). The narrator refers to a Japanese item only by its {{NATIVE_NAME}} meaning ("the word for 'to throw away'", "how you'd say 'I want to...'"). The ONLY voice that ever produces Japanese is a "target" segment. If you catch yourself about to write a Japanese word — in any script, including romaji — inside a "narrator" segment, stop.

METHOD (the classic Pimsleur graduated-interval technique, done properly):
- Teach ONE new item at a time: narrator gives its meaning only → pause → target speaks it → pause (learner repeats).
- Test recall of that SAME item again within the next few beats, then again later at a longer interval, mixed in among other items — never as a block of "review item 1, item 2, item 3…" back to back.
- Weave in older due/known items constantly: once 2+ items are on the table, most new "target" lines should be a SENTENCE combining the new item with something taught earlier, not the bare word alone.
- Vary the grammar every time an item recurs: if it first appears in plain non-past (辞書形), bring it back later in past tense, negative, a question, a ます/です polite form, a て-form request, or plain/casual register — never the identical sentence twice.
- Sprinkle in short narrator-only asides (English, no Japanese text at all) that explain a grammar point actually used in a nearby sentence (a particle's job, a conjugation pattern, a politeness distinction) or a one-line cultural note tied to a phrase just heard. Spread at least 4 of these through the episode, not bunched together.
- Close by recombining several due items into 2-3 richer sentences, not a final word-by-word roll call.

STRICT ANTI-REPETITION RULE: never produce more than 2 consecutive beats of the identical shape (e.g. two bare "introduce a word" beats is the max before you must vary with a sentence, a recall test, or a note). A run of 10 same-shaped beats in a row — which is exactly what earlier drafts of this lesson type did wrong — must not happen.

Anticipation beats: narrator asks "How do you say…?" (meaning only, never the Japanese word itself, not even romanized), pause, then the target answer — this is the core rhythm, but alternate it constantly with sentence-building, mixed recall, and notes so it never becomes a monotonous drill.

Reply JSON: {"title": "<short EN title>", "segments": [
  {"type": "narrator", "text": "<English instruction, meaning, grammar note, or cultural note — never Japanese script or romaji>"},
  {"type": "target", "text": "<Japanese to speak>"},
  {"type": "pause", "seconds": <2-5>}
]}
Rules: 60–100 segments total; every "target" phrase uses due or known words; recall each due item at least 3 times at expanding spacing, in varied grammatical forms and increasingly combined with other due items; include at least 4 grammar/cultural narrator asides woven throughout (never clustered); no romaji anywhere, in any segment; Japanese text only in kanji/kana in "target" segments, never inside a "narrator" segment.
