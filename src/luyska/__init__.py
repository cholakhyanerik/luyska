"""Luyska («Լույս կա՞») — per-address alerts about power, water and gas outages in Armenia.

One Flask app serves the website, the Telegram webhook and the CLI commands
(`flask --app luyska …`); `create_app()` builds it.
"""

from collections.abc import Mapping
from typing import Any

from flask import Flask

__all__ = ["create_app", "main"]


def create_app(overrides: Mapping[str, Any] | None = None) -> Flask:
    """Build a new app: settings first, then blueprints.

    `overrides` replaces settings (tests pass `{"TESTING": True}`). Every call returns an
    independent app, so tests and workers never share state. Flask's CLI and gunicorn find
    this factory by name: `flask --app luyska run`, `gunicorn 'luyska:create_app()'`.
    """
    app = Flask(__name__)
    if overrides is not None:
        app.config.from_mapping(overrides)
    _register_blueprints(app)
    return app


def _register_blueprints(app: Flask) -> None:
    # Imported here, not at module level: blueprints will import models and extensions, which
    # must not run while this package is still initialising (circular import).
    from luyska.health import bp as health
    from luyska.web import bp as web

    for blueprint in (health, web):
        app.register_blueprint(blueprint)


def main() -> None:
    """Console script `luyska`: the app itself runs through the Flask CLI."""
    print("Luyska: start the site with `uv run flask --app luyska run`.")
    print("All commands: `uv run flask --app luyska --help`.")
