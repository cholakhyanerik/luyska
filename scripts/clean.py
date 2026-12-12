"""Remove caches and temporary files after a task (CLAUDE.md rule 10).

Only well-known junk is removed; `.venv`, `.env`, data and git files are never touched.
Usage: uv run python scripts/clean.py [--dry-run]
"""

import argparse
import os
import shutil
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JUNK_DIRS = ("__pycache__", ".pytest_cache", ".ruff_cache", "htmlcov", ".mypy_cache")
JUNK_FILES = ("*.pyc", "*.pyo", "*.tmp", "*.log", ".coverage", "Thumbs.db", ".DS_Store")
PROTECTED = (".venv", ".git", "node_modules")


def junk(root: Path) -> list[Path]:
    """Walk the tree once, never descending into protected or junk directories."""
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        keep: list[str] = []
        for name in dirnames:
            if name in JUNK_DIRS:
                found.append(here / name)
            elif name not in PROTECTED:
                keep.append(name)
        dirnames[:] = keep  # prune: protected and junk dirs are not walked
        found.extend(here / name for name in filenames if any(fnmatch(name, p) for p in JUNK_FILES))
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="list, do not delete")
    args = parser.parse_args()
    items = junk(ROOT)
    for path in items:
        print(("would remove " if args.dry_run else "removed ") + str(path.relative_to(ROOT)))
        if not args.dry_run:
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
    print(f"{len(items)} item(s) {'found' if args.dry_run else 'cleaned'}.")


if __name__ == "__main__":
    main()
