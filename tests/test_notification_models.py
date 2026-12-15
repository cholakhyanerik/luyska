"""Notification model (LUY-011): one row per alert, unique per place, outage, channel and slot."""

import hashlib
from datetime import UTC, date, time, timedelta

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError

from luyska.languages import Language
from luyska.models import (
    Channel,
    City,
    District,
    Notification,
    Outage,
    OutageKind,
    Place,
    Slot,
    Street,
    User,
    Utility,
)
from luyska.times import utc_now, yerevan_moment

DAY = date(2026, 12, 16)


def make_outage(text: str = "Մաշտոցի պող. 1-15") -> Outage:
    return Outage(
        utility=Utility.POWER,
        kind=OutageKind.PLANNED,
        starts_at=yerevan_moment(DAY, time(10)),
        ends_at=yerevan_moment(DAY, time(16)),
        source_url="https://www.ena.am/Info.aspx?id=5&lang=1",
        raw_text=text,
        language=Language.HY,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
    )


def alert(place: Place, outage: Outage, channel: Channel, slot: Slot) -> Notification:
    """A claimed alert announcing the outage's current start."""
    return Notification(
        place=place, outage=outage, channel=channel, slot=slot, starts_at=outage.starts_at
    )


@pytest.fixture
def place_and_outage(
    db: SQLAlchemy, yerevan: tuple[City, District, Street]
) -> tuple[Place, Outage]:
    city, _, street = yerevan
    place = Place(user=User(telegram_id=7_123_456_789), city=city, street=street, house="21")
    outage = make_outage()
    db.session.add_all([place, outage])
    db.session.flush()
    return place, outage


def test_create_app_registers_the_notification_table(db: SQLAlchemy) -> None:
    assert "notification" in sa.inspect(db.engine).get_table_names()


def test_every_slot_and_channel_is_its_own_alert(
    db: SQLAlchemy, place_and_outage: tuple[Place, Outage]
) -> None:
    """The evening and the morning alert of one outage are two rows (review of LUY-010)."""
    place, outage = place_and_outage
    for channel in Channel:
        for slot in Slot:
            db.session.add(alert(place, outage, channel, slot))
    db.session.commit()
    db.session.expunge_all()

    stored = db.session.scalars(sa.select(Notification)).all()
    assert len(stored) == len(Channel) * len(Slot)
    first = stored[0]
    assert first.created_at.tzinfo is UTC
    assert first.sent_at is None
    assert first.place.house == "21"
    raw = db.session.execute(sa.text("SELECT DISTINCT slot FROM notification ORDER BY slot"))
    assert raw.scalars().all() == ["back-on", "evening", "instant", "morning"]


def test_an_alert_is_stored_once(db: SQLAlchemy, place_and_outage: tuple[Place, Outage]) -> None:
    """A slot that runs twice, or two workers at once, cannot send an alert twice (LUY-062)."""
    place, outage = place_and_outage
    first = alert(place, outage, Channel.TELEGRAM, Slot.EVENING)
    db.session.add(first)
    db.session.commit()
    again = alert(place, outage, Channel.TELEGRAM, Slot.EVENING)
    db.session.add(again)
    with pytest.raises(IntegrityError, match=r"(?i)unique"):
        db.session.flush()
    db.session.rollback()


def test_a_moved_outage_gets_new_alerts(
    db: SQLAlchemy, place_and_outage: tuple[Place, Outage]
) -> None:
    """Regression (LUY-011 review): ENA moves an outage after its evening alert went out; the
    stored outage keeps its id (LUY-028), and the new date must get its own evening alert
    instead of "already sent"."""
    place, outage = place_and_outage
    db.session.add(alert(place, outage, Channel.TELEGRAM, Slot.EVENING))
    db.session.commit()
    outage.starts_at += timedelta(days=2)
    outage.ends_at += timedelta(days=2)
    db.session.add(alert(place, outage, Channel.TELEGRAM, Slot.EVENING))
    db.session.commit()
    announced = db.session.scalars(sa.select(Notification.starts_at).order_by(Notification.id))
    assert [moment.date() for moment in announced] == [date(2026, 12, 16), date(2026, 12, 18)]


def test_other_places_and_outages_get_their_own_alerts(
    db: SQLAlchemy, place_and_outage: tuple[Place, Outage]
) -> None:
    place, outage = place_and_outage
    other_place = Place(user=place.user, city=place.city, label="Ծնողներ")
    other_outage = make_outage("Մաշտոցի պող. 30")
    for p, o in [(place, outage), (other_place, outage), (place, other_outage)]:
        db.session.add(alert(p, o, Channel.EMAIL, Slot.MORNING))
    db.session.flush()


def test_open_alerts_are_neither_sent_nor_failed(
    db: SQLAlchemy, place_and_outage: tuple[Place, Outage]
) -> None:
    place, outage = place_and_outage
    sent, failed, open_ = (alert(place, outage, Channel.EMAIL, slot) for slot in list(Slot)[:3])
    db.session.add_all([sent, failed, open_])
    db.session.flush()
    sent.sent_at = failed.failed_at = utc_now()
    db.session.flush()
    query = sa.select(Notification.id).where(
        Notification.sent_at.is_(None), Notification.failed_at.is_(None)
    )
    assert db.session.scalars(query).all() == [open_.id]


def test_an_alert_is_not_both_sent_and_failed(
    db: SQLAlchemy, place_and_outage: tuple[Place, Outage]
) -> None:
    place, outage = place_and_outage
    note = alert(place, outage, Channel.TELEGRAM, Slot.MORNING)
    note.sent_at = note.failed_at = utc_now()
    db.session.add(note)
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.flush()
    db.session.rollback()


def test_sent_at_marks_a_delivered_alert(
    db: SQLAlchemy, place_and_outage: tuple[Place, Outage]
) -> None:
    place, outage = place_and_outage
    note = alert(place, outage, Channel.TELEGRAM, Slot.INSTANT)
    db.session.add(note)
    db.session.commit()
    note.sent_at = note.created_at
    db.session.commit()
    unsent = sa.select(Notification.id).where(Notification.sent_at.is_(None))
    assert db.session.scalars(unsent).all() == []


@pytest.mark.parametrize("deleted", ["place", "user", "outage"])
@pytest.mark.parametrize("how", ["orm", "core"])
def test_notifications_go_with_their_place_user_or_outage(
    db: SQLAlchemy, place_and_outage: tuple[Place, Outage], deleted: str, how: str
) -> None:
    place, outage = place_and_outage
    db.session.add(alert(place, outage, Channel.TELEGRAM, Slot.EVENING))
    db.session.commit()
    row = {"place": place, "user": place.user, "outage": outage}[deleted]
    if how == "orm":
        db.session.delete(row)
    else:
        db.session.execute(sa.delete(type(row)).where(type(row).id == row.id))
    db.session.commit()
    assert db.session.scalar(sa.select(sa.func.count()).select_from(Notification)) == 0


@pytest.mark.parametrize(
    ("query", "index"),
    [
        pytest.param(
            sa.select(Notification.id).where(Notification.outage_id == 1),
            "ix_notification_outage_id",
            id="by outage",
        ),
        pytest.param(
            sa.select(Notification.id).where(Notification.place_id == 1),
            "sqlite_autoindex_notification_1",  # the unique key leads with place_id
            id="by place",
        ),
        pytest.param(
            sa.select(Notification.id).where(
                Notification.sent_at.is_(None),
                Notification.failed_at.is_(None),
                Notification.created_at < utc_now(),
            ),
            "ix_notification_created_at",  # partial: open alerts only
            id="open alerts to retry",
        ),
    ],
)
def test_lookups_use_an_index(db: SQLAlchemy, query: sa.Select, index: str) -> None:
    if db.engine.dialect.name != "sqlite":
        pytest.skip("EXPLAIN QUERY PLAN is SQLite's")
    compiled = query.compile(db.engine, compile_kwargs={"literal_binds": True})
    plan = db.session.execute(sa.text(f"EXPLAIN QUERY PLAN {compiled}")).all()
    details = " ".join(row[-1] for row in plan)
    assert f"INDEX {index} " in f"{details} ", details  # the name may end the plan
