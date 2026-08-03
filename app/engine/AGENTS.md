# app/engine — the content machinery

## Purpose

Generate, self-annotate, verify, and identify all study material. This is what makes click-to-
reveal, adaptive furigana, and evidence posting work everywhere for free: every word on screen
already knows what it is.

Imports `app/core/` and `app/platform/` — the model gateway and the language registry are below
this layer, which is why `app/platform/` exists.

**Context in, envelope out.** A generator takes a `LearnerContext` (`context.py`) and returns a
validated envelope. It does not decide which words are due, what the learner likes, or where the
result is shelved — `services/authoring.py` gathers the first two and does the third. The context
is frozen plain data on purpose: there is nothing in it the engine could use to go fetching more.
When a generator needs something new, add a field and fill it in `authoring.py`.

**Nothing here imports `app/services/`, and there is no exception list.** `twopass.py` is
generation only — the turn (transcript, evidence, unlocks, the register ladder) belongs to
`services/conversation.py`. `tests/test_engine_is_pure.py` is the behavioural half of that rule:
no engine file opens a database session (three named exceptions, each with its reason), the
context types are frozen plain data so a generator cannot go fetching, and a default context still
produces a working prompt.

## Ownership

| File | Owns |
|---|---|
| `prompts.py` | `load(task, lang)` — the language's own file first, from any root, then the generic `shared/` one. `roots()` is the search path: core, then each `modules/*/prompts`. Two rules on two axes: **`{lang}/` beats `shared/` wherever either lives** (that layering IS multi-language support, and Japanese's pack is `modules/lang-ja/prompts/ja/`), and **within a tier core wins and a module may not shadow** (a failing test, not a precedence rule). `language_pack(lang)` answers whether a language has a pack at all. |
| `envelope.py` | The envelope contract: `validate`, `canonicalize`, `known_rate`, `parse_llm_json`, `generate_validated`. Each takes `language` as a **required** argument — the engine is below the language layer and must never guess. |
| `tokens.py` | The token predicates that are **not** any language's business: `is_punct_token`, `is_function_word`, `is_content_word`. They read `pos` and `function_word`, fields the envelope schema defines, so they mean the same thing everywhere. Twelve files used to import the Japanese rulebook to ask these. |
| `context.py` | The handovers between a service and the engine: `LearnerContext` (generators), `DrillContext` (drill sets, which need the whole hoard by status), `TurnContext` (a chat turn). Frozen, defaulted, plain data. |
| `identity.py` | Token → lexeme resolution, steps 0–3, near-miss arbitration, MWE registration. A new lexeme is handed to the language's `index_lexeme` hook — ja writes one `lexeme_kanji` row per character there. The engine used to write those rows itself, so it knew a Japanese table by name. `ensure_grammar(s, language, canonical_id, …)` is the one place grammar-point identity is decided — the Eavesdropper's decoder used to mint its own rows beside it. |
| `localtok.py` | Offline tokenization: the generic spaced-script segmenter, plus the `tokenize` hook a language module plugs into. |
| `annotate.py` | Local-first annotation: local tokens matched read-only against the database, one small LLM call for the rest. |
| `twopass.py` | Chat, speaking only: `build_converse_messages` / `stream_turn` (pass 1), `draft_teacher_turn` / `draft_student_reply` / `annotate_batch` (pass 2), and `register_step` — the ladder as arithmetic, testable without a database. |
| `generators/` | Parent-owned, no child rail. `__init__.py` drafts reader chapters and drill items; `eavesdrop.py` and `extensive_listening.py` draft two-voice scripts; `episode.py` drafts a Pimsleur audio lesson (and raises `EpisodeUnusable` with the reason when the script runs into the token ceiling); `drill_sets.py` drafts the four drill sets. Every `draft_*` returns envelopes and stores nothing. |

## Local Contracts

### The envelope — the contract everything speaks

Every generation task returns one envelope. **There is no "just write text" path anywhere in the
system.** Hard requirements enforced by `envelope.py`:

- tokens concatenate **byte-exactly** to `text` (machine-checked, hard-fail with a bounded
  feedback-retry loop in `generate_validated` — whose feedback is **numbered per attempt**, so a
  repeated correction can't be answered by `providers.pay_once` with the reply it is retrying)
- readings in hiragana, except katakana loanwords which keep katakana
- every non-punct token carries `lemma`, `lemma_reading`, and a gloss
- grammar points reference a named registry
- `meta.annotator: "local"` marks envelopes that came through the fast path

The UI renders entirely from `tokens`. A broken reveal or broken furigana means a malformed
envelope — find who stored it.

### The rulebook (ja-0.1) — not in this layer

Versioned per language, embedded in the prompt **and** enforced in code. It is the LANGUAGE's,
so it lives in the language: `modules/lang-ja/rulebook.py`, mirrored by that module's
`prompts/ja/_rulebook.md`. The engine never imports it — the rules arrive through the
`canonicalize_token` / `reading_is_valid` / `multiword_spans` / `normalize_for_compare` /
`conventions_version` hooks. The numbered rules are listed below because the envelope contract is
what they act on, and reading one without the other explains neither.

**A language with no rulebook is not a broken language.** Core stamps `<lang>-0.0` on the
envelope, validates no script rule it was never taught, canonicalizes nothing, and finds no
multiword spans — which is exactly right for Korean and German today. Every one of those is a
documented fallback in `app/platform/language_modules.py`, not an accident.

1. Readings hiragana; katakana loanwords keep katakana.
2. いい lemmatizes as いい, variant-linked to 良い/よい.
3. Conjunctions are function words.
4. Suru-verbs: noun + する, **and** auto-registered as an MWE lexeme.
5. Particles/aux/copula are closed-class function words and are **excluded from known-rate** —
   they are ~44% of tokens, and counting them fakes comprehension.
6. Proper nouns flagged `non_study`, excluded from stats and queues.
7. Contractions map to canonical grammar while keeping surface + register tags. The Eavesdropper
   decoder is this rule in reverse.
8. Counters are their own lexemes.
9. Orthographic variants (見る/観る) are distinct lexemes sharing a `variant_group`.
10. **Particle readings are orthographic** — は reads は, を reads を. From the V-5 audit.
11. **Digits may read katakana** (０→ゼロ). One fullwidth digit once killed a whole turn.

### Identity — the 200-word-passage problem

- **Step 0 — declare at generation.** Every token arrives annotated *in context* by the model that
  wrote the sentence. Ambiguity is never parsed out of bare text; the author declares it.
- **Step 1 — memo hit.** (language, surface, reading) → `surface_map` candidate set. Carries >95%
  of tokens once warm, with no LLM.
- **Step 2 — known lexeme, new form.** Append a `surface_map` row and link.
- **Step 3 — creation, guarded.** Rulebook-normalize first (kills convention-drift duplicates),
  then near-miss arbitration: merge or split. **Every adjudication is memoized** — judged once in
  the life of the database, then a lookup.

Lexeme match ≠ sense match: 電話をかける is a *new sense* of かける, and that new sense is the
sentence's +1 item. Sense arbitrations memoize by collocation.

**Two entry paths, one pipeline.** *Authored* content arrives annotated at source. *Retroactive*
annotation handles text the model didn't write — imported text and **the learner's own replies**
(crediting production evidence IS retroactive annotation). Underdetermined fragments are flagged,
not guessed.

**LLM proposes; the database disposes.** Difficulty is *computed* from the learner model, never
estimated by the model. Violations bounce with named offenders and the loop converges or the draft
is discarded. `config.NEW_ITEMS_PER_SENTENCE` is a per-sentence budget of new items with an
inferability requirement, not a word count.

### Local-first annotation (the default path)

`localtok.py` tokenizes offline. **Core knows one segmenter** — regex word segmentation for spaced
Latin scripts — and asks the active language's module for anything better through the `tokenize`
hook. Japanese plugs **SudachiPy Mode C** in from `modules/lang-ja/` (surface, reading, lemma, POS;
thread-local analyzers; its own rulebook applied pre-match). Korean has neither and
reports unavailable. `annotate.py` mirrors identity steps 1–2 read-only, then makes
**one `annotate_gaps` call for only the unmatched tokens**. Zero LLM calls when every token is
already in the hoard.

- **`GAP_CHUNK = 32` groups per call is load-bearing.** Output is a MEASURED ~90 tokens per group;
  an unchunked call truncated on fresh-DB reader chapters, the partial parse salvaged garbage,
  every gloss came back empty, and the symptom was "content None."
- Everything falls back to the full-LLM `annotate_bundle` path if localtok is unavailable or the
  gap call fails.
- **Student replies stay full-LLM by design** — `annotate_student_reply` grades coherence and
  writes the ✎ card, not just tokens.
- `grammar_points` are only detected when a gap call runs; a fully-matched turn gets none. Sense
  selection on the fast path is most-frequent-sense, with no per-occurrence disambiguation.

### Two-pass chat and the call-boundary principle

Pass 1 converses at full attention with no annotation duty; pass 2 annotates retroactively. A
single call doing both measured mechanical. **Split calls only where the *context* differs** —
conversation (persona + dossier) and annotation (rulebook + schema) are different contexts, so two
calls; but the ✎ correction card and 💡 chips share the annotation context and ride along in that
call. Chips are a separate `chips_only` micro-call, fired only when the turn asks a question.

Proper nouns are copied **verbatim** from the dossier through annotation — アーロン never becomes
アロン.

The conduct rules that bind the `converse` prompt (depth over breadth, one real question per turn,
director mode subordinate, corrections aside) and the register ladder are the pedagogy contract in
[`docs/01-assessment-design.md`](../../docs/01-assessment-design.md). Changing `twopass.py`'s
behavior against that document requires changing the document first.

## Work Guidance

- **Any new DeepSeek `json_mode=True` prompt must literally contain the word "json"** or the API
  returns HTTP 400. This codebase swallows generation errors as graceful degradation, so the
  failure presents as silently empty output. Grep the prompt string before shipping.
- Difficulty, known-rate, and item selection are computed here or in `services/frontier.py` — never
  asked of the model.
- New conventions become numbered rules in **both** halves of the language module's rulebook
  (`modules/lang-ja/rulebook.py` and its `prompts/ja/_rulebook.md`), not judgment calls at a call
  site — and never a branch in this layer.

## Verification

`tests/test_stage1_spine.py` (envelope + concat-exact), `tests/test_local_annotate.py` (the fast
path and its fallback), `tests/test_drill_sets.py` (set generation, fully network-patched).
`tests/e2e_synthetic.py` after any engine or prompt change — the unit suite did not catch the
gap-call truncation; the e2e did.

## Child DOX Index

No children. `generators/` is parent-owned and deliberately has no rail of its own.
