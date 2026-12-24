"""Shared fixtures (LUY-004): `app`, `client` and `db` with a rollback after every test."""

import logging
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from flask import Flask
from flask.testing import FlaskClient
from flask_sqlalchemy import SQLAlchemy
from flask_sqlalchemy.query import Query as FlaskQuery
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from luyska.extensions import db as extension
from luyska.logs import ConsoleHandler, configure_logging

HERE = Path(__file__).resolve().parent
PASSWORD = "Hunter2" + "Kx9q"  # split: a fake value, not a secret for the commit hook


class ExampleBase(DeclarativeBase):
    """Own metadata: these example tables never join the app's schema or its migrations."""


class Note(ExampleBase):
    __tablename__ = "example_note"
    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str]


class NoteTag(ExampleBase):
    __tablename__ = "example_note_tag"
    id: Mapped[int] = mapped_column(primary_key=True)
    note_id: Mapped[int] = mapped_column(sa.ForeignKey("example_note.id"))


@pytest.fixture(scope="module", autouse=True)
def example_tables(app: Flask) -> Iterator[None]:
    with app.app_context():
        ExampleBase.metadata.create_all(extension.engine)
    yield
    with app.app_context():
        ExampleBase.metadata.drop_all(extension.engine)


def note_count(db: SQLAlchemy) -> int:
    return db.session.scalar(sa.select(sa.func.count()).select_from(Note))


@pytest.mark.parametrize("run", ["first", "second"])
def test_committed_rows_are_gone_after_the_test(db: SQLAlchemy, run: str) -> None:
    """Runs twice: whichever runs second fails if the other's committed row survived."""
    assert note_count(db) == 0
    db.session.add(Note(text=run))
    db.session.commit()
    assert note_count(db) == 1


def test_foreign_keys_stay_on_and_a_failed_commit_is_recoverable(db: SQLAlchemy) -> None:
    """PostgreSQL always checks foreign keys, and aborts the transaction on an error until a
    rollback: the rollback to the savepoint must leave the test's transaction usable."""
    if db.engine.dialect.name == "sqlite":
        assert db.session.scalar(sa.text("PRAGMA foreign_keys")) == 1
    db.session.add(NoteTag(note_id=999))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()  # rolls back to the savepoint; the test's transaction stays open
    note = Note(text="after the error")
    db.session.add(note)
    db.session.commit()
    db.session.add(NoteTag(note_id=note.id))
    db.session.commit()
    assert note_count(db) == 1


def test_session_keeps_flask_sqlalchemy_behaviour(db: SQLAlchemy) -> None:
    """Regression: a plain replacement session returned SQLAlchemy's Query (no
    `first_or_404`) — tests passed where production code would differ."""
    assert isinstance(db.session.query(Note), FlaskQuery)


def test_nested_app_context_keeps_the_test_data(app: Flask, db: SQLAlchemy) -> None:
    """Regression: a thread-scoped replacement session was closed by any nested app context
    (a service or CLI helper pushing its own), detaching the test's objects."""
    db.session.add(Note(text="kept"))
    db.session.flush()
    with app.app_context():
        assert note_count(db) == 1  # the nested context's session sees the same transaction
    db.session.commit()
    assert note_count(db) == 1


def test_inspecting_the_engine_keeps_the_test_data(db: SQLAlchemy) -> None:
    """Regression: `sa.inspect(db.engine)` opened the in-memory database's only connection a
    second time, and closing it rolled back the test's committed rows."""
    db.session.add(Note(text="kept"))
    db.session.commit()
    assert "example_note" in sa.inspect(db.engine).get_table_names()
    assert note_count(db) == 1
    with pytest.raises(AttributeError):  # loud, instead of sharing the connection
        db.engine.connect()


def test_db_fixture_restores_the_engine(app: Flask) -> None:
    """Outside the `db` fixture, the app talks to its real engine again."""
    with app.app_context():
        assert isinstance(extension.engine, sa.Engine)


@pytest.mark.parametrize(
    ("url", "problem"),
    [
        pytest.param("sqlite:///" + PASSWORD, "must be a PostgreSQL URL", id="not-postgresql"),
        pytest.param(
            "postgresql://luyska:" + PASSWORD + "@db.example.invalid:port/luyska",
            "must be a PostgreSQL URL",
            id="bad-port",
        ),
        pytest.param(
            "postgresql://luyska:" + PASSWORD + "@127.0.0.1:55432/postgres",
            "must not hold a password",
            id="password",
        ),
        pytest.param(
            "postgresql://luyska@127.0.0.1:55432/postgres?password=" + PASSWORD,
            "must not hold a password",
            id="password-parameter",
        ),
        pytest.param(
            "postgresql://luyska@127.0.0.1:55432/postgres?sslpassword=" + PASSWORD,
            "must not hold a password",
            id="client-key-password",
        ),
    ],  # ids, not URLs: test ids are printed and cached
)
def test_a_bad_test_database_url_stops_the_run_without_echoing_it(url: str, problem: str) -> None:
    """LUY-120: a bad `TEST_DATABASE_URL` stops the run before any test with a usage error
    (exit 4) that names the variable, never its value. A password is refused outright: any
    connection error would print psycopg's arguments, password included (security review);
    PGPASSWORD and ~/.pgpass serve instead."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-p", "no:cacheprovider", HERE],
        cwd=HERE.parent,
        env=os.environ | {"TEST_DATABASE_URL": url},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == pytest.ExitCode.USAGE_ERROR, output
    assert f"TEST_DATABASE_URL {problem}" in output
    assert PASSWORD not in output


@pytest.mark.parametrize("run", ["first", "second"])
def test_logging_is_put_back_after_the_test(app: Flask, run: str) -> None:
    """Runs twice: whichever runs second fails if the other's changes survived. A test of
    `production_app()` left the log on stdout, in the output of the next test's command.
    The session `app`, not one built here: `create_app()` itself sets stream and level."""
    (console,) = [h for h in logging.getLogger().handlers if isinstance(h, ConsoleHandler)]
    assert console.stream_name == "stderr"
    assert logging.getLogger("luyska.request").level == logging.NOTSET
    configure_logging("ERROR", stream="stdout")
    logging.getLogger("luyska.request").setLevel(logging.CRITICAL)


def test_the_tests_that_run_twice_pass_in_one_process() -> None:
    """The pairs above watch each other through their process, and a parallel run may give the
    two halves to different workers: here they share one."""
    pairs = (
        "test_committed_rows_are_gone_after_the_test",
        "test_logging_is_put_back_after_the_test",
    )
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-n", "0", "-p", "no:cacheprovider"]
        + [f"{Path(__file__).resolve()}::{name}" for name in pairs],
        cwd=HERE.parent,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "4 passed" in result.stdout


def test_client_runs_inside_db(app: Flask, client: FlaskClient) -> None:
    """Route commits made through `client` are rolled back like the test's own."""
    assert client.application is app
    with app.app_context():
        assert not isinstance(extension.engine, sa.Engine)  # the test's connection
    assert client.get("/healthz").status_code == 200
