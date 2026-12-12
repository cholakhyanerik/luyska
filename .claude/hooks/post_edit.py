"""PostToolUse hook (Edit|Write|MultiEdit).

- Python files: ruff format + ruff check --fix; remaining issues go back to Claude.
- CLAUDE.md: hard limit of 400 lines (rule 17).
- .claude/rules/*.md: `paths:` frontmatter is mandatory (rule 17).
Feedback is JSON `{"decision": "block"}` with exit 0; the hook's own failures are ignored.
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _checks import CLAUDE_MD_MAX_LINES, ROOT, has_paths_frontmatter, line_count


def ruff(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["uv", "run", "--frozen", "ruff", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=50,
        check=False,
    )


def check(path: Path) -> list[str]:
    rel = path.relative_to(ROOT).as_posix()
    problems: list[str] = []
    if path.suffix == ".py":
        ruff("format", "--quiet", str(path))
        result = ruff("check", "--fix", "--quiet", str(path))
        if result.returncode != 0:
            problems.append(f"ruff: unresolved issues in {rel}:\n{result.stdout}{result.stderr}")
    elif rel == "CLAUDE.md":
        lines = line_count(path)
        if lines > CLAUDE_MD_MAX_LINES:
            problems.append(
                f"CLAUDE.md has {lines} lines (max {CLAUDE_MD_MAX_LINES}, target 200). "
                "Move details into .claude/rules/*.md with `paths:` frontmatter (rule 17)."
            )
    elif (
        rel.startswith(".claude/rules/")
        and rel.endswith(".md")
        and not has_paths_frontmatter(path.read_text(encoding="utf-8"))
    ):
        problems.append(
            f"{rel} has no `paths:` frontmatter, so it would load in every session. "
            "Add `paths:` with glob patterns (rule 17)."
        )
    return problems


def main() -> None:
    data = json.load(sys.stdin)
    file_path = (data.get("tool_input") or {}).get("file_path")
    if not file_path:
        return
    path = Path(file_path)
    if not path.is_absolute():
        path = Path(data.get("cwd") or ROOT) / path
    path = path.resolve()
    if not path.is_file() or not path.is_relative_to(ROOT) or ".venv" in path.parts:
        return
    if problems := check(path):
        # JSON feedback with exit 0: Claude sees the reason; a uv/hook crash can't block work.
        print(json.dumps({"decision": "block", "reason": "\n\n".join(problems)}))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # a broken hook must not block work
        print(f"post_edit hook error (ignored): {exc}", file=sys.stderr)
    sys.exit(0)
