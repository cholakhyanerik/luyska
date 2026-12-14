"""Flask extensions, created once and bound to each app in `create_app()`.

- `db` (Flask-SQLAlchemy): models subclass `db.Model` (SQLAlchemy 2 typed `Mapped[...]`
  columns). Every constraint and index gets a name from `NAMING_CONVENTION`, so Alembic can
  drop and alter them later, also on SQLite (batch mode needs names).
- `migrate` (Flask-Migrate, `flask db …`): migrations live in the package (`luyska/migrations`),
  so `flask db upgrade` finds them from any working directory and in the installed image.
- SQLite connections enforce foreign keys like PostgreSQL does (SQLite skips them by default);
  migrations switch them off while they run (see `migrations/env.py`).
- `Mapped[datetime]` columns store time zones (`DateTime(timezone=True)`): UTC is the rule.
"""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import DateTime, MetaData, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, registry

NAMING_CONVENTION: Final = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",  # every column: (street) ≠ (street, time)
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
MIGRATIONS_DIR: Final = Path(__file__).resolve().parent / "migrations"


class Base(DeclarativeBase):
    # One registry holds both: Flask-SQLAlchemy copies this class, and SQLAlchemy 2.1 refuses a
    # class-level `type_annotation_map` next to an existing registry.
    registry = registry(
        metadata=MetaData(naming_convention=NAMING_CONVENTION),
        type_annotation_map={datetime: DateTime(timezone=True)},
    )


db = SQLAlchemy(model_class=Base)
migrate = Migrate(directory=MIGRATIONS_DIR)


def set_sqlite_foreign_keys(connection: sqlite3.Connection, *, enabled: bool) -> None:
    """Switch foreign keys on or off. SQLite ignores this PRAGMA inside a transaction, and a
    connection opened with `autocommit=False` is always in one, so the PRAGMA runs in
    autocommit mode and the connection's own mode is restored afterwards."""
    previous = connection.autocommit
    connection.autocommit = True
    try:
        connection.execute("PRAGMA foreign_keys=ON" if enabled else "PRAGMA foreign_keys=OFF")
    finally:
        connection.autocommit = previous


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
    """Turn on foreign keys for every new SQLite connection; other databases are untouched."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        set_sqlite_foreign_keys(dbapi_connection, enabled=True)
