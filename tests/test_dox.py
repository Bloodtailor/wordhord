"""DOX gates — the AGENTS.md hierarchy stays true or the suite goes red.

Prose rots silently. Every check here turns one class of doc rot into a test
failure:

1. index integrity  — a Child DOX Index that names a doc which isn't there,
   or an AGENTS.md no parent claims, is a broken chain.
2. coverage         — a folder big enough to need its own contract has one,
   or is explicitly claimed by an ancestor.
3. live paths       — every repo path a doc names still exists. This is what
   catches deleted modules (routes/karaoke.py) and renamed folders.
4. live symbols     — every `module.symbol` a doc names is still defined in
   that module. This catches renames, which paths alone miss.
5. schema version   — a doc claiming a schema version matches config.

The docs went stale within one day of a full manual update pass before these
existed. That is the bug this file is the gate for.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# data/ is gitignored runtime state; .venv and caches aren't ours.
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", "data", ".claude"}

# A folder with at least this many source files needs its own contract.
COVERAGE_MIN_FILES = 5
SOURCE_SUFFIXES = {".py", ".js", ".css", ".html", ".md"}

# Exempt from current-state checks:
#  - archives (DECISIONS-BUILD.md, docs/history/): append-only records of
#    what WAS true — their stale paths and old schema versions are the
#    content, not rot.
#  - PLAN.md: the module-refactor plan — forward-tense by nature, it names
#    files and schema versions that do not exist YET. Its exemption is
#    removed in the plan's own final step.
# Everything else in the repo is held to the current state.
EXEMPT_DOCS = {"DECISIONS-BUILD.md", "PLAN.md"}
EXEMPT_DIRS = {"docs/history"}


def _is_exempt(doc: Path) -> bool:
    posix = doc.as_posix()
    return posix in EXEMPT_DOCS or \
        any(posix.startswith(d + "/") for d in EXEMPT_DIRS)

FILE_EXTENSIONS = {
    "py", "js", "md", "css", "html", "json", "bat", "db", "mp3", "png",
    "wav", "txt", "log", "env", "yml", "yaml", "toml", "cfg", "ini",
}


def _walk_dirs():
    """Every directory in the repo we hold to DOX, repo-relative."""
    for path in REPO.rglob("*"):
        if not path.is_dir():
            continue
        rel = path.relative_to(REPO)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        yield rel


def _agents_files() -> list[Path]:
    return sorted(
        p.relative_to(REPO) for p in REPO.rglob("AGENTS.md")
        if not any(part in SKIP_DIRS for part in p.relative_to(REPO).parts))


def _markdown_files() -> list[Path]:
    """Every markdown file held to the current state of the repo."""
    return sorted(
        p.relative_to(REPO) for p in REPO.rglob("*.md")
        if not any(part in SKIP_DIRS for part in p.relative_to(REPO).parts)
        and not _is_exempt(p.relative_to(REPO)))


def _repo_paths() -> set[str]:
    """Every file and directory in the repo as a posix relative string."""
    out = set()
    for path in REPO.rglob("*"):
        rel = path.relative_to(REPO)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        out.add(rel.as_posix())
    return out


def _child_index(doc: Path) -> str:
    """The text under a doc's `## Child DOX Index` heading."""
    text = (REPO / doc).read_text(encoding="utf-8")
    match = re.search(r"^## Child DOX Index\s*$(.*)", text,
                      re.MULTILINE | re.DOTALL)
    return match.group(1) if match else ""


LINK = re.compile(r"\]\(([^)\s]+)\)")


# ------------------------------------------------------------------ 1. index

def test_child_index_entries_resolve():
    """Every AGENTS.md a Child DOX Index links to actually exists."""
    missing = []
    for doc in _agents_files():
        for target in LINK.findall(_child_index(doc)):
            if not target.endswith("AGENTS.md"):
                continue
            resolved = (REPO / doc.parent / target).resolve()
            if not resolved.exists():
                missing.append(f"{doc.as_posix()} -> {target}")
    assert not missing, "Child DOX Index points at missing docs: " + \
        "; ".join(missing)


def test_every_agents_doc_has_exactly_one_parent():
    """No orphans, no doc claimed twice. The root is the only exception."""
    claimed: dict[str, list[str]] = {}
    for doc in _agents_files():
        for target in LINK.findall(_child_index(doc)):
            if not target.endswith("AGENTS.md"):
                continue
            resolved = (REPO / doc.parent / target).resolve()
            try:
                key = resolved.relative_to(REPO).as_posix()
            except ValueError:
                continue
            claimed.setdefault(key, []).append(doc.as_posix())

    problems = []
    for doc in _agents_files():
        key = doc.as_posix()
        if key == "AGENTS.md":          # the rail claims itself
            continue
        parents = claimed.get(key, [])
        if not parents:
            problems.append(f"{key} is in no Child DOX Index")
        elif len(parents) > 1:
            problems.append(f"{key} is claimed by {parents}")
    assert not problems, "; ".join(problems)


# --------------------------------------------------------------- 2. coverage

def test_substantial_folders_are_covered():
    """A folder with real content owns a contract, or an ancestor names it.

    The exemption isn't free: an ancestor AGENTS.md must mention the folder,
    which is how `templates/` and `prompts/shared/` stay parent-owned on
    purpose rather than by neglect.
    """
    uncovered = []
    for rel in _walk_dirs():
        folder = REPO / rel
        count = sum(1 for p in folder.iterdir()
                    if p.is_file() and p.suffix in SOURCE_SUFFIXES)
        if count < COVERAGE_MIN_FILES:
            continue
        if (folder / "AGENTS.md").exists():
            continue
        # Fall back to an explicit claim in the nearest ancestor contract.
        claimed = False
        for ancestor in rel.parents:
            doc = REPO / ancestor / "AGENTS.md"
            if doc.exists():
                text = doc.read_text(encoding="utf-8")
                if f"{rel.name}/" in text:
                    claimed = True
                break
        if not claimed:
            uncovered.append(f"{rel.as_posix()} ({count} source files)")
    assert not uncovered, (
        "folders with no DOX contract and no parent claiming them: "
        + "; ".join(uncovered))


# ------------------------------------------------------------ 3. live paths

BACKTICKED = re.compile(r"`([^`\n]+)`")


def _path_candidates(text: str):
    """Repo-ish paths named in backticks: has an inner slash, no wildcards."""
    for raw in BACKTICKED.findall(text):
        token = raw.split(":")[0].strip()
        if not token or " " in token or "{" in token or "*" in token:
            continue
        if token.startswith(("/", "http", "data/", ".")):
            continue
        stripped = token.rstrip("/")
        if "/" not in stripped:
            continue
        yield stripped


def test_backticked_paths_still_exist():
    """`app/web/routes/karaoke.py` must fail the day it's deleted."""
    known = _repo_paths()
    broken = []
    for doc in _markdown_files():
        text = (REPO / doc).read_text(encoding="utf-8")
        for candidate in _path_candidates(text):
            hit = candidate in known or any(
                p.endswith("/" + candidate) for p in known)
            if not hit:
                broken.append(f"{doc.as_posix()}: `{candidate}`")
    assert not broken, "docs name paths that no longer exist: " + \
        "; ".join(sorted(set(broken)))


def test_markdown_links_resolve():
    """Relative links between docs point at files that exist."""
    broken = []
    for doc in _markdown_files():
        text = (REPO / doc).read_text(encoding="utf-8")
        for target in LINK.findall(text):
            if target.startswith(("http", "#", "mailto:")):
                continue
            clean = target.split("#")[0]
            if not clean:
                continue
            if not (REPO / doc.parent / clean).exists():
                broken.append(f"{doc.as_posix()} -> {target}")
    assert not broken, "dead links: " + "; ".join(sorted(set(broken)))


# ---------------------------------------------------------- 4. live symbols

SYMBOL = re.compile(r"`([a-z_][a-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)")
PATH_SYMBOL = re.compile(r"`[^`\n]*?([a-z_][a-z0-9_]*)\.py:([A-Za-z_]\w*)")


def _module_symbols() -> dict[str, set[str]]:
    """module basename -> every top-level name it defines."""
    table: dict[str, set[str]] = {}
    for py in (REPO / "app").rglob("*.py"):
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:              # pragma: no cover - never in CI
            continue
        names = table.setdefault(py.stem, set())
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        names.add(target.id)
            elif isinstance(node, ast.AnnAssign) and \
                    isinstance(node.target, ast.Name):
                names.add(node.target.id)
    return table


def test_referenced_symbols_still_exist():
    """`spend.guard` must fail the day guard() is renamed."""
    table = _module_symbols()
    broken = []
    for doc in _markdown_files():
        text = (REPO / doc).read_text(encoding="utf-8")
        pairs = SYMBOL.findall(text) + PATH_SYMBOL.findall(text)
        for module, symbol in pairs:
            if module not in table or symbol in FILE_EXTENSIONS:
                continue
            if symbol not in table[module]:
                broken.append(f"{doc.as_posix()}: `{module}.{symbol}`")
    assert not broken, "docs name symbols that no longer exist: " + \
        "; ".join(sorted(set(broken)))


# --------------------------------------------------------- 5. schema version

VERSION_CLAIMS = [
    re.compile(r"[Ss]chema\s*\(?v(\d+)\)?"),
    re.compile(r"Current version is \*\*(\d+)\*\*"),
    re.compile(r"SCHEMA_VERSION[^.\n]{0,40}?currently\s*(\d+)"),
]


def test_schema_version_claims_are_current():
    """The exact drift that shipped: docs saying v6 while config said 7."""
    from app.core import config

    current = str(config.SCHEMA_VERSION)
    wrong = []
    for doc in _markdown_files():
        text = (REPO / doc).read_text(encoding="utf-8")
        for pattern in VERSION_CLAIMS:
            for claimed in pattern.findall(text):
                if claimed != current:
                    wrong.append(f"{doc.as_posix()} claims schema v{claimed}")
    assert not wrong, (
        f"config.SCHEMA_VERSION is {current}; " + "; ".join(sorted(set(wrong))))
