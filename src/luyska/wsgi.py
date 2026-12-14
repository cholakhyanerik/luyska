"""Server entry point: `gunicorn 'luyska.wsgi:production_app()'` (Docker image, LUY-065).

`create_app()` serves every environment; a server must never run development or testing,
whose keys are public constants in this repository (forged sessions, no Secure cookies).
`production_app()` refuses to build anything but production, so one wrong `LUYSKA_ENV` stops
the container instead of silently dropping every production check (D-023).
"""

import os

from flask import Flask

from luyska import create_app  # entry point: luyska/__init__.py never imports this module
from luyska.config import ENV_VAR, ConfigError, Environment, environment


def production_app() -> Flask:
    """The production app; raises `ConfigError` when `LUYSKA_ENV` selects anything else."""
    if environment(os.environ) is not Environment.PRODUCTION:
        raise ConfigError(
            f"Servers run production only: unset {ENV_VAR} or set it to 'production'. "
            "For local work use `flask --app luyska run`."
        )
    return create_app()
