"""The house-number parser (LUY-020): `luyska.addresses.houses`."""

import random
import re
from time import perf_counter

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy

from luyska.addresses.houses import HouseRange, Houses, parse_houses
from luyska.addresses.normalize import StreetType, type_word
from luyska.models import City, District, Outage, OutageKind, OutageTarget, Street, Utility
from luyska.models.outage import HOUSE_TEXT_LENGTH, LINE_LENGTH
from luyska.times import utc_now

type Range = tuple[int, int, str]


def ranges(text: str) -> list[Range]:
    houses = parse_houses(text)
    assert (houses.way, houses.unread) == ("", ())
    return [tuple(found) for found in houses.ranges]


# What stands after the street's type word on ENA's Armenian page (2026-12-17).
EMERGENCY_LOG: list[tuple[str, list[Range]]] = [
    ("16", [(16, 16, "16")]),
    ("30Ա", [(30, 30, "30Ա")]),
    ("2բ", [(2, 2, "2բ")]),
    ("2/1", [(2, 2, "2/1")]),
    ("8/161/1", [(8, 8, "8/161/1")]),
    ("21-23", [(21, 23, "21-23")]),
    ("8,10", [(8, 8, "8"), (10, 10, "10")]),
    ("2,2Ա,2Բ,4,", [(2, 2, "2"), (2, 2, "2Ա"), (2, 2, "2Բ"), (4, 4, "4")]),
    ("16.24", [(16, 16, "16"), (24, 24, "24")]),
    ("22-1", [(22, 22, "22-1")]),  # backwards: no range
    ("5Բ2", [(5, 5, "5Բ2")]),
    ("5 ԱՎՏ", [(5, 5, "5 ԱՎՏ")]),
]
PLANNED: list[tuple[str, list[Range]]] = [
    ("20 շենք", [(20, 20, "20")]),
    ("45/2, 53–55 հասցեներ", [(45, 45, "45/2"), (53, 55, "53–55")]),
    ("32–73 առանձնատներ", [(32, 73, "32–73")]),
    ("49/1 հասցե", [(49, 49, "49/1")]),
    ("20/1 և 22/2", [(20, 20, "20/1"), (22, 22, "22/2")]),
    # Rooms of one building, not houses.
    ("20 հասցեի 67, 70, 50, 59 տարածքներ", [(20, 20, "20")]),
    ("20 հասցեի 67 տարածք, 22 շենք", [(20, 20, "20"), (22, 22, "22")]),
    ("6Ա, 8, 52 հասցներ", [(6, 6, "6Ա"), (8, 8, "8"), (52, 52, "52")]),
    ("5, 7, 9 բ շենքեր", [(5, 5, "5"), (7, 7, "7"), (9, 9, "9 բ")]),
    (", 1, 95/5, 115 հասցեներ", [(1, 1, "1"), (95, 95, "95/5"), (115, 115, "115")]),
    ("8-րդ և 9-րդ շենքեր", [(8, 8, "8"), (9, 9, "9")]),
    ("217–238, 241–242 շենքեր", [(217, 238, "217–238"), (241, 242, "241–242")]),
    ("47՝ «Յուքոմ» ՓԲԸ", [(47, 47, "47՝ «Յուքոմ» ՓԲԸ")]),  # one company there: not exact
    # Older announcements (LUY-026): the article, the kind of house.
    ("43, 45, 47 շենքերը", [(43, 43, "43"), (45, 45, "45"), (47, 47, "47")]),
    ("38-85 սեփական տները", [(38, 85, "38-85")]),
    ("13 շենքը և 25-43 սեփական տները", [(13, 13, "13"), (25, 43, "25-43")]),
    ("36 սեփական տուն", [(36, 36, "36")]),
    ("36 առանձնատուն", [(36, 36, "36")]),
    ("6, 8 բնակելի շենքեր", [(6, 6, "6"), (8, 8, "8")]),
    ("3-5 բազմաբնակարանային շենքեր", [(3, 5, "3-5")]),
    ("1/1, 1/2 հանրակացարաններ", [(1, 1, "1/1"), (1, 1, "1/2")]),
    ("4-6 բարակները", [(4, 6, "4-6")]),
    ("22-59սեփական տներ", [(22, 59, "22-59")]),
    # Entrances of one house, not houses 7 to 13 (a regression of LUY-026).
    ("16 շենքի 7-13 մուտքերը", [(16, 16, "16 շենքի 7-13 մուտքերը")]),
]
TYPED: list[tuple[str, list[Range]]] = [
    (" 12 ", [(12, 12, "12")]),
    ("дом 5", [(5, 5, "5")]),
    ("д.5", [(5, 5, "5")]),
    ("5 д", [(5, 5, "5 д")]),  # a letter, not the word
    ("№ 7", [(7, 7, "7")]),
    ("No. 7", [(7, 7, "7")]),
    ("շ. 7", [(7, 7, "7")]),
    ("12 кв. 5", [(12, 12, "12")]),
    ("дом 5, кв 3", [(5, 5, "5")]),
    ("12, apt 5b", [(12, 12, "12")]),
    ("9-Ա", [(9, 9, "9-Ա")]),
    ("24а/1", [(24, 24, "24а/1")]),
    ("2Ա-2Գ", [(2, 2, "2Ա-2Գ")]),
    ("10/2 - 14", [(10, 14, "10/2 - 14")]),
    ("12 3", [(12, 12, "12"), (3, 3, "3")]),  # a missing comma loses no house
    ("9 բ 11", [(9, 9, "9 բ"), (11, 11, "11")]),
    ("21st", [(21, 21, "21")]),
    ("1\N{SOFT HYPHEN}2", [(12, 12, "12")]),
    ("8, 8", [(8, 8, "8")]),
    ("16\N{ONE DOT LEADER}24", [(16, 16, "16"), (24, 24, "24")]),  # typed for a period
    ("\N{FULLWIDTH DIGIT FIVE}", [(5, 5, "5")]),
    ("8-ից 12 շենքեր", [(8, 12, "8-12")]),
    ("8-ից մինչև 12", [(8, 12, "8-12")]),
    ("с 12 по 16", [(12, 16, "12-16")]),
    ("12\N{FIGURE DASH}16", [(12, 16, "12\N{FIGURE DASH}16")]),
    ("8և10", [(8, 8, "8"), (10, 10, "10")]),
    ("8 ԵՎ 10", [(8, 8, "8"), (10, 10, "10")]),
    ("թիվ 5 շենք", [(5, 5, "5")]),
    ("շենք16", [(16, 16, "16")]),
    ("дом-16", [(16, 16, "16")]),
    ("shenq 12", [(12, 12, "12")]),
    # Part of a house: the house, not exactly.
    ("16 корп. 2", [(16, 16, "16 корп. 2")]),
    ("16 к. 2, 18", [(16, 16, "16 к. 2"), (18, 18, "18")]),
    ("5 подъезд 2 кв. 7", [(5, 5, "5 подъезд 2")]),
    ("12 շենքի 1-ին, 2-րդ մուտքեր", [(12, 12, "12 շենքի 1-ին, 2-րդ մուտքեր")]),
    ("8, 12 մուտք 2", [(8, 8, "8"), (12, 12, "12 մուտք 2")]),
    # A company's name holds no house and no way.
    ("47՝ «Հորիզոն 95» ՍՊԸ", [(47, 47, "47՝ «Հորիզոն 95» ՍՊԸ")]),
    ("47 «Մետրո» ՓԲԸ, 49", [(47, 47, "47 «Մետրո» ՓԲԸ"), (49, 49, "49")]),
    # Rooms are left out only as a list of numbers: nothing else may go with them.
    ("20 հասցեի և 22 հասցեի տարածքներ", [(20, 20, "20 հասցեի"), (22, 22, "22 հասցեի տարածքներ")]),
    ("20 շենքի մասնակի, 22 շենք, 24 հասցեի 5 տարածք",
     [(20, 20, "20 շենքի մասնակի"), (22, 22, "22"), (24, 24, "24")]),
]  # fmt: skip


@pytest.mark.parametrize(("text", "expected"), [*EMERGENCY_LOG, *PLANNED, *TYPED])
def test_houses(text: str, expected: list[Range]) -> None:
    assert ranges(text) == expected


@pytest.mark.parametrize(
    ("text", "way", "houses"),
    [
        ("2 туп. 6", "2 туп.", [6]),
        ("2 փակ. 6", "2 փակ.", [6]),
        ("2 dead end 6", "2 dead end", [6]),
        ("նրբ. 3", "նրբ.", [3]),
        ("3 նրբ. 4 փակ. 1", "3 նրբ. 4 փակ.", [1]),
        ("2 շարք 8", "2 շարք", [8]),
        ("5 փող. 7, 9", "5 փող.", [7, 9]),
        ("1-ին նրբանցք 5", "1-ին նրբանցք", [5]),
        ("2 հատված 33", "2 հատված", [33]),
        ("2 հատ.", "2 հատ.", []),
        ("12 նրբ.", "12 նրբ.", []),
        ("14ՓԱԿ", "14ՓԱԿ", []),  # no period
        ("ՊԵՏՐՈՎԻ փող.", "ՊԵՏՐՈՎԻ փող.", []),
        # Review of LUY-135: ENA's misspelt lane words were house 3, the street hit for sure.
        ("3-րդ նրբանք", "3-րդ նրբանք", []),
        ("3-րդ նրբանցի", "3-րդ նրբանցի", []),
    ],
)
def test_a_way_before_the_house(text: str, way: str, houses: list[int]) -> None:
    found = parse_houses(text)
    assert (found.way, [r.house_from for r in found.ranges], found.unread) == (way, houses, ())


@pytest.mark.parametrize("text", [None, "", "  ", ",", ".", "-  ", "«»", "\x00"])
def test_no_house_is_the_whole_street(text: str | None) -> None:
    assert parse_houses(text) == Houses()


@pytest.mark.parametrize(
    ("text", "read", "unread"),
    [
        ("կրպակ", [], ("կրպակ",)),
        ("ՏՆԱԿ", [], ("ՏՆԱԿ",)),
        ("2, կրպակ", [2], ("կրպակ",)),
        ("0", [], ("0",)),
        ("12345", [], ("12345",)),
        ("«Հորիզոն 95» ՍՊԸ", [], ("«Հորիզոն 95» ՍՊԸ",)),  # a company's name
        ("5, 2 նրբ. 6", [], ("5, 2 նրբ. 6",)),  # several ways
        ("3, 4, 5, 8 փողոցներ մասնակի", [], ("3, 4, 5, 8 փողոցներ մասնակի",)),
        ("5, 7, 9 փողոցների առանձնատներ", [], ("5, 7, 9 փողոցների առանձնատներ",)),
        ("6-րդ, 7-րդ միկրոշրջաններ", [], ("6-րդ, 7-րդ միկրոշրջաններ",)),
        ("5 2 նրբ.", [], ("5 2 նրբ.",)),
        ("5 տուն 2 նրբ. 6", [], ("5 տուն 2 նրբ. 6",)),
        ("12 near metro", [], ("12 near metro",)),
        ("12 кв. 5, 7", [], ("12 кв. 5, 7",)),  # a flat or a house?
        ("թիվ 11 դպրոց", [], ("թիվ 11 դպրոց",)),  # a school
        ("շենք", [], ("շենք",)),
        ("2-3 նրբ. 5", [], ("2-3 նրբ. 5",)),
        ("5 " + "Ա" * HOUSE_TEXT_LENGTH, [], ("5 " + "Ա" * HOUSE_TEXT_LENGTH,)),
        ("1," * LINE_LENGTH, [], (("1," * LINE_LENGTH)[:LINE_LENGTH],)),  # `UnparsedLine`'s limit
    ],
)
def test_what_is_no_house_is_kept_as_unread(text: str, read: list[int], unread: tuple[str]) -> None:
    found = parse_houses(text)
    assert [r.house_from for r in found.ranges] == read
    assert found.unread == unread


@pytest.mark.parametrize(
    "text",
    ["12кв5", "12кв.5", "12-5 кв", "12/5 кв", "12 5 кв", "12, 5 кв.", "12 кв. 5-7", "12 кв. 5/6",
     "12 кв. 5 б", "12 кв. 5-а", "12 кв. №5", "12 кв.:5", "12 apt #5", "12 unit 5",
     "12 квартиры 5", "12 շենք, 5 բնակարան", "12 bn 5", "12 кв 45/1",
     "12 բնակ. 5", "12 շենք, բն. 5", "12 kv. 5", "дом 12 кв 3",
     "12 кв \N{FULLWIDTH DIGIT FIVE}", "12 кв. 3-40", "12 кв 2–9999"],
)  # fmt: skip
def test_a_flat_never_survives(text: str) -> None:
    """Security audit of LUY-020: flats are personal data, and what was left around a removed one
    joined into a range («5 кв. 3-40» was houses 5 to 40)."""
    assert ranges(text) == [(12, 12, "12")]


@pytest.mark.parametrize("text", ["12 кв. ա5", "кв. 12", "5 кв", "բնակարան 5"])
def test_a_flat_in_an_unknown_form_is_no_house(text: str) -> None:
    houses = parse_houses(text)
    assert houses.ranges == ()
    assert houses.unread  # nor is it the whole street


def test_control_characters_are_spaces() -> None:
    assert ranges("12\x1b,\x073\x9b\n4") == [(12, 12, "12"), (3, 3, "3"), (4, 4, "4")]


@pytest.mark.parametrize(
    ("text", "exact"),
    [("16", True), ("21-23", True), ("53–55", True), ("30Ա", False), ("1/2", False),
     ("22-1", False), ("5 ԱՎՏ", False), ("2Ա-2Գ", False), ("47՝ «Յուքոմ»", False),
     ("1-501", True), ("1-9999", False)],
)  # fmt: skip
def test_exact_is_false_when_the_text_says_more_than_the_numbers(text: str, exact: bool) -> None:
    (found,) = parse_houses(text).ranges
    assert found.exact is exact


def test_a_houses_own_text_reads_the_same_again() -> None:
    """A stored `house_text` is parsed again to compare a place with it (LUY-058)."""
    for text, _ in [*EMERGENCY_LOG, *PLANNED, *TYPED]:
        for found in parse_houses(text).ranges:
            assert parse_houses(found.house_text).ranges == (found,)


def row(house_from: int | None, house_to: int | None, text: str | None, partial: bool) -> dict:
    return {
        "house_from": house_from,
        "house_to": house_to,
        "house_text": text,
        "partial": partial,
    }


@pytest.mark.parametrize(
    ("text", "way_found", "rows"),
    [
        ("", False, [row(None, None, None, False)]),
        ("21-23, 30Ա", False, [row(21, 23, "21-23", False), row(30, 30, "30Ա", False)]),
        ("2 փակ. 6", False, [row(6, 6, "2 փակ. 6", True)]),  # not house 6 of the street itself
        ("2 փակ. 6", True, [row(6, 6, "6", False)]),
        ("2 փակ.", False, [row(None, None, "2 փակ.", True)]),
        ("2 փակ.", True, [row(None, None, None, False)]),
        ("կրպակ", False, []),  # unread: no alert for the whole street
        ("2, կրպակ", False, [row(2, 2, "2", False)]),
    ],
)
def test_target_columns(text: str, way_found: bool, rows: list[dict]) -> None:
    assert parse_houses(text).target_columns(way_found=way_found) == rows


def test_a_long_way_never_pushes_the_text_over_the_columns_length() -> None:
    name = "Ա" * HOUSE_TEXT_LENGTH
    assert parse_houses(f"{name} փող. 6").target_columns() == [row(6, 6, "6", True)]
    (found,) = parse_houses(f"{name} փող.").target_columns()
    assert len(found["house_text"]) == HOUSE_TEXT_LENGTH


def test_the_columns_make_stored_targets(
    db: SQLAlchemy, yerevan: tuple[City, District, Street]
) -> None:
    city, _, street = yerevan
    outage = Outage(
        utility=Utility.POWER,
        kind=OutageKind.EMERGENCY,
        starts_at=utc_now(),
        source_url="https://www.ena.am/Info.aspx?id=5&lang=1",
        raw_text="row",
        language="hy",
        content_hash="0" * 64,
    )
    for text in ("2,2Ա,4", "2 փակ. 6", ""):
        for columns in parse_houses(text).target_columns():
            outage.targets.append(OutageTarget(city=city, street=street, **columns))
    db.session.add(outage)
    db.session.commit()
    stored = db.session.execute(
        sa.select(
            OutageTarget.house_from,
            OutageTarget.house_text,
            OutageTarget.partial,
            OutageTarget.whole_street,
        ).order_by(OutageTarget.id)
    )
    assert [tuple(found) for found in stored] == [
        (2, "2", False, False),
        (2, "2Ա", False, False),
        (4, "4", False, False),
        (6, "2 փակ. 6", True, False),
        (None, None, False, True),
    ]


@pytest.mark.parametrize(
    ("word", "street_type"),
    [("փակ", StreetType.DEAD_END), ("ՓԱԿ.", StreetType.DEAD_END), ("նրբանցք", StreetType.LANE),
     ("пер", StreetType.LANE), ("nrbantsq", StreetType.LANE), ("շենք", None), ("", None),
     ("Փ", None), ("փ.", StreetType.STREET)],  # one letter needs its period (LUY-026)
)  # fmt: skip
def test_type_word(word: str, street_type: StreetType | None) -> None:
    assert type_word(word) is street_type


@pytest.mark.parametrize(
    ("word", "street_type"),
    [("թաղ", None), ("Թաղ.", StreetType.BLOCK), ("փակ", None), ("փ.", StreetType.STREET),
     ("նրբանցք", StreetType.LANE)],
)  # fmt: skip
def test_a_strict_type_word_needs_its_period(word: str, street_type: StreetType | None) -> None:
    """LUY-026: «Սարի Թաղ» is a name; abbreviations count with their period, as in `street_key`."""
    assert type_word(word, strict=True) is street_type


@pytest.mark.timed
@pytest.mark.parametrize(
    "piece",
    [
        "5 շենքի ",
        "1,",
        "1-",
        "1 Ա",
        "/1",
        "բ ",
        "5 ",
        "2 նրբ. ",
        ", ",
        "кв 1",
        "1-ին",
        "ա/",
        "5 кв 1-1/",
        "кв",
        "\ufdfa",
        "«1» ",
        "1 к 2 ",
        "1 մուտք ",
        "20 տան 1, ",
        "1ից ",
        "«",
        "1 և ",
    ],
)
def test_hostile_text_is_read_fast(piece: str) -> None:
    text = (piece * LINE_LENGTH)[:LINE_LENGTH]
    started = perf_counter()
    parse_houses(text)
    parse_houses(text * 50)  # refused unread
    assert perf_counter() - started < 0.3  # ~5 ms measured


@pytest.mark.timed
def test_a_long_list_of_numbers_before_a_part_word_is_read_fast() -> None:
    """Security audit of LUY-026: the planned announcement hands over 2 000 characters, and
    an unbounded list of numbers before «մուտք» was tried at every word (94 ms each)."""
    text = " ".join(f"{i} և" for i in range(1, 400))[:LINE_LENGTH]

    def seconds() -> float:
        started = perf_counter()
        parse_houses(text)
        return perf_counter() - started

    # The best of 20, ~21 ms measured: their sum failed on a busy computer (LUY-136)
    assert min(seconds() for _ in range(20)) < 0.05


def test_no_number_disappears() -> None:
    """Whatever the mix, a number is in a range, the way or the unread text, or it was a flat's or a
    room's: a house lost without a trace is a missed outage."""
    pieces = ["5", "12", "7/1", "30Ա", "8-րդ", "21-23", ",", "և", " ", "-", ".", "շենք", "նրբ.",
              "փողոցներ", "հատված", "«Զովք 2»", "մուտք", "к.", "կրպակ", "ից", "հասցեի",
              "по"]  # fmt: skip
    chosen = random.Random(20)  # noqa: S311 - a fixed seed, no secret
    for _ in range(5_000):
        text = " ".join(chosen.choices(pieces, k=chosen.randint(1, 7)))
        houses = parse_houses(text)
        kept = " ".join([houses.way, *(r.house_text for r in houses.ranges), *houses.unread])
        assert set(re.findall(r"\d+", text)) <= set(re.findall(r"\d+", kept)), text
        for house_from, house_to, house_text in houses.ranges:
            assert 1 <= house_from <= house_to
            assert 0 < len(house_text) <= HOUSE_TEXT_LENGTH


def test_the_range_type_is_what_the_module_says() -> None:
    assert HouseRange(1, 3, "1-3").exact
    assert not HouseRange(1, 1, "1-3").exact
