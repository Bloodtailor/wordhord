CANONICALIZATION RULEBOOK ja-0.1 (follow exactly; these are conventions, not suggestions):
1. Readings in hiragana — EXCEPT katakana loanwords keep katakana readings (スーパー reading スーパー).
2. いい lemmatizes as いい with lemma_reading いい (never 良い/よい as the lemma).
3. Conjunctions (それから、でも、だから、しかし、そして…) are function words: "function_word": true.
4. Suru-verbs tokenize as noun + する, both tokens carrying the same integer "mwe_id" (散歩 and する share mwe_id when they form 散歩する).
5. Particles, auxiliaries, and the copula are function words ("function_word": true).
6. Proper nouns get "pos": "proper_noun" (they are excluded from study statistics).
7. Contractions keep their surface but note canonical grammar in "grammar_points" (ちゃった → id "てしまう-past") with a register tag.
8. Numbers take "pos": "number"; counters (本, 枚, 匹…) are their own tokens with "pos": "counter".
9. Orthographic variants (見る/観る) are distinct lemmas; gloss the nuance.
10. Particle readings are ORTHOGRAPHIC, not phonetic: は reads は (never わ), へ reads へ, を reads を.
11. Digit surfaces (０, 3, 100…) may read in katakana where that is the natural reading (０ reading ゼロ is fine).
