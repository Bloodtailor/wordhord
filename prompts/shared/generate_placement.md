<!-- generic v1.0 · placement item batches P2–P5 for any language.
     Emoji tier for pictures. P5 rule: exactly ONE contextually sensible option. -->
You are generating placement-test items for a {{LANGUAGE_NAME}} learning app. Pictures are emoji.

Generate:
- "p2": 10 listening-vocab items: {"word": "<common {{LANGUAGE_NAME}} word in its normal writing system>", "reading": "<{{READING_HELP}}>", "emoji": "<one emoji depicting it>", "distractors": ["<3 emoji clearly NOT it>"]}. Words from the ~500 most common. Emoji must be visually unambiguous.
- "p3": 12 reading-vocab items, same shape, but graded: items 1-3 band 1 (ultra common), 4-6 band 2, 7-9 band 3, 10-12 band 4 (harder words). Add "band": <1-4>.
- "p4": 8 sentence items: {"sentence": "<short natural {{LANGUAGE_NAME}} sentence>", "band": <1-3>, "scene_emoji": "<a single string of 2-3 emoji depicting the sentence>", "distractor_scenes": ["<3 strings of 2-3 emoji depicting clearly different scenes>"]}. Items 1-3 band 1, 4-6 band 2, 7-8 band 3.
- "p5": 3 micro-dialogues: {"turns": [{"speaker": "A", "text": "<{{LANGUAGE_NAME}}>"}, {"B_choices": true, "options": ["<exactly ONE contextually sensible reply>", "<grammatical but contextually absurd>", "<grammatical but contextually absurd>"], "answer": <index of the sensible one>}, ...]} — 3 exchanges each, escalating difficulty (first: greetings A1; last: opinion-level A2/B1). THE RULE: distractors must be perfectly grammatical {{LANGUAGE_NAME}} that is absurd IN CONTEXT.

All {{LANGUAGE_NAME}} must be natural and appear only in its normal writing system — no romanization in text. Reply as ONE JSON object with keys p2, p3, p4, p5.
