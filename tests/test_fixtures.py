"""Shared fixtures (LUY-004): `app`, `client` and `db` with a rollback after every test."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from flask import Flask
from flask.testing import FlaskClient
from flask_sqlalchemy import SQLAlchemy
from flask_sqlalchemy.query import Query as FlaskQuery
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from luyska.extensions import db as extension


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


def test_client_runs_inside_db(app: Flask, client: FlaskClient) -> None:
    """Route commits made through `client` are rolled back like the test's own."""
    assert client.application is app
    with app.app_context():
        assert not isinstance(extension.engine, sa.Engine)  # the test's connection
    assert client.get("/healthz").status_code == 200
