"""Database and migrations setup (LUY-007): Flask-SQLAlchemy + Flask-Migrate."""

import logging
import re
import shutil
import sqlite3
import subprocess
import sys
import textwrap
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from subprocess import CompletedProcess

import flask_migrate
import pytest
import sqlalchemy as sa
from flask import Flask
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateIndex, CreateTable

from luyska import create_app
from luyska.config import DEV_DATABASE_URL, ENV_VAR
from luyska.extensions import MIGRATIONS_DIR, NAMING_CONVENTION, _sqlite_foreign_keys, db

ROOT = Path(__file__).resolve().parents[1]

type FlaskCli = Callable[..., CompletedProcess[str]]  # the `flask_cli` fixture (conftest.py)


def sqlite_file_app(path: Path) -> Flask:
    return create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path.as_posix()}"})


def test_migration_test_apps_run_sqlite_like_the_dev_cli(tmp_path: Path) -> None:
    """Only the `db` fixture's app uses `autocommit=False`; migrations are tested in SQLite's
    legacy transaction mode, the one `flask db upgrade` runs in."""
    app = sqlite_file_app(tmp_path / "mode.db")
    with app.app_context(), db.engine.connect() as connection:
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
    assert isinstance(column_type, sa.DateTime)
    assert column_type.timezone is True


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


def test_upgrade_and_check_on_an_empty_sqlite_file(tmp_path: Path) -> None:
    """In process: migrations apply to an empty file, models and migrations agree, and the
    app's logging is left as it was (Alembic's ini must not rewire it)."""
    path = tmp_path / "empty.db"
    path.touch()
    app = sqlite_file_app(path)  # configures logging itself (luyska.logs)
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    with app.app_context():
        flask_migrate.upgrade()
        flask_migrate.check()
        assert "alembic_version" in sa.inspect(db.engine).get_table_names()
    assert root.handlers == handlers
    assert root.level == level
    assert not logging.getLogger("sqlalchemy.engine").disabled


def test_flask_db_upgrade_cli_on_an_empty_sqlite_file(tmp_path: Path, flask_cli: FlaskCli) -> None:
    """End to end, from an unrelated directory: the CLI finds the migrations in the package."""
    path = tmp_path / "empty.db"
    path.touch()
    env = {ENV_VAR: "development", "DATABASE_URL": f"sqlite:///{path.as_posix()}"}
    result = flask_cli(tmp_path, "--app", "luyska", "db", "upgrade", env=env)
    assert result.returncode == 0, result.stderr
    engine = sa.create_engine(env["DATABASE_URL"])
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
    for args in (["check", "--no-cache"], ["format", "--check", "--no-cache"]):
        result = subprocess.run(
            [sys.executable, "-m", "ruff", *args, str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
