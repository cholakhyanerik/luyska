---
paths:
  - "src/**/*.py"
  - "tests/**/*.py"
  - "scripts/**/*.py"
  - ".claude/hooks/**/*.py"
  - "pyproject.toml"
---

# Python code rules

## Style
- Python 3.15, type hints on every function. Ruff config lives in `pyproject.toml`
  (line length 100; rule sets E, W, F, I, B, UP, S, SIM, PERF, RUF). The PostToolUse hook formats
  and lints each edited `.py` file.
- Modules small and focused. Web routes and bot handlers stay thin; logic lives in services that
  both the site and the bot call (one codebase, two front doors).

## App structure
- `luyska.create_app(overrides=None)` is the only way to build the app: no module-level `app`
  object, so every test and worker gets its own. `overrides` (a mapping) is applied last.
- New blueprint: import it inside `_register_blueprints()` and add it to the tuple there.
  Blueprint, model and service modules import from submodules, never from the `luyska` package
  itself (circular import while `luyska/__init__.py` is still loading).
- Settings live only in `luyska/config.py`, read from env vars at each `create_app()`:
  `LUYSKA_ENV` = development | testing | production, **unset = production** (fails closed,
  D-023). A new setting goes into every environment (a test checks the core keys); production
  validates what it needs and raises `ConfigError` listing every problem, never a value.
  `testing` ignores the environment; `tests/conftest.py` pins it at import, before any fixture.
  The committed `.flaskenv` (public values only) makes the `flask` CLI default to development;
  servers use `luyska.wsgi:production_app()`. Never read `os.environ` elsewhere — use
  `app.config`.
- The app version is `luyska.version.VERSION` (package metadata, read once at import);
  never parse `pyproject.toml` at runtime. `/healthz` (blueprint `health`, no URL prefix)
  stays a liveness check: no database or network calls (D-021).
- CLI commands are Flask CLI commands (`flask --app luyska <cmd>`); the `luyska` console
  script only prints a pointer (D-013).

## Optimised code (rule 3)
- Compile regexes once at module level. Reuse one `httpx.Client` per job, with timeouts.
- Queries: no N+1 (`selectinload` / joins), indexes on every lookup column (street names,
  outage dates, `telegram_id`), bulk inserts for parser output.
- Cache static data (street directory, translations) with `functools.cache` or at startup.
- Address matching must not be O(streets × lines): normalise once, index by first letters.
- Measure before micro-optimising; prefer simpler code when the gain is unmeasured.

## Don't break what works (rule 4)
- Keep URLs, CLI commands, bot commands and public function signatures stable. If a change is
  needed, keep the old path working (redirect, alias) and note it in CHANGELOG.
- DB schema changes only through Alembic (`uv run flask --app luyska db migrate`), additive first
  (expand → migrate data → contract in a later release). Never edit an applied migration.
- Every bug fix gets a regression test; parsers are tested on real fixtures.

## Time and data
- Store UTC (`DateTime(timezone=True)`); display in `Asia/Yerevan`.
- Keep the original announcement text and source URL for every outage.

## Windows: rebuilding `.venv`
When the system Python changes, `uv sync` recreates `.venv`. VS Code's Python/Ruff extensions
keep `.venv/Scripts/python.exe`, `pythonw.exe` and `ruff.exe` open, so deletion fails with
"Access is denied". Fix without stopping the editor: move those three files to the session
scratchpad (a running .exe can be moved, not deleted), `rm -rf .venv`, `uv sync`.

## Windows: no BOM, no CRLF in text files
Windows PowerShell 5.1 `Set-Content` / `Out-File -Encoding utf8` prepend a UTF-8 BOM, which
lands in `pyproject.toml` diffs and can break TOML/JSON readers. Edit files with the Edit tool,
`sed` in Git Bash or Python, never by piping through PowerShell. Python on Windows writes CRLF
unless told otherwise: always `write_text(..., encoding="utf-8", newline="\n")` (the repo is
LF, `.gitattributes`). Check with `tr -cd '\r' < file | wc -c`, not `grep $'\r'`: Git Bash's
grep drops the CR and reports a CRLF file as clean.
