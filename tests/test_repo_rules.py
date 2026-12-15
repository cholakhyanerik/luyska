"""Guards for the repository rules in CLAUDE.md (rules 5, 7, 13, 17)."""

import re
import subprocess
import tomllib
from pathlib import Path

import pytest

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


def test_readme_exists_and_is_short_form() -> None:
    text = read(ROOT / "README.md")
    assert text.strip()
    long_paragraphs = [
        p for p in re.split(r"\n\s*\n", text) if len(p) > 600 and not p.startswith("```")
    ]
    assert not long_paragraphs, "README: use short lists, not long paragraphs"


# Invisible and direction-changing characters (zero-width, soft hyphen, BOM, bidi controls,
# line separators): invisible in an editor and in review, they change what code does or what a
# reader sees. Source writes them as escapes. ZWJ (U+200D) is allowed: emoji need it.
_HIDDEN_CHARACTERS = re.compile(
    "[\u00ad\u061c\u200b\u200c\u200e\u200f\u2028\u2029\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]"
)
_TEXT_SUFFIXES = frozenset(
    {".py", ".md", ".toml", ".yml", ".yaml", ".json", ".jsonc", ".txt", ".html", ".css", ".js"}
)


def test_no_invisible_characters_in_tracked_files() -> None:
    """Regression (LUY-011): an edit wrote a regex's escapes as the invisible characters
    themselves; an editor that drops them would have silently broken the label cleaning."""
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
        for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            if _HIDDEN_CHARACTERS.search(line):
                found.append(f"{name}:{number}")
    assert not found, "write these characters as escapes: " + ", ".join(found)
