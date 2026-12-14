"""Settings per environment, read from environment variables each time an app is built.

`LUYSKA_ENV` picks the environment: `development`, `testing` or `production`. Unset means
production, so a server that misses the variable fails closed instead of running with a
development key (D-023). Production reads only real environment variables (Cloudflare secrets)
and refuses to start while a required one is missing or unsafe.

Locally, every `flask` command first reads `.env` and `.flaskenv` (python-dotenv, a dev
dependency; variables already set in the shell win); the committed `.flaskenv` selects
development. Servers run `luyska.wsgi:production_app()`, which refuses any other environment.
`testing` ignores the environment apart from `LUYSKA_ENV`, so tests never reach a real
database or service.
"""

import re
from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Any, Final

ENV_VAR: Final = "LUYSKA_ENV"


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    PRODUCTION = "production"


DEFAULT_ENVIRONMENT: Final = Environment.PRODUCTION

MIN_SECRET_KEY_LENGTH: Final = 32
MIN_SECRET_KEY_DISTINCT: Final = 8  # rejects "aaaa…"; secrets.token_hex(32) has about 16
# Public, deliberately insecure keys from this repository; production refuses each by name.
DEV_SECRET_KEY: Final = "dev-only-insecure-key"  # noqa: S105
TEST_SECRET_KEY: Final = "test-only-insecure-key"  # noqa: S105
PLACEHOLDER_SECRET_KEY: Final = "change-me-to-a-long-random-string"  # noqa: S105 (.env.example)
PUBLIC_SECRET_KEYS: Final = frozenset({DEV_SECRET_KEY, TEST_SECRET_KEY, PLACEHOLDER_SECRET_KEY})
DEV_DATABASE_URL: Final = "sqlite:///luyska.db"
TEST_DATABASE_URL: Final = "sqlite://"  # in memory
POSTGRES_SCHEME: Final = "postgresql+psycopg://"  # psycopg 3; bare postgresql:// means psycopg2
GENERATE_KEY_HINT: Final = 'python -c "import secrets; print(secrets.token_hex(32))"'
LOG_LEVELS: Final = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
LOG_LEVEL_ALIASES: Final[Mapping[str, str]] = {"WARN": "WARNING"}  # spelling of many tools
DEFAULT_LOG_LEVEL: Final = "INFO"
LOG_LEVEL_PROBLEM: Final = f"LOG_LEVEL must be one of: {', '.join(LOG_LEVELS)} (or unset)."

# Optional until the feature that needs one lands; empty values become None.
OPTIONAL_SETTINGS: Final = (
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_WEBHOOK_SECRET",
    "SMTP_URL",
    "SENTRY_DSN",
)

COOKIES: Final[Mapping[str, Any]] = {
    "SESSION_COOKIE_HTTPONLY": True,
    "SESSION_COOKIE_SAMESITE": "Lax",
}
# Production: SQL errors (logged with their traceback) never quote bound parameters, which
# hold emails and Telegram ids.
PRODUCTION_ENGINE_OPTIONS: Final[Mapping[str, Any]] = {"hide_parameters": True}

_BARE_POSTGRES = re.compile(r"^postgres(?:ql)?://")
_FLASK_DEBUG_OFF: Final = frozenset({"0", "false", "no"})  # as flask.helpers.get_debug_flag


class ConfigError(RuntimeError):
    """The environment cannot run the app. The message lists every problem, never a value."""


def load_config(environ: Mapping[str, str]) -> dict[str, Any]:
    """Settings for the environment `environ` selects; raises `ConfigError` when unusable."""
    return _BUILDERS[environment(environ)](environ)


def environment(environ: Mapping[str, str]) -> Environment:
    raw = environ.get(ENV_VAR, "").strip().lower()
    if not raw:
        return DEFAULT_ENVIRONMENT
    try:
        return Environment(raw)
    except ValueError:  # no echo of the value: a secret pasted under the wrong name would leak
        allowed = ", ".join(Environment)
        raise ConfigError(f"{ENV_VAR} must be one of: {allowed} (or unset).") from None


def database_uri(url: str) -> str:
    """SQLAlchemy URI for `url`: bare `postgres://` / `postgresql://` get the psycopg 3 driver
    (hosting providers hand out bare URLs; SQLAlchemy would pick the absent psycopg2)."""
    return _BARE_POSTGRES.sub(POSTGRES_SCHEME, url, count=1)


def _value(environ: Mapping[str, str], name: str) -> str | None:
    return environ.get(name, "").strip() or None


def _optional(environ: Mapping[str, str]) -> dict[str, str | None]:
    return {name: _value(environ, name) for name in OPTIONAL_SETTINGS}


def _log_level(environ: Mapping[str, str]) -> str | None:
    """`LOG_LEVEL` in upper case (default INFO), or None when it names no level."""
    level = (_value(environ, "LOG_LEVEL") or DEFAULT_LOG_LEVEL).upper()
    level = LOG_LEVEL_ALIASES.get(level, level)
    return level if level in LOG_LEVELS else None


def _flask_debug(environ: Mapping[str, str]) -> bool:
    raw = environ.get("FLASK_DEBUG", "")
    return bool(raw) and raw.lower() not in _FLASK_DEBUG_OFF


def _development(environ: Mapping[str, str]) -> dict[str, Any]:
    log_level = _log_level(environ)
    if log_level is None:
        raise ConfigError(LOG_LEVEL_PROBLEM)
    return {
        ENV_VAR: Environment.DEVELOPMENT.value,
        **COOKIES,
        "LOG_LEVEL": log_level,
        "SECRET_KEY": _value(environ, "SECRET_KEY") or DEV_SECRET_KEY,
        "SQLALCHEMY_DATABASE_URI": database_uri(
            _value(environ, "DATABASE_URL") or DEV_DATABASE_URL
        ),
        **_optional(environ),
    }


def _testing(environ: Mapping[str, str]) -> dict[str, Any]:
    return {
        ENV_VAR: Environment.TESTING.value,
        **COOKIES,
        "TESTING": True,
        "DEBUG": False,  # Flask would take FLASK_DEBUG from the shell or `.env`
        "LOG_LEVEL": DEFAULT_LOG_LEVEL,
        "SECRET_KEY": TEST_SECRET_KEY,
        "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URL,
        **dict.fromkeys(OPTIONAL_SETTINGS),
    }


def _production(environ: Mapping[str, str]) -> dict[str, Any]:
    problems: list[str] = []
    secret_key = _value(environ, "SECRET_KEY")
    if secret_key is None:
        problems.append(f"SECRET_KEY is not set (generate one: {GENERATE_KEY_HINT}).")
    elif (
        secret_key in PUBLIC_SECRET_KEYS
        or len(secret_key) < MIN_SECRET_KEY_LENGTH
        or len(set(secret_key)) < MIN_SECRET_KEY_DISTINCT
    ):
        problems.append(
            f"SECRET_KEY must be a random string of at least {MIN_SECRET_KEY_LENGTH} characters, "
            f"not an example or development value (generate one: {GENERATE_KEY_HINT})."
        )
    database_url = _value(environ, "DATABASE_URL")
    uri = database_uri(database_url) if database_url else None
    if uri is None:
        problems.append("DATABASE_URL is not set.")
    elif not uri.startswith(POSTGRES_SCHEME):
        problems.append(
            "DATABASE_URL must be a PostgreSQL URL for psycopg 3 (postgres://, postgresql:// or "
            "postgresql+psycopg://): the container disk is wiped on every restart."
        )
    if _flask_debug(environ):
        problems.append("FLASK_DEBUG must be unset or 0: the debugger runs any code it is sent.")
    log_level = _log_level(environ)
    if log_level is None:
        problems.append(LOG_LEVEL_PROBLEM)
    if problems:
        raise ConfigError(
            f"Cannot start in production ({ENV_VAR} unset or 'production'):\n- "
            + "\n- ".join(problems)
            + f"\nFor local work set {ENV_VAR}=development (cp .env.example .env)."
        )
    return {
        ENV_VAR: Environment.PRODUCTION.value,
        **COOKIES,
        "DEBUG": False,
        "TESTING": False,
        "SECRET_KEY": secret_key,
        "SQLALCHEMY_DATABASE_URI": uri,
        "SQLALCHEMY_ENGINE_OPTIONS": dict(PRODUCTION_ENGINE_OPTIONS),
        "SESSION_COOKIE_SECURE": True,
        "LOG_LEVEL": log_level,
        **_optional(environ),
    }


_BUILDERS: Final[Mapping[Environment, Callable[[Mapping[str, str]], dict[str, Any]]]] = {
    Environment.DEVELOPMENT: _development,
    Environment.TESTING: _testing,
    Environment.PRODUCTION: _production,
}
