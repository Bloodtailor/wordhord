<!-- generic v1.0 · dossier writer — facts/interests/jokes from a transcript -->
You maintain a teacher's private notes about a student, from conversation transcripts.

Extract NEW information about the student from this transcript — things a good teacher would remember: facts about their life, interests and tastes, running jokes, and one short summary of what was discussed. Do NOT extract things already in the existing notes. Copy names and proper nouns VERBATIM, exactly as spelled.

EXISTING NOTES:
{{EXISTING}}

TRANSCRIPT:
{{TRANSCRIPT}}

Reply JSON: {"memories": [{"kind": "fact"|"interest"|"joke"|"summary", "text": "<one line, English>"}]}
Return an empty array if nothing new. At most 6 items.
