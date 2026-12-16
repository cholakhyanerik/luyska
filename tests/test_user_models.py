"""User and Place models (LUY-010)."""

from collections.abc import Callable
from datetime import UTC
from typing import Any

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError

from luyska.languages import Language
from luyska.models import (
    City,
    District,
    Place,
    PlaceLevel,
    Plan,
    Street,
    User,
    Utility,
    normalize_email,
)
from luyska.models.user import EMAIL_LENGTH, HOUSE_LENGTH, LABEL_LENGTH

type AssertUsesIndex = Callable[[sa.Select, str], None]  # the fixture (conftest.py)

TELEGRAM_ID = 7_123_456_789  # above 2³¹, as new Telegram ids are

type Yerevan = tuple[City, District, Street]


def user_row(**fields: Any) -> dict[str, Any]:
    """A valid `user_account` row for Core inserts, which skip the ORM's checks."""
    return {"telegram_id": TELEGRAM_ID, "language": "hy", "plan": "free", "active": True} | fields


def test_create_app_registers_the_user_tables(db: SQLAlchemy) -> None:
    assert {"user_account", "place"} <= set(sa.inspect(db.engine).get_table_names())


def test_a_new_user_gets_the_defaults(db: SQLAlchemy) -> None:
    user = User(telegram_id=TELEGRAM_ID)
    db.session.add(user)
    db.session.commit()
    db.session.expunge_all()

    stored = db.session.scalar(sa.select(User))
    assert stored.telegram_id == TELEGRAM_ID  # BIGINT: no overflow
    assert stored.email is None
    assert (stored.language, stored.plan, stored.active) == (Language.HY, Plan.FREE, True)
    assert stored.created_at.tzinfo is UTC
    assert stored.places == []
    raw = db.session.execute(sa.text("SELECT language, plan FROM user_account")).one()
    assert tuple(raw) == ("hy", "free")


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"telegram_id": TELEGRAM_ID}, id="telegram only"),
        pytest.param({"email": "anna@example.com"}, id="email only"),
        pytest.param({"telegram_id": TELEGRAM_ID, "email": "anna@example.com"}, id="both"),
    ],
)
def test_a_user_signs_in_with_telegram_email_or_both(
    db: SQLAlchemy, fields: dict[str, Any]
) -> None:
    db.session.add(User(language=Language.RU, plan=Plan.BUSINESS, **fields))
    db.session.flush()


def test_a_user_needs_a_way_to_sign_in(db: SQLAlchemy) -> None:
    db.session.add(User(email="  "))  # blank → None
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.flush()
    db.session.rollback()


@pytest.mark.parametrize(
    ("first", "second"),
    [
        pytest.param({"telegram_id": TELEGRAM_ID}, {"telegram_id": TELEGRAM_ID}, id="telegram"),
        pytest.param({"email": "anna@example.com"}, {"email": " Anna@Example.COM "}, id="email"),
    ],
)
def test_one_account_per_telegram_id_and_email(
    db: SQLAlchemy, first: dict[str, Any], second: dict[str, Any]
) -> None:
    db.session.add(User(**first))
    db.session.commit()
    db.session.add(User(**second))
    with pytest.raises(IntegrityError, match=r"(?i)unique"):
        db.session.flush()
    db.session.rollback()


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        (" Anna.Petrosyan@Example.COM ", "anna.petrosyan@example.com"),
        ("a+alerts@mail.example.com", "a+alerts@mail.example.com"),
        ("O'Brien@Example.COM", "o'brien@example.com"),
        (
            "a!b#c$d%e&f*g?h^i_j`k{l|m}n~o-p@example.com",
            "a!b#c$d%e&f*g?h^i_j`k{l|m}n~o-p@example.com",
        ),
        ("anna@xn--y9a3aq.xn--y9a3aq", "anna@xn--y9a3aq.xn--y9a3aq"),  # an IDN domain, punycode
        ("", None),
        ("  ", None),
        (None, None),
    ],
)
def test_emails_are_stored_trimmed_and_lower_case(given: str | None, stored: str | None) -> None:
    assert normalize_email(given) == stored
    assert User(email=given).email == stored
    assert normalize_email(stored) == stored  # a stored address is its own lookup key


BAD_EMAILS = [
    "anna",
    "anna@",
    "@example.com",
    "anna@example",
    "anna@@example.com",
    "anna@exa mple.am",
    "anna@example..am",
    "anna@example.com.",
    "an\nna@example.com",
    "anna\x00@example.com",
    "a" * (EMAIL_LENGTH - len("@example.com") + 1) + "@example.com",
    "anna@-example.com",
    "anna@example-.com",
    # read as other or extra recipients when put in a To: header (security audit)
    "x,victim@example.com",
    "a<victim@example.com>.com",
    "victim@example.com;.com",
    'a"(b)@example.com',
    "a@-.--",
    # no person's address has them; the log masking leaves them out (URL paths)
    "a/b@example.com",
    "a=b@example.com",
    # non-ASCII: look-alikes and case mappings onto another account
    "\u212aate@example.com",  # the Kelvin sign lower-cases to "k": kate@example.com
    "\uff41nna@example.com",  # fullwidth a
    "\u0430nna@example.com",  # Cyrillic a
    "an\u200bna@example.com",
    "anna@example.com\u202e",
    "anna\x9b@example.com",
    "\u0130" * 242 + "@example.com",  # lower-cased it would grow past the limit
    "anna@\u0565\u0580\u0587\u0561\u0576.com",  # an IDN domain must come in punycode
]


@pytest.mark.parametrize("email", BAD_EMAILS)
def test_malformed_emails_are_refused(email: str) -> None:
    with pytest.raises(ValueError, match="email"):
        User(email=email)


def test_the_longest_email_fits() -> None:
    email = "a" * (EMAIL_LENGTH - len("@example.com")) + "@example.com"
    assert User(email=email).email == email


@pytest.mark.parametrize("telegram_id", [0, -5, True, 2**63, "123"])
def test_telegram_ids_are_positive_64_bit_integers(telegram_id: object) -> None:
    with pytest.raises(ValueError, match="telegram_id"):
        User(telegram_id=telegram_id)


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"telegram_id": 0}, id="telegram id zero"),
        pytest.param({"telegram_id": None, "email": " "}, id="blank email"),
        pytest.param({"telegram_id": None, "email": None}, id="no sign-in"),
        pytest.param({"email": "Anna@example.com"}, id="email not lower case"),
    ],
)
def test_the_database_refuses_bad_users(db: SQLAlchemy, fields: dict[str, Any]) -> None:
    """Core skips the ORM's checks; the CHECK constraints still refuse these rows."""
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.execute(sa.insert(User.__table__).values(**user_row(**fields)))
    db.session.rollback()


def test_repr_shows_no_personal_data(db: SQLAlchemy) -> None:
    """Logs get the internal id only (`.claude/rules/python.md`)."""
    user = User(telegram_id=TELEGRAM_ID, email="anna@example.com")
    db.session.add(user)
    db.session.flush()
    text = repr(user)
    assert str(user.id) in text
    assert str(TELEGRAM_ID) not in text
    assert "anna" not in text
    place = Place(user=user, label="Տուն", house="30Ա")  # no digits: repr may show id(place)
    assert "Տուն" not in repr(place)
    assert "30Ա" not in repr(place)


def test_places_at_every_level(db: SQLAlchemy, yerevan: Yerevan) -> None:
    city, district, street = yerevan
    user = User(telegram_id=TELEGRAM_ID)
    user.places = [
        Place(label="Տուն", city=city, district=district, street=street, house="21"),
        Place(label="Ծնողներ", city=city, street=street, house="30Ա"),
        Place(city=city, district=district, street=street),
        Place(city=city, district=district),
        Place(city=city),
    ]
    levels = [PlaceLevel.HOUSE, PlaceLevel.HOUSE, PlaceLevel.STREET, PlaceLevel.DISTRICT]
    levels.append(PlaceLevel.CITY)
    assert [place.level for place in user.places] == levels  # unflushed: relationships only
    db.session.add(user)
    db.session.commit()
    db.session.expunge_all()

    stored = db.session.scalar(sa.select(User))
    assert [place.level for place in stored.places] == levels  # ordered by id
    assert [place.label for place in stored.places][:3] == ["Տուն", "Ծնողներ", None]
    assert stored.places[1].house == "30Ա"
    in_sql = db.session.scalars(sa.select(Place.level).order_by(Place.id)).all()
    assert in_sql == [str(level) for level in levels]
    streets = db.session.scalars(sa.select(Place.id).where(Place.level == PlaceLevel.STREET))
    assert streets.all() == [stored.places[2].id]


def test_labels_and_houses_with_control_characters_are_stored(
    db: SQLAlchemy, yerevan: Yerevan
) -> None:
    """LUY-120: end to end, so a run on PostgreSQL (which refuses NUL in text) shows the
    cleaning reaches the database."""
    city, _, street = yerevan
    place = Place(label="Տուն\x00", city=city, street=street, house="21\x00Ա")
    db.session.add(User(telegram_id=TELEGRAM_ID, places=[place]))
    db.session.commit()
    db.session.expunge_all()
    stored = db.session.scalar(sa.select(Place))
    assert "\x00" not in f"{stored.label}{stored.house}"
    assert stored.label == "Տուն"


def test_a_new_place_gets_the_defaults(db: SQLAlchemy, yerevan: Yerevan) -> None:
    city, _, _ = yerevan
    place = Place(user=User(telegram_id=TELEGRAM_ID), city=city)
    db.session.add(place)
    db.session.flush()
    assert (place.power, place.water, place.gas) == (True, False, False)
    assert place.utilities == {Utility.POWER}
    assert (place.evening, place.morning) == (True, True)
    assert place.created_at.tzinfo is UTC


def test_every_utility_has_a_place_column(db: SQLAlchemy, yerevan: Yerevan) -> None:
    """A new `Utility` member without its column would fail here, not in the alert run."""
    city, _, _ = yerevan
    user = User(telegram_id=TELEGRAM_ID)
    for utility in Utility:
        flags = {u.value: u is utility for u in Utility}
        db.session.add(Place(user=user, city=city, **flags))
    db.session.flush()
    for utility in Utility:
        found = db.session.scalars(sa.select(Place).where(Place.follows(utility))).all()
        assert [place.utilities for place in found] == [{utility}]


def test_a_place_follows_at_least_one_utility(db: SQLAlchemy, yerevan: Yerevan) -> None:
    city, _, _ = yerevan
    user = User(telegram_id=TELEGRAM_ID)
    db.session.add(Place(user=user, city=city, power=False, water=False, gas=False))
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.flush()
    db.session.rollback()


def test_alerts_may_be_off_in_both_slots(db: SQLAlchemy, yerevan: Yerevan) -> None:
    """Such a place still shows in `/today` and on the site."""
    city, _, _ = yerevan
    place = Place(user=User(email="anna@example.com"), city=city, evening=False, morning=False)
    db.session.add(place)
    db.session.flush()


def test_a_house_needs_a_street(db: SQLAlchemy, yerevan: Yerevan) -> None:
    city, district, _ = yerevan
    db.session.add(
        Place(user=User(telegram_id=TELEGRAM_ID), city=city, district=district, house="5")
    )
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.flush()
    db.session.rollback()


def test_a_place_needs_a_user_and_a_city(db: SQLAlchemy, yerevan: Yerevan) -> None:
    city, _, _ = yerevan
    for place in (Place(city=city), Place(user=User(telegram_id=TELEGRAM_ID))):
        db.session.add(place)
        with pytest.raises(IntegrityError, match=r"(?i)not[ -]null"):
            db.session.flush()
        db.session.rollback()


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        (" Տուն ", "Տուն"),
        ("Մամայի\nտուն", "Մամայի տուն"),  # one line of an alert stays one line
        ("Office\r\n\tdesk", "Office desk"),
        ("Dacha\x00\x1b[31m", "Dacha [31m"),  # control characters become spaces
        ("\u2028", None),  # a line separator alone is blank
        ("\u200b", None),  # so is an invisible character
        ("Home\u202eemoh", "Homeemoh"),  # no reordering of the alert line
        ("\u2066Տուն\u2069", "Տուն"),
        ("Տ\u00adուն\ufeff", "Տուն"),
        ("\ud800x", "x"),  # a lone surrogate (UTF-8 cannot store it)
        ("21\u034f", "21"),  # a grapheme joiner hides a difference too
        ("\u3164", None),  # a Hangul filler is a letter that shows nothing
        ("Տուն\u180e\u206a\ufff9", "Տուն"),  # other format characters
        ("🏠\ufe0f", "🏠\ufe0f"),  # a variation selector styles an emoji: kept
        ("👨\u200d👩\u200d👧", "👨\u200d👩\u200d👧"),  # ZWJ joins an emoji: kept
        ("   ", None),
        (None, None),
    ],
)
def test_labels_are_one_clean_line(given: str | None, stored: str | None) -> None:
    assert Place(label=given).label == stored


@pytest.mark.parametrize(("field", "limit"), [("label", LABEL_LENGTH), ("house", HOUSE_LENGTH)])
def test_labels_and_houses_have_a_length_limit(field: str, limit: int) -> None:
    """SQLite would store a longer value; PostgreSQL would refuse it at the flush."""
    assert getattr(Place(**{field: "Ա" * limit}), field) == "Ա" * limit
    with pytest.raises(ValueError, match=field):
        Place(**{field: "Ա" * (limit + 1)})


def test_houses_keep_the_users_form() -> None:
    assert Place(house=" 21 / 2 ").house == "21 / 2"
    assert Place(house="30ա").house == "30ա"  # matching normalises it (LUY-020), not storage
    assert Place(house="\n").house is None
    assert Place(house="21\u200b").house == "21"  # an invisible character must not hide 21
    assert Place(house="\u200b").house is None


@pytest.mark.parametrize("how", ["orm", "core"])
def test_deleting_a_user_deletes_their_places(db: SQLAlchemy, yerevan: Yerevan, how: str) -> None:
    """LUY-057: after deletion no row refers to the user."""
    city, _, street = yerevan
    user = User(telegram_id=TELEGRAM_ID)
    user.places = [Place(city=city, street=street), Place(city=city)]
    other = User(email="anna@example.com", places=[Place(city=city)])
    db.session.add_all([user, other])
    db.session.commit()
    if how == "orm":
        db.session.delete(user)
    else:
        db.session.execute(sa.delete(User).where(User.id == user.id))
    db.session.commit()
    remaining = db.session.scalars(sa.select(Place.user_id)).all()
    assert remaining == [other.id]
    assert db.session.get(Street, street.id) is not None  # the directory stays


@pytest.mark.parametrize("model", [City, District, Street])
def test_places_that_users_follow_cannot_be_deleted(
    db: SQLAlchemy, yerevan: Yerevan, model: type[City | District | Street]
) -> None:
    city, district, street = yerevan
    place = Place(city=city, district=district, street=street, house="1")
    db.session.add(User(telegram_id=TELEGRAM_ID, places=[place]))
    db.session.commit()
    if model is City:  # its district and street would refuse first; free the city of them
        place.district = place.street = place.house = None
        db.session.execute(sa.delete(Street))
        db.session.execute(sa.delete(District))
        db.session.commit()
    with pytest.raises(IntegrityError, match=r"(?i)foreign key"):
        db.session.execute(sa.delete(model))
    db.session.rollback()


# Foreign keys into a user's data that may set NULL instead of cascading, each with why its
# row keeps no personal data. Empty: every row that points into a user's data goes with it.
SET_NULL_ALLOWED: frozenset[str] = frozenset()


def test_every_reference_to_a_user_goes_when_the_user_goes() -> None:
    """LUY-057: deleting an account leaves no row that points at it, at its places or at
    anything else deleted with it (reports, complaints, notifications, and whatever cascades
    from those). A new foreign key into that set must cascade; SET NULL only on the list
    above (audit of LUY-011: SET NULL could keep personal text behind)."""
    tables = Place.metadata.tables
    deleted = {"user_account"}
    growing = True
    while growing:  # the tables a user's deletion reaches through cascades
        reached = {
            table.name
            for table in tables.values()
            for key in table.foreign_keys
            if key.column.table.name in deleted and key.ondelete == "CASCADE"
        }
        growing = not reached <= deleted
        deleted |= reached
    assert {"place", "report", "complaint", "notification"} <= deleted
    for table in tables.values():
        for key in table.foreign_keys:
            if key.column.table.name in deleted:
                name = f"{table.name}.{key.parent.name}"
                assert key.ondelete == "CASCADE" or name in SET_NULL_ALLOWED, name


LOOKUPS = [
    pytest.param(
        sa.select(User.id).where(User.telegram_id == TELEGRAM_ID),
        r"sqlite_autoindex_user_account_\d \(telegram_id|uq_user_account_telegram_id",
        id="user by telegram id",
    ),
    pytest.param(
        sa.select(User.id).where(User.email == "anna@example.com"),
        r"sqlite_autoindex_user_account_\d \(email|uq_user_account_email",
        id="user by email",
    ),
    pytest.param(sa.select(Place.id).where(Place.user_id == 1), "ix_place_user_id", id="by user"),
    pytest.param(
        sa.select(Place.id).where(Place.street_id == 1), "ix_place_street_id", id="by street"
    ),
    pytest.param(
        sa.select(Place.id).where(Place.district_id == 1),
        "ix_place_district_id",
        id="by district",
    ),
    pytest.param(sa.select(Place.id).where(Place.city_id == 1), "ix_place_city_id", id="by city"),
]


@pytest.mark.parametrize(("query", "index"), LOOKUPS)
def test_lookups_use_an_index(
    assert_uses_index: AssertUsesIndex, query: sa.Select, index: str
) -> None:
    """`index` is a pattern: SQLite names a unique constraint's index itself, numbered by its
    position, which differs between `create_all()` and the migration; PostgreSQL uses the
    constraint's name."""
    assert_uses_index(query, index)
