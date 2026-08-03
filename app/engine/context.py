"""What a generator is allowed to know about the learner.

The engine's job is to produce a validated envelope. It is not the engine's
job to decide which words are due, what the learner is interested in, or
where the result gets shelved — those are the app's decisions, and they
were reaching *up* out of the engine into `app/services/` to make them.

So the shape is: **a service gathers, the engine generates, the service
stores.** This dataclass is the handover. It is frozen and it is plain
data — no session, no callbacks, nothing the engine could use to go
fetching more. If a generator needs something that isn't here, add a field
and fill it in `services/authoring.py`; do not reach for it from inside.

Every field has a default that produces sensible output, so a caller with
nothing to say (a test, a cold start) still gets a working generation.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class LearnerContext:
    """Gathered by `services/authoring.py`, consumed by the generators."""

    #: A sample of words the learner already knows, joined for a prompt.
    #: Generators use it to pitch difficulty, never as a word list to cover.
    known_sample: str = "ごく基本的な単語のみ"

    #: How wide the vocabulary is. The reader's planning step sizes a
    #: chapter from these, so they are counts rather than words.
    familiar_plus: int = 0
    mastered: int = 0

    #: The placement estimate, and the living learning-profile document.
    cefr_seed: str = "unassessed"
    profile_text: str = ""

    #: The student-facts document. Flavour for original stories; a
    #: retelling follows the work instead, so it is left empty there.
    facts_text: str = ""

    #: Words to build around: due for review, and a couple of easy ones so
    #: a drill set can calibrate honestly rather than only testing the edge.
    due_words: tuple[str, ...] = ()
    easy_words: tuple[str, ...] = ()

    #: What the learner is INTERESTED in — never facts about them. The
    #: strangers in an eavesdrop or a listening episode may borrow a topic
    #: and must never know anything personal.
    topics: tuple[str, ...] = ()

    #: Which lexemes count as known, for scoring the realized difficulty of
    #: what came back.
    known_ids: frozenset[int] = field(default_factory=frozenset)

    def topic_line(self, fallback: str = "everyday life, food, travel") -> str:
        """Topics as a prompt fragment. The fallback is English on purpose:
        the prompt around it is English, and a Japanese topic list was once
        being handed to every language."""
        return "、".join(self.topics) or fallback
