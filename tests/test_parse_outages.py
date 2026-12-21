"""`flask parse-outages` and ENA's run (LUY-029): fetch → parse → store, part by part, over
`httpx.MockTransport` (never the network). The page joins two real fixtures: the planned
announcement of 2026-12-08 and the emergency log of 2026-12-20 (no fixture holds both)."""

import logging
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import sqlalchemy as sa
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import Session

from luyska.addresses.resolve import Resolver
from luyska.addresses.seed import seed_addresses
from luyska.extensions import db as _db
from luyska.languages import Language
from luyska.models import Outage, OutageKind
from luyska.parsers import fetch
from luyska.parsers.ena import emergency, job, page_url
from luyska.parsers.ena import store as ena_store
from luyska.parsers.ena.emergency import TABLE_ID, parse_emergency
from luyska.parsers.ena.job import PAGE_LIMIT, Part, run_ena
from luyska.parsers.ena.planned import SPAN_ID
from luyska.parsers.fetch import Fetcher
from luyska.parsers.store import Stored

FOLDER = Path(__file__).resolve().parent / "fixtures" / "ena"
URL = page_url(Language.HY)
NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)  # 13:00 in Yerevan, after the log was captured
PLANNED = (FOLDER / "2026-12-08-hy.html").read_bytes()
LOG = (FOLDER / "2026-12-20-hy.html").read_bytes()
PAGE = PLANNED + LOG
ROWS = parse_emergency(LOG.decode("utf-8"), Language.HY).rows
OUTAGES = len({row.content_hash for row in ROWS})  # 925
LEAD = (
    "«Հայաստանի էլեկտրական ցանցեր» ՓԲԸ-ն տեղեկացնում է, որ դեկտեմբերի 21-ին կդադարեցվի"
    " հետևյալ հասցեների էլեկտրամատակարարումը`"
)
SLOTS = [f"{hour:02}:00–{hour:02}:30 Կորի փողոց {hour}" for hour in range(9, 17)]


def table(rows: list[tuple[str, ...]]) -> bytes:
    """ENA's table of `rows` (cells as they are)."""
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in r) + "</tr>" for r in rows)
    return f'<table id="{TABLE_ID}"><tbody>{body}</tbody></table>'.encode()


def announcement(*slots: str) -> bytes:
    """A made-up planned announcement of the 21st of December (after `NOW`) in Kentron."""
    lines = (LEAD, "Երևանի Կենտրոն վարչական շրջան՝", *slots)
    return f'<span id="{SPAN_ID}">{"".join(f"<p>{line}</p>" for line in lines)}</span>'.encode()


def log_of(keep: Callable[[int], bool]) -> bytes:
    """The fixture's log with only the rows whose index `keep` accepts."""
    return table([tuple(row.text.split(" | ")) for i, row in enumerate(ROWS) if keep(i)])


type Answer = bytes | int


def fetcher(*answers: Answer, requests: list[str] | None = None) -> Fetcher:
    """A fetcher whose server gives `answers` in turn: a page's bytes, or a status code."""
    queue = list(answers)

    def answer(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(str(request.url))
        found = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(found, int):
            return httpx.Response(found)
        return httpx.Response(200, content=found, headers={"Content-Type": "text/html"})

    return Fetcher(transport=httpx.MockTransport(answer), attempts=1)


@pytest.fixture
def seeded(db: SQLAlchemy) -> SQLAlchemy:
    seed_addresses(db.session)
    db.session.commit()
    return db


def run(db: SQLAlchemy, *answers: Answer, clock: datetime = NOW, **options: int) -> list[Part]:
    with fetcher(*answers) as client:
        return run_ena(db.session, client, clock=lambda: clock, **options)


def stored(db: SQLAlchemy, kind: OutageKind) -> int:
    return db.session.scalar(sa.select(sa.func.count()).where(Outage.kind == kind))


@pytest.fixture
def command(app: Flask, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Answer]]:
    """The command's fetcher answers what the test puts in the list (the last one repeats)."""
    answers: list[Answer] = [PAGE]
    monkeypatch.setattr(fetch, "Fetcher", lambda: fetcher(*answers))
    yield answers


def invoke(app: Flask, *args: str) -> tuple[int, str]:
    """The exit code and what the command printed (stdout: logs go to stderr)."""
    # The `flask` command reads FLASK_<COMMAND>_<OPTION> (FlaskGroup's prefix); the runner
    # does only when told, so a test of an option from the environment means something.
    result = app.test_cli_runner().invoke(args=["parse-outages", *args], auto_envvar_prefix="FLASK")
    return result.exit_code, result.stdout + result.stderr * (result.exit_code != 0)


# --- A whole run --------------------------------------------------------------------------------
def test_the_command_stores_both_parts_and_a_second_run_adds_nothing(
    app: Flask, seeded: SQLAlchemy, command: list[Answer]
) -> None:
    code, output = invoke(app)
    assert code == 0, output
    assert f"ena-emergency: {OUTAGES} outages, {OUTAGES} new, 0 changed" in output
    planned = stored(seeded, OutageKind.PLANNED)
    assert planned > 10
    assert f"ena-planned: {planned} outages, {planned} new, 0 changed" in output
    assert stored(seeded, OutageKind.EMERGENCY) == OUTAGES
    code, output = invoke(app)
    assert code == 0, output
    assert output.splitlines() == [
        f"ena-emergency: {OUTAGES} outages, 0 new, 0 changed, 0 retargeted, 0 new lines, 0 closed,"
        " 0 withdrawn",
        f"ena-planned: {planned} outages, 0 new, 0 changed, 0 retargeted, 0 new lines, 0 closed,"
        " 0 withdrawn",
    ]


def test_only_the_armenian_page_is_fetched_once(seeded: SQLAlchemy) -> None:
    requests: list[str] = []
    with fetcher(PAGE, requests=requests) as client:
        run_ena(seeded.session, client, clock=lambda: NOW)
    assert requests == [URL]


def test_one_resolver_serves_the_run(seeded: SQLAlchemy, monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[Resolver] = []

    class Counted(Resolver):
        def __init__(self, session: Session) -> None:
            super().__init__(session)
            made.append(self)

    monkeypatch.setattr(job, "Resolver", Counted)
    assert all(part.stored for part in run(seeded, PAGE))
    assert len(made) == 1


def test_the_parts_take_the_fetchs_time(seeded: SQLAlchemy) -> None:
    """The log's unlisted outages end at it; the announcement's days take the year nearest it."""
    run(seeded, PAGE)
    later = NOW + timedelta(minutes=30)
    (emergency_part, _) = run(seeded, PLANNED + log_of(lambda i: i >= 100), clock=later)
    assert emergency_part.stored is not None
    gone = OUTAGES - len({row.content_hash for row in ROWS[100:]})
    assert emergency_part.stored.closed == gone > 0
    ends = seeded.session.scalars(
        sa.select(Outage.ends_at).where(
            Outage.kind == OutageKind.EMERGENCY, Outage.ends_at.is_not(None)
        )
    )
    assert set(ends) == {later}
    a_year_before = datetime(2025, 12, 20, 9, 0, tzinfo=UTC)
    run(seeded, PLANNED, clock=a_year_before)  # December 8: of 2025 now
    years = seeded.session.scalars(
        sa.select(Outage.starts_at).where(Outage.kind == OutageKind.PLANNED)
    )
    assert {starts_at.year for starts_at in years} == {2025, 2026}


def test_force_close_ends_a_mass_of_unlisted_outages(
    app: Flask,
    seeded: SQLAlchemy,
    command: list[Answer],
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-053's cap: a page that drops most outages at once closes none unless a person allows
    that many (the count the refusal logged); never from the environment."""
    assert invoke(app)[0] == 0
    command[:] = [PLANNED + log_of(lambda i: i < 50)]
    closed = OUTAGES - len({row.content_hash for row in ROWS[:50]})
    # LUY-029's security review: Flask reads FLASK_<COMMAND>_<OPTION> for options; set once to
    # force one close, it would lift the cap on every cron run after it.
    monkeypatch.setenv("FLASK_PARSE_OUTAGES_FORCE_CLOSE", str(closed))
    with caplog.at_level(logging.ERROR, logger=emergency.__name__):
        code, output = invoke(app)
    assert code == 0, output  # stored; the refusal is an error for the alert (LUY-031)
    assert f"open outages unlisted; none closed (a cut or changed page? if the page is right, force {closed})" in caplog.text  # fmt: skip  # noqa: E501
    assert ", 0 closed" in output.splitlines()[0]
    assert ", 0 closed" in invoke(app, "--force-close", str(closed - 1))[1].splitlines()[0]
    code, output = invoke(app, "--force-close", str(closed))
    assert code == 0, output
    assert f", {closed} closed" in output.splitlines()[0]


def test_force_withdraw_withdraws_a_mass_of_unlisted_planned_outages(
    app: Flask,
    seeded: SQLAlchemy,
    command: list[Answer],
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LUY-131: a page that no longer lists most coming outages of its day withdraws none unless
    a person allows that many (the count the refusal logged); never from the environment."""
    real = job.run_ena  # the command runs on the clock: these outages must lie ahead of it
    monkeypatch.setattr(
        job, "run_ena", lambda *args, **options: real(*args, clock=lambda: NOW, **options)
    )
    command[:] = [announcement(*SLOTS) + LOG]
    assert invoke(app)[0] == 0
    command[:] = [announcement(SLOTS[0]) + LOG]
    monkeypatch.setenv("FLASK_PARSE_OUTAGES_FORCE_WITHDRAW", "7")
    with caplog.at_level(logging.ERROR, logger=ena_store.__name__):
        code, output = invoke(app)
    assert code == 0, output  # stored; the refusal is an error for the alert (LUY-031)
    assert "planned announcement, 21.12.2026: 7 unlisted coming outage(s) not withdrawn; the day lost 7 of 8: a cut or changed page? (if the page is right, force 7)" in caplog.text  # fmt: skip  # noqa: E501
    assert output.splitlines()[1].endswith(", 0 withdrawn")
    assert invoke(app, "--force-withdraw", "6")[1].splitlines()[1].endswith(", 0 withdrawn")
    code, output = invoke(app, "--force-withdraw", "7")
    assert code == 0, output
    assert output.splitlines()[1].endswith(", 7 withdrawn")
    withdrawn = sa.select(sa.func.count()).where(Outage.cancelled_at.is_not(None))
    assert seeded.session.scalar(withdrawn) == 7


# --- Failures -----------------------------------------------------------------------------------
def test_a_page_that_cannot_be_fetched_fails_both_parts(
    app: Flask, seeded: SQLAlchemy, command: list[Answer], caplog: pytest.LogCaptureFixture
) -> None:
    command[:] = [404]
    with caplog.at_level(logging.ERROR, logger=job.__name__):
        code, output = invoke(app)
    assert code == 1
    assert "ENA's page: HTTP 404" in caplog.text
    assert "ena-emergency: failed (HTTP 404)" in output
    assert "Error: failed: ena-emergency, ena-planned" in output
    assert stored(seeded, OutageKind.EMERGENCY) == stored(seeded, OutageKind.PLANNED) == 0


def test_a_page_over_the_limit_is_not_read(seeded: SQLAlchemy) -> None:
    parts = run(seeded, PAGE + b" " * PAGE_LIMIT)
    assert [part.error for part in parts] == [f"page larger than {PAGE_LIMIT} bytes"] * 2


@pytest.mark.parametrize(
    ("page", "failed", "message"),
    [
        (PLANNED, "ena-emergency", "the page has no emergency table"),
        (LOG, "ena-planned", "planned"),
    ],
)
def test_a_part_that_cannot_be_parsed_leaves_the_other(
    seeded: SQLAlchemy, caplog: pytest.LogCaptureFixture, page: bytes, failed: str, message: str
) -> None:
    with caplog.at_level(logging.ERROR, logger=job.__name__):
        parts = {part.name: part for part in run(seeded, page)}
    assert message in parts[failed].error
    assert f"{failed}: {parts[failed].error}" in caplog.text
    assert parts[failed].stored is None
    (other,) = (part for name, part in parts.items() if name != failed)
    assert other.stored is not None and other.stored.new > 0


def test_a_database_error_rolls_back_its_part_alone_and_names_no_value(
    seeded: SQLAlchemy, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Its text holds the statement's parameters in development: only class names are logged."""
    real = job.store_emergency

    def failing(*args: Any, **kwargs: Any) -> Stored:
        real(*args, **kwargs)  # stored, then rolled back
        raise sa.exc.IntegrityError(
            "INSERT … 'Օրինակյան'", {"name": "Օրինակյան"}, ValueError("Key (name)=(Օրինակյան)")
        )

    monkeypatch.setattr(job, "store_emergency", failing)
    with caplog.at_level(logging.INFO, logger=job.__name__):
        emergency_part, planned_part = run(seeded, PAGE)
    assert emergency_part.error == "database error IntegrityError (ValueError)"
    assert planned_part.stored is not None
    assert stored(seeded, OutageKind.EMERGENCY) == 0
    assert stored(seeded, OutageKind.PLANNED) == planned_part.stored.outages
    assert "IntegrityError" in caplog.text and "Օրինակյան" not in caplog.text


def test_an_unexpected_error_is_logged_by_its_class_and_place(
    seeded: SQLAlchemy, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def failing(*args: Any, **kwargs: Any) -> Stored:
        raise ValueError("Օրինակյան")

    monkeypatch.setattr(job, "store_planned", failing)
    with caplog.at_level(logging.INFO, logger=job.__name__):
        emergency_part, planned_part = run(seeded, PAGE)
    assert emergency_part.stored is not None
    assert planned_part.error.startswith("ValueError at test_parse_outages.py:")
    assert f"ena-planned: {planned_part.error}" in caplog.text
    assert "Օրինակյան" not in caplog.text


def test_an_error_in_a_library_names_our_line_too() -> None:
    """The class, where it was raised, and the innermost line of ours when that was elsewhere;
    never the message (it may hold page text)."""
    ours = {"__name__": "luyska.example", "strptime": datetime.strptime}
    exec("def call():\n    return strptime('Օրինակյան', '%Y')", ours)  # noqa: S102
    try:
        ours["call"]()
    except ValueError as error:
        origin = job._origin(error)
    assert re.fullmatch(r"ValueError at _strptime\.py:\d+ \(from <string>:2\)", origin), origin


def test_a_rollback_that_fails_does_not_stop_the_run(
    seeded: SQLAlchemy, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """LUY-029's security review: SQLAlchemy raises a failed rollback (a broken connection);
    it left the run with the first error's text in its chain, and the other part never ran."""

    def failing(*args: Any, **kwargs: Any) -> Stored:
        raise sa.exc.OperationalError("SELECT …", {}, ValueError("server closed the connection"))

    session = seeded.session()  # the scoped session's own
    real = session.rollback
    calls: list[int] = []

    def rollback() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise sa.exc.OperationalError("ROLLBACK", {}, ValueError("gone"))
        real()

    monkeypatch.setattr(job, "store_emergency", failing)
    monkeypatch.setattr(session, "rollback", rollback)
    with caplog.at_level(logging.ERROR, logger=job.__name__):
        emergency_part, planned_part = run(seeded, PAGE)
    assert emergency_part.error == "database error OperationalError (ValueError)"
    assert planned_part.stored is not None and planned_part.stored.new > 0
    assert "rollback failed: database error OperationalError (ValueError)" in caplog.text


# --- Overlapping runs ---------------------------------------------------------------------------
@contextmanager
def held_elsewhere(session: object) -> Iterator[bool]:
    yield False


def test_a_run_another_run_holds_is_skipped_before_it_fetches(
    app: Flask, seeded: SQLAlchemy, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[str] = []
    monkeypatch.setattr(fetch, "Fetcher", lambda: fetcher(PAGE, requests=requests))
    monkeypatch.setattr(job, "_run_lock", held_elsewhere)
    code, output = invoke(app)
    assert code == 0, output
    assert requests == []
    assert output.splitlines() == [
        "ena-emergency: skipped, another run holds the lock",
        "ena-planned: skipped, another run holds the lock",
    ]
    assert stored(seeded, OutageKind.EMERGENCY) == 0


def test_a_lock_that_cannot_be_had_fails_the_run(
    seeded: SQLAlchemy, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def unreachable(session: object) -> Iterator[bool]:
        raise sa.exc.OperationalError("SELECT pg_try_advisory_xact_lock", {}, ValueError("down"))
        yield True

    monkeypatch.setattr(job, "_run_lock", unreachable)
    assert [part.error for part in run(seeded, PAGE)] == [
        "database error OperationalError (ValueError)"
    ] * 2


def test_the_lock_keeps_a_second_run_out_on_postgresql(
    empty_database_app: Callable[[], Flask], postgres: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One transaction-level lock for the whole run, on a connection of its own: a run that
    finds it held stops before it fetches; the lock is free again after a run."""
    if postgres is None:
        pytest.skip("PostgreSQL only: SQLite takes no lock (one writer at a time)")
    application = empty_database_app()
    limits: list[tuple[str, ...]] = []
    real = job.store_emergency

    def recording(session: Session, *args: Any, **kwargs: Any) -> Stored:
        names = ("statement_timeout", "lock_timeout", "idle_in_transaction_session_timeout")
        limits.append(tuple(session.scalar(sa.select(sa.func.current_setting(n))) for n in names))
        return real(session, *args, **kwargs)

    monkeypatch.setattr(job, "store_emergency", recording)
    with application.app_context():
        _db.create_all()
        with _db.engine.connect() as other:
            other.execute(sa.select(sa.func.pg_advisory_xact_lock(job._LOCK_KEY)))
            requests: list[str] = []
            with fetcher(PAGE, requests=requests) as client:
                parts = run_ena(_db.session, client, clock=lambda: NOW)
            assert all(part.skipped for part in parts)
            assert requests == []
            other.rollback()  # the other run ends
        parts = run(_db, PAGE)
        assert [part.stored is not None for part in parts] == [True, True]
        assert limits == [("2min", "30s", "5min")]
        with _db.engine.connect() as other:  # free again: the run's transaction ended
            assert other.scalar(sa.select(sa.func.pg_try_advisory_xact_lock(job._LOCK_KEY)))
            other.rollback()
        _db.session.remove()
