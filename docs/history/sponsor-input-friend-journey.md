# Sponsor Design Input — The Friend's Journey (post-restart download)

**Status: RECEIVED** — this is the sponsor's raw design input, recorded faithfully, not yet a spec. It is the input the REBUILD-BRIEF said to wait for. Specs derived from it get ratified individually; where this conflicts with older docs, this records *intent* and the conflict is flagged below for explicit resolution, not silently resolved.
**Session:** rebuild session (restart declared 2026-07-10).

## The goal, stated by the sponsor

Planning complete enough that when the build order comes, **Claude codes the entire project from scratch with zero sponsor help, to shippable**. The specifics really matter; the method for extracting them is walking real user journeys.

## The journey: the German friend

The reference user for this download: the sponsor's friend — **native Japanese speaker, learning German**, knows *nothing* about how the program works, unknown German level (probably weak).

1. **Arrival.** Sponsor tells him about the GitHub repo → he clones it → launches via a **BAT file**.
2. **Onboarding walkthrough** (assumes zero knowledge): explains what's going on; asks him to **enter the API keys**; pick **native language** (he'd choose Japanese or English) → native language drives the walkthrough/UI; pick **target language — any language** → German.
3. **Placement, announced.** He's told he is being tested, what the test is for, with basic instructions. It tests **the basics**: reading, writing, listening — spelling↔sound identification ("if he knows how the words are spelt, and can identify the sounds by how they're spelt"). Speaking not tested yet. (Sponsor defers to the existing placement design in docs for mechanics.)
4. **He fails** (doesn't know the basics) → he is **not** placed into Chat. Instead —

## The Beginner Wing (NEW — mostly undesigned, sponsor's words)

A **separate area of the program** for learners too early for Chat ("when you're young in the language, these are the special activities"). These activities would be useless to someone who can already chat.

- **A dashboard** offering a few different activities to choose from — phonetics, pronunciation, basic words. The full activity inventory **does not exist yet and must be designed together** ("we haven't even talked about all these activities yet — they're not in the design documents").
- **Phonetics** — the Jeff Brown method (this is Script Garden's territory): learn the sound-symbol system one-by-one or in **groups of ~5**, until he can read German and know how everything is pronounced **even without knowing the meanings**.
- **Basic words & sentences — via a chat method, but NOT the main Chat**: a separate beginner chat where **the teacher speaks the student's NATIVE language** to help them learn. Jeff Brown ethos still binding: **no grammar instruction, never spelling out how the language works** — comprehensible input teaches the basics. Purpose: carry the student to main-Chat readiness. (Sponsor: "I haven't thought about all the different ways to teach them the basics — the point is to figure out how to get somebody to that level and what activities they'd need.")
- **Graduation screen** — a ceremony when they reach Chat readiness: they've graduated into the normal app, ready to start building the hoard. A learner who **aces placement** is placed *as if already graduated* (skips the wing).

## The main app (confirms existing docs, with emphasis)

- Chat is the core: identify what the student understands and doesn't, count word encounters, converse about **what they're actually interested in**, build the lexicon/hoard.
- **The unlock tree**, with a mandate: every unlock is **a big event** — celebrate it, then **introduce the activity: what it is, how to use it, how it will benefit them**.
- The thesis restated: hoard knowledge → content the student can understand (+1) about topics they actually care about — in the Eavesdropper's overheard conversations, in generated stories, everywhere.

## Interconnection requirements (elevated to first-class)

1. **Universal services, available from any scene:** look up a word's definition, add it to flashcards, add it to the Black Book — these appear throughout the program and must be built once, shared everywhere.
2. **Content cross-feeds many-to-many, not one-way:** a generated story's content can be *talked about* in Chat, *listened to* in the Eavesdropper, etc. Every activity both consumes knowledge gained in Chat **and feeds back** information that improves Chat and every other activity.
3. **The proof it works** (sponsor, from the skeleton): having chat content feed the other activities already felt "like the whole thing is a class made just for you" — flashcards existed for him without his ever thinking about them. This feeling is the product.

## Process & architecture mandates

- **Each activity is its own project:** its own spec (the sponsor wanted to change many things about the skeleton versions), PLUS its interconnection story — how it's placed in the whole, what it takes from Chat/the hoard, what it gives back.
- **The named fear:** building one thing at a time → retroactive database/architecture changes → spaghetti monster. **Mandate: really good architecture up front — clean separation of concerns, maximum code reuse — before the build.**

## Round 2 — Basics Chat detail, memories, process mandate (same session)

**Basics Chat, multifaceted (sponsor's design, may split or stay one activity):**
- Speech simplified radically; topics are simple commonplace things (name, age, hobbies, weather, breakfast).
- Teacher **may mix the native language with target words** to establish meaning — e.g., for a JA learner: "Did you have 朝ごはん this morning?" (the sandwich/code-mixing technique).
- The student can **always ask for clarification** ("could you explain this?" — including sentence structure). Hope: Jeff Brown's method makes asking unnecessary; requirement: the option always exists. **No student should ever feel lost.**
- Starts at pure **yes/no questions** ("Is the weather hot today?").
- **Generated response options** the student picks from (はい、いいえ、時々); as the student learns words, responses incorporate them. **Rule: suggested responses use ONLY words the student should already know. The teacher may use unknown words — deliberately, when it decides the student needs them.**
- **No curated syllabus needed:** the LLM knows the standard beginner blocks (every textbook starts the same way); don't over-engineer a word list.
- **Graduation trigger (sponsor's line):** when the teacher can speak entirely in the target language AND the student is writing their own responses rather than only selecting → move to the real app.

**Beginner Wing CI ideas — Claude ordered to propose** (sponsor's seeds): generate **images** from what the student says (Gemini billing now PAID — V-6 unblocked, image API live); a story that changes based on the student's choices; the collaborative story game (each side contributes/picks a word); beginner-level memory games. → See [beginner-wing-proposals.md](beginner-wing-proposals.md).

**Memories (new cross-cutting feature):** at points in the conversation, summarize and decide what to **commit to memory** — the student's interests, facts about themselves — used later so nothing feels disconnected. The hoard already describes interests through its words, but explicit memories are what make the experience feel *elevated* — the anti-goal is the student feeling like they're in a generic course, not unique, not **seen**.

**Process mandate (sponsor as boss):** Claude produces all the standard project-development documents and drafts — personas/user profiles included — as an employee pitching to his boss; the sponsor reviews, he does not co-author from scratch. **Target pace: suite done to a suitable extent within a couple of days.**

## Round 3 — redlines on the App Map & proposals (same session)

**Decisions:**
- **Imagery = emoji-first + composition, images for complexity.** The skeleton's emoji worked "extremely well," including compositions (👦+💧 for *young man drinking water* — "really clever"). Simple concepts (cat, dog, water, fire) stay emoji; generated images for complicated ideas and whole scenes ("three bears, one wearing a hat, walking on two feet" — the picture carries meaning for words the student can't read yet). **Named pitfall:** if the app asks "what color is the scarf?" and the scarf is blue but it says red, it's worse than nothing → vision-fidelity capability test required before image-based activities ship.
- **Memories: auto-save + editable.** CONFIRMED.
- **Localization: English static only; every other native language LLM-auto-translated** — the friend becomes the first quality tester (sponsor can help him correct).
- **Graduation & all thresholds: multiple triggers** (script coverage, per-game progression, word counts) — **all tunable knobs**, tuned after real users give feedback ("too early / too late / wish you'd introduced this sooner"). Don't over-design numbers now.
- **Dashboards: possibly ONE central dashboard for both wings** — stats like login count, usage, words-encountered are wing-independent. Decide after the dashboard feature lists are drafted. OPEN.
- **Session start:** app knows onboarded/placed state per language; **restart-from-scratch button** (back to onboarding — for testing, and returning users wanting a fresh profile); multi-language: continue an active language, onboard a new one, or pick among actives.
- **Wing movement:** graduates can always return to the Beginner Wing (finish pronunciations/words they skipped); a self-serve door to the main wing exists ("let the student go to the main wing whenever they want"); the wing's whole purpose is keeping basics *out of the way* of experienced learners (college Japanese 1–2 → never sees it).
- **Content pool + memories are CHAT-CENTRIC.** Chat (the sun) creates the content and memories that everything else pulls from; other activities do NOT push their products into Chat's context (context-window instinct: the teacher doesn't need to read a story the student wrote elsewhere — the student can just tell the teacher about it). Words flow to the lexicon from *everywhere* — that is the universal channel and "exactly what we want." Option explicitly kept open to widen later.
- **Word lifecycle corrected: a click never auto-creates a flashcard.** Cards only on explicit intent — and intents differ (didn't know the kanji vs. knew kanji not the reading vs. wants exposure vs. **collocation-in-context**: select a word inside a sentence → card carries that sentence; possibly later scope).
- **FSRS decoupled:** flashcards and live encounters are **completely separate systems for now** — no incidental due-date nudging (reverses doc 02's "anti-Anki advantage" line); the shared data only helps decide *what becomes* a card.
- **Furigana drop-off: high priority, implement well.** New interaction: clicking a furigana-dropped word shows **the furigana first**; a second click opens the full reveal.
- **Script Garden generalized:** for German it's syllable/pronunciation basics; goal = the student can basically sound out words (acknowledged: EN/DE pronunciation is context-dependent; "basic understanding" is the bar).
- **Black Book simplified:** student-managed and self-reviewed — **no evidence machinery, no celebrations**; the app's only job is a suggestions list of candidates when the student visits.
- **Scope: JAPANESE-ONLY focus now.** The core must be strong enough that German (friend) and Korean (sponsor's next) work from the core alone; language modules (JA: kanji, radicals + radical-learning activities) are core product value — a public release means people building modules for languages the sponsor has never heard of.

**Proposals feedback:** Picture Talk revised — no student-driven image subject (would need native language); just show the scene and run circling questions. **Audio on essentially everything written in the wing** (they can't read yet). Story Weaver risk flagged: student may have no fitting word / not understand the options. Fork in the Road = the best idea; contingent on the vision test. **Sound Safari: prototype ordered.** Pairs: worth building and trying. **All wing ideas require capability try-outs** — great on paper, must verify the AI can execute. Activities may pipeline (teach in one, drill in another) or use repetition-until-right (wrong guesses are how first exposure happens; that's fine). Echo Chamber deferred. **Wants more creative game ideas** — e.g., a 2D game where you run around as a character assembling words in the right order while monsters chase you.

**Questions asked (answered in chat):** what evidence/queue/content-pool/memories concretely are; whether APIs report spend; browser auto-translate vs. own localization; whether English prompts can yield native-language output.

## Conflicts & gaps this input surfaces (Claude's list, for discussion — nothing resolved here)

1. **The Basics Chat vs. standing rulings.** The one-Chat ruling (07-10) and "Bridge Chat = last-resort restraint behavior" governed the *main* Chat. This input introduces a **separate beginner-wing chat activity where the teacher speaks the native language by design**. Reading to confirm: the main Chat stays exactly as ruled; the Basics Chat is a different activity living in the Beginner Wing. Needs sponsor confirmation + its own spec.
2. **German is now launch-relevant, not someday.** The friend is the second real user: German content generation requires the non-contiguous MWE (separable verb) support doc 03 flagged as a prerequisite, plus a `de` rulebook — and his native language being Japanese makes **full UI/onboarding localization into the native language** a real requirement, not chrome polish.
3. **Schema gap (exactly the retroactive-change risk the sponsor fears):** `knowledge_state.item_type` is `lexeme|kanji|grammar` — **script/phonetic symbols** (Garden progress: kana, jamo, German grapheme-sound pairs) have no tracked item type yet. Must be settled in the architecture pass, not discovered mid-build.
4. **Beginner Wing inventory** — the set of activities between "failed placement" and "graduation" is undesigned; the sponsor wants to design it together.
5. **Routing update:** old model was "P1 fails → Script Garden; otherwise → Chat." New model: placement routes into **the Beginner Wing dashboard** (of which the Garden is one activity) or into the main app (as graduated). Docs 04's routing section will need this correction when specs are written.
