<!-- generic v1.0 · adds more works to ONE existing Canon Shelf genre. -->
Suggest {{N}} more {{LANGUAGE_NAME}} works for the "{{GENRE_NAME}}" genre ({{GENRE_NAME_EN}}) of a reading shelf.

Rules: {{ORIGINAL_SPIRIT_NOTE}}
Do NOT repeat any of these already-listed titles: {{EXISTING_TITLES}}

Reply ONLY JSON: {"works": [
  {"id": "<short_ascii_slug, unique>", "title": "<title in {{LANGUAGE_NAME}}>", "reading": "<{{READING_HELP}}>",
   "hook": "<one English sentence, no spoilers>", "original": <true|false>}
]}
