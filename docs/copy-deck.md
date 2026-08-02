# Copy Deck — the app's voice

*The Hoard-love tone made concrete: the actual strings, and the rules behind them. English is the
source of truth (localization: EN static, every other native language LLM-translated once and
cached). Warmth is steady affection — a teacher, not a mascot — and no string ever implies the user
owes the app anything.*

## Voice principles

1. **The app loves the hoard, and says so plainly.** Celebration always; comparison, shame, and urgency never.
2. **No guilt vocabulary exists.** Banned words: *streak, missed, overdue, behind, don't forget, last chance*. Time away is never mentioned except warmly.
3. **Plain over clever.** Every screen passes the friend test: someone who knows nothing understands it in one read.
4. **Errors state facts + what still works.** No apologies, no "oops", no blame.
5. **Japanese text is always real Japanese.** No romaji anywhere, ever. UI chrome in the native language; target language appears only as learning content.
6. Buttons say what happens: *Test this key* → "Works!" — never "Submit" → "Success."

## Onboarding

- What-this-is (Screen 2): see spec-onboarding — canonical copy lives there.
- Key test pass: **"Works! The teacher said hello."** / fail: **"That key was rejected — check for missing characters. (DeepSeek keys start with `sk-`.)"** / network: **"Couldn't reach {provider} — check your internet and try again."**
- Capability summary: **"With these keys: conversation ✓ · voice ✓ · pictures — (emoji will stand in)."**
- Test announcement: **"Before we start: a short placement — about 5–8 minutes. You're being tested, and that's a good thing: it's how the app finds where to start you. You can't fail. It only decides where we begin."**

## Placement & results

- Rung framings: **"Next: sounds and symbols."** · **"Next: words you might know."** · **"Next: a tiny conversation."**
- Results, starting-in-basics: **"We're starting you in the Basics — short games, and a teacher who meets you in {native language} and walks you into {target language}."**
- Results, conversation-ready: **"You're ready for the heart of the app: real conversation. Everything else unlocks from there."**
- How-you-level-up: **"Every word you master joins your hoard. The hoard unlocks everything — new games, new tools, new depths. There's nothing to keep up with. It only ever grows."**

## The Beginner Wing

- Dashboard greeting: **"Welcome back. Your sounds are getting stronger."** (variant rotates on real progress facts, never on attendance)
- Graduation panel label: **"On the way to conversation"** (progress bars, no percentages shouted)
- ？-help button tooltip: **"Ask what this means — anytime."**
- **Graduation ceremony:** headline **"You did it — {teacher} is switching to {target language}."** body: **"From here on, it's real conversation. You can always come back to the Basics — they stay yours. Your {n} words are coming with you: say hello to your hoard."**

## The Hoard home

- Hoard card, main line: **"Your hoard: {n} words"** + one composition line: **"Rich in: food · games · folklore. Growing toward: work · travel."**
- Weekly line: **"{n} new words joined the hoard this week."** (absent weeks: line simply absent)
- Return after a gap: **"Welcome back — your hoard kept every word."**
- Milestones: **"Your 100th word: {word}. A hundred words is a real vocabulary — your hoard has weight now."** · 500th: **"Five hundred. Your hoard is a treasury."**
- Hoard CEFR: **"Your hoard reads at about {level}."** (+ "calibrating…" while early)
- Empty (day one): **"Your hoard starts here. Every word you meet in conversation can join it."**

## Unlocks (celebration template)

**"🎉 Unlocked: {feature}."** + exactly three lines: what it is ("Cloze: sentences from your own conversations, with one word missing"), how to use it ("A round takes about a minute — words you're learning appear when they're ready"), why it helps ("Filling the blank is what moves a word from *familiar* to *yours*"). Button: **"Try it now"** / **"Later"** (both equal weight — Later is not a failure path).

## The Black Book

- Suggestion: **"聞こえる has slipped past you three times. Add it to the Black Book?"** (Add / Not this one)
- Peek line: **"The Black Book holds {n} — ready when you are."**
- Graduation from it: **"聞こえる is conquered. It leaves the Black Book — struck through, kept forever."**

## Chat surfaces

- Annotating shimmer: **"…"** (nothing wordy; the shimmer is the message)
- ✎ card header: **"A more native way:"** + one-line why. Footer: **"Add this pattern to your queue?"**
- 💡 toggle: **"Suggestions: on"** / **"off"**
- CEFR review header: **"Where your {skill} stands"** — every claim with a quote: **"You produced 〜たら unprompted: '…'"** — one next step: **"Next: try answering in two sentences instead of one."**
- Recap header: **"This conversation, kept:"**

## Errors & degradation (facts + what still works)

- Provider down: **"The teacher can't reach {provider} right now. Reading and drills still work — your words are all here."**
- Cap reached (soft): **"You've hit your monthly target ({amount}). Audio switches to cached voices; everything else continues."**
- Cap reached (hard): **"You've reached your spending cap ({amount}). New conversations pause until next month or a new cap — everything already made stays open."**
- Key died: **"{Provider} rejected your key. It may have been rotated or run out of credit — fix it in Settings → Keys."**
- Offline: **"No internet. Offline drills and your reader are open; the teacher returns when you're back online."**

## Settings

- Restart from scratch, confirm: **"Start completely over? Your current profile — hoard, history, everything — will be archived first, not deleted. You can bring it back from Settings."** Buttons: **"Archive and restart"** / **"Keep going instead"**
- Keys page note: **"Keys live only on this machine, in your `.env` file. They're sent only to their own provider, and never logged."**

## Banned words

*streak · missed · overdue · behind · don't forget · last chance* — and anything else that turns
time away into a debt. Time away is mentioned only warmly, if at all.
