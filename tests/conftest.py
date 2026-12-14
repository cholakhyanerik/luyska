"""Shared test setup: every app a test builds uses the `testing` environment (luyska.config).

`LUYSKA_ENV` is pinned when pytest imports this file, before it collects test modules or
builds any fixture, so session- and module-scoped fixtures get the testing settings too
(in-memory SQLite, no real tokens) whatever the shell or `.env` sets. A test that needs another
environment changes it with `monkeypatch.setenv`, which restores `testing` afterwards.
"""

import os

from luyska.config import ENV_VAR, Environment

os.environ[ENV_VAR] = Environment.TESTING
