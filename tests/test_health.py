"""Liveness check (LUY-002): `GET /healthz` → 200 JSON `{status, version}`."""

import tomllib
from importlib.metadata import version
from pathlib import Path

import pytest
from flask.testing import FlaskClient

import luyska.version
from luyska import create_app
from luyska.version import UNKNOWN, VERSION, installed_version

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client() -> FlaskClient:
    return create_app({"TESTING": True}).test_client()


def test_healthz_reports_status_and_version(client: FlaskClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.get_json() == {"status": "ok", "version": version("luyska")}


def test_version_comes_from_pyproject_via_metadata() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert VERSION == version("luyska") == pyproject["project"]["version"]


def test_healthz_is_never_cached(client: FlaskClient) -> None:
    assert client.get("/healthz").headers["Cache-Control"] == "no-store"


def test_healthz_answers_head(client: FlaskClient) -> None:
    """Uptime monitors often send HEAD."""
    response = client.head("/healthz")
    assert response.status_code == 200
    assert response.data == b""


def test_healthz_is_read_only(client: FlaskClient) -> None:
    assert client.post("/healthz").status_code == 405


def test_healthz_does_not_open_a_session(client: FlaskClient) -> None:
    """Polled every few seconds: it must not set cookies, which would also defeat caches."""
    assert "Set-Cookie" not in client.get("/healthz").headers


def test_version_is_read_from_package_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pins the source: an editable install keeps metadata and pyproject equal, so the
    comparison above alone would also pass if the code parsed pyproject.toml itself."""
    asked: list[str] = []

    def fake_version(dist: str) -> str:
        asked.append(dist)
        return "9.9.9"

    monkeypatch.setattr(luyska.version, "version", fake_version)
    assert installed_version() == "9.9.9"
    assert asked == ["luyska"]


def test_installed_version_falls_back_when_not_installed() -> None:
    assert installed_version("luyska-no-such-distribution") == UNKNOWN
