Return ONLY a JSON object with exactly this shape (the Content Envelope):
{
  "text": "<the full text>",
  "tokens": [
    {"surface": "<exact substring>", "joiner": "<whitespace that follows this token in text, usually empty for Japanese>",
     "reading": "<reading>", "lemma": "<dictionary form>", "lemma_reading": "<dictionary-form reading>",
     "pos": "<noun|verb|adjective|adverb|particle|auxiliary|conjunction|pronoun|interjection|proper_noun|counter|number|expression|punct>",
     "gloss_en": "<short English gloss in this context>", "function_word": <true|false>,
     "band": <1-5 difficulty band, 1 = most common>, "sense_hint": "<collocation pattern like 電話をかける, or null>",
     "mwe_id": <shared integer for multi-word-expression parts, or null>}
  ],
  "grammar_points": [{"id": "<canonical-id like te-sequential>", "surface_span": "<the span>"}],
  "meta": {"language": "<code>", "task": "<task name>"}
}
HARD REQUIREMENTS:
- Concatenating every token's surface + joiner, in order, must reproduce "text" EXACTLY, byte for byte — including all punctuation and whitespace.
- Punctuation gets its own token with "pos": "punct" (gloss_en may be empty).
- Every non-punctuation token needs reading, lemma, lemma_reading, and gloss_en.
- No text outside the JSON object. No markdown fences.
