"""Shared test setup: every app a test builds uses the `testing` environment (luyska.config).

`LUYSKA_ENV` is pinned when pytest imports this file, before it collects test modules or
builds any fixture, so session- and module-scoped fixtures get the testing settings too
(in-memory SQLite, no real tokens) whatever the shell or `.env` sets. A test that needs another
environment changes it with `monkeypatch.setenv`, which restores `testing` afterwards.

Fixtures: `app` (one per session, schema created; never change its config — build your own with
`create_app(overrides)`), `db` (the extension; every change of the test rolled back afterwards,
commits included), `client` (the app's test client, always inside `db`, so route commits are
rolled back too), `flask_cli`, `yerevan` (a city, one district and one street in it, flushed).
"""

import os
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_sqlalchemy import SQLAlchemy

from luyska import create_app
from luyska.config import ENV_VAR, OPTIONAL_SETTINGS, Environment
from luyska.extensions import db as _db
from luyska.models import City, District, Marz, SettlementKind, Street

os.environ[ENV_VAR] = Environment.TESTING
# Development and production apps built in tests read it; many tools set it for themselves.
os.environ.pop("LOG_LEVEL", None)

# Settings a child `flask` process must not inherit from this one or from the shell.
APP_ENV_KEYS = frozenset({ENV_VAR, "SECRET_KEY", "DATABASE_URL", "LOG_LEVEL", *OPTIONAL_SETTINGS})

type FlaskCli = Callable[..., subprocess.CompletedProcess[str]]  # re-declared in tests


# PEP 249 transactions for the fixture app only: a SAVEPOINT then nests in the test's outer
# transaction instead of committing on release. Other test apps keep SQLite's legacy mode, the
# one `flask db upgrade` runs in.
NESTED_SAVEPOINTS = {"SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"autocommit": False}}}


@pytest.fixture(scope="session")
def app() -> Flask:
    """One app for the whole run, schema created from the models (migrations have their own
    tests). In-memory SQLite: StaticPool keeps the one connection, so the schema lives on."""
    application = create_app(NESTED_SAVEPOINTS)
    with application.app_context():
        _db.create_all()
    return application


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
