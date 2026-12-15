"""Flask extensions, created once and bound to each app in `create_app()`.

- `db` (Flask-SQLAlchemy): models subclass `db.Model` (SQLAlchemy 2 typed `Mapped[...]`
  columns). Every constraint and index gets a name from `NAMING_CONVENTION`, so Alembic can
  drop and alter them later, also on SQLite (batch mode needs names).
- `migrate` (Flask-Migrate, `flask db …`): migrations live in the package (`luyska/migrations`),
  so `flask db upgrade` finds them from any working directory and in the installed image.
- SQLite connections enforce foreign keys like PostgreSQL does (SQLite skips them by default);
  migrations switch them off while they run (see `migrations/env.py`).
- `Mapped[datetime]` columns are `UtcDateTime`: `TIMESTAMP WITH TIME ZONE`, written in UTC and
  read back aware in UTC on every database (SQLite drops the zone, PostgreSQL answers in the
  session's zone); naive values are refused (`luyska.times`).
- `Mapped[SomeEnum]` columns store the members' values (`"village"`, not `"VILLAGE"`) in a
  `VARCHAR(ENUM_LENGTH)` with a CHECK constraint `ck_<table>_<enum class, lower case>`, not a
  PostgreSQL enum type (`ALTER TYPE` cannot run in a transaction). A new member needs a
  migration that rebuilds that CHECK constraint; the fixed length keeps longer values from
  changing the column.
"""

import sqlite3
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Final, Literal

from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import DateTime, Dialect, MetaData, event
from sqlalchemy import Enum as EnumType
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, registry
from sqlalchemy.types import TypeDecorator, TypeEngine

from luyska.times import UTC, to_utc

NAMING_CONVENTION: Final = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",  # every column: (street) ≠ (street, time)
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
MIGRATIONS_DIR: Final = Path(__file__).resolve().parent / "migrations"
ENUM_LENGTH: Final = 32


class UtcDateTime(TypeDecorator[datetime]):
    """`DateTime(timezone=True)` that holds UTC on every database.

    Writes: aware values are converted to UTC; naive ones raise `ValueError` (local wall time
    stored as UTC would shift alerts by four hours). SQLite keeps no zone, so this is what makes
    its text column UTC. Reads: always aware UTC, so values compare with `utc_now()` on SQLite
    (naive there) and PostgreSQL (aware, in the session's time zone) alike. Migrations render
    it as plain `sa.DateTime(timezone=True)` (`render_migration_item`).
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def coerce_compared_value(self, op: Any, value: Any) -> TypeEngine[Any]:
        """`column - timedelta(hours=12)` binds the timedelta as an interval (the plain
        `DateTime` behaviour); every other operand is bound as `UtcDateTime`, so dates and
        naive datetimes are still refused."""
        if isinstance(value, timedelta):
            return self.impl_instance.coerce_compared_value(op, value)
        return self

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else to_utc(value)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def render_migration_item(type_: str, obj: Any, _autogen_context: Any) -> str | Literal[False]:
    """Alembic `render_item`: our column types appear in migrations as the SQLAlchemy type they
    store (`sa.DateTime(timezone=True)`), so revision files never import app code, which may
    change after they are written. Everything else renders as Alembic's default (`False`)."""
    if type_ == "type" and isinstance(obj, UtcDateTime):
        return f"sa.{obj.impl_instance!r}"
    return False


def enum_values(enum_class: type[Enum]) -> list[str]:
    """What an enum column stores: each member's value, in definition order."""
    return [member.value for member in enum_class]


class Base(DeclarativeBase):
    # One registry holds both: Flask-SQLAlchemy copies this class, and SQLAlchemy 2.1 refuses a
    # class-level `type_annotation_map` next to an existing registry.
    registry = registry(
        metadata=MetaData(naming_convention=NAMING_CONVENTION),
        type_annotation_map={
            datetime: UtcDateTime(),
            Enum: EnumType(
                Enum,
                native_enum=False,
                create_constraint=True,
                length=ENUM_LENGTH,
                values_callable=enum_values,
                validate_strings=True,
            ),
        },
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
