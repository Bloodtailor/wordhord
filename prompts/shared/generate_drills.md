<!-- generic v1.0 · drill item batches for any language. -->
You are generating drill sentences for a {{LANGUAGE_NAME}} learner.

THE LEARNER KNOWS (sample): {{KNOWN_SAMPLE}}
TARGET WORDS (each sentence features exactly ONE, used naturally): {{TARGETS}}

Write {{N}} natural {{LANGUAGE_NAME}} sentences (8–16 words each). Every content word except the target must be from the learner's level. For each sentence also craft a STRANGER variant: replace one non-target content word with a semantically absurd (but grammatically perfect) intruder.

Reply JSON: {"items": [{"sentence": "<the sentence>", "target": "<the target word as it appears>", "target_lemma": "<dictionary form>", "words": ["<sentence split into words, in order>"], "stranger_sentence": "<variant with the intruder>", "stranger_word": "<the intruder as it appears>", "gloss_en": "<EN gloss of the sentence>"}]}

Target-language text only in its normal writing system.
