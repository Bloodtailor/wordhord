"""Hygiene gates — the classes of defect that already bit us once stay dead.

1. pyflakes-clean: unused imports/variables never accumulate again.
2. The `parent.append(h(...)).style` JS pattern: Element.append() returns
   undefined, so this throws mid-render and silently kills everything after
   it — it broke NINE rooms at once (placement choices, kanji study, drills…)
   before the room-by-room sweep found it.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_pyflakes_clean():
    out = subprocess.run(
        [sys.executable, "-m", "pyflakes", "app/", "tests/"],
        capture_output=True, text=True, cwd=REPO)
    assert out.stdout.strip() == "", "pyflakes findings:\n" + out.stdout


APPEND_CHAIN = re.compile(
    r"append\([^\n]*\)\s*\.\s*(style|classList|textContent|onclick|dataset)")


def test_no_append_chain_in_frontend():
    offenders = []
    for folder in ("app/web/static", "app/web/templates"):
        for p in (REPO / folder).rglob("*"):
            if p.suffix not in (".js", ".html"):
                continue
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if APPEND_CHAIN.search(line):
                    offenders.append(f"{p.relative_to(REPO)}:{i}: {line.strip()}")
    assert not offenders, \
        "append() returns undefined — create the element, style it, THEN " \
        "append:\n" + "\n".join(offenders)
