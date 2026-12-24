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
  (line length 100; rule sets E, W, F, I, B, UP, S, SIM, PERF, RUF; RUF001 off because hy/ru text
  in strings is intended). The PostToolUse hook formats and lints each edited `.py` file.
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
- CLI commands are Flask CLI commands (`flask --app luyska <cmd>`) in `luyska/cli.py`, added by
  `register_commands()`: thin, a service does the work, the command commits and prints to
  stdout, a known failure raises `click.ClickException` (exit 1). A job of independent parts
  (`parse-outages`, D-057) commits each part itself, so a failed part rolls back alone. Test
  them with `app.test_cli_runner()` inside `db` (`result.stdout`: logs go to stderr). `flask
  --help` lists them (with `--app` before `--help` Flask skips `.flaskenv` and the app refuses
  to start). The `luyska` console script only prints a pointer (D-013). An option that must
  never come from the environment sets `allow_from_autoenv=False` (Flask reads
  `FLASK_<COMMAND>_<OPTION>`).

## Logging (D-028)
- `create_app()` calls `luyska.logs.configure_logging(LOG_LEVEL)`: one console handler on the
  root logger, stderr (CLI, dev server, tests); `production_app()` switches it to stdout.
  Process-wide; repeated calls add none. `LOG_LEVEL` always wins, debug mode included.
- Modules log with `logging.getLogger(__name__)` and %-style arguments, one event per record;
  never `print()` in app code, never `basicConfig()`, a handler of your own or
  `SQLALCHEMY_ECHO` (each prints records unmasked).
- Requests are logged by the app (`luyska.request`: method, path, status, duration), never the
  query string; `/healthz` at DEBUG. Endpoints polled by machines go in `QUIET_ENDPOINTS`.
- Log an exception as its text (`str(exc)`) or class name, never the object: a handler that
  keeps records (pytest's capture, Sentry breadcrumbs) keeps its traceback and every object in
  its frames — a cancelled socket stayed open that way (D-051).
- Never log personal data or secrets: emails, Telegram ids, names, addresses tied to a user,
  message texts, tokens, `app.config`, environment variables. Log internal ids (`User.id`).
  Personal data and tokens never go in URL paths (paths are logged; tokens go in the query
  string or the body). The formatter's masking (`redact()`) is a safety net, not a licence.
  It also masks PostgreSQL's DETAIL and CONTEXT texts as exact strings, taken from the
  exception chain (`server_details`): row values span lines, which no line pattern bounds.
- A library that logs URLs or payloads below WARNING joins `QUIET_LOGGERS`. Production SQL errors
  hide bound parameters (`hide_parameters`); development shows them.
- Libraries that attach their own console handler at import (pyTelegramBotAPI) are imported at
  module level in modules the blueprints import: `remove_library_handlers()` runs once, at the
  end of `create_app()`, and misses a later import inside a function.
- New redaction patterns must run in linear time (anchor or bound every repeat) and get a case
  in `test_redaction_runs_in_linear_time`.
- Tests read log output from `capsys` (`.err`; `.out` after `production_app()`); `caplog` sees
  records before the formatter. Levels and the stream a test changes are put back after it.

## Database and migrations
- `luyska/extensions.py`: `db` (models subclass `db.Model`, typed `Mapped[...]` columns) and
  `migrate`; both are bound in `create_app()` after the overrides. App code never creates a
  second `SQLAlchemy()` or `MetaData`: the naming convention there names every constraint and index
  (index names list all their columns), which Alembic and SQLite batch mode need. Give check
  constraints a `name=`. `Mapped[datetime]` is `UtcDateTime` (the registry's type map; with
  Flask-SQLAlchemy it must live on the registry, not the class): `TIMESTAMP WITH TIME ZONE`,
  UTC in and aware UTC out on SQLite and PostgreSQL alike, naive values raise. Custom column
  types render in migrations as their plain SQLAlchemy type (`render_migration_item` in
  `extensions.py`, wired in `env.py`): a revision file never imports app code.
- Python enums (`StrEnum` classes; never `Mapped[Literal[...]]`, which gets no CHECK, and no
  `IntEnum`) map to `VARCHAR(32)` + a CHECK constraint `ck_<table>_<enum class, lower>` storing
  member values (the registry's type map; never PostgreSQL enum types). A new member needs a
  migration that recreates that CHECK — Alembic compares no CHECKs, so
  `test_migrations_build_the_schema_of_the_models` does; a table with two columns of
  one enum class names each type itself (`Enum(..., name=...)`), or the CHECK names collide
  (`test_enum_columns_follow_the_convention`). `luyska.languages.Language` is the hy/ru/en enum.
- Models live in `luyska/models/<area>.py`, re-exported by `luyska/models/__init__.py`, which
  `create_app()` imports (`_import_models()`); without it autogenerate sees an empty schema and
  proposes dropping tables. `flask db check` (and its test, in a fresh process) catches drift.
- Each model task ships its own migration (D-032): `flask db migrate -m "<what>"` against a
  throwaway SQLite file, then review and tidy the file (drop Alembic's "please adjust"
  comments, give it a docstring with the task ID). A column added to or dropped from a table
  is a plain `op.add_column` / `op.drop_column`, not the batch block autogenerate writes:
  SQLite (3.35+) alters in place and a downgrade restores the CREATE TABLE text, which the
  round-trip test compares; a batch rebuild rewrites it (D-060). Batch only for what SQLite
  cannot alter (constraints, types).
  `test_every_migration_reverts_exactly_what_it_applied` walks every revision up and down;
  `test_migrations_build_the_schema_of_the_models` compares a migrated database with one from
  `create_all()`, definition by definition (CHECKs and partial-index WHERE included, which
  `flask db check` skips); both run on PostgreSQL too (Tests, below);
  `test_migrations_render_for_postgresql` renders the offline SQL without a server.
- Address names (D-032): `name_*` columns get a normalised `norm_*` copy from the model on ORM
  attribute writes (`@validates`). Every write that bypasses the attributes — Core or ORM bulk
  INSERT, `update()` (also bulk by primary key), an upsert's `set_` (norms from `excluded` with
  the names) — takes its name columns from `luyska.models.name_columns(...)`, which cleans the
  names and adds their norms. CHECKs refuse blank norms and a name without its norm; a stale
  norm goes unnoticed. Look up by normalising the text with `normalize_name` and comparing norms.
- Emails (D-034): `luyska.models.normalize_email` (ASCII, lower case) on every write and lookup;
  the ORM applies it, a bypassing write passes its result (a CHECK refuses upper case).
- Every foreign key into a user's data (`user_account`, `place`, and every table deleted with
  them) cascades on delete; SET NULL only via the test's allow-list
  (`test_every_reference_to_a_user_goes_when_the_user_goes`).
- User text goes through `luyska.models.text` (`one_line`, `clean_block`): controls, invisible
  and direction characters out. Scraped text loses NUL (PostgreSQL refuses it, failing the
  whole batch): raw texts, house texts, names (`name_columns`); URLs refuse every control
  character. A test of such a column stores and reads it back, so a PostgreSQL run proves it.
  A `trim(x) <> ''` CHECK strips spaces only; tabs and newlines are refused by the validators
  alone.
- Invisible characters in source are written as escapes (`\u200b`), never literally: a test
  scans every tracked text file (default-ignorable, format, non-ASCII space, private-use and
  unassigned characters). Tool input may decode `\u` escapes, not `\N{NAME}`: write
  names, or `\u` built from `chr(92)` in a script, and check after writing.
- Migrations live in the package (`luyska/migrations/`, shipped in the wheel). Review each
  autogenerated file before committing; `env.py` is our own version (logging untouched inside
  a running app, no URL in Alembic's config) — keep it that way when Flask-Migrate updates.
- SQLite runs with `PRAGMA foreign_keys=ON` (an `Engine` connect listener, in every transaction
  mode), like PostgreSQL; migrations switch it off while they run (batch mode rebuilds tables
  and would cascade-delete child rows), then `foreign_key_check` fails the run on orphans.
  Local file: relative `sqlite:///` URLs resolve under `app.instance_path` (`src/instance/`).
- New revision files pass ruff on creation (post-write hooks in `alembic.ini`) and their names
  sort by time (`YYYYMMDD_HHMM_<rev>_<slug>.py`).

## Tests
- **Every test: `uv run python scripts/run_tests.py`** (D-071): pytest-xdist on up to 8 processes,
  then the tests marked `timed` alone; its last line is the result of both. `uv run pytest <path>`
  for one file or test; options for the whole suite go in `PYTEST_ADDOPTS`.
- A test that measures time against a limit is marked `@pytest.mark.timed` (a test finds the ones
  that read a clock); keep limits several times the measured time.
- Which tests share a process changes from run to run: a test leaves nothing behind in it (use
  `monkeypatch`) and shares no file, port or database name with others. Logging is put back
  after every test (`tests/conftest.py`). A failure that comes and goes is such a leak: rerun
  the tests its worker ran before it (`PYTEST_ADDOPTS=-vv` prints the worker of each).
- Fixtures in `tests/conftest.py`: `app` (one per run; never change its config — build your
  own with `create_app(overrides)`), `db` (every change rolled back after the test, commits
  included; foreign keys on), `client` (always inside `db`), `flask_cli` (a fresh `flask`
  process, ~0.5 s: keep few).
- In a `db` test, `db.engine` is the test's connection: `sa.inspect(db.engine)` works,
  `db.engine.connect()` raises. Requests through `client` share the test's app context, so `g`
  carries over between them — set per-request values on `g` unconditionally. Test-only tables
  use their own `DeclarativeBase`/`MetaData`, never `db.Model` (they would be migration drift).
- Apps a test builds itself (`create_app()`, `sqlite_file_app()`) need no clean-up: an autouse
  fixture disposes every app's engines after each test, except the session `app`'s
  (`pytest -W always` shows no "unclosed database").
- Only the fixture app opens SQLite with `autocommit=False` (SAVEPOINTs nest); other test apps
  and the dev CLI use the legacy mode. Code touching raw SQLite connections must work in both.
- Migration tests take apps from `empty_database_app()` (a new, empty database); index tests
  call `assert_uses_index(query, pattern)`, which passes only for a lookup by the index's
  leading column (SQLite `SEARCH`; PostgreSQL an `Index Cond` on it) or a partial index —
  never a read of the whole index. SQLite names a UNIQUE constraint's index
  `sqlite_autoindex_<table>_<n>`, PostgreSQL after the constraint: give both. Tests about
  SQLite itself build `sqlite:///` apps; dialect-specific SQL checks `db.engine.dialect.name`.
  Test DDL may interpolate only generated or catalog names, quoted by the dialect's
  `identifier_preparer`; values are bound.
- **PostgreSQL (D-036).** The same suite runs on a real server when `TEST_DATABASE_URL` names
  one. CI stays on SQLite (rule 11), so run it locally after changing models, migrations or SQL:
  ```bash
  docker run --rm -d --name luyska-pg -p 127.0.0.1:55432:5432 \
    -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18     # loopback only: no password needed
  TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/postgres uv run python scripts/run_tests.py
  docker stop luyska-pg                                 # --rm: container and data go
  ```
  Port 55432 avoids a PostgreSQL installed on 5432. Each run creates `luyska_test_*` databases
  (UTF-8, sessions in Asia/Yerevan time) and drops them; the database in the URL is only
  connected to. Never point it at a production server (the role needs CREATEDB). The URL must
  not hold a password (tracebacks print psycopg's arguments): use `PGPASSWORD` or
  `~/.pgpass`. A bad URL, an unreachable server or a role without CREATEDB stops the run with
  one line that never echoes the URL; databases left by a killed run raise a warning.
  `uv run pytest -v` prints which database a run uses. Each worker of a parallel run makes
  databases of its own; the server is checked once, before the workers start.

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

## Time and data (D-029)
- All time code goes through `luyska/times.py`. Store and compare aware UTC (`utc_now()`,
  `to_utc()`); never `datetime.now()` / `utcnow()` / naive values — they raise at the column.
- Announcements give Yerevan wall time: `yerevan_moment(day, clock)` → UTC. "Today" and
  "tomorrow" are Yerevan dates (`yerevan_today(now=…)`); query a day with
  `yerevan_day_bounds(day)` (half-open UTC span: `start < end_of_day and end > start_of_day`).
- Display only through `format_date` (dd.mm.yyyy, `year=False` → dd.mm), `format_time`
  (24-hour) and `format_time_range` (en dash, `24:00` for the next midnight, a date at each end
  across days). Day and weekday names are i18n strings, not here.
- No SQL-side date functions on these columns (`date_trunc`, `::date`, `extract`, SQLite
  `date()`): PostgreSQL runs them in the session's `TimeZone` (the provider's choice), SQLite
  on UTC text, neither in Yerevan. Bucket by `yerevan_day_bounds` in Python, or write
  `AT TIME ZONE 'Asia/Yerevan'` explicitly (PostgreSQL only). Interval arithmetic
  (`column - timedelta(hours=12)`) is fine.
- Ranges shown next to a separate day label: show the day only when `spans_days()` is false.
- Open-ended outages (`Outage.ends_at` None: ENA's emergency log has no end) drop out of
  `end > start_of_day`: day queries add `or_(Outage.ends_at.is_(None), …)` (one stays open only
  while ENA lists it: each run ends the rest, D-053), and display them as "from 09:00" (an
  i18n string; `format_time_range` needs an end). An announced end past midnight lies on the
  next day (`22:00–02:00`, `24:00`).
- Tests pass `now=` instead of patching the clock; cover the Yerevan midnight (20:00 UTC).
- Keep the original announcement text and source URL for every outage.

## Scripts
- `scripts/` holds dev tools, not app code. A script that needs a library the app does not
  (Pillow for images) declares it inline (PEP 723 `# /// script`) and runs with
  `uv run scripts/<name>.py` in an isolated environment, so the project gains no dependency.
  A script that imports `luyska` (`triage_report.py`) runs in the project environment:
  `uv run python scripts/<name>.py`, no PEP 723 header.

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
