"""Notifications: one row per alert about an outage, to one place, on one channel, in one slot.

- The row is the alert's idempotency key: unique (`place_id`, `outage_id`, `channel`, `slot`,
  `starts_at`), so a slot that runs twice (`flask send-notifications`, LUY-062) or two workers
  at once send each alert once. The slot is part of the key: the evening and the morning alert
  of one outage are two rows, and so are the instant alert (LUY-063) and the "back on" one.
  `starts_at` is the outage start the alert announced: when ENA moves an outage (the stored
  outage keeps its id, LUY-028), the new date gets its own alerts instead of "already sent".
- One message may cover several places of a user (LUY-059): it writes a row per place, and
  the sender claims all of them in one transaction (`INSERT … ON CONFLICT DO NOTHING
  RETURNING`; on PostgreSQL a failed plain INSERT aborts the transaction) and sends only the
  places it claimed, so two workers never send one user two messages.
- The sender claims an alert by inserting its row (`created_at`) before sending, sets
  `sent_at` once Telegram or the mail server accepted it, or `failed_at` when it gives up (a
  Telegram 400, a hard bounce); never both (CHECK). A row with neither is an alert that may
  not have gone out: a partial index finds them for the retry (LUY-062).
- Report-based alerts (LUY-088) have no outage and get their own key table.
- No user column: the place gives the user. No address, chat id or message text is stored.
- Deleting a place (and so a user) or an outage deletes its notifications (database cascade).
"""

from datetime import datetime
from enum import StrEnum
from typing import Final

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from luyska.extensions import db
from luyska.models.outage import Outage
from luyska.models.user import Place
from luyska.times import utc_now

__all__ = ["Channel", "Notification", "Slot"]

_OPEN: Final = "sent_at IS NULL AND failed_at IS NULL"


class Channel(StrEnum):
    TELEGRAM = "telegram"
    EMAIL = "email"


class Slot(StrEnum):
    """When, or on what event, an alert goes out."""

    EVENING = "evening"  # the evening before the outage (`Place.evening`)
    MORNING = "morning"  # the morning of its day (`Place.morning`)
    INSTANT = "instant"  # a new emergency outage, as soon as it is found (LUY-063)
    BACK_ON = "back-on"  # the supply is back (✅)


class Notification(db.Model):
    """One alert sent, or being sent (see the module docstring)."""

    __tablename__ = "notification"
    __table_args__ = (
        # also serves lookups by place_id
        UniqueConstraint("place_id", "outage_id", "channel", "slot", "starts_at"),
        Index(None, "outage_id"),
        Index(  # alerts that may not have gone out (LUY-062)
            None,
            "created_at",
            sqlite_where=text(_OPEN),
            postgresql_where=text(_OPEN),
        ),
        CheckConstraint("sent_at IS NULL OR failed_at IS NULL", name="sent_or_failed"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    place_id: Mapped[int] = mapped_column(ForeignKey("place.id", ondelete="CASCADE"))
    outage_id: Mapped[int] = mapped_column(ForeignKey("outage.id", ondelete="CASCADE"))
    channel: Mapped[Channel]
    slot: Mapped[Slot]
    starts_at: Mapped[datetime]  # the outage start this alert announced
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    sent_at: Mapped[datetime | None]
    failed_at: Mapped[datetime | None]

    place: Mapped[Place] = relationship()
    outage: Mapped[Outage] = relationship()
