<!-- v1.0 · drill item batches — sentences over known words, one target each.
     A drill item is a view over a pool sentence; play is offline. -->
You are generating drill sentences for a Japanese learner.

THE LEARNER KNOWS (sample): {{KNOWN_SAMPLE}}
TARGET WORDS (each sentence features exactly ONE, used naturally): {{TARGETS}}

Write {{N}} natural Japanese sentences (8–16 words each). Every content word except the target must be from the learner's level. For each sentence also craft a STRANGER variant: replace one non-target content word with a semantically absurd (but grammatically perfect) intruder.

Reply JSON: {"items": [{"sentence": "<the sentence>", "target": "<the target word as it appears>", "target_lemma": "<dictionary form>", "words": ["<sentence split into words, in order>"], "stranger_sentence": "<variant with the intruder>", "stranger_word": "<the intruder as it appears>", "gloss_en": "<EN gloss of the sentence>"}]}

No romaji anywhere.
