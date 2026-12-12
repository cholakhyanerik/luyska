"""PreToolUse hook (Bash) — security guard (rule 9).

Denies (JSON `permissionDecision: deny`, exit 0):
- a real `git commit` while pending changes contain secrets or secret files;
- force pushes (`--force`, `-f`, `+refspec`; `--force-with-lease` is allowed);
- `--no-verify`.
Any failure of the hook itself fails open (settings.json adds `|| true`).
Fast path: commands without `git` return immediately.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _checks import ROOT, forbidden_name, scan_text

# A command segment starting with `git` (line start or after ; & | ( ), then global options
# (-C path, -c key=value, --long[=x]) and the subcommand itself.
_GIT = r"(?:^|[;&|(]\s*)git(?:\s+(?:-[Cc]\s+\S+|--\S+))*\s+"
FORCE_PUSH = re.compile(_GIT + r"push\b[^;&|]*?(?:\s--force(?![-\w])|\s-f\b|\s\+\S)")
COMMIT = re.compile(_GIT + r"commit\b")
NO_VERIFY = re.compile(_GIT + r"\w[\w-]*\b[^;&|]*?\s--no-verify\b")
MAX_SCAN_BYTES = 1_000_000
SKIP_SCAN = frozenset({".claude/hooks/_checks.py"})  # the pattern definitions themselves


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=ROOT,
        capture_output=True,
        timeout=20,
        check=False,
    ).stdout


def paths(*args: str) -> set[str]:
    """NUL-separated path list from git (safe for spaces and non-ASCII names)."""
    return {p for p in git(*args, "-z").decode("utf-8", "replace").split("\0") if p}


def scan_blob(rel: str, raw: bytes) -> list[str]:
    if len(raw) > MAX_SCAN_BYTES or b"\0" in raw[:8192]:  # too big or binary
        return []
    text = raw.decode("utf-8", "ignore")
    return [f"{rel}:{lineno}: possible {kind}" for lineno, kind in scan_text(text)]


def scan_pending() -> list[str]:
    """Scan what a commit could include: the index, plus working-tree changes and new files
    (covers `git add -A && git commit` and `git commit -a`). Deleted paths are skipped."""
    staged = paths("diff", "--cached", "--name-only", "--diff-filter=d")
    working = paths("ls-files", "--modified", "--others", "--exclude-standard")
    findings: list[str] = []
    for rel in sorted(staged | working):
        on_disk = (ROOT / rel).is_file()
        if rel not in staged and not on_disk:
            continue  # deleted in the working tree
        if forbidden_name(rel):
            findings.append(f"{rel}: secret-bearing file must not be committed")
            continue
        if rel in SKIP_SCAN:
            continue
        if rel in staged:
            findings.extend(scan_blob(rel, git("show", f":{rel}")))
        if on_disk and rel in working:
            findings.extend(scan_blob(rel, (ROOT / rel).read_bytes()))
    return list(dict.fromkeys(findings))  # dedupe, keep order


def deny(reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )


def main() -> None:
    data = json.load(sys.stdin)
    command = (data.get("tool_input") or {}).get("command") or ""
    if "git" not in command:
        return
    if NO_VERIFY.search(command):
        deny("Blocked: --no-verify skips safety checks (CLAUDE.md rule 9).")
    elif FORCE_PUSH.search(command):
        deny(
            "Blocked: force push rewrites shared history (rule 9). "
            "Use a normal push, or --force-with-lease on a feature branch."
        )
    elif COMMIT.search(command) and (findings := scan_pending()):
        deny(
            "Blocked commit: possible secrets in pending changes (rule 9). Move them to "
            ".env / Cloudflare secrets, then retry:\n  " + "\n  ".join(findings)
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # a broken hook must not block work
        print(f"pre_bash hook error (ignored): {exc}", file=sys.stderr)
    sys.exit(0)
