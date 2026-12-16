"""Address directory models (LUY-008): City, District, Street, StreetAlias."""

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import selectinload

from luyska.addresses.normalize import normalize_name
from luyska.languages import Language
from luyska.models import (
    AliasSource,
    City,
    District,
    Marz,
    SettlementKind,
    Street,
    StreetAlias,
    name_columns,
    street_district,
)
from luyska.models.address import NAME_LENGTH, SLUG_LENGTH

type AssertUsesIndex = Callable[[sa.Select, str], None]  # the fixture (conftest.py)

ADDRESS_TABLES = {"city", "district", "street", "street_alias", "street_district"}


def make_city(slug: str = "yerevan", **names: str) -> City:
    return City(
        slug=slug,
        name_hy=names.get("name_hy", "Երևան"),
        name_ru=names.get("name_ru", "Ереван"),
        name_en=names.get("name_en", "Yerevan"),
        kind=SettlementKind.CITY,
        marz=Marz.YEREVAN,
    )


def make_street(city: City, slug: str = "baghramyan-avenue", **names: str | None) -> Street:
    return Street(
        city=city,
        slug=slug,
        name_hy=names.get("name_hy", "Բաղրամյան պողոտա"),
        name_ru=names.get("name_ru", "проспект Баграмяна"),
        name_en=names.get("name_en", "Baghramyan Avenue"),
    )


def count(db: SQLAlchemy, table: sa.Table) -> int:
    return db.session.scalar(sa.select(sa.func.count()).select_from(table))


def test_create_app_registers_the_address_tables(db: SQLAlchemy) -> None:
    assert db.metadata.tables.keys() >= ADDRESS_TABLES
    assert set(sa.inspect(db.engine).get_table_names()) >= ADDRESS_TABLES


def test_names_get_normalised_copies(db: SQLAlchemy) -> None:
    city = make_city(name_hy=" Երևան ", name_en="  ")
    street = make_street(city, name_ru="ПРОСПЕКТ  Баграмяна")
    alias = StreetAlias(name=" БАГРАМЯНА пр. ", language=Language.RU, source=AliasSource.ENA)
    street.aliases.append(alias)
    db.session.add(street)
    db.session.commit()
    assert (city.name_hy, city.norm_hy) == ("Երևան", "երեվան")
    assert (city.name_en, city.norm_en) == (None, None)  # blank means "no name"
    assert street.norm_ru == "проспект баграмяна"
    assert (alias.name, alias.norm) == ("БАГРАМЯНА пр.", "баграмяна пр.")


def test_changing_a_name_changes_its_norm(db: SQLAlchemy) -> None:
    street = make_street(make_city())
    db.session.add(street)
    db.session.commit()
    street.name_hy = "Մարշալ Բաղրամյան պողոտա"
    street.name_ru = None
    db.session.commit()
    stored = db.session.execute(
        sa.select(Street.norm_hy, Street.norm_ru).where(Street.id == street.id)
    ).one()
    assert tuple(stored) == ("մարշալ բաղրամյան պողոտա", None)


@pytest.mark.parametrize("name", ["", "   ", None])
def test_a_place_needs_an_armenian_name(db: SQLAlchemy, name: str | None) -> None:
    with pytest.raises(ValueError, match="name_hy"):
        make_city(name_hy=name)  # type: ignore[arg-type]


def test_an_alias_needs_a_name() -> None:
    with pytest.raises(ValueError, match="name"):
        StreetAlias(name=" ", language=Language.HY, source=AliasSource.MANUAL)


def test_core_and_bulk_inserts_fill_in_the_norms(db: SQLAlchemy) -> None:
    """Seeders and parsers insert in bulk, which skips `@validates`; the column default
    normalises instead."""
    city = make_city()
    db.session.add(city)
    db.session.flush()
    db.session.execute(  # ORM bulk INSERT
        sa.insert(Street),
        [{"city_id": city.id, "slug": "abovyan-street", "name_hy": "Աբովյան փողոց"}],
    )
    db.session.execute(  # Core INSERT
        sa.insert(Street.__table__).values(
            city_id=city.id, slug="agayan-street", name_hy="Աղայան փողոց", name_ru="ул. АГАЯНА"
        )
    )
    street_id = db.session.scalar(sa.select(Street.id).where(Street.slug == "agayan-street"))
    db.session.execute(
        sa.insert(StreetAlias),
        [{"street_id": street_id, "name": "АГАЯН", "language": "ru", "source": "ena"}],
    )
    rows = db.session.execute(sa.select(Street.slug, Street.norm_hy, Street.norm_ru)).all()
    assert sorted(map(tuple, rows)) == [
        ("abovyan-street", "աբովյան փողոց", None),
        ("agayan-street", "աղայան փողոց", "ул. агаяна"),
    ]
    assert db.session.scalar(sa.select(StreetAlias.norm)) == "агаян"


def test_scraped_names_with_nul_characters_are_stored(db: SQLAlchemy) -> None:
    """LUY-120 review: names reach the directory from scraped pages, and PostgreSQL refuses NUL
    in text — one would fail the whole import. End to end, through the database."""
    city = make_city()
    street = make_street(city, name_ru="проспект\x00 Баграмяна")
    street.aliases.append(
        StreetAlias(name="Баграмяна\x00", language=Language.RU, source=AliasSource.ENA)
    )
    db.session.add(street)
    db.session.commit()
    db.session.expunge_all()
    assert db.session.scalar(sa.select(Street.name_ru)) == "проспект Баграмяна"
    assert db.session.scalar(sa.select(StreetAlias.name)) == "Баграмяна"


def test_name_columns_clean_names_and_add_their_norms() -> None:
    assert name_columns(name_hy=" Երևան ", name_ru="", name_en="\u200b") == {
        "name_hy": "Երևան",
        "norm_hy": "երեվան",
        "name_ru": None,
        "norm_ru": None,
        "name_en": None,  # only an invisible character: blank
        "norm_en": None,
    }
    assert name_columns(name="БАГРАМЯНА") == {"name": "БАГРАМЯНА", "norm": "баграмяна"}
    assert name_columns(name="Բաղ\x00րամյան\x00") == {"name": "Բաղրամյան", "norm": "բաղրամյան"}


@pytest.mark.parametrize(
    ("names", "error"),
    [
        ({"name_hy": "  "}, "name_hy must not be blank"),
        ({"name_hy": None}, "name_hy must not be blank"),
        ({"name": "\u00ad"}, "name must not be blank"),
        ({"name_ru": "ы" * (NAME_LENGTH + 1)}, "at most"),
        ({"name_en": "\ufdfa" * 12}, "at most"),  # 12 characters, a norm of 216
    ],
)
def test_name_columns_refuse_blank_required_and_long_names(
    names: dict[str, str | None], error: str
) -> None:
    with pytest.raises(ValueError, match=error):
        name_columns(**names)


def test_name_columns_refuse_unknown_columns() -> None:
    with pytest.raises(KeyError):
        name_columns(slug="yerevan")


@pytest.mark.parametrize(
    "names",
    [
        {"name_hy": "   "},  # norm ""
        {"name_hy": "Աբովյան", "name_ru": ""},  # norm_ru ""
        {"name_hy": "Աբովյան", "norm_hy": "աբովյան", "name_en": "Abovyan", "norm_en": None},
    ],
)
def test_the_database_refuses_blank_or_missing_norms(
    db: SQLAlchemy, names: dict[str, str | None]
) -> None:
    """Writes that bypass the ORM and `name_columns()` are still caught when a norm is blank
    or missing (a stale one cannot be detected). Core passes an explicit None through; an ORM
    bulk INSERT would replace it with the column default."""
    city = make_city()
    db.session.add(city)
    db.session.flush()
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.execute(sa.insert(Street.__table__).values(city_id=city.id, slug="x", **names))
    db.session.rollback()


def test_bulk_updates_by_primary_key_take_names_from_name_columns(db: SQLAlchemy) -> None:
    street = make_street(make_city(), name_ru=None)
    db.session.add(street)
    db.session.commit()
    db.session.execute(sa.update(Street), [{"id": street.id, **name_columns(name_ru="Туманяна")}])
    stored = db.session.execute(sa.select(Street.name_ru, Street.norm_ru)).one()
    assert tuple(stored) == ("Туманяна", "туманяна")


def test_an_upsert_by_slug_rewrites_names_and_norms(db: SQLAlchemy) -> None:
    """The seed's pattern (LUY-016): insert or update by (city, slug), norms set with names."""
    insert = {"sqlite": sqlite.insert, "postgresql": postgresql.insert}[db.engine.dialect.name]
    city = make_city()
    db.session.add(city)
    db.session.flush()
    for name in ("Աբովյան փողոց", "Թումանյան փողոց"):
        statement = insert(Street).values(
            city_id=city.id, slug="the-street", **name_columns(name_hy=name, name_ru=None)
        )
        written = ("name_hy", "norm_hy", "name_ru", "norm_ru")
        statement = statement.on_conflict_do_update(
            index_elements=["city_id", "slug"],
            set_={column: statement.excluded[column] for column in written},
        )
        db.session.execute(statement)
    stored = db.session.execute(sa.select(Street.name_hy, Street.norm_hy)).all()
    assert [tuple(row) for row in stored] == [("Թումանյան փողոց", "թումանյան փողոց")]


def test_name_in_falls_back_to_armenian(db: SQLAlchemy) -> None:
    street = make_street(make_city(), name_en=None)
    assert street.name_in(Language.RU) == "проспект Баграмяна"
    assert street.name_in(Language.EN) == "Բաղրամյան պողոտա"
    assert street.name_in(Language.HY) == "Բաղրամյան պողոտա"


BAD_SLUGS = [
    "Baghramyan",
    "baghramyan avenue",
    "-kentron",
    "kentron-",
    "nor--nork",
    "",
    "բաղրամյան",
    "a" * (SLUG_LENGTH + 1),
    "kentron\n",
]


@pytest.mark.parametrize("slug", BAD_SLUGS)
def test_slugs_are_lower_case_latin_words_joined_by_hyphens(slug: str) -> None:
    with pytest.raises(ValueError, match="slug"):
        make_city(slug=slug)


def test_slug_examples_that_pass() -> None:
    for slug in ("yerevan", "nor-nork", "1-in-poghots", "a" * SLUG_LENGTH):
        assert make_city(slug=slug).slug == slug


def test_street_slugs_are_unique_per_city(db: SQLAlchemy) -> None:
    yerevan, gyumri = make_city(), make_city("gyumri", name_hy="Գյումրի")
    db.session.add_all([make_street(yerevan), make_street(gyumri)])  # same slug, two cities
    db.session.commit()
    db.session.add(make_street(yerevan))
    with pytest.raises(IntegrityError, match=r"(?i)unique"):
        db.session.flush()
    db.session.rollback()


def test_city_slugs_are_unique(db: SQLAlchemy) -> None:
    db.session.add_all([make_city(), make_city(name_hy="Երևան 2")])
    with pytest.raises(IntegrityError, match=r"(?i)unique"):
        db.session.flush()
    db.session.rollback()


def test_one_alias_per_normalised_spelling_of_a_street(db: SQLAlchemy) -> None:
    city = make_city()
    first, second = make_street(city), make_street(city, "baghramyan-2")
    for street in (first, second):  # the same spelling may name two streets
        street.aliases.append(
            StreetAlias(name="Баграмяна", language=Language.RU, source=AliasSource.ENA)
        )
    db.session.add_all([first, second])
    db.session.commit()
    first.aliases.append(
        StreetAlias(name="БАГРАМЯНА", language=Language.RU, source=AliasSource.MANUAL)
    )
    with pytest.raises(IntegrityError, match=r"(?i)unique"):
        db.session.flush()
    db.session.rollback()


def test_enum_columns_store_values_and_refuse_others(db: SQLAlchemy) -> None:
    city = make_city("arevshat", name_hy="Արևշատ")
    city.kind, city.marz = SettlementKind.VILLAGE, Marz.VAYOTS_DZOR
    db.session.add(city)
    db.session.commit()
    stored = db.session.execute(sa.text("SELECT kind, marz FROM city")).one()
    assert tuple(stored) == ("village", "vayots-dzor")
    assert db.session.get(City, city.id).kind is SettlementKind.VILLAGE

    city.kind = "town"  # type: ignore[assignment]
    with pytest.raises(StatementError, match="town"):  # refused before it reaches SQL
        db.session.flush()
    db.session.rollback()
    with pytest.raises(IntegrityError, match=r"(?i)check"):  # and by the database itself
        db.session.execute(sa.text("UPDATE city SET marz = 'atlantis'"))
    db.session.rollback()


def test_a_street_may_cross_districts(db: SQLAlchemy) -> None:
    city = make_city()
    kentron = District(city=city, slug="kentron", name_hy="Կենտրոն")
    arabkir = District(city=city, slug="arabkir", name_hy="Արաբկիր")
    street = make_street(city)
    db.session.add(street)
    db.session.flush()
    street.districts.extend([kentron, arabkir])
    db.session.commit()
    city_id = city.id
    db.session.expunge_all()
    street = db.session.scalar(sa.select(Street).options(selectinload(Street.districts)))
    assert {district.slug for district in street.districts} == {"kentron", "arabkir"}
    assert {district.slug for district in db.session.get(City, city_id).districts} == {
        "kentron",
        "arabkir",
    }


@pytest.mark.parametrize("how", ["orm", "core"])
def test_deleting_a_street_deletes_its_aliases_and_district_links(db: SQLAlchemy, how: str) -> None:
    city = make_city()
    district = District(city=city, slug="kentron", name_hy="Կենտրոն")
    street = make_street(city)
    street.districts.append(district)
    street.aliases.append(StreetAlias(name="Баграмяна", language="ru", source="ena"))
    db.session.add(street)
    db.session.commit()
    if how == "orm":
        db.session.delete(street)
    else:
        db.session.execute(sa.delete(Street).where(Street.id == street.id))
    db.session.commit()
    assert count(db, StreetAlias.__table__) == count(db, street_district) == 0
    assert count(db, District.__table__) == 1  # the district stays


def test_deleting_a_district_keeps_its_streets(db: SQLAlchemy) -> None:
    city = make_city()
    street = make_street(city)
    street.districts.append(District(city=city, slug="kentron", name_hy="Կենտրոն"))
    db.session.add(street)
    db.session.commit()
    db.session.execute(sa.delete(District))
    assert count(db, street_district) == 0
    assert count(db, Street.__table__) == 1


@pytest.mark.parametrize("how", ["orm", "core"])
def test_a_city_with_districts_or_streets_cannot_be_deleted(db: SQLAlchemy, how: str) -> None:
    """Through the ORM too, and for the right reason: the foreign key, not a NOT NULL failure
    after the ORM set the districts' `city_id` to NULL."""
    city = make_city()
    District(city=city, slug="kentron", name_hy="Կենտրոն")
    db.session.add(make_street(city))
    db.session.commit()
    with pytest.raises(IntegrityError, match=r"(?i)foreign key"):
        if how == "orm":
            db.session.delete(city)
            db.session.flush()
        else:
            db.session.execute(sa.delete(City))
    db.session.rollback()


LOOKUPS = [
    pytest.param(sa.select(City.id).where(City.norm_ru == "ереван"), "ix_city_norm_ru", id="city"),
    pytest.param(
        sa.select(District.id).where(District.city_id == 1, District.norm_hy == "կենտրոն"),
        "ix_district_city_id_norm_hy",
        id="district",
    ),
    *(
        pytest.param(
            sa.select(Street.id).where(
                Street.city_id == 1, getattr(Street, f"norm_{language}") == "x"
            ),
            f"ix_street_city_id_norm_{language}",
            id=f"street {language}",
        )
        for language in Language
    ),
    pytest.param(
        sa.select(StreetAlias.street_id).where(StreetAlias.norm == "баграмяна"),
        "ix_street_alias_norm",
        id="alias",
    ),
    pytest.param(
        sa.select(street_district.c.street_id).where(street_district.c.district_id == 1),
        "ix_street_district_district_id",
        id="streets of a district",
    ),
]


@pytest.mark.parametrize(("query", "index"), LOOKUPS)
def test_lookups_by_normalised_name_use_an_index(
    assert_uses_index: AssertUsesIndex, query: sa.Select, index: str
) -> None:
    assert_uses_index(query, index)


def test_any_spelling_finds_the_street_by_its_norm(db: SQLAlchemy) -> None:
    """The lookup the matcher builds on (LUY-019): normalise the text, compare with norms."""
    city = make_city()
    db.session.add(make_street(city))
    db.session.commit()
    for text in ("ԲԱՂՐԱՄՅԱՆ  ՊՈՂՈՏԱ", "ПРОСПЕКТ БАГРАМЯНА", " baghramyan avenue "):
        norm = normalize_name(text)
        found = db.session.scalars(
            sa.select(Street.slug).where(
                Street.city_id == city.id,
                sa.or_(Street.norm_hy == norm, Street.norm_ru == norm, Street.norm_en == norm),
            )
        ).all()
        assert found == ["baghramyan-avenue"], text
