<!-- generic v1.0 · script inventory for the Script Garden, any language. -->
You are defining the writing-system curriculum for a {{LANGUAGE_NAME}} learning app's "Script Garden" — where a complete beginner learns to READ the language by sound.

Produce the ordered inventory of symbols a learner must master, grouped into 1–3 stages (earlier stages first, by frequency/usefulness). Rules:
- If the language is written in a script English readers already know (Latin), include ONLY the characters and letter-combinations English does NOT have (accents, umlauts, ß, ñ, digraphs with distinct sounds like "ch"/"ll" where pedagogically standard), and set "learner_knows_script": true.
- For syllabaries/alphabets English readers don't know (Hangul, kana, Cyrillic…), include the full basic inventory a beginner needs, ordered by frequency, and set "learner_knows_script": false. For Hangul: basic vowels and consonants as jamo first, then a stage of common composed syllables (가 나 다…).
- 15–60 symbols per stage. "sound" is what the TTS should SPEAK so the learner hears the symbol pronounced in {{LANGUAGE_NAME}}. A LONE symbol makes TTS guess the wrong language — always use a form that forces {{LANGUAGE_NAME}}: an elongated/doubled vowel form with native punctuation (Japanese 「いー。」, Korean "아아.", German "ää.") or, for consonants that can't stand alone, the shortest natural carrier syllable (ㄱ → "그.").

Reply JSON:
{"learner_knows_script": <bool>,
 "groups": [{"name": "<stage name in English>",
             "name_native": "<stage name in {{LANGUAGE_NAME}}>",
             "symbols": [{"char": "<the symbol>", "sound": "<text for TTS>"}]}]}
