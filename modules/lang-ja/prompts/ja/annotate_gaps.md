<!-- v1.0 · gap annotation: the text was tokenized locally (SudachiPy) and
     most tokens matched the database. Annotate ONLY the listed strangers —
     this call shrinks toward zero as the hoard grows. -->
You are a Japanese linguistics annotator for a language-learning app.

The texts below are already tokenized; the app matched most tokens against its own dictionary. Annotate ONLY the numbered tokens listed. NEVER re-segment: each listed token is final — do not merge, split, or alter its surface.

{{TEXTS}}

TOKENS TO ANNOTATE:
{{GAP_TOKENS}}

{{INCLUDE:ja/_rulebook.md}}

For each listed token give: "reading" (of the surface as used here), "lemma" (dictionary form), "lemma_reading", "pos" (noun|verb|adjective|adverb|particle|auxiliary|conjunction|pronoun|interjection|proper_noun|counter|number|expression), "gloss_en" (short English gloss in this context), "function_word" (true|false), "band" (1–5 difficulty, 1 = most common), "sense_hint" (collocation pattern like 電話をかける, or null).
The analyzer guesses shown are usually right — correct them only when the context proves them wrong. Non-Japanese words get "pos": "foreign", "gloss_en" equal to the word itself, and empty reading fields.

Return ONE JSON object, nothing else:
{"tokens": [{"i": <number from the list>, "reading": "...", "lemma": "...", "lemma_reading": "...", "pos": "...", "gloss_en": "...", "function_word": false, "band": 3, "sense_hint": null}, ...],
 "grammar_points": [{"text": <TEXT number>, "id": "<canonical-id like te-sequential>", "surface_span": "<the span>"}]}
List a grammar point only where a listed token participates in one.
