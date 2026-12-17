"""Luyska («Լույս կա՞») — per-address alerts about power, water and gas outages in Armenia.

One Flask app serves the website, the Telegram webhook and the CLI commands
(`flask --app luyska …`); `create_app()` builds it.
"""

import os
from collections.abc import Mapping
from typing import Any

from flask import Flask

from luyska.config import load_config
from luyska.extensions import db, migrate
from luyska.logs import configure_logging, init_request_log, remove_library_handlers

__all__ = ["create_app", "main"]


def create_app(overrides: Mapping[str, Any] | None = None) -> Flask:
    """Build a new app: settings, then extensions (database, migrations), then blueprints and
    CLI commands.

    Settings come from the environment variables at call time (`luyska.config`: `LUYSKA_ENV`
    picks development, testing or production; production refuses to start with a missing or
    unsafe `SECRET_KEY` / `DATABASE_URL` and raises `ConfigError`). `overrides` is applied
    last (tests pass `{"TESTING": True}`). Every call returns an independent app, so tests and
    workers never share state — apart from logging, which is process-wide (`luyska.logs`:
    stderr at `LOG_LEVEL`; servers switch it to stdout), set up before anything logs. Flask's
    CLI finds this factory by name (`flask --app luyska run`); servers use
    `gunicorn 'luyska.wsgi:production_app()'`, which allows production only.
    """
    app = Flask(__name__)
    app.config.from_mapping(load_config(os.environ))
    if overrides is not None:
        app.config.from_mapping(overrides)
    configure_logging(app.config["LOG_LEVEL"])  # before `app.logger`: Flask adds no 2nd handler
    init_request_log(app)  # first hook, so it sees the final status
    db.init_app(app)  # after the overrides: tests may point it at another database
    migrate.init_app(app, db)
    _import_models()
    _register_blueprints(app)
    _register_commands(app)
    remove_library_handlers()  # after the imports that may attach them (pyTelegramBotAPI)
    return app


def _import_models() -> None:
    # Registers every table on `db.metadata`: migrations and `create_all()` see the schema only
    # through it. Imported here for the same reason as the blueprints below.
    import luyska.models  # noqa: F401


def _register_blueprints(app: Flask) -> None:
    # Imported here, not at module level: blueprints will import models and extensions, which
    # must not run while this package is still initialising (circular import).
    from luyska.health import bp as health
    from luyska.web import bp as web

    for blueprint in (health, web):
        app.register_blueprint(blueprint)


def _register_commands(app: Flask) -> None:
    from luyska.cli import register_commands  # here for the same reason as the blueprints

    register_commands(app)


def main() -> None:
    """Console script `luyska`: the app itself runs through the Flask CLI."""
    print("Luyska: start the site with `uv run flask --app luyska run`.")
    print("Local secrets go in `.env` (copy `.env.example`); `.flaskenv` selects development.")
    print("All commands: `uv run flask --help`.")
