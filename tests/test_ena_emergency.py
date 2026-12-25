"""ENA's emergency log (LUY-024): `luyska.parsers.ena.emergency`, on real fixtures and made-up
tables."""

import json
import logging
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from time import perf_counter

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy

from luyska.languages import Language
from luyska.models import Outage, OutageKind, SettlementKind, UnparsedLine, Utility
from luyska.models.outage import LINE_LENGTH
from luyska.parsers.ena import ParseError, emergency, page_url
from luyska.parsers.ena.emergency import (
    ADDRESS_LENGTH,
    TABLE_ID,
    EmergencyLog,
    EmergencyRow,
    Settlement,
    close_unlisted,
    open_outages_query,
    outage_values,
    parse_emergency,
    unparsed_values,
)
from luyska.times import to_yerevan

FOLDER = Path(__file__).resolve().parent / "fixtures" / "ena"
SOURCES = json.loads((FOLDER / "sources.json").read_text(encoding="utf-8"))["fixtures"]
LOGS = sorted(name for name, entry in SOURCES.items() if "emergency" in entry["parts"])
URL = page_url(Language.HY)
NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)  # 13:00 in Yerevan


@cache
def fixture(name: str) -> EmergencyLog:
    language = Language.RU if name.endswith("-ru.html") else Language.HY
    return parse_emergency((FOLDER / name).read_bytes().decode("utf-8"), language)


def page(*rows: tuple[str, ...]) -> str:
    """A page with ENA's table, its header and `rows` (cells as they are, made-up text)."""
    body = "".join(
        "<tr>" + "".join(f'<td class="c"><span>{cell}</span></td>' for cell in row) + "</tr>"
        for row in rows
    )
    return (
        f'<html><body><form><table id="{TABLE_ID}" class="table-line"><thead><tr>'
        "<th>Անջատման ամսաթիվ</th><th>Հասցե</th><th>Բաժանորդների քանակ</th></tr></thead>"
        f"<tbody>{body}</tbody></table></form></body></html>"
    )


def one(address: str, start: str = "19.12.2026 10:00", count: str = "1") -> EmergencyRow:
    log = parse_emergency(page((start, address, count)), Language.HY)
    assert not log.malformed, log.malformed
    (row,) = log.rows
    return row


# --- Every fixture row ------------------------------------------------------------------------


@pytest.mark.parametrize("name", LOGS)
def test_every_row_of_the_fixtures_parses(name: str) -> None:
    """No row is skipped or malformed, and each start reads back as ENA wrote it."""
    log = fixture(name)
    cells = (FOLDER / name).read_bytes().decode("utf-8").count('class="termination-date"')
    assert len(log.rows) == cells > 0
    assert not log.malformed
    for row in log.rows:
        assert row.settlement.name
        assert row.text.startswith(f"{to_yerevan(row.starts_at):%d.%m.%Y %H:%M} | {row.address}")


def test_the_russian_page_lists_the_armenian_rows() -> None:
    """Pages fetched together: the same starts, counts and settlement types row by row. The
    Russian page drops the street in some rows, so it cannot key outages (D-037)."""
    hy, ru = fixture("2026-12-20-hy.html"), fixture("2026-12-20-ru.html")
    assert [(r.starts_at, r.subscribers, r.settlement.kind) for r in hy.rows] == [
        (r.starts_at, r.subscribers, r.settlement.kind) for r in ru.rows
    ]
    assert len(ru.by_outage()) < len(hy.by_outage())


def find(name: str, address: str) -> EmergencyRow:
    (row,) = {row.address: row for row in fixture(name).rows if row.address == address}.values()
    return row


# address → (area, street, way, house texts, unread)
type Split = tuple[str, str, str, list[str], tuple[str, ...]]
FIXTURE_ROWS: list[tuple[str, str, Split]] = [
    # Yerevan: a street, its houses, a lane or dead end of it (the way).
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ԱՂԱՅԱՆ փող. 12Ա", ("", "ԱՂԱՅԱՆ փող.", "", ["12Ա"], ())),
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ԱԲՈՎՅԱՆ փող.", ("", "ԱԲՈՎՅԱՆ փող.", "", [], ())),
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ԱՃԱՌՅԱՆ փող. 2 փակ. 6", ("", "ԱՃԱՌՅԱՆ փող.", "2 փակ.", ["6"], ())),
    (
        "2026-12-20",
        "ք.ԵՐԵՎԱՆ, ԽԱՂԱՂ ԴՈՆԻ փող. 1 նրբ. 5",
        ("", "ԽԱՂԱՂ ԴՈՆԻ փող.", "1 նրբ.", ["5"], ()),
    ),
    ("2025-03-25", "ք.ԵՐԵՎԱՆ, ՏԻՉԻՆԱՅԻ 3 նրբ. 2", ("", "ՏԻՉԻՆԱՅԻ 3 նրբ.", "", ["2"], ())),
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ՆՈՐ ՆՈՐՔԻ 7 զանգված", ("", "ՆՈՐ ՆՈՐՔԻ 7 զանգված", "", [], ())),
    # Blocks without a type word: the last token is the house, «-4» stays in the name.
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ-4 41", ("", "ԴԱՎԹԱՇԵՆ-4", "", ["41"], ())),
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ-4 2բ", ("", "ԴԱՎԹԱՇԵՆ-4", "", ["2բ"], ())),
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ-4", ("", "ԴԱՎԹԱՇԵՆ-4", "", [], ())),
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ՕՂԱԿԱՁԵՎ ԱՅԳԻ 2", ("", "ՕՂԱԿԱՁԵՎ ԱՅԳԻ", "", ["2"], ())),
    # A whole district, metro stations (no house; a capital type word stays in the name).
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ թաղ.", ("", "ԴԱՎԹԱՇԵՆ թաղ.", "", [], ())),
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ՇԵՆԳԱՎԻԹ մ/կայ.", ("", "ՇԵՆԳԱՎԻԹ մ/կայ.", "", [], ())),
    (
        "2026-12-20",
        "ք.ԵՐԵՎԱՆ, Գ.ՆԺԴԵՀԻ ՀՐԱՊԱՐԱԿ մ/կայ.",
        ("", "Գ.ՆԺԴԵՀԻ ՀՐԱՊԱՐԱԿ մ/կայ.", "", [], ()),
    ),
    # A part of the city before the street.
    ("2020-01-31", "ք.ԵՐԵՎԱՆ, ՋՐՎԵԺ, ԲԱՆԱՎԱՆ թաղ. 89", ("ՋՐՎԵԺ", "ԲԱՆԱՎԱՆ թաղ.", "", ["89"], ())),
    ("2026-12-20", "ք.ԵՐԵՎԱՆ, ՀԱԹ, Ա-3 ԹԱՂԱՄԱՍ 32", ("ՀԱԹ", "Ա-3 ԹԱՂԱՄԱՍ", "", ["32"], ())),
    # Elsewhere: a street inside a block, glued words, a lone house, only the settlement.
    (
        "2026-12-20",
        "ք.ԳԱՎԱՌ, ՀԱՑԱՌԱՏ թաղ. ՊԵՏՐՈՎԻ փող.",
        ("", "ՀԱՑԱՌԱՏ թաղ.", "ՊԵՏՐՈՎԻ փող.", [], ()),
    ),
    (
        "2026-12-20",
        "ք.ՀՐԱԶԴԱՆ, ՎԱՆԱՏՈՒՐթաղ.ՊՈՒՐԱԿԱՅԻՆփող. 8,8",
        ("", "ՎԱՆԱՏՈՒՐ թաղ.", "ՊՈՒՐԱԿԱՅԻՆ փող.", ["8"], ()),
    ),
    ("2026-12-20", "գ.ԽԱՉԱՂԲՅՈՒՐ, 1ՓՈՂ", ("", "1 ՓՈՂ", "", [], ())),
    ("2026-12-20", "գ.ԳՈՄՔ, Շ.8 ՓՈՂ.1", ("", "Շ.8 ՓՈՂ.", "", ["1"], ())),
    ("2026-12-20", "գ.ՂԱԶԱՐԱՎԱՆ, 1 փող\N{ONE DOT LEADER}", ("", "1 փող.", "", [], ())),
    ("2026-12-20", "գ.ՄԻՐԱՔ, Մայրուղի", ("", "Մայրուղի", "", [], ())),
    ("2026-12-20", "գ.ՋՐՎԵԺ, 7", ("", "", "", ["7"], ())),
    # «զանգ.» is a type word since LUY-026: the street ends there, the block is the way.
    (
        "2026-12-20",
        "գ.ՊՏՂՆԻ, 1 այգեգործական զանգ. 18 թաղ. 16",
        ("", "1 այգեգործական զանգ.", "18 թաղ.", ["16"], ()),
    ),
    ("2026-12-20", "գ.ԱՎՇԱՐ", ("", "", "", [], ())),
    # What is no house is unread, never dropped.
    ("2026-12-20", "ք.ՎԱՅՔ, ՄԱՅԻՍՅԱՆ փող. ՏՆԱԿ", ("", "ՄԱՅԻՍՅԱՆ փող.", "", [], ("ՏՆԱԿ",))),
]


@pytest.mark.parametrize(("day", "address", "split"), FIXTURE_ROWS)
def test_a_fixture_row_keeps_street_way_and_houses_apart(
    day: str, address: str, split: Split
) -> None:
    row = find(f"{day}-hy.html", address)
    houses = [found.house_text for found in row.houses.ranges]
    assert (row.area, row.street, row.houses.way, houses, row.houses.unread) == split


def test_the_settlement_keeps_its_type_and_old_district() -> None:
    assert find("2026-12-20-hy.html", "ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ-4").settlement == Settlement(
        SettlementKind.CITY, "ԵՐԵՎԱՆ"
    )
    row = find("2026-12-20-hy.html", "գ.ՆՈՐ ԿՅԱՆՔ (ԱՐԹԻԿԻ շրջ.), 4 փող. 3 նրբ. 4 փակ. 1")
    assert row.settlement == Settlement(SettlementKind.VILLAGE, "ՆՈՐ ԿՅԱՆՔ", "ԱՐԹԻԿԻ շրջ.")
    assert (row.street, row.houses.way) == ("4 փող.", "3 նրբ. 4 փակ.")
    ru = fixture("2026-12-20-ru.html").rows[0]
    assert ru.settlement.kind is SettlementKind.VILLAGE  # a village on the Russian page too


# --- Made-up rows -----------------------------------------------------------------------------


def test_the_trailing_number_of_a_block_without_a_type_word_is_its_house() -> None:
    row = one("ք.ԵՐԵՎԱՆ, ՆՈՐԱԳՅՈՒՂ 265")
    assert (row.street, [h.house_text for h in row.houses.ranges]) == ("ՆՈՐԱԳՅՈՒՂ", ["265"])
    row = one("ք.ԵՐԵՎԱՆ, ՍԻԼԻԿՅԱՆ 13 փող. 5")  # with a type word the number before it is a name
    assert (row.street, [h.house_text for h in row.houses.ranges]) == ("ՍԻԼԻԿՅԱՆ 13 փող.", ["5"])


# Plausible forms the fixtures lack (the reviewer agent's cases): address → split.
MADE_UP_ROWS: list[tuple[str, Split]] = [
    ("ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ-4 41, 43", ("", "ԴԱՎԹԱՇԵՆ-4", "", ["41", "43"], ())),
    ("ք.ԵՐԵՎԱՆ, ՆՈՐԱԳՅՈՒՂ 8, 10", ("", "ՆՈՐԱԳՅՈՒՂ", "", ["8", "10"], ())),
    ("ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ-4 41 Ա", ("", "ԴԱՎԹԱՇԵՆ-4", "", ["41 Ա"], ())),
    # A house word after the number hid the house (LUY-150; the log of 2025-03-18 has the first).
    (
        "ք.ԵՐԵՎԱՆ, ՀԱՂԹԱՆԱԿԻ ԱՄԱՌԱՆՈՑԱՅԻՆ 1 տար. 322 տուն",
        ("", "ՀԱՂԹԱՆԱԿԻ ԱՄԱՌԱՆՈՑԱՅԻՆ 1 տար.", "", ["322"], ()),
    ),
    ("ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ-4 41 շենք", ("", "ԴԱՎԹԱՇԵՆ-4", "", ["41"], ())),
    ("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9, 11", ("", "ԱԳԱՅԱՆ փող.", "", ["9", "11"], ())),
    ("ք.ԵՐԵՎԱՆ, ԿԱԶԱՉԻ ՊՈՍՏ, 128", ("", "ԿԱԶԱՉԻ ՊՈՍՏ", "", ["128"], ())),
    ("ք.ԵՐԵՎԱՆ, Ն.ԽԱՐԲԵՐԴ, ԲԱՆԱՎԱՆ թաղ. 89", ("Ն.ԽԱՐԲԵՐԴ", "ԲԱՆԱՎԱՆ թաղ.", "", ["89"], ())),
    ("ք.ԵՐԵՎԱՆ, ԱՐԱԲԿԻՐ, 17 փող. 5", ("ԱՐԱԲԿԻՐ", "17 փող.", "", ["5"], ())),
    ("ք.ԵՐԵՎԱՆ, ԱՋԱՓՆՅԱԿ թաղ., ԱՐԳԻՇՏԻ փող. 5", ("ԱՋԱՓՆՅԱԿ թաղ.", "ԱՐԳԻՇՏԻ փող.", "", ["5"], ())),
    # Beside the place (LUY-153; the log of 2026-12-25 has the first).
    ("ք.ԵՐԵՎԱՆ, ՀԱՂԹԱՆԱԿ զբոսայգի հարակից", ("", "ՀԱՂԹԱՆԱԿ զբոսայգի", "", [], ())),
    ("ք.ԵՐԵՎԱՆ, ՆՈՐԱԳՅՈՒՂ 265 հարակից", ("", "ՆՈՐԱԳՅՈՒՂ", "", ["265"], ())),
    ("ք.ԵՐԵՎԱՆ, ԱՃԱՌՅԱՆ փող. 2 փակ. հարակից", ("", "ԱՃԱՌՅԱՆ փող.", "2 փակ.", [], ())),
    # A capital type word stays one word: «Փ» alone is no «փ.» (a regression of LUY-026).
    ("ք.ԵՐԵՎԱՆ, ԱՂԱՅԱՆ Փող. 9", ("", "ԱՂԱՅԱՆ Փող.", "", ["9"], ())),
    ("ք.ԵՐԵՎԱՆ, ՓԱՐԱՔԱՐ Փակ. 3", ("", "ՓԱՐԱՔԱՐ Փակ.", "", ["3"], ())),
]


@pytest.mark.parametrize(("address", "split"), MADE_UP_ROWS)
def test_a_made_up_row_keeps_area_street_and_houses_apart(address: str, split: Split) -> None:
    row = one(address)
    houses = [found.house_text for found in row.houses.ranges]
    assert (row.area, row.street, row.houses.way, houses, row.houses.unread) == split


def test_a_closing_word_says_the_row_is_beside_its_address() -> None:
    """LUY-153: part of the name or an unread house before, so the row reached no one."""
    row = one("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9 հարակից")
    assert (row.beside, row.address) == (True, "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9 հարակից")
    assert row.content_hash != one("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9").content_hash
    for address in ("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "ք.ԵՐԵՎԱՆ", "ք.ԵՐԵՎԱՆ, հարակից"):
        assert not one(address).beside, address


def test_the_start_is_yerevan_wall_time_in_utc() -> None:
    row = one("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", start="20.12.2026 00:30", count="153")
    assert row.starts_at == datetime(2026, 12, 19, 20, 30, tzinfo=UTC)
    assert row.subscribers == 153
    assert row.text == "20.12.2026 00:30 | ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9 | 153"


def test_the_outage_key_is_the_start_and_the_address_only() -> None:
    plain = one("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9")
    hidden = one("ք.ԵՐԵՎԱՆ,  ԱԳԱՅԱՆ\N{SOFT HYPHEN} փող.\N{ZERO WIDTH SPACE} 9", count="7")
    assert hidden.address == plain.address
    assert hidden.content_hash == plain.content_hash  # the count is no part of it
    assert one("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 11").content_hash != plain.content_hash
    later = one("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", start="19.12.2026 10:05")
    assert later.content_hash != plain.content_hash
    assert len(plain.content_hash) == 64
    joined = one("ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ\N{ZERO WIDTH JOINER} փող.\N{VARIATION SELECTOR-16} 9")
    assert joined.content_hash == plain.content_hash


def test_a_change_of_case_or_spacing_keeps_every_outage() -> None:
    """ENA adding a space beside a period or comma, or writing a type word in capitals, must
    not end every outage and start them again."""
    html = (FOLDER / "2026-12-20-hy.html").read_bytes().decode("utf-8")
    respaced = html.replace("ք.ԵՐԵՎԱՆ, ", "ք. ԵՐԵՎԱՆ ,").replace("փող. ", "ՓՈՂ . ")
    assert respaced != html
    again = parse_emergency(respaced, Language.HY)
    assert again.by_outage().keys() == fixture("2026-12-20-hy.html").by_outage().keys()


MALFORMED: list[tuple[tuple[str, ...], str]] = [
    (("19.12.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9"), "cells"),
    (("19.12.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1", "2"), "cells"),
    (("31.02.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"), "start"),
    (("19.12.2026 25:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"), "start"),
    (("2026-12-19 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"), "start"),
    (("01.01.0001 00:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"), "start"),  # ASP.NET's empty date
    (("31.12.9999 23:59", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"), "start"),
    (("", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"), "start"),
    (("19.12.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "մեկ"), "subscribers"),
    (("19.12.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "-1"), "subscribers"),
    (("19.12.2026 10:00", "", "1"), "address"),
    (("19.12.2026 10:00", "ք.ԵՐԵՎԱՆ, " + "Ա" * ADDRESS_LENGTH, "1"), "address"),
    (("19.12.2026 10:00", "ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"), "settlement"),
    (("19.12.2026 10:00", "ավ.ԱԲՈՎՅԱՆ, ԱԳԱՅԱՆ փող. 9", "1"), "settlement"),
    (("19.12.2026 10:00", "ք.ԵՐԵՎԱՆ ԱԳԱՅԱՆ փող. 9", "1"), "settlement"),
    (("19.12.2026 10:00", "ք.ԵՐԵՎԱՆ ԴԱՎԹԱՇԵՆ-4 41", "1"), "settlement"),  # a comma missing
    (
        ("19.12.2026 10:00", "ք.\N{HEBREW LETTER ALEF}\N{HEBREW LETTER BET}, ԱԳԱՅԱՆ փող. 9", "1"),
        "settlement",
    ),
    (("19.12.2026 10:00", "գ.ԱԳԱՐԱԿ (ԱՇՏԱՐԱԿԻ \N{HEBREW LETTER ALEF})", "1"), "settlement"),
    (("19.12.2026 10:00", "г.ЕРЕВАН, АГАЯН ул. 9", "1"), "settlement"),  # Russian, read as hy
]


@pytest.mark.parametrize(("cells", "problem"), MALFORMED)
def test_a_malformed_row_is_kept_and_the_others_still_parse(
    cells: tuple[str, ...], problem: str
) -> None:
    log = parse_emergency(
        page(("19.12.2026 09:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 7", "1"), cells), Language.HY
    )
    assert len(log.rows) == 1
    (row,) = log.malformed
    assert row.problem == problem
    assert row.text == " | ".join(cells)[:LINE_LENGTH]
    assert log.malformed_share == 0.5


def test_the_header_and_blank_rows_are_skipped() -> None:
    log = parse_emergency(page(("", "", ""), ("19.12.2026 09:00", "գ.ԱՎՇԱՐ", "3")), Language.HY)
    assert (len(log.rows), log.malformed) == (1, ())
    assert parse_emergency(page(), Language.HY) == EmergencyLog(Language.HY, (), ())


@pytest.mark.parametrize(
    ("html", "message"),
    [
        ("<html><body><table id='other'><tr><td>1</td></tr></table></body></html>", "no emergency"),
        (page(("19.12.2026 09:00", "գ.ԱՎՇԱՐ", "3")).split("</table>")[0], "cut off"),
        (page() + page(), "2 emergency tables"),
        (  # the id in text before the table, another table's end after it: still cut off
            f"<p>{TABLE_ID}</p><table></table>"
            + page(("19.12.2026 09:00", "գ.ԱՎՇԱՐ", "3")).split("</table>")[0],
            "cut off",
        ),
    ],
)
def test_a_page_without_one_whole_table_is_refused(html: str, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse_emergency(html, Language.HY)


@pytest.mark.timed
@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ("<tr><td>x" * 20_000, "rows inside rows"),  # unclosed: html.parser nests them
        ("<tr><td><table><tr><td>x</td></tr></table></td></tr>", "another table"),
    ],
)
def test_a_table_of_nested_rows_is_refused_quickly(rows: str, message: str) -> None:
    """Nested rows made each cell's text hold all rows below it: 20 s for 10 000 levels."""
    html = page().replace("<tbody>", f"<tbody>{rows}")
    started = perf_counter()
    with pytest.raises(ParseError, match=message):
        parse_emergency(html, Language.HY)
    assert perf_counter() - started < 2


def test_a_table_too_large_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    html = page(*(address(house) for house in range(1, 40)))
    monkeypatch.setattr(emergency, "TABLE_LENGTH", len(html) // 2)
    with pytest.raises(ParseError, match="too large"):
        parse_emergency(html, Language.HY)


@pytest.mark.timed
def test_a_table_of_too_many_rows_is_refused_quickly() -> None:
    """LUY-029's security review: 20 000 distinct rows fit in `TABLE_LENGTH`; each is an outage
    or a line, every run."""
    rows = "<tr><td>1</td><td>2</td><td>3</td></tr>" * (emergency.MAX_ROWS + 1)
    started = perf_counter()
    with pytest.raises(ParseError, match="more than 10000 rows"):
        parse_emergency(f'<table id="{TABLE_ID}">{rows}</table>', Language.HY)
    assert perf_counter() - started < 3


@pytest.mark.timed
def test_a_page_of_unclosed_table_tags_is_searched_quickly() -> None:
    started = perf_counter()
    with pytest.raises(ParseError, match="no emergency table"):
        parse_emergency(f"<p id={TABLE_ID}>" * 50_000 + "<table " * 400_000, Language.HY)
    assert perf_counter() - started < 2


@pytest.mark.timed
def test_a_hostile_cell_is_malformed_quickly() -> None:
    """Compatibility characters NFKC is slow on: the address is capped before any text work."""
    started = perf_counter()
    log = parse_emergency(page(("19.12.2026 09:00", "\ufdfa" * 100_000, "1")), Language.HY)
    assert perf_counter() - started < 2
    assert [row.problem for row in log.malformed] == ["address"]
    assert len(log.malformed[0].text) == LINE_LENGTH


# --- Outages and unparsed lines ---------------------------------------------------------------


def test_one_outage_per_start_and_address() -> None:
    """ENA lists some addresses twice at one start (other subscribers there): one outage whose
    raw text holds both rows."""
    log = fixture("2026-12-20-hy.html")
    values = outage_values(log, URL)
    assert len(values) == len({row.content_hash for row in log.rows}) == 925 < len(log.rows)
    merged = [v for v in values if "Հ.ՔՈՉԱՐԻ փող. 27" in v["raw_text"]]
    assert [len(v["raw_text"].splitlines()) for v in merged] == [2]
    assert merged[0]["raw_text"].splitlines() == [
        "11.06.2026 14:30 | ք.ԵՐԵՎԱՆ, Հ.ՔՈՉԱՐԻ փող. 27 | 56",
        "11.06.2026 14:30 | ք.ԵՐԵՎԱՆ, Հ.ՔՈՉԱՐԻ փող. 27 | 64",
    ]
    assert {(v["utility"], v["kind"], v["ends_at"], v["language"]) for v in values} == {
        (Utility.POWER, OutageKind.EMERGENCY, None, Language.HY)
    }


def test_the_rows_of_one_outage_in_another_order_change_nothing() -> None:
    """LUY-029, live: ENA lists the rows of one start in another order from fetch to fetch; the
    raw text flipped, and the outage counted as changed every other run."""
    one, five = ("20.12.2026 20:04", "գ.ԱՌԻՆՋ, Բ թաղ. 3 փող.", "1"), ("20.12.2026 20:04", "գ.ԱՌԻՆՋ, Բ թաղ. 3 փող.", "5")  # fmt: skip  # noqa: E501
    first = outage_values(parse_emergency(page(one, five), Language.HY), URL)
    assert first == outage_values(parse_emergency(page(five, one), Language.HY), URL)


def test_the_outages_of_a_fixture_are_stored(db: SQLAlchemy) -> None:
    log = fixture("2026-12-20-hy.html")
    db.session.execute(sa.insert(Outage), outage_values(log, URL))
    stored = db.session.execute(sa.select(Outage.content_hash, Outage.starts_at)).all()
    assert len(stored) == 925
    oldest = min(starts_at for _, starts_at in stored)
    assert oldest == datetime(2025, 2, 13, 15, 55, tzinfo=UTC)  # 13.02.2025 19:55 in Yerevan


def test_malformed_rows_become_unparsed_lines(db: SQLAlchemy) -> None:
    html = page(
        ("31.02.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"),
        ("31.02.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"),  # the same text: one line
        ("19.12.2026 10:00", "ավ.ԱԲՈՎՅԱՆ", "1"),
    )
    log = parse_emergency(html, Language.HY)
    values = unparsed_values(log, URL)
    assert [v["raw_text"] for v in values] == [
        "31.02.2026 10:00 | ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9 | 1",
        "19.12.2026 10:00 | ավ.ԱԲՈՎՅԱՆ | 1",
    ]
    assert unparsed_values(log, URL) == values  # the next fetch finds the lines it stored
    other = unparsed_values(log, page_url(Language.HY) + "&x=1")
    assert {v["content_hash"] for v in other}.isdisjoint(v["content_hash"] for v in values)
    db.session.execute(sa.insert(UnparsedLine), values)
    assert db.session.scalar(sa.select(sa.func.count()).select_from(UnparsedLine)) == 2


def test_a_page_read_in_the_wrong_language_closes_nothing(db: SQLAlchemy) -> None:
    """The settlement types belong to the page's language: a Russian page read as Armenian (a
    language cookie, a changed `lang` code) has no valid row, so it stores and closes nothing."""
    db.session.execute(sa.insert(Outage), outage_values(fixture("2026-12-20-hy.html"), URL))
    russian = (FOLDER / "2026-12-20-ru.html").read_bytes().decode("utf-8")
    wrong = parse_emergency(russian, Language.HY)
    assert (wrong.rows, len(wrong.malformed)) == ((), 933)
    assert {row.problem for row in wrong.malformed} == {"settlement"}
    assert outage_values(wrong, URL) == []
    assert close_unlisted(db.session, wrong, URL, NOW) == 0
    assert db.session.scalar(sa.select(sa.func.count()).where(Outage.ends_at.is_not(None))) == 0
    with pytest.raises(ValueError, match="en"):
        parse_emergency(russian, Language.EN)


def test_only_the_armenian_page_is_stored(db: SQLAlchemy) -> None:
    russian = fixture("2026-12-20-ru.html")
    for call in (
        lambda: outage_values(russian, URL),
        lambda: unparsed_values(russian, URL),
        lambda: close_unlisted(db.session, russian, URL, NOW),
    ):
        with pytest.raises(ValueError, match="Armenian"):
            call()


# --- Expiry: an outage is open while the log lists it ----------------------------------------


def address(house: int) -> tuple[str, str, str]:
    return ("19.12.2026 10:00", f"ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. {house}", "1")


def store(db: SQLAlchemy, *rows: tuple[str, ...], url: str = URL) -> EmergencyLog:
    log = parse_emergency(page(*rows), Language.HY)
    db.session.execute(sa.insert(Outage), outage_values(log, url))
    return log


def ends(db: SQLAlchemy) -> dict[str, datetime | None]:
    return dict(db.session.execute(sa.select(Outage.raw_text, Outage.ends_at)).all())


def test_an_outage_the_log_no_longer_lists_ends_at_the_fetch(db: SQLAlchemy) -> None:
    store(db, address(1), address(2), address(3))
    later = parse_emergency(page(address(1), address(3), address(4)), Language.HY)
    assert close_unlisted(db.session, later, URL, NOW) == 1
    assert ends(db) == {
        "19.12.2026 10:00 | ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 1 | 1": None,
        "19.12.2026 10:00 | ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 2 | 1": NOW,
        "19.12.2026 10:00 | ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 3 | 1": None,
    }
    assert close_unlisted(db.session, later, URL, NOW + timedelta(minutes=30)) == 0


def test_closing_touches_only_the_open_outages_of_the_log(db: SQLAlchemy) -> None:
    store(db, address(1))
    store(db, address(2), url=URL + "&other=1")  # another page
    store(db, ("21.12.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 3", "1"))  # starts after the fetch
    earlier = NOW - timedelta(hours=1)
    closed = store(db, address(4))
    db.session.execute(
        sa.update(Outage)
        .where(Outage.content_hash == closed.rows[0].content_hash)
        .values(ends_at=earlier)
    )
    planned = store(db, address(5))
    db.session.execute(
        sa.update(Outage)
        .where(Outage.content_hash == planned.rows[0].content_hash)
        .values(kind=OutageKind.PLANNED)
    )
    later = parse_emergency(page(address(6)), Language.HY)
    assert close_unlisted(db.session, later, URL, NOW) == 1
    row = "19.12.2026 10:00 | ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. {} | 1"
    assert ends(db) == {
        row.format(1): NOW,  # the only open emergency outage of this page that started
        row.format(2): None,
        row.format(3).replace("19.12", "21.12"): None,
        row.format(4): earlier,
        row.format(5): None,
    }


@pytest.mark.parametrize(
    "rows",
    [
        (),  # a page that lists no row
        (address(9), ("31.02.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1")),  # half malformed
    ],
)
def test_a_broken_log_closes_nothing(
    db: SQLAlchemy, caplog: pytest.LogCaptureFixture, rows: tuple[tuple[str, ...], ...]
) -> None:
    store(db, address(1), address(2))
    broken = parse_emergency(page(*rows), Language.HY)
    with caplog.at_level(logging.WARNING, logger=emergency.__name__):
        assert close_unlisted(db.session, broken, URL, NOW) == 0
    assert set(ends(db).values()) == {None}
    assert "no outage closed" in caplog.text


def test_a_few_malformed_rows_do_not_stop_closing(db: SQLAlchemy) -> None:
    store(db, address(1), address(2))
    rows = [address(house) for house in range(3, 22)]  # 19 rows + 1 malformed: 5 %
    rows.append(("31.02.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9", "1"))
    log = parse_emergency(page(*rows), Language.HY)
    assert log.malformed_share == emergency.MAX_MALFORMED_SHARE
    assert close_unlisted(db.session, log, URL, NOW) == 2


def subset(name: str, keep: object) -> EmergencyLog:
    """The fixture's page cut down to the rows `keep` accepts."""
    rows = [tuple(row.text.split(" | ")) for row in fixture(name).rows if keep(row)]
    return parse_emergency(page(*rows), Language.HY)


def test_a_page_that_drops_most_outages_at_once_closes_none(
    db: SQLAlchemy, caplog: pytest.LogCaptureFixture
) -> None:
    """A paged, cut or rewritten page (the first 50 rows, one row) looks like power back
    everywhere: refused, as an error, unless a person forces it."""
    log = fixture("2026-12-20-hy.html")
    db.session.execute(sa.insert(Outage), outage_values(log, URL))
    first = {row.content_hash for row in log.rows[:50]}
    paged = subset("2026-12-20-hy.html", lambda row: row.content_hash in first)
    with caplog.at_level(logging.ERROR, logger=emergency.__name__):
        assert close_unlisted(db.session, paged, URL, NOW) == 0
        assert (
            close_unlisted(db.session, paged.__class__(Language.HY, log.rows[:1], ()), URL, NOW)
            == 0
        )
    assert "875 of 925 open outages unlisted; none closed" in caplog.text
    assert "force 875" in caplog.text
    assert close_unlisted(db.session, paged, URL, NOW, force=874) == 0  # the page dropped more
    with caplog.at_level(logging.WARNING, logger=emergency.__name__):
        assert close_unlisted(db.session, paged, URL, NOW, force=875) == 925 - len(first)
    assert "forced, 875 of 925 open outages closed" in caplog.text


def test_an_incident_restored_at_once_closes(db: SQLAlchemy) -> None:
    """ENA drops one incident's rows together: 157 of 933 rows started on 20.12.2026."""
    log = fixture("2026-12-20-hy.html")
    db.session.execute(sa.insert(Outage), outage_values(log, URL))
    today = datetime(2026, 12, 19, 20, 0, tzinfo=UTC)  # 20.12.2026 00:00 in Yerevan
    restored = subset("2026-12-20-hy.html", lambda row: row.starts_at < today)
    gone = len(log.by_outage()) - len(restored.by_outage())
    assert 100 < gone <= emergency.CLOSE_FLOOR
    assert close_unlisted(db.session, restored, URL, NOW) == gone


def test_many_outages_close_in_chunks(db: SQLAlchemy, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(emergency, "_CLOSE_CHUNK", 2)
    store(db, *(address(house) for house in range(1, 6)))
    log = parse_emergency(page(address(99)), Language.HY)
    assert close_unlisted(db.session, log, URL, NOW) == 5
    assert set(ends(db).values()) == {NOW}


def test_the_open_outages_are_found_through_the_index_on_their_end(
    db: SQLAlchemy, assert_uses_index: object
) -> None:
    assert_uses_index(open_outages_query(URL, NOW), "ix_outage_ends_at")
