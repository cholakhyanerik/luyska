"""App factory (LUY-001): `create_app()` builds independent apps with blueprints registered."""

import sys
from importlib.metadata import entry_points

import pytest
from flask import Flask
from flask.cli import ScriptInfo

import luyska
from luyska import create_app


def test_create_app_applies_config_and_registers_blueprints() -> None:
    app = create_app({"TESTING": True})
    assert isinstance(app, Flask)
    assert app.testing
    assert {"health", "web"} <= app.blueprints.keys()


def test_each_call_builds_an_independent_app() -> None:
    first, second = create_app(), create_app()
    assert first is not second
    first.config["ONLY_HERE"] = True
    assert "ONLY_HERE" not in second.config


def test_flask_cli_finds_the_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    """`flask --app luyska run` loads the app through the same lookup."""
    monkeypatch.setattr(sys, "path", list(sys.path))  # ScriptInfo prepends the cwd
    app = ScriptInfo(app_import_path="luyska").load_app()
    assert isinstance(app, Flask)
    assert app.import_name == "luyska"
    assert "web" in app.blueprints


def test_app_serves_requests() -> None:
    assert create_app().test_client().get("/no-such-page").status_code == 404


def test_console_script_still_works(capsys: pytest.CaptureFixture[str]) -> None:
    (script,) = entry_points(group="console_scripts", name="luyska")
    assert script.load() is luyska.main
    luyska.main()
    out = capsys.readouterr().out
    assert "flask --app luyska run" in out
    assert "`uv run flask --help`" in out  # `--app` before `--help` skips `.flaskenv`
