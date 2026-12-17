"""Settings per environment (LUY-003): development, testing, production from env vars."""

import string
from collections.abc import Callable
from pathlib import Path
from subprocess import CompletedProcess

import pytest
from dotenv import dotenv_values
from flask import Flask

from luyska import create_app
from luyska.config import (
    DEV_DATABASE_URL,
    DEV_SECRET_KEY,
    ENV_VAR,
    MIN_SECRET_KEY_LENGTH,
    OPTIONAL_SETTINGS,
    PLACEHOLDER_SECRET_KEY,
    TEST_DATABASE_URL,
    TEST_SECRET_KEY,
    ConfigError,
    Environment,
    database_uri,
    environment,
    load_config,
)
from luyska.wsgi import production_app

type FlaskCli = Callable[..., CompletedProcess[str]]  # the `flask_cli` fixture (conftest.py)

ROOT = Path(__file__).resolve().parents[1]
# Assembled at runtime: test values only, never real secrets (see tests/test_hooks.py).
GOOD_KEY = string.ascii_letters[: MIN_SECRET_KEY_LENGTH + 16]  # long and varied, not random
PG_URL = "postgresql://luyska@db.example.invalid/luyska"
PG_URI = "postgresql+psycopg://luyska@db.example.invalid/luyska"
PRODUCTION = {ENV_VAR: "production", "SECRET_KEY": GOOD_KEY, "DATABASE_URL": PG_URL}
LOCAL_KEY = "local"
BOT_TOKEN = "bot-token"  # noqa: S105 (fake value for a test)
OVERRIDE_KEY = "override"
APP_KEYS = (
    ENV_VAR,
    "SECRET_KEY",
    "DATABASE_URL",
    "FLASK_DEBUG",
    "FLASK_APP",
    "LOG_LEVEL",
    *OPTIONAL_SETTINGS,
)


def example_env() -> dict[str, str]:
    values = dotenv_values(ROOT / ".env.example")
    return {k: v for k, v in values.items() if v is not None}


# --- choosing the environment ---------------------------------------------------------------


def test_unset_environment_means_production() -> None:
    assert environment({}) is Environment.PRODUCTION
    assert environment({ENV_VAR: "  "}) is Environment.PRODUCTION


@pytest.mark.parametrize("raw", ["development", "Development", " DEVELOPMENT "])
def test_environment_name_ignores_case_and_spaces(raw: str) -> None:
    assert environment({ENV_VAR: raw}) is Environment.DEVELOPMENT


def test_unknown_environment_is_refused_without_echoing_the_value() -> None:
    """Regression: the message quoted the value — a secret pasted under the wrong variable
    name would have landed in the container log."""
    with pytest.raises(ConfigError, match="development, testing, production") as error:
        load_config({ENV_VAR: GOOD_KEY})
    assert GOOD_KEY.lower() not in str(error.value).lower()


# --- production -----------------------------------------------------------------------------


def test_production_refuses_to_start_without_secret_key_and_database_url() -> None:
    with pytest.raises(ConfigError) as error:
        load_config({})
    message = str(error.value)
    assert "SECRET_KEY is not set" in message
    assert "DATABASE_URL is not set" in message
    assert f"{ENV_VAR}=development" in message  # tells a developer how to start locally


def test_create_app_refuses_production_without_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in APP_KEYS:
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ConfigError, match="SECRET_KEY"):
        create_app()


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"SECRET_KEY": "k" * (MIN_SECRET_KEY_LENGTH - 1)}, "at least"),
        ({"SECRET_KEY": PLACEHOLDER_SECRET_KEY}, "not an example"),
        ({"SECRET_KEY": DEV_SECRET_KEY}, "not an example"),
        ({"SECRET_KEY": TEST_SECRET_KEY}, "not an example"),
        ({"SECRET_KEY": "a" * MIN_SECRET_KEY_LENGTH}, "random"),
        ({"SECRET_KEY": "abcd" * MIN_SECRET_KEY_LENGTH}, "random"),
        ({"DATABASE_URL": DEV_DATABASE_URL}, "PostgreSQL"),
        ({"DATABASE_URL": "mysql://luyska@db.example.invalid/luyska"}, "PostgreSQL"),
        ({"DATABASE_URL": "postgresql+psycopg2://luyska@db.invalid/luyska"}, "psycopg 3"),
        ({"FLASK_DEBUG": "1"}, "FLASK_DEBUG"),
        ({"FLASK_DEBUG": "true"}, "FLASK_DEBUG"),
        ({"LOG_LEVEL": "verbose"}, "LOG_LEVEL must be one of: DEBUG, INFO"),
    ],
)
def test_production_refuses_unsafe_settings(changes: dict[str, str], problem: str) -> None:
    with pytest.raises(ConfigError, match=problem) as error:
        load_config(PRODUCTION | changes)
    assert changes.get("SECRET_KEY", GOOD_KEY) not in str(error.value), "never echo a secret"


def test_production_reports_every_problem_at_once() -> None:
    env = {ENV_VAR: "production", "SECRET_KEY": "short", "FLASK_DEBUG": "1"}
    with pytest.raises(ConfigError) as error:
        load_config(env)
    message = str(error.value)
    assert all(word in message for word in ("SECRET_KEY", "DATABASE_URL", "FLASK_DEBUG"))


@pytest.mark.parametrize("debug", ["", "0", "false", "no", "False"])
def test_production_settings(debug: str) -> None:
    config = load_config(
        PRODUCTION | {"FLASK_DEBUG": debug, "SENTRY_DSN": "https://sentry.invalid/1"}
    )
    assert config[ENV_VAR] == "production"
    assert config["SECRET_KEY"] == GOOD_KEY
    assert config["SQLALCHEMY_DATABASE_URI"] == PG_URI
    assert config["DEBUG"] is False
    assert config["TESTING"] is False
    assert config["SESSION_COOKIE_SECURE"] is True
    assert config["SESSION_COOKIE_HTTPONLY"] is True
    assert config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert config["SENTRY_DSN"] == "https://sentry.invalid/1"
    assert config["TELEGRAM_BOT_TOKEN"] is None
    assert config["LOG_LEVEL"] == "INFO"
    assert config["SQLALCHEMY_ENGINE_OPTIONS"] == {"hide_parameters": True}  # no data in logs


def test_production_log_level_is_read_from_the_environment() -> None:
    assert load_config(PRODUCTION | {"LOG_LEVEL": " warning "})["LOG_LEVEL"] == "WARNING"


def test_production_app_is_not_in_debug_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in PRODUCTION.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    app = create_app()
    assert not app.debug
    assert not app.testing


# --- development and testing ----------------------------------------------------------------


def test_development_defaults() -> None:
    config = load_config({ENV_VAR: "development"})
    assert config["SECRET_KEY"] == DEV_SECRET_KEY
    assert config["SQLALCHEMY_DATABASE_URI"] == DEV_DATABASE_URL
    assert "SESSION_COOKIE_SECURE" not in config  # local http
    assert all(config[name] is None for name in OPTIONAL_SETTINGS)


def test_development_reads_the_environment() -> None:
    env = {ENV_VAR: "development", "SECRET_KEY": LOCAL_KEY, "DATABASE_URL": PG_URL}
    config = load_config(env | {"TELEGRAM_BOT_TOKEN": BOT_TOKEN, "SMTP_URL": " "})
    assert config["SECRET_KEY"] == LOCAL_KEY
    assert config["SQLALCHEMY_DATABASE_URI"] == PG_URI
    assert config["TELEGRAM_BOT_TOKEN"] == BOT_TOKEN
    assert config["SMTP_URL"] is None  # blank counts as unset


def test_development_log_level() -> None:
    assert load_config({ENV_VAR: "development"})["LOG_LEVEL"] == "INFO"
    assert load_config({ENV_VAR: "development", "LOG_LEVEL": "debug"})["LOG_LEVEL"] == "DEBUG"


def test_warn_is_accepted_for_warning() -> None:
    """Many tools spell it WARN; production must not refuse to start over it."""
    assert load_config(PRODUCTION | {"LOG_LEVEL": "WARN"})["LOG_LEVEL"] == "WARNING"


def test_unknown_log_level_is_refused_without_echoing_the_value() -> None:
    with pytest.raises(ConfigError, match="LOG_LEVEL must be one of") as error:
        load_config({ENV_VAR: "development", "LOG_LEVEL": GOOD_KEY})
    assert GOOD_KEY not in str(error.value)


def test_testing_ignores_the_environment() -> None:
    """Tests must never reach a real database or Telegram, whatever the shell sets."""
    env = PRODUCTION | {ENV_VAR: "testing", "TELEGRAM_BOT_TOKEN": BOT_TOKEN, "LOG_LEVEL": "x"}
    config = load_config(env)
    assert config["TESTING"] is True
    assert config["LOG_LEVEL"] == "INFO"
    assert config["SQLALCHEMY_DATABASE_URI"] == TEST_DATABASE_URL
    assert config["SECRET_KEY"] != GOOD_KEY
    assert config["TELEGRAM_BOT_TOKEN"] is None


@pytest.mark.parametrize("env", list(Environment))
def test_every_environment_defines_the_same_core_settings(env: Environment) -> None:
    config = load_config(PRODUCTION | {ENV_VAR: env})
    core = {
        ENV_VAR,
        "SECRET_KEY",
        "SQLALCHEMY_DATABASE_URI",
        "SESSION_COOKIE_SAMESITE",
        "LOG_LEVEL",
    }
    assert core | set(OPTIONAL_SETTINGS) <= config.keys()
    assert config[ENV_VAR] == env


@pytest.fixture(scope="session")
def session_app() -> Flask:
    return create_app()


def test_tests_run_in_the_testing_environment(session_app: Flask) -> None:
    """Regression: the pin used to be a function-scoped fixture, which session- and
    module-scoped fixtures ran before — they got the shell's or `.env`'s environment."""
    assert session_app.config[ENV_VAR] == "testing"
    assert create_app().config[ENV_VAR] == "testing"


def test_testing_ignores_flask_debug(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression: Flask copies FLASK_DEBUG (set in `.env.example`) into DEBUG, so local runs
    tested a debug app while CI tested a normal one."""
    monkeypatch.setenv("FLASK_DEBUG", "1")
    assert not create_app().debug


def test_overrides_are_applied_after_the_environment() -> None:
    assert create_app({"SECRET_KEY": OVERRIDE_KEY}).config["SECRET_KEY"] == OVERRIDE_KEY


# --- database URLs --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "uri"),
    [
        ("postgres://u@h/db", "postgresql+psycopg://u@h/db"),
        ("postgresql://u@h/db?sslmode=require", "postgresql+psycopg://u@h/db?sslmode=require"),
        ("postgresql+psycopg://u@h/db", "postgresql+psycopg://u@h/db"),
        ("sqlite:///luyska.db", "sqlite:///luyska.db"),
        ("sqlite://", "sqlite://"),
    ],
)
def test_database_uri_uses_psycopg3(url: str, uri: str) -> None:
    assert database_uri(url) == uri


# --- .env -----------------------------------------------------------------------------------


def test_env_example_is_a_working_development_config() -> None:
    config = load_config(example_env())
    assert config[ENV_VAR] == "development"
    assert example_env()["DATABASE_URL"] == DEV_DATABASE_URL  # the two change together


def test_env_example_values_are_refused_in_production() -> None:
    with pytest.raises(ConfigError) as error:
        load_config(example_env() | {ENV_VAR: ""})
    message = str(error.value)
    assert "not an example" in message
    assert "PostgreSQL" in message
    assert "FLASK_DEBUG" in message


def write_env(path: Path, values: dict[str, str]) -> None:
    lines = [f"{key}={value}\n" for key, value in values.items()]
    path.write_text("".join(lines), encoding="utf-8", newline="\n")


def test_flask_cli_reads_dotenv(tmp_path: Path, flask_cli: FlaskCli) -> None:
    """End to end: production starts only because `.env` in the working directory supplies
    its settings; with an empty `.env` the same command is refused. Empty files in the working
    directory stop Flask's search of parent folders, so stray files there cannot interfere."""
    (tmp_path / ".flaskenv").touch()
    (tmp_path / ".env").touch()
    refused = flask_cli(tmp_path, "--app", "luyska", "routes")
    assert refused.returncode != 0
    assert "SECRET_KEY is not set" in refused.stderr

    write_env(tmp_path / ".env", PRODUCTION)
    started = flask_cli(tmp_path, "--app", "luyska", "routes")
    assert started.returncode == 0, started.stderr
    assert "/healthz" in started.stdout


def test_flaskenv_holds_only_public_settings() -> None:
    """`.flaskenv` is committed: no secret may ever be added to it."""
    assert dotenv_values(ROOT / ".flaskenv") == {"FLASK_APP": "luyska", ENV_VAR: "development"}


def test_fresh_clone_runs_the_cli_in_development(tmp_path: Path, flask_cli: FlaskCli) -> None:
    """Without `.env` (fresh clone), the committed `.flaskenv` selects development, so
    `flask routes` works with neither `--app` nor any setting, and `flask --help` (what the
    `luyska` script points to) lists the app's own commands."""
    (tmp_path / ".flaskenv").write_bytes((ROOT / ".flaskenv").read_bytes())
    (tmp_path / ".env").touch()
    result = flask_cli(tmp_path, "routes")
    assert result.returncode == 0, result.stderr
    assert "/healthz" in result.stdout
    result = flask_cli(tmp_path, "--help")
    assert (result.returncode, "seed-addresses" in result.stdout) == (0, True), result.stderr


# --- server entry point ---------------------------------------------------------------------


@pytest.mark.parametrize("env", ["development", "testing"])
def test_production_app_refuses_other_environments(
    env: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A server with a wrong LUYSKA_ENV stops instead of running on a public key."""
    for key, value in (PRODUCTION | {ENV_VAR: env}).items():
        monkeypatch.setenv(key, value)
    with pytest.raises(ConfigError, match="production only"):
        production_app()


@pytest.mark.parametrize("env", ["production", ""])
def test_production_app_builds_production(env: str, monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in (PRODUCTION | {ENV_VAR: env}).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    app = production_app()
    assert app.config[ENV_VAR] == "production"
    assert app.config["SESSION_COOKIE_SECURE"] is True
