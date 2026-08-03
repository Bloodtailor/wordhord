"""Hygiene gates — the classes of defect that already bit us once stay dead.

1. pyflakes-clean: unused imports/variables never accumulate again.
2. The `parent.append(h(...)).style` JS pattern: Element.append() returns
   undefined, so this throws mid-render and silently kills everything after
   it — it broke NINE rooms at once (placement choices, kanji study, drills…)
   before the room-by-room sweep found it.
3. Hardcoded `"ja"` language defaults: 138 of them meant "Japanese unless
   the client happens to say otherwise", which is only true because the
   client always did. Pages that send no `lang` (/games, /daily-set, /dev)
   and the idle scheduler were serving Japanese to every learner.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_pyflakes_clean():
    out = subprocess.run(
        [sys.executable, "-m", "pyflakes", "app/", "tests/", "modules/",
         "conftest.py"],
        capture_output=True, text=True, cwd=REPO)
    assert out.stdout.strip() == "", "pyflakes findings:\n" + out.stdout


APPEND_CHAIN = re.compile(
    r"append\([^\n]*\)\s*\.\s*(style|classList|textContent|onclick|dataset)")


def test_no_append_chain_in_frontend():
    offenders = []
    for folder in ("app/web/static", "app/web/templates", "modules"):
        for p in (REPO / folder).rglob("*"):
            if p.suffix not in (".js", ".html"):
                continue
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if APPEND_CHAIN.search(line):
                    offenders.append(f"{p.relative_to(REPO)}:{i}: {line.strip()}")
    assert not offenders, \
        "append() returns undefined — create the element, style it, THEN " \
        "append:\n" + "\n".join(offenders)


# A language default is a lie: it says "Japanese" while meaning "whatever
# the caller forgot to tell me". The honest forms are a required argument,
# `Depends(render.lang_param)` on a route, `languages.req_lang(body)` on a
# POST, or `languages.resolve(...)`. `services/languages.py` is exempt —
# the registry is the one place allowed to name a final fallback.
JA_DEFAULT = re.compile(
    r"""(?x)
    (?:lang|language)\s*:\s*str\s*=\s*["']ja["']      # def f(lang: str = "ja")
    # ...and the same lie wearing a FastAPI wrapper. `lang: str = Form("ja")`
    # sat in two dojo handlers through the whole Step 1 sweep because the
    # pattern only looked for a bare literal.
    | (?:lang|language)\s*:\s*str\s*=\s*\w+\(\s*["']ja["']
    | \.get\(\s*["'](?:lang|language|target)["']\s*,\s*["']ja["']\s*\)
    | (?:lang|language)\s*=\s*["']ja["']\s*$          # lang = "ja"
    | \|\|\s*["']ja["']                               # JS: opts.lang || "ja"
    """)

JA_DEFAULT_EXEMPT = {"app/services/languages.py",   # the registry
                     "tests/test_hygiene.py"}       # holds the patterns


def test_no_hardcoded_ja_language_defaults():
    offenders = []
    for folder in ("app", "tests", "modules"):
        for p in (REPO / folder).rglob("*"):
            if p.suffix not in (".py", ".js", ".html"):
                continue
            rel = p.relative_to(REPO).as_posix()
            if rel in JA_DEFAULT_EXEMPT or "__pycache__" in rel:
                continue
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith(("#", "*", "//")):
                    continue                      # prose about the rule
                if JA_DEFAULT.search(line):
                    offenders.append(f"{rel}:{i}: {line.strip()}")
    assert not offenders, (
        "hardcoded Japanese language defaults — resolve the active language "
        "instead (render.lang_param / languages.req_lang / a required arg):\n"
        + "\n".join(offenders))


# ------------------------------------------------- no ja logic outside ja
# Step 7 of the module plan: core never asks "is this Japanese?". It asks
# the active language's module for a hook and falls back when there isn't
# one. What is left is a short list of files that ARE the Japanese domain,
# each with the reason it is allowed and where it goes.

JA_COMPARISON = re.compile(r"""[=!]=\s*["']ja["']|["']ja["']\s*[=!]=""")

# What this catches is BRANCHING on the language, which is the defect.
# Naming a language is fine and stays uncaught on purpose: the registry
# keys `LANGS` by code, `audits.py` measures what the models do in
# Japanese, `core/db.py` seeds the first-run row, and `basics_chat`'s
# always-ok chip list contains the German word "ja".
# **This list is EMPTY, and that is the point.** Step 7b left two entries on
# it — the kanji service and the Kanji Genesis room — with "Step 8" written
# beside each. Step 8 moved both into `modules/lang-ja/`, which the scan
# skips because that folder IS Japanese. Nothing under `app/` asks whether a
# language is Japanese any more. Adding an entry here means a hook was not
# designed; design the hook instead (A3).
JA_DOMAIN: dict[str, str] = {}


def _ja_comparisons() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for folder in ("app", "modules"):
        for p in sorted((REPO / folder).rglob("*")):
            if p.suffix not in (".py", ".js", ".html") or \
                    "__pycache__" in p.as_posix():
                continue
            rel = p.relative_to(REPO).as_posix()
            if rel.startswith("modules/lang-ja/"):
                continue                      # the ja module IS Japanese
            hits = [f"{i}: {line.strip()}"
                    for i, line in enumerate(
                        p.read_text(encoding="utf-8").splitlines(), 1)
                    if not line.lstrip().startswith(("#", "*", "//"))
                    and JA_COMPARISON.search(line)]
            if hits:
                found[rel] = hits
    return found


def test_no_language_is_special_cased_outside_its_own_domain():
    offenders = {f: h for f, h in _ja_comparisons().items()
                 if f not in JA_DOMAIN}
    assert not offenders, (
        "core asking 'is this Japanese?' instead of asking the language's "
        f"module for a hook: {offenders}\n"
        "Add the hook to app/platform/language_modules.py and implement it "
        "in modules/lang-ja/hooks.py — never leave the special case (A3).")


def test_the_ja_domain_list_does_not_rot():
    """An allowlist nobody prunes is how a rule quietly loosens."""
    stale = [f for f in JA_DOMAIN if f not in _ja_comparisons()]
    assert not stale, (
        f"these files no longer name Japanese — drop them from JA_DOMAIN: "
        f"{stale}")


# --------------------------------------------------------- the size ceiling
# 500 lines, and no grandfather list: the two files that were over the line
# when the rule landed (`static/games.js` at 837 and `services/kanji_service.py`
# at 630) were split the same day, so nothing can point at them as precedent.
# Split before you reach the ceiling — a file you have to split under
# pressure gets split along the wrong seam.
LINE_CEILING = 500
SIZED_SUFFIXES = (".py", ".js", ".html", ".css")


def test_no_source_file_is_over_the_ceiling():
    oversized = []
    for folder in ("app", "tests", "modules"):
        for p in sorted((REPO / folder).rglob("*")):
            if p.suffix not in SIZED_SUFFIXES or "__pycache__" in p.as_posix():
                continue
            n = len(p.read_text(encoding="utf-8").splitlines())
            if n > LINE_CEILING:
                oversized.append(f"{p.relative_to(REPO).as_posix()}: {n} lines")
    assert not oversized, (
        f"over the {LINE_CEILING}-line ceiling — split by concept, and there "
        "is no grandfather list to join:\n  " + "\n  ".join(oversized))
