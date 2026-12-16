"""Outage models: Outage and OutageTarget (LUY-009), UnparsedLine (LUY-011)."""

import hashlib
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError, StatementError

from luyska.languages import Language
from luyska.models import (
    City,
    District,
    Marz,
    Outage,
    OutageKind,
    OutageTarget,
    SettlementKind,
    Street,
    UnparsedLine,
    UnparsedReason,
    Utility,
)
from luyska.models.outage import HOUSE_TEXT_LENGTH, LINE_LENGTH
from luyska.times import YEREVAN, yerevan_moment

type AssertUsesIndex = Callable[[sa.Select, str], None]  # the fixture (conftest.py)

DAY = date(2026, 12, 16)
SOURCE = "https://www.ena.am/Info.aspx?id=5&lang=1"
TEXT = "Դեկտեմբերի 16-ին 10:00-16:00 կդադարեցվի Բաղրամյան պող. 1-15"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


DAY_START = yerevan_moment(DAY, time(0))


def outage_fields(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "utility": Utility.POWER,
        "kind": OutageKind.PLANNED,
        "starts_at": yerevan_moment(DAY, time(10)),
        "ends_at": yerevan_moment(DAY, time(16)),
        "source_url": SOURCE,
        "raw_text": TEXT,
        "language": Language.HY,
        "content_hash": digest(TEXT),
    }
    return fields | overrides


def make_outage(**fields: Any) -> Outage:
    return Outage(**outage_fields(**fields))


def test_create_app_registers_the_outage_tables(db: SQLAlchemy) -> None:
    assert {"outage", "outage_target"} <= set(sa.inspect(db.engine).get_table_names())


def test_an_outage_with_targets_at_every_level(
    db: SQLAlchemy, yerevan: tuple[City, District, Street]
) -> None:
    city, district, street = yerevan
    outage = make_outage()
    outage.targets = [
        OutageTarget(city=city, district=district, street=street, house_from=1, house_to=15),
        OutageTarget(city=city, street=street, house_from=30, house_to=30, house_text="30Ա"),
        OutageTarget(city=city, district=district, street=street, partial=True),
        OutageTarget(city=city, district=district),
        OutageTarget(city=city),
    ]
    db.session.add(outage)
    db.session.commit()
    db.session.expunge_all()

    stored = db.session.scalar(sa.select(Outage))
    assert (stored.utility, stored.kind, stored.language) == (
        Utility.POWER,
        OutageKind.PLANNED,
        Language.HY,
    )
    assert stored.starts_at == datetime(2026, 12, 16, 6, tzinfo=UTC)  # 10:00 in Yerevan
    assert stored.ends_at == datetime(2026, 12, 16, 16, tzinfo=YEREVAN)
    targets = sorted(stored.targets, key=lambda t: t.id)
    assert [t.whole_street for t in targets] == [False, False, True, False, False]
    assert [t.partial for t in targets] == [False, False, True, False, False]
    assert targets[1].house_text == "30Ա"
    raw = db.session.execute(sa.text("SELECT utility, kind, language FROM outage")).one()
    assert tuple(raw) == ("power", "planned", "hy")


def test_whole_street_works_in_queries_and_before_a_flush(
    db: SQLAlchemy, yerevan: tuple[City, District, Street]
) -> None:
    city, _, street = yerevan
    whole = OutageTarget(city=city, street=street)
    assert whole.whole_street  # unflushed: only the relationship is set
    outage = make_outage(
        targets=[
            whole,
            OutageTarget(city=city, street=street, house_from=2, house_to=8),
            OutageTarget(city=city),
        ]
    )
    db.session.add(outage)
    db.session.flush()
    found = db.session.scalars(sa.select(OutageTarget.id).where(OutageTarget.whole_street)).all()
    assert found == [whole.id]


def test_an_emergency_outage_may_have_no_end(db: SQLAlchemy) -> None:
    db.session.add(make_outage(kind=OutageKind.EMERGENCY, ends_at=None))
    db.session.commit()
    assert db.session.scalar(sa.select(Outage.ends_at)) is None


@pytest.mark.parametrize("hours", [0, -1])
def test_an_outage_ends_after_it_starts(db: SQLAlchemy, hours: int) -> None:
    start = yerevan_moment(DAY, time(10))
    db.session.add(make_outage(starts_at=start, ends_at=start + timedelta(hours=hours)))
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.flush()
    db.session.rollback()


def test_times_must_carry_a_zone(db: SQLAlchemy) -> None:
    db.session.add(make_outage(starts_at=datetime(2026, 12, 16, 10)))
    with pytest.raises(StatementError, match="naive"):
        db.session.flush()
    db.session.rollback()


def test_the_content_hash_is_unique(db: SQLAlchemy) -> None:
    """A repeated fetch of the same announcement must find the stored outage (LUY-028)."""
    db.session.add(make_outage())
    db.session.commit()
    db.session.add(make_outage(source_url="https://www.ena.am/Info.aspx?id=5&lang=3"))
    with pytest.raises(IntegrityError, match=r"(?i)unique"):
        db.session.flush()
    db.session.rollback()


@pytest.mark.parametrize("value", ["", "abc", digest(TEXT).upper(), digest(TEXT) + "0"])
def test_the_content_hash_is_a_sha256_hex_digest(value: str) -> None:
    with pytest.raises(ValueError, match="content_hash"):
        make_outage(content_hash=value)


BAD_URLS = [
    "javascript:alert(1)",
    "JAVASCRIPT:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "//www.ena.am/x",
    "ftp://www.ena.am/x",
    "https://",
    "https://www.ena.am/a b",
    "HTTPS://www.ena.am/x",
    "https://" + "a" * 2048,
    "https://www.ena.am/x\x00",  # NUL fails a PostgreSQL insert (LUY-120 review)
    "https://www.ena.am/\x1b[31mx",
]


@pytest.mark.parametrize("url", BAD_URLS)
def test_the_source_url_must_be_http(url: str) -> None:
    """It is rendered as a link: another scheme could run script in the page."""
    with pytest.raises(ValueError, match="source_url"):
        make_outage(source_url=url)


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:,x", "HTTP://x"])
def test_the_database_refuses_a_non_http_source_url(db: SQLAlchemy, url: str) -> None:
    """Core skips the ORM's check; the CHECK constraint still refuses it."""
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.execute(sa.insert(Outage.__table__).values(**outage_fields(source_url=url)))
    db.session.rollback()


@pytest.mark.parametrize("url", ["http://www.ena.am/Info.aspx?id=5&lang=3", SOURCE])
def test_http_and_https_urls_are_accepted(db: SQLAlchemy, url: str) -> None:
    db.session.add(make_outage(source_url=url))
    db.session.flush()


@pytest.mark.parametrize("text", ["", "   "])
def test_the_original_text_must_not_be_blank(db: SQLAlchemy, text: str) -> None:
    with pytest.raises(ValueError, match="raw_text"):
        make_outage(raw_text=text)
    with pytest.raises(IntegrityError, match=r"(?i)check"):  # Core: the CHECK constraint
        db.session.execute(sa.insert(Outage.__table__).values(**outage_fields(raw_text=text)))
    db.session.rollback()


@pytest.mark.parametrize("field", ["source_url", "content_hash", "raw_text"])
def test_missing_required_text_is_a_value_error(field: str) -> None:
    with pytest.raises(ValueError, match=field):
        make_outage(**{field: None})


def test_created_and_updated_times(db: SQLAlchemy) -> None:
    old = datetime(2020, 1, 1, tzinfo=UTC)
    outage = make_outage(created_at=old, updated_at=old)
    db.session.add(outage)
    db.session.commit()
    outage.ends_at = yerevan_moment(DAY, time(18))
    db.session.commit()
    assert outage.created_at == old
    assert outage.updated_at > old  # set by `onupdate`


def test_new_outages_get_both_times(db: SQLAlchemy) -> None:
    outage = make_outage()
    db.session.add(outage)
    db.session.commit()
    assert outage.created_at.tzinfo is UTC
    assert outage.updated_at >= outage.created_at


TARGET_ERRORS = [
    pytest.param({"house_from": 1, "house_to": 3}, id="houses without a street"),
    pytest.param({"house_text": "30Ա"}, id="house text without a street"),
    pytest.param({"street": True, "house_from": 1}, id="range without an end"),
    pytest.param({"street": True, "house_to": 5}, id="range without a start"),
    pytest.param({"street": True, "house_from": 9, "house_to": 3}, id="reversed range"),
    pytest.param({"street": True, "house_from": 0, "house_to": 3}, id="house zero"),
]


@pytest.mark.parametrize("fields", TARGET_ERRORS)
def test_targets_refuse_impossible_house_ranges(
    db: SQLAlchemy, yerevan: tuple[City, District, Street], fields: dict[str, Any]
) -> None:
    city, _, street = yerevan
    if fields.pop("street", False):
        fields["street"] = street
    db.session.add(make_outage(targets=[OutageTarget(city=city, **fields)]))
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.flush()
    db.session.rollback()


def test_house_text_is_trimmed_and_limited(yerevan: tuple[City, District, Street]) -> None:
    city, _, street = yerevan
    assert OutageTarget(city=city, street=street, house_text=" 30Ա ").house_text == "30Ա"
    assert OutageTarget(city=city, street=street, house_text="  ").house_text is None
    assert OutageTarget(city=city, street=street, house_text="1\x00-15").house_text == "1-15"
    with pytest.raises(ValueError, match="house_text"):  # SQLite would store it; PostgreSQL not
        OutageTarget(city=city, street=street, house_text="1" * (HOUSE_TEXT_LENGTH + 1))


def test_house_text_without_a_range_is_a_whole_street(
    db: SQLAlchemy, yerevan: tuple[City, District, Street]
) -> None:
    """A form the house parser cannot turn into numbers («2 туп. 6») keeps the whole street."""
    city, _, street = yerevan
    target = OutageTarget(city=city, street=street, house_text="2 туп. 6")
    db.session.add(make_outage(targets=[target]))
    db.session.flush()
    assert target.whole_street


def test_a_target_needs_a_city(db: SQLAlchemy) -> None:
    db.session.add(make_outage(targets=[OutageTarget()]))
    with pytest.raises(IntegrityError, match=r"(?i)not[ -]null"):  # PostgreSQL: not-null
        db.session.flush()
    db.session.rollback()


@pytest.mark.parametrize("how", ["orm", "core"])
def test_deleting_an_outage_deletes_its_targets(
    db: SQLAlchemy, yerevan: tuple[City, District, Street], how: str
) -> None:
    city, _, street = yerevan
    outage = make_outage(targets=[OutageTarget(city=city, street=street)])
    db.session.add(outage)
    db.session.commit()
    if how == "orm":
        db.session.delete(outage)
    else:
        db.session.execute(sa.delete(Outage))
    db.session.commit()
    assert db.session.scalar(sa.select(sa.func.count()).select_from(OutageTarget)) == 0
    assert db.session.get(Street, street.id) is not None  # the directory stays


@pytest.mark.parametrize("model", [Street, District])
def test_places_that_targets_refer_to_cannot_be_deleted(
    db: SQLAlchemy, yerevan: tuple[City, District, Street], model: type[Street | District]
) -> None:
    city, district, street = yerevan
    db.session.add(make_outage(targets=[OutageTarget(city=city, district=district, street=street)]))
    db.session.commit()
    with pytest.raises(IntegrityError, match=r"(?i)foreign key"):
        db.session.execute(sa.delete(model))
    db.session.rollback()


def test_a_village_that_targets_refer_to_cannot_be_deleted(db: SQLAlchemy) -> None:
    village = City(
        slug="arevshat", name_hy="Արևշատ", kind=SettlementKind.VILLAGE, marz=Marz.ARMAVIR
    )
    db.session.add(make_outage(targets=[OutageTarget(city=village)]))
    db.session.commit()
    with pytest.raises(IntegrityError, match=r"(?i)foreign key"):
        db.session.execute(sa.delete(City))
    db.session.rollback()


LOOKUPS = [
    pytest.param(
        sa.select(OutageTarget.outage_id).where(OutageTarget.street_id == 1),
        "ix_outage_target_street_id",
        id="targets on a street",
    ),
    pytest.param(
        sa.select(OutageTarget.outage_id).where(OutageTarget.district_id == 1),
        "ix_outage_target_district_id",
        id="targets in a district",
    ),
    pytest.param(
        sa.select(OutageTarget.outage_id).where(OutageTarget.city_id == 1),
        "ix_outage_target_city_id",
        id="targets in a city",
    ),
    pytest.param(
        sa.select(OutageTarget.id).where(OutageTarget.outage_id == 1),
        "ix_outage_target_outage_id",
        id="targets of an outage",
    ),
    pytest.param(
        sa.select(Outage.id).where(Outage.ends_at > DAY_START),
        "ix_outage_ends_at",
        id="current and future outages",
    ),
    pytest.param(
        sa.select(Outage.id).where(Outage.starts_at >= DAY_START),
        "ix_outage_starts_at",
        id="outages starting from a day",
    ),
    pytest.param(
        sa.select(Outage.id).where(Outage.content_hash == digest(TEXT)),
        "sqlite_autoindex_outage_1|uq_outage_content_hash",  # the unique constraint's index
        id="by content hash",
    ),
    pytest.param(
        sa.select(UnparsedLine.id)
        .where(UnparsedLine.resolved_at.is_(None))
        .order_by(UnparsedLine.created_at),
        "ix_unparsed_line_created_at",  # partial: open lines only
        id="open unparsed lines",
    ),
    pytest.param(
        sa.select(UnparsedLine.id).where(UnparsedLine.outage_id == 1),
        "ix_unparsed_line_outage_id",
        id="unparsed lines of an outage",
    ),
    pytest.param(
        sa.select(UnparsedLine.id).where(UnparsedLine.content_hash == digest(TEXT)),
        "sqlite_autoindex_unparsed_line_1|uq_unparsed_line_content_hash",
        id="unparsed line by content hash",
    ),
]


@pytest.mark.parametrize(("query", "index"), LOOKUPS)
def test_lookups_use_an_index(
    assert_uses_index: AssertUsesIndex, query: sa.Select, index: str
) -> None:
    assert_uses_index(query, index)


# --- unparsed lines (LUY-011) ----------------------------------------------------------------

LINE = "Անհայտ փող. 5"


def line_fields(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "reason": UnparsedReason.UNKNOWN_STREET,
        "source_url": SOURCE,
        "raw_text": LINE,
        "language": Language.HY,
        "content_hash": digest(LINE),
    }
    return fields | overrides


def test_unparsed_lines_with_and_without_an_outage(db: SQLAlchemy) -> None:
    outage = make_outage()
    unknown = UnparsedLine(outage=outage, **line_fields())
    broken = UnparsedLine(
        **line_fields(reason=UnparsedReason.MALFORMED, raw_text="|||", content_hash=digest("|||"))
    )
    db.session.add_all([unknown, broken])
    db.session.commit()
    db.session.expunge_all()

    stored = db.session.scalars(sa.select(UnparsedLine).order_by(UnparsedLine.id)).all()
    assert [line.outage_id is not None for line in stored] == [True, False]
    assert stored[0].outage.content_hash == digest(TEXT)
    assert stored[0].created_at.tzinfo is UTC
    assert stored[0].resolved_at is None
    raw = db.session.execute(sa.text("SELECT reason FROM unparsed_line ORDER BY id")).scalars()
    assert raw.all() == ["unknown-street", "malformed"]


def test_a_repeated_fetch_finds_the_stored_line(db: SQLAlchemy) -> None:
    db.session.add(UnparsedLine(**line_fields()))
    db.session.commit()
    db.session.add(UnparsedLine(**line_fields(source_url=SOURCE + "&page=2")))
    with pytest.raises(IntegrityError, match=r"(?i)unique"):
        db.session.flush()
    db.session.rollback()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_url", "javascript:alert(1)"),
        ("source_url", None),
        ("content_hash", "abc"),
        ("raw_text", "  "),
        ("raw_text", None),
    ],
)
def test_unparsed_lines_follow_the_outage_text_rules(field: str, value: object) -> None:
    """The admin page links to the source and shows the text (LUY-102)."""
    with pytest.raises(ValueError, match=field):
        UnparsedLine(**line_fields(**{field: value}))


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"source_url": "javascript:alert(1)"}, id="source url"),
        pytest.param({"raw_text": " "}, id="blank text"),
        pytest.param({"content_hash": "abc"}, id="short hash"),
    ],
)
def test_the_database_refuses_bad_unparsed_lines(db: SQLAlchemy, fields: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.execute(sa.insert(UnparsedLine.__table__).values(**line_fields(**fields)))
    db.session.rollback()


@pytest.mark.parametrize("how", ["orm", "core"])
def test_deleting_an_outage_deletes_its_unparsed_lines(db: SQLAlchemy, how: str) -> None:
    outage = make_outage()
    db.session.add_all([UnparsedLine(outage=outage, **line_fields()), outage])
    db.session.add(UnparsedLine(**line_fields(raw_text="x", content_hash=digest("x"))))
    db.session.commit()
    if how == "orm":
        db.session.delete(outage)
    else:
        db.session.execute(sa.delete(Outage))
    db.session.commit()
    assert db.session.scalars(sa.select(UnparsedLine.raw_text)).all() == ["x"]


def test_an_unparsed_line_has_a_length_limit(db: SQLAlchemy) -> None:
    """A longer "line" is a block of the page: a parser bug, not something to store."""
    assert UnparsedLine(**line_fields(raw_text="ա" * LINE_LENGTH)).raw_text == "ա" * LINE_LENGTH
    with pytest.raises(ValueError, match=f"at most {LINE_LENGTH}"):
        UnparsedLine(**line_fields(raw_text="ա" * (LINE_LENGTH + 1)))
    too_long = line_fields(raw_text="a" * (LINE_LENGTH + 1))
    with pytest.raises(IntegrityError, match=r"(?i)check"):
        db.session.execute(sa.insert(UnparsedLine.__table__).values(**too_long))
    db.session.rollback()


def test_scraped_text_loses_nul_characters() -> None:
    """PostgreSQL refuses NUL: one on a utility page would fail the whole batch (audit)."""
    assert make_outage(raw_text=TEXT + "\x00").raw_text == TEXT
    assert UnparsedLine(**line_fields(raw_text="Ա\x00Բ")).raw_text == "ԱԲ"
    with pytest.raises(ValueError, match="blank"):
        UnparsedLine(**line_fields(raw_text="\x00 "))


def test_scraped_text_with_nul_characters_is_stored(
    db: SQLAlchemy, yerevan: tuple[City, District, Street]
) -> None:
    """LUY-120: end to end, so a run on PostgreSQL shows the stripping reaches the database,
    which refuses NUL in text (house texts: review of LUY-120)."""
    city, _, street = yerevan
    outage = make_outage(
        raw_text=TEXT + "\x00",
        targets=[OutageTarget(city=city, street=street, house_text="1\x00-15")],
    )
    db.session.add_all([outage, UnparsedLine(outage=outage, **line_fields(raw_text="Ա\x00Բ"))])
    db.session.commit()
    db.session.expunge_all()
    assert db.session.scalar(sa.select(Outage.raw_text)) == TEXT
    assert db.session.scalar(sa.select(UnparsedLine.raw_text)) == "ԱԲ"
    assert db.session.scalar(sa.select(OutageTarget.house_text)) == "1-15"
