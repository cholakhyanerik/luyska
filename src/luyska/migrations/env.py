"""Alembic environment for `flask db …` (Flask-Migrate): the app's engine and `db.metadata`.

Rewritten from the Flask-Migrate template for Flask-SQLAlchemy 3 only:
- Logging: `fileConfig()` replaces the root logger's handlers and level and, by default,
  silences every existing logger. Migrations must not rewire the app's logging (stderr in
  the CLI, redacted, `luyska.logs`), which `create_app()` sets up before `flask db …` gets
  here; so the ini's logging applies only when the root logger has no handlers at all (a
  fallback), and never disables loggers.
- The database URL (with its password) is never copied into Alembic's config.
- The extension's `configure_args` are copied, not changed in place.
- SQLite: foreign keys are off while migrations run. Batch mode rebuilds a table (copy, DROP,
  rename), and with foreign keys on, that DROP deletes the child rows (ON DELETE CASCADE) or
  fails. They are switched on again afterwards, always, and `PRAGMA foreign_key_check` then
  fails the run if a migration left rows that break a foreign key.
- Autogenerate writes our column types as the SQLAlchemy types they store
  (`render_migration_item`): revision files never import app code.
"""

import logging
import sqlite3
from logging.config import fileConfig
from typing import Any

from alembic import context
from alembic.operations import MigrationScript
from alembic.runtime.migration import MigrationContext
from flask import current_app

from luyska.extensions import render_migration_item, set_sqlite_foreign_keys

config = context.config
if config.config_file_name is not None and not logging.getLogger().handlers:
    fileConfig(config.config_file_name, disable_existing_loggers=False)
logger = logging.getLogger("alembic.env")

extension = current_app.extensions["migrate"]
target_metadata = extension.db.metadata


def skip_empty_autogenerate(
    _context: MigrationContext, _revision: Any, directives: list[MigrationScript]
) -> None:
    """`flask db migrate` without schema changes writes no empty revision file."""
    upgrade_ops = directives[0].upgrade_ops
    autogenerate = getattr(config.cmd_opts, "autogenerate", False)
    if autogenerate and upgrade_ops is not None and upgrade_ops.is_empty():
        directives[:] = []
        logger.info("No changes in schema detected.")


def run_migrations_offline() -> None:
    """`flask db upgrade --sql`: print the SQL instead of connecting."""
    context.configure(
        url=extension.db.engine.url,
        target_metadata=target_metadata,
        literal_binds=True,
        **extension.configure_args,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    args = {
        "process_revision_directives": skip_empty_autogenerate,
        "render_item": render_migration_item,
        **extension.configure_args,
    }
    with extension.db.engine.connect() as connection:
        raw = connection.connection.driver_connection
        sqlite = isinstance(raw, sqlite3.Connection)
        if sqlite:
            set_sqlite_foreign_keys(raw, enabled=False)
        try:
            context.configure(connection=connection, target_metadata=target_metadata, **args)
            with context.begin_transaction():
                context.run_migrations()
            if sqlite:
                broken = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                # Commit, not roll back: with `autocommit=False` (tests) Alembic leaves its
                # version-table DDL open when no revision ran; in legacy mode this is a no-op.
                connection.commit()
                if broken:
                    tables = ", ".join(sorted({row[0] for row in broken}))
                    raise RuntimeError(f"Migration left rows breaking foreign keys in: {tables}")
        finally:
            if sqlite:
                set_sqlite_foreign_keys(raw, enabled=True)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
