"""What the engine is allowed to know about the learner.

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

    #: The same due words by id, for crediting them afterwards — an episode
    #: records which words it was built from so finishing it can post
    #: evidence against exactly those.
    due_ids: tuple[int, ...] = ()

    #: What to call the learner's own language, in an English prompt.
    native_name: str = "English"

    #: The learner's own language code — the narrator of an audio lesson
    #: speaks it, which is the documented audio exception.
    native_language: str = "en"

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


@dataclass(frozen=True)
class DrillContext:
    """What the drill-set generators write against.

    Wider than `LearnerContext` because a drill has to stay *inside* what
    the student has met — the hoard block spells out every status band, so
    the model can reinforce without inventing. Same rule as the others:
    `services/authoring.py` fills it, the generator only reads it.
    """

    facts: str = "(unknown yet)"
    profile: str = "(unknown yet)"

    #: The words this set should be about, in priority order.
    target_words: tuple[str, ...] = ()

    #: A sample of what is known, for pitching difficulty.
    known_sample: str = "ごく基本的な単語のみ"

    #: The whole hoard by status plus the Black Book, pre-rendered — the
    #: model writes WITHIN this, and it is long enough that building it
    #: per-call is the expensive part of a drill set.
    hoard: str = ""

    #: What to call the student's own language in an English prompt.
    native_name: str = "English"

    def prompt_vars(self) -> dict:
        return {
            "FACTS": self.facts,
            "PROFILE": self.profile,
            "TARGET_WORDS": "・".join(self.target_words)
                            or "(no priorities yet — use ultra-common words)",
            "KNOWN_SAMPLE": self.known_sample,
            "HOARD": self.hoard,
            "NATIVE_NAME": self.native_name,
        }


@dataclass(frozen=True)
class TurnContext:
    """One conversation turn's worth of context, for the two-pass engine.

    Same contract as `LearnerContext` and the same reason: the chat engine
    used to read the transcript, the profile and the living documents
    itself, which put the sun of the app on the wrong side of the layer
    line. `services/conversation.py` gathers this, the engine speaks, the
    service writes down what happened.
    """

    #: How much target language the teacher may use (the register ladder).
    register: int = 0

    #: What the teacher is called in this language.
    teacher_name: str = "Teacher"

    #: The living documents, already rendered for a prompt.
    dossier: str = ""
    profile_text: str = ""

    #: A snapshot of the previous session, for continuity.
    last_summary: str = ""

    #: Words the director would like woven in — *subordinate to the
    #: conversation*, and skipped without a trace when they do not fit.
    director_words: tuple[str, ...] = ()

    #: Words known well enough to build a reply chip out of.
    known_sample: str = ""

    #: The conversation so far, oldest first, as (role, text) pairs.
    history: tuple[tuple[str, str], ...] = ()

    #: A per-language model override from the `Language` row, if any.
    model: str = ""

    def director_line(self) -> str:
        if not self.director_words:
            return ""
        return ("DIRECTOR (subordinate to the conversation — weave these "
                "words in ONLY where topically natural; if they don't fit, "
                "skip them without a trace): "
                + "・".join(self.director_words))
