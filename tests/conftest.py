"""Shared test setup: every app a test builds uses the `testing` environment (luyska.config).

`LUYSKA_ENV` is pinned when pytest imports this file, before it collects test modules or
builds any fixture, so session- and module-scoped fixtures get the testing settings too
(in-memory SQLite, no real tokens) whatever the shell or `.env` sets. A test that needs another
environment changes it with `monkeypatch.setenv`, which restores `testing` afterwards.

Fixtures: `app` (one per session, schema created; never change its config — build your own with
`create_app(overrides)`), `db` (the extension; every change of the test rolled back afterwards,
commits included), `client` (the app's test client, always inside `db`, so route commits are
rolled back too), `flask_cli`, `yerevan` (a city, one district and one street in it, flushed),
`empty_database_app` (apps on new, empty databases, for migration tests), `assert_uses_index`
(fails unless an index serves a query).

Database: in-memory SQLite by default. `TEST_DATABASE_URL` (a PostgreSQL URL) runs the same
tests on that PostgreSQL server instead: the run creates its own `luyska_test_*` databases there
and drops them at the end; the database the URL names is only connected to, never changed.
Tests about SQLite itself (pragmas, batch mode) build SQLite apps of their own either way.

Parallel runs (`scripts/run_tests.py`, pytest-xdist): each worker process has its own `app` and
database, and which tests share a worker changes from run to run, so a test must leave nothing
behind in its process; logging, which is process-wide, is put back here after every test.
"""

import functools
import logging
import os
import re
import secrets
import subprocess
import sys
import warnings
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any, Final

import pytest
import sqlalchemy as sa
from flask import Flask
from flask.testing import FlaskClient
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.sql.util import find_tables

from luyska import create_app
from luyska.config import ENV_VAR, OPTIONAL_SETTINGS, POSTGRES_SCHEME, Environment, database_uri
from luyska.extensions import db as _db
from luyska.logs import QUIET_LOGGERS, ConsoleHandler
from luyska.models import City, District, Marz, SettlementKind, Street

os.environ[ENV_VAR] = Environment.TESTING
# Development and production apps built in tests read it; many tools set it for themselves.
os.environ.pop("LOG_LEVEL", None)

TEST_DATABASE_VAR: Final = "TEST_DATABASE_URL"

# Settings a child `flask` process must not inherit from this one or from the shell (the test
# server's URL included: the child gets its own database as DATABASE_URL).
APP_ENV_KEYS = frozenset(
    {ENV_VAR, "SECRET_KEY", "DATABASE_URL", "LOG_LEVEL", TEST_DATABASE_VAR, *OPTIONAL_SETTINGS}
)

type FlaskCli = Callable[..., subprocess.CompletedProcess[str]]  # re-declared in tests
type EmptyDatabaseApp = Callable[[], Flask]  # re-declared in tests
type AssertUsesIndex = Callable[[sa.Select, str], None]  # re-declared in tests


# PEP 249 transactions for the fixture app only: a SAVEPOINT then nests in the test's outer
# transaction instead of committing on release. Other test apps keep SQLite's legacy mode, the
# one `flask db upgrade` runs in.
NESTED_SAVEPOINTS = {"SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"autocommit": False}}}

TEST_DATABASE_PREFIX: Final = "luyska_test_"
# Not UTC on purpose: the provider picks the session's zone, and times must come back as UTC
# whatever it is (D-029).
TEST_DATABASE_TIME_ZONE: Final = "Asia/Yerevan"
TEST_DATABASE_PROBLEM: Final = (
    f"{TEST_DATABASE_VAR} must be a PostgreSQL URL (postgres://, postgresql:// or "
    "postgresql+psycopg://) naming a server where it may create databases, or unset "
    "(see .claude/rules/python.md, Tests)."
)
TEST_DATABASE_PASSWORD: Final = (
    f"{TEST_DATABASE_VAR} must not hold a password or secret (tracebacks would print it): set "
    "PGPASSWORD or use ~/.pgpass, which the PostgreSQL client reads itself."
)


@functools.cache
def postgres_url() -> sa.URL | None:
    """The PostgreSQL server `TEST_DATABASE_URL` names, or None: the tests then use SQLite.

    Problems are reported without the value. A password is refused: psycopg gets the URL's
    parts as arguments, and pytest's tracebacks print the arguments of the failing call, so a
    connection error in any test would show it; libpq reads `PGPASSWORD` and `~/.pgpass`."""
    raw = os.environ.get(TEST_DATABASE_VAR, "").strip()
    if not raw:
        return None
    uri = database_uri(raw)
    if not uri.startswith(POSTGRES_SCHEME):
        raise pytest.UsageError(TEST_DATABASE_PROBLEM)
    try:
        url = sa.make_url(uri)
    except sa.exc.ArgumentError, ValueError:  # ValueError: a port that is not a number
        raise pytest.UsageError(TEST_DATABASE_PROBLEM) from None
    # libpq knows more than `password`: `sslpassword`, `oauth_client_secret`
    named = any(word in key.lower() for key in url.query for word in ("password", "secret"))
    if url.password is not None or named:
        raise pytest.UsageError(TEST_DATABASE_PASSWORD)
    return url


def pytest_configure(config: pytest.Config) -> None:
    postgres_url()  # a bad value stops the run before any test, not as an error in each


def pytest_report_header(config: pytest.Config) -> str:
    return "database: " + ("in-memory SQLite" if postgres_url() is None else "PostgreSQL")


@pytest.hookimpl(tryfirst=True)  # before pytest-xdist starts its workers
def pytest_sessionstart(session: pytest.Session) -> None:
    """A parallel run checks the server once, here: a worker that stops the run loses the line
    that says why, and would count the other workers' databases as left by earlier runs."""
    url = postgres_url()
    if url is not None and session.config.getoption("numprocesses", None):
        server = PostgresServer(url)
        server.check()
        server.close()


def _encodable(value: Any) -> Any:
    """`value` with every lone surrogate in its strings escaped (`\\ud800`)."""
    match value:
        case str():
            return value.encode("utf-8", "backslashreplace").decode("utf-8")
        case dict():
            return {_encodable(key): _encodable(item) for key, item in value.items()}
        case list() | tuple():
            return type(value)(map(_encodable, value))
        case _:
            return value


@pytest.hookimpl(wrapper=True)
def pytest_report_to_serializable() -> Iterator[None]:
    """A worker sends each report, captured output included, to the main process as UTF-8. A
    lone surrogate in it (tests log them) would end the whole run with an internal error; one
    in a warning's text, which goes another way, still does."""
    return _encodable((yield))


class PostgresServer:
    """Makes empty databases on the server of `url` and drops them again. The database `url`
    names is only connected to: it may be one that holds data."""

    def __init__(self, url: sa.URL) -> None:
        self.url = url
        self.engine = sa.create_engine(
            url,
            isolation_level="AUTOCOMMIT",  # CREATE / DROP DATABASE refuse a transaction
            poolclass=sa.NullPool,
            connect_args={"connect_timeout": 5},
        )
        self.created: set[str] = set()

    def create(self) -> str:
        """The URI of a new, empty UTF-8 database whose sessions run in Yerevan time."""
        name = f"{TEST_DATABASE_PREFIX}{secrets.token_hex(6)}"
        quoted = self.engine.dialect.identifier_preparer.quote(name)  # generated, quoted anyway
        with self.engine.connect() as connection:
            connection.execute(
                sa.text(f"CREATE DATABASE {quoted} TEMPLATE template0 ENCODING 'UTF8'")
            )
            self.created.add(name)
            connection.execute(
                sa.text(f"ALTER DATABASE {quoted} SET timezone TO '{TEST_DATABASE_TIME_ZONE}'")
            )
        return self.url.set(database=name).render_as_string()  # no password (postgres_url)

    def drop(self, name: str) -> None:
        """Drop a database `create()` made; open connections to it are closed first."""
        if name not in self.created:
            raise ValueError("not a database this run created")
        quoted = self.engine.dialect.identifier_preparer.quote(name)
        with self.engine.connect() as connection:
            connection.execute(sa.text(f"DROP DATABASE IF EXISTS {quoted} WITH (FORCE)"))
        self.created.discard(name)

    def close(self) -> None:
        try:
            for name in sorted(self.created):
                self.drop(name)
        finally:
            self.engine.dispose()

    def check(self) -> None:
        """Stop the run with one line when the server cannot be used (rather than the same
        error in every database test); warn about databases left by killed runs."""
        try:
            with self.engine.connect() as connection:
                may_create = connection.scalar(
                    sa.text(
                        "SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user"
                    )
                )
                left = connection.scalar(
                    sa.text("SELECT count(*) FROM pg_database WHERE datname LIKE :prefix"),
                    {"prefix": f"{TEST_DATABASE_PREFIX}%"},
                )
        except sa.exc.OperationalError as error:
            self.engine.dispose()
            reason = str(error.orig).strip().splitlines()[0] if error.orig else "no answer"
            pytest.exit(f"{TEST_DATABASE_VAR}: no PostgreSQL server ({reason})", returncode=4)
        if not may_create:
            self.engine.dispose()
            pytest.exit(f"{TEST_DATABASE_VAR}: the role may not create databases", returncode=4)
        if left:  # not dropped here: another run may be using them
            warnings.warn(
                f"{left} {TEST_DATABASE_PREFIX}* databases on the {TEST_DATABASE_VAR} server "
                "were left by earlier runs (killed?); drop them when no run is active.",
                stacklevel=1,
            )


@pytest.fixture(scope="session")
def postgres(request: pytest.FixtureRequest) -> Iterator[PostgresServer | None]:
    """The server `TEST_DATABASE_URL` names (every database made on it dropped at the end of
    the run), or None for a SQLite run."""
    url = postgres_url()
    if url is None:
        yield None
        return
    server = PostgresServer(url)
    if not hasattr(request.config, "workerinput"):  # a worker's was checked at session start
        server.check()
    try:
        yield server
    finally:
        server.close()


_SESSION_APPS: list[Flask] = []  # the `app` fixture's: its engines live for the whole run


@pytest.fixture(autouse=True)
def _dispose_engines_of_test_apps() -> Iterator[None]:
    """Apps a test builds itself (`create_app()`, `sqlite_file_app()`) keep pooled connections
    open until the garbage collector finds them ("ResourceWarning: unclosed database"): after
    each test, dispose the engines of every app but the session one."""
    yield
    for application, engines in list(_db._app_engines.items()):
        if not any(application is kept for kept in _SESSION_APPS):
            for engine in engines.values():
                engine.dispose()


# Loggers whose level `configure_logging()` or a test sets.
_LOGGERS: Final = tuple(
    map(logging.getLogger, ("", "luyska", "luyska.request", "werkzeug", *QUIET_LOGGERS))
)


@pytest.fixture(autouse=True)
def _restore_logging() -> Iterator[None]:
    """Logging is process-wide: put back the levels a test changes and the console handler's
    stream. `production_app()` switches it to stdout; the next test of a CLI command would find
    log lines in the command's output."""
    levels = [logger.level for logger in _LOGGERS]
    yield
    for logger, level in zip(_LOGGERS, levels, strict=True):
        if logger.level != level:
            logger.setLevel(level)
    for handler in logging.getLogger().handlers:
        if isinstance(handler, ConsoleHandler):
            handler.stream_name = "stderr"


@pytest.fixture(scope="session")
def app(postgres: PostgresServer | None) -> Iterator[Flask]:
    """One app for the whole run, schema created from the models (migrations have their own
    tests). In-memory SQLite: StaticPool keeps the one connection, so the schema lives on.
    PostgreSQL: a database of its own on the `TEST_DATABASE_URL` server."""
    if postgres is None:
        application = create_app(NESTED_SAVEPOINTS)
    else:
        application = create_app({"SQLALCHEMY_DATABASE_URI": postgres.create()})
    with application.app_context():
        _db.create_all()
    _SESSION_APPS.append(application)
    try:
        yield application
    finally:
        _SESSION_APPS.remove(application)
        with application.app_context():
            _db.engine.dispose()


@pytest.fixture
def empty_database_app(
    tmp_path: Path, postgres: PostgresServer | None
) -> Iterator[EmptyDatabaseApp]:
    """Make apps on new, empty databases, for migration tests: an empty SQLite file in
    `tmp_path` (legacy transaction mode, the one `flask db upgrade` runs in), or a new database
    on the `TEST_DATABASE_URL` server. Engines are disposed and databases dropped after the
    test; `app.config["SQLALCHEMY_DATABASE_URI"]` gives the database to a `flask` process."""
    made: list[Flask] = []

    def make() -> Flask:
        if postgres is None:
            path = tmp_path / f"empty-{len(made)}.db"
            path.touch()
            uri = f"sqlite:///{path.as_posix()}"
        else:
            uri = postgres.create()
        application = create_app({"SQLALCHEMY_DATABASE_URI": uri})
        made.append(application)
        return application

    try:
        yield make
    finally:
        for application in made:
            with application.app_context():
                _db.engine.dispose()
            if postgres is not None:
                postgres.drop(sa.make_url(application.config["SQLALCHEMY_DATABASE_URI"]).database)


@pytest.fixture
def db(app: Flask, monkeypatch: pytest.MonkeyPatch) -> Iterator[SQLAlchemy]:
    """`db` with every change of the test rolled back afterwards, commits included.

    One connection holds an outer transaction, and the app's engine entry points at it for the
    test, so Flask-SQLAlchemy's own session (scoped per app context, its query class and
    helpers intact) runs on that connection and turns `commit()` into releasing a SAVEPOINT.
    `db.engine` is that connection too: `sa.inspect(db.engine)` works, `db.engine.connect()`
    fails loudly instead of sharing the in-memory database's only connection behind the test's
    back. Requests through `client` run in the test's app context (Flask reuses it), so they
    share this session and also `g` — set per-request values on `g` unconditionally.
    """
    with app.app_context():
        connection = _db.engine.connect()
        outer = connection.begin()
        monkeypatch.setitem(_db.engines, None, connection)
        monkeypatch.setitem(
            _db.session.session_factory.kw, "join_transaction_mode", "create_savepoint"
        )
        try:
            yield _db
        finally:
            try:
                _db.session.remove()
            finally:
                try:
                    outer.rollback()
                finally:
                    connection.close()


@pytest.fixture
def client(app: Flask, db: SQLAlchemy) -> FlaskClient:
    """Inside `db`: a route that commits must not leave rows for later tests."""
    return app.test_client()


@pytest.fixture
def yerevan(db: SQLAlchemy) -> tuple[City, District, Street]:
    """Yerevan with Kentron and Mashtots Avenue (in Kentron), flushed: they have ids."""
    city = City(slug="yerevan", name_hy="Երևան", kind=SettlementKind.CITY, marz=Marz.YEREVAN)
    district = District(city=city, slug="kentron", name_hy="Կենտրոն")
    street = Street(city=city, slug="mashtots-avenue", name_hy="Մաշտոցի պողոտա")
    street.districts.append(district)
    db.session.add(street)
    db.session.flush()
    return city, district, street


# Every index on the given tables: the constraint behind it (primary key, unique) if any, its
# first column (None for an expression) and whether it is partial.
POSTGRES_INDEXES: Final = sa.text("""
    SELECT t.relname AS table_name, i.relname AS index_name, c.conname AS constraint_name,
           a.attname AS first_column, x.indpred IS NOT NULL AS is_partial
    FROM pg_index x
    JOIN pg_class i ON i.oid = x.indexrelid
    JOIN pg_class t ON t.oid = x.indrelid
    LEFT JOIN pg_attribute a ON a.attrelid = x.indrelid AND a.attnum = x.indkey[0]
    LEFT JOIN pg_constraint c
        ON c.conindid = x.indexrelid AND c.conrelid = x.indrelid AND c.contype IN ('p', 'u')
    WHERE t.relnamespace = current_schema()::regnamespace AND t.relname = ANY(:tables)
""")
_SQLITE_PLAN_INDEX: Final = re.compile(r"\bINDEX (\w+)")


def _plan_nodes(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """A PostgreSQL JSON plan node and every node below it."""
    yield node
    for child in node.get("Plans", ()):
        yield from _plan_nodes(child)


@pytest.fixture
def assert_uses_index(db: SQLAlchemy) -> AssertUsesIndex:
    """Fail unless the index `index` names (a pattern) serves `query`: the plan looks it up by
    its leading column, or uses it as a partial index (which the planner does only when the
    query implies the index's WHERE). Reading a whole index does not count.

    SQLite picks among indexes by their columns: a step of its plan must be a `SEARCH … USING
    INDEX` of it (`SCAN … USING INDEX` reads all of it), partial indexes excepted. PostgreSQL
    picks by cost, and on the tests' empty tables every index that starts with the right column
    costs the same, so it would pick one at random: there the other indexes of the query's
    tables (joins and subqueries included) are dropped and sequential scans switched off for
    the test's transaction, whose rollback restores them; the index's plan node must then have
    an `Index Cond` on its first column (a whole-index or skip scan has none), partial indexes
    excepted. Index names here come from the catalog and are quoted by the dialect."""

    def check(query: sa.Select, index: str) -> None:
        pattern = re.compile(rf"\b(?:{index})\b")
        tables = sorted({table.name for table in find_tables(query, check_columns=True)})
        quote = db.engine.dialect.identifier_preparer.quote
        compiled = query.compile(db.engine, compile_kwargs={"literal_binds": True})
        if db.engine.dialect.name == "sqlite":
            partial = {
                row[1]
                for table in tables
                for row in db.session.execute(sa.text(f"PRAGMA index_list({quote(table)})"))
                if row[4]
            }
            steps = [
                row[-1] for row in db.session.execute(sa.text(f"EXPLAIN QUERY PLAN {compiled}"))
            ]

            def searches(step: str) -> bool:
                """A lookup by the index's leading columns, or any use of a partial index."""
                if not pattern.search(step):
                    return False
                used = _SQLITE_PLAN_INDEX.search(step)
                return step.startswith("SEARCH ") or (used is not None and used[1] in partial)

            assert any(searches(step) for step in steps), " | ".join(steps)
            return
        found = db.session.execute(POSTGRES_INDEXES, {"tables": tables}).all()
        kept = {row.index_name: row for row in found if pattern.fullmatch(row.index_name)}
        assert kept, f"no index on {tables} is named like {index!r}"
        for row in found:
            if row.index_name in kept:
                continue
            if row.constraint_name is None:
                db.session.execute(sa.text(f"DROP INDEX {quote(row.index_name)}"))
            else:  # CASCADE: foreign keys that point at a primary key or unique key
                db.session.execute(
                    sa.text(
                        f"ALTER TABLE {quote(row.table_name)} "
                        f"DROP CONSTRAINT {quote(row.constraint_name)} CASCADE"
                    )
                )
        db.session.execute(sa.text("SET LOCAL enable_seqscan = off"))
        (plan,) = db.session.scalar(sa.text(f"EXPLAIN (FORMAT JSON) {compiled}"))
        nodes = list(_plan_nodes(plan["Plan"]))

        def serves(node: dict[str, Any]) -> bool:
            row = kept.get(node.get("Index Name", ""))
            if row is None:
                return False
            if row.is_partial:
                return True
            condition = node.get("Index Cond", "")
            first = row.first_column
            return bool(condition) and (
                first is None or re.search(rf"\b{re.escape(first)}\b", condition) is not None
            )

        steps = [(n["Node Type"], n.get("Index Name"), n.get("Index Cond")) for n in nodes]
        assert any(serves(node) for node in nodes), steps

    return check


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
