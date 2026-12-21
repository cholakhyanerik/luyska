"""Outages: one announced or logged interruption of power, water or gas, and the places it hits.

- `Outage`: utility, kind (planned or emergency), start and end in UTC (`luyska.times`; the
  announcement's Yerevan wall time goes through `yerevan_moment()`), the original text with
  its language and source URL (`.claude/rules/python.md`: keep both for every outage), and a
  `content_hash` that is unique, so a repeated fetch finds the outage it already stored
  (`luyska.parsers.store.upsert_outages`; each source's hash says what one outage is).
  `ends_at` is None while no end is known (ENA's emergency log gives only the start);
  otherwise it is after `starts_at`. An open-ended outage drops out of the
  plain overlap test `ends_at > start`: queries add `or_(Outage.ends_at.is_(None), …)`; it stays
  open only while ENA lists it (`parsers.ena.emergency.close_unlisted`, D-053), and display
  shows "from 09:00" (`format_time_range` needs an end).
  `cancelled_at` is set when the source withdrew a planned outage before it began: the page
  still announces its day but no longer lists it (`parsers.ena.store.withdraw_unlisted`,
  D-060). A withdrawn outage is not coming: queries of live outages add
  `Outage.cancelled_at.is_(None)`; a cancellation notice (LUY-062) reads it. Listed again, the
  outage is live once more, with the same id (the upsert clears it).
  `created_at` / `updated_at` are set by the ORM and Core UPDATEs; an upsert's `set_` must set
  `updated_at` itself, and changing only the targets leaves it alone.
- `source_url` is rendered as a link, so it must be an `http(s)://` URL (the ORM refuses
  anything else, and so does a CHECK constraint): a `javascript:` URL would run in the page.
- `OutageTarget`: one place an outage hits — always a city or village; a district when the
  announcement names one; a street; and a house range on that street. The level follows from
  what is set: houses → those houses; a street without houses → the whole street
  (`whole_street`); a district without a street → the whole district; only a city → the whole
  city. `house_from` to `house_to` are inclusive numbers for range matching (a single house:
  from = to); `house_text` keeps the announcement's form («30Ա», «21-23», «2 փակ. 6»).
  `partial`: the announcement says only part of it is affected («մասնակի»), or names a lane the
  directory lacks; shown as "possibly your address".
  CHECK constraints refuse houses (numbers or text) without a street, half a range and
  reversed ranges; `house_text` is at most `HOUSE_TEXT_LENGTH` characters. Nothing
  checks that the street and district are in the target's city: the resolver (LUY-027) does.
- `UnparsedLine`: a row or address line a parser could not read (`MALFORMED`) or resolve to
  the directory (an unknown or ambiguous settlement or street, unreadable houses), with the
  line's own text, language and source URL and the outage it belongs to, if any. The text is
  for the admin to read: a line out of a planned announcement lacks its district header, so
  an alias added later (LUY-102) resolves the lines by re-parsing their outage's `raw_text`,
  then sets `resolved_at`. A partial index lists the open lines.
  `content_hash` is unique: a fetch every 30 minutes finds the line it already stored; the
  parser hashes what makes a line distinct (its text and outage, or its page for a malformed
  row). Source URL, text and hash follow the `Outage` rules; a line is at most `LINE_LENGTH`
  characters. Scraped text may name people (news sites, entrepreneurs in ENA lists): the
  admin page shows it to admins only (LUY-102).
- Deleting an outage deletes its targets, notifications and unparsed lines (database cascade);
  a complaint keeps its text and loses the link. A city, district or street that outage
  targets refer to cannot be deleted.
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
    text,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from luyska.extensions import db
from luyska.languages import Language
from luyska.models.address import City, District, Street
from luyska.times import utc_now

__all__ = [
    "HOUSE_TEXT_LENGTH",
    "LINE_LENGTH",
    "URL_LENGTH",
    "Outage",
    "OutageKind",
    "OutageTarget",
    "UnparsedLine",
    "UnparsedReason",
    "Utility",
]

URL_LENGTH: Final = 2048
HOUSE_TEXT_LENGTH: Final = 100
LINE_LENGTH: Final = 2_000  # an unparsed line; a longer one is a parser bug, not a line
_HASH_LENGTH: Final = 64  # SHA-256, hex
_HASH: Final = re.compile(rf"[0-9a-f]{{{_HASH_LENGTH}}}")
# No whitespace and no control characters (NUL fails a PostgreSQL insert, and the batch with it).
_HTTP_URL: Final = re.compile(r"https?://[^\s\x00-\x1f\x7f-\x9f]+")


class Utility(StrEnum):
    POWER = "power"
    WATER = "water"
    GAS = "gas"


class OutageKind(StrEnum):
    PLANNED = "planned"
    EMERGENCY = "emergency"


class UnparsedReason(StrEnum):
    """Why a parser stored a line instead of a target."""

    MALFORMED = "malformed"  # the row or text does not fit the source's format
    UNKNOWN_SETTLEMENT = "unknown-settlement"
    UNKNOWN_STREET = "unknown-street"
    AMBIGUOUS_STREET = "ambiguous-street"  # several streets match; none chosen
    UNREADABLE_HOUSES = "unreadable-houses"


def _source_constraints() -> tuple[CheckConstraint, ...]:
    """Source URL, original text and hash checks shared by `Outage` and `UnparsedLine`."""
    return (
        CheckConstraint(
            "substr(source_url, 1, 8) = 'https://' OR substr(source_url, 1, 7) = 'http://'",
            name="source_url_http",
        ),
        CheckConstraint("trim(raw_text) <> ''", name="raw_text_not_blank"),
        CheckConstraint(f"length(content_hash) = {_HASH_LENGTH}", name="content_hash_length"),
    )


def _http_url(key: str, url: str) -> str:
    if not isinstance(url, str) or len(url) > URL_LENGTH or not _HTTP_URL.fullmatch(url):
        raise ValueError(f"{key} must be an http(s) URL")
    return url


def _sha256_hex(key: str, value: str) -> str:
    if not isinstance(value, str) or _HASH.fullmatch(value) is None:
        raise ValueError(f"{key} must be a SHA-256 hex digest in lower case")
    return value


def _not_blank(key: str, text: str, limit: int | None = None) -> str:
    """Scraped text as it is, without NUL (PostgreSQL refuses it: one NUL on a utility page
    would fail the whole batch); never blank; at most `limit` characters when given."""
    if not isinstance(text, str) or not (text := text.replace("\x00", "")).strip():
        raise ValueError(f"{key} must not be blank")
    if limit is not None and len(text) > limit:
        raise ValueError(f"{key} must be at most {limit} characters")
    return text


class Outage(db.Model):
    """One interruption of one utility (see the module docstring)."""

    __tablename__ = "outage"
    __table_args__ = (
        UniqueConstraint("content_hash"),
        Index(None, "starts_at"),
        Index(None, "ends_at"),
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="ends_after_start"),
        *_source_constraints(),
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
    cancelled_at: Mapped[datetime | None]  # withdrawn by the source (LUY-131)

    targets: Mapped[list[OutageTarget]] = relationship(
        back_populates="outage", cascade="all, delete-orphan", passive_deletes=True
    )

    @validates("source_url")
    def _check_source_url(self, key: str, url: str) -> str:
        return _http_url(key, url)

    @validates("content_hash")
    def _check_content_hash(self, key: str, value: str) -> str:
        return _sha256_hex(key, value)

    @validates("raw_text")
    def _check_raw_text(self, key: str, text: str) -> str:
        return _not_blank(key, text)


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
        cleaned = (text or "").replace("\x00", "").strip() or None  # as `_not_blank`: no NUL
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


class UnparsedLine(db.Model):
    """A line a parser could not turn into a target (see the module docstring)."""

    __tablename__ = "unparsed_line"
    __table_args__ = (
        UniqueConstraint("content_hash"),
        Index(None, "outage_id"),
        Index(  # the open lines, for the admin review (LUY-102)
            None,
            "created_at",
            sqlite_where=text("resolved_at IS NULL"),
            postgresql_where=text("resolved_at IS NULL"),
        ),
        CheckConstraint(f"length(raw_text) <= {LINE_LENGTH}", name="raw_text_length"),
        *_source_constraints(),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    outage_id: Mapped[int | None] = mapped_column(ForeignKey("outage.id", ondelete="CASCADE"))
    reason: Mapped[UnparsedReason]
    source_url: Mapped[str] = mapped_column(String(URL_LENGTH))
    raw_text: Mapped[str] = mapped_column(Text)
    language: Mapped[Language]  # of `raw_text`
    content_hash: Mapped[str] = mapped_column(String(_HASH_LENGTH))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    resolved_at: Mapped[datetime | None]

    outage: Mapped[Outage | None] = relationship()

    @validates("source_url")
    def _check_source_url(self, key: str, url: str) -> str:
        return _http_url(key, url)

    @validates("content_hash")
    def _check_content_hash(self, key: str, value: str) -> str:
        return _sha256_hex(key, value)

    @validates("raw_text")
    def _check_raw_text(self, key: str, text: str) -> str:
        return _not_blank(key, text, LINE_LENGTH)
