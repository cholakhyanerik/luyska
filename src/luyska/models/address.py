"""Address directory: cities and villages, city districts, streets and other spellings of
street names.

- Names: Armenian (`name_hy`, required, the official form), Russian and English (`name_ru`,
  `name_en`: None until a source gives one; blank counts as None), at most `NAME_LENGTH`
  characters. `name_in(language)` falls back to Armenian.
- Each name keeps a normalised copy (`norm_hy`, `norm_ru`, `norm_en`; `StreetAlias.norm`) made
  by `luyska.addresses.normalize.normalize_name`, which lookups apply to the searched text too.
  Never write a norm yourself:
  - ORM attribute writes (constructor, `street.name_ru = …`) clean the name and set its norm
    (`@validates`);
  - every write that bypasses the attributes — Core or ORM bulk INSERT, `update()` (Core or
    ORM, also bulk by primary key), an upsert's `set_` — takes its name columns from
    `name_columns(...)`, which returns the cleaned names with their norms; an upsert sets
    `norm_*` from `excluded` together with `name_*`;
  - an INSERT that gives a name but no norm still gets one (a column default), and
    `INSERT … FROM SELECT` without norms fails on NOT NULL.
  The database refuses a blank norm and a name without its norm (or the reverse), on SQLite and
  PostgreSQL alike; it cannot tell a stale norm from a fresh one.
- Indexes serve equality lookups: cities by `norm_*`; districts and streets by (`city_id`,
  `norm_*`); street aliases by `norm`. Prefix search runs on an in-memory copy
  (`luyska.addresses.search`).
- `slug`: lower-case Latin words joined by hyphens, unique per city (cities: unique across the
  country — villages that share a name carry their marz, `norashen-ararat`; the seed checks it).
  It names the place in URLs (`/hy/yerevan/kentron/baghramyan`, LUY-039) and is the key
  the directory seed updates by (LUY-016). The ORM refuses anything else; bulk loaders check
  their own input.
- A street may cross districts: `Street.districts` (association table `street_district`).
  Nothing checks that a linked district is in the street's city: the code that links them does.
- `StreetAlias` holds other spellings of a street — old names, ENA's spellings, transliterations,
  admin entries; the street's own names are not repeated there. One alias per normalised form.
- Deleting a street deletes its aliases and district links (database cascade); deleting a
  district deletes its links; a city that still has districts or streets cannot be deleted
  (foreign key, also through the ORM), nor can a place that outage targets refer to.
- Relationships load lazily: queries that walk them for many rows use `selectinload`.
"""

import re
from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Final

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.engine.default import DefaultExecutionContext
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from luyska.addresses.normalize import normalize_name
from luyska.extensions import db
from luyska.languages import Language

__all__ = [
    "NAME_LENGTH",
    "SLUG",
    "SLUG_LENGTH",
    "AliasSource",
    "City",
    "District",
    "Marz",
    "SettlementKind",
    "Street",
    "StreetAlias",
    "name_columns",
    "street_district",
]

NAME_LENGTH: Final = 200
SLUG_LENGTH: Final = 100
SLUG: Final = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Every name column, its norm column, and whether the name is required.
_NORM_OF: Final[Mapping[str, str]] = {
    "name_hy": "norm_hy",
    "name_ru": "norm_ru",
    "name_en": "norm_en",
    "name": "norm",  # StreetAlias
}
_REQUIRED: Final = frozenset({"name_hy", "name"})


class Marz(StrEnum):
    """Armenia's ten provinces and Yerevan, which has the same status."""

    YEREVAN = "yerevan"
    ARAGATSOTN = "aragatsotn"
    ARARAT = "ararat"
    ARMAVIR = "armavir"
    GEGHARKUNIK = "gegharkunik"
    KOTAYK = "kotayk"
    LORI = "lori"
    SHIRAK = "shirak"
    SYUNIK = "syunik"
    TAVUSH = "tavush"
    VAYOTS_DZOR = "vayots-dzor"


class SettlementKind(StrEnum):
    """ENA puts an abbreviation of the kind before every settlement (`rules/parsers.md`)."""

    CITY = "city"
    VILLAGE = "village"


class AliasSource(StrEnum):
    """Where a street alias came from."""

    DIRECTORY = "directory"  # the street directory import (old and alternative names)
    ENA = "ena"  # learned from ENA's hy/ru announcements (LUY-025)
    TRANSLITERATION = "transliteration"  # generated (LUY-018)
    MANUAL = "manual"  # added by an admin (LUY-102)


def name_columns(**names: str | None) -> dict[str, str | None]:
    """The columns to write for these names — each one cleaned (trimmed, NUL removed), plus
    its norm.

    Keys are name columns (`name_hy`, `name_ru`, `name_en`; `name` for an alias). A required
    name (`name_hy`, `name`) must not be blank; an optional blank one becomes None, and so does
    its norm. Raises `ValueError` for a blank required name or a name or norm longer than
    `NAME_LENGTH`, and `KeyError` for an unknown key. Use it for every write that bypasses the
    ORM attributes (module docstring).
    """
    columns: dict[str, str | None] = {}
    for key, name in names.items():
        norm_key = _NORM_OF[key]
        cleaned = (name or "").replace("\x00", "").strip() or None  # PostgreSQL refuses NUL
        norm = None if cleaned is None else normalize_name(cleaned) or None
        if norm is None and key in _REQUIRED:
            raise ValueError(f"{key} must not be blank")
        if cleaned is not None and norm is None:
            cleaned = None  # only invisible characters: as blank as spaces
        if cleaned is not None and max(len(cleaned), len(norm or "")) > NAME_LENGTH:
            raise ValueError(f"{key} must be at most {NAME_LENGTH} characters")
        columns[key], columns[norm_key] = cleaned, norm
    return columns


def _normalized(name_key: str) -> Callable[[DefaultExecutionContext], str | None]:
    """Column default for INSERTs that give the name but not its norm (Core, bulk)."""

    def default(context: DefaultExecutionContext) -> str | None:
        name = context.get_current_parameters().get(name_key)
        return None if name is None else normalize_name(name)

    return default


def _name_constraints(*scope: str) -> tuple[Index | CheckConstraint, ...]:
    """Per language: an index on the normalised name after the columns that scope a lookup,
    a CHECK that the norm is not blank and, for an optional name, one that the name and its
    norm are both set or both NULL."""
    constraints: list[Index | CheckConstraint] = []
    for language in Language:
        name, norm = f"name_{language}", f"norm_{language}"
        constraints += [
            Index(None, *scope, norm),
            CheckConstraint(f"{norm} <> ''", name=f"{norm}_not_blank"),
        ]
        if name not in _REQUIRED:
            constraints.append(
                CheckConstraint(f"({name} IS NULL) = ({norm} IS NULL)", name=f"{name}_has_norm")
            )
    return tuple(constraints)


class NamedPlace:
    """Slug, names in three languages and their normalised copies (see the module docstring)."""

    slug: Mapped[str] = mapped_column(String(SLUG_LENGTH))
    name_hy: Mapped[str] = mapped_column(String(NAME_LENGTH))
    name_ru: Mapped[str | None] = mapped_column(String(NAME_LENGTH))
    name_en: Mapped[str | None] = mapped_column(String(NAME_LENGTH))
    norm_hy: Mapped[str] = mapped_column(String(NAME_LENGTH), default=_normalized("name_hy"))
    norm_ru: Mapped[str | None] = mapped_column(String(NAME_LENGTH), default=_normalized("name_ru"))
    norm_en: Mapped[str | None] = mapped_column(String(NAME_LENGTH), default=_normalized("name_en"))

    def name_in(self, language: Language) -> str:
        """The name to show in `language`; Armenian when there is none."""
        return getattr(self, f"name_{language}") or self.name_hy

    @validates("name_hy", "name_ru", "name_en")
    def _set_norm(self, key: str, name: str | None) -> str | None:
        columns = name_columns(**{key: name})
        setattr(self, _NORM_OF[key], columns[_NORM_OF[key]])
        return columns[key]

    @validates("slug")
    def _check_slug(self, key: str, slug: str) -> str:
        if len(slug) > SLUG_LENGTH or SLUG.fullmatch(slug) is None:
            raise ValueError(f"{key} must be lower-case Latin words joined by hyphens")
        return slug


street_district: Final = db.Table(
    "street_district",
    Column("street_id", ForeignKey("street.id", ondelete="CASCADE"), primary_key=True),
    Column("district_id", ForeignKey("district.id", ondelete="CASCADE"), primary_key=True),
    Index(None, "district_id"),  # streets of a district; the primary key serves the other way
)


class City(NamedPlace, db.Model):
    """A city or village; Yerevan is a city whose marz is Yerevan."""

    __tablename__ = "city"
    __table_args__ = (UniqueConstraint("slug"), *_name_constraints())

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[SettlementKind]
    marz: Mapped[Marz]

    # passive_deletes="all": deleting a city never touches its districts, so the foreign key
    # refuses it (the default would first set their `city_id` to NULL).
    districts: Mapped[list[District]] = relationship(back_populates="city", passive_deletes="all")


class District(NamedPlace, db.Model):
    """An administrative district of a city (Yerevan has 12)."""

    __tablename__ = "district"
    __table_args__ = (UniqueConstraint("city_id", "slug"), *_name_constraints("city_id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("city.id"))

    city: Mapped[City] = relationship(back_populates="districts")


class Street(NamedPlace, db.Model):
    """A street, avenue, lane, square or other named way; its names include the type word."""

    __tablename__ = "street"
    __table_args__ = (UniqueConstraint("city_id", "slug"), *_name_constraints("city_id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    city_id: Mapped[int] = mapped_column(ForeignKey("city.id"))

    city: Mapped[City] = relationship()  # no `City.streets`: thousands of rows, query instead
    districts: Mapped[list[District]] = relationship(
        secondary=street_district, passive_deletes=True
    )
    aliases: Mapped[list[StreetAlias]] = relationship(
        back_populates="street", cascade="all, delete-orphan", passive_deletes=True
    )


class StreetAlias(db.Model):
    """Another spelling of a street's name (see the module docstring)."""

    __tablename__ = "street_alias"
    __table_args__ = (
        UniqueConstraint("street_id", "norm"),
        Index(None, "norm"),
        CheckConstraint("norm <> ''", name="norm_not_blank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    street_id: Mapped[int] = mapped_column(ForeignKey("street.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(NAME_LENGTH))
    norm: Mapped[str] = mapped_column(String(NAME_LENGTH), default=_normalized("name"))
    language: Mapped[Language]
    source: Mapped[AliasSource]

    street: Mapped[Street] = relationship(back_populates="aliases")

    @validates("name")
    def _set_norm(self, key: str, name: str) -> str | None:  # never None: `name` is required
        columns = name_columns(**{key: name})
        self.norm = columns["norm"]
        return columns[key]
