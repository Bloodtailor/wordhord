<!-- generic v1.0 · adds ONE new genre to an existing Canon Shelf. -->
Suggest ONE more reading genre for a {{LANGUAGE_NAME}} learner's shelf, not already covered by: {{EXISTING_GENRES}}.

Follow the shelf's rules: named works only where safely public-domain (author dead 70+ years, or traditional/anonymous folklore) — 3-6 of them with a one-line hook each. If the genre has no safe named works, mark it "original_spirit": true with exactly one "original": true work whose hook describes what an original story in that spirit would cover.

Reply ONLY JSON:
{"genre": {"id": "<short_ascii_slug>", "name": "<name in {{LANGUAGE_NAME}}>", "name_en": "<English>",
  "original_spirit": <true|false>,
  "works": [{"id": "<slug>", "title": "<title>", "reading": "<{{READING_HELP}}>",
             "hook": "<one sentence>", "original": <true|false>}]}}
