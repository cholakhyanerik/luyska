"""SessionStart hook: short status report that Claude sees as context.

Rule 1: system Python vs `.python-version` and the venv.
Rule 2: outdated direct dependencies and uv itself.
Rule 5: the "Next up" line of TASKS.md.
Always exits 0; network checks time out quickly.
"""

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NEXT_UP = re.compile(r"\*\*Next up:\*\*\s*(.+)")


def run(*cmd: str, timeout: float = 20) -> str:
    try:
        result = subprocess.run(
            cmd,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return ""
    return result.stdout.strip()


def system_python() -> str:
    exe = run("uv", "python", "find", "--system")
    return run(exe, "-c", "import platform; print(platform.python_version())") if exe else ""


def venv_python() -> str:
    cfg = ROOT / ".venv" / "pyvenv.cfg"
    if not cfg.is_file():
        return ""
    for line in cfg.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "version_info":
            return value.strip()
    return ""


def latest_uv() -> str:
    try:
        with urllib.request.urlopen("https://pypi.org/pypi/uv/json", timeout=5) as resp:
            return json.load(resp)["info"]["version"]
    except Exception:
        return ""


def main() -> None:
    notes: list[str] = []
    pinned = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    system = system_python()
    if system and system != pinned and not system.startswith(pinned + "."):
        notes.append(
            f"Rule 1: system Python is {system} but the project pins {pinned}. Update "
            ".python-version, requires-python and CI, then `uv sync`."
        )
    venv = venv_python()
    if system and venv and venv != system:
        notes.append(f"Rule 1: .venv was built with {venv}, system has {system}: run `uv sync`.")

    outdated = [
        line.strip("├└─│ ")
        for line in run("uv", "tree", "--outdated", "--depth", "1", "--frozen").splitlines()
        if "latest:" in line
    ]
    if outdated:
        notes.append("Rule 2: outdated dependencies -> run /update-deps: " + "; ".join(outdated))
    uv_now = run("uv", "--version").split(" ")[1:2]
    uv_latest = latest_uv()
    if uv_now and uv_latest and uv_now[0] != uv_latest:
        notes.append(f"Rule 2: uv {uv_now[0]} -> {uv_latest} available (see /update-deps).")

    tasks = ROOT / "TASKS.md"
    if tasks.is_file():
        match = NEXT_UP.search(tasks.read_text(encoding="utf-8"))
        if match:
            notes.append(f"Next up (TASKS.md): {match.group(1).strip()}")
    else:
        notes.append("Rule 5: TASKS.md is missing — create it.")

    header = f"[luyska] Python {system or '?'} (pinned {pinned})"
    if not any(n.startswith("Rule") for n in notes):
        header += "; toolchain and dependencies are current"
    print("\n".join([header, *notes]))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[luyska] session check failed (ignored): {exc}")
    sys.exit(0)
