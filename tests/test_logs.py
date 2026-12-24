"""Logging (LUY-005): request lines, `/healthz` at DEBUG, no personal data or secrets, no
forged lines. Servers log to stdout, everything else (CLI, dev server, tests) to stderr.

Output is read from `capsys`, the path production takes: pytest's own log capture (`caplog`)
sees records before the redacting formatter.
"""

import io
import json
import logging
import os
import re
import string
import subprocess
import sys
import time

import pytest
import sqlalchemy as sa
from flask import Flask

from luyska import create_app
from luyska.config import ENV_VAR
from luyska.extensions import db
from luyska.logs import (
    CONTINUATION,
    HANDLER_NAME,
    MAX_PATH_LENGTH,
    MAX_RECORD_LENGTH,
    QUIET_LOGGERS,
    ConsoleHandler,
    configure_logging,
    drop_dev_server_request_line,
    escape_controls,
    redact,
    remove_library_handlers,
    server_details,
)
from luyska.version import VERSION
from luyska.wsgi import production_app

# Assembled at runtime: fake values only, never real secrets (see tests/test_hooks.py).
SECRET_KEY = string.ascii_letters[:48]
DB_PASSWORD = "pw-" + "not-real-1234"
PG_URL = "postgresql://luyska:" + DB_PASSWORD + "@db.example.invalid/luyska"
BOT_TOKEN = "123456789:" + "AAbbCCdd_-" * 3 + "eeFFg"  # Telegram shape: id, 35 characters
EMAIL = "anush.petrosyan@example.com"
TELEGRAM_ID = "987654321"
RLO = chr(0x202E)  # right-to-left override: reverses the text that follows on screen
FORGED = "2026-12-14T10:00:00.000Z INFO luyska.request: GET /admin 200 1.0ms"
TERMINAL = "\x1b]0;pwned\x07\x1b[2J"  # set the window title, clear the screen

TIMESTAMP = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z"
REQUEST_LINE = re.compile(rf"^{TIMESTAMP} INFO luyska\.request: GET /no-such-page 404 \d+\.\dms$")


def console() -> ConsoleHandler:
    (handler,) = [h for h in logging.getLogger().handlers if h.get_name() == HANDLER_NAME]
    assert isinstance(handler, ConsoleHandler)
    return handler


@pytest.fixture(autouse=True)
def console_handler() -> None:
    """The console handler exists from here on; `tests/conftest.py` puts back what a test
    changes about it and about the levels."""
    create_app()


@pytest.fixture
def app() -> Flask:
    """A fresh testing app with failing routes; exceptions become 500s as in production."""
    application = create_app({"PROPAGATE_EXCEPTIONS": False})

    @application.get("/boom")
    def boom() -> str:
        raise RuntimeError(f"chat {BOT_TOKEN}: Key (email)=({EMAIL}) already exists.")

    @application.get("/forge")
    def forge() -> str:
        raise ValueError(f"x\n{FORGED}{TERMINAL}")

    return application


def log_lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return capsys.readouterr().err.splitlines()


# --- request lines --------------------------------------------------------------------------


def test_request_line_has_method_path_status_and_duration(
    app: Flask, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    app.test_client().get("/no-such-page")
    (line,) = log_lines(capsys)
    assert REQUEST_LINE.match(line), line


def test_query_string_is_never_logged(app: Flask, capsys: pytest.CaptureFixture[str]) -> None:
    """Query strings carry addresses, emails, ids and tokens (search, magic links)."""
    capsys.readouterr()
    app.test_client().get(f"/no-such-page?email={EMAIL}&telegram_id={TELEGRAM_ID}&token=x")
    (line,) = log_lines(capsys)
    assert REQUEST_LINE.match(line), line


def test_healthz_logs_at_debug_only(
    app: Flask, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    client = app.test_client()
    capsys.readouterr()
    client.get("/healthz")
    assert log_lines(capsys) == [], "healthchecks poll it every few seconds"

    with caplog.at_level(logging.DEBUG, logger="luyska.request"):
        client.get("/healthz")
        client.get("/no-such-page")
    assert [(r.levelname, r.getMessage().split()[:3]) for r in caplog.records] == [
        ("DEBUG", ["GET", "/healthz", "200"]),
        ("INFO", ["GET", "/no-such-page", "404"]),
    ]


def test_email_in_a_path_is_masked(app: Flask, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    app.test_client().get(f"/unsubscribe/{EMAIL}")
    (line,) = log_lines(capsys)
    assert "GET /unsubscribe/<email> 404" in line
    assert EMAIL not in line


def test_paths_are_masked_before_they_are_cut(
    app: Flask, capsys: pytest.CaptureFixture[str]
) -> None:
    """Regression (review): cut first, an email at the limit lost its domain and escaped the
    pattern (`…/anush.petrosy…`)."""
    client = app.test_client()
    capsys.readouterr()
    client.get(f"/u/{'x' * 183}/{EMAIL}")
    client.get(f"/bot{BOT_TOKEN}/{'y' * MAX_PATH_LENGTH}")
    first, second = log_lines(capsys)
    assert first.endswith("/<email> 404 " + first.rsplit(" ", 1)[1])
    assert "<bot-token>" in second
    assert "anush" not in first + second
    assert "AAbb" not in first + second


def test_long_paths_are_cut(app: Flask, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    app.test_client().get("/" + "a" * 5000)
    (line,) = log_lines(capsys)
    assert f" /{'a' * (MAX_PATH_LENGTH - 1)}… 404 " in line


def test_control_characters_cannot_forge_log_lines(
    app: Flask, capsys: pytest.CaptureFixture[str]
) -> None:
    """A decoded `%0A` in the path would start a fake line; ESC sequences would drive the
    terminal of whoever reads the log."""
    capsys.readouterr()
    app.test_client().get("/x%0A2026-01-01T00:00:00.000Z%20ERROR%20forged%1B]0;title%07")
    (line,) = log_lines(capsys)
    assert "/x%0A2026-01-01T00:00:00.000Z%20ERROR%20forged\\x1b]0;title\\x07 404" in line


def test_paths_split_into_unambiguous_fields(
    app: Flask, capsys: pytest.CaptureFixture[str]
) -> None:
    """Spaces would let a path pose as status and duration; bidi controls reorder text."""
    capsys.readouterr()
    app.test_client().get("/admin%20200%C2%A00.1ms%E2%80%83/%E2%80%AEtxt")
    (line,) = log_lines(capsys)
    fields = line.split()
    assert len(fields) == 7, line
    assert fields[4:6] == ["/admin%20200%C2%A00.1ms%E2%80%83/\\u202etxt", "404"]


def test_errors_log_a_redacted_traceback_and_the_request_line(
    app: Flask, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert app.test_client().get("/boom").status_code == 500
    err = capsys.readouterr().err
    assert " ERROR luyska: Exception on /boom [GET]" in err
    assert f"{CONTINUATION}Traceback (most recent call last)" in err
    assert "RuntimeError: chat <bot-token>: Key (email)=(…) already exists." in err
    assert EMAIL not in err
    assert BOT_TOKEN not in err
    assert re.search(r" INFO luyska\.request: GET /boom 500 \d+\.\dms$", err, re.MULTILINE)


def test_exception_text_cannot_forge_log_lines(
    app: Flask, capsys: pytest.CaptureFixture[str]
) -> None:
    """Regression (audit): traceback text was only redacted, so an exception message holding
    user input could print a fake record and raw terminal escapes."""
    capsys.readouterr()
    app.test_client().get("/forge")
    lines = log_lines(capsys)
    records = [line for line in lines if not line.startswith(CONTINUATION[1:])]
    assert [line.split(" ", 2)[1:] for line in records] == [
        ["ERROR", "luyska: Exception on /forge [GET]"],
        ["INFO", records[1].split(" ", 2)[2]],
    ]
    assert records[1].split()[3:6] == ["GET", "/forge", "500"]
    assert all(re.match(TIMESTAMP, line) for line in records)
    assert any(line == f"{CONTINUATION[1:]}{FORGED}\\x1b]0;pwned\\x07\\x1b[2J" for line in lines)
    assert "\x1b" not in "".join(lines)
    assert "\x07" not in "".join(lines)


def test_a_crash_that_flask_lets_through_still_logs_the_request(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Regression (review): in debug mode (here: testing) the exception leaves Flask, no hook
    runs, and the dev server's own line is filtered out."""
    application = create_app()

    @application.get("/crash")
    def crash() -> str:
        raise RuntimeError("crash")

    capsys.readouterr()
    with pytest.raises(RuntimeError):
        application.test_client().get(f"/crash?email={EMAIL}")
    (line,) = log_lines(capsys)
    assert re.search(r" INFO luyska\.request: GET /crash 500 \d+\.\dms$", line), line


# --- setup ----------------------------------------------------------------------------------


def test_one_console_handler_however_many_apps() -> None:
    create_app()
    create_app()
    names = [h.get_name() for h in logging.getLogger().handlers]
    assert names.count(HANDLER_NAME) == 1
    assert logging.getLogger("werkzeug").filters.count(drop_dev_server_request_line) == 1


def test_servers_log_to_stdout_everything_else_to_stderr(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Command output on stdout (`flask db upgrade --sql`) must stay clean."""
    capsys.readouterr()
    configure_logging("INFO")
    logging.getLogger("luyska.tests").info("to stderr")
    configure_logging("INFO", stream="stdout")
    logging.getLogger("luyska.tests").info("to stdout")
    out, err = capsys.readouterr()
    assert out.endswith("INFO luyska.tests: to stdout\n")
    assert err.endswith("INFO luyska.tests: to stderr\n")


def test_log_level_comes_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(ENV_VAR, "development")
    monkeypatch.setenv("LOG_LEVEL", "warning")
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    app = create_app()
    assert app.config["LOG_LEVEL"] == "WARNING"
    assert logging.getLogger().level == logging.WARNING
    capsys.readouterr()
    app.test_client().get("/no-such-page")
    assert log_lines(capsys) == []


def test_log_level_wins_over_debug_mode(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Regression (review): Flask sets a debug app's logger to DEBUG the first time
    `app.logger` is used, so the level depended on whether anything had logged yet."""
    monkeypatch.setenv(ENV_VAR, "development")
    monkeypatch.setenv("FLASK_DEBUG", "1")
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    app = create_app()
    assert app.debug
    app.logger.debug("touches app.logger")
    assert logging.getLogger("luyska").level == logging.INFO
    capsys.readouterr()
    app.test_client().get("/healthz")
    assert log_lines(capsys) == []


@pytest.mark.parametrize(("level", "floor"), [("DEBUG", "WARNING"), ("ERROR", "ERROR")])
def test_url_logging_libraries_stay_quiet(
    level: str, floor: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """httpx logs each URL at INFO; a Telegram API URL holds the bot token."""
    configure_logging(level)
    for name in QUIET_LOGGERS:
        assert logging.getLogger(name).getEffectiveLevel() == logging.getLevelName(floor)
    capsys.readouterr()
    logging.getLogger("httpx").info("HTTP Request: POST https://api.telegram.org/bot%s/x", "t")
    assert log_lines(capsys) == []


def test_dev_server_request_lines_are_dropped(capsys: pytest.CaptureFixture[str]) -> None:
    """`flask run` logs each request with the client IP and query string; the app's own line
    replaces it. The dev server's banner and its error lines stay."""
    configure_logging("INFO")
    werkzeug = logging.getLogger("werkzeug")
    capsys.readouterr()
    werkzeug.info('127.0.0.1 - - [14/Dec/2026 20:01:29] "GET /x?email=%s HTTP/1.1" 200 -', EMAIL)
    werkzeug.info(" * Running on http://127.0.0.1:5000")
    werkzeug.error("127.0.0.1 - - [14/Dec/2026 20:01:29] code 400, message Bad request syntax")
    lines = log_lines(capsys)
    assert [line.split(": ", 1)[1] for line in lines] == [
        " * Running on http://127.0.0.1:5000",
        "127.0.0.1 - - [14/Dec/2026 20:01:29] code 400, message Bad request syntax",
    ]


def test_foreign_console_handlers_on_the_root_logger_are_removed() -> None:
    """Regression (audit): `basicConfig()` (run by a module-level `logging.warning()` before
    the app) printed every record a second time, unmasked."""
    root = logging.getLogger()
    foreign = logging.StreamHandler(io.StringIO())
    root.addHandler(foreign)
    try:
        configure_logging("INFO")
        assert foreign not in root.handlers
    finally:
        root.removeHandler(foreign)


def test_library_handlers_are_removed() -> None:
    """Regression (audit): pyTelegramBotAPI prints its records raw to stderr itself."""
    library = logging.getLogger("luyska_tests.library")
    private = logging.getLogger("luyska_tests.private")  # does not propagate: keeps its own
    private.propagate = False
    library.addHandler(library_handler := logging.StreamHandler(io.StringIO()))
    private.addHandler(private_handler := logging.StreamHandler(io.StringIO()))
    try:
        remove_library_handlers()
        assert library.handlers == []
        assert private.handlers == [private_handler]
    finally:
        library.removeHandler(library_handler)
        private.removeHandler(private_handler)
        private.propagate = True


FRESH_PROCESS = """
import json, logging
import telebot  # attaches a raw stderr handler to its logger at import, like the bot will
logging.warning("before the app")  # runs basicConfig(): a raw stderr handler on root
from luyska import create_app
app = create_app()
app.logger.info("Flask adds its own handler here unless one is found")
print(json.dumps({
    "root": [type(h).__name__ for h in logging.getLogger().handlers],
    "app": len(app.logger.handlers),
    "telebot": len(logging.getLogger("TeleBot").handlers),
}))
"""


def test_a_fresh_process_logs_through_the_console_handler_only() -> None:
    """In-process tests cannot see this: pytest's own handler on the root logger hides a
    missing one from Flask, and earlier tests already set logging up."""
    env = {k: v for k, v in os.environ.items() if k not in {"LOG_LEVEL", "FLASK_DEBUG"}}
    result = subprocess.run(
        [sys.executable, "-c", FRESH_PROCESS],
        env=env | {ENV_VAR: "testing"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.splitlines()[-1]) == {
        "root": ["ConsoleHandler"],
        "app": 0,
        "telebot": 0,
    }


def test_production_logs_to_stdout_with_version_and_environment_but_no_settings(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Never `app.config` or environment variables: only the version and environment name.
    At DEBUG, so a secret logged at any level would show."""
    settings = {ENV_VAR: "production", "SECRET_KEY": SECRET_KEY, "DATABASE_URL": PG_URL}
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    capsys.readouterr()
    app = production_app()
    app.test_client().get("/healthz")
    out, err = capsys.readouterr()
    assert f" INFO luyska.wsgi: Luyska {VERSION} started (environment: production)" in out
    assert re.search(r" DEBUG luyska\.request: GET /healthz 200 ", out), "DEBUG was on"
    for secret in (SECRET_KEY, DB_PASSWORD, BOT_TOKEN, "db.example.invalid"):
        assert secret not in out + err
        assert secret not in caplog.text


@pytest.mark.parametrize(("env", "hidden"), [("production", True), ("development", False)])
def test_sql_errors_quote_no_parameters_in_production(
    env: str, hidden: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed INSERT is logged with its traceback; in production it must not carry the
    user's email or Telegram id. Development keeps them, for local debugging."""
    for key, value in {ENV_VAR: env, "SECRET_KEY": SECRET_KEY, "DATABASE_URL": PG_URL}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://"})
    statement = sa.text("INSERT INTO no_such_table VALUES (:email, :telegram_id)")
    with app.app_context(), pytest.raises(sa.exc.OperationalError) as error:
        db.session.execute(statement, {"email": EMAIL, "telegram_id": TELEGRAM_ID})
    assert (EMAIL in str(error.value)) is not hidden
    assert (TELEGRAM_ID in str(error.value)) is not hidden


def test_a_broken_log_call_does_not_print_its_arguments(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Regression (audit): the stdlib reports a failed record with its message and arguments,
    unmasked, on stderr. (Called on the handler directly: pytest's own handler would fail the
    test on the bad record first.)"""
    record = logging.LogRecord(
        "luyska.tests", logging.INFO, "x.py", 7, "user %s %s", (EMAIL,), None
    )
    capsys.readouterr()
    console().handle(record)
    err = capsys.readouterr().err
    assert err == "Logging error (TypeError) in luyska.tests at x.py:7; the record was dropped.\n"


def test_lone_surrogates_are_printed_as_escapes(capsys: pytest.CaptureFixture[str]) -> None:
    """A JSON body can decode to a lone surrogate, which stdout cannot encode."""
    capsys.readouterr()
    logging.getLogger("luyska.tests").warning("value %s", "a" + chr(0xD800) + "b")
    assert log_lines(capsys)[-1].endswith("value a\\ud800b")


# --- redaction ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"sent to {EMAIL}", "sent to <email>"),
        # credentials outside `user:password@` (LUY-143, security audit)
        (f"postgresql://db/x?sslpassword={DB_PASSWORD}&a=1", "postgresql://db/x?sslpassword=…"),
        (f"conninfo = 'user=u password={DB_PASSWORD}'", "conninfo = 'user=u password=…"),
        (f"password={DB_PASSWORD}&\"'{DB_PASSWORD} host=db", "password=… host=db"),
        (rf"password='{DB_PASSWORD} it\'s' host=db", "password=… host=db"),
        (f"password='{DB_PASSWORD} never closed", "password=…"),
        (f"oauth_client_secret={DB_PASSWORD} host=db", "oauth_client_secret=… host=db"),
        ("Ani.P+alerts@mail.example.am, ok", "<email>, ok"),
        (f"mailto:{EMAIL}", "mailto:<email>"),
        ("to session_" + "f" * 56 + ".anush@example.com", "to <email>"),  # long local part
        # every local-part character `normalize_email` accepts is masked with the rest
        ("from o'brien@example.com", "from <email>"),
        ("a!b#c$d&e'f*g?h^i`j{k|l}m~n@example.com x", "<email> x"),
        ("GET /unsubscribe/anna@example.com 404", "GET /unsubscribe/<email> 404"),
        (
            "Could not parse URL 'postgresql+psycopg://luyska:" + DB_PASSWORD + "@db/luyska'",
            "Could not parse URL 'postgresql+psycopg://<userinfo>@db/luyska'",
        ),
        (
            f"POST https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            "POST https://api.telegram.org/bot<bot-token>/sendMessage",
        ),
        (
            f"DETAIL:  Key (telegram_id)=({TELEGRAM_ID}) already exists.\n[SQL: INSERT …]",
            "DETAIL:  Key (telegram_id)=(…) already exists.\n[SQL: INSERT …]",
        ),
        (
            f"Key (lower(email::text))=({EMAIL}) already exists.",
            "Key (lower(email::text))=(…) already exists.",
        ),
        (
            "Key (name)=(Hotel (Yerevan) Plaza 26) already exists.",
            "Key (name)=(…) already exists.",
        ),
        (
            "DETAIL:  Key (lower(btrim(street)), house)=(abovyan, 26) already exists.",
            "DETAIL:  Key (lower(btrim(street)), house)=(…) already exists.",
        ),
        (  # an ending inside the value is not PostgreSQL's: the rest stays masked
            f"Key (name)=(x already exists y) conflicts with key (name)=({TELEGRAM_ID}).",
            "Key (name)=(…)",
        ),
        (
            'Key (user_id)=(42) is not present in table "user".',
            'Key (user_id)=(…) is not present in table "user".',
        ),
        (
            'Key (id)=(5) is still referenced from table "place".',
            'Key (id)=(…) is still referenced from table "place".',
        ),
        ("Key (place_id)=(7)", "Key (place_id)=(…)"),
        (
            f"DETAIL:  Failing row contains (7, {TELEGRAM_ID}, Baghramyan 26, null).",
            "DETAIL:  Failing row contains (…)",
        ),
        (
            'invalid input syntax for type bigint: "9876 54321"\nLINE 1',
            'invalid input syntax for type bigint: "…"\nLINE 1',
        ),
        (
            'invalid input value for enum utility: "electric"',
            'invalid input value for enum utility: "…"',
        ),
        (
            f"CONTEXT:  unnamed portal parameter $1 = '{TELEGRAM_ID}'",
            "CONTEXT:  unnamed portal parameter $1 = '…'",
        ),
        (
            'date/time field value out of range: "2026-13-45"',
            'date/time field value out of range: "…"',
        ),
        (
            f'value "{TELEGRAM_ID}99" is out of range for type integer',
            'value "…" is out of range for type integer',
        ),
        ('malformed array literal: "{Abovyan,26"', 'malformed array literal: "…"'),
        ('DETAIL:  Token "anush" is invalid.', 'DETAIL:  Token "…"'),
        # unchanged: ordinary log lines, numbers, times, Armenian text
        ("GET /hy/yerevan/kentron 200 12.5ms", "GET /hy/yerevan/kentron 200 12.5ms"),
        ("parsed 123456 rows at 10:30:00", "parsed 123456 rows at 10:30:00"),
        ("Բաղրամյան պող. 26, 10:00–16:00", "Բաղրամյան պող. 26, 10:00–16:00"),
    ],
)
def test_redact(text: str, expected: str) -> None:
    assert redact(text) == expected


class FakeDiag:
    """psycopg's `Diagnostic`: PostgreSQL's DETAIL keeps the newlines of a row value."""

    message_detail = (
        "Failing row contains (7, 3, null, ena, hy, Anna Petrosyan\n"
        "Mashtots 21 apt 7, acc 1234567890, draft, 2026-12-15)."
    )
    context = None


class FakePgError(Exception):
    diag = FakeDiag()


def raise_check_violation() -> None:
    """Raises what SQLAlchemy raises for a psycopg CHECK violation: the server's error as
    `orig` and as the cause, its text inside the message."""
    message = 'new row for relation "complaint" violates check constraint'
    error = FakePgError(f"{message}\nDETAIL:  {FakeDiag.message_detail}")
    raise sa.exc.IntegrityError("INSERT INTO complaint …", None, error) from error


def test_multi_line_server_details_are_masked(capsys: pytest.CaptureFixture[str]) -> None:
    """Regression (LUY-011 audit): the row pattern stopped at the first newline, so a complaint
    body's second line reached the log in full (and would reach Sentry, LUY-072)."""
    capsys.readouterr()
    logger = logging.getLogger("luyska.tests")
    try:
        raise_check_violation()
    except sa.exc.IntegrityError as error:
        logger.exception("complaint not stored")
        logger.error("complaint not stored: %s", error)  # in the message, escaped
    output = capsys.readouterr().err
    assert "violates check constraint" in output  # what went wrong stays readable
    assert "(server detail hidden)" in output
    for secret in ("Petrosyan", "Mashtots", "1234567890"):
        assert secret not in output


def test_server_details_walk_the_chain() -> None:
    try:
        raise_check_violation()
    except sa.exc.IntegrityError as error:
        assert server_details(error) == [FakeDiag.message_detail]
    assert server_details(None) == []
    assert server_details(ValueError("no diag")) == []


def test_single_line_server_details_keep_their_wording(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class KeyDiag:
        message_detail = "Key (email)=(anna@example.com) already exists."
        context = None

    class UniqueError(Exception):
        diag = KeyDiag()

    capsys.readouterr()
    try:
        raise UniqueError(f"duplicate key\nDETAIL:  {KeyDiag.message_detail}")
    except UniqueError:
        logging.getLogger("luyska.tests").exception("signup failed")
    output = capsys.readouterr().err
    assert "Key (email)=(…) already exists." in output
    assert "anna" not in output


@pytest.mark.timed
@pytest.mark.parametrize(
    "hostile",
    [
        "a" * 200_000 + "!@",  # the first email pattern rescanned the run from every start
        "!#$&'*" * 40_000 + "@",
        "@" + "a." * 100_000,
        "Key (" * 40_000,
        "Key (a)=(" * 20_000,
        "invalid input syntax for " * 8_000,
        "://" + "a" * 200_000,
        "1" * 200_000 + ":",
        "password='" * 20_000,
        "password='" + "\\" * 200_000,
    ],
)
def test_redaction_runs_in_linear_time(hostile: str) -> None:
    """Regression (audit and review): 200 000 characters took 90 s under the handler lock."""
    started = time.perf_counter()
    redact(hostile)
    assert time.perf_counter() - started < 0.5


def test_huge_records_are_cut(capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    logging.getLogger("luyska.tests").warning("%s", "a" * 500_000 + "!@x")
    (line,) = log_lines(capsys)
    assert len(line) < MAX_RECORD_LENGTH + 20
    assert line.endswith(" … (cut)")


def test_a_secret_at_the_first_cut_is_not_printed_in_part(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Regression (audit): the record is cut before masking to bound the work; when masking
    then shrank it below the limit, half a bot token cut there was printed."""
    emails = f"{EMAIL} " * 2_200  # masked, they shrink the record far below the limit
    prefix = len(f"2026-12-14T00:00:00.000Z WARNING luyska.tests: {emails}")
    filler = "x" * (2 * MAX_RECORD_LENGTH - prefix - len(BOT_TOKEN) // 2)
    capsys.readouterr()
    logging.getLogger("luyska.tests").warning("%s%s %s tail", emails, filler, BOT_TOKEN)
    (line,) = log_lines(capsys)
    assert len(line) < MAX_RECORD_LENGTH
    assert line.endswith(" … (cut)")
    assert "AAbb" not in line
    assert "anush" not in line


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a\nb\rc", "a\\nb\\rc"),
        ("tab\there", "tab\\there"),
        ("\x1b[33mcolour\x1b[0m off", "colour off"),  # dropped: they only set colours
        ("clear\x1b[2J", "clear\\x1b[2J"),  # other sequences are printed, not run
        ("title\x1b]0;x\x07", "title\\x1b]0;x\\x07"),
        ("line" + chr(0x2028) + "sep\x85", "line\\u2028sep\\x85"),
        ("order" + RLO + "txt", "order\\u202etxt"),
        ("Լույս կա՞ — ok", "Լույս կա՞ — ok"),
    ],
)
def test_escape_controls(text: str, expected: str) -> None:
    assert escape_controls(text) == expected


def test_escape_controls_can_keep_line_breaks() -> None:
    assert escape_controls("one\ntwo\r\x1b[2J", keep_newlines=True) == "one\ntwo\\r\\x1b[2J"
