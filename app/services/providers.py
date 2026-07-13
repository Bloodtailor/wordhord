"""Provider adapters: DeepSeek (text + JSON + SSE stream), Gemini (referee +
vision), ElevenLabs (TTS). Keys from .env only; never logged. Every call
reports usage to the spend meter. Per-language model_overrides supported.
"""
from __future__ import annotations

import json
from typing import Iterator

import httpx

from app.core import config
from app.services import spend


class ProviderError(Exception):
    def __init__(self, provider: str, message: str, status: int | None = None):
        self.provider, self.status = provider, status
        super().__init__(message)


class SpendHalted(Exception):
    pass


def _model_for(capability: str, lang_settings: dict | None) -> str:
    """capability: converse|annotate|verify|generate — languages have quirks."""
    overrides = (lang_settings or {}).get("model_overrides", {})
    return overrides.get(capability, config.DEEPSEEK_MODEL)


# ------------------------------------------------------------------ DeepSeek

def deepseek_chat(messages: list[dict], *, json_mode: bool = False,
                  temperature: float = 1.0, max_tokens: int = 4096,
                  model: str | None = None, timeout: float = 120.0) -> dict:
    """Returns {text, tokens_in, tokens_out, cost_usd}."""
    if not config.DEEPSEEK_API_KEY:
        raise ProviderError("deepseek", "no API key configured")
    if spend.guard(0.002) == spend.HALTED:
        raise SpendHalted("hard cap reached")
    model = model or config.DEEPSEEK_MODEL
    body = {"model": model, "messages": messages, "temperature": temperature,
            "max_tokens": max_tokens}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = httpx.post(f"{config.DEEPSEEK_BASE}/chat/completions",
                   headers={"Authorization": f"Bearer {config.DEEPSEEK_API_KEY}"},
                   json=body, timeout=timeout)
    if r.status_code != 200:
        raise ProviderError("deepseek", f"HTTP {r.status_code}: {r.text[:200]}",
                            r.status_code)
    data = r.json()
    usage = data.get("usage", {})
    cost = spend.llm_cost(model, usage.get("prompt_tokens", 0),
                          usage.get("completion_tokens", 0))
    spend.record("deepseek", cost)
    return {"text": data["choices"][0]["message"]["content"],
            "tokens_in": usage.get("prompt_tokens", 0),
            "tokens_out": usage.get("completion_tokens", 0),
            "cost_usd": cost}


def deepseek_stream(messages: list[dict], *, temperature: float = 1.0,
                    max_tokens: int = 2048, model: str | None = None,
                    timeout: float = 120.0) -> Iterator[dict]:
    """Yields {"delta": str} chunks, then a final {"done": True, usage...}."""
    if not config.DEEPSEEK_API_KEY:
        raise ProviderError("deepseek", "no API key configured")
    if spend.guard(0.002) == spend.HALTED:
        raise SpendHalted("hard cap reached")
    model = model or config.DEEPSEEK_MODEL
    body = {"model": model, "messages": messages, "temperature": temperature,
            "max_tokens": max_tokens, "stream": True,
            "stream_options": {"include_usage": True}}
    tokens_in = tokens_out = 0
    with httpx.stream(
            "POST", f"{config.DEEPSEEK_BASE}/chat/completions",
            headers={"Authorization": f"Bearer {config.DEEPSEEK_API_KEY}"},
            json=body, timeout=timeout) as r:
        if r.status_code != 200:
            r.read()
            raise ProviderError("deepseek", f"HTTP {r.status_code}", r.status_code)
        for line in r.iter_lines():
            if not line or not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            chunk = json.loads(payload)
            if chunk.get("usage"):
                tokens_in = chunk["usage"].get("prompt_tokens", 0)
                tokens_out = chunk["usage"].get("completion_tokens", 0)
            for choice in chunk.get("choices", []):
                delta = choice.get("delta", {}).get("content")
                if delta:
                    yield {"delta": delta}
    cost = spend.llm_cost(model, tokens_in, tokens_out)
    spend.record("deepseek", cost)
    yield {"done": True, "tokens_in": tokens_in, "tokens_out": tokens_out,
           "cost_usd": cost}


# -------------------------------------------------------------------- Gemini

def gemini_generate(prompt: str, *, json_mode: bool = False,
                    image_b64: str | None = None, image_mime: str = "image/png",
                    model: str | None = None, timeout: float = 60.0,
                    retries: int = 2) -> dict:
    """Cross-model referee + vision. Retry+fallback per the 07-09 spike note."""
    if not config.GEMINI_API_KEY:
        raise ProviderError("gemini", "no API key configured")
    if spend.guard(0.001) == spend.HALTED:
        raise SpendHalted("hard cap reached")
    model = model or config.GEMINI_MODEL
    parts: list[dict] = [{"text": prompt}]
    if image_b64:
        parts.append({"inline_data": {"mime_type": image_mime, "data": image_b64}})
    body: dict = {"contents": [{"parts": parts}]}
    if json_mode:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    last_err = None
    for _ in range(retries + 1):
        r = httpx.post(
            f"{config.GEMINI_BASE}/models/{model}:generateContent",
            params={"key": config.GEMINI_API_KEY}, json=body, timeout=timeout)
        if r.status_code == 200:
            data = r.json()
            usage = data.get("usageMetadata", {})
            cost = spend.llm_cost(model, usage.get("promptTokenCount", 0),
                                  usage.get("candidatesTokenCount", 0))
            spend.record("gemini", cost)
            try:
                text = data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError):
                raise ProviderError("gemini", "empty candidate")
            return {"text": text, "cost_usd": cost}
        last_err = ProviderError("gemini", f"HTTP {r.status_code}: {r.text[:200]}",
                                 r.status_code)
        if r.status_code not in (429, 500, 503):
            break
    raise last_err


def gemini_image(prompt: str, *, model: str | None = None,
                 timeout: float = 90.0, retries: int = 1) -> bytes:
    """Image generation (game illustrations). Returns PNG bytes."""
    if not config.GEMINI_API_KEY:
        raise ProviderError("gemini", "no API key configured")
    if spend.guard(config.PRICES["gemini_image_per_image"]) != spend.ALLOWED:
        raise SpendHalted("image generation paused by spend cap")
    import base64
    model = model or config.GEMINI_IMAGE_MODEL
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]}}
    last_err: Exception = ProviderError("gemini", "no attempt")
    for _ in range(retries + 1):
        r = httpx.post(
            f"{config.GEMINI_BASE}/models/{model}:generateContent",
            params={"key": config.GEMINI_API_KEY}, json=body, timeout=timeout)
        if r.status_code == 200:
            data = r.json()
            for part in (data.get("candidates") or [{}])[0] \
                    .get("content", {}).get("parts", []):
                blob = part.get("inlineData") or part.get("inline_data")
                if blob and blob.get("data"):
                    spend.record("gemini",
                                 config.PRICES["gemini_image_per_image"])
                    return base64.b64decode(blob["data"])
            last_err = ProviderError("gemini", "no image in response")
        else:
            last_err = ProviderError(
                "gemini", f"HTTP {r.status_code}: {r.text[:200]}", r.status_code)
            if r.status_code not in (429, 500, 503):
                break
    raise last_err


# ---------------------------------------------------------------- ElevenLabs

def elevenlabs_tts(text: str, voice_id: str, *, model: str | None = None,
                   language_code: str | None = None,
                   output_format: str | None = None,
                   timeout: float = 60.0) -> bytes:
    """language_code FORCES the output language (turbo/flash v2.5) — without
    it the model guesses per clip and reads kanji as Mandarin on short text.
    output_format (e.g. "pcm_24000") switches the response from mp3 to raw
    PCM — used for episode stitching, where concatenating mp3 frames needs
    ffmpeg but concatenating raw samples doesn't."""
    if not config.ELEVENLABS_API_KEY:
        raise ProviderError("elevenlabs", "no API key configured")
    state = spend.guard(spend.tts_cost(len(text)), kind="audio")
    if state in (spend.HALTED, spend.DEGRADED):
        raise SpendHalted("audio degraded: cache-only")
    body = {"text": text, "model_id": model or config.ELEVENLABS_MODEL}
    if language_code:
        body["language_code"] = language_code
    url = f"{config.ELEVENLABS_BASE}/text-to-speech/{voice_id}"
    if output_format:
        url += f"?output_format={output_format}"
    r = httpx.post(url, headers={"xi-api-key": config.ELEVENLABS_API_KEY},
                   json=body, timeout=timeout)
    if r.status_code == 400 and language_code and "language" in r.text.lower():
        body.pop("language_code")  # model without enforcement: retry plain
        r = httpx.post(url, headers={"xi-api-key": config.ELEVENLABS_API_KEY},
                       json=body, timeout=timeout)
    if r.status_code != 200:
        raise ProviderError("elevenlabs", f"HTTP {r.status_code}: {r.text[:200]}",
                            r.status_code)
    spend.record("elevenlabs", spend.tts_cost(len(text)))
    return r.content


def elevenlabs_tts_timestamps(text: str, voice_id: str, *,
                              model: str | None = None,
                              language_code: str | None = None,
                              timeout: float = 120.0) -> dict:
    """TTS with character-level alignment (karaoke word-sync). Returns
    {audio_b64, chars, starts, ends} or raises."""
    if not config.ELEVENLABS_API_KEY:
        raise ProviderError("elevenlabs", "no API key configured")
    state = spend.guard(spend.tts_cost(len(text)), kind="audio")
    if state in (spend.HALTED, spend.DEGRADED):
        raise SpendHalted("audio degraded: cache-only")
    body = {"text": text, "model_id": model or config.ELEVENLABS_MODEL}
    if language_code:
        body["language_code"] = language_code
    r = httpx.post(
        f"{config.ELEVENLABS_BASE}/text-to-speech/{voice_id}/with-timestamps",
        headers={"xi-api-key": config.ELEVENLABS_API_KEY},
        json=body, timeout=timeout)
    if r.status_code != 200:
        raise ProviderError("elevenlabs", f"HTTP {r.status_code}: {r.text[:200]}",
                            r.status_code)
    spend.record("elevenlabs", spend.tts_cost(len(text)))
    data = r.json()
    align = data.get("alignment") or {}
    return {"audio_b64": data.get("audio_base64", ""),
            "chars": align.get("characters", []),
            "starts": align.get("character_start_times_seconds", []),
            "ends": align.get("character_end_times_seconds", [])}


def elevenlabs_voices() -> list[dict]:
    if not config.ELEVENLABS_API_KEY:
        raise ProviderError("elevenlabs", "no API key configured")
    r = httpx.get(f"{config.ELEVENLABS_BASE}/voices",
                  headers={"xi-api-key": config.ELEVENLABS_API_KEY}, timeout=30)
    if r.status_code != 200:
        raise ProviderError("elevenlabs", f"HTTP {r.status_code}", r.status_code)
    return [{"voice_id": v["voice_id"], "name": v["name"],
             "labels": v.get("labels", {}),
             "verified_languages": [vl.get("language")
                                    for vl in v.get("verified_languages", [])
                                    if isinstance(vl, dict)]}
            for v in r.json().get("voices", [])]


def elevenlabs_shared_voices(language: str, page_size: int = 12) -> list[dict]:
    """Voice Library search filtered to native speakers of `language`
    (the V-7 rule: no EN voice ever speaks the target language)."""
    if not config.ELEVENLABS_API_KEY:
        raise ProviderError("elevenlabs", "no API key configured")
    r = httpx.get(f"{config.ELEVENLABS_BASE}/shared-voices",
                  headers={"xi-api-key": config.ELEVENLABS_API_KEY},
                  params={"language": language, "page_size": page_size,
                          "sort": "cloned_by_count"},
                  timeout=30)
    if r.status_code != 200:
        raise ProviderError("elevenlabs", f"HTTP {r.status_code}: {r.text[:200]}",
                            r.status_code)
    return r.json().get("voices", [])


def elevenlabs_add_shared_voice(public_owner_id: str, voice_id: str,
                                new_name: str) -> str:
    """Pull a library voice into the account; returns the new voice_id."""
    if not config.ELEVENLABS_API_KEY:
        raise ProviderError("elevenlabs", "no API key configured")
    r = httpx.post(
        f"{config.ELEVENLABS_BASE}/voices/add/{public_owner_id}/{voice_id}",
        headers={"xi-api-key": config.ELEVENLABS_API_KEY},
        json={"new_name": new_name}, timeout=30)
    if r.status_code != 200:
        raise ProviderError("elevenlabs", f"HTTP {r.status_code}: {r.text[:200]}",
                            r.status_code)
    return r.json().get("voice_id", voice_id)


def elevenlabs_sfx(prompt: str, *, duration_seconds: float | None = None,
                   looping: bool = False, timeout: float = 120.0) -> bytes:
    """Sound-effect generation (game feedback chimes, ambience). MP3 bytes."""
    if not config.ELEVENLABS_API_KEY:
        raise ProviderError("elevenlabs", "no API key configured")
    if spend.guard(config.PRICES["elevenlabs_per_sfx"],
                   kind="audio") != spend.ALLOWED:
        raise SpendHalted("sfx generation paused by spend cap")
    body: dict = {"text": prompt}
    if duration_seconds:
        body["duration_seconds"] = duration_seconds
    if looping:
        body["loop"] = True
    r = httpx.post(f"{config.ELEVENLABS_BASE}/sound-generation",
                   headers={"xi-api-key": config.ELEVENLABS_API_KEY},
                   json=body, timeout=timeout)
    if r.status_code != 200:
        raise ProviderError("elevenlabs", f"HTTP {r.status_code}: {r.text[:200]}",
                            r.status_code)
    spend.record("elevenlabs", config.PRICES["elevenlabs_per_sfx"])
    return r.content


def elevenlabs_stt(audio: bytes, mime: str = "audio/webm",
                   timeout: float = 120.0) -> dict:
    """Scribe ASR — the Dojo's V-3 instrument."""
    if not config.ELEVENLABS_API_KEY:
        raise ProviderError("elevenlabs", "no API key configured")
    r = httpx.post(
        f"{config.ELEVENLABS_BASE}/speech-to-text",
        headers={"xi-api-key": config.ELEVENLABS_API_KEY},
        data={"model_id": "scribe_v1"},
        files={"file": ("audio.webm", audio, mime)}, timeout=timeout)
    if r.status_code != 200:
        raise ProviderError("elevenlabs", f"HTTP {r.status_code}: {r.text[:200]}",
                            r.status_code)
    return r.json()


# --------------------------------------------------------------- key testing

def test_keys() -> dict:
    """Live capability matrix for onboarding. Never logs key values."""
    out = {}
    try:
        deepseek_chat([{"role": "user", "content": "Say こんにちは and nothing else."}],
                      max_tokens=10, timeout=20)
        out["deepseek"] = {"ok": True}
    except Exception as e:
        out["deepseek"] = {"ok": False, "error": str(e)[:120]}
    try:
        gemini_generate("Reply with the single word OK.", timeout=20)
        out["gemini"] = {"ok": True}
    except Exception as e:
        out["gemini"] = {"ok": False, "error": str(e)[:120]}
    try:
        elevenlabs_voices()
        out["elevenlabs"] = {"ok": True}
    except Exception as e:
        out["elevenlabs"] = {"ok": False, "error": str(e)[:120]}
    return out
