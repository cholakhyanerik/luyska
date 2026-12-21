"""One run over ENA's outage page (LUY-029, D-057): lock → fetch → parse → store, part by part.

`run_ena(session, fetcher)` takes the run's lock, fetches the Armenian page once
(`page_url(Language.HY)`: it holds both the planned announcement and the emergency log; only
Armenian is stored, D-037) with `limit=PAGE_LIMIT`, notes the fetch's time, then runs each part:

- `ena-emergency`: `parse_emergency` → `store_emergency` at the fetch's time, which ends the
  outages the page no longer lists (`close_unlisted`; `force_close` lets a person who checked
  the page end that many at once beyond D-053's cap);
- `ena-planned`: `parse_planned(now=` the fetch's time `)` → `store_planned` at the fetch's time,
  which withdraws the coming outages of the page's days it no longer lists (`withdraw_unlisted`;
  `force_withdraw` lets a person who checked the page withdraw that many beyond its guards).

Each part is one transaction: it commits when stored and rolls back alone when it fails, and
the next part still runs. On PostgreSQL it runs under `_PART_LIMITS` (statement, lock and idle
timeouts, `SET LOCAL`: transaction-scoped, fine behind a pooler). A failure is logged as our own
text only (`FetchError` and `ParseError` messages), a database error by its class names (its text
holds the bound parameters in development), any other by its class and where it was raised.
One `Resolver` serves both parts (D-055), made when the first part needs it.

Runs never overlap: the lock is a transaction-level advisory lock (`pg_try_advisory_xact_lock`)
on a connection of its own, its transaction open from before the fetch to after the last part:
a later run stops before it requests the page, and an older page can never be stored after a
newer one (per-part locks let it: an outage closed by the newer run reopened by the older).
An open transaction keeps its server connection behind a pooler in transaction mode
(PgBouncer at Neon or PlanetScale), where a session-level lock would be taken on one server
connection and released on another. `_LOCK_IDLE` ends the lock's connection when its process is
gone (the lock with it). A session bound to one connection (a test's) takes no lock, nor
SQLite, which lets one writer at a time.
"""

import hashlib
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import PurePath
from typing import Final, NamedTuple

import sqlalchemy as sa
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from luyska.addresses.resolve import Resolver
from luyska.languages import Language
from luyska.parsers.ena import ParseError, page_url
from luyska.parsers.ena.emergency import parse_emergency
from luyska.parsers.ena.planned import parse_planned
from luyska.parsers.ena.store import store_emergency, store_planned
from luyska.parsers.fetch import MAX_BODY, Fetcher, FetchError
from luyska.parsers.store import Stored
from luyska.times import utc_now

__all__ = ["PAGE_LIMIT", "PARTS", "Part", "run_ena"]

logger = logging.getLogger(__name__)

# Bytes of the page: what both parsers may read (`TABLE_LENGTH` and `ANNOUNCEMENT_LENGTH`, about
# 3.7 MB); the largest page seen is about 1.4 MB (the 2020 announcement of 845 000 bytes with
# the 2 826 rows of 2026-12-13).
PAGE_LIMIT: Final = MAX_BODY
PARTS: Final = ("ena-emergency", "ena-planned")
# The run's lock: one 64-bit key, the same in every process (PostgreSQL advisory locks).
_LOCK_KEY: Final = int.from_bytes(
    hashlib.sha256(b"luyska parse-outages").digest()[:8], "big", signed=True
)
_LOCK_IDLE: Final = "10min"  # the lock's connection idles in its transaction for a whole run
# One part's transaction: a stuck statement, a row lock or a client gone mid-part ends it.
_PART_LIMITS: Final = {
    "statement_timeout": "2min",
    "lock_timeout": "30s",
    "idle_in_transaction_session_timeout": "5min",
}


class Part(NamedTuple):
    """How one part of a run went: stored, failed or skipped."""

    name: str  # one of `PARTS`
    stored: Stored | None = None  # None when it failed or was skipped
    error: str = ""  # our own text: safe to log and print
    skipped: bool = False  # another run held the lock

    @property
    def failed(self) -> bool:
        return self.stored is None and not self.skipped

    def summary(self) -> str:
        if self.skipped:
            return f"{self.name}: skipped, another run holds the lock"
        if self.stored is None:
            return f"{self.name}: failed ({self.error})"
        s = self.stored
        return (
            f"{self.name}: {s.outages} outages, {s.new} new, {s.changed} changed,"
            f" {s.retargeted} retargeted, {s.lines} new lines, {s.closed} closed,"
            f" {s.withdrawn} withdrawn"
        )


def _postgresql(bind: sa.Engine | sa.Connection) -> bool:
    return bind.dialect.name == "postgresql"


def _set_local(connection: sa.Connection | Session, settings: dict[str, str]) -> None:
    """`SET LOCAL` of `settings` (by `set_config`, which takes bound values)."""
    connection.execute(sa.select(*(sa.func.set_config(k, v, True) for k, v in settings.items())))


@contextmanager
def _run_lock(session: Session) -> Iterator[bool]:
    """The run's lock (the module docstring): whether this run holds it."""
    bind = session.get_bind()
    if not _postgresql(bind) or not isinstance(bind, sa.Engine):
        yield True
        return
    with bind.connect() as connection:
        _set_local(connection, {"idle_in_transaction_session_timeout": _LOCK_IDLE})
        held = connection.scalar(sa.select(sa.func.pg_try_advisory_xact_lock(_LOCK_KEY)))
        try:
            yield bool(held)
        finally:
            with suppress(SQLAlchemyError):  # ended by the idle timeout: the lock went with it
                connection.rollback()


def _database_error(error: SQLAlchemyError) -> str:
    """A database error by its class names: its text holds the statement and its values."""
    cause = getattr(error, "orig", None)
    return f"database error {type(error).__name__}" + (
        f" ({type(cause).__name__})" if cause is not None else ""
    )


def _origin(error: BaseException) -> str:
    """An unexpected error as safe text: its class, the file and line where it was raised, and
    the innermost line of ours when that was in a library."""
    where = ours = ""
    trace = error.__traceback__
    while trace is not None:
        place = f"{PurePath(trace.tb_frame.f_code.co_filename).name}:{trace.tb_lineno}"
        where = place
        if str(trace.tb_frame.f_globals.get("__name__", "")).startswith("luyska."):
            ours = place
        trace = trace.tb_next
    text = type(error).__name__ + (f" at {where}" if where else "")
    return text + (f" (from {ours})" if ours and ours != where else "")


def _rollback(session: Session) -> None:
    """Roll the part back; a rollback that fails (a broken connection) must not stop the run."""
    try:
        session.rollback()
    except SQLAlchemyError as error:
        logger.error("rollback failed: %s", _database_error(error))
        with suppress(SQLAlchemyError):
            session.close()


def _run_part(session: Session, name: str, store: Callable[[], Stored]) -> Part:
    """`store` in a transaction of its own."""
    try:
        if _postgresql(session.get_bind()):
            _set_local(session, _PART_LIMITS)
        stored = store()
        session.commit()
    except ParseError as error:
        _rollback(session)
        logger.error("%s: %s", name, str(error))  # the text: never the exception (D-028)
        return Part(name, error=str(error))
    except SQLAlchemyError as error:
        _rollback(session)
        message = _database_error(error)
        logger.error("%s: %s", name, message)
        return Part(name, error=message)
    except Exception as error:  # a bug: the other part still runs, the run fails
        _rollback(session)
        message = _origin(error)
        logger.error("%s: %s", name, message)
        return Part(name, error=message)
    part = Part(name, stored)
    logger.info("%s", part.summary())
    return part


def _run(
    session: Session,
    fetcher: Fetcher,
    force_close: int,
    force_withdraw: int,
    clock: Callable[[], datetime],
) -> list[Part]:
    url = page_url(Language.HY)
    try:
        page = fetcher.get(url, limit=PAGE_LIMIT)
    except FetchError as error:
        logger.error("ENA's page: %s", str(error))
        return [Part(name, error=str(error)) for name in PARTS]
    fetched_at = clock()
    # No content only for a 304, which the fetcher refuses to a request without validators.
    html = (page.content or b"").decode(page.charset or "utf-8", errors="replace")
    resolvers: list[Resolver] = []

    def resolver() -> Resolver:
        if not resolvers:
            resolvers.append(Resolver(session))
        return resolvers[0]

    return [
        _run_part(
            session,
            "ena-emergency",
            lambda: store_emergency(
                session,
                resolver(),
                parse_emergency(html, Language.HY),
                url,
                fetched_at,
                force=force_close,
            ),
        ),
        _run_part(
            session,
            "ena-planned",
            lambda: store_planned(
                session,
                resolver(),
                parse_planned(html, Language.HY, now=fetched_at),
                url,
                fetched_at,
                force=force_withdraw,
            ),
        ),
    ]


def run_ena(
    session: Session,
    fetcher: Fetcher,
    *,
    force_close: int = 0,
    force_withdraw: int = 0,
    clock: Callable[[], datetime] = utc_now,
) -> list[Part]:
    """Fetch ENA's Armenian page and store its parts (the module docstring); `clock` gives the
    fetch's time, `force_close` how many unlisted emergency outages a person allows to end at
    once, `force_withdraw` how many unlisted planned ones to withdraw at once. The
    parts in `PARTS` order: all failed when the page or the lock's connection fails, all
    skipped when another run holds the lock."""
    try:
        with _run_lock(session) as held:
            if not held:
                logger.warning("ENA: skipped, another run holds the lock")
                return [Part(name, skipped=True) for name in PARTS]
            return _run(session, fetcher, force_close, force_withdraw, clock)
    except SQLAlchemyError as error:  # the lock's connection; the parts catch their own
        message = _database_error(error)
        logger.error("ENA: %s", message)
        return [Part(name, error=message) for name in PARTS]
