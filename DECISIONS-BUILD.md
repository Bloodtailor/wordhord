# DECISIONS-BUILD — blocked-decision log (what · why · how to reverse)

One line per decision made where a spec was silent, per the ultracode protocol. Newest last.

- **.env resolution: repo-local `wordhord/.env` wins, else parent project-root `.env`.** Why: keys already live at project root ("existing .env at project root"); repo hygiene wants the repo itself keyless. Reverse: change `ENV_SEARCH_PATHS` in `app/core/config.py`.
- **Python: venv from `py -3` launcher (3.12 on this machine), floor 3.10.** Why: both present; 3.10 syntax used nowhere. Reverse: edit run.bat.
- **FSRS: pinned `fsrs` PyPI package (py-fsrs), per build-scrutiny "pinned Python library".** Reverse: swap `services/fsrs_adapter.py`.
- **TTS voice: resolved live from the account's ElevenLabs voice list (first voice) when language.settings.teacher_voice is unset; persisted to app_state.** Why: no voice IDs may be invented; voice *taste* is a TOUR item. Reverse: set teacher_voice in Settings.
- **No-raw-text law, batch form: multi-word generated strings (game rounds, placement sentences/dialogues, weaver stories) pass `annotate_batch` (one LLM call per cached batch → validated envelopes → pool). Single-word items (pool words, placement vocab, garden symbols) resolve identity directly via `identity.resolve_token` — a one-token envelope's degenerate case.** Why: full per-string annotate calls would multiply latency/cost for content whose identity work is already done at the word level. Reverse: route singles through annotate_batch too (one-line change in each generator).
- **✎ "queue this pattern" creates a recall Card directly (front=student sentence, back=native way).** Why: queue table is lexeme-keyed; the sentence pair IS the reviewable artifact. Reverse: add a pattern queue table.
- **WebView2 launches with `--use-fake-ui-for-media-stream` (mic permission auto-granted with the real device).** Why: local single-user app; Chromium's permission dialog inside pywebview is fiddly (the known YELLOW risk). Reverse: drop the flag in app/main.py open_window.
- **In-session identity arbiter is heuristic-only (senses accrete, near-misses split flagged-unverified); LLM arbitration lives in `identity.llm_arbiter` for offline/batch use.** Why: an LLM call inside an open SQLite write transaction deadlocks the spend ledger (measured live). Reverse: pass `llm_arbiter` explicitly where a session isn't held.
- **spend.record buffers in memory on lock collision, flushes on next call.** Why: the meter must never block or lose a row. Reverse: none needed.

## Sponsor redline session (2026-07-09, post-tour feedback)

- **P1 placement payload now includes the `answer` index.** Why: the built payload dropped it, so the client scored every tap wrong — 3 phantom misses ended the rung ("the placement test is impossible"). p1_items also samples kana without replacement now (a missed sound never repeats inside one probe). Reverse: n/a, it's a bug fix.
- **All 11 wing games unlocked from day one (`WING_GAMES` min_words → 0).** Why: sponsor decision — a game that needs words the student lacks says so inside the game, not with a lock. Reverse: raise the numbers in config.WING_GAMES.
- **Dev Tools room at `/dev`** — grants words/symbols/queue, sets chat signals, fires any celebration, jumps wing↔graduated, resets placement, clears chats, warms media. Writes real state through real services. Reverse: drop "dev" from main.py's router list.
- **Popover 🔊 plays the kana reading, not the kanji surface.** Why: a lone kanji with no context makes TTS guess the reading, often wrongly. Same fix for placement P2 audio. Reverse: n/a, bug fix.
- **Settings voices load via async `/api/settings/voices` (10-min cache).** Why: the inline provider call made every Settings visit hang seconds. Reverse: n/a.
- **Chips carry a `gloss` (annotate_bundle v1.1).** Why: a wing student can't read the chip they're about to send. Old cached chips render without glosses until refreshed.
- **Generated illustrations (gemini-2.5-flash-image) for word tiles + Picture-Talk/Fork scenes**, cached forever under data/content-cache/images, spend-guarded, emoji is the permanent fallback. Scene prompts live server-side keyed by hash (`media_scene_prompts`). Reverse: remove img fetches in games.js; caches are inert files.
- **SFX palette (ElevenLabs /sound-generation)** — 7 named clips generated once, cached under content-cache/sfx; UI.SFX with a persistent mute. Reverse: delete the cache dir + the sfx calls.
- **Toast layer + per-page help (`ui.js`)** — pending celebrations toast on non-Home pages (Home still runs the ceremony); a ？ fab opens per-activity instructions. Auto-read toggle in chat topbars (basics defaults ON).
- **Symbol id bases moved to config (SYMBOL_HIRA_BASE/KATA_BASE).** Why: dev room needed them and rooms may not import rooms (the lint enforced it).
- **/placement auto-starts a run when none is active.** Why: reset→/placement used to bounce to onboarding.

## Room-by-room sweep (2026-07-10, "improve everything one by one")

Every activity was PLAYED to completion in a real browser this session; each defect below was found by hitting it live, fixed, and re-played green.

- **`parent.append(h(...)).style` crash pattern (13 sites, 9 rooms).** `Element.append()` returns undefined, so every one of these threw mid-render and killed the rest of the screen: drills (cloze sentence), dojo (practice line), kanji (×6, whole study panel), journal (entries), listening (question), eavesdropper (check), garden (lesson-close), **placement P3/P4 (choices never rendered — the ladder dead-ended)**. All rewritten as create→style→append.
- **Static assets now cache-busted (`?v=<mtime>` via a Jinja global).** WebView2 kept serving week-old JavaScript after updates — fixes shipped but the window never ran them. This alone explains a chunk of "still shit."
- **P4 scene emojis flattened server-side.** The generator returns `["☕","🌅"]` arrays; the client compared them to strings — every P4 answer scored wrong and the buttons showed commas. `_flat_emoji` normalizes p2/p3/p4 options + answers.
- **Safari: missed words re-queue at most once** (a struggling player could previously circle forever and never clear the scene); found-tile labels no longer stack.
- **Stranger drill was unanswerable**: `_split_stranger` bailed on a missing meta key and shipped the original word list with no stranger in it; now reconstructs from the stranger sentence and skips unanswerable items. Double-tap over-count guarded.
- **Rule 11 (rulebook + prompt): digit surfaces may read in katakana** (０→ゼロ). The validator killed whole-turn annotation over one fullwidth zero (found live on ３対０).
- **Language wedge fixed** (see task): Home prefers placed profiles; placement /start fails kindly for pack-less languages; onboarding locks them with "content pack coming soon". Aaron's state repaired: empty ko profile archived, latest ja profile restored — knowledge/chat data is keyed by user+language and was never lost.
- **Reader lookup counter armed once** (was re-attached per page, inflating counts). **Dictation actually plays the promised slow third replay** (0.7×). **Flashcards speak the kana reading, never bare kanji; cloze fronts stay silent** (audio would say the answer). **Garden lessons: exit button, clean-hits counter, unseen tiles show faint kana instead of a dot wall, SFX, working end screen.**

## Multi-language session (2026-07-10 #2, "restart must be zero; any language")

- **Restart is now truly from zero.** Learner data was user+language-keyed and survived profile archiving, so a "new" run inherited the old hoard. `services/profile_archive.py`: restart exports every learner-owned row (tables found by inspection: any with user+language columns, + goldlist entries + personal content kinds + `:{user}:{lang}` app_state) to `data/archives/<lang>-<ts>.json`, then wipes; the archive filename rides the archived profile; **"bring back" reimports it** (verified live: 65 words→0→65). Infrastructure caches (placement items, wing pool, TTS/image caches) survive by design — they're invisible and expensive.
- **Backup ≠ archive, and both restore now.** Backup = whole-database snapshot (all languages); archives = one language's learner life. Settings lists backups with a **staged restore**: the file copies to `restore-pending.db`, and `core/db.py` swaps it in before the engine opens on next launch (current db backed up first).
- **Any language is startable.** `services/languages.py` (registry + active-language on user.settings + tl-share detection per script), 14 generic templates under `prompts/shared/` (the loader's existing fallback), `services/script_service.py` (ja keeps hand-built kana+ids; others generate a grouped inventory once — verified: ko produced Basic Vowels/Consonants/Common Syllables jamo stages), placement P1 draws from script config (Hangul probes verified live), P1 auto-skips for trivially-known scripts. Korean run verified end-to-end: onboarding → placement → wing → garden lesson → Basics Chat S0 sandwich turn with glossed chips.
- **Language switcher** in the sidebar (started languages + "＋ new"); onboarding fast-path when keys exist; `render.page` resolves the active language for every page, so `lang` flows to all client API calls.
- **Garden group-opening rule fixed**: a later stage shows when the previous is ≥90% grown OR lessons have touched it (katakana was being taught while hidden). Coverage now uses the first group's real size, not a hardcoded 46.
- **Placement spec conformance**: P2 gate is a clean 5-streak; P4 sentences carry 🔊; audio failures announce themselves; re-tests get check-up framing on results.
- **Mic picker + live-level test in Settings** (deviceId persisted client-side; Dojo honors it). **Furigana pref renders only for languages that have furigana.** **Exports (Settings + Atlas) report counts and the exact output path** instead of silently downloading nowhere.
