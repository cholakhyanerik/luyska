"""The resolver (LUY-027): `luyska.addresses.resolve`, on the package's directory and a few
villages added by hand. Addresses are made up in ENA's forms."""

from time import perf_counter
from typing import Any

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy

from luyska.addresses import resolve
from luyska.addresses.houses import parse_houses
from luyska.addresses.resolve import (
    Address,
    Line,
    Resolved,
    Resolver,
    line_values,
    merge,
    target_values,
)
from luyska.addresses.seed import seed_addresses
from luyska.languages import Language
from luyska.models import (
    City,
    District,
    Marz,
    SettlementKind,
    Street,
    UnparsedLine,
    UnparsedReason,
)
from luyska.models.outage import LINE_LENGTH
from luyska.parsers.ena import page_url

URL = page_url(Language.HY)
CITY = SettlementKind.CITY
VILLAGE = SettlementKind.VILLAGE
AMBIGUOUS = UnparsedReason.AMBIGUOUS_STREET
UNKNOWN_STREET = UnparsedReason.UNKNOWN_STREET
UNKNOWN_SETTLEMENT = UnparsedReason.UNKNOWN_SETTLEMENT
UNREADABLE = UnparsedReason.UNREADABLE_HOUSES

type Target = tuple[str, str | None, str | None, str | None, bool]  # city, district, street …


@pytest.fixture
def directory(db: SQLAlchemy) -> SQLAlchemy:
    """The package's directory, and two villages of one name in two marzes."""
    seed_addresses(db.session)
    db.session.add_all(
        [
            City(slug="aghavnatun", name_hy="Աղավնատուն", kind=VILLAGE, marz=Marz.ARMAVIR),
            City(slug="arinj", name_hy="Առինջ", kind=VILLAGE, marz=Marz.KOTAYK),
            City(slug="norashen", name_hy="Նորաշեն", kind=VILLAGE, marz=Marz.ARARAT),
            City(
                slug="norashen-gegharkunik", name_hy="Նորաշեն", kind=VILLAGE, marz=Marz.GEGHARKUNIK
            ),
        ]
    )
    db.session.flush()
    return db


def described(db: SQLAlchemy, resolved: Resolved) -> list[Target]:
    """The targets by slugs: city, district, street, house text, partial."""
    cities = dict(db.session.execute(sa.select(City.id, City.slug)).all())
    districts = dict(db.session.execute(sa.select(District.id, District.slug)).all())
    streets = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())
    return [
        (
            cities[t["city_id"]],
            districts.get(t["district_id"]),
            streets.get(t["street_id"]),
            t["house_text"],
            t["partial"],
        )
        for t in resolved.targets
    ]


def reasons(resolved: Resolved) -> list[UnparsedReason]:
    return [line.reason for line in resolved.lines]


def yerevan(street: str = "", houses: str = "", **fields: Any) -> Address:
    """An address in Yerevan as the emergency log names it; its text says it all."""
    text = f"ք.ԵՐԵՎԱՆ, {', '.join((*fields.get('areas', ()), street))} {houses}".strip()
    return Address("ԵՐԵՎԱՆ", text, kind=CITY, street=street, houses=parse_houses(houses), **fields)


def found(db: SQLAlchemy, address: Address) -> tuple[list[Target], list[UnparsedReason]]:
    resolved = Resolver(db.session).resolve(address)
    return described(db, resolved), reasons(resolved)


# --- Streets ------------------------------------------------------------------------------------
def test_a_sure_street_gets_its_houses(directory: SQLAlchemy) -> None:
    assert found(directory, yerevan("ԿՈՐԻ փող.", "9, 12-14")) == (
        [
            ("yerevan", None, "kor-street", "9", False),
            ("yerevan", None, "kor-street", "12-14", False),
        ],
        [],
    )


def test_a_street_without_houses_is_hit_whole(directory: SQLAlchemy) -> None:
    assert found(directory, yerevan("ԿՈՐԻ փող.")) == (
        [("yerevan", None, "kor-street", None, False)],
        [],
    )


def test_several_matches_are_each_possibly_meant(directory: SQLAlchemy) -> None:
    """D-046: candidates are never chosen silently; a person reviews the line."""
    assert found(directory, yerevan("ԴԱՎԹԱՇԵՆ-4", "41")) == (
        [
            ("yerevan", None, "davtashen-4th-block", "41", True),
            ("yerevan", None, "davtashen-4th-street", "41", True),
        ],
        [AMBIGUOUS],
    )


def test_one_match_below_sure_is_possibly_meant(directory: SQLAlchemy) -> None:
    """One letter off (D-046): never sure. Made up: ENA's genitive «ԴԱՎԹԻ» is an alias now
    (LUY-123)."""
    targets, lines = found(directory, yerevan("ՍԱՍՈՒՆՑԻ ԴԱՎԻԴ փող.", "9"))
    assert (targets, lines) == (
        [("yerevan", None, "sasuntsi-davit-street", "9", True)],
        [AMBIGUOUS],
    )


def test_an_unknown_street_is_a_line_without_target(directory: SQLAlchemy) -> None:
    address = yerevan("ԱՆՀԱՅՏ փող.", "5, կրպակ")
    resolved = Resolver(directory.session).resolve(address)
    assert resolved == Resolved((), (Line(UNKNOWN_STREET, "ք.ԵՐԵՎԱՆ, ԱՆՀԱՅՏ փող. 5, կրպակ"),))


# --- Ways and houses (D-048) --------------------------------------------------------------------
def test_a_way_that_is_a_street_is_the_target_street(directory: SQLAlchemy) -> None:
    """House 6 of Աճառյան's 2nd dead end is not Աճառյան 6."""
    assert found(directory, yerevan("ԱՃԱՌՅԱՆ փող.", "2 փակ. 6")) == (
        [("yerevan", None, "hrachya-acharyan-street-2nd-dead-end", "6", False)],
        [],
    )


def test_a_way_of_another_street_is_only_possibly_meant(directory: SQLAlchemy) -> None:
    """LUY-027's review: "<street> <way>" alone loses the street's type and first names, and
    found the avenue's 2nd lane for Բաղրամյան փողոց, sure; that street's residents got nothing.
    (The street was Parakar's and left the directory, LUY-151: a made-up one stands in.)"""
    yerevan_id = directory.session.scalar(sa.select(City.id).where(City.slug == "yerevan"))
    street = Street(city_id=yerevan_id, slug="baghramyan-street", name_hy="Բաղրամյան փողոց")
    directory.session.add(street)
    directory.session.flush()
    assert found(directory, yerevan("ԲԱՂՐԱՄՅԱՆ փող.", "2 նրբ. 5")) == (
        [
            ("yerevan", None, "marshal-baghramyan-avenue-2nd-lane", "5", True),
            ("yerevan", None, "baghramyan-street", "2 նրբ. 5", True),
        ],
        [AMBIGUOUS],
    )


def test_a_renamed_way_is_found_by_its_old_name(directory: SQLAlchemy) -> None:
    """Ռաֆայել Լեմկինի փողոց was «Բաղրամյան 1-ին փակուղի», a dead end of the avenue."""
    assert found(directory, yerevan("Բաղրամյան պող.", "1-ին փակ. 3")) == (
        [("yerevan", None, "raphael-lemkin-street", "3", False)],
        [],
    )


def test_a_lane_of_another_surname_is_only_possibly_meant(directory: SQLAlchemy) -> None:
    """LUY-027's second review: Ռուբինյանց փողոց's lane is no way of Ուլնեցի Ռուբինյանց
    highway, which «ՌՈՒԲԻՆՅԱՆՑ խճ.» surely is."""
    targets, lines = found(directory, yerevan("ՌՈՒԲԻՆՅԱՆՑ խճ.", "նրբ. 5"))
    assert {partial for *_, partial in targets} == {True}
    assert lines == [AMBIGUOUS]


@pytest.mark.parametrize(
    ("street", "houses", "slug", "text"),
    [
        # The name alone finds nothing: a district's (in that district) or an unknown street's.
        ("ԴԱՎԹԱՇԵՆ թաղ.", "5 փող. 3", "davtashen-5th-street", "3"),
        ("ԴԱՎԹԱՇԵՆ թաղ.", "2 փող. 5", "paris-heruni-street", "5"),  # its old name
        ("ԿՈՐԵԱՑՈՒ փող.", "1 փակ. 5", "koreatsi-street-1st-dead-end", "5"),
        # The name alone is only another name of the block (review of LUY-132).
        ("ՀԱՂԹԱՆԱԿԻ փող.", "5 փող. 48", "haghtanak-5th-street", "48"),
        ("ՀԱՂԹԱՆԱԿԻ փող.", "1 փող. 1 նրբ. 5", "haghtanak-1st-street-1st-lane", "5"),
        # Its bare lanes are the 1st street's (LUY-150).
        ("ՀԱՂԹԱՆԱԿԻ 3 նրբ.", "7", "haghtanak-1st-street-3rd-lane", "7"),
        ("ՀԱՂԹԱՆԱԿԻ 1 փող.", "4 նրբ. 15", "haghtanak-1st-street-4th-lane", "15"),
        # The way is the street itself.
        ("ԿՈՐԻ փող.", "փող. 5", "kor-street", "5"),
    ],
)
def test_a_way_found_by_its_name_alone_is_sure(
    directory: SQLAlchemy, street: str, houses: str, slug: str, text: str
) -> None:
    """LUY-027's second review: these were sure once, then only possible."""
    assert found(directory, yerevan(street, houses)) == ([("yerevan", None, slug, text, False)], [])


def test_a_name_without_its_number_is_possibly_each_numbered_street(
    directory: SQLAlchemy,
) -> None:
    """LUY-140: these reached no one. The announced district narrows them, but even one left is
    no sure match: its number is missing."""
    first, third = "tigran-mets-avenue-1st-lane", "tigran-mets-avenue-3rd-lane"
    lane = yerevan("Տիգրան Մեծի նրբանցքի", "11")
    assert found(directory, lane) == (
        [("yerevan", None, first, "11", True), ("yerevan", None, third, "11", True)],
        [AMBIGUOUS],
    )
    assert found(directory, lane._replace(district="Էրեբունի")) == (
        [("yerevan", None, third, "11", True)],
        [AMBIGUOUS],
    )
    # An unnumbered way of a sure street: its numbered lanes, beside the street as before.
    assert found(directory, yerevan("Արտաշատի խճուղու", "նրբանցք 5")) == (
        [
            ("yerevan", None, "artashat-highway-1st-lane", "5", True),
            ("yerevan", None, "artashat-highway", "նրբանցք 5", True),
        ],
        [AMBIGUOUS],
    )
    targets, lines = found(directory, yerevan("Շիրակի փողոց", "նրբանցք 5"))
    assert len(targets) == 6  # five lanes and the street
    assert {partial for *_, partial in targets} == {True}
    assert lines == [AMBIGUOUS]


def test_numbered_streets_outside_the_district_are_not_meant(directory: SQLAlchemy) -> None:
    """Review of LUY-140: both streets lie in Shengavit. A real name elsewhere stays (D-046), a
    guess does not."""
    koghb = yerevan("ԿՈՂԲԻ փող.", "5")
    assert found(directory, koghb._replace(district="Նուբարաշեն")) == ([], [UNKNOWN_STREET])
    targets, _ = found(directory, koghb._replace(district="Շենգավիթ"))
    assert [street for _, _, street, _, _ in targets] == ["koghb-1st-street", "koghb-2nd-street"]


def test_an_area_without_its_number_chooses_no_district(directory: SQLAlchemy) -> None:
    """Review of LUY-140: «Արարատյան թաղամաս» may be its 1st or 2nd block, both in
    Malatia-Sebastia: that guess made Մանուկյան փողոց there sure, against the heading's Kentron."""
    address = yerevan("Ա. ՄԱՆՈՒԿՅԱՆ փող.", "5", areas=("Արարատյան թաղամաս",))
    assert found(directory, address._replace(district="Կենտրոն")) == (
        [("yerevan", None, "alek-manukyan-street", "5", False)],
        [],
    )
    targets, lines = found(directory, address)
    assert {(street, partial) for _, _, street, _, partial in targets} == {
        ("alek-manukyan-street", True),
        ("davtashen-5th-street", True),  # Աշոտ Մանուկյան since 2025 (LUY-144)
        ("manukyan-street", True),
    }
    assert lines == [AMBIGUOUS]


def test_a_series_or_a_district_comes_before_numbered_streets(directory: SQLAlchemy) -> None:
    """LUY-140: the numbered streets of a name are the last resort. The series listed after the
    street and a district of that name say more (a house in a whole district is a line, D-033)."""
    assert found(directory, yerevan("ԿՈՂԲԻ փող.", "5", series="Կողբ")) == (
        [("yerevan", None, "koghb-block", "5", False)],
        [],
    )
    assert found(directory, yerevan("ԴԱՎԹԱՇԵՆ թաղ.", "41")) == ([], [UNKNOWN_STREET])


def test_a_way_that_is_no_street_stays_in_the_house_text(directory: SQLAlchemy) -> None:
    """«2 հատված» names no street: the street alone, its houses only possibly."""
    assert found(directory, yerevan("ԿՈՐԻ փող.", "2 հատված 33")) == (
        [("yerevan", None, "kor-street", "2 հատված 33", True)],
        [],
    )


def test_unreadable_houses_are_a_line_and_only_they_make_no_target(directory: SQLAlchemy) -> None:
    assert found(directory, yerevan("ԿՈՐԻ փող.", "կրպակ")) == ([], [UNREADABLE])
    assert found(directory, yerevan("ԿՈՐԻ փող.", "5, կրպակ")) == (
        [("yerevan", None, "kor-street", "5", False)],
        [UNREADABLE],
    )


@pytest.mark.parametrize(
    "houses",
    [
        "12 Ա.Օրինակյանի",
        "12 «Ա. ՕՐԻՆԱԿՅԱՆ» ԱՁ",
        "12 Ա.ՕՐԻՆԱԿՅԱՆԻ ԸՆՏԱՆԻՔ",
        "12 շենք Ա.Օրինակյան",
        "12 «Յուքոմ»",
        # In small letters, apart or glued to the number (the security review of LUY-150).
        "12 օրինակյանի տուն",
        "12-օրինակյանի",
        "12/օրինակյան",
        "12օրինակյանի տուն",
    ],
)
def test_a_house_text_shown_to_everyone_never_holds_a_name(
    directory: SQLAlchemy, houses: str
) -> None:
    """LUY-027's second security review: D-048 keeps what follows a number in the house text,
    and a person's name went to a sure target. The house stays, possibly, with a line."""
    assert found(directory, yerevan("ԿՈՐԻ փող.", houses)) == (
        [("yerevan", None, "kor-street", "12", True)],
        [UNREADABLE],
    )


def test_house_forms_are_shown_as_written(directory: SQLAlchemy) -> None:
    for houses in ("30Ա", "13Գ-45Գ", "1/2", "2-րդ մուտք", "16 корп. 2", "9 բ", "21 տնակ"):
        targets, lines = found(directory, yerevan("ԿՈՐԻ փող.", houses))
        assert lines == [], houses
        assert {partial for *_, partial in targets} == {False}, houses


def test_a_sources_review_text_is_a_line_beside_the_targets(directory: SQLAlchemy) -> None:
    """The planned announcement: the street partially, the text for review (D-054)."""
    address = yerevan("ԿՈՐԻ փող.", partial=True, review=("53 շենքի 2-րդ փակ. 6-8",))
    assert found(directory, address) == (
        [("yerevan", None, "kor-street", None, True)],
        [UNREADABLE],
    )


def test_partial_carries_over_to_every_target(directory: SQLAlchemy) -> None:
    assert found(directory, yerevan("ԿՈՐԻ փող.", "9", partial=True)) == (
        [("yerevan", None, "kor-street", "9", True)],
        [],
    )


# --- Districts ----------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("street", "district"),
    [
        ("ԴԱՎԹԱՇԵՆ թաղ.", "davtashen"),
        ("ԴԱՎԹԱՇԵՆ", "davtashen"),
        ("Դավթաշեն գյուղ", "davtashen"),  # the village it was, now the district
        ("ՆՈՐՔ-ՄԱՐԱՇ", "nork-marash"),
        ("ՆՈՐՔ ՄԱՐԱՇ թաղ.", "nork-marash"),  # D-043: compared by `street_key()`
        ("ՇԵՆԳԱՎԻԹ", "shengavit"),  # though Շենգավիթ փողոց exists
    ],
)
def test_a_district_without_houses_is_a_district_target(
    directory: SQLAlchemy, street: str, district: str
) -> None:
    assert found(directory, yerevan(street)) == ([("yerevan", district, None, None, False)], [])


@pytest.mark.parametrize(
    ("street", "slug"),
    [
        ("ՇԵՆԳԱՎԻԹ մ/կայ.", "shengavit-metro-station"),
        ("ՆՈՒԲԱՐԱՇԵՆԻ խճ.", "nubarashen-highway"),
        ("ՇԵՆԳԱՎԻԹ փող.", "shengavit-street"),
    ],
)
def test_a_station_or_road_of_a_districts_name_is_no_district(
    directory: SQLAlchemy, street: str, slug: str
) -> None:
    assert found(directory, yerevan(street)) == ([("yerevan", None, slug, None, False)], [])


def test_a_districts_name_with_a_house_is_what_bears_that_name(directory: SQLAlchemy) -> None:
    """The emergency log's «ՇԵՆԳԱՎԻԹ 5»: a district has no house 5; without a type word every
    type of that name is possibly meant, stations first (D-046)."""
    assert found(directory, yerevan("ՇԵՆԳԱՎԻԹ", "5")) == (
        [
            ("yerevan", None, "shengavit-metro-station", "5", True),
            ("yerevan", None, "shengavit-street", "5", True),
        ],
        [AMBIGUOUS],
    )
    assert found(directory, yerevan("ՇԵՆԳԱՎԻԹ փող.", "5")) == (
        [("yerevan", None, "shengavit-street", "5", False)],
        [],
    )


@pytest.mark.parametrize("district", ["", "Ավան"])
def test_a_districts_name_with_a_house_is_no_longer_name_elsewhere(
    directory: SQLAlchemy, district: str
) -> None:
    """Review of LUY-138: «ԱՎԱՆ թաղ. 12» was Հույսի Ավան, a block of Davtashen, for sure, and
    kept Avan's own 4th street from being sure. A longer name in the district still counts."""
    for name in ("ԱՎԱՆ", "ԱՎԱՆ թաղ."):
        assert found(directory, yerevan(name, "12", district=district)) == ([], [UNKNOWN_STREET])
        assert found(directory, yerevan(name, "4 փող. 12", district=district)) == (
            [("yerevan", None, "avan-4th-street", "12", False)],
            [],
        )
    targets, _ = found(directory, yerevan("ՇԵՆԳԱՎԻԹ թաղ.", "12"))
    assert {t[2] for t in targets} == {"nerkin-shengavit-block", "verin-shengavit-block"}
    assert all(t[4] for t in targets)


def test_a_house_in_a_district_without_a_street_is_a_line(directory: SQLAlchemy) -> None:
    """A house needs a street (D-033): thousands of homes for one house would be a false alarm."""
    assert found(directory, yerevan("ԴԱՎԹԱՇԵՆ թաղ.", "41")) == ([], [UNKNOWN_STREET])


# --- The district chooses (D-046) ---------------------------------------------------------------
def avetisyan(**fields: Any) -> Address:
    return Address("Երևան", "Ավետիսյան փ. 5", kind=CITY, street="Ավետիսյան փ.", **fields)


def test_without_a_district_every_shortened_name_is_possibly_meant(directory: SQLAlchemy) -> None:
    targets, lines = found(directory, avetisyan())
    assert [street for _, _, street, _, _ in targets] == [
        "avet-avetisyan-street",
        "hunan-avetisyan-street",
        "minas-avetisyan-street",
        "silikyan-block-8th-street",  # Խաչատուր Ավետիսյան since 2026 (LUY-144)
    ]
    assert {partial for *_, partial in targets} == {True}
    assert lines == [AMBIGUOUS]


def test_the_district_chooses_between_several_matches(directory: SQLAlchemy) -> None:
    for district in ("Նոր Նորք", "Նոր-Նորք"):
        assert found(directory, avetisyan(district=district)) == (
            [("yerevan", None, "hunan-avetisyan-street", None, False)],
            [],
        )


@pytest.mark.parametrize(
    ("district", "street", "reached"),
    [
        # Նաիրի Զարյան in Arabkir, Կոստան since 2026 in Ajapnyak (LUY-144).
        ("Արաբկիր", "Զարյան փ.", [("nairi-zaryan-street", False)]),
        ("Աջափնյակ", "Զարյան փ.", [("silikyan-block-1st-street", False)]),
        ("Աջափնյակ", "Բաղդասարյան փ.", [("silikyan-block-13th-street", False)]),
        # A street of the bare name elsewhere stays beside the renamed one of the district.
        (
            "Դավթաշեն",
            "Խանջյան փ.",
            [("davtashen-9th-street", True), ("khanjyan-street", True)],
        ),
        ("Կենտրոն", "Խանջյան փ.", [("khanjyan-street", False)]),
        # Kentron's Saralanj is the highway; since 2026 all of the New Highway, which crosses
        # Kentron too, is Nork-Marash's Saralanj Street (LUY-145).
        ("Կենտրոն", "Սարալանջի փողոց", [("new-highway", True), ("saralanj-highway", True)]),
        ("Նորք-Մարաշ", "Սարալանջի փողոց", [("new-highway", False)]),
        ("Էրեբունի", "Սարալանջի փողոց", [("new-highway", False)]),
        ("Արաբկիր", "Սարալանջի փողոց", [("saralanj-highway", False)]),
        ("Նորք-Մարաշ", "Սարալանջի", [("new-highway", True), ("saralanj-highway", True)]),
        # Two blocks of a gorge: Kharberd's, and Կորեայի ձոր (LUY-145).
        ("Շենգավիթ", "Ձորի թաղամաս", [("kharberd-dzor-block", False)]),
        ("Արաբկիր", "Ձորի թաղամաս", [("korean-gorge-block", False)]),
        # Four Hambardzumyans since 2026, one or two in a district (LUY-145).
        ("Դավթաշեն", "Համբարձումյան փ.", [("ofelya-hambardzumyan-street", False)]),
        ("Քանաքեռ-Զեյթուն", "Համբարձումյան փ.", [("ulnetsi-rubinyants-highway", False)]),
        (
            "Արաբկիր",
            "Համբարձումյան փ.",
            [("sergey-hambardzumyan-street", True), ("victor-hambardzumyan-street", True)],
        ),
        ("Կենտրոն", "Մ. Գրիգորյան փ.", [("mark-grigoryan-street", False)]),
        ("Նորք-Մարաշ", "Մ. Գրիգորյան փ.", [("markos-grigoryan-street", False)]),
        # The Vahagni block's is Kasakh Street, possibly: a present name elsewhere stays (LUY-149).
        ("Աջափնյակ", "Հրազդան փողոց", [("hrazdan-street", True), ("kasakh-street", True)]),
        ("Աջափնյակ", "Քասախի փողոց", [("kasakh-street", False)]),
        ("Շենգավիթ", "Հրազդան փողոց", [("hrazdan-street", False)]),
        # Arabkir's 41st until 2026, Nerkin Shengavit's 14th since (LUY-146).
        ("Արաբկիր", "Արմենուհի Տիգրանյան փողոց", [("n-musheghyan-street", False)]),
        ("Շենգավիթ", "Արմենուհի Տիգրանյան փողոց", [("nerkin-shengavit-14th-street", False)]),
        # A lane the directory lacks is its street, possibly (D-067).
        ("Արաբկիր", "Կամո Ուդումյան փողոց 5-րդ նրբանցք", [("kamo-udumyan-street", True)]),
        ("Շենգավիթ", "Նորագավիթի 15-րդ փողոց 2-րդ նրբանցք", [("noragavit-15th-street", True)]),
        # Kharberd's blocks of Dzor and Ajapnyak, in Shengavit (LUY-152). Outside it a numbered
        # street without the area's name is only possibly theirs: Davtashen has blocks Ձոր 1 and
        # 2, Ajapnyak had numbered streets of its own name until 1966.
        ("Շենգավիթ", "Ձորի թաղամասի 4-րդ փողոց", [("kharberd-dzor-block-4th-street", False)]),
        ("Դավթաշեն", "Ձոր 1 փողոց", [("kharberd-dzor-block-1st-street", True)]),
        ("", "ՁՈՐԻ 4 փող.", [("kharberd-dzor-block-4th-street", False)]),
        (
            "Շենգավիթ",
            "Աջափնյակ թաղամասի 2-րդ փողոց",
            [("kharberd-ajapnyak-block-2nd-street", False)],
        ),
        ("Աջափնյակ", "Աջափնյակի 2-րդ փողոց", [("kharberd-ajapnyak-block-2nd-street", True)]),
        ("", "ԱՋԱՓՆՅԱԿԻ 2 փող.", [("kharberd-ajapnyak-block-2nd-street", True)]),
        ("", "ԱՋԱՓՆՅԱԿ փող.", [("ajapnyak-street-kharberd", True)]),
        # The short name of the block's 1st street is the district's old 1st too.
        ("Աջափնյակ", "Աջափնյակի 1-ին փողոց", [("arzumanyan-street", False)]),
        ("Շենգավիթ", "Աջափնյակ թաղամասի 1-ին փողոց", [("ajapnyak-street-kharberd", False)]),
        ("", "ԱՋԱՓՆՅԱԿԻ 1 փող.", [("ajapnyak-street-kharberd", True), ("arzumanyan-street", True)]),
        # So too without a type word, as ENA writes blocks (review).
        ("Աջափնյակ", "Աջափնյակ-2", [("kharberd-ajapnyak-block-2nd-street", True)]),
        ("", "ԱՋԱՓՆՅԱԿ-2", [("kharberd-ajapnyak-block-2nd-street", True)]),
        ("Դավթաշեն", "Ձոր-3", [("kharberd-dzor-block-3rd-street", True)]),
        ("Դավթաշեն", "Ձոր-1", [("dzor-1-block", False)]),
        # A surname with a number is no area's name (ENA files the Avetisyans under Nor Nork).
        ("Նոր Նորք", "Ավետիսյան 2 փողոց", [("minas-avetisyan-2nd-street", False)]),
        ("Աջափնյակ", "Նոր Խարբերդ Կենտրոնական փողոց", [("kentronakan-street-kharberd", False)]),
        # A block is one place wherever ENA files it (2024-02-24).
        ("Դավթաշեն", "Գ-3 թաղ.", [("nazarbekyan-block", False)]),
    ],
)
def test_the_district_and_the_renamed_streets(
    directory: SQLAlchemy, district: str, street: str, reached: list[tuple[str, bool]]
) -> None:
    address = Address("Երևան", street, kind=CITY, street=street, district=district)
    targets, _ = found(directory, address)
    assert sorted((slug, partial) for _, _, slug, _, partial in targets) == reached


def test_kharberds_ajapnyak_block_is_not_the_district(directory: SQLAlchemy) -> None:
    """LUY-152: the block's short name is the district's, which the district keeps."""
    whole = ([("yerevan", "ajapnyak", None, None, False)], [])
    for street in ("ԱՋԱՓՆՅԱԿ", "ԱՋԱՓՆՅԱԿ թաղ."):
        assert found(directory, yerevan(street)) == whole
        assert found(directory, yerevan(street, "12")) == ([], [UNKNOWN_STREET])
    assert found(directory, yerevan("Նոր Խարբերդ Աջափնյակ թաղ.", "12")) == (
        [("yerevan", None, "kharberd-ajapnyak-block", "12", False)],
        [],
    )


@pytest.mark.parametrize(
    ("area", "street", "houses", "slug"),
    [
        ("Նոր Խարբերդ", "Նալբանդյան փողոց", "5", "mikayel-nalbandyan-street-kharberd"),
        ("ՆՈՐ ԽԱՐԲԵՐԴ", "ԿԵՆՏՐՈՆԱԿԱՆ փող.", "3", "kentronakan-street-kharberd"),
        ("Նոր Խարբերդ", "Աջափնյակ թաղամաս", "", "kharberd-ajapnyak-block"),
        ("Նոր Խարբերդ", "Աջափնյակ թաղամասի 1-ին փողոց", "5", "ajapnyak-street-kharberd"),
        ("ՆՈՐ ԽԱՐԲԵՐԴ", "ԱՋԱՓՆՅԱԿ թաղ.", "1 փող. 5", "ajapnyak-street-kharberd"),
        ("ՆՈՐ ԽԱՐԲԵՐԴ", "ՁՈՐԻ թաղ.", "2 փող. 5", "kharberd-dzor-block-2nd-street"),
        # The area adds nothing to a name that is not its own.
        ("Նոր Նորք", "Գալշոյան փ.", "18", "mushegh-galshoyan-street"),
    ],
)
def test_an_area_and_its_street_are_one_name_first(
    directory: SQLAlchemy, area: str, street: str, houses: str, slug: str
) -> None:
    """LUY-152: apart, «Նոր Խարբերդ» and «Նալբանդյան փողոց» were Kentron's street for sure, and
    «Նոր Խարբերդ» and «Աջափնյակ թաղամաս» the whole district of Ajapnyak."""
    house = houses.split()[-1] if houses else None
    expected = ([("yerevan", None, slug, house, False)], [])
    assert found(directory, yerevan(street, houses, areas=(area,))) == expected


def test_an_area_no_name_holds_is_not_joined_to_its_streets(directory: SQLAlchemy) -> None:
    """LUY-152's security audit: the joined texts were kept for the run, 2 000 characters each."""
    resolver = Resolver(directory.session)
    for house in range(3):
        resolver.resolve(yerevan(f"ԿՈՐԻ {house} փող.", "1", areas=("ա" * 1_900,)))
    assert max(len(text) for _, text in resolver._matches) < 1_950
    assert sum(len(text) > 1_000 for _, text in resolver._matches) == 1  # the area alone


def test_an_area_chooses_as_a_district_does(directory: SQLAlchemy) -> None:
    """2020: «Ավետիսյան փ.» under the area «Նոր Նորքի 7-րդ զանգ.»: the block lies in Nor Nork; an
    area's district wins over the heading's."""
    for areas in (("Նոր Նորք 7-րդ զանգ.",), ("Նոր Նորք",), ("Նոր Նորք", "7-րդ զանգ.")):
        assert found(directory, avetisyan(areas=areas, district="Կենտրոն")) == (
            [("yerevan", None, "hunan-avetisyan-street", None, False)],
            [],
        )


def test_matches_outside_the_district_all_stay(directory: SQLAlchemy) -> None:
    targets, lines = found(directory, avetisyan(district="Կենտրոն"))
    assert (len(targets), lines) == (4, [AMBIGUOUS])


def test_the_only_match_is_never_dropped(directory: SQLAlchemy) -> None:
    """ENA files Մինաս Ավետիսյան under Nor Nork, OSM has it in Kanaker-Zeytun."""
    address = Address("Երևան", "Մ.Ավետիսյան փ.", kind=CITY, street="Մ.Ավետիսյան փ.")
    assert found(directory, address._replace(district="Նոր Նորք")) == (
        [("yerevan", None, "minas-avetisyan-street", None, False)],
        [],
    )


def vardanyan(**fields: Any) -> Address:
    return Address("Երևան", "Վարդանյան փ.", kind=CITY, street="ՎԱՐԴԱՆՅԱՆ փող.", **fields)


def test_a_bare_surname_is_sure_on_the_street_of_that_name(directory: SQLAlchemy) -> None:
    """Գևորգ, Հրանտ and Երեմ Վարդանյան have streets too; ENA writes the first name for them."""
    sure = ([("yerevan", None, "vardanyan-street", None, False)], [])
    assert found(directory, vardanyan()) == sure
    assert found(directory, vardanyan(district="Մալաթիա Սեբաստիա")) == sure
    assert found(directory, vardanyan(district="Կենտրոն")) == sure  # no fuller name there


def test_a_fuller_name_in_the_district_makes_a_sure_one_possible(directory: SQLAlchemy) -> None:
    assert found(directory, vardanyan(district="Արաբկիր")) == (
        [
            ("yerevan", None, "vardanyan-street", None, True),
            ("yerevan", None, "gevorg-vardanyan-street", None, True),
        ],
        [AMBIGUOUS],
    )


def test_a_surer_match_outside_the_district_stays(directory: SQLAlchemy) -> None:
    """LUY-027's review: without a type word the exact name came with the fuller ones, and the
    district dropped it, making Գևորգ Վարդանյան sure; it reads as the typed name does now."""
    typeless = vardanyan(district="Արաբկիր")._replace(street="ՎԱՐԴԱՆՅԱՆ")
    assert found(directory, typeless) == found(directory, vardanyan(district="Արաբկիր"))


def test_an_unknown_district_chooses_nothing(directory: SQLAlchemy) -> None:
    targets, lines = found(directory, avetisyan(district="Անհայտ"))
    assert (len(targets), lines) == (4, [AMBIGUOUS])


# --- Settlements --------------------------------------------------------------------------------
def test_a_settlement_outside_the_directory_is_a_line(directory: SQLAlchemy) -> None:
    address = Address(
        "ՋԱՆՖԻԴԱ", "գ.ՋԱՆՖԻԴԱ, ԿԵՆՏՐՈՆԱԿԱՆ փող. 5", kind=VILLAGE, street="ԿԵՆՏՐՈՆԱԿԱՆ փող."
    )
    assert found(directory, address) == ([], [UNKNOWN_SETTLEMENT])


def test_the_settlements_kind_must_agree(directory: SQLAlchemy) -> None:
    address = Address("ԵՐԵՎԱՆ", "գ.ԵՐԵՎԱՆ, ԿՈՐԻ փող.", kind=VILLAGE, street="ԿՈՐԻ փող.")
    assert found(directory, address) == ([], [UNKNOWN_SETTLEMENT])


def test_a_settlement_of_two_or_one_named_with_a_region_is_unknown(directory: SQLAlchemy) -> None:
    """ENA writes the old district beside villages that share a name; the directory cannot tell
    them apart until «Regions»."""
    twice = Address("ՆՈՐԱՇԵՆ", "գ.ՆՈՐԱՇԵՆ", kind=VILLAGE)
    assert found(directory, twice) == ([], [UNKNOWN_SETTLEMENT])
    region = Address(
        "ԱՂԱՎՆԱՏՈՒՆ", "գ.ԱՂԱՎՆԱՏՈՒՆ (ԷՋՄԻԱԾՆԻ շրջ.)", kind=VILLAGE, region="ԷՋՄԻԱԾՆԻ շրջ."
    )
    assert found(directory, region) == ([], [UNKNOWN_SETTLEMENT])


def test_a_settlement_named_alone_is_hit_whole(directory: SQLAlchemy) -> None:
    village = Address("ԱՂԱՎՆԱՏՈՒՆ", "գ.ԱՂԱՎՆԱՏՈՒՆ", kind=VILLAGE)
    assert found(directory, village) == ([("aghavnatun", None, None, None, False)], [])


def test_a_city_named_alone_is_never_hit_whole(directory: SQLAlchemy) -> None:
    """D-033: a resolver that lost the street must not alert the whole city (the city alone in
    the log, «Երևան քաղաքի սեփական տներ» in a plan)."""
    assert found(directory, Address("ԵՐԵՎԱՆ", "ք.ԵՐԵՎԱՆ", kind=CITY)) == ([], [UNKNOWN_STREET])
    assert found(directory, yerevan(partial=True)) == ([], [UNKNOWN_STREET])


def test_houses_without_a_street_hit_a_village_possibly_and_a_city_not(
    directory: SQLAlchemy,
) -> None:
    village = Address("ԱՂԱՎՆԱՏՈՒՆ", "գ.ԱՂԱՎՆԱՏՈՒՆ, 7", kind=VILLAGE, houses=parse_houses("7"))
    assert found(directory, village) == ([("aghavnatun", None, None, None, True)], [])
    city = Address("ԵՐԵՎԱՆ", "ք.ԵՐԵՎԱՆ, 7", kind=CITY, houses=parse_houses("7"))
    assert found(directory, city) == ([], [UNKNOWN_STREET])


def test_an_area_may_be_another_settlement(directory: SQLAlchemy) -> None:
    """A planned announcement's place without a street is its area; a street of a village the
    directory holds without streets is unknown there, never a Yerevan street."""
    arinj = yerevan(areas=("Առինջ գյուղ",), partial=True)
    assert found(directory, arinj) == ([("arinj", None, None, None, True)], [])
    street = yerevan("ԿՈՐԻ փող.", areas=("Առինջ գյուղ",))
    assert found(directory, street) == ([], [UNKNOWN_STREET])


def test_an_area_naming_a_settlement_the_directory_lacks_is_a_line(directory: SQLAlchemy) -> None:
    assert found(directory, yerevan("ԿՈՐԻ փող.", areas=("Նոր Խարբերդ գյուղ",))) == (
        [],
        [UNKNOWN_SETTLEMENT],
    )
    assert found(directory, yerevan(areas=("Նոր Խարբերդ գյուղ",))) == ([], [UNKNOWN_SETTLEMENT])


def test_an_area_naming_the_settlement_itself_changes_nothing(directory: SQLAlchemy) -> None:
    address = avetisyan(areas=("Երևան քաղաք",), district="Նոր Նորք")
    assert found(directory, address) == (
        [("yerevan", None, "hunan-avetisyan-street", None, False)],
        [],
    )


def test_an_area_that_is_nothing_known_is_ignored(directory: SQLAlchemy) -> None:
    """The emergency log's «ՋՐՎԵԺ, …» and «ՀԱԹ, …»."""
    for area in ("ՋՐՎԵԺ", "ՀԱԹ"):
        assert found(directory, yerevan("ԿՈՐԻ փող.", "9", areas=(area,))) == (
            [("yerevan", None, "kor-street", "9", False)],
            [],
        )


def test_a_place_without_a_street_is_its_innermost_area(directory: SQLAlchemy) -> None:
    """«Նոր Նորք 7-րդ զանգված» alone: the block, partially (the parser says so)."""
    assert found(directory, yerevan(areas=("Նոր Նորք", "7-րդ զանգված"), partial=True)) == (
        [("yerevan", None, "nor-nork-7th-block", None, True)],
        [],
    )
    assert found(directory, yerevan(areas=("Ավան",), partial=True)) == (
        [("yerevan", "avan", None, None, True)],
        [],
    )


# --- One run ------------------------------------------------------------------------------------
def test_each_settlement_is_read_once_per_run(
    directory: SQLAlchemy, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    load = resolve.load_matcher
    monkeypatch.setattr(resolve, "load_matcher", lambda s, i: calls.append(i) or load(s, i))
    resolver = Resolver(directory.session)
    for street in ("ԿՈՐԻ փող.", "ԱՃԱՌՅԱՆ փող.", "ԴԱՎԹԱՇԵՆ-4"):
        resolver.resolve(yerevan(street))
    resolver.resolve(Address("ԱՂԱՎՆԱՏՈՒՆ", "գ.ԱՂԱՎՆԱՏՈՒՆ", kind=VILLAGE))
    assert len(calls) == len(set(calls)) == 2


@pytest.mark.timed
def test_a_hostile_name_is_not_normalised(directory: SQLAlchemy) -> None:
    """NFKC is quadratic on long runs of U+FDFA (D-040): names longer than any are not read."""
    hostile = "\ufdfa" * 50_000
    resolver = Resolver(directory.session)
    started = perf_counter()
    for address in (
        yerevan(hostile),
        yerevan("ԿՈՐԻ փող.", areas=(hostile,)),
        yerevan("ԿՈՐԻ փող.", district=hostile),
        Address(hostile, "x", kind=CITY),
    ):
        resolver.resolve(address)
    assert perf_counter() - started < 0.5


@pytest.mark.timed
def test_names_no_directory_holds_are_never_normalised(directory: SQLAlchemy) -> None:
    """LUY-027's security review: 4 areas of 195 U+FDFA before each of 1 000 places took 51 s;
    an area recurs for every item of a list, and its characters are in no name."""
    resolver = Resolver(directory.session)
    areas = tuple("\ufdfa" * 195 + str(i) for i in range(4))
    started = perf_counter()
    for house in range(1_000):
        resolver.resolve(yerevan("ԿՈՐԻ փող.", str(house + 1), areas=areas))
        resolver.resolve(yerevan("\ufdfa" * 190 + f" {house} փող.", "1", areas=(f"\ufdfa{house}",)))
    assert perf_counter() - started < 2.0  # about 0.1 s measured


# --- Rows to store ------------------------------------------------------------------------------
def test_merge_keeps_each_target_and_line_once() -> None:
    target = {
        "city_id": 1, "district_id": None, "street_id": 2, "house_from": 5, "house_to": 5,
        "house_text": "5", "partial": False,
    }  # fmt: skip
    one = Resolved((target,), (Line(AMBIGUOUS, "a"),))
    other = Resolved(({**target, "partial": True}, dict(target)), (Line(AMBIGUOUS, "a"),))
    assert merge(one, other) == Resolved((target, {**target, "partial": True}), one.lines)


def test_target_values_name_the_outage() -> None:
    resolved = Resolved(({"city_id": 1},))
    assert target_values(7, resolved) == [{"outage_id": 7, "city_id": 1}]


def test_line_values_are_found_again_by_their_hash() -> None:
    lines = [
        Line(AMBIGUOUS, "a"),
        Line(AMBIGUOUS, "a"),
        Line(UNREADABLE, "a"),
        Line(AMBIGUOUS, "b"),
    ]
    values = line_values(lines, source_url=URL, language=Language.HY, outage_id=3, outage_hash="h")
    assert [(v["reason"], v["raw_text"], v["outage_id"]) for v in values] == [
        (AMBIGUOUS, "a", 3),
        (UNREADABLE, "a", 3),
        (AMBIGUOUS, "b", 3),
    ]
    again = line_values(lines, source_url=URL, language=Language.HY, outage_hash="h")
    assert [v["content_hash"] for v in again] == [v["content_hash"] for v in values]
    other = line_values(lines, source_url=URL, language=Language.HY, outage_hash="g")
    assert {v["content_hash"] for v in other}.isdisjoint(v["content_hash"] for v in values)
    page = line_values(lines, source_url=URL, language=Language.HY)
    assert {v["content_hash"] for v in page}.isdisjoint(v["content_hash"] for v in values)


def test_a_line_of_an_outage_needs_its_hash() -> None:
    """Scoped to the page, one text of two outages would be one line, gone with the first."""
    with pytest.raises(ValueError, match="hash"):
        line_values([Line(AMBIGUOUS, "a")], source_url=URL, language=Language.HY, outage_id=3)


def test_line_values_are_storable(directory: SQLAlchemy) -> None:
    """No NUL (PostgreSQL refuses it, and the batch with it), at most `LINE_LENGTH`."""
    lines = [
        Line(UNKNOWN_STREET, "a\x00b"),
        Line(UNKNOWN_STREET, "x" * (LINE_LENGTH + 5)),
        Line(UNKNOWN_STREET, "\x00 \x00"),
    ]
    values = line_values(lines, source_url=URL, language=Language.HY)
    assert [len(v["raw_text"]) for v in values] == [2, LINE_LENGTH, 1]
    directory.session.execute(sa.insert(UnparsedLine), values)
    stored = directory.session.scalars(sa.select(UnparsedLine.raw_text).order_by(UnparsedLine.id))
    assert [text[:2] for text in stored] == ["ab", "xx", "?"]


def test_a_blank_text_becomes_the_address_parts(directory: SQLAlchemy) -> None:
    resolved = Resolver(directory.session).resolve(
        Address("ՋԱՆՖԻԴԱ", " ", street="ԿԵՆՏՐՈՆԱԿԱՆ փող.")
    )
    assert resolved.lines == (Line(UNKNOWN_SETTLEMENT, "ՋԱՆՖԻԴԱ ԿԵՆՏՐՈՆԱԿԱՆ փող."),)
