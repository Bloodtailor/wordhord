# Personas & Golden-Path Narratives

*Five representative users walked through their first week, written as stories where every sentence
is implementable. These double as acceptance tests: if a sentence below can't be built, a spec has a
hole. The user-type summaries live in [`project-overview.md`](project-overview.md).*

---

## P1 — Aaron: the false intermediate (Japanese, native English)

**Who:** the primary learner and designer. Genki/Nakama coursework years ago; strong reading
intuition, weak native-speed listening; hates flashcard grind; loves being known.

**Day 1.** Launches; English UI; keys already in `.env` (onboarding detects and pre-fills them,
tests still run). Placement: P1 aced in seconds, early exits fire, P5 pragmatic pass — a few minutes
total. Results: "conversation-ready." Lands on the Hoard home — empty hoard, "calibrating…" badges,
the primary button. First chat: the teacher opens by asking about him; within a few turns they're on
chess; a probe word (序盤) gets woven in naturally; he clicks a few words, queues some. The ✎ on his
own bubble surprises him — 美味しいでした→美味しかったです in one line. He checks the spend meter: pennies.

**Day 3.** Queued words have become cards; he reviews them in two minutes from the Hoard home. The
Black Book gets its first suggestion (a word that slipped three times) — he accepts it. Chat re-opens
with the teacher referencing a tangent from day 1 (the facts document working).

**Day 5.** A drill unlocks; a celebration explains it in one screen; he plays a round; two words
cross the mastery gate; furigana drops off 犬 mid-conversation, and the first-tap-shows-furigana
behavior gets its first real use.

**Day 7.** "Review my level" returns per-skill CEFR with quotes from his own messages. The
calibration chart shows predicted ≈ observed. He shares his Hoard card.

**Proves:** placement early-exit, the full word lifecycle, the dossier, ✎/💡, unlock ceremony, spend
meter, calibration.

## P2 — the German friend (German, native Japanese)

**Who:** comfortable with tech, not a developer; zero German coursework; Japanese native.

**Day 1.** Clones the repo, runs `run.bat`, the window opens. Picks 日本語 — a brief "準備中…" while the
string table translates, then **the entire walkthrough is in Japanese**. Pastes keys; the test passes
with a Japanese confirmation. Picks Deutsch. Placement: P1 (Latin letters × sounds) passes; P2
word×picture fails fast. Results, in Japanese: starting in the Basics.

**Day 2–4.** Wing dashboard. Script Garden for German letter-sounds (audio-only — no katakana
transliteration of German, ever); games daily; Basics Chat writes **Japanese sentences carrying
sandwiched German words** — 「今朝、**Frühstück** を食べましたか？🍞」 — with chips Ja · Nein · まだ. He taps ？
once and gets a two-line Japanese answer.

**Day 7.** Dozens of German words in the compendium; teacher turns are half German now.

**Proves:** the full localization path, the non-English-native experience, German on core-only (no
modules), Basics Chat with roles swapped, the wing as a complete beginner's home.

## P3 — the Korean zero (Korean, native English)

**Who:** Aaron again, months later, adding Korean: cannot read hangul at all.

**Day 1.** Settings → add language → 한국어. Placement P1 (hangul×sound) fails immediately and
gracefully — a few misses, no grind, exits early *downward*. Results: "starting from the very
beginning — sounds and symbols first." Wing dashboard suggests the Script Garden.

**Week 1.** Garden: jamo in small groups, audio-only, syllable-block assembly emerging by day 3
(ㄱ+ㅏ=가). The games and garden run with Korean audio (the per-language native-voice requirement).
Basics Chat waits until ~15 spoken words exist, then opens at S0. **The Japanese profile is untouched
throughout** — strict separation; the sidebar shows both languages; one click away.

**Proves:** multi-language coexistence, the Garden from absolute zero, per-language voices, placement
failing downward gracefully, and the archive/restore isolation that lets him flip between runs.

## P4 — the returner (Japanese, native English)

**Who:** any user, three weeks absent.

**The open.** No streak broken because none exist. Home says one warm line — "Welcome back — your
hoard kept every word." The Black Book peeks. The teacher's greeting references the last conversation
and opens one register *lower*, climbing back within a session as signals return.

**The rest.** Some due cards — she does a few; the session still "counts" (nothing counts or doesn't;
the concept doesn't exist). One short chat. She leaves having been welcomed, not audited.

**Proves:** warm re-entry, no-guilt mechanics end-to-end, register re-descent, due-work as suggestion
not gate.

## P5 — the 15-minute stranger (any language, technical)

**Who:** a stranger from a GitHub link. Skeptical, technical, times things.

**Minute 0–3:** clone, `run.bat` — venv auto-creates, window opens. **3–8:** onboarding; already has
a DeepSeek key; skips the other two, sees the capability matrix say exactly what he loses. **8–13:**
placement. **13–15:** the first chat turn streams in. He greps the repo: no telemetry, keys only in
`.env`, MIT. Stars it.

**Proves:** the clone → studying ≤15 min success criterion, the DeepSeek-only minimum path, repo
hygiene, degradation honesty.

---

## Coverage check (honest gaps)

The pitch room (hidden, V-4 failed) and hard-cap crossing mid-session are exercised synthetically
rather than by a persona; the `e2e_synthetic.py` harness drives a beginner and an intermediate
end-to-end on a fresh DB.
