"""Liveness check `GET /healthz` for the container healthcheck, the Worker and uptime monitors.

Own blueprint without a URL prefix: the site's language prefixes (`/hy`, `/ru`, `/en`) never
apply here, and the path stays stable for every caller (rule 4). Liveness only — it touches no
database or network, so an outage of Postgres or ENA never makes the platform restart a
healthy process.
"""

from typing import Any, Final

from flask import Blueprint

from luyska.version import VERSION

bp = Blueprint("health", __name__)

NO_STORE: Final = {"Cache-Control": "no-store"}  # no edge or browser may serve a stale answer


@bp.get("/healthz")
def healthz() -> tuple[dict[str, Any], int, dict[str, str]]:
    return {"status": "ok", "version": VERSION}, 200, NO_STORE
