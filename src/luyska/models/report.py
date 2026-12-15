"""What residents send: "no power" reports and complaints.

- `Report`: one resident's "I have no power" (`OUTAGE`) or "power is back" (`RESTORED`) for a
  utility, at a street (a village without streets: the village alone). It keeps the place,
  not a saved `Place`: the address result page reports one-off addresses too (LUY-084).
  No house: the map and the threshold work per street (LUY-085, LUY-086), and less data is
  kept. `utility` has no default: a "no water" handler that forgets it fails instead of
  feeding the power map. Indexed by user, street and city, each with `created_at`, for the
  rate limit (one per account per hour, LUY-084) and the "3 reports from one street within
  1 h" threshold, and by `created_at` alone for the map's last hour across streets (LUY-086).
- `Complaint`: a letter to a utility or the regulator (LUY-089, LUY-090) — addressee, the
  body in its language, a status the user moves along (draft → sent → answered), and the
  outage it is about. The body may name the user and their address, so it is personal data:
  it is never logged (`luyska.logs` masks server details quoting it), and it goes with the
  account. `body` is at most `BODY_LENGTH` characters and never blank; line breaks become LF,
  and controls (NUL included), invisible and direction-changing characters are removed
  (`luyska.models.text`). Collective complaints (LUY-092) add their members later.
- Deleting a user deletes their reports and complaints (database cascade, LUY-057). Deleting
  an outage keeps its complaints (their body holds the facts) and clears the link. A city or
  street that reports refer to cannot be deleted.
"""

from datetime import datetime
from enum import StrEnum
from typing import Final

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from luyska.extensions import db
from luyska.languages import Language
from luyska.models.address import City, Street
from luyska.models.outage import Outage, Utility
from luyska.models.text import clean_block
from luyska.models.user import User
from luyska.times import utc_now

__all__ = [
    "BODY_LENGTH",
    "Addressee",
    "Complaint",
    "ComplaintStatus",
    "Report",
    "ReportKind",
]

BODY_LENGTH: Final = 5_000  # a letter; raising it later is a CHECK change


class ReportKind(StrEnum):
    OUTAGE = "outage"  # «Լույս չկա» — no supply
    RESTORED = "restored"  # the supply is back


class Addressee(StrEnum):
    """Who a complaint goes to: the utilities and their regulator (LUY-089 confirms)."""

    ENA = "ena"  # Electric Networks of Armenia
    VEOLIA_JUR = "veolia-jur"
    GAZPROM_ARMENIA = "gazprom-armenia"
    PSRC = "psrc"  # Public Services Regulatory Commission


class ComplaintStatus(StrEnum):
    DRAFT = "draft"  # generated, not sent yet
    SENT = "sent"  # the user sent it
    ANSWERED = "answered"


class Report(db.Model):
    """One resident's report (see the module docstring)."""

    __tablename__ = "report"
    __table_args__ = (
        Index(None, "user_id", "created_at"),
        Index(None, "street_id", "created_at"),
        Index(None, "city_id", "created_at"),
        Index(None, "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"))
    utility: Mapped[Utility]
    kind: Mapped[ReportKind]
    city_id: Mapped[int] = mapped_column(ForeignKey("city.id"))
    street_id: Mapped[int | None] = mapped_column(ForeignKey("street.id"))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    user: Mapped[User] = relationship()
    city: Mapped[City] = relationship()
    street: Mapped[Street | None] = relationship()


class Complaint(db.Model):
    """A complaint letter (see the module docstring)."""

    __tablename__ = "complaint"
    __table_args__ = (
        Index(None, "user_id"),
        Index(None, "outage_id"),
        CheckConstraint("trim(body) <> ''", name="body_not_blank"),
        CheckConstraint(f"length(body) <= {BODY_LENGTH}", name="body_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"))
    outage_id: Mapped[int | None] = mapped_column(ForeignKey("outage.id", ondelete="SET NULL"))
    addressee: Mapped[Addressee]
    language: Mapped[Language]  # of `body`
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[ComplaintStatus] = mapped_column(default=ComplaintStatus.DRAFT)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)

    user: Mapped[User] = relationship()
    outage: Mapped[Outage | None] = relationship()

    @validates("body")
    def _check_body(self, key: str, body: str) -> str:
        body = clean_block(body) if isinstance(body, str) else ""
        if not body.strip():
            raise ValueError(f"{key} must not be blank")
        if len(body) > BODY_LENGTH:
            raise ValueError(f"{key} must be at most {BODY_LENGTH} characters")
        return body
