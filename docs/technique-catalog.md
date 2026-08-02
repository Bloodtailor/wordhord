# Technique Catalog — Classic Methods as Platform Features

*Every famous language-learning technique, and how Wordhord realizes it. The unifying fact: nearly
every one is a thin view over the same shared services — the learner model, the +1 content
generator, TTS/ASR, and the evidence log. That's why one platform can offer twenty of them where an
app offers one.*

Every activity both *consumes* the Compendium (fitted content) and *feeds* it (evidence). The built contract for each room is [`app/web/routes/AGENTS.md`](../app/web/routes/AGENTS.md).

## Memory & retention

| Technique | What the learner does | How Wordhord does it |
|---|---|---|
| **FSRS flashcards** | rate recall; the scheduler spaces reviews at the edge of forgetting | four genuinely different auto-generated card types (recognition, recall, cloze, audio) from queued words, plus phrase and custom cards; describe-an-edit and describe-a-card let the learner reshape a card in words; annotated fronts/backs with full lookup. FSRS is self-contained scheduling. |
| **The Black Book** | the few hardest words, reviewed daily until conquered | auto-nominated by a leech query (3 fails / 3 days), student-confirmed entry, ~7 suggestions cap (manual adds uncapped), struck-through-and-kept on graduation. |
| **Cloze deletion** | fill the blank in a known-context sentence | one of the four drills; a mastery gate. |
| **Sentence mining** | turn any encountered sentence into a study item | ⛏ on any word (or drag the pickaxe onto a token) → a cloze card with the containing sentence + gloss + usage note. A verb available everywhere, not a room. |
| **Goldlist** | periodic distillation of words you still like and still miss | a low-tech list over the evidence log; a reflective mode, contrarian to SRS. |

## Input — reading

| Technique | What the learner does | How Wordhord does it |
|---|---|---|
| **Extensive reading (tadoku)** | read a lot at ~98% known; skip and drop freely | the unified **Reader**: +1 retellings and originals, reveals available but flow nudged, a first-class guilt-free "drop this book". |
| **Intensive reading** | short text, unpack every word and nuance | the same Reader with the intensive annotation layer toggled on — not a separate room. |
| **Karaoke reading** | listen while text highlights word-by-word | native karaoke folded into the Reader: a listen-along toggle with word-level sync and auto page-turn. |
| **Adaptive furigana (JA)** | furigana fades per-kanji as mastery grows | rendering policy from per-kanji knowledge state; JA-only (romanization is banned everywhere; other scripts bind to sound via audio). |

## Input — listening

| Technique | What the learner does | How Wordhord does it |
|---|---|---|
| **Extensive listening** | fitted audio at length: stories, monologues | +1 text → TTS, generated via a job/poll pattern so the app never freezes. |
| **Dictation → The Advice Line** | hear a line, respond | reimagined as a friend's short problem+question audio with genuine/silly options; hear-channel evidence per content word. One of the four drills. |
| **Eavesdropping** | overheard native-speed two-voice conversation | two-voice TTS + a reveal ladder + a contraction decoder (the rulebook's register rules in reverse). |

## Speech

| Technique | What the learner does | How Wordhord does it |
|---|---|---|
| **Shadowing (Dojo)** | speak over a model line; chase the target | a wizard that runs the V-3 ASR check live at first use; lines in a chosen or custom voice; record → verified transcript → feedback. |
| **Chorusing** | many rapid reps of one short chunk | a Dojo loop mode. |
| **Pimsleur-style audio** | anticipate the phrase before the answer, at expanding intervals | a generated prompt→pause→answer script stitched into one downloadable episode WAV. |
| **Pitch/pronunciation focus (JA)** | targeted contour practice | **hidden**: V-4 measured pitch-accent data at 60% cross-model agreement (95% bar), so the room shows an honest banner instead of unverified data. |

## Output — production

| Technique | What the learner does | How Wordhord does it |
|---|---|---|
| **Tutor conversation (THE CORE)** | target-language conversation; click-to-reveal; queue | the assessment instrument and the product's heart. ([01-assessment-design](01-assessment-design.md)) |
| **Language islands** | script and drill personal monologues until automatic | learner drafts → native-way reformulation → island stored → drilled, with live-use detection when the phrase reappears in chat. |
| **Journal with correction** | free writing; native-style corrections with diffs | reformulation pipeline + diff + one content reply. |
| **Bidirectional translation** | L1→L2 against your own past comprehension material | reuse the verified pool; produce-channel evidence. |
| **Roleplay** | transactional scenarios (order food, ask directions) | Tutor persona variants + scenario scripts + an accommodation dial. |

## Whole-approach modes

| Mode | What it is | How Wordhord does it |
|---|---|---|
| **Zero-start (Brown mode)** | target-language-only from absolute zero, meaning via pictures and yes/no | the Beginner Wing: Script Garden + Basics Chat + the 11 CI games. |
| **Script bootcamps** | kana / hangul from zero | the Script Garden, generated from each language's script config. |
| **Daily set** | one tap = today's mixed micro-routine | a composer over existing activities; shrinks to the time you have. |

## Deliberately not built

- **TPR (physical response)** — needs a body and a room; faking it in an app would be theater.
- **Human-tutor marketplace** — a different business entirely.
- **Anki import/export** — superseded by the built-in FSRS cards.
