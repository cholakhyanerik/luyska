"""The parallel test run (LUY-143): `scripts/run_tests.py` and what it needs from the tests."""

import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

spec = importlib.util.spec_from_file_location("run_tests", ROOT / "scripts/run_tests.py")
assert spec and spec.loader
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

CLOCKS = frozenset(
    f"{clock}{unit}"
    for clock in ("perf_counter", "monotonic", "process_time", "thread_time")
    for unit in ("", "_ns")
)


# --- the two runs ---------------------------------------------------------------------------


def outcome(capsys: pytest.CaptureFixture[str], *codes: int) -> tuple[int, int, str]:
    """The exit code, the number of pytest runs and the last line, with pytest's exit codes."""
    calls: list[Sequence[str]] = []

    def run(arguments: Sequence[str]) -> int:
        calls.append(arguments)
        return codes[len(calls) - 1]

    code = runner.main([], run=run)
    return code, len(calls), capsys.readouterr().out.splitlines()[-1]


def test_the_two_runs_are_the_whole_suite() -> None:
    parallel, timed = runner.pytest_arguments(5).values()
    assert parallel == ("-m", "not timed", "-n", "5", "--dist", "worksteal")
    assert timed == ("-m", "timed", "-n", "0")  # in one process, whatever PYTEST_ADDOPTS says


def test_a_passed_run_ends_with_zero(capsys: pytest.CaptureFixture[str]) -> None:
    code, runs, last = outcome(capsys, 0, 0)
    assert (code, runs) == (0, 2)
    assert re.fullmatch(r"All tests passed in \d+ s", last)


@pytest.mark.parametrize(
    ("codes", "runs", "named"),
    [
        ((1, 0), 2, "parallel run: exit 1"),  # the timed run's "passed" must not be the last word
        ((0, 1), 2, "timed run: exit 1"),
        ((1, 1), 2, "parallel run: exit 1, timed run: exit 1"),
        ((2,), 1, "parallel run: exit 2"),  # Ctrl+C
        ((3,), 1, "parallel run: exit 3"),  # pytest or a worker crashed
        ((0, 5), 2, "timed run: exit 5"),  # nothing selected: the marker was renamed?
    ],
)
def test_a_run_that_did_not_pass_fails_the_whole(
    codes: tuple[int, ...], runs: int, named: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code, made, last = outcome(capsys, *codes)
    assert code == max(codes)
    assert made == runs
    assert re.fullmatch(rf"TESTS FAILED in \d+ s \({re.escape(named)}\)", last)


def test_ctrl_c_waits_until_pytest_has_cleaned_up(monkeypatch: pytest.MonkeyPatch) -> None:
    """`subprocess.run` kills it after 0.25 s on Linux: its test databases stayed (audit)."""
    events: list[object] = [KeyboardInterrupt, KeyboardInterrupt, 2]

    class Interrupted:
        def __init__(self, command: Sequence[str], cwd: Path) -> None:
            assert command[1:] == ["-m", "pytest", "-m", "timed"]
            assert cwd == ROOT

        def __enter__(self) -> Interrupted:
            return self

        def __exit__(self, *error: object) -> None:
            events.append("closed")

        def wait(self) -> int:
            event = events.pop(0)
            if event is KeyboardInterrupt:
                raise KeyboardInterrupt
            return event

    monkeypatch.setattr(runner.subprocess, "Popen", Interrupted)
    assert runner.run_pytest(["-m", "timed"]) == 2
    assert events == ["closed"]


def test_the_number_of_workers_is_checked(capsys: pytest.CaptureFixture[str]) -> None:
    assert 1 <= runner.default_workers() <= runner.MAX_WORKERS
    with pytest.raises(SystemExit) as stopped:
        runner.main(["--workers", "0"], run=lambda arguments: 0)
    assert stopped.value.code == 2
    assert "--workers must be at least 1" in capsys.readouterr().err


# --- what it needs from the tests -----------------------------------------------------------


def clock_readers(source: str) -> Iterator[tuple[str, bool]]:
    """The test functions that read a clock, each with whether it is marked `timed`."""
    for node in ast.parse(source).body:
        if not (isinstance(node, ast.FunctionDef) and node.name.startswith("test_")):
            continue
        called = (n.func for n in ast.walk(node) if isinstance(n, ast.Call))
        names = {getattr(func, "attr", getattr(func, "id", None)) for func in called}
        if names & CLOCKS:
            marks = {ast.unparse(decorator) for decorator in node.decorator_list}
            yield node.name, "pytest.mark.timed" in marks


def test_every_test_that_reads_a_clock_is_marked_timed() -> None:
    """Beside seven busy processes a time limit measures them too."""
    found = [
        (f"{path.name}::{name}", marked)
        for path in sorted(HERE.glob("test_*.py"))
        for name, marked in clock_readers(path.read_text(encoding="utf-8"))
    ]
    assert len(found) > 20
    assert [name for name, marked in found if not marked] == [], "add @pytest.mark.timed"


def test_ci_runs_every_test() -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "- run: uv run python scripts/run_tests.py\n" in workflow


def test_a_report_with_a_lone_surrogate_can_be_sent(request: pytest.FixtureRequest) -> None:
    """A test that logs one ended the parallel run with an internal error: a worker sends its
    reports as UTF-8."""
    bad, escaped = "a" + chr(0xD800) + "b", "a\\ud800b"
    report = pytest.TestReport(
        nodeid="tests/test_x.py::test_x",
        location=("tests/test_x.py", 1, "test_x"),
        keywords={},
        outcome="failed",
        longrepr=f"assert '{bad}'",
        when="call",
        sections=[("Captured log call", f"value {bad} «Լույս»")],
    )
    hook = request.config.hook
    data = hook.pytest_report_to_serializable(config=request.config, report=report)
    json.dumps(data, ensure_ascii=False).encode("utf-8")  # raises on a lone surrogate
    received = hook.pytest_report_from_serializable(config=request.config, data=data)
    assert received.sections == [("Captured log call", f"value {escaped} «Լույս»")]
    assert received.longrepr == f"assert '{escaped}'"
    assert (received.nodeid, received.outcome) == (report.nodeid, "failed")


def test_a_parallel_run_says_that_the_postgresql_server_is_missing() -> None:
    """A worker that stops the run loses the reason: the main process checks the server."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-n", "1", "-p", "no:cacheprovider", HERE / "test_db.py"],
        cwd=ROOT,
        env=os.environ | {"TEST_DATABASE_URL": "postgresql://postgres@127.0.0.1:1/postgres"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == pytest.ExitCode.USAGE_ERROR, output
    assert "TEST_DATABASE_URL: no PostgreSQL server" in output
