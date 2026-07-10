CANONICALIZATION RULEBOOK generic-0.1 for {{LANGUAGE_NAME}} (follow exactly):
1. Every token's "reading" carries {{READING_HELP}}. If the language is written in a script the learner reads natively (Latin), reading repeats the surface in lowercase.
2. "lemma" is the dictionary form a learner would look up; "lemma_reading" follows rule 1 for the lemma.
3. Particles, articles, auxiliaries, copulas, conjunctions and prepositions are function words: "function_word": true.
4. Proper nouns get "pos": "proper_noun" (excluded from study statistics).
5. Multi-word expressions that act as one unit share an integer "mwe_id" on each of their tokens.
6. Numbers take "pos": "number".
7. Never use romanization IN THE TEXT ITSELF — target-language text appears only in its normal writing system. Romanization may appear ONLY inside "reading" fields where rule 1 says so.
8. Contractions keep their spoken surface; note the canonical form in "grammar_points" with a register tag.
