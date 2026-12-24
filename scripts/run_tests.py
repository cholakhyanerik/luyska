"""Run every test: most of them in parallel, then the timed ones alone (D-071).

A test that measures time against a limit is marked `timed`: beside other busy processes it
would measure them too. The two runs select by that one marker, so together they are the whole
suite. `TEST_DATABASE_URL` works as with pytest (.claude/rules/python.md, Tests); options for
both runs go in `PYTEST_ADDOPTS`. For one file or test, `uv run pytest <path>` starts faster.

Usage: uv run python scripts/run_tests.py [--workers N]
"""

import argparse
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from time import perf_counter
from typing import Final

ROOT: Final = Path(__file__).resolve().parents[1]
# More workers gain little (the start of each costs seconds of CPU) and leave no room for the
# editor and the database server.
MAX_WORKERS: Final = 8
TESTS_FAILED: Final = 1  # pytest's exit code; anything above it stopped the run itself

type Run = Callable[[Sequence[str]], int]


def default_workers() -> int:
    return min(MAX_WORKERS, os.process_cpu_count() or 1)


def pytest_arguments(workers: int) -> dict[str, tuple[str, ...]]:
    """The pytest arguments of each run, by its name."""
    return {
        "parallel": ("-m", "not timed", "-n", str(workers), "--dist", "worksteal"),
        "timed": ("-m", "timed", "-n", "0"),
    }


def run_pytest(arguments: Sequence[str]) -> int:
    """pytest's exit code. Ctrl+C reaches pytest as well: wait until it has cleaned up.
    `subprocess.run` would kill it after 0.25 s on Linux and leave its test databases on the
    PostgreSQL server."""
    with subprocess.Popen([sys.executable, "-m", "pytest", *arguments], cwd=ROOT) as process:
        while True:
            try:
                return process.wait()
            except KeyboardInterrupt:
                continue  # pytest ends with its own code, 2, and `main` stops there


def main(argv: Sequence[str] | None = None, run: Run = run_pytest) -> int:
    """The exit code of the first run that did not pass, or 0. The last line printed is the
    result of both: the second run's own summary would hide a failure of the first."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=default_workers(), metavar="N")
    workers = parser.parse_args(argv).workers
    if workers < 1:
        parser.error("--workers must be at least 1")
    started = perf_counter()
    failed: dict[str, int] = {}
    for name, arguments in pytest_arguments(workers).items():
        code = run(arguments)
        if code != 0:
            failed[name] = code
        if code not in (0, TESTS_FAILED):  # interrupted, crashed, bad usage, nothing selected
            break
    took = f"{perf_counter() - started:.0f} s"
    if failed:
        runs = ", ".join(f"{name} run: exit {code}" for name, code in failed.items())
        print(f"TESTS FAILED in {took} ({runs})", flush=True)
        return next(iter(failed.values()))
    print(f"All tests passed in {took}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
