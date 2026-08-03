"""Onboarding — keys explained & tested, native/target pick, the announced
test. Keys land in the repo-local .env, sent only to their provider, never
logged."""
from __future__ import annotations


from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core import config
from app.core.db import session_scope

from app.platform import language_modules
from app.services import localization, profiles
from app.web import render

router = APIRouter()

MANIFEST = {
    "id": "onboarding",
    "title": "Onboarding",
    "emoji": "🚪",
    "href": "/onboarding",
    "kind": "core",
    "wing": "both",
    "unlock": {},
    "home": False,
}


ENV_PATH = config.REPO_ROOT / ".env"
KEY_VARS = {"deepseek": "DEEPSEEK_API_KEY", "elevenlabs": "ELEVENLABS_API_KEY",
            "gemini": "GEMINI_API_KEY"}


def _write_env_key(var: str, value: str):
    """Upsert one key into wordhord/.env. Never logged, never echoed."""
    config.write_env_key(var, value)
    setattr(config, var, value)


@router.get("/onboarding", response_class=HTMLResponse)
def onboarding_page(request: Request):
    with session_scope() as s:
        langs = profiles.language_rows(s)
        have = {p: bool(getattr(config, v)) for p, v in KEY_VARS.items()}
        return render.templates.TemplateResponse(request, "onboarding.html", {
            # `curated` is what "fully supported" actually means: the
            # language has hand-tuned prompts of its own, or a module that
            # teaches core how to handle it. The screen used to say
            # `code == 'ja'`, which would have gone on lying the day a
            # second language earned it.
            "languages": [{"code": l.code, "name": l.name,
                           "curated": _curated(l.code)} for l in langs],
            "have_keys": have,
        })


def _curated(code: str) -> bool:
    from app.engine import prompts
    return prompts.language_pack(code) is not None or \
        language_modules.for_language(code) is not None


@router.post("/api/onboarding/key")
async def set_key(req: Request):
    """Store + live-test one provider key. Response copy is human."""
    b = await req.json()
    provider = b.get("provider")
    key = (b.get("key") or "").strip()
    if provider not in KEY_VARS:
        return {"ok": False, "message": "unknown provider"}
    if key:
        _write_env_key(KEY_VARS[provider], key)
    from app.platform import providers
    try:
        if provider == "deepseek":
            providers.deepseek_chat([{"role": "user",
                                      "content": "Say こんにちは and nothing else."}],
                                    max_tokens=12, timeout=25)
        elif provider == "gemini":
            providers.gemini_generate("Reply with the single word OK.", timeout=25)
        else:
            providers.elevenlabs_voices()
        return {"ok": True, "message": localization.t(None, "onb.key_test_pass")}
    except providers.ProviderError as e:
        if e.status in (401, 403):
            return {"ok": False, "message": localization.t(None, "onb.key_test_fail")}
        return {"ok": False, "message": localization.t(
            None, "onb.key_test_network", provider=provider)}
    except Exception:
        return {"ok": False, "message": localization.t(
            None, "onb.key_test_network", provider=provider)}


@router.post("/api/onboarding/complete")
async def complete(req: Request):
    """Native + target picked, keys tested → profile; placement is next."""
    b = await req.json()
    native, target = b.get("native", "en"), (b.get("target") or "").strip()
    if not target:
        # the whole screen exists to ask this — defaulting it to "ja" made
        # a dropped field silently enrol the learner in Japanese
        return {"ok": False, "error": "no target language picked"}
    name = (b.get("name") or "").strip()[:80]
    with session_scope() as s:
        u = profiles.user(s, 1)
        u.native_language = native
        if name:
            u.name = name
        prof = render.get_profile(s, 1, target)             or profiles.create(s, 1, target)
        prof.onboarded = True
        from app.services import languages as lang_svc
        lang_svc.set_active(s, 1, target)
    if native != "en":
        try:
            with session_scope() as s:
                localization.translate_table(s, native)
        except Exception:
            pass  # EN fallback always works; translation retries next open
    return {"ok": True, "next": "/placement"}
