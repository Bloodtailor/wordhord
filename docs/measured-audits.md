# Measured audits — what the models can and cannot actually do

*The evidence behind the engine's design. Everything here was measured, not assumed. The engine's
operating rules derived from these findings are the contract in
[`app/engine/AGENTS.md`](../app/engine/AGENTS.md); this document is the record of why they are what
they are. Add to it when you measure something; do not restate the rules.*

## The founding finding

An early spike asked DeepSeek to generate two N4 paragraphs **and** annotate every token (surface,
reading, lemma, lemma_reading, POS, gloss, function-word flag, band) as strict JSON. Result: valid
JSON first try, tokens concatenated byte-exactly, **25/25 readings correct** including conjugated
forms, glosses acceptable, ~$0.0005 per envelope.

Two conclusions, both still load-bearing:

1. **Structured self-annotation beats free-form.** Free-form ruby produced reading errors; the
   per-token envelope produced zero. Making the model fill explicit fields per token is itself an
   accuracy mechanism — which is why there is no "just write text" path anywhere in the system.
2. **The hard problem is conventions, not correctness.** Every gap found was a *decision* the model
   cannot make for us (how to lemmatize いい, how to split suru-verbs). Identity requires a rulebook.

## Capability audit

| Capability | Verdict |
|---|---|
| Natural target-language prose, difficulty-steered | Strong |
| Structured self-annotation of output | Strong (scaled in V-5) |
| Readings and furigana | Strong *in envelope mode*, weak free-form |
| Lemmatization and segmentation | Strong with pinned conventions |
| Glosses and definitions | Strong for common words (V-1) |
| Difficulty banding without imported lists | Consistent (V-2) |
| Identity arbitration — sense new-vs-known, reading disambiguation, merge/split | Strong, 8/8 |
| Retroactive annotation of text the model didn't write, including kana homophones | Strong, 23/23 — this is the path that credits learner replies |
| Pitch-accent facts | **Unverified — V-4 failed. Not stored.** |
| One call doing both deep conversation and meticulous annotation | **Weak** — went mechanical; fixed by splitting into two passes |

**What models cannot reliably do, designed around rather than wished away:** hit an exact
difficulty blind (we compute realized known-rate and regenerate); stay consistent across calls (the
`surface_map` memo makes identity deterministic once verified); know true frequency (coarse bands
now, emergent frequency from our own pool later); be trusted on rare-word facts (verification,
bands, and a flag button); emit valid JSON every time (schema validation plus bounded retry).

## Build-night audit results

| Audit | Result | Verdict |
|---|---|---|
| SSE into pywebview | 20 chunks over 1372 ms in real WebView2 — genuine streaming | **PASS** |
| Mic in WebView2 | `getUserMedia` + `MediaRecorder` captured audio | **PASS** |
| V-5 envelope at scale | 10/10 paragraphs, 394 tokens, 347 readings referee-checked, **0 reading errors** (bar ≤0.5%), 0 concat failures | **PASS** — no tokenizer referee needed |
| V-1 gloss audit | 129 glosses cross-model checked, **0 errors** (bar ≤1%) | **PASS** |
| V-2 banding | 101 words × 2 models, **101/101 within ±1 band** (bar ≥85%) | **PASS** |
| V-4 pitch accent | 50 words × 2 models, **60% agreement** (bar ≥95%) — the models genuinely do not know it | **FAIL** — the pitch room hides with an honest banner; no pitch field is stored |
| V-8 vision sanity | referee identified 4/4 scene objects | **PASS** |
| V-9 emoji fitness | 40/40 picturable words got a valid emoji, 38/40 distinct | **PASS** |
| V-3 ASR on the learner's voice | deferred by design — **runs live at first Dojo use** | runtime gate |

V-5's only flagged "errors" were particle-reading conventions (は→わ) — convention, not
correctness, confirmed again. The fix was a new numbered rulebook rule, not a model change.

## Later measurements

- **Local-first annotation hit rate: ~84%** of tokens already in the database on a real day-one
  DB — that fraction of annotation costs zero LLM calls.
- **Gap-call output: ~90 tokens per group**, not the ~40 first estimated. DeepSeek spells out every
  JSON field. This is why `annotate.GAP_CHUNK` is 32.
- **SudachiPy Mode C: ~28 ms per story** for full offline tokenization.
- **Chat cost: ~$0.001–0.002 per turn** measured end to end.
- **Pimsleur episode:** a 202-segment episode stitches to a 10.0-minute WAV, 53% speech / 47%
  scripted pause, verified by RMS analysis rather than a download check.

## Unmeasured, and known to be

Generic-rulebook annotation quality for ko/de/es has never had a V-5-style audit. Placement
dialogues for non-Japanese languages are unreviewed. Both are honest gaps, not oversights.
