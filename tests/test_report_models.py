"""Report and Complaint models (LUY-011)."""

import hashlib
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError

from luyska.languages import Language
from luyska.models import (
    Addressee,
    City,
    Complaint,
    ComplaintStatus,
    District,
    Marz,
    Outage,
    OutageKind,
    Report,
    ReportKind,
    SettlementKind,
    Street,
    User,
    Utility,
)
from luyska.models.report import BODY_LENGTH
from luyska.times import utc_now, yerevan_moment

type Yerevan = tuple[City, District, Street]

BODY = "Դեկտեմբերի 16-ին Մաշտոցի պող. 21 հասցեում լույս չկար 10:00-16:00։"


def make_outage() -> Outage:
    text = "Մաշտոցի պող. 1-25"
    return Outage(
        utility=Utility.POWER,
        kind=OutageKind.PLANNED,
        starts_at=yerevan_moment(date(2026, 12, 16), time(10)),
        ends_at=yerevan_moment(date(2026, 12, 16), time(16)),
        source_url="https://www.ena.am/Info.aspx?id=5&lang=1",
        raw_text=text,
        language=Language.HY,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
    )


@pytest.fixture
def user(db: SQLAlchemy) -> User:
    user = User(telegram_id=7_123_456_789)
    db.session.add(user)
    db.session.flush()
    return user


def complaint_row(user: User, **fields: Any) -> dict[str, Any]:
    """A valid `complaint` row for Core inserts, which skip the ORM's checks."""
    row = {"user_id": user.id, "addressee": "ena", "language": "hy", "body": BODY}
    return row | {"status": "draft", "created_at": utc_now(), "updated_at": utc_now()} | fields


def test_create_app_registers_the_tables(db: SQLAlchemy) -> None:
    assert {"report", "complaint"} <= set(sa.inspect(db.engine).get_table_names())


# --- reports ---------------------------------------------------------------------------------


def test_a_report_on_a_street(db: SQLAlchemy, yerevan: Yerevan, user: User) -> None:
    city, _, street = yerevan
    db.session.add(
        Report(user=user, utility=Utility.POWER, kind=ReportKind.OUTAGE, city=city, street=street)
    )
    db.session.commit()
    db.session.expunge_all()

    stored = db.session.scalar(sa.select(Report))
    assert (stored.utility, stored.kind) == (Utility.POWER, ReportKind.OUTAGE)
    assert stored.street.slug == "mashtots-avenue"
    assert stored.created_at.tzinfo is UTC
    raw = db.session.execute(sa.text("SELECT utility, kind FROM report")).one()
    assert tuple(raw) == ("power", "outage")


def test_a_village_reports_without_a_street(db: SQLAlchemy, user: User) -> None:
    village = City(
        slug="arevshat", name_hy="Արևշատ", kind=SettlementKind.VILLAGE, marz=Marz.ARMAVIR
    )
    db.session.add(Report(user=user, utility=Utility.POWER, kind=ReportKind.RESTORED, city=village))
    db.session.flush()


def test_a_report_needs_a_user_a_utility_a_kind_and_a_city(
    db: SQLAlchemy, yerevan: Yerevan, user: User
) -> None:
    """No default utility: a "no water" handler that forgets it must fail, not feed the power
    map (LUY-011 review)."""
    city, _, street = yerevan
    for report in (
        Report(utility=Utility.POWER, kind=ReportKind.OUTAGE, city=city),
        Report(user=user, kind=ReportKind.OUTAGE, city=city),
        Report(user=user, utility=Utility.POWER, city=city),
        Report(user=user, utility=Utility.POWER, kind=ReportKind.OUTAGE, street=street),
    ):
        db.session.add(report)
        with pytest.raises(IntegrityError, match=r"(?i)not[ -]null"):
            db.session.flush()
        db.session.rollback()


def test_reports_of_the_last_hour_on_a_street(db: SQLAlchemy, yerevan: Yerevan) -> None:
    """The LUY-085 threshold query: distinct accounts on one street within an hour, for one
    utility (water reports must not put a power outage on the map)."""
    city, _, street = yerevan
    now = datetime(2026, 12, 16, 8, tzinfo=UTC)
    reports = [  # (minutes ago, utility); 70 minutes is too old
        (10, Utility.POWER),
        (30, Utility.POWER),
        (50, Utility.POWER),
        (70, Utility.POWER),
        (5, Utility.WATER),
    ]
    for number, (minutes, utility) in enumerate(reports):
        db.session.add(
            Report(
                user=User(telegram_id=1000 + number),
                utility=utility,
                kind=ReportKind.OUTAGE,
                city=city,
                street=street,
                created_at=now - timedelta(minutes=minutes),
            )
        )
    db.session.flush()
    query = sa.select(sa.func.count(sa.distinct(Report.user_id))).where(
        Report.street_id == street.id,
        Report.utility == Utility.POWER,
        Report.kind == ReportKind.OUTAGE,
        Report.created_at >= now - timedelta(hours=1),
    )
    assert db.session.scalar(query) == 3


@pytest.mark.parametrize("model", [Street, City])
def test_places_with_reports_cannot_be_deleted(
    db: SQLAlchemy, yerevan: Yerevan, user: User, model: type[Street | City]
) -> None:
    city, _, street = yerevan
    db.session.add(
        Report(user=user, utility=Utility.POWER, kind=ReportKind.OUTAGE, city=city, street=street)
    )
    db.session.commit()
    if model is City:  # its district and street would refuse first
        db.session.execute(sa.update(Report).values(street_id=None))
        db.session.execute(sa.delete(Street))
        db.session.execute(sa.delete(District))
    with pytest.raises(IntegrityError, match=r"(?i)foreign key"):
        db.session.execute(sa.delete(model))
    db.session.rollback()


# --- complaints ------------------------------------------------------------------------------


def test_a_complaint_starts_as_a_draft(db: SQLAlchemy, user: User) -> None:
    outage = make_outage()
    complaint = Complaint(
        user=user, outage=outage, addressee=Addressee.ENA, language=Language.HY, body=BODY
    )
    db.session.add(complaint)
    db.session.commit()
    created = complaint.updated_at
    assert complaint.status is ComplaintStatus.DRAFT
    assert complaint.created_at.tzinfo is UTC

    complaint.status = ComplaintStatus.SENT
    db.session.commit()
    assert complaint.updated_at > created  # `onupdate`
    raw = db.session.execute(sa.text("SELECT addressee, status FROM complaint")).one()
    assert tuple(raw) == ("ena", "sent")


@pytest.mark.parametrize("addressee", list(Addressee))
def test_every_addressee_is_accepted(db: SQLAlchemy, user: User, addressee: Addressee) -> None:
    db.session.add(Complaint(user=user, addressee=addressee, language=Language.RU, body=BODY))
    db.session.flush()


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("", "body must not be blank"),
        (" \n ", "body must not be blank"),
        (None, "body must not be blank"),
        ("ա" * (BODY_LENGTH + 1), f"body must be at most {BODY_LENGTH}"),
    ],
)
def test_a_complaint_body_is_checked(body: str | None, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Complaint(addressee=Addressee.ENA, language=Language.HY, body=body)


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        ("Line one\r\nLine two\rLine three", "Line one\nLine two\nLine three"),
        ("Table:\tok", "Table:\tok"),  # tabs and line breaks stay
        ("Nul\x00 and esc\x1b[31m", "Nul and esc[31m"),  # PostgreSQL refuses NUL
        ("Pay to\u202e 0987", "Pay to 0987"),  # no reordering of what is sent
        ("Ա\u200bԲ\u00ad", "ԱԲ"),
    ],
)
def test_complaint_bodies_are_cleaned(given: str, stored: str) -> None:
    complaint = Complaint(addressee=Addressee.ENA, language=Language.HY, body=given)
    assert complaint.body == stored


def test_a_body_of_invisible_characters_is_blank() -> None:
    with pytest.raises(ValueError, match="blank"):
        Complaint(addressee=Addressee.ENA, language=Language.HY, body="\u200b\x00")


def test_the_longest_body_fits(db: SQLAlchemy, user: User) -> None:
    body = "ա" * BODY_LENGTH
    db.session.add(Complaint(user=user, addressee=Addressee.PSRC, language=Language.HY, body=body))
    db.session.flush()


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"body": "  "}, id="blank body"),
        pytest.param({"body": "a" * (BODY_LENGTH + 1)}, id="long body"),
    ],
)
def test_the_database_refuses_bad_complaints(
    db: SQLAlchemy, user: User, fields: dict[str, Any]
) -> None:
    """Core skips the ORM's checks; the CHECK constraints still refuse these rows."""
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.execute(sa.insert(Complaint.__table__).values(**complaint_row(user, **fields)))
    db.session.rollback()


@pytest.mark.parametrize("how", ["orm", "core"])
def test_a_complaint_outlives_its_outage(db: SQLAlchemy, user: User, how: str) -> None:
    """The body holds the facts; only the link goes."""
    outage = make_outage()
    complaint = Complaint(
        user=user, outage=outage, addressee=Addressee.ENA, language=Language.HY, body=BODY
    )
    db.session.add(complaint)
    db.session.commit()
    if how == "orm":
        db.session.delete(outage)
    else:
        db.session.execute(sa.delete(Outage))
    db.session.commit()
    db.session.expire_all()
    assert complaint.outage_id is None
    assert complaint.body == BODY


# --- both ------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["orm", "core"])
def test_deleting_a_user_deletes_their_reports_and_complaints(
    db: SQLAlchemy, yerevan: Yerevan, user: User, how: str
) -> None:
    """LUY-057: after deletion no row refers to the user."""
    city, _, street = yerevan
    other = User(email="anna@example.com")
    for owner in (user, other):
        db.session.add(
            Report(
                user=owner, utility=Utility.POWER, kind=ReportKind.OUTAGE, city=city, street=street
            )
        )
        db.session.add(
            Complaint(user=owner, addressee=Addressee.ENA, language=Language.HY, body=BODY)
        )
    db.session.commit()
    if how == "orm":
        db.session.delete(user)
    else:
        db.session.execute(sa.delete(User).where(User.id == user.id))
    db.session.commit()
    for model in (Report, Complaint):
        assert db.session.scalars(sa.select(model.user_id)).all() == [other.id]


LOOKUPS = [
    pytest.param(
        sa.select(Report.id).where(Report.user_id == 1, Report.created_at >= utc_now()),
        "ix_report_user_id_created_at",
        id="an account's last hour",
    ),
    pytest.param(
        sa.select(Report.id).where(Report.street_id == 1, Report.created_at >= utc_now()),
        "ix_report_street_id_created_at",
        id="a street's last hour",
    ),
    pytest.param(
        sa.select(Report.id).where(Report.city_id == 1, Report.created_at >= utc_now()),
        "ix_report_city_id_created_at",
        id="a village's last hour",
    ),
    pytest.param(
        sa.select(Report.street_id).where(Report.created_at >= utc_now()),
        "ix_report_created_at",
        id="the map's last hour on every street",
    ),
    pytest.param(
        sa.select(Complaint.id).where(Complaint.user_id == 1),
        "ix_complaint_user_id",
        id="a user's complaints",
    ),
    pytest.param(
        sa.select(Complaint.id).where(Complaint.outage_id == 1),
        "ix_complaint_outage_id",
        id="complaints about an outage",
    ),
]


@pytest.mark.parametrize(("query", "index"), LOOKUPS)
def test_lookups_use_an_index(db: SQLAlchemy, query: sa.Select, index: str) -> None:
    if db.engine.dialect.name != "sqlite":
        pytest.skip("EXPLAIN QUERY PLAN is SQLite's")
    compiled = query.compile(db.engine, compile_kwargs={"literal_binds": True})
    plan = db.session.execute(sa.text(f"EXPLAIN QUERY PLAN {compiled}")).all()
    details = " ".join(row[-1] for row in plan)
    assert f"INDEX {index} " in f"{details} ", details  # the name may end the plan
