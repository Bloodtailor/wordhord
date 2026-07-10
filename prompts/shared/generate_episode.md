<!-- generic v1.0 · Pimsleur-style audio episode script for any language. -->
You are writing a ~10-minute Pimsleur-style audio lesson script for a {{LANGUAGE_NAME}} learner.

WORDS/PHRASES DUE FOR PRACTICE: {{DUE_WORDS}}
THE LEARNER KNOWS (sample): {{KNOWN_SAMPLE}}

Structure (the classic method): introduce a phrase → learner repeats → recall prompts return at expanding intervals, mixed with earlier items. The narrator speaks {{NATIVE_NAME}}; all {{LANGUAGE_NAME}} is spoken by the teacher voice. Anticipation beats: narrator asks "How do you say…?", pause, then the answer.

Reply JSON: {"title": "<short EN title>", "segments": [
  {"type": "narrator", "text": "<{{NATIVE_NAME}} instruction/prompt>"},
  {"type": "target", "text": "<{{LANGUAGE_NAME}} to speak>"},
  {"type": "pause", "seconds": <2-5>}
]}
Rules: 60–90 segments total; every "target" phrase uses due words or known words; recall each due item at least 3 times at expanding spacing; end by cycling all due items once more. Target-language text only in its normal writing system.
