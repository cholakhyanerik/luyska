"""Shared checks for Claude Code hooks and tests (stdlib only, fast to import)."""

import os
import re
from pathlib import Path

# Windows runs `<cwd>\name.exe` before PATH for a bare program name (`git`, `gh`, `uv`): a file
# dropped in the repository root would run with the owner's keys and token. Every hook imports
# this module before starting a program; the setting is inherited by the programs it starts.
NO_CWD_PROGRAMS = "NoDefaultCurrentDirectoryInExePath"  # Windows ignores the case
os.environ[NO_CWD_PROGRAMS] = "1"

ROOT = Path(__file__).resolve().parents[2]

CLAUDE_MD_TARGET_LINES = 200
CLAUDE_MD_MAX_LINES = 400

# Secret patterns: (name, compiled regex). Matching reports the kind, never the value.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Telegram bot token", re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{35}\b")),
    ("private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})")),
    (
        "database URL with password",
        re.compile(
            r"\b(?:postgres(?:ql)?|mysql|redis)(?:\+\w+)?://[^\s:/@]+:"
            r"(?!(?:password|pass|postgres|secret|changeme|\*+)@)[^\s@/]{3,}@"
        ),
    ),
    (
        "hard-coded credential",
        re.compile(
            r"(?i)\b(?:secret|password|passwd|api[_-]?key|token)\w*\s*[:=]\s*"
            r"[\"'][A-Za-z0-9_\-/+=]{16,}[\"']"
        ),
    ),
    (
        "secret in env assignment",
        re.compile(
            r"^\s*(?:export\s+)?[A-Z0-9_]*(?:SECRET|TOKEN|PASSWORD|API_KEY|PRIVATE_KEY)[A-Z0-9_]*"
            r"\s*=\s*(?!change-?me|your|example|placeholder|xxx)[A-Za-z0-9_\-/+=.]{16,}\s*$"
        ),
    ),
)

_FORBIDDEN_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
_FORBIDDEN_NAMES = ("id_rsa", "id_ed25519", "settings.local.json", ".dev.vars")
_FORBIDDEN_PREFIXES = ("credentials", "service-account")

_FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
_PATHS_KEY = re.compile(r"(?m)^paths\s*:\s*(\S.*)?$")
_LIST_ITEM = re.compile(r"(?m)^\s+-\s+\S")


def forbidden_name(path: str) -> bool:
    """True for files that must never be committed (secrets, keys, local settings)."""
    name = Path(path).name.lower()
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return True
    if name.endswith(_FORBIDDEN_SUFFIXES) or name.startswith(_FORBIDDEN_NAMES):
        return True
    return name.startswith(_FORBIDDEN_PREFIXES) and name.endswith(".json")


def scan_text(text: str) -> list[tuple[int, str]]:
    """Return (line number, secret kind) for every suspicious line."""
    hits: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for kind, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                hits.append((lineno, kind))
                break
    return hits


def has_paths_frontmatter(text: str) -> bool:
    """True if the markdown starts with YAML frontmatter that defines non-empty `paths`."""
    match = _FRONTMATTER.match(text)
    if not match:
        return False
    block = match.group(1)
    key = _PATHS_KEY.search(block)
    if not key:
        return False
    if key.group(1):  # inline value: paths: "src/**/*.py"
        return True
    return bool(_LIST_ITEM.search(block[key.end() :]))


def line_count(path: Path) -> int:
    with path.open(encoding="utf-8") as fh:
        return sum(1 for _ in fh)
