"""Database and migrations setup (LUY-007): Flask-SQLAlchemy + Flask-Migrate."""

import logging
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import textwrap
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

import flask_migrate
import pytest
import sqlalchemy as sa
from alembic.script import ScriptDirectory
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateIndex, CreateTable

from luyska import create_app
from luyska.config import DEV_DATABASE_URL, ENV_VAR
from luyska.extensions import (
    ENUM_LENGTH,
    MIGRATIONS_DIR,
    NAMING_CONVENTION,
    UtcDateTime,
    _sqlite_foreign_keys,
    db,
)
from luyska.models import Report, Street, StreetAlias
from luyska.times import YEREVAN, utc_now, yerevan_day_bounds

ROOT = Path(__file__).resolve().parents[1]

type FlaskCli = Callable[..., CompletedProcess[str]]  # the `flask_cli` fixture (conftest.py)
type EmptyDatabaseApp = Callable[[], Flask]  # the `empty_database_app` fixture (conftest.py)
type AssertUsesIndex = Callable[[sa.Select, str], None]  # the fixture (conftest.py)


def sqlite_file_app(path: Path) -> Flask:
    return create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path.as_posix()}"})


def test_migration_test_apps_run_sqlite_like_the_dev_cli(
    tmp_path: Path, empty_database_app: EmptyDatabaseApp
) -> None:
    """Only the `db` fixture's app uses `autocommit=False`; migrations are tested in SQLite's
    legacy transaction mode, the one `flask db upgrade` runs in — the SQLite tests' own apps
    and, in a SQLite run, those of `empty_database_app`."""
    apps = [sqlite_file_app(tmp_path / "mode.db"), empty_database_app()]
    for app in apps:
        with app.app_context(), db.engine.connect() as connection:
            if connection.dialect.name != "sqlite":
                continue  # a PostgreSQL run (TEST_DATABASE_URL)
            raw = connection.connection.driver_connection
            assert raw.autocommit == sqlite3.LEGACY_TRANSACTION_CONTROL


def test_extensions_are_bound_to_every_app() -> None:
    app = create_app()
    assert {"sqlalchemy", "migrate"} <= app.extensions.keys()
    assert Path(app.extensions["migrate"].directory) == MIGRATIONS_DIR
    assert app.extensions["migrate"].configure_args["render_as_batch"] is True  # SQLite ALTERs


def test_overrides_reach_the_database_engine(tmp_path: Path) -> None:
    app = sqlite_file_app(tmp_path / "other.db")
    with app.app_context():
        assert db.engine.url.database == (tmp_path / "other.db").as_posix()


def test_models_share_the_naming_convention() -> None:
    assert db.metadata.naming_convention == NAMING_CONVENTION
    assert db.Model.metadata is db.metadata


def test_constraints_and_indexes_get_names() -> None:
    """Alembic can drop only named constraints (and SQLite batch mode needs them)."""
    metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)
    sa.Table("city", metadata, sa.Column("id", sa.Integer, primary_key=True))
    street = sa.Table(
        "street",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("city_id", sa.ForeignKey("city.id")),
        sa.Column("name", sa.String, index=True),
        sa.Column("slug", sa.String, unique=True),
        sa.Column("house", sa.Integer),
        sa.CheckConstraint("house > 0", name="house_positive"),
        sa.Index(None, "name", "house"),
    )
    sql = str(CreateTable(street))
    for name in (
        "pk_street",
        "fk_street_city_id_city",
        "uq_street_slug",
        "ck_street_house_positive",
    ):
        assert f"CONSTRAINT {name}" in sql
    names = sorted(str(CreateIndex(index)).split()[2] for index in street.indexes)
    assert names == [
        "ix_street_name",
        "ix_street_name_house",
    ]  # regression: both were ix_street_name


def test_datetime_columns_store_the_time_zone() -> None:
    """`Mapped[datetime]` must not become TIMESTAMP WITHOUT TIME ZONE: times are stored in UTC."""
    column_type = db.Model.registry.type_annotation_map[datetime]
    assert isinstance(column_type, UtcDateTime)
    assert column_type.compile(dialect=postgresql.dialect()) == "TIMESTAMP WITH TIME ZONE"


def test_enum_columns_follow_the_convention(app: Flask) -> None:
    """Every enum column stores the values of an enum class in `VARCHAR(ENUM_LENGTH)` with a
    CHECK constraint (a `Mapped[Literal[...]]` gets an `Enum` without either), and CHECK names
    are unique per table: SQLite accepts two with one name, PostgreSQL refuses the table."""
    tables = db.metadata.tables.values()
    enums = [c for t in tables for c in t.columns if isinstance(c.type, sa.Enum)]
    assert enums
    for column in enums:
        assert column.type.enum_class is not None, column
        assert column.type.native_enum is False, column
        assert column.type.create_constraint is True, column
        assert column.type.length == ENUM_LENGTH, column
    for table in tables:
        ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
        names = re.findall(r"CONSTRAINT (\w+) CHECK", ddl)
        assert len(names) == len(set(names)), table.name


def probe_table(metadata: sa.MetaData) -> sa.Table:
    """A test-only table with a UTC column (never on `db.metadata` for longer than a test)."""
    return sa.Table(
        "probe_time",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("at", UtcDateTime(), nullable=True),
    )


@pytest.fixture
def probe_connection() -> Iterator[tuple[sa.Table, sa.Connection]]:
    """`probe_time` in its own in-memory SQLite database, one transaction per test."""
    probe = probe_table(sa.MetaData())
    engine = sa.create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            probe.metadata.create_all(connection)
            yield probe, connection
    finally:
        engine.dispose()


def test_utc_columns_store_utc_and_read_back_aware(
    probe_connection: tuple[sa.Table, sa.Connection],
) -> None:
    """SQLite keeps no zone: without the conversion, 10:00 Yerevan would be stored as 10:00
    UTC and read back naive (comparing it with `utc_now()` raises TypeError)."""
    probe, connection = probe_connection
    ten_in_yerevan = datetime(2026, 12, 15, 10, 0, tzinfo=YEREVAN)
    connection.execute(probe.insert(), [{"id": 1, "at": ten_in_yerevan}, {"id": 2, "at": None}])
    stored = connection.exec_driver_sql("SELECT at FROM probe_time WHERE id = 1").scalar_one()
    assert stored.startswith("2026-12-15 06:00:00")
    at = connection.execute(sa.select(probe.c.at).where(probe.c.id == 1)).scalar_one()
    assert at == ten_in_yerevan
    assert at.tzinfo is UTC
    assert at < utc_now() + timedelta(days=36500)  # aware: compares with now, no TypeError
    assert connection.execute(sa.select(probe.c.at).where(probe.c.id == 2)).scalar_one() is None


def test_utc_columns_filter_by_a_yerevan_day(
    probe_connection: tuple[sa.Table, sa.Connection],
) -> None:
    probe, connection = probe_connection
    day = date(2026, 12, 15)
    rows = {
        1: datetime(2026, 12, 15, 0, 0, tzinfo=YEREVAN),  # first moment of the day
        2: datetime(2026, 12, 15, 23, 59, tzinfo=YEREVAN),  # 19:59 UTC
        3: datetime(2026, 12, 16, 0, 0, tzinfo=YEREVAN),  # 20:00 UTC on the 15th: next day
        4: datetime(2026, 12, 14, 23, 59, tzinfo=YEREVAN),
    }
    connection.execute(probe.insert(), [{"id": i, "at": at} for i, at in rows.items()])
    start, end = yerevan_day_bounds(day)
    query = sa.select(probe.c.id).where(probe.c.at >= start, probe.c.at < end).order_by(probe.c.id)
    assert connection.execute(query).scalars().all() == [1, 2]


def test_utc_columns_refuse_naive_values(probe_connection: tuple[sa.Table, sa.Connection]) -> None:
    probe, connection = probe_connection
    with pytest.raises(sa.exc.StatementError, match="naive") as error:
        connection.execute(probe.insert(), {"id": 1, "at": datetime(2026, 12, 15, 10, 0)})
    assert isinstance(error.value.orig, ValueError)
    with pytest.raises(sa.exc.StatementError, match="naive"):  # in a filter too
        connection.execute(sa.select(probe.c.id).where(probe.c.at < datetime(2026, 12, 15)))


def test_utc_columns_read_postgres_values_in_any_session_zone_as_utc() -> None:
    """psycopg returns TIMESTAMPTZ in the session's `TimeZone`, which the provider may set."""
    column_type = UtcDateTime()
    in_yerevan = datetime(2026, 12, 15, 10, 0, tzinfo=YEREVAN)
    value = column_type.process_result_value(in_yerevan, postgresql.dialect())
    assert value == in_yerevan
    assert value is not None
    assert value.tzinfo is UTC
    bound = column_type.process_bind_param(in_yerevan, postgresql.dialect())
    assert bound is not None
    assert bound.tzinfo is UTC


def test_utc_columns_take_interval_arithmetic(
    probe_connection: tuple[sa.Table, sa.Connection],
) -> None:
    """Regression (LUY-006 review): `column - timedelta` bound the timedelta as `UtcDateTime`
    and raised TypeError; it is an interval again, as with plain `DateTime`."""
    probe, connection = probe_connection
    for shifted in (probe.c.at - timedelta(hours=12), probe.c.at + timedelta(hours=12)):
        assert isinstance(shifted.right.type, sa.Interval)
        connection.execute(sa.select(probe.c.id).where(shifted <= utc_now())).all()
    with pytest.raises(sa.exc.StatementError, match="expected a datetime"):
        connection.execute(sa.select(probe.c.id).where(probe.c.at < date(2026, 12, 15)))


def test_autogenerate_writes_utc_columns_as_plain_sqlalchemy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A revision with a `UtcDateTime` column imports no app code (it would read
    `luyska.extensions.UtcDateTime(...)` with no import), passes ruff, applies and leaves no
    drift. The test table lives in its own `MetaData`, handed to this app's migration config
    only (env.py reads `extension.db.engine` and `.metadata`), so `db.metadata` stays clean."""
    shutil.copy(ROOT / "pyproject.toml", tmp_path)  # the project's ruff settings
    directory = migrations_copy(tmp_path)
    app = sqlite_file_app(tmp_path / "data.db")
    metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)
    probe_table(metadata)
    with app.app_context():
        own = SimpleNamespace(engine=db.engine, metadata=metadata)
        monkeypatch.setattr(app.extensions["migrate"], "db", own)
        flask_migrate.migrate(directory=directory, message="add probe time")
        (path,) = Path(directory, "versions").glob("*.py")
        code = path.read_text(encoding="utf-8")
        assert "sa.DateTime(timezone=True)" in code
        assert "luyska" not in code
        assert ruff_problems(path) == ""
        flask_migrate.upgrade(directory=directory)
        flask_migrate.check(directory=directory)  # exits on drift
        assert "probe_time" in sa.inspect(db.engine).get_table_names()
    assert "probe_time" not in db.metadata.tables


def test_sqlite_enforces_foreign_keys() -> None:
    """SQLite ignores foreign keys unless asked; PostgreSQL never does. Tests must match it."""
    metadata = sa.MetaData()
    parent = sa.Table("parent", metadata, sa.Column("id", sa.Integer, primary_key=True))
    child = sa.Table(
        "child",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("parent_id", sa.ForeignKey(parent.c.id)),
    )
    with create_app().app_context():
        metadata.create_all(db.engine)
        with pytest.raises(IntegrityError), db.engine.begin() as connection:
            connection.execute(child.insert().values(id=1, parent_id=42))


def test_foreign_key_pragma_leaves_other_databases_alone() -> None:
    class NotSqlite:
        def cursor(self) -> None:
            raise AssertionError("must not touch a non-SQLite connection")

    _sqlite_foreign_keys(NotSqlite(), None)


@pytest.mark.parametrize(
    "options", [{}, {"autocommit": False}, {"autocommit": True}, {"isolation_level": None}]
)
def test_foreign_keys_are_on_in_every_sqlite_mode(options: dict[str, object]) -> None:
    """Regression: with `autocommit=False` the connection is always inside a transaction,
    where SQLite ignores the PRAGMA — foreign keys stayed off without any error."""
    connection = sqlite3.connect(":memory:", **options)
    autocommit = connection.autocommit
    _sqlite_foreign_keys(connection, None)
    assert connection.execute("PRAGMA foreign_keys").fetchone() == (1,)
    assert connection.autocommit == autocommit  # the connection's own mode is kept
    connection.close()


def test_local_sqlite_lives_in_the_instance_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    """The documented location: relative `sqlite:///` paths resolve under `app.instance_path`
    (for the editable install: `src/instance/`, git-ignored)."""
    monkeypatch.setenv(ENV_VAR, "development")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = create_app()
    assert app.config["SQLALCHEMY_DATABASE_URI"] == DEV_DATABASE_URL
    with app.app_context():
        assert Path(db.engine.url.database) == Path(app.instance_path) / "luyska.db"


def test_upgrade_and_check_on_an_empty_database(empty_database_app: EmptyDatabaseApp) -> None:
    """In process: migrations apply to an empty database, models and migrations agree, and the
    app's logging is left as it was (Alembic's ini must not rewire it)."""
    app = empty_database_app()  # configures logging itself (luyska.logs)
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    with app.app_context():
        flask_migrate.upgrade()
        flask_migrate.check()
        assert "alembic_version" in sa.inspect(db.engine).get_table_names()
    assert root.handlers == handlers
    assert root.level == level
    assert not logging.getLogger("sqlalchemy.engine").disabled


def migration_revisions(app: Flask) -> list[str]:
    """The package's revision ids, oldest first."""
    with app.app_context():
        config = app.extensions["migrate"].migrate.get_config()
    scripts = ScriptDirectory.from_config(config).walk_revisions()  # newest first
    return [script.revision for script in reversed(list(scripts))]


SQLITE_SCHEMA = (
    "SELECT type, name, sql FROM sqlite_master "
    "WHERE name NOT LIKE 'sqlite_%' AND name != 'alembic_version'"
)
# Each column (type, NOT NULL, default), constraint (NOT NULL ones too, since PostgreSQL 18),
# index (with its WHERE) and sequence, as the catalogs give their definitions, and any enum
# or domain type (there must be none).
POSTGRES_SCHEMA = sa.text("""
    SELECT 'column', c.relname || '.' || a.attname,
           format_type(a.atttypid, a.atttypmod)
           || CASE WHEN a.attnotnull THEN ' NOT NULL' ELSE '' END
           || coalesce(' DEFAULT ' || pg_get_expr(d.adbin, d.adrelid), '')
    FROM pg_attribute a
    JOIN pg_class c ON c.oid = a.attrelid
    LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
    WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind = 'r'
      AND a.attnum > 0 AND NOT a.attisdropped
    UNION ALL
    SELECT 'constraint', t.relname || '.' || con.conname, pg_get_constraintdef(con.oid)
    FROM pg_constraint con JOIN pg_class t ON t.oid = con.conrelid
    WHERE con.connamespace = current_schema()::regnamespace
    UNION ALL
    SELECT 'index', indexname, indexdef FROM pg_indexes WHERE schemaname = current_schema()
    UNION ALL
    SELECT 'sequence', sequencename, data_type::text FROM pg_sequences
    WHERE schemaname = current_schema()
    UNION ALL
    SELECT 'type', typname, typtype::text FROM pg_type
    WHERE typnamespace = current_schema()::regnamespace AND typtype IN ('e', 'd')
""")


def sqlite_definition(sql: str | None) -> str | None:
    """A CREATE TABLE with its columns and constraints sorted: SQLite keeps the statement as
    written, Alembic writes the constraints in another order than `create_all()`, and SQLite
    puts a column `ALTER TABLE … ADD COLUMN` adds after the last one, joined by a bare ", "
    (LUY-131's migration): the parts are split at the commas outside brackets."""
    if sql is None or not sql.startswith("CREATE TABLE "):
        return sql
    head, _, body = sql.partition("(")
    parts, depth, start = [], 0, 0
    body = body.strip().removesuffix(")")
    for at, char in enumerate(body):
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and not depth:
            parts.append(body[start:at].strip())
            start = at + 1
    parts.append(body[start:].strip())
    return head.strip() + " (" + ", ".join(sorted(parts)) + ")"


def schema(app: Flask, *, any_order: bool = False) -> set[tuple[str, str, str | None]]:
    """Every table, column, index and constraint of the app's database (Alembic's own table
    left out), as the database reports their definitions: comparable between two databases.
    SQLite keeps each CREATE TABLE as written: `any_order` sorts its parts, for databases built
    by different tools; the round trip compares the exact text."""
    with app.app_context(), db.engine.connect() as connection:
        if connection.dialect.name == "sqlite":
            rows = connection.exec_driver_sql(SQLITE_SCHEMA)
            if any_order:
                return {(kind, name, sqlite_definition(sql)) for kind, name, sql in rows}
            return {tuple(row) for row in rows}
        rows = connection.execute(POSTGRES_SCHEMA)
        return {tuple(row) for row in rows if not row[1].startswith("alembic_version")}


def test_every_migration_reverts_exactly_what_it_applied(
    empty_database_app: EmptyDatabaseApp,
) -> None:
    """LUY-012: on an empty database, apply the migrations one at a time, then revert them one
    at a time: each downgrade restores the schema its upgrade started from (tables, indexes,
    constraints), down to an empty database; upgrading again gives the same schema, which
    matches the models."""
    app = empty_database_app()
    revisions = migration_revisions(app)
    assert revisions
    schemas = [schema(app)]
    assert schemas[0] == set()
    with app.app_context():
        for revision in revisions:
            flask_migrate.upgrade(revision=revision)
            schemas.append(schema(app))
        for step in reversed(range(len(revisions))):
            flask_migrate.downgrade(revision=revisions[step - 1] if step else "base")
            assert schema(app) == schemas[step], revisions[step]
        flask_migrate.upgrade()
        assert schema(app) == schemas[-1]
        flask_migrate.check()


def test_migrations_build_the_schema_of_the_models(empty_database_app: EmptyDatabaseApp) -> None:
    """`flask db check` compares no CHECK constraints and no partial index's WHERE: a new enum
    member or check added to a model without a migration passes it, and so do the tests
    (schema from `create_all()`), while production refuses the new value. Compare a migrated
    database with one built from the models, definition by definition."""
    migrated, modelled = empty_database_app(), empty_database_app()
    with migrated.app_context():
        flask_migrate.upgrade()
    with modelled.app_context():
        db.create_all()
    built = schema(migrated, any_order=True)
    assert any("ck_city_settlementkind" in str(row) for row in built)
    assert any("WHERE" in str(row[2]) for row in built if row[0] == "index")  # partial indexes
    assert built == schema(modelled, any_order=True)


def probe_schema(app: Flask, *, kinds: str, where: str) -> set[tuple[str, str, str | None]]:
    """The schema of `app`'s database after creating a test-only table in it, with the CHECK
    `kind IN (<kinds>)` and an index on `kind` for the rows `where` selects."""
    metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)
    sa.Table(
        "probe_kind",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.CheckConstraint(f"kind IN ({kinds})", name="kind"),
        sa.Index(None, "kind", sqlite_where=sa.text(where), postgresql_where=sa.text(where)),
    )
    with app.app_context():
        metadata.create_all(db.engine)
    return schema(app, any_order=True)


def test_schema_snapshots_tell_checks_and_partial_indexes_apart(
    empty_database_app: EmptyDatabaseApp,
) -> None:
    """The comparison above has teeth: another CHECK or another partial index WHERE differs."""
    base = {"kinds": "'a', 'b'", "where": "kind = 'a'"}
    built = probe_schema(empty_database_app(), **base)
    assert probe_schema(empty_database_app(), **base) == built
    assert probe_schema(empty_database_app(), **base | {"kinds": "'a', 'c'"}) != built
    assert probe_schema(empty_database_app(), **base | {"where": "kind = 'b'"}) != built


def test_migrations_render_for_postgresql(capsys: pytest.CaptureFixture[str]) -> None:
    """Without a server too (CI has none): every migration, up and down, renders as its
    offline SQL (`flask db upgrade --sql`), with no SQLite-only operation and no native enum
    type (enums are VARCHAR + a named CHECK constraint)."""
    app = create_app({"SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://luyska@localhost/luyska"})
    with app.app_context():
        flask_migrate.upgrade(sql=True)
        upgrade = capsys.readouterr().out
        flask_migrate.downgrade(revision="head:base", sql=True)
        downgrade = capsys.readouterr().out
    assert "CREATE TABLE street_alias (" in upgrade
    assert "CONSTRAINT ck_city_settlementkind CHECK (kind IN ('city', 'village'))" in upgrade
    assert "CREATE INDEX ix_street_city_id_norm_hy ON street (city_id, norm_hy);" in upgrade
    assert "CREATE TYPE" not in upgrade
    assert "DROP TABLE city;" in downgrade


def test_the_suite_runs_on_the_database_test_database_url_names(app: Flask) -> None:
    """LUY-120: with `TEST_DATABASE_URL`, database tests run on a PostgreSQL database this run
    created (conftest.py); without it, on in-memory SQLite."""
    with app.app_context():
        url = db.engine.url
    if os.environ.get("TEST_DATABASE_URL", "").strip():
        assert url.get_backend_name() == "postgresql"
        assert url.database is not None
        assert url.database.startswith("luyska_test_")
    else:
        assert url.get_backend_name() == "sqlite"
        assert not url.database


def test_times_read_back_in_utc_whatever_the_session_zone(db: SQLAlchemy) -> None:
    """PostgreSQL test databases run their sessions in Yerevan time, as a provider may set any
    zone (conftest.py): a stored time still reads back as the same moment in UTC (D-029)."""
    probe = probe_table(sa.MetaData())
    probe.create(db.session.connection())  # rolled back with the test
    ten_in_yerevan = datetime(2026, 12, 15, 10, 0, tzinfo=YEREVAN)
    db.session.execute(probe.insert(), {"id": 1, "at": ten_in_yerevan})
    at = db.session.execute(sa.select(probe.c.at)).scalar_one()
    assert at == ten_in_yerevan
    assert at.tzinfo is UTC
    if db.engine.dialect.name == "postgresql":
        assert db.session.execute(sa.text("SHOW timezone")).scalar_one() == "Asia/Yerevan"


@pytest.mark.parametrize(
    ("query", "index"),
    [
        pytest.param(
            sa.select(Street.id).where(Street.slug == "x"),
            "ix_street_city_id_norm_hy",
            id="index without the column",
        ),
        pytest.param(
            sa.select(Street.id).where(Street.slug == "x"), "ix_street_nowhere", id="no such index"
        ),
        pytest.param(  # SQLite: SCAN … USING COVERING INDEX; PostgreSQL: a skip scan
            sa.select(Street.id).where(Street.norm_hy == "x"),
            "ix_street_city_id_norm_hy",
            id="column second in the index",
        ),
        pytest.param(
            sa.select(Report.id).where(Report.created_at >= utc_now()),
            "ix_report_street_id_created_at",
            id="another index leads with the column",
        ),
    ],
)
def test_index_checks_fail_when_the_index_cannot_serve_the_query(
    assert_uses_index: AssertUsesIndex, query: sa.Select, index: str
) -> None:
    """The model tests' index check has teeth on both databases (review of LUY-120): an index
    the query cannot look up by its leading column fails it, even if the database would read
    the whole index."""
    with pytest.raises(AssertionError):
        assert_uses_index(query, index)


def test_index_checks_follow_joins(assert_uses_index: AssertUsesIndex) -> None:
    """Every table of the query counts, not only the first (PostgreSQL drops the others'
    indexes too)."""
    query = sa.select(Street.id).join(Street.aliases).where(StreetAlias.norm == "баграмяна")
    assert_uses_index(query, "ix_street_alias_norm")


def test_flask_db_upgrade_cli_on_an_empty_database(
    tmp_path: Path, flask_cli: FlaskCli, empty_database_app: EmptyDatabaseApp
) -> None:
    """End to end, from an unrelated directory: the CLI finds the migrations in the package,
    and in a fresh process (no test module has imported the models) `create_app()` registers
    every model, so `flask db check` sees no drift instead of tables to drop."""
    url = empty_database_app().config["SQLALCHEMY_DATABASE_URI"]
    env = {ENV_VAR: "development", "DATABASE_URL": url}
    result = flask_cli(tmp_path, "--app", "luyska", "db", "upgrade", env=env)
    assert result.returncode == 0, result.stderr
    result = flask_cli(tmp_path, "--app", "luyska", "db", "check", env=env)
    assert result.returncode == 0, result.stderr
    engine = sa.create_engine(url)
    try:
        assert "alembic_version" in sa.inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_flask_db_upgrade_sql_prints_only_sql(tmp_path: Path, flask_cli: FlaskCli) -> None:
    """Regression (LUY-005 review): log lines went to stdout and would have ended up inside
    the generated SQL script; the CLI logs to stderr, as Alembic's own logging did."""
    path = tmp_path / "offline.db"
    env = {ENV_VAR: "development", "DATABASE_URL": f"sqlite:///{path.as_posix()}"}
    result = flask_cli(tmp_path, "--app", "luyska", "db", "upgrade", "--sql", env=env)
    assert result.returncode == 0, result.stderr
    assert "Generating static SQL" in result.stderr
    assert " INFO " not in result.stdout


# --- migrations on SQLite with foreign keys -------------------------------------------------

CREATE_PARENT_AND_CHILD = """
    import sqlalchemy as sa
    from alembic import op

    revision = "a1"
    down_revision = None


    def upgrade() -> None:
        op.create_table("parent", sa.Column("id", sa.Integer, primary_key=True))
        op.create_table(
            "child",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column(
                "parent_id",
                sa.Integer,
                sa.ForeignKey("parent.id", ondelete="CASCADE"),
                nullable=False,
            ),
        )


    def downgrade() -> None:
        op.drop_table("child")
        op.drop_table("parent")
"""
REBUILD_PARENT = """
    import sqlalchemy as sa
    from alembic import op

    revision = "b2"
    down_revision = "a1"


    def upgrade() -> None:
        with op.batch_alter_table("parent", recreate="always") as batch:
            batch.add_column(sa.Column("slug", sa.String, nullable=True))


    def downgrade() -> None:
        with op.batch_alter_table("parent", recreate="always") as batch:
            batch.drop_column("slug")
"""
ADD_ORPHAN = """
    from alembic import op

    revision = "c3"
    down_revision = "a1"


    def upgrade() -> None:
        op.execute("INSERT INTO child (id, parent_id) VALUES (99, 12345)")


    def downgrade() -> None:
        op.execute("DELETE FROM child WHERE id = 99")
"""


def migrations_copy(tmp_path: Path, *revisions: str) -> str:
    """The package's migration environment (env.py, template, ini) with test revisions."""
    directory = tmp_path / "migrations"
    shutil.copytree(
        MIGRATIONS_DIR, directory, ignore=shutil.ignore_patterns("__pycache__", "versions")
    )
    (directory / "versions").mkdir()
    for number, body in enumerate(revisions):
        path = directory / "versions" / f"rev{number}.py"
        path.write_text(textwrap.dedent(body), encoding="utf-8", newline="\n")
    return str(directory)


def foreign_keys_on(app: Flask) -> bool:
    with app.app_context(), db.engine.connect() as connection:
        return connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def seed_parent_with_children(app: Flask) -> None:
    with app.app_context(), db.engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO parent (id) VALUES (1)")
        connection.exec_driver_sql("INSERT INTO child (id, parent_id) VALUES (1, 1), (2, 1)")


def child_count(app: Flask) -> int:
    with app.app_context(), db.engine.connect() as connection:
        return connection.exec_driver_sql("SELECT count(*) FROM child").scalar()


def test_rebuilding_a_parent_table_keeps_its_children(tmp_path: Path) -> None:
    """Regression: batch mode rebuilds a table (copy, DROP, rename); with foreign keys on, the
    DROP deleted every child row through ON DELETE CASCADE, and the upgrade still exited 0."""
    directory = migrations_copy(tmp_path, CREATE_PARENT_AND_CHILD, REBUILD_PARENT)
    app = sqlite_file_app(tmp_path / "data.db")
    with app.app_context():
        flask_migrate.upgrade(directory=directory, revision="a1")
    seed_parent_with_children(app)

    with app.app_context():
        flask_migrate.upgrade(directory=directory)
    assert child_count(app) == 2
    with app.app_context():
        flask_migrate.downgrade(directory=directory, revision="a1")
    assert child_count(app) == 2
    assert foreign_keys_on(app)  # switched on again for the app's next connections


def test_migration_leaving_broken_foreign_keys_fails(tmp_path: Path) -> None:
    directory = migrations_copy(tmp_path, CREATE_PARENT_AND_CHILD, ADD_ORPHAN)
    app = sqlite_file_app(tmp_path / "data.db")
    with app.app_context():
        flask_migrate.upgrade(directory=directory, revision="a1")
        with pytest.raises(SystemExit):  # flask_migrate turns the error into exit code 1
            flask_migrate.upgrade(directory=directory)
    assert foreign_keys_on(app)


def test_new_revision_files_pass_ruff(tmp_path: Path) -> None:
    """The template plus the ini's post-write hooks give lint-clean files that sort by time."""
    shutil.copy(ROOT / "pyproject.toml", tmp_path)  # the project's ruff settings
    directory = migrations_copy(tmp_path)
    with create_app().app_context():
        flask_migrate.revision(directory=directory, message="add probe table")
    (path,) = Path(directory, "versions").glob("*.py")
    assert re.fullmatch(r"\d{8}_\d{4}_[0-9a-f]{12}_add_probe_table\.py", path.name)
    assert ruff_problems(path) == ""


def ruff_problems(path: Path) -> str:
    """What `ruff check` and `ruff format --check` report for `path` (empty when clean); the
    settings come from the nearest `pyproject.toml`."""
    problems = []
    for args in (["check", "--no-cache"], ["format", "--check", "--no-cache"]):
        result = subprocess.run(
            [sys.executable, "-m", "ruff", *args, str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            problems.append(result.stdout + result.stderr)
    return "".join(problems)
