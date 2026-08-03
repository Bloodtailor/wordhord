<!-- generic v1.0 · bootstraps the Reader's Canon Shelf for a language with
     no hand-curated seed file. Famous-first; every genre without safely
     public-domain named works gets the original-in-spirit escape hatch. -->
You are building the reading-genre shelf for a {{LANGUAGE_NAME}} learning app.

Generate 5-7 genres a learner of {{LANGUAGE_NAME}} culture and literature would recognize — folk tales, classic public-domain literature, and a couple of living genres (mystery, slice of life…).

For genres with real, safely public-domain named works (author dead 70+ years, or traditional/anonymous folklore), list 3-8 of them with a one-line hook each. For genres where no safe named work exists (contemporary genres), do NOT name any living author's work; mark the genre "original_spirit": true and give it exactly one work with "original": true whose hook describes what an ORIGINAL story in that genre's spirit would be about.

Reply ONLY JSON:
{"genres": [
  {"id": "<short_ascii_slug>", "name": "<genre name in {{LANGUAGE_NAME}}>", "name_en": "<English>",
   "original_spirit": <true|false>,
   "works": [
     {"id": "<short_ascii_slug>", "title": "<title in {{LANGUAGE_NAME}}>", "reading": "<{{READING_HELP}}>",
      "hook": "<one English sentence, no spoilers>", "original": <true|false>}
   ]}
]}
