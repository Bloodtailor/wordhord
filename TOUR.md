# TOUR.md — the sponsor's clickthrough checklist

Everything below ships **functional but plain** — taste deliberately not
invented tonight (per the ultracode contract). Ordered by what to look at
first. Check items off as you redline them.

## Look first (the spine working end-to-end)

- [ ] **run.bat cold start** — venv bootstraps, window opens on onboarding.
- [ ] **Chat** (`/chat`) — streaming, furigana, popover, 💡 chips, ✎ on your
      flawed sentences. This is the sun; judge the *register* hard.
- [ ] **Placement** — take it honestly once; check the early-exit pace and
      the results screen's plain words.
- [ ] **The shrine** (`/`) — hoard card, unlock tree, celebrations queue.
- [ ] **Reader → Canon Shelf** — commission 浦島太郎; ~1 min; read your
      version; drop-this-book button.

## Taste placeholders awaiting your eye (deliberately plain)

- [ ] **Garden visual metaphor** — currently plain tiles + plant emoji per
      status (soil→sprout→grown→flower is only hinted). Wants real growth art.
- [ ] **Ceremony drama levels** — graduation + unlocks are simple modal
      cards; copy is per the deck, visuals are minimal. You wanted "full
      visual ceremony, understated words" — the visual half is yours to spec.
- [ ] **Chorusing loop feel** — currently 5 shadow-takes in sequence; the
      loop-tightening rhythm needs your ear.
- [ ] **Word Rush game-feel** — monster speed curve + gap math are first
      guesses; prototype parity but untuned.
- [ ] **Share card** — the hoard card has no export-as-image yet (stub:
      screenshot works). Design wanted.
- [ ] **Voice picks** — the app now auto-pulls a NATIVE speaker per language
      from the ElevenLabs Voice Library (ja: Otani; Eavesdropper adds a
      second, Ishibashi). Override anytime in Settings. The Dojo uses the
      native stock voice as model — your clone flow (IVC) not wired yet.
- [ ] **Hoard composition line** ("rich in: food · games") — data exists via
      content topics but the line is not rendered yet; wants your call on
      how topics aggregate.

## Honest gaps & flagged items

- [ ] **Pitch room hides** — V-4 measured 60% two-model agreement (bar 95%).
      The room shows its honest banner. Re-run `python -m app.audits v4`
      any time; if models improve, it opens itself.
- [ ] **P5 placement dialogues** — generated + flagged for your review
      (ledger: shippable before review). See Settings → placement re-test.
- [ ] **Karaoke word-sync fitness** — measured per piece at prepare time;
      falls to sentence-level below 95% mapping. Check one piece.
- [ ] **Reader known-rate for young accounts** runs low (few `familiar+`
      words to build from) — improves as the hoard grows; flagged in meta.
- [ ] **Weekly recap / Monday card** — Atlas has the data; the small home
      card not yet rendered.
- [ ] **Dojo recordings** are kept in `data/recordings/` — deletable
      manually; a Settings delete button is owed.
- [ ] **Kanji stroke-order** — one text line (info-only per ledger), no
      animation.

## The knobs (all in `app/core/config.py`)

Unlock thresholds · graduation triggers · register climb/reveal rates ·
mastery gates (incl. D2 fast-track) · signal weights · leech rules ·
spend caps · garden lesson sizes. Every number the specs called [TARGET]
lives there, one file.
