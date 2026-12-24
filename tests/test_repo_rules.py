"""Guards for the repository rules in CLAUDE.md (rules 5, 7, 13, 17)."""

import json
import re
import subprocess
import tomllib
import unicodedata
from pathlib import Path

import pytest

from luyska.addresses.normalize import INVISIBLE

ROOT = Path(__file__).resolve().parents[1]
CLAUDE = ROOT / ".claude"
MAX_CLAUDE_MD_LINES = 400
TASK_ID = re.compile(r"\*\*(LUY-\d{3})\*\*")
NEXT_FREE_ID = re.compile(r"\*\*Next free ID:\*\*\s*LUY-(\d{3})")
FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def frontmatter(path: Path) -> str:
    match = FRONTMATTER.match(read(path))
    assert match, f"{path.relative_to(ROOT)} has no YAML frontmatter"
    return match.group(1)


def test_claude_md_within_limit() -> None:
    lines = len(read(ROOT / "CLAUDE.md").splitlines())
    assert lines <= MAX_CLAUDE_MD_LINES, f"CLAUDE.md has {lines} lines (max {MAX_CLAUDE_MD_LINES})"


def test_claude_md_has_all_numbered_rules() -> None:
    text = read(ROOT / "CLAUDE.md")
    missing = [n for n in range(1, 18) if not re.search(rf"(?m)^{n}\. \*\*", text)]
    assert not missing, f"CLAUDE.md is missing rules {missing}"


def test_claude_md_has_no_imports() -> None:
    assert not re.search(r"(?m)^\s*@\S+\.md", read(ROOT / "CLAUDE.md")), "no @imports (rule 17)"


@pytest.mark.parametrize("rule", sorted((CLAUDE / "rules").glob("*.md")), ids=lambda p: p.name)
def test_rules_files_are_path_scoped(rule: Path) -> None:
    assert re.search(r"(?m)^paths\s*:", frontmatter(rule)), f"{rule.name} needs `paths:`"


@pytest.mark.parametrize("agent", sorted((CLAUDE / "agents").glob("*.md")), ids=lambda p: p.name)
def test_agents_inherit_session_model_and_effort(agent: Path) -> None:
    meta = frontmatter(agent)
    assert re.search(r"(?m)^model:\s*inherit\s*$", meta), f"{agent.name}: use `model: inherit`"
    assert not re.search(r"(?m)^effort\s*:", meta), f"{agent.name}: omit `effort` to inherit it"


@pytest.mark.parametrize(
    "skill", sorted((CLAUDE / "skills").glob("*/SKILL.md")), ids=lambda p: p.parent.name
)
def test_skills_have_name_and_description(skill: Path) -> None:
    meta = frontmatter(skill)
    assert re.search(r"(?m)^name:\s*\S", meta)
    assert re.search(r"(?m)^description:\s*\S", meta)


def test_tasks_file_is_valid() -> None:
    text = read(ROOT / "TASKS.md")
    ids = re.findall(r"(?m)^- \*\*(LUY-\d{3})\*\*", text)
    assert ids, "TASKS.md has no tasks"
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    assert not duplicates, f"duplicate task IDs: {duplicates}"
    assert "**Next up:**" in text
    without_next_free = NEXT_FREE_ID.sub("", text)
    referenced = set(TASK_ID.findall(text)) | set(re.findall(r"LUY-\d{3}", without_next_free))
    unknown = sorted(referenced - set(ids) - {"LUY-123"})  # LUY-123 = format example
    assert not unknown, f"Board/depends reference unknown tasks: {unknown}"


def test_next_free_task_id_is_never_used() -> None:
    """Finished tasks are deleted, so the next ID must also beat every ID in CHANGELOG."""
    tasks = read(ROOT / "TASKS.md")
    match = NEXT_FREE_ID.search(tasks)
    assert match, "TASKS.md Board lacks '**Next free ID:** LUY-NNN'"
    next_free = int(match.group(1))
    used = {
        int(n)
        for doc in (NEXT_FREE_ID.sub("", tasks), read(ROOT / "CHANGELOG.md"))
        for n in re.findall(r"LUY-(\d{3})", doc)
    } - {123}  # LUY-123 = format example in the docs
    assert next_free > max(used), f"Next free ID LUY-{next_free:03} is already used"


def test_every_task_has_done_when() -> None:
    blocks = re.split(r"(?m)^(?=- \*\*LUY-\d{3}\*\*|#)", read(ROOT / "TASKS.md"))
    missing = [
        b.split("**")[1] for b in blocks if b.startswith("- **LUY-") and "Done when:" not in b
    ]
    assert not missing, f"tasks without 'Done when': {missing}"


def test_every_rule_has_a_why() -> None:
    text = read(ROOT / "CLAUDE.md")
    rules = re.split(r"(?m)^(?=\d{1,2}\. \*\*)", text.split("## Rules", 1)[1].split("\n## ", 1)[0])
    no_why = [r.split(".")[0] for r in rules if r[:1].isdigit() and "*Why:*" not in r]
    assert not no_why, f"rules without *Why:*: {no_why}"


def test_changelog_has_current_version() -> None:
    version = tomllib.loads(read(ROOT / "pyproject.toml"))["project"]["version"]
    assert f"## [{version}]" in read(ROOT / "CHANGELOG.md"), f"CHANGELOG lacks [{version}]"


def test_readme_status_has_the_current_version() -> None:
    version = tomllib.loads(read(ROOT / "pyproject.toml"))["project"]["version"]
    assert f"> Status: **{version} " in read(ROOT / "README.md"), f"README is not at {version}"


def test_readme_exists_and_is_short_form() -> None:
    text = read(ROOT / "README.md")
    assert text.strip()
    long_paragraphs = [
        p for p in re.split(r"\n\s*\n", text) if len(p) > 600 and not p.startswith("```")
    ]
    assert not long_paragraphs, "README: use short lists, not long paragraphs"


# Characters that show nothing or pass for a space change what code does or what a reader
# sees, unseen in an editor and in review: the default-ignorable code points `normalize_name`
# drops (zero-width, joiners, soft hyphen, BOM, bidi controls, variation selectors), other
# format characters, non-ASCII spaces, line and paragraph separators, private-use and
# unassigned code points, the Braille blank, and control characters other than a tab (ESC
# sequences rewrite a terminal; a CR counts only before LF). Source writes them as escapes;
# tool input can decode a `\u` escape into the character itself (LUY-126).
_HIDDEN_CATEGORIES = frozenset({"Cf", "Co", "Cn", "Zs", "Zl", "Zp"})


def _hidden(line: str) -> bool:
    line = line.removesuffix("\r")  # the CR of a CRLF line ending (ENA's fixtures keep them)
    if any(unicodedata.category(c) == "Cc" and c != "\t" for c in line):
        return True
    if line.isascii():
        return False
    return INVISIBLE.search(line) is not None or any(
        unicodedata.category(c) in _HIDDEN_CATEGORIES or c == "\N{BRAILLE PATTERN BLANK}"
        for c in line
        if not c.isascii()
    )


_TEXT_SUFFIXES = frozenset(
    {".py", ".md", ".toml", ".yml", ".yaml", ".json", ".jsonc", ".txt", ".html", ".css", ".js"}
)


@pytest.mark.parametrize(
    "char",
    [
        "\N{NO-BREAK SPACE}", "\N{ZERO WIDTH SPACE}", "\N{ZERO WIDTH JOINER}",
        "\N{VARIATION SELECTOR-16}", "\N{HANGUL FILLER}", "\N{LINE SEPARATOR}",
        "\N{ARABIC NUMBER SIGN}", "\N{BRAILLE PATTERN BLANK}", "\ue000", "\u0378",
        "\U000e0041", "\N{MONGOLIAN FREE VARIATION SELECTOR ONE}", "\x1b", "\x08", "\r",
        "\x9b",
    ],
)  # fmt: skip
def test_a_hidden_character_is_found(char: str) -> None:
    """Regression (LUY-126): tool input wrote the escapes of a test's private-use, unassigned
    and Hangul filler characters as the characters themselves, and the scan missed them.
    Control characters (LUY-023 security review): ESC and BS can hide text in a terminal."""
    assert _hidden(f'x = "a{char}b"')
    assert not _hidden('x = "Արամի «փողոց» – улица № 5, Ćoş"')
    assert not _hidden('x = "a\tb"\r')  # a tab, and the CR of CRLF


# ENA's fixtures are real pages: they keep the characters ENA wrote, and ENA writes « » as the
# private-use U+F6B6 and U+F6B7 (D-052). Those two pass in recorded fixtures, nothing else:
# `test_ena_fixtures.py` holds each fixture to the hash it was saved with.
_ENA_FIXTURES = "tests/fixtures/ena"
_ENA_FIXTURE_NAME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}-(?:hy|en|ru)\.html")
_ENA_QUOTES = str.maketrans("", "", "\uf6b6\uf6b7")


def _ena_fixtures() -> frozenset[str]:
    recorded = json.loads((ROOT / _ENA_FIXTURES / "sources.json").read_text(encoding="utf-8"))
    names = frozenset(recorded["fixtures"])
    assert all(_ENA_FIXTURE_NAME.fullmatch(name) for name in names)
    return frozenset(f"{_ENA_FIXTURES}/{name}" for name in names)


def test_no_invisible_characters_in_tracked_files() -> None:
    """Regression (LUY-011): an edit wrote a regex's escapes as the invisible characters
    themselves; an editor that drops them would have silently broken the label cleaning."""
    ena_fixtures = _ena_fixtures()
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    found = []
    for name in filter(None, listed.split("\0")):
        path = ROOT / name
        if path.suffix not in _TEXT_SUFFIXES or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if name in ena_fixtures:
            text = text.translate(_ENA_QUOTES)
        for number, line in enumerate(text.split("\n"), 1):
            if _hidden(line):
                found.append(f"{name}:{number}")
    assert not found, "write these characters as escapes: " + ", ".join(found)
    assert ena_fixtures and all((ROOT / name).is_file() for name in ena_fixtures)
