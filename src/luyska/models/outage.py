"""Outages: one announced or logged interruption of power, water or gas, and the places it hits.

- `Outage`: utility, kind (planned or emergency), start and end in UTC (`luyska.times`; the
  announcement's Yerevan wall time goes through `yerevan_moment()`), the original text with
  its language and source URL (`.claude/rules/python.md`: keep both for every outage), and a
  `content_hash` that is unique, so a repeated fetch finds the outage it already stored
  (upsert rules: LUY-028). `ends_at` is None while no end is known (ENA's emergency log gives
  only the start); otherwise it is after `starts_at`. An open-ended outage drops out of the
  plain overlap test `ends_at > start`: queries add `or_(Outage.ends_at.is_(None), …)` and an
  expiry rule (LUY-024), and display shows "from 09:00" (`format_time_range` needs an end).
  `created_at` / `updated_at` are set by the ORM and Core UPDATEs; an upsert's `set_` must set
  `updated_at` itself, and changing only the targets leaves it alone.
- `source_url` is rendered as a link, so it must be an `http(s)://` URL (the ORM refuses
  anything else, and so does a CHECK constraint): a `javascript:` URL would run in the page.
- `OutageTarget`: one place an outage hits — always a city or village; a district when the
  announcement names one; a street; and a house range on that street. The level follows from
  what is set: houses → those houses; a street without houses → the whole street
  (`whole_street`); a district without a street → the whole district; only a city → the whole
  city. `house_from` to `house_to` are inclusive numbers for range matching (a single house:
  from = to); `house_text` keeps the announcement's form («30Ա», «21-23»). `partial`: the
  announcement says only part of it is affected («մասնակի»), shown as "possibly your address".
  CHECK constraints refuse houses (numbers or text) without a street, half a range and
  reversed ranges; `house_text` is at most `HOUSE_TEXT_LENGTH` characters. Nothing
  checks that the street and district are in the target's city: the resolver (LUY-027) does.
- Deleting an outage deletes its targets (database cascade). A city, district or street that
  outage targets refer to cannot be deleted.
"""

import re
from datetime import datetime
from enum import StrEnum
from typing import Final

from sqlalchemy import (
    CheckConstraint,
    ColumnElement,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    and_,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from luyska.extensions import db
from luyska.languages import Language
from luyska.models.address import City, District, Street
from luyska.times import utc_now

__all__ = [
    "HOUSE_TEXT_LENGTH",
    "URL_LENGTH",
    "Outage",
    "OutageKind",
    "OutageTarget",
    "Utility",
]

URL_LENGTH: Final = 2048
HOUSE_TEXT_LENGTH: Final = 100
_HASH_LENGTH: Final = 64  # SHA-256, hex
_HASH: Final = re.compile(rf"[0-9a-f]{{{_HASH_LENGTH}}}")
_HTTP_URL: Final = re.compile(r"https?://\S+")


class Utility(StrEnum):
    POWER = "power"
    WATER = "water"
    GAS = "gas"


class OutageKind(StrEnum):
    PLANNED = "planned"
    EMERGENCY = "emergency"


class Outage(db.Model):
    """One interruption of one utility (see the module docstring)."""

    __tablename__ = "outage"
    __table_args__ = (
        UniqueConstraint("content_hash"),
        Index(None, "starts_at"),
        Index(None, "ends_at"),
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="ends_after_start"),
        CheckConstraint(
            "substr(source_url, 1, 8) = 'https://' OR substr(source_url, 1, 7) = 'http://'",
            name="source_url_http",
        ),
        CheckConstraint("trim(raw_text) <> ''", name="raw_text_not_blank"),
        CheckConstraint(f"length(content_hash) = {_HASH_LENGTH}", name="content_hash_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    utility: Mapped[Utility]
    kind: Mapped[OutageKind]
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime | None]
    source_url: Mapped[str] = mapped_column(String(URL_LENGTH))
    raw_text: Mapped[str] = mapped_column(Text)
    language: Mapped[Language]  # of `raw_text`
    content_hash: Mapped[str] = mapped_column(String(_HASH_LENGTH))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now)

    targets: Mapped[list[OutageTarget]] = relationship(
        back_populates="outage", cascade="all, delete-orphan", passive_deletes=True
    )

    @validates("source_url")
    def _check_source_url(self, key: str, url: str) -> str:
        if not isinstance(url, str) or len(url) > URL_LENGTH or not _HTTP_URL.fullmatch(url):
            raise ValueError(f"{key} must be an http(s) URL")
        return url

    @validates("content_hash")
    def _check_content_hash(self, key: str, value: str) -> str:
        if not isinstance(value, str) or _HASH.fullmatch(value) is None:
            raise ValueError(f"{key} must be a SHA-256 hex digest in lower case")
        return value

    @validates("raw_text")
    def _check_raw_text(self, key: str, text: str) -> str:
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{key} must not be blank")
        return text


class OutageTarget(db.Model):
    """One place an outage hits (see the module docstring)."""

    __tablename__ = "outage_target"
    __table_args__ = (
        Index(None, "outage_id"),
        Index(None, "city_id"),
        Index(None, "district_id"),
        Index(None, "street_id"),
        CheckConstraint(
            "(house_from IS NULL AND house_text IS NULL) OR street_id IS NOT NULL",
            name="houses_need_street",
        ),
        CheckConstraint("(house_from IS NULL) = (house_to IS NULL)", name="house_range_complete"),
        CheckConstraint(
            "house_from IS NULL OR (house_from >= 1 AND house_from <= house_to)",
            name="house_range_ordered",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    outage_id: Mapped[int] = mapped_column(ForeignKey("outage.id", ondelete="CASCADE"))
    city_id: Mapped[int] = mapped_column(ForeignKey("city.id"))
    district_id: Mapped[int | None] = mapped_column(ForeignKey("district.id"))
    street_id: Mapped[int | None] = mapped_column(ForeignKey("street.id"))
    house_from: Mapped[int | None]
    house_to: Mapped[int | None]
    house_text: Mapped[str | None] = mapped_column(String(HOUSE_TEXT_LENGTH))
    partial: Mapped[bool] = mapped_column(default=False)

    outage: Mapped[Outage] = relationship(back_populates="targets")
    city: Mapped[City] = relationship()
    district: Mapped[District | None] = relationship()
    street: Mapped[Street | None] = relationship()

    @validates("house_text")
    def _check_house_text(self, key: str, text: str | None) -> str | None:
        cleaned = (text or "").strip() or None
        if cleaned is not None and len(cleaned) > HOUSE_TEXT_LENGTH:
            raise ValueError(f"{key} must be at most {HOUSE_TEXT_LENGTH} characters")
        return cleaned

    @hybrid_property
    def whole_street(self) -> bool:
        """A street without house numbers: every house on it is hit."""
        # The id first: no query for a loaded target; the relationship covers unflushed ones.
        has_street = self.street_id is not None or self.street is not None
        return has_street and self.house_from is None

    @whole_street.inplace.expression
    @classmethod
    def _whole_street_expression(cls) -> ColumnElement[bool]:
        return and_(cls.street_id.is_not(None), cls.house_from.is_(None))
