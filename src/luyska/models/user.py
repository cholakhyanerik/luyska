"""Accounts and the places they follow.

- `User` (table `user_account`: `user` is reserved in PostgreSQL, where a raw
  `SELECT … FROM user` silently reads the session user instead): one account across the site
  and the bot (LUY-056). It signs in with Telegram (`telegram_id`), email (`email`) or both,
  so at least one is set (CHECK). Both are unique; the unique constraints index the sign-in
  lookups. `telegram_id` is a positive 64-bit integer (Telegram ids pass 2³¹).
- `email` is a sign-in credential, so it holds only an address whose owner proved it by
  clicking a magic link (LUY-055, LUY-056, LUY-061): no code stores a typed address, or a
  stranger could claim someone's address first and receive their sign-in links. Emails are
  ASCII, stored by `normalize_email` (trimmed, lower case — one account per address whatever
  the case), which the ORM applies on every write and a CHECK backs; look up with
  `normalize_email(text)`, and send mail only to the stored `user.email`, never the typed text.
- `language` is the user's choice (hy/ru/en, default hy); `plan` the tariff (free; business
  after 1.0); `active` is the account-wide switch: False stops every alert on every channel.
  A blocked bot is not a switched-off account: the Telegram sender records it for Telegram
  alone (LUY-060), so email alerts go on. Personal data stays minimal (no name, phone or
  apartment) and never reaches logs: the model's `repr` shows only the id.
- `Place`: one address a user follows, at city, district, street or house level. As with
  `OutageTarget` (D-033), the level follows from what is set — a house → that house; a street
  without a house → the whole street; a district without a street → the whole district; only a
  city → the whole city — and `level` is derived, never stored (on a loaded place, changed
  relationships count after the flush). `house` keeps the user's form («30Ա», «21/2»);
  matching parses it with the house-number parser (LUY-020, LUY-058). A house needs a street
  (CHECK). Nothing checks that the street and district are in the place's city, or that a
  user follows an address once: the add-place service does (LUY-049, LUY-056).
- `label` («Տուն», «Ծնողներ») is optional and fits an inline button (24 characters, design
  system p. 23). Labels and houses are one line of an alert: controls and whitespace runs
  become one space, invisible and direction-changing characters are removed (`_one_line`).
  Stored raw otherwise: escaping is the renderer's job (Jinja, the Telegram parse mode).
- `power` / `water` / `gas` are the utilities followed (one column per `Utility` member, at
  least one set, CHECK); `evening` / `morning` choose the alert slots (the evening before, the
  morning of the day; both off leaves `/today` and the site).
- Deleting a user deletes their places (database cascade, LUY-057); every table that refers to
  `user_account` cascades too (a test walks the schema). A city, district or street that places
  refer to cannot be deleted. Places are indexed by user, city, district and street (the
  matcher looks them up by each, LUY-058).
"""

import re
from datetime import datetime
from enum import StrEnum
from typing import Final

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ColumnElement,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    case,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import InstrumentedAttribute, Mapped, mapped_column, relationship, validates

from luyska.extensions import db
from luyska.languages import DEFAULT_LANGUAGE, Language
from luyska.models.address import City, District, Street
from luyska.models.outage import Utility
from luyska.times import utc_now

__all__ = [
    "EMAIL_LENGTH",
    "HOUSE_LENGTH",
    "LABEL_LENGTH",
    "Place",
    "PlaceLevel",
    "Plan",
    "User",
    "normalize_email",
]

EMAIL_LENGTH: Final = 254  # RFC 5321: the longest address a mail server accepts
LABEL_LENGTH: Final = 24  # an inline button's label (bot.md)
HOUSE_LENGTH: Final = 20
# ASCII only, so lower-casing never maps a look-alike onto another address (the Kelvin sign
# «K» lower-cases to «k») and SQLite and PostgreSQL `lower()` agree. Local part: the WHATWG
# `<input type=email>` characters without `/` and `=`, which no person's address uses
# (`luyska.logs` masks exactly these); nothing that splits a recipient list (`,` `;` `<>`
# quotes, parentheses). Domain: LDH labels, at least two (an IDN domain in punycode).
_EMAIL_LOCAL: Final = r"[A-Za-z0-9.!#$%&'*+?^_`{|}~-]+"
_DOMAIN_LABEL: Final = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_EMAIL: Final = re.compile(rf"{_EMAIL_LOCAL}@{_DOMAIN_LABEL}(?:\.{_DOMAIN_LABEL})+")
# Labels and houses: controls become spaces (a newline would break an alert's line); invisible
# and direction-changing characters go (they reorder a line or hide a difference: «21​»
# is not house 21), and so do lone surrogates (UTF-8 cannot store them). ZWJ and ZWNJ stay:
# emoji sequences and some scripts need them.
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_INVISIBLE: Final = re.compile("[­؜​‎‏‪-‮⁠-⁤⁦-⁩﻿\ud800-\udfff]")


class Plan(StrEnum):
    """The account's tariff: free (3 places, LUY-053) or business (after 1.0)."""

    FREE = "free"
    BUSINESS = "business"


class PlaceLevel(StrEnum):
    """How much of the map a place covers; derived from its columns (see the docstring)."""

    CITY = "city"
    DISTRICT = "district"
    STREET = "street"
    HOUSE = "house"


def normalize_email(email: str | None) -> str | None:
    """The stored form of an email address: trimmed and lower-cased; blank → None.

    Raises `ValueError` for anything but an ASCII `local@domain.tld` (see `_EMAIL`) or for
    more than `EMAIL_LENGTH` characters. Sign-in lookups compare `User.email` with this
    function's result; mail goes to the stored address, never to the typed text.
    """
    cleaned = (email or "").strip()
    if not cleaned:
        return None
    if len(cleaned) > EMAIL_LENGTH or _EMAIL.fullmatch(cleaned) is None:
        raise ValueError("email must be an ASCII address of the form local@domain.tld")
    return cleaned.lower()  # ASCII: the length stays the same


def _one_line(text: str | None, key: str, limit: int) -> str | None:
    """User text for one line of a message: invisible characters removed, controls and
    whitespace runs as one space, trimmed; blank → None; longer than `limit` → `ValueError`."""
    visible = _INVISIBLE.sub("", _CONTROL.sub(" ", text or ""))
    cleaned = " ".join(visible.split()) or None
    if cleaned is not None and len(cleaned) > limit:
        raise ValueError(f"{key} must be at most {limit} characters")
    return cleaned


class User(db.Model):
    """An account (see the module docstring)."""

    __tablename__ = "user_account"
    __table_args__ = (
        UniqueConstraint("telegram_id"),
        UniqueConstraint("email"),
        CheckConstraint("telegram_id IS NOT NULL OR email IS NOT NULL", name="has_sign_in"),
        CheckConstraint("telegram_id > 0", name="telegram_id_positive"),
        CheckConstraint("trim(email) <> ''", name="email_not_blank"),
        CheckConstraint("email = lower(email)", name="email_lower_case"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger)
    email: Mapped[str | None] = mapped_column(String(EMAIL_LENGTH))
    language: Mapped[Language] = mapped_column(default=DEFAULT_LANGUAGE)
    plan: Mapped[Plan] = mapped_column(default=Plan.FREE)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    places: Mapped[list[Place]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Place.id",
    )

    @validates("email")
    def _normalize_email(self, key: str, email: str | None) -> str | None:
        return normalize_email(email)

    @validates("telegram_id")
    def _check_telegram_id(self, key: str, telegram_id: int | None) -> int | None:
        if telegram_id is None:
            return None
        if type(telegram_id) is not int or not 0 < telegram_id < 2**63:
            raise ValueError(f"{key} must be a positive 64-bit integer")
        return telegram_id


class Place(db.Model):
    """One address a user follows (see the module docstring)."""

    __tablename__ = "place"
    __table_args__ = (
        Index(None, "user_id"),
        Index(None, "city_id"),
        Index(None, "district_id"),
        Index(None, "street_id"),
        CheckConstraint("house IS NULL OR street_id IS NOT NULL", name="house_needs_street"),
        CheckConstraint("power OR water OR gas", name="follows_a_utility"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"))
    label: Mapped[str | None] = mapped_column(String(LABEL_LENGTH))
    city_id: Mapped[int] = mapped_column(ForeignKey("city.id"))
    district_id: Mapped[int | None] = mapped_column(ForeignKey("district.id"))
    street_id: Mapped[int | None] = mapped_column(ForeignKey("street.id"))
    house: Mapped[str | None] = mapped_column(String(HOUSE_LENGTH))
    power: Mapped[bool] = mapped_column(default=True)
    water: Mapped[bool] = mapped_column(default=False)
    gas: Mapped[bool] = mapped_column(default=False)
    evening: Mapped[bool] = mapped_column(default=True)
    morning: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)

    user: Mapped[User] = relationship(back_populates="places")
    city: Mapped[City] = relationship()
    district: Mapped[District | None] = relationship()
    street: Mapped[Street | None] = relationship()

    @validates("label")
    def _clean_label(self, key: str, label: str | None) -> str | None:
        return _one_line(label, key, LABEL_LENGTH)

    @validates("house")
    def _clean_house(self, key: str, house: str | None) -> str | None:
        return _one_line(house, key, HOUSE_LENGTH)

    @classmethod
    def follows(cls, utility: Utility) -> InstrumentedAttribute[bool]:
        """The column that says whether a place follows `utility`: `Place.follows(u)` in a
        query, `getattr(place, u)` on a row (`utilities` gives them all)."""
        return getattr(cls, utility.value)

    @property
    def utilities(self) -> frozenset[Utility]:
        """The utilities this place follows."""
        return frozenset(utility for utility in Utility if getattr(self, utility.value))

    @hybrid_property
    def level(self) -> PlaceLevel:
        """City, district, street or house: the narrowest part that is set."""
        # Ids first: no query for a loaded place; relationships cover unflushed ones.
        if self.house is not None:
            return PlaceLevel.HOUSE
        if self.street_id is not None or self.street is not None:
            return PlaceLevel.STREET
        if self.district_id is not None or self.district is not None:
            return PlaceLevel.DISTRICT
        return PlaceLevel.CITY

    @level.inplace.expression
    @classmethod
    def _level_expression(cls) -> ColumnElement[str]:
        return case(
            (cls.house.is_not(None), PlaceLevel.HOUSE.value),
            (cls.street_id.is_not(None), PlaceLevel.STREET.value),
            (cls.district_id.is_not(None), PlaceLevel.DISTRICT.value),
            else_=PlaceLevel.CITY.value,
        )
