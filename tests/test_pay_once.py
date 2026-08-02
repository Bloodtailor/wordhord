"""Never pay twice for the same generation.

A double-click used to mean two identical provider calls and two charges.
The guard lives at the provider boundary — the one place every paid call
already crosses — so no room can forget it and no new room can reintroduce
the bug.

These tests never reach the network: they wrap the real decorator around
counting stand-ins, and assert the decorator itself is applied to every
paid entry point.
"""
from __future__ import annotations

import threading
import time

import pytest

from app.platform import providers


@pytest.fixture(autouse=True)
def clean_inflight():
    providers._inflight.clear()
    yield
    providers._inflight.clear()


def _concurrently(fn, n, *args, **kwargs):
    """Fire `fn` from n threads at once; return their results in order."""
    out: list = [None] * n
    ready = threading.Barrier(n)

    def call(i):
        ready.wait(5)
        try:
            out[i] = fn(*args, **kwargs)
        except Exception as e:      # recorded, asserted on by the caller
            out[i] = e

    threads = [threading.Thread(target=call, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    return out


# ------------------------------------------------------ the core promise

def test_concurrent_identical_calls_are_billed_once():
    charges, gate = [], threading.Event()

    @providers.pay_once
    def generate(prompt):
        charges.append(prompt)
        gate.wait(5)                 # hold the leader so the rest pile up
        return {"text": "an episode", "cost_usd": 0.0037}

    threading.Timer(0.3, gate.set).start()
    results = _concurrently(generate, 5, "make me an episode")

    assert len(charges) == 1, f"paid {len(charges)} times, not once"
    assert all(r == {"text": "an episode", "cost_usd": 0.0037} for r in results)


def test_every_caller_gets_its_own_copy():
    """A follower must not be handed the leader's dict to mutate."""
    gate = threading.Event()

    @providers.pay_once
    def slow():
        gate.wait(5)
        return {"tokens": ["a", "b"]}

    threading.Timer(0.3, gate.set).start()
    results = _concurrently(slow, 3)
    results[0]["tokens"].append("mutated")
    assert results[1]["tokens"] == ["a", "b"]
    assert results[2]["tokens"] == ["a", "b"]


def test_different_requests_still_each_run():
    """Deduplication must not swallow genuinely different work."""
    charges = []

    @providers.pay_once
    def generate(prompt):
        charges.append(prompt)
        return {"text": prompt}

    out = [generate("one"), generate("two"), generate("three")]
    assert sorted(charges) == ["one", "three", "two"]
    assert [o["text"] for o in out] == ["one", "two", "three"]


def test_back_to_back_duplicates_are_billed_once(monkeypatch):
    """THE case that actually bites. Most paid handlers are `async def`
    running a blocking provider call, so uvicorn serialises them: a second
    click isn't read off the socket until the first finishes, and the two
    calls never overlap. They land nose-to-tail instead."""
    charges = []

    @providers.pay_once
    def generate(prompt):
        charges.append(prompt)
        return {"text": "an explanation"}

    first = generate("why this particle?")
    second = generate("why this particle?")     # the queued double-click
    assert len(charges) == 1
    assert first == second


def test_asking_again_later_really_regenerates(monkeypatch):
    """Regenerating is a real feature — 'another episode', 'suggest more
    works', 'refresh the story'. The grace window must not become a cache."""
    monkeypatch.setattr(providers, "SETTLED_GRACE_S", 0.05)
    charges = []

    @providers.pay_once
    def generate(prompt):
        charges.append(prompt)
        return {"text": "fresh"}

    generate("again")
    time.sleep(0.1)
    generate("again")
    assert len(charges) == 2


def test_the_leaders_failure_reaches_its_followers():
    calls, gate = [], threading.Event()

    @providers.pay_once
    def generate(prompt):
        calls.append(prompt)
        gate.wait(5)
        raise providers.ProviderError("deepseek", "HTTP 500")

    threading.Timer(0.3, gate.set).start()
    results = _concurrently(generate, 4, "boom")
    assert len(calls) == 1
    assert all(isinstance(r, providers.ProviderError) for r in results)


def test_a_failed_call_does_not_wedge_its_fingerprint():
    charges = []

    @providers.pay_once
    def generate(prompt):
        charges.append(prompt)
        raise providers.ProviderError("deepseek", "HTTP 500")

    for _ in range(2):
        with pytest.raises(providers.ProviderError):
            generate("retry me")
    assert len(charges) == 2          # a retry after failure must work
    assert providers._inflight == {}


def test_bytes_arguments_are_hashed_not_repred():
    """Dojo audio arrives as megabytes; fingerprinting must stay cheap and
    must still tell two different recordings apart."""
    a = providers._fingerprint("stt", (b"\x00" * 4096,), {})
    b = providers._fingerprint("stt", (b"\x01" * 4096,), {})
    assert a != b
    assert a == providers._fingerprint("stt", (b"\x00" * 4096,), {})


# --------------------------------------------- nothing paid slips past it

PAID_CALLS = ["deepseek_chat", "gemini_generate", "gemini_image",
              "elevenlabs_tts", "elevenlabs_tts_timestamps",
              "elevenlabs_sfx", "elevenlabs_stt"]


def test_every_paid_provider_call_is_guarded():
    """The gate that keeps this fixed. A new paid call added without
    @pay_once is a new way to be charged twice."""
    unguarded = [name for name in PAID_CALLS
                 if not hasattr(getattr(providers, name), "__wrapped__")]
    assert not unguarded, \
        f"paid provider calls missing @pay_once: {unguarded}"


def test_the_paid_list_matches_what_the_module_charges_for():
    """If a provider function records spend, it belongs in PAID_CALLS."""
    import inspect
    charging = []
    for name, fn in vars(providers).items():
        if not callable(fn) or name.startswith("_"):
            continue
        target = getattr(fn, "__wrapped__", fn)
        if not inspect.isfunction(target) or target.__module__ != providers.__name__:
            continue
        try:
            src = inspect.getsource(target)
        except OSError:
            continue
        if "spend.record(" in src:
            charging.append(name)
    missed = sorted(set(charging) - set(PAID_CALLS) - {"deepseek_stream"})
    assert not missed, \
        f"these charge money but are not in PAID_CALLS: {missed}"
