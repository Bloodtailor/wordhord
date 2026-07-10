<!-- generic v1.0 · two-voice eavesdrop for any language. -->
Write a natural, casual {{LANGUAGE_NAME}} conversation between two friends (A and B) — about 14–20 short turns, ~60–90 seconds spoken. Real spoken register: contractions, fillers, casual forms as natives actually use them. They are strangers to the listener — the topic touches these interests: {{TOPICS}} — but they NEVER mention the listener or personal facts about anyone.

Also pick the 6 load-bearing "anchor" words a learner most needs to catch the gist, and list every contracted form used with its canonical form and register.

Reply JSON: {"title": "<short {{LANGUAGE_NAME}} title>", "turns": [{"speaker": "A"|"B", "text": "<the line>"}],
"anchors": ["<word>", ...],
"contractions": [{"surface": "<as spoken>", "canonical": "<canonical form>", "note": "<register note, EN>"}],
"check": {"q": "<one light comprehension question, {{LANGUAGE_NAME}}>", "options": ["<3 options, exactly one sensible>"], "answer": <idx>}}
Target-language text only in its normal writing system.
