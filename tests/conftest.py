"""Shared test setup: every app a test builds uses the `testing` environment (luyska.config).

`LUYSKA_ENV` is pinned when pytest imports this file, before it collects test modules or
builds any fixture, so session- and module-scoped fixtures get the testing settings too
(in-memory SQLite, no real tokens) whatever the shell or `.env` sets. A test that needs another
environment changes it with `monkeypatch.setenv`, which restores `testing` afterwards.
"""

import os
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

from luyska.config import ENV_VAR, OPTIONAL_SETTINGS, Environment

os.environ[ENV_VAR] = Environment.TESTING

# Settings a child `flask` process must not inherit from this one or from the shell.
APP_ENV_KEYS = frozenset({ENV_VAR, "SECRET_KEY", "DATABASE_URL", *OPTIONAL_SETTINGS})

type FlaskCli = Callable[..., subprocess.CompletedProcess[str]]  # re-declared in tests


@pytest.fixture
def flask_cli() -> FlaskCli:
    """Run `python -m flask <args>` in `cwd` as a fresh process: no app settings and no
    FLASK_* variables are inherited (FLASK_ENV_FILE or FLASK_SKIP_DOTENV would change what the
    CLI loads); `env` adds variables. Real end-to-end runs, so keep them few (~0.5 s each)."""

    def run(
        cwd: Path, *args: str, env: Mapping[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        clean = {
            k: v
            for k, v in os.environ.items()
            if k not in APP_ENV_KEYS and not k.startswith("FLASK_")
        }
        return subprocess.run(
            [sys.executable, "-m", "flask", *args],
            cwd=cwd,
            env=clean | dict(env or {}),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    return run
