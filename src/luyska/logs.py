"""Logging for the site, the bot webhook and the CLI (LUY-005, D-028).

- `configure_logging(level, stream)` runs in every `create_app()`: one handler on the root
  logger writes one line per record to the console, flushed per record. Servers
  (`luyska.wsgi.production_app()`) write to stdout, the container log Cloudflare keeps in
  Workers Logs; the Flask CLI and the dev server write to stderr, so command output on stdout
  (`flask db upgrade --sql`, `flask db current`) stays clean. Logging is process-wide: the last
  call sets level and stream, and no call adds a second handler.
- Line format: `2026-12-14T10:00:00.123Z INFO luyska.request: GET /healthz 200 1.2ms` (UTC).
  Traceback lines follow as continuation lines starting with `  | `, so only a real record
  starts a line with a timestamp.
- `init_request_log(app)` logs one line per request: method, path (never the query string),
  status, duration. `/healthz` logs at DEBUG only: healthchecks poll it every few seconds, and
  Workers Logs bills per line.
- Personal data stays out of logs by policy (`.claude/rules/python.md`). The formatter is the
  safety net: control characters are escaped (no forged lines, no terminal escape sequences),
  and emails, URL credentials, Telegram bot tokens and the values PostgreSQL quotes in its
  errors are masked, tracebacks included. A value may span lines (a complaint body), which no
  line pattern can bound: the DETAIL and CONTEXT texts the server attached to an exception in
  the record (`diag`, through the whole chain) are masked as exact strings first
  (`server_details`). Every pattern runs in linear time, and a record is cut at
  `MAX_RECORD_LENGTH`.
- `LOG_LEVEL` always wins: the `luyska` logger is pinned to it (Flask would switch a debug
  app to DEBUG). Third-party loggers that print URLs or payloads stay at WARNING or above;
  console handlers that `basicConfig()` or a library attached (pyTelegramBotAPI adds a raw
  stderr one) are removed, so every record goes through this formatter, once.
"""

import contextlib
import logging
import re
import sys
import time
from collections.abc import Callable
from typing import Any, Final, Literal, TextIO, override
from urllib.parse import quote

from flask import Flask, Response, request
from werkzeug.wrappers import Request

type Stream = Literal["stdout", "stderr"]

HANDLER_NAME: Final = "luyska-console"
APP_LOGGER: Final = "luyska"  # Flask's `app.logger` (the import name)
FORMAT: Final = "%(asctime)s.%(msecs)03dZ %(levelname)s %(name)s: %(message)s"
DATE_FORMAT: Final = "%Y-%m-%dT%H:%M:%S"
CONTINUATION: Final = "\n  | "
MAX_RECORD_LENGTH: Final = 32_768
# Below WARNING these print URLs or payloads: httpx every URL at INFO (a Telegram API URL holds
# the bot token), httpcore and urllib3 (requests, pyTelegramBotAPI) at DEBUG, SQLAlchemy each
# statement with its parameters at INFO, psycopg connection details.
QUIET_LOGGERS: Final = ("httpx", "httpcore", "urllib3", "sqlalchemy", "psycopg")

REQUEST_LOGGER: Final = logging.getLogger("luyska.request")
QUIET_ENDPOINTS: Final = frozenset({"health.healthz"})  # logged at DEBUG
MAX_PATH_LENGTH: Final = 200
START_KEY: Final = "luyska.request_start"  # WSGI environ key: perf_counter() at arrival

# Colour codes (the dev server's) are dropped; every other control character is printed as an
# escape: C0/C1 controls (a decoded `%0A` in a path would start a forged line, ESC sequences
# would drive a terminal), lone surrogates (unencodable), Unicode line separators and
# bidirectional controls (they reorder what a reader sees).
_COLOUR: Final = re.compile(r"\x1b\[[0-9;]*m")
_INVISIBLE: Final = r"\ud800-\udfff\u2028\u2029\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069"
_CONTROL: Final = re.compile(rf"[\x00-\x1f\x7f-\x9f{_INVISIBLE}]")
_CONTROL_BUT_NEWLINE: Final = re.compile(rf"[\x00-\x09\x0b-\x1f\x7f-\x9f{_INVISIBLE}]")
# The development server's own request line (`flask run`): client IP, query string and a
# duplicate of the app's line. Its error lines (malformed requests) are kept.
_DEV_SERVER_REQUEST: Final = re.compile(r"\S+ - - \[")
_WHITESPACE: Final = re.compile(r"\s")

# PostgreSQL: `Key (lower(email))=(…) already exists.`: the columns run to the first `)=`
# (expression indexes nest parentheses), the value to the end of the line; PostgreSQL's own
# ending is kept only where it ends the line, so a value cannot fake one.
_PG_KEY: Final = re.compile(r"\b([Kk]ey \([^\n]{1,300}?\)=)(\([^\n]*)")
_PG_KEY_ENDING: Final = re.compile(
    r' (?:already exists|is (?:not present in|still referenced from) table "[^"\n]{1,63}")\.?$'
)


# A character of an email's local part: every one `luyska.models.normalize_email` accepts
# (o'brien, a!b, a#b), or part of a stored address would be printed.
_EMAIL_LOCAL: Final = r"[\w.!#$%&'*+?^`{|}~-]"


def _mask_pg_key(match: re.Match[str]) -> str:
    ending = _PG_KEY_ENDING.search(match[2])
    return f"{match[1]}(…){ending[0] if ending else ''}"


# The value of `password=`, `sslpassword=`, `oauth_client_secret=`: a URL's query, or libpq's
# connection text, where quotes hold a value with spaces and a backslash escapes a quote. An
# unquoted value there may hold `&` and quotes, so all up to the next space goes.
_VALUE: Final = r"(?:'(?:[^'\\\n]|\\.)*'?|\S+)"

type Replacement = str | Callable[[re.Match[str]], str]

# (marker, pattern, replacement): the cheap `marker in text` check skips most lines. Each
# pattern is anchored or bounded, so a long hostile line costs linear time.
_REDACTIONS: Final[tuple[tuple[str, re.Pattern[str], Replacement], ...]] = (
    # scheme://user:password@host
    ("://", re.compile(r"(?<=://)[^\s/@]+@"), "<userinfo>@"),
    ("password=", re.compile(rf"(password=){_VALUE}"), r"\1…"),
    ("secret=", re.compile(rf"(secret=){_VALUE}"), r"\1…"),
    # Telegram bot token <bot id>:<secret>, also inside /bot<token>/sendMessage
    (":", re.compile(r"(?<!\d)\d{5,}:[\w-]{30,}"), "<bot-token>"),
    # the lookbehind starts each try at the beginning of a run: linear, also for long runs
    (
        "@",
        re.compile(rf"(?<!{_EMAIL_LOCAL}){_EMAIL_LOCAL}+@[\w-]{{1,63}}(?:\.[\w-]{{1,63}})+"),
        "<email>",
    ),
    ("ey (", _PG_KEY, _mask_pg_key),
    # NOT NULL / CHECK violations print the whole row
    ("Failing row", re.compile(r"(Failing row contains )\([^\n]*"), r"\1(…)"),
    # invalid input syntax for type bigint: "…" / invalid input value for enum kind: "…"
    ("invalid input", re.compile(r'(invalid input \w+ for [^:\n]{0,100}: )"[^\n]*'), r'\1"…"'),
    # CONTEXT:  unnamed portal parameter $1 = '…'
    ("parameter $", re.compile(r"(parameter \$\d{1,5} = )'[^\n]*"), r"\1'…'"),
    # date/time field value out of range: "…" / value "…" is out of range for type integer
    ("out of range", re.compile(r'(out of range: )"[^\n]*'), r'\1"…"'),
    ("out of range", re.compile(r'(value )"[^"\n]{0,200}"(?= is out of range)'), r'\1"…"'),
    # malformed array literal: "…"; JSON: Token "…" is invalid.
    ('literal: "', re.compile(r'(literal: )"[^\n]*'), r'\1"…"'),
    ('Token "', re.compile(r'(Token )"[^\n]*'), r'\1"…"'),
)


_DIAG_FIELDS: Final = ("message_detail", "context")  # psycopg: DETAIL and CONTEXT lines
_MAX_CHAIN: Final = 20
_HIDDEN: Final = "(server detail hidden)"


def server_details(error: BaseException | None) -> list[str]:
    """The DETAIL and CONTEXT texts PostgreSQL attached to `error` or any exception chained to
    it (`__cause__`, `__context__`, SQLAlchemy's `orig`): they quote row values, which may
    span lines. Longest first, so a text inside another is replaced after it."""
    details: set[str] = set()
    seen: set[int] = set()
    pending = [error]
    while pending and len(seen) < _MAX_CHAIN:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        diag = getattr(current, "diag", None)
        for field in _DIAG_FIELDS:
            value = getattr(diag, field, None)
            if isinstance(value, str) and value.strip():
                details.add(value)
        orig = getattr(current, "orig", None)
        pending += [current.__cause__, current.__context__]
        if isinstance(orig, BaseException):
            pending.append(orig)
    return sorted(details, key=len, reverse=True)


def mask_server_details(text: str, details: list[str]) -> str:
    """`text` with each of `details` (`server_details`) masked, as printed raw and as
    `escape_controls` prints it in a message. Single-line details go through `redact`, which
    keeps PostgreSQL's wording around the values; others are hidden whole."""
    for detail in details:
        masked = redact(detail)
        if "\n" in detail or "\r" in detail or masked == detail:
            masked = _HIDDEN
        text = text.replace(detail, masked).replace(escape_controls(detail), masked)
    return text


def _record_details(record: logging.LogRecord) -> list[str]:
    """`server_details` of the record's exception and of exceptions among its arguments."""
    errors = [record.exc_info[1]] if record.exc_info else []
    args = record.args if isinstance(record.args, tuple) else (record.args,)
    errors += [arg for arg in args if isinstance(arg, BaseException)]
    return sorted({d for e in errors for d in server_details(e)}, key=len, reverse=True)


def redact(text: str) -> str:
    """`text` with emails, URL credentials, bot tokens and PostgreSQL-quoted values masked."""
    for marker, pattern, replacement in _REDACTIONS:
        if marker in text:
            text = pattern.sub(replacement, text)
    return text


def _escape(match: re.Match[str]) -> str:
    return match[0].encode("unicode_escape").decode("ascii")


def escape_controls(text: str, *, keep_newlines: bool = False) -> str:
    """`text` without colour codes; other control characters become Python escapes (`\\n`,
    `\\x1b`, `\\u202e`). With `keep_newlines`, line breaks stay."""
    if "\x1b" in text:
        text = _COLOUR.sub("", text)
    return (_CONTROL_BUT_NEWLINE if keep_newlines else _CONTROL).sub(_escape, text)


def drop_dev_server_request_line(record: logging.LogRecord) -> bool:
    """Filter for the `werkzeug` logger: False for the dev server's INFO request lines."""
    return not (record.levelno == logging.INFO and _DEV_SERVER_REQUEST.match(record.getMessage()))


class RedactingFormatter(logging.Formatter):
    """UTC timestamps; the message on one line; traceback lines marked as continuations; all of
    it escaped, redacted and cut. Records are not changed, so other handlers (pytest's) still
    see the original."""

    converter = time.gmtime

    @override
    def formatMessage(self, record: logging.LogRecord) -> str:
        return escape_controls(super().formatMessage(record))

    @override
    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        if details := _record_details(record):
            text = mask_server_details(text, details)
        cut = len(text) > 2 * MAX_RECORD_LENGTH
        if cut:  # bounds the work below; a cut word could be half a secret the patterns miss
            text = text[: 2 * MAX_RECORD_LENGTH]
            text = text[: max(text.rfind(" "), text.rfind("\n"), 0)]
        head, newline, block = text.partition("\n")  # head: `formatMessage`, already escaped
        if newline:
            block = escape_controls(block, keep_newlines=True)
            head += CONTINUATION + block.replace("\n", CONTINUATION)
        text = redact(head)
        if len(text) > MAX_RECORD_LENGTH:
            text, cut = text[:MAX_RECORD_LENGTH], True
        return text + " … (cut)" if cut else text


class ConsoleHandler(logging.StreamHandler):
    """Writes to `sys.stdout` or `sys.stderr` as they are at each record, like the stdlib's
    last-resort handler: pytest and the Flask CLI swap the streams after the app is built."""

    def __init__(self, stream: Stream) -> None:
        logging.Handler.__init__(self)  # skips StreamHandler.__init__, which stores a stream
        self.stream_name: Stream = stream

    @property
    def stream(self) -> TextIO:
        return getattr(sys, self.stream_name)

    @override
    def handleError(self, record: logging.LogRecord) -> None:
        """The stdlib would print the record's message and arguments, unmasked: name only the
        call site. (Typical cause: a format string that does not match its arguments.)"""
        if logging.raiseExceptions:
            error = type(sys.exception()).__name__
            with contextlib.suppress(Exception):
                sys.stderr.write(
                    f"Logging error ({error}) in {record.name} at "
                    f"{record.pathname}:{record.lineno}; the record was dropped.\n"
                )


def configure_logging(level: str, stream: Stream = "stderr") -> None:
    """Root logger at `level` (`luyska.config.LOG_LEVELS`) with exactly one console handler,
    writing to `stream`."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        # Exactly `StreamHandler`: what `basicConfig()` adds (a module-level `logging.warning()`
        # runs it) or a library's console logging; it would print each record again, unmasked.
        # Subclasses stay (pytest's capture handlers).
        if type(handler) is logging.StreamHandler:
            root.removeHandler(handler)
    console = next((h for h in root.handlers if h.get_name() == HANDLER_NAME), None)
    if not isinstance(console, ConsoleHandler):
        console = ConsoleHandler(stream)
        console.set_name(HANDLER_NAME)
        console.setFormatter(RedactingFormatter(FORMAT, DATE_FORMAT))
        root.addHandler(console)
    console.stream_name = stream
    root.setLevel(level)
    logging.getLogger(APP_LOGGER).setLevel(level)  # Flask leaves a level that is set alone
    floor = max(logging.WARNING, root.level)
    for name in QUIET_LOGGERS:
        logging.getLogger(name).setLevel(floor)
    werkzeug = logging.getLogger("werkzeug")
    if drop_dev_server_request_line not in werkzeug.filters:
        werkzeug.addFilter(drop_dev_server_request_line)


def remove_library_handlers() -> None:
    """Remove the stream handlers libraries attached to their own loggers (pyTelegramBotAPI
    adds a stderr one at import): their records reach the root handler anyway, masked. Called
    after the blueprints are imported. Loggers that do not propagate keep theirs."""
    for logger in list(logging.Logger.manager.loggerDict.values()):
        if isinstance(logger, logging.Logger) and logger.propagate:
            for handler in list(logger.handlers):
                if isinstance(handler, logging.StreamHandler):
                    logger.removeHandler(handler)


def init_request_log(app: Flask) -> None:
    """One log line per request; registered before any blueprint hook."""
    app.wsgi_app = _RequestTimer(app.wsgi_app)
    app.after_request(_log_request)


class _RequestTimer:
    """WSGI middleware: notes the arrival time before Flask runs any hook, and logs a request
    whose exception Flask lets through (debug mode, tests), which no hook sees."""

    def __init__(self, wsgi_app: Any) -> None:
        self.wsgi_app = wsgi_app

    def __call__(self, environ: dict[str, Any], start_response: Any) -> Any:
        environ[START_KEY] = time.perf_counter()
        try:
            return self.wsgi_app(environ, start_response)
        except Exception:
            if REQUEST_LOGGER.isEnabledFor(logging.INFO):
                failed = Request(environ)
                _log_line(logging.INFO, failed.method, failed.path, 500, environ)
            raise


def _log_request(response: Response) -> Response:
    level = logging.DEBUG if request.endpoint in QUIET_ENDPOINTS else logging.INFO
    if REQUEST_LOGGER.isEnabledFor(level):
        _log_line(level, request.method, request.path, response.status_code, request.environ)
    return response


def _log_line(level: int, method: str, path: str, status: int, environ: dict[str, Any]) -> None:
    # Masked before it is cut (a cut email or token would escape the patterns); no whitespace,
    # so the fields split unambiguously.
    path = _WHITESPACE.sub(lambda match: quote(match[0]), redact(path))
    if len(path) > MAX_PATH_LENGTH:
        path = path[:MAX_PATH_LENGTH] + "…"
    started = environ.get(START_KEY)
    duration = "-" if started is None else f"{(time.perf_counter() - started) * 1000:.1f}ms"
    REQUEST_LOGGER.log(level, "%s %s %s %s", method, path, status, duration)
