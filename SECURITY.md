# Security

## The model

Wordhord is a single-user, local-first desktop app. There is no server, no
account, no telemetry, and nothing is shared between users because there
are no other users. Your data and your keys are files on your machine.

**Your keys.** You bring your own. They live in `.env` (gitignored, never
committed — `.env.example` is the template), are read at startup by
`app/core/config.py`, and are sent only to the provider they belong to:

| Key | Goes only to | Required |
|---|---|---|
| `DEEPSEEK_API_KEY` | `api.deepseek.com` | yes |
| `ELEVENLABS_API_KEY` | `api.elevenlabs.io` | no — adds voice |
| `GEMINI_API_KEY` | `generativelanguage.googleapis.com` | no — adds cross-checking, images |

Those three hosts are the only outbound destinations in the codebase, and
every call to them goes through the single door in
`app/platform/providers.py`. Keys are never logged. Settings can write a
key back to `.env`; nothing else persists one.

**Your data.** Everything is under `data/` — the SQLite database, cached
audio and images, archives, backups, recordings. It is gitignored, it is
portable, and deleting the folder deletes everything the app knows about
you. Nothing in it leaves your machine except the text you send to a
provider as part of generating your own study material.

**What your provider sees.** The same thing any LLM app's provider sees:
the prompts, which include your chat messages, the words in your hoard,
and the facts the app has remembered about you in order to teach you.
Read your provider's data-retention policy — that boundary is theirs, not
this app's.

**Spend.** Every paid call is metered (`app/platform/spend.py`) against
caps you set in Settings. The soft cap degrades audio to cache-only with a
visible banner; the hard cap pauses paid calls. This is a runaway-cost
guard, not a security boundary — your provider's own billing limits are
the real backstop, and you should set them.

## Reporting a vulnerability

Open an issue. If it's something that shouldn't be public — a key-leak
path, or anything that would let a malicious prompt or content pack reach
outside `data/` — use GitHub's **Report a vulnerability** button under the
Security tab instead, so it stays private until it's fixed.

Hobby-maintained, no SLA. There is no supported-version policy: the tip of
`master` is the only version.

## Scope

Realistic concerns for an app shaped like this, and where they stand:

- **Keys in `.env`.** Plain text on your disk, like every BYO-key tool.
  Anything that can read your home directory can read them. Rotate at the
  provider if you suspect exposure.
- **Model output rendered in the UI.** Generated content is validated
  through the annotation envelope before display, and templates escape by
  default. A rendering path that bypasses that is a real bug — report it.
- **Third-party content packs.** A drop-in module under `modules/` is
  Python that runs in-process with your keys. Only install one you have
  read. There is no sandbox, and this is by design.
