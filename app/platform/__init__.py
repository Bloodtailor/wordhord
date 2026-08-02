"""app/platform — what the app stands on.

The outside world (paid provider APIs, the money meter that guards them)
and the static facts about the languages we support. Nothing here knows
about a learner, a room, or the schema beyond `core/config`.

It sits BELOW the engine, which is why it exists: the engine's whole job is
producing content, so it must be able to call a model and ask what a
language is. Those calls were reaching *up* into `app/services/` — filed as
"capabilities the rooms reuse", which they never were.

Imports `app/core/` only. Ever.
"""
