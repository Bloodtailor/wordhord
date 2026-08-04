# Authoring Beginner Wing content for a language

This brief is the wing's **generator** now (Aaron, Q2). The app never generates wing content on
demand; a human — or an LLM outside the app, working from this brief — writes the files below into
the language module's content folder and the wing reads them. A language with no files gets an
honest empty state, never invented content. `modules/lang-ja/content/` is the reference
implementation; `modules/lang-ko/content/` shows the smallest useful install (a script curriculum
alone).

Ask an agent: *"Author the Beginner Wing content files for LANGUAGE per
`modules/beginner-wing/AUTHORING.md`, into the content folder of its language module."*

## Ground rules (all files)

- **Target-language text only, in its normal writing system. No romanization, ever.**
- Absolute-beginner level: concrete, picturable, high-frequency. If a word needs a culture note,
  it is the wrong word.
- Kana-heavy / simplest-script spelling where the language has a choice — the learner may know
  only the first symbol group.
- **Check every TTS string by ear** (or STT round-trip): a lone symbol or very short fragment
  makes the voice guess the wrong language. Use elongated forms with native punctuation
  (いー。 아아.), a letter's real name (기역.), or the shortest natural carrier.
- JSON, UTF-8, no comments. A malformed file raises at read time, on purpose.

## The files

### `script.json` — the Script Garden curriculum

```json
{"learner_knows_script": false,
 "groups": [{"name": "<stage name in English>",
             "name_native": "<stage name in the language>",
             "symbols": [{"char": "<the symbol>", "sound": "<text the TTS speaks>"}]}]}
```

- 1–3 groups, earliest first, frequency-ordered; ≤100 symbols per group.
- Latin-script languages: only what English readers lack (accents, ß, ñ, pedagogically standard
  digraphs) and `"learner_knows_script": true`.
- **Ids are positional** (group *n* starts at 1000 + *n*·100): extend by appending; never reorder
  a shipped curriculum — the learner's symbol evidence points at positions.

### `wing/pool.json` — the beginner word pool the games draw from

```json
{"words": [{"lemma": "<dictionary form, normal orthography>",
            "reading": "<phonetic reading, per the language's reading_help>",
            "kana": "<most beginner-readable native spelling>",
            "pos": "noun|verb|adjective",
            "gloss_en": "<short gloss>",
            "emoji": "<ONE emoji depicting it, or null>",
            "band": 1}]}
```

- ~60 words; **at least 45 with an emoji** (the match games are emoji-driven).
- Everyday nouns/verbs/adjectives: animals, food, drink, weather, nature, family, body, home
  objects, transport, simple actions, simple adjectives.
- Words register as real lexemes on import; a revised file re-imports by itself (new words are
  added, existing ones keep their ids).

### `wing/simon.json` — Simon Says commands

```json
{"verbs": [{"lemma": "...", "reading": "...", "cmd": "<imperative the TTS speaks>",
            "emoji": "...", "anim": "jump|sit|spin|clap|drink|eat"}]}
```

Six verbs; `anim` must stay in the set above — it names the dog's animation.

### `wing/weather.json` — the daily Weather Report questions

```json
{"questions": [{"icon": "🌡️", "q": "<tiny true question about today>",
                "opts": [["<emoji>", "<answer text>"], ...]}],
 "weekdays": ["<7 one-character-ish day labels, Monday first>"]}
```

Three questions is the shipped rhythm; every option must be a true-able answer, no wrong choices.

### `wing/ui.json` — the games' target-language chrome

```json
{"hear": "...", "hear_again": "...", "hear_all": "...", "surprise": "...",
 "the_end": "...", "caught": "...", "more_count": "... {n} ...", "find_count": "... {n} ..."}
```

Tiny phrases the game buttons speak/show (hear it, again, the surprised interjection, "the end",
"caught!", and the two `{n}`-templated counters in Hidden Object). Missing keys fall back to
English chrome.

### `wing/rounds/oddout.json` — Odd One Out

```json
{"batches": [[{"cat": "<category word>", "cat_reading": "<reading>",
               "items": ["<3 emoji that belong>"], "item_words": ["<their words>"],
               "odd": "<1 emoji that does not>", "odd_word": "<its word>"}]]}
```

≥3 batches of 5 rounds; a random batch serves each play. Categories a beginner meets (food,
animals, vehicles, drinks…). Use pool words, mostly.

### `wing/rounds/rush.json` — Word Rush

```json
{"batches": [[{"words": ["<the sentence, split word by word>"], "gloss": "<EN>"}]]}
```

≥3 batches of 6 very short natural sentences (2–6 words), simplest-script spelling with the split
the learner taps back into order.

### `wing/rounds/fork.json` — Fork in the Road

```json
{"hero_prompt": {"q": "<who goes with you?>", "heroes": [["🐕", "<word>"], ["🐈", "<word>"]]},
 "batches": [{"scenes": [{"art": "<2-4 emoji>", "line": "<question, may contain HERO>",
                          "opts": [{"text": "<sensible>", "ok": true, "comic": ""},
                                   {"text": "<grammatical but absurd>", "ok": false,
                                    "comic": "<one gentle comic line>"}]}],
              "end_line": "<happy ending, may contain HERO>"}]}
```

≥3 batches of 4 scenes. Exactly one sensible option per scene (the client shuffles). `HERO` is
replaced with the learner's chosen companion word at serve time.

## What is NOT authored

Sound Safari, Pairs, Karuta, Hidden Object and Story Weaver run on the pool alone. Picture Talk
and Story Weaver still call the model live — they are interactive by nature (a real generated
image; a story that follows the learner's picks) and are the wing's two deliberate exceptions.
