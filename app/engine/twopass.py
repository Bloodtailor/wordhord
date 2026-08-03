"""The two-pass conversation machinery (doc 03 v0.3).

Pass 1 converses (streamed, persona context); pass 2 annotates the turn
into an envelope with 💡 chips, and the ✎ rewrite rides the student-reply
pass. Also here: the register-ladder arithmetic, because climbing slowly
and descending immediately is a pedagogy rule, not a storage rule.

**Generation only.** This file speaks; it does not read the transcript,
post evidence, or decide anything is unlocked. It takes a `TurnContext`
and hands back a draft. `services/conversation.py` gathers the context and
writes down what happened — the sun of the app used to sit on the wrong
side of the layer line, reaching up out of the engine into the services to
run its own turn.
"""
from __future__ import annotations

import re
from typing import Iterator

from app.core import config
from app.engine import annotate as eng_annotate
from app.engine import envelope as eng_envelope
from app.engine import prompts
from app.engine.context import TurnContext
from app.platform import providers


# ------------------------------------------------------------ register ladder

def register_step(register: int, good_turns: int, *,
                  reveal_rate: float | None, coherent: bool | None,
                  said_confused: bool) -> tuple[int, int]:
    """The ladder, as arithmetic: descend immediately, climb after N
    consecutive good turns. Returns the new (register, good_turns).

    Pure on purpose — the rule is testable without a database, and the
    service that owns the profile row applies the answer.
    """
    if said_confused or (coherent is False) or \
            (reveal_rate is not None and reveal_rate > config.REVEAL_RATE_CONFUSED):
        return max(0, register - 1), 0
    ok = (coherent is True) and \
         (reveal_rate is None or reveal_rate < config.REVEAL_RATE_CLIMB)
    good_turns = good_turns + 1 if ok else 0
    if good_turns >= config.REGISTER_CLIMB_TURNS and register < 4:
        return register + 1, 0
    return register, good_turns


# ------------------------------------------------------------------ pass 1

def build_converse_messages(language: str, ctx: TurnContext) -> list[dict]:
    """The full pass-1 message list. Pure — every input is in `ctx`."""
    bridge_exc = bridge_note = formality = ""
    if ctx.register == 0:
        bridge_exc = (" — with ONE narrow exception at R0: if the student has "
                      "failed to understand the SAME point after two rephrases, "
                      "you may include a single English word inside an "
                      "otherwise-Japanese sentence; never more")
        bridge_note = ("If two rephrases of the same point have failed, one "
                       "English word may be sandwiched in. Otherwise never.")
    if ctx.register >= 3:
        formality = ("; you may drift casual ONLY if the student has already "
                     "written to you casually")
    dossier_block = ctx.dossier
    if ctx.profile_text:
        dossier_block += ("\n\nLEARNING PROFILE (calibrate difficulty, "
                          "targets, and corrections to this):\n"
                          + ctx.profile_text[:1500])
    system = prompts.load(language, "converse",
                          TEACHER_NAME=ctx.teacher_name,
                          REGISTER=ctx.register,
                          BRIDGE_EXCEPTION=bridge_exc, BRIDGE_NOTE=bridge_note,
                          FORMALITY_NOTE=formality,
                          DIRECTOR=ctx.director_line(),
                          DOSSIER=dossier_block,
                          SESSION_SUMMARY=(f"LAST SESSION: {ctx.last_summary}"
                                           if ctx.last_summary else ""))
    msgs = [{"role": "system", "content": system}]
    for role, text in ctx.history:
        msgs.append({"role": "assistant" if role == "teacher" else "user",
                     "content": text})
    if not ctx.history:
        msgs.append({"role": "user", "content":
                     "(the student just opened the app — greet them and start)"})
    return msgs


def stream_turn(language: str, ctx: TurnContext,
                model: str | None = None) -> Iterator[dict]:
    """Yields deltas from pass 1. The caller persists the final text."""
    return providers.deepseek_stream(
        build_converse_messages(language, ctx), temperature=1.1,
        max_tokens=1000, model=model or ctx.model or None)


# ------------------------------------------------------------------ pass 2

_QUESTION_RE = re.compile(r"[?？]|(?:か|かな|でしょう)[。｡]?\s*$")


def _suggest_chips(text: str, language: str, register: int, known: str) -> list:
    """Chips micro-call beside the local fast path (annotate_bundle carried
    chips when the LLM did full annotation). Skipped for non-questions;
    chip failures never block the annotation itself."""
    if not _QUESTION_RE.search(text.strip()):
        return []
    prompt = prompts.load(language, "chips_only", TEXT=text,
                          REGISTER=register, KNOWN_SAMPLE=known)
    try:
        raw = providers.deepseek_chat([{"role": "user", "content": prompt}],
                                      json_mode=True, temperature=0.5,
                                      max_tokens=600)["text"]
        chips = eng_envelope.parse_llm_json(raw).get("chips", [])
        return [c for c in chips if isinstance(c, dict) and c.get("text")]
    except Exception:
        return []


def draft_teacher_turn(language: str, text: str,
                       ctx: TurnContext) -> tuple[dict, list]:
    """Pass 2 on a teacher turn: the envelope plus its 💡 chips.

    Local-first — tokenize offline, match the database, one small LLM call
    for the strangers. The full `annotate_bundle` prompt is the fallback
    for languages with no local tokenizer (or a failed gap call). Raises
    `EnvelopeError` if even that cannot produce a valid envelope.
    """
    fast = eng_annotate.annotate_texts([text], language)
    if fast and fast[0] is not None:
        return fast[0], _suggest_chips(text, language, ctx.register,
                                       ctx.known_sample)
    prompt = prompts.load(language, "annotate_bundle", TEXT=text,
                          REGISTER=ctx.register, KNOWN_SAMPLE=ctx.known_sample,
                          CHIP_EXTRA="")

    def call(feedback):
        m = [{"role": "user", "content": prompt}]
        if feedback:
            m.append({"role": "user", "content": feedback})
        return providers.deepseek_chat(m, json_mode=True, temperature=0.3,
                                       max_tokens=4000)["text"]

    env, _ = eng_envelope.generate_validated(call, language=language)
    return env, env.pop("chips", [])


def draft_student_reply(language: str, text: str, *, recent_turns: str,
                        prev_teacher: str) -> tuple[dict, bool | None, dict | None] | None:
    """The retro pass over what the student wrote: an envelope, whether the
    reply was coherent, and the ✎ rewrite if one is warranted.

    Returns None when the envelope could not be validated — an
    underdetermined fragment is flagged, never guessed.
    """
    prompt = prompts.load(language, "retro_annotate", TEXT=text,
                          RECENT_TURNS=recent_turns,
                          PREV_TEACHER=prev_teacher[:500])

    def call(feedback):
        m = [{"role": "user", "content": prompt}]
        if feedback:
            m.append({"role": "user", "content": feedback})
        return providers.deepseek_chat(m, json_mode=True, temperature=0.3,
                                       max_tokens=4000)["text"]

    try:
        env, _ = eng_envelope.generate_validated(call, language=language)
    except eng_envelope.EnvelopeError:
        return None
    return env, env.pop("coherent", None), env.pop("pencil", None)


# --------------------------------------------------------- batch annotation

def annotate_batch(texts: list[str], language: str) -> list[dict | None]:
    """No-raw-text law for generated batches (game rounds, placement items):
    one LLM call annotates several short texts; each envelope validates
    independently; failures return None (flagged, not guessed).

    Shelving is the caller's business — `authoring.annotate_and_store` is
    the one that wants it.
    """
    if not texts:
        return []
    # Local-first: one small gap call across ALL texts instead of a full
    # LLM annotation of everything (None = no local tokenizer, fall through).
    fast = eng_annotate.annotate_texts(texts, language)
    if fast is not None:
        return fast
    numbered = "\n".join(f"{i}: {t}" for i, t in enumerate(texts))
    prompt = (prompts.load(language, "retro_annotate", TEXT="(see numbered list)",
                           PREV_TEACHER="")
              .replace("STUDENT'S MESSAGE: (see numbered list)",
                       "TEXTS (annotate EACH as its own envelope):\n" + numbered)
              + '\nReply JSON: {"envelopes": [<one envelope per text, in order>]}'
              + " — omit coherent/pencil fields.")
    try:
        raw = providers.deepseek_chat([{"role": "user", "content": prompt}],
                                      json_mode=True, temperature=0.2,
                                      max_tokens=8000)["text"]
        envs = eng_envelope.parse_llm_json(raw).get("envelopes", [])
    except Exception:
        envs = []
    out: list[dict | None] = []
    for i, text in enumerate(texts):
        env = envs[i] if i < len(envs) else None
        if isinstance(env, dict):
            env.setdefault("text", text)
            if not eng_envelope.validate(env, language):
                out.append(eng_envelope.canonicalize(env, language))
                continue
        out.append(None)
    return out
