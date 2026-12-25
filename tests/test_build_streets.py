"""Street directory build (LUY-124, D-037, D-042): each rule on small snapshots, the overrides
file, slugs, the command, and the committed directory itself."""

import dataclasses
import importlib.util
import json
import random
import re
import sys
import time
from collections import defaultdict
from importlib.resources import files
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import pytest

from luyska.addresses.normalize import StreetType, normalize_name, street_key
from luyska.models import name_columns
from luyska.models.address import SLUG, SLUG_LENGTH

ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str) -> ModuleType:
    """A script as a module; the scripts import each other as siblings."""
    if (module := sys.modules.get(name)) is not None:
        return module
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fetch_streets = load_script("fetch_streets")
osm = load_script("osm_snapshot")
wording = load_script("street_wording")
streets = load_script("build_streets")

IDS = sorted(fetch_streets.DISTRICTS)
AVAN, EREBUNI, KENTRON = "avan", "erebuni", "kentron"  # the slugs of the next three
NEXT_DOOR, FAR, HOME = (streets.DISTRICT_OF[slug] for slug in (AVAN, EREBUNI, KENTRON))
STAMP = "2026-12-16T15:48:08Z"
DISTRICT_TAGS = {
    HOME: {"name": "Կենտրոն", "name:ru": "Кентрон", "name:en": "Kentron"},
    NEXT_DOOR: {"name": "Ավան", "name:ru": "Аван", "name:en": "Avan"},
    FAR: {"name": "Էրեբունի", "name:ru": "Эребуни", "name:en": "Erebuni"},
}


def element(
    ident: int, kind: str = "way", *, at: tuple[float, float] = (40.18, 44.51), **tags: str
) -> Any:
    """Tag names are given with `_hy` / `_ru` / `_en` for `:hy` / `:ru` / `:en`."""
    renamed = {}
    for key, value in tags.items():
        base, _, language = key.rpartition("_")
        renamed[f"{base}:{language}" if language in ("hy", "ru", "en") else key] = value
    return osm.Element(kind, ident, *at, renamed)


def way(ident: int, name: str, highway: str = "residential", **tags: Any) -> Any:
    return element(ident, name=name, highway=highway, **tags)


def block(ident: int, name: str, **tags: str) -> Any:
    return element(ident, name=name, place="neighbourhood", **tags)


def station(ident: int, name: str, **tags: str) -> Any:
    return element(ident, "node", name=name, railway="station", station="subway", **tags)


def street_address(name: str, count: int) -> Any:
    return osm.AddressName("addr:street", name, count)


def place_address(name: str, count: int) -> Any:
    return osm.AddressName("addr:place", name, count)


def snapshot(*items: Any, **others: list[Any]) -> Any:
    """`items` (elements and address values) in district HOME; `next_door` and `far` hold the
    other two districts'."""
    per_district = {HOME: items, NEXT_DOOR: others.get("next_door", ()), FAR: others.get("far", ())}
    districts = tuple(
        osm.District(
            relation,
            STAMP,
            DISTRICT_TAGS[relation],
            tuple(i for i in found if isinstance(i, osm.Element)),
            tuple(i for i in found if isinstance(i, osm.AddressName)),
        )
        for relation, found in per_district.items()
    )
    return osm.Snapshot(STAMP, {"name": "Երևան"}, districts, ())


def override(name: str, **fields: Any) -> Any:
    return streets._override(name, {"why": "a test", **fields})


def build(*items: Any, overrides: Any = (), kept: Any = None, **others: list[Any]) -> Any:
    return streets.build(snapshot(*items, **others), overrides, kept)


def names(built: Any) -> list[str]:
    return sorted(entry["name_hy"] for entry in built.streets.values())


def entry(built: Any, name_hy: str) -> dict[str, Any]:
    (found,) = [e for e in built.streets.values() if e["name_hy"] == name_hy]
    return found


def reviewed(built: Any, reason: str) -> list[tuple[str, str | None]]:
    return [(item.ref, item.text) for item in built.review if item.reason == reason]


# --- Which elements count ------------------------------------------------------------------------
@pytest.mark.parametrize(
    "highway",
    [
        "motorway", "trunk", "primary", "secondary", "tertiary", "trunk_link", "primary_link",
        "tertiary_link", "unclassified", "residential", "living_street", "service", "pedestrian",
    ],
)  # fmt: skip
def test_a_road_class_makes_a_street(highway: str) -> None:
    built = build(way(1, "Արամի փողոց", highway))
    assert names(built) == ["Արամի փողոց"]
    assert built.review == ()


@pytest.mark.parametrize(
    "highway",
    [
        "footway", "steps", "path", "track", "corridor", "cycleway", "construction", "proposed",
        "bus_stop", "platform",
    ],
)  # fmt: skip
def test_another_way_makes_no_street_and_is_listed(highway: str) -> None:
    built = build(way(1, "Արամի փողոց", highway))
    assert built.streets == {}
    assert reviewed(built, streets.OFF_ROAD) == [("way 1", "Արամի փողոց")]


def test_a_footway_of_a_mapped_street_is_neither_listed_nor_gives_it_a_district() -> None:
    built = build(
        way(1, "Արամի փողոց"),
        next_door=[way(2, "Արամի փողոց", "footway", name_en="Wrong street")],
    )
    assert entry(built, "Արամի փողոց")["districts"] == [KENTRON]
    assert entry(built, "Արամի փողոց")["name_en"] is None
    assert built.review == ()


# --- Names ---------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"name_hy": "Արամի փողոց", "name": "Aram street"}, "Արամի փողոց"),
        ({"name_hy": "Արամի փողոց", "name": "Աբովյան փողոց"}, "Արամի փողոց"),
        ({"name": "Արամի փողոց"}, "Արամի փողոց"),
        ({"name_hy": "Aram street", "name": "Արամի փողոց"}, "Արամի փողոց"),
        ({"name": "Վազգեն I փողոց"}, "Վազգեն I փողոց"),  # mostly Armenian letters
    ],
)
def test_the_armenian_name_is_name_hy_else_an_armenian_name(
    tags: dict[str, str], expected: str
) -> None:
    assert names(build(element(1, highway="residential", **tags))) == [expected]


@pytest.mark.parametrize("name", ["Erebuni Airport", "Улица Хорен Абраамян", "I", "777"])
def test_an_element_without_an_armenian_name_is_listed(name: str) -> None:
    built = build(way(1, name, name_en="Some street"))
    assert built.streets == {}
    assert reviewed(built, streets.NO_ARMENIAN) == [("way 1", name)]


def test_a_plain_name_of_another_street_is_listed() -> None:
    tags = {"name_hy": "Արամի փողոց", "name_en": "Aram street"}
    built = build(way(1, "Աբովյան փողոց", **tags), way(2, "Արամի  ՓՈՂՈՑ", **tags))
    assert names(built) == ["Արամի փողոց"]
    assert reviewed(built, streets.TWO_NAMES) == [("way 1", "Աբովյան փողոց")]


def test_streets_of_one_name_far_apart_are_listed() -> None:
    """«Հովհաննիսյան փողոց» is two streets, 10.7 km apart; a long road is one."""
    built = build(
        way(1, "Հովհաննիսյան փողոց", name_en="Hovhannisyan street", at=(40.14, 44.45)),
        way(2, "Հովհաննիսյան փողոց", at=(40.20, 44.56)),
        *(way(10 + i, "Երկար փողոց", name_en="Long", at=(40.1 + i / 100, 44.5)) for i in range(9)),
    )
    assert reviewed(built, streets.FAR_APART) == [("hovhannisyan-street", "Հովհաննիսյան փողոց")]


def test_russian_and_english_names_are_the_majority_over_the_segments() -> None:
    built = build(
        way(1, "Թերյան փողոց", name_ru="улица Терьяна", name_en="Teryan street"),
        way(2, "Թերյան փողոց", name_ru="улица Теряна", name_en="Terian street"),
        way(3, "Թերյան փողոց", name_ru="улица Теряна", name_en="Teryan Street"),
        way(4, "Թերյան փողոց", name_en="Terian street"),
        way(5, "Թերյան փողոց", name_en="Teryan street"),
    )
    assert entry(built, "Թերյան փողոց") == {
        "name_hy": "Թերյան փողոց",
        "name_ru": "улица Теряна",
        "name_en": "Teryan Street",  # with «Teryan Street»: 3 of 5
        "districts": [KENTRON],
    }


def test_a_tie_goes_to_the_name_that_sounds_like_the_armenian_one() -> None:
    built = build(
        way(1, "Վրթանես Փափազյան փողոց", name_ru="улица Вартанеса Папазяна"),
        way(2, "Վրթանես Փափազյան փողոց", name_ru="улица Вртанеса Папазяна"),
    )
    assert entry(built, "Վրթանես Փափազյան փողոց")["name_ru"] == "улица Вртанеса Папазяна"


def test_a_name_in_the_script_of_another_language_is_left_out_and_listed() -> None:
    built = build(way(1, "Արամի փողոց", name_ru="Aram street", name_en="улица Арама"))
    found = entry(built, "Արամի փողոց")
    assert (found["name_ru"], found["name_en"]) == (None, None)
    assert reviewed(built, streets.WRONG_SCRIPT) == [
        ("way 1", "Aram street"),
        ("way 1", "улица Арама"),
    ]


def test_the_commonest_spelling_of_one_normal_form_is_shown() -> None:
    built = build(
        way(1, "Սարի թաղի 9-րդ փողոց"),
        way(2, "Սարի Թաղի 9-րդ փողոց"),
        way(3, "Սարի Թաղի 9\N{EN DASH}րդ փողոց"),
        way(4, "Սարի Թաղի 9-րդ փողոց"),
    )
    assert names(built) == ["Սարի Թաղի 9-րդ փողոց"]


@pytest.mark.parametrize(
    ("tags", "reason", "text"),
    [
        ({"name_en": "Melkumov srteet"}, streets.TYPE_DIFFERS, "Melkumov Srteet"),
        ({"name_ru": "1-я линия Мелкумова"}, streets.TYPE_DIFFERS, "1-я линия Мелкумова"),
        ({"name_ru": "268-я улица Мелкумова"}, streets.NUMBER_DIFFERS, "268-я улица Мелкумова"),
    ],
)
def test_a_translation_with_another_type_word_or_number_is_listed(
    tags: dict[str, str], reason: str, text: str
) -> None:
    built = build(way(1, "Մելքումովի փողոց", **tags))
    assert reviewed(built, reason) == [(next(iter(built.streets)), text)]


def test_a_street_without_a_type_word_is_kept_and_listed() -> None:
    built = build(way(1, "Հյուսիսային ճառագայթ", name_en="Northern Ray"))
    assert list(built.streets) == ["northern-ray"]
    assert reviewed(built, streets.NO_TYPE) == [("northern-ray", "Հյուսիսային ճառագայթ")]


# --- Address-only names --------------------------------------------------------------------------
MAPPED = [
    way(1, "Նալբանդյան փողոց", name_en="Nalbandyan street"),
    way(2, "Մելիք Մելիքյան փողոց", name_en="Meliq Meliqyan street"),
    way(3, "Մելիք Մելիքյան փողոց նրբանցք", name_en="Meliq Meliqyan street lane"),
    way(4, "Սուվորովի փողոց", name_en="Suvorov street"),
    way(5, "Մոսկովյան փողոց", name_en="Moskovyan street"),
    way(6, "Գեներալ Նվեր Սաֆարյանի փողոց", name_en="General Safaryan street"),
    way(7, "Քանաքեռ 1-ին փողոց", name_en="Qanaqer 1st street"),
]
MAPPED_NAMES = sorted(way.tags["name"] for way in MAPPED)


@pytest.mark.parametrize(
    ("name", "count", "reason"),
    [
        ("Nalbandyan street", 500, None),  # not Armenian: dropped
        ("улица Абовяна", 500, None),
        ("Լենինգրադյան փողոց", 2, streets.ADDRESS_FEW),
        ("Մոսկովյան", 50, streets.ADDRESS_NO_TYPE),  # matches only without the type word
        ("Մոսկովյան", 1, streets.ADDRESS_FEW),
        ("Գեներալ Սաֆարյանի փողոց", 4, streets.ADDRESS_SIMILAR),
        ("Բաշինջաղյան փողոց;Մարգարյան փողոց", 9, streets.ADDRESS_ODD),
        ("Նալբանդյանի փողոց", 2, None),  # an entry's key: the matcher finds it without an alias
    ],
)
def test_an_address_only_name_that_makes_no_entry(
    name: str, count: int, reason: str | None
) -> None:
    built = build(*MAPPED, street_address(name, count))
    assert names(built) == MAPPED_NAMES
    assert not any(key.startswith("aliases") for e in built.streets.values() for key in e)
    if reason is None:
        assert built.review == ()
    else:
        assert [(item.reason, item.text) for item in built.review] == [(reason, name)]


def test_address_values_that_are_not_armenian_are_counted() -> None:
    assert build(*MAPPED, street_address("Nalbandyan street", 9)).foreign == 1


def test_an_address_only_name_with_the_key_and_type_of_an_entry_is_its_alias() -> None:
    built = build(*MAPPED, street_address("Մելիք Մելիքյան նրբանցք", 20))
    assert names(built) == MAPPED_NAMES
    assert entry(built, "Մելիք Մելիքյան փողոց նրբանցք")["aliases_hy"] == ["Մելիք Մելիքյան նրբանցք"]
    assert "aliases_hy" not in entry(built, "Մելիք Մելիքյան փողոց")
    assert built.review == ()


def test_a_lane_named_after_its_street_is_its_own_entry() -> None:
    built = build(*MAPPED, street_address("Սուվորովի նրբանցք", 13))
    assert built.streets["suvorovi-nrbantsk"] == {
        "name_hy": "Սուվորովի նրբանցք",
        "name_ru": None,
        "name_en": None,
        "districts": [KENTRON],
    }
    assert reviewed(built, streets.ADDRESS_OTHER_TYPE) == [
        ("13 addresses / suvorovi-nrbantsk / suvorov-street", "Սուվորովի նրբանցք")
    ]


def test_a_numbered_street_is_not_a_shorter_name_of_another() -> None:
    built = build(*MAPPED, street_address("Քանաքեռ 14-րդ փողոց", 37))
    assert "Քանաքեռ 14-րդ փողոց" in names(built)
    assert built.review == ()


@pytest.mark.parametrize(
    ("mapped", "name"),
    [
        ("Քանաքեռ փողոց", "Քանաքեռ 14-րդ փողոց"),
        ("Քանաքեռ 14-րդ փողոց", "Քանաքեռ փողոց"),
        ("9-րդ փողոց", "Նորքի 9-րդ փողոց"),  # only a number in common
    ],
)
def test_names_that_differ_by_a_number_or_share_only_one_are_other_streets(
    mapped: str, name: str
) -> None:
    built = build(way(1, mapped), street_address(name, 37))
    assert names(built) == sorted([mapped, name])
    assert built.review == ()


def test_the_commonest_spelling_of_an_address_only_street_names_it() -> None:
    built = build(street_address("Քոչինյան փողոց", 3), street_address("Քոչինյանի փողոց", 100))
    assert names(built) == ["Քոչինյանի փողոց"]
    assert entry(built, "Քոչինյանի փողոց")["aliases_hy"] == ["Քոչինյան փողոց"]


def test_a_shorter_name_in_another_district_is_another_street() -> None:
    """«Քոչինյան փողոց» in Nor Nork is not «Անտոն Քոչինյանի փողոց» in Kentron."""
    built = build(*MAPPED, far=[street_address("Սաֆարյանի փողոց", 4)])
    assert entry(built, "Սաֆարյանի փողոց")["districts"] == [EREBUNI]


def test_addresses_are_summed_over_the_districts() -> None:
    few = street_address("Լենինգրադյան փողոց", 2)
    built = build(few, next_door=[street_address("Լենինգրադյան փողոց", 1)])
    assert entry(built, "Լենինգրադյան փողոց")["districts"] == [AVAN, KENTRON]


def test_an_address_only_name_equal_to_two_entries_is_listed() -> None:
    built = build(
        way(1, "Կողբ 1-ին փողոց", name_en="Koghb 1st street"),
        way(2, "Կողբի 1-ին փողոց", name_en="Koghbi 1st street"),
        street_address("Կողբ 1 փողոց", 9),
    )
    assert reviewed(built, streets.ADDRESS_AMBIGUOUS) == [
        ("9 addresses / koghb-1st-street / koghbi-1st-street", "Կողբ 1 փողոց")
    ]


def test_an_address_only_name_that_is_an_accepted_old_name_makes_no_entry() -> None:
    """«Լենինգրադյան փողոց» stands on 121 addresses of Kirk Kerkorian street."""
    built = build(
        way(1, "Քըրք Քըրքորյանի փողոց", alt_name="Լենինգրադյան փողոց"),
        street_address("Լենինգրադյան փողոց", 20),
        next_door=[street_address("Լենինգրադյան փողոց", 101)],
    )
    assert names(built) == ["Քըրք Քըրքորյանի փողոց"]
    found = entry(built, "Քըրք Քըրքորյանի փողոց")
    assert found["aliases_hy"] == ["Լենինգրադյան փողոց"]
    assert found["districts"] == [AVAN, KENTRON]


def test_an_address_only_name_that_is_an_old_name_left_out_is_listed() -> None:
    built = build(
        way(1, "Սիսվանի փողոց", old_name="Չայկինայի փողոց"),
        way(2, "Սիսվանի փողոց"),
        street_address("Չայկինայի փողոց", 9),
    )
    assert names(built) == ["Սիսվանի փողոց"]
    (found,) = reviewed(built, streets.ADDRESS_OLD)
    assert found[1] == "Չայկինայի փողոց"
    built = build(  # the old name has no type word: it may be this street
        way(1, "Սիսվանի փողոց", old_name="Չայկինայի"),
        way(2, "Սիսվանի փողոց"),
        street_address("Չայկինայի փողոց", 9),
    )
    assert names(built) == ["Սիսվանի փողոց"]


# --- Districts -----------------------------------------------------------------------------------
def test_a_street_lists_every_district_of_its_ways_and_of_three_addresses() -> None:
    crossing = way(1, "Արամի փողոց")
    built = build(crossing, next_door=[crossing], far=[street_address("Արամի փողոց", 2)])
    assert entry(built, "Արամի փողոց")["districts"] == [AVAN, KENTRON]
    built = build(crossing, far=[street_address("Արամի փողոց", 3)])
    assert entry(built, "Արամի փողոց")["districts"] == [EREBUNI, KENTRON]


def test_the_districts_come_by_slug_with_their_names() -> None:
    built = build(way(1, "Արամի փողոց"))
    assert built.districts == {
        AVAN: {"name_hy": "Ավան", "name_ru": "Аван", "name_en": "Avan"},
        EREBUNI: {"name_hy": "Էրեբունի", "name_ru": "Эребуни", "name_en": "Erebuni"},
        KENTRON: {"name_hy": "Կենտրոն", "name_ru": "Кентрон", "name_en": "Kentron"},
    }
    assert list(built.districts) == [AVAN, EREBUNI, KENTRON]


def with_district(tags: dict[str, str], by_hand: Any = None) -> Any:
    """A build whose district HOME has these tags."""
    snap = snapshot(way(1, "Արամի փողոց"))
    changed = tuple(
        dataclasses.replace(d, tags=tags) if d.relation == HOME else d for d in snap.districts
    )
    return streets.build(dataclasses.replace(snap, districts=changed), district_names=by_hand)


def test_a_district_name_set_by_hand_wins_over_osm() -> None:
    names_by_hand = {HOME: {streets.HY: "Նորք-Մարաշ", streets.EN: "Nork-Marash"}}
    tags = {"name": "Նորք Մարաշ", "name:ru": "Норк Мараш", "name:en": "Norq Marash"}
    assert with_district(tags, names_by_hand).districts[KENTRON] == {
        "name_hy": "Նորք-Մարաշ",
        "name_ru": "Норк Мараш",
        "name_en": "Nork-Marash",
    }


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"name": "Kentron"}, "district kentron has no name in hy"),
        ({"name:ru": None}, "district kentron has no name in ru"),
        ({"name:en": "Кентрон"}, "district kentron has no name in en"),
        ({"name:ru": "К. Н."}, "district kentron has no name in ru"),  # initials only: no key
        ({"name": "Երևան"}, "districts of the city and kentron have one name in hy"),
        ({"name:en": "AVAN"}, "districts (avan|kentron) and (avan|kentron) have one name in en"),
    ],
)
def test_a_district_without_a_name_of_its_own_stops_the_build(
    change: dict[str, str | None], message: str
) -> None:
    tags = {**DISTRICT_TAGS[HOME], **change}
    with pytest.raises(streets.BuildError, match=message):
        with_district({key: name for key, name in tags.items() if name})


def test_two_districts_whose_names_differ_by_a_hyphen_stop_the_build() -> None:
    """Regression (the reviewer agent): district names are compared by `street_key()`."""
    names_by_hand = {
        HOME: {streets.HY: "Նորք-Մարաշ"},
        NEXT_DOOR: {streets.HY: "Նորք Մարաշ"},
    }
    with pytest.raises(streets.BuildError, match="have one name in hy"):
        with_district(DISTRICT_TAGS[HOME], names_by_hand)


@pytest.mark.parametrize(
    "old",
    [
        {"old_name_en": "Nor Norq"},  # OSM's spelling, corrected by hand
        {"old_name_en": "Nor Nork"},  # ours
        {"old_name_ru": "Нор-Норк"},
        {"old_name": "Nor Norq block"},
        {"old_name_en": "Nor'Nork"},  # glued (the security-auditor agent)
        {"old_name_en": "Nor/Nork"},
        {"old_name_en": "Yerevan"},
        {"old_name_ru": "Ереван"},
        {"old_name": "Էրեբունի վարչական շրջան"},
        {"old_name": "Էրեբունու համայնք", "old_name_ru": "Эребуни район"},
        {"old_name": "Հին Նորք"},  # committed before OSM renamed the district
    ],
)
def test_no_spelling_of_a_district_or_the_city_is_an_old_name(old: dict[str, str]) -> None:
    """Regression (the reviewer agent): where a name was corrected, OSM's own was free to take,
    and so were the city's Russian and English names."""
    city = {"name": "Երևան", "name:ru": "Ереван", "name:en": "Yerevan"}
    tags = {"name": "Նոր Նորք", "name:ru": "Нор Норк", "name:en": "Nor Norq"}
    snap = snapshot(way(1, "Նոր փողոց", name_en="New street", **old))
    districts = tuple(
        dataclasses.replace(d, tags=tags) if d.relation == HOME else d for d in snap.districts
    )
    built = streets.build(
        dataclasses.replace(snap, city=city, districts=districts),
        district_names={HOME: {streets.EN: "Nor Nork"}},
        committed={KENTRON: {"name_hy": "Հին Նորք", "name_ru": None, "name_en": 5}},
    )
    assert not any(key.startswith("aliases") for key in entry(built, "Նոր փողոց"))
    assert len(reviewed(built, streets.SETTLEMENT)) == len(old)


def test_a_street_does_not_take_a_districts_name_in_russian_or_english() -> None:
    """Regression (the security-auditor agent): it took the slug too, for good."""
    built = build(
        way(1, "Փորձնական փողոց", name_ru="Аван район", name_en="Kentron"),
        way(2, "Ավան փողոց", name_ru="улица Аван", name_en="Avan street"),
    )
    assert list(built.streets) == ["avan-street", "pordznakan-poghots"]
    assert built.streets["pordznakan-poghots"]["name_ru"] is None
    assert built.streets["avan-street"]["name_ru"] == "улица Аван"
    assert [text for _, text in reviewed(built, streets.SETTLEMENT)] == ["Аван район", "Kentron"]


def test_a_districts_name_in_any_language_is_no_old_name_of_a_street() -> None:
    """Only the Armenian names were checked: an English `old_name` took a whole district."""
    built = build(way(1, "Նոր փողոց", name_en="New street", old_name_en="Avan", old_name_ru="Аван"))
    assert not entry(built, "Նոր փողոց").keys() & {"aliases_ru", "aliases_en"}
    assert len(reviewed(built, streets.SETTLEMENT)) == 2


# --- Blocks and stations -------------------------------------------------------------------------
def test_blocks_and_stations_get_a_type_word_in_every_language() -> None:
    built = build(
        block(1, "Չարբախ", name_ru="Чарбах", name_en="Charbakh"),
        station(2, "Չարբախ", name_ru="Чарбах", name_en="Charbakh"),
    )
    assert built.streets == {
        "charbakh-block": {
            "name_hy": "Չարբախ թաղամաս",
            "name_ru": "квартал Чарбах",
            "name_en": "Charbakh Block",
            "districts": [KENTRON],
        },
        "charbakh-metro-station": {
            "name_hy": "Չարբախ մետրոյի կայարան",
            "name_ru": "станция метро Чарбах",
            "name_en": "Charbakh Metro Station",
            "districts": [KENTRON],
        },
    }
    assert built.review == ()


def test_a_station_never_shares_a_name_with_its_square() -> None:
    square = "Գարեգին Նժդեհի հրապարակ"
    tags = {"name_ru": "Площадь Гарегина Нжде", "name_en": "Garegin Nzhdeh Square"}
    built = build(way(1, square, **tags), station(2, square, **tags))
    assert list(built.streets) == ["garegin-nzhdeh-square", "garegin-nzhdeh-square-metro-station"]
    key = street_key(built.streets["garegin-nzhdeh-square-metro-station"]["name_hy"])
    assert (key.key, key.type) == ("գարեգին նժդեհ", StreetType.STATION)
    assert built.review == ()


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Դավթաշենի 4-րդ թաղամաս", "Դավթաշենի 4-րդ թաղամաս"),
        ("Նոր Նորքի 7-րդ զանգված", "Նոր Նորքի 7-րդ զանգված"),
        ("Բ-9 միկրոշրջան", "Բ-9 միկրոշրջան"),
        ("Բ-9", "Բ-9 թաղամաս"),
        ("Նորագյուղ", "Նորագյուղ թաղամաս"),
    ],
)
def test_a_block_comes_from_a_neighbourhood_or_from_addresses(name: str, expected: str) -> None:
    assert names(build(block(1, name))) == [expected]
    assert names(build(place_address(name, 3))) == [expected]


@pytest.mark.parametrize("name", ["Երևան", "Ավան", "Ք. Երևան, Միկոյան 5/2 փ."])
def test_a_settlement_a_district_or_an_address_is_no_block(name: str) -> None:
    built = build(place_address(name, 50))
    assert built.streets == {}
    assert reviewed(built, streets.ADDRESS_ODD) == [("50 addresses", f"{name} թաղամաս")]


def test_a_place_or_road_named_like_the_city_or_a_district_makes_no_entry() -> None:
    """Regression (both agents): only addresses were checked. ENA's «ԱՎԱՆ թաղ.» is the whole
    district, never a block."""
    built = build(block(1, "Ավան"), way(2, "Էրեբունի թաղամաս"), way(3, "Երևան"))
    assert built.streets == {}
    assert reviewed(built, streets.SETTLEMENT) == [
        ("way 1", "Ավան թաղամաս"),
        ("way 2", "Էրեբունի թաղամաս"),
        ("way 3", "Երևան"),
    ]
    by_hand = build(block(1, "Ավան"), overrides=[override("Ավան թաղամաս")])
    assert names(by_hand) == ["Ավան թաղամաս"]


def test_a_street_or_station_named_like_a_district_stays() -> None:
    built = build(way(1, "Ավան փողոց"), station(2, "Ավան"), street_address("Էրեբունի փողոց", 9))
    assert names(built) == ["Ավան մետրոյի կայարան", "Ավան փողոց", "Էրեբունի փողոց"]


def test_a_railway_station_is_no_metro_station() -> None:
    plain = element(1, "node", name="Երևան կայարան", railway="station")
    assert build(plain).streets == {}


def test_a_block_name_that_is_not_armenian_is_no_block() -> None:
    assert build(place_address("Avan", 50)).streets == {}
    assert build(block(1, "Prime Park Residential Complex")).streets == {}


def test_a_block_on_few_addresses_only_is_listed() -> None:
    built = build(place_address("Մուշ թաղամաս", 1))
    assert built.streets == {}
    assert reviewed(built, streets.ADDRESS_FEW) == [("1 addresses", "Մուշ թաղամաս")]


def test_a_block_and_the_roads_that_carry_its_name_are_one_entry() -> None:
    built = build(
        block(1, "Չարենց թաղամաս", old_name="17-րդ թաղամաս"),
        way(2, "Չարենց թաղամաս"),
        way(3, "Չարենց թաղամաս"),
        place_address("Չարենց", 9),
    )
    assert names(built) == ["Չարենց թաղամաս"]
    # The old name sits on the block alone: all of the entry's blocks carry it.
    assert entry(built, "Չարենց թաղամաս")["aliases_hy"] == ["17-րդ թաղամաս"]


def test_a_station_old_name_gets_the_type_word_too() -> None:
    built = build(station(1, "Զորավար Անդրանիկ", old_name="Հոկտեմբերյան", old_name_ru="Октемберян"))
    found = entry(built, "Զորավար Անդրանիկ մետրոյի կայարան")
    assert found["aliases_hy"] == ["Հոկտեմբերյան մետրոյի կայարան"]
    assert found["aliases_ru"] == ["станция метро Октемберян"]


# --- Old and alternative names -------------------------------------------------------------------
def test_an_old_name_on_every_segment_becomes_an_alias_in_each_language() -> None:
    tags = {"old_name": "Կասյան փողոց", "old_name_ru": "улица Касьяна", "alt_name_en": "Kasyan st."}
    built = build(way(1, "Վազգեն I փողոց", **tags), way(2, "Վազգեն I փողոց", **tags))
    found = entry(built, "Վազգեն I փողոց")
    assert found["aliases_hy"] == ["Կասյան փողոց"]
    assert found["aliases_ru"] == ["улица Касьяна"]
    assert found["aliases_en"] == ["Kasyan st."]
    assert built.review == ()


def test_the_languages_of_an_old_name_count_together() -> None:
    """Two segments with only a plain `old_name` do not make its translations partial."""
    built = build(
        way(1, "Վիկտոր Համբարձումյանի փողոց", old_name="Գայդարի փողոց"),
        way(
            2,
            "Վիկտոր Համբարձումյանի փողոց",
            old_name_hy="Գայդարի փողոց",
            old_name_en="Gaydar Street",
        ),
    )
    found = entry(built, "Վիկտոր Համբարձումյանի փողոց")
    assert (found["aliases_hy"], found["aliases_en"]) == (["Գայդարի փողոց"], ["Gaydar Street"])


def test_an_old_name_on_some_segments_is_left_out_and_listed() -> None:
    built = build(
        way(1, "Սիսվանի փողոց", name_en="Sisvan street", old_name="Չայկինայի փողոց"),
        way(2, "Սիսվանի փողոց"),
    )
    assert "aliases_hy" not in entry(built, "Սիսվանի փողոց")
    assert reviewed(built, streets.PARTIAL) == [("sisvan-street", "Չայկինայի փողոց")]


@pytest.mark.parametrize(
    ("old", "current"),
    [
        ("Ամիրյան փողոց", "Ամիրյան փողոց"),
        ("Այգեստան 9-րդ փողոց", "Այգեստան 9 փողոց"),  # another norm, the same key
        ("Շահումյանի 16\N{EN DASH}րդ փողոց", "Շահումյան 16-րդ փողոց"),
        ("Մարշալ Բաղրամյանի 2-րդ նրբանցք", "Մարշալ Բաղրամյան պողոտա 2-րդ նրբանցք"),
        ("Ամիրյան", "Ամիրյան փողոց"),  # without a type word it may be any of them
    ],
)
def test_an_old_name_that_is_another_entry_now_is_left_out_in_every_language(
    old: str, current: str
) -> None:
    built = build(
        way(1, "Պապ Թագավորի փողոց", name_en="Pap street", old_name=old, old_name_en="Old street"),
        way(2, current, name_en="Current street"),
    )
    found = entry(built, "Պապ Թագավորի փողոց")
    assert not found.keys() & {"aliases_hy", "aliases_ru", "aliases_en"}
    assert reviewed(built, streets.CLASH) == [("pap-street / current-street", old)]


def test_an_old_name_that_is_another_entrys_translation_is_left_out() -> None:
    """Nar-Dos street's Russian name is an `alt_name` of a part of Charents street."""
    built = build(
        way(1, "Չարենցի փողոց", name_en="Charents street", alt_name="улица Нар-Дос"),
        way(2, "Նար-Դոսի փողոց", name_ru="улица Нар-Дос", name_en="Nar-Dos street"),
    )
    assert "aliases_ru" not in entry(built, "Չարենցի փողոց")
    assert reviewed(built, streets.CLASH) == [("charents-street / nar-dos-street", "улица Нар-Дос")]


def test_an_old_name_that_shortens_another_entrys_is_left_out() -> None:
    """Regression (the security-auditor agent): ENA drops first names, so a one-segment way
    with this `old_name` would have taken the avenue's alerts without a review line."""
    built = build(
        way(1, "Նոր Փորձի փողոց", name_en="Test street", old_name="Մաշտոցի պողոտա"),
        way(2, "Մեսրոպ Մաշտոցի պողոտա", name_en="Mashtots avenue"),
    )
    assert "aliases_hy" not in entry(built, "Նոր Փորձի փողոց")
    assert reviewed(built, streets.SIMILAR) == [("test-street / mashtots-avenue", "Մաշտոցի պողոտա")]


def test_an_old_name_that_shares_only_a_number_with_another_entry_is_an_alias() -> None:
    built = build(
        way(1, "Սարգիս Բաղդասարյան փողոց", old_name="Նորքի 9-րդ փողոց"), way(2, "9-րդ փողոց")
    )
    assert entry(built, "Սարգիս Բաղդասարյան փողոց")["aliases_hy"] == ["Նորքի 9-րդ փողոց"]


def test_an_old_name_that_is_a_district_is_left_out() -> None:
    built = build(way(1, "Նոր փողոց", name_en="New street", old_name="Ավան թաղամաս"))
    assert "aliases_hy" not in entry(built, "Նոր փողոց")
    assert reviewed(built, streets.SETTLEMENT) == [("new-street", "Ավան թաղամաս")]


def test_one_road_does_not_rename_a_block() -> None:
    """Regression (the security-auditor agent): a road named like the block, the only one, gave
    the block any alias."""
    built = build(
        block(1, "Խարբերդ", name_en="Kharberd"),
        way(2, "Խարբերդ թաղամաս", old_name="Հեռավոր պողոտա"),
    )
    assert "aliases_hy" not in entry(built, "Խարբերդ թաղամաս")
    assert reviewed(built, streets.PARTIAL) == [("kharberd-block", "Հեռավոր պողոտա")]


def test_a_merged_stray_way_does_not_silence_the_old_name() -> None:
    """Regression (the reviewer agent): the stray way has no `old_name`, so the street's counted
    as partial and alerts under «Ներքին Շենգավիթ 12-րդ» would have been lost."""
    old = "Ներքին Շենգավիթ 12-րդ փողոց"
    merge = [override("Արմեն Խոստիկյան փողոց", merge=["Արմեն Խոստիկյան"])]
    built = build(
        way(1, "Արմեն Խոստիկյան փողոց", old_name=old), way(2, "Արմեն Խոստիկյան"), overrides=merge
    )
    assert entry(built, "Արմեն Խոստիկյան փողոց")["aliases_hy"] == ["Արմեն Խոստիկյան", old]
    built = build(  # the other way round it names only the stray way
        way(1, "Արմեն Խոստիկյան փողոց"), way(2, "Արմեն Խոստիկյան", old_name=old), overrides=merge
    )
    assert entry(built, "Արմեն Խոստիկյան փողոց")["aliases_hy"] == ["Արմեն Խոստիկյան"]
    assert [text for _, text in reviewed(built, streets.PARTIAL)] == [old]


def test_each_name_of_a_list_is_judged_by_itself() -> None:
    """Regression (the reviewer agent): «a;b» counted as one name."""
    built = build(
        way(1, "Նոր փողոց", old_name="Ամիրյան փողոց;Կասյան փողոց", old_name_en="A st.;Kasyan st."),
        way(2, "Ամիրյան փողոց"),
    )
    found = entry(built, "Նոր փողոց")
    assert (found["aliases_hy"], found["aliases_en"]) == (["Կասյան փողոց"], ["Kasyan st."])
    built = build(
        way(1, "Նոր փողոց", old_name="Օշականի փողոց;Կասյան փողոց"),
        way(2, "Նոր փողոց", old_name="Օշականի փողոց"),
    )
    assert entry(built, "Նոր փողոց")["aliases_hy"] == ["Օշականի փողոց"]
    assert [text for _, text in reviewed(built, streets.PARTIAL)] == ["Կասյան փողոց"]


def test_a_long_list_of_old_names_is_cut_and_listed() -> None:
    value = ";".join(f"{c} փողոց" for c in "ԱԲԳԴԵԶԷԸԹԺԻԼ")
    built = build(way(1, "Նոր փողոց", old_name=value))
    assert len(entry(built, "Նոր փողոց")["aliases_hy"]) == streets.MAX_PIECES
    assert reviewed(built, streets.TOO_MANY) == [("way 1", value)]


def test_an_old_name_that_is_another_entrys_hand_made_alias_is_left_out() -> None:
    built = build(
        way(1, "Բուժաշխատողների փողոց", name_en="A street"),
        way(2, "Նոր փողոց", name_en="B street", old_name="Նորքի 17 փողոց"),
        overrides=[override("Բուժաշխատողների փողոց", aliases=["Նորքի 17-րդ փողոց"])],
    )
    assert "aliases_hy" not in entry(built, "Նոր փողոց")
    assert reviewed(built, streets.CLASH) == [("b-street / a-street", "Նորքի 17 փողոց")]


def test_an_old_name_with_the_type_of_another_object_is_an_alias() -> None:
    built = build(
        way(1, "Նոր փողոց", name_en="New street", old_name="Արամի նրբանցք"),
        way(2, "Արամի փողոց", name_en="Aram street"),
    )
    assert entry(built, "Նոր փողոց")["aliases_hy"] == ["Արամի նրբանցք"]


def test_aliases_with_one_norm_are_stored_once_and_an_own_name_never() -> None:
    """A Latin «o» in an Armenian word folds to the Armenian letter."""
    built = build(
        way(
            1,
            "Արամի փողոց",
            name_en="Aram street",
            old_name="Օշականի փողոց;ՕՇԱԿԱՆԻ ՓՈՂՈՑ",
            alt_name="oշականի փողոց",
            alt_name_hy="ԱՐԱՄԻ փողոց",
            alt_name_en="Aram Street",
        )
    )
    found = entry(built, "Արամի փողոց")
    assert len(found["aliases_hy"]) == 1
    assert "aliases_en" not in found


def test_an_old_name_of_two_streets_stays_on_both_and_is_listed() -> None:
    built = build(
        way(1, "Ժիրայր Անանյան փողոց", name_en="B street", old_name="Արաբկիրի 33-րդ փողոց"),
        way(2, "Սվետլանա Գրիգորյան փողոց", name_en="A street", old_name="Արաբկիր 33 փողոց"),
    )
    assert all(len(e["aliases_hy"]) == 1 for e in built.streets.values())
    assert reviewed(built, streets.SHARED) == [("b-street / a-street", "Արաբկիրի 33-րդ փողոց")]


# --- Spelling variants and slugs -----------------------------------------------------------------
VARIANTS = [
    way(1, "Շովրոյան փողոց", name_en="Shovroyan street", name_ru="улица Шовроян"),
    way(2, "Շովրոյանի փողոց", name_en="Shovroyani street", name_ru="улица Шоврояна"),
]


def test_spelling_variants_are_listed_not_merged() -> None:
    built = build(*VARIANTS)
    assert names(built) == ["Շովրոյան փողոց", "Շովրոյանի փողոց"]
    assert reviewed(built, streets.VARIANTS) == [
        ("shovroyan-street / shovroyani-street", "Շովրոյան փողոց")
    ]


def test_an_override_merges_variants() -> None:
    built = build(*VARIANTS, overrides=[override("Շովրոյան փողոց", merge=["Շովրոյանի փողոց"])])
    assert built.streets == {
        "shovroyan-street": {
            "name_hy": "Շովրոյան փողոց",
            "name_ru": "улица Шовроян",
            "name_en": "Shovroyan Street",
            "districts": [KENTRON],
            "aliases_hy": ["Շովրոյանի փողոց"],
        }
    }
    assert built.review == ()


def test_a_name_merges_into_another_entry_in_one_district_only() -> None:
    """LUY-030: Nor Nork's «Հովհաննիսյան փողոց» is a way of Աշոտ Հովհաննիսյանի, Shengavit's is a
    street of its own; its addresses follow the same way, and `former` gives the alias."""
    bare, full = "Հովհաննիսյան փողոց", "Աշոտ Հովհաննիսյան փողոց"
    items = (way(1, full), way(2, bare), street_address(bare, 5))
    merge = [override(full, merge_in={KENTRON: [bare]}, former=[bare])]
    built = build(*items, next_door=[way(3, bare)], overrides=merge)
    assert entry(built, bare)["districts"] == ["avan"]
    assert entry(built, full)["districts"] == [KENTRON]
    assert entry(built, full)["aliases_hy"] == [bare]
    # A way on the border belongs to no one of the two districts: it keeps its own name.
    border = way(4, bare)
    built = build(way(1, full), border, next_door=[border], overrides=merge)
    assert entry(built, bare)["districts"] == ["avan", KENTRON]
    # A district where nothing merges is listed as stale, beside one where something does.
    both = [override(full, merge_in={KENTRON: [bare], "avan": [bare]}, former=[bare])]
    built = build(way(1, full), way(2, bare), far=[way(3, bare)], overrides=both)
    assert [text for _, text in reviewed(built, streets.STALE)] == [bare]
    # Nothing to merge at all.
    built = build(way(1, full), next_door=[way(3, bare)], overrides=merge)
    assert (bare,) in [(text,) for _, text in reviewed(built, streets.STALE)]


def test_a_villages_street_at_a_districts_edge_does_not_count() -> None:
    """LUY-151: Overpass gives a district each way that touches it, so a street of Kasakh made
    Andranik Street one of Davtashen too."""
    name = "Անդրանիկի փողոց"
    edge = [way(2, name), street_address(name, 5)]
    assert len(entry(build(way(1, name), next_door=edge), name)["districts"]) == 2
    outside = override(name, outside=[fetch_streets.DISTRICT_SLUGS[NEXT_DOOR]])
    built = build(way(1, name), next_door=edge, overrides=[outside])
    assert entry(built, name)["districts"] == [KENTRON]
    assert reviewed(built, streets.STALE) == []
    # A way of both districts does not bring the village's back (review).
    both = way(3, name)
    built = build(both, next_door=[both, *edge], overrides=[outside])
    assert entry(built, name)["districts"] == [KENTRON]
    # One that leaves nothing out is stale.
    ((_, text),) = reviewed(build(way(1, name), overrides=[outside]), streets.STALE)
    assert text == fetch_streets.DISTRICT_SLUGS[NEXT_DOOR]


def test_a_merge_in_needs_pinned_districts_and_one_target() -> None:
    with pytest.raises(streets.BuildError, match="merge_in is not names by slugs"):
        override("Աշոտ Հովհաննիսյան փողոց", merge_in={"nowhere": ["Հովհաննիսյան փողոց"]})
    twice = [
        override(f"{first} Հովհաննիսյան փողոց", merge_in={KENTRON: ["Հովհաննիսյան փողոց"]})
        for first in ("Աշոտ", "Էդգար")
    ]
    with pytest.raises(streets.BuildError, match="another target in the same district"):
        build(way(1, "Հովհաննիսյան փողոց"), overrides=twice)


def test_merged_spellings_do_not_outvote_the_entrys_own_names() -> None:
    """«Կոնդ» roads say «улица Конда»; the block is «Конд»."""
    built = build(
        block(1, "Կոնդ", name_ru="Конд"),
        *(way(i, "Կոնդ", name_ru="улица Конда") for i in (2, 3, 4)),
        overrides=[override("Կոնդ թաղամաս", merge=["Կոնդ"])],
    )
    assert entry(built, "Կոնդ թաղամաս")["name_ru"] == "квартал Конд"


def test_a_footway_with_a_merged_spelling_is_not_listed() -> None:
    merge = [override("Շովրոյան փողոց", merge=["Շովրոյանի փողոց"])]
    built = build(*VARIANTS, way(3, "Շովրոյանի փողոց", "footway"), overrides=merge)
    assert built.review == ()


@pytest.mark.parametrize(
    ("name", "name_en", "slug"),
    [
        ("Մարշալ Բաղրամյան պողոտա", "Marshal Baghramyan Avenue", "marshal-baghramyan-avenue"),
        ("Մարշալ Բաղրամյան պողոտա", None, "marshal-baghramyan-poghota"),
        ("Արամի փողոց", "\N{LATIN CAPITAL LETTER L WITH STROKE}", "arami-poghots"),
        ("Արամի փողոց", "A" * 150, "arami-poghots"),
        ("Սարի Թաղի 19ա-րդ փողոց", "Sari Tagh 19A street", "sari-tagh-19a-street"),
    ],
)
def test_a_slug_comes_from_the_english_name_or_the_transliteration(
    name: str, name_en: str | None, slug: str
) -> None:
    tags = {"name_en": name_en} if name_en else {}
    assert list(build(way(1, name, **tags)).streets) == [slug]


def test_two_entries_with_one_slug_stop_the_build() -> None:
    ways = [
        way(1, "Դուրյանի փողոց", name_en="Duryan street"),
        way(2, "Դուրյան թաղամաս", name_en="Duryan Street"),
    ]
    with pytest.raises(streets.BuildError) as caught:
        build(*ways)
    assert str(caught.value).startswith("1 slugs shared by several entries")
    assert 'duryan-street: "Դուրյան թաղամաս", "Դուրյանի փողոց"' in str(caught.value)
    built = build(*ways, overrides=[override("Դուրյան թաղամաս", slug="duryan-block")])
    assert list(built.streets) == ["duryan-block", "duryan-street"]


def test_an_entry_keeps_its_slug_when_osm_changes_the_english_name() -> None:
    """Slugs are in URLs, and the seed updates rows by them (LUY-016)."""
    renamed = way(1, "Արամի փողոց", name_en="Arami street")
    kept = streets.kept_slugs({"aram-street": {"name_hy": "ԱՐԱՄԻ փողոց"}})
    built = build(renamed, kept=kept)
    assert list(built.streets) == ["aram-street"]
    assert built.streets["aram-street"]["name_en"] == "Arami Street"
    by_hand = [override("Արամի փողոց", slug="aram")]
    assert list(build(renamed, overrides=by_hand, kept=kept).streets) == ["aram"]


# --- Overrides -----------------------------------------------------------------------------------
def test_overrides_win_over_osm() -> None:
    built = build(
        way(1, "Մելքումովի փողոց", name_ru="улица Мелкумова", name_en="Melkumov srteet"),
        overrides=[
            override(
                "Մելքումովի փողոց",
                name_ru=None,
                name_en="Melkumov street",
                slug="melkumov",
                aliases=["Հին փողոց", "улица Старая"],
                districts=[EREBUNI],
            )
        ],
    )
    assert built.streets == {
        "melkumov": {
            "name_hy": "Մելքումովի փողոց",
            "name_ru": None,
            "name_en": "Melkumov street",
            "districts": [EREBUNI, KENTRON],
            "aliases_hy": ["Հին փողոց"],
            "aliases_ru": ["улица Старая"],
        }
    }
    assert built.review == ()


def test_an_override_can_rename_drop_and_add() -> None:
    built = build(
        way(1, "Ռազմիկի փ.", name_ru="ул. Размика", name_en="Razmik street"),
        block(2, "1-ին մաս"),
        place_address("1-ին մաս", 9),
        overrides=[
            override("Ռազմիկի փողոց", merge=["Ռազմիկի փ."], name_ru="улица Размика"),
            override("1-ին մաս թաղամաս", drop=True),
            override("Գործկոմի փողոց", districts=[KENTRON], name_en="Gortskom street"),
        ],
    )
    assert built.streets == {
        "gortskom-street": {
            "name_hy": "Գործկոմի փողոց",
            "name_ru": None,
            "name_en": "Gortskom street",
            "districts": [KENTRON],
        },
        "razmik-street": {  # the merged way's own names: the entry has no other
            "name_hy": "Ռազմիկի փողոց",
            "name_ru": "улица Размика",
            "name_en": "Razmik Street",
            "districts": [KENTRON],
            "aliases_hy": ["Ռազմիկի փ."],
        },
    }
    assert built.review == ()


def test_naming_an_address_only_value_accepts_it() -> None:
    built = build(street_address("Պարոնյան փողոց", 1), overrides=[override("Պարոնյան փողոց")])
    assert entry(built, "Պարոնյան փողոց")["districts"] == [KENTRON]
    assert built.review == ()


def test_a_merged_address_value_becomes_an_alias() -> None:
    built = build(
        way(1, "Գեներալ Նվեր Սաֆարյանի փողոց"),
        street_address("Գեներալ Սաֆարյանի փողոց", 4),
        overrides=[override("Գեներալ Նվեր Սաֆարյանի փողոց", merge=["Գեներալ Սաֆարյանի փողոց"])],
    )
    assert entry(built, "Գեներալ Նվեր Սաֆարյանի փողոց")["aliases_hy"] == ["Գեներալ Սաֆարյանի փողոց"]
    assert built.review == ()


def test_an_override_that_matches_nothing_is_listed_and_stops_nothing() -> None:
    built = build(
        way(1, "Արամի փողոց", name_en="Aram street"),
        overrides=[
            override("Արամի փողոց", merge=["Արամյի փողոց"]),
            override("Անհայտ փողոց", name_en="Unknown street"),
            override("Անհայտ թաղամաս", drop=True),
        ],
    )
    assert names(built) == ["Արամի փողոց"]
    assert entry(built, "Արամի փողոց")["aliases_hy"] == ["Արամյի փողոց"]  # still a spelling
    assert reviewed(built, streets.STALE) == [
        ("overrides", "Անհայտ փողոց"),
        ("overrides", "Անհայտ թաղամաս"),
        ("overrides / aram-street", "Արամյի փողոց"),
    ]


@pytest.mark.parametrize("old", ["Մաշտոցի", "Մ. Մաշտոցի", "Մաշտոց", "Մաշտոցի պողոտա"])
def test_an_old_name_without_a_type_word_is_no_way_around_the_short_form(old: str) -> None:
    """Regression (the security-auditor agent): one hostile way took ENA's «ՄԱՇՏՈՑԻ պող.»."""
    built = build(
        way(1, "Մեսրոպ Մաշտոցի պողոտա", name_en="Mesrop Mashtots Avenue"),
        way(2, "Չար Մարդու պողոտա", name_en="Evil Man Avenue", old_name=old),
    )
    assert "aliases_hy" not in entry(built, "Չար Մարդու պողոտա")
    assert reviewed(built, streets.SIMILAR) == [("evil-man-avenue / mesrop-mashtots-avenue", old)]


@pytest.mark.parametrize("old", ["Mashtots'Avenue", "Mashtots/Avenue"])
def test_glued_words_are_no_way_around_the_short_form(old: str) -> None:
    built = build(
        way(1, "Մեսրոպ Մաշտոցի պողոտա", name_en="Mesrop Mashtots Avenue"),
        way(2, "Չար Մարդու պողոտա", name_en="Evil Man Avenue", old_name_en=old),
    )
    assert "aliases_en" not in entry(built, "Չար Մարդու պողոտա")
    assert [ref for ref, _ in reviewed(built, streets.SIMILAR)] == [
        "evil-man-avenue / mesrop-mashtots-avenue"
    ]


def test_a_new_entry_that_shortens_or_extends_another_is_listed() -> None:
    ways = (
        way(1, "Մեսրոպ Մաշտոցի պողոտա", name_en="Mesrop Mashtots Avenue"),
        way(2, "Մաշտոցի պողոտա", name_en="Mashtots Avenue"),
    )
    kept = {normalize_name("Մեսրոպ Մաշտոցի պողոտա"): "mesrop-mashtots-avenue"}
    built = build(*ways, kept=kept)
    assert reviewed(built, streets.NEW_SIMILAR) == [
        ("mashtots-avenue / mesrop-mashtots-avenue", "Մաշտոցի պողոտա")
    ]
    kept[normalize_name("Մաշտոցի պողոտա")] = "mashtots-avenue"
    assert reviewed(build(*ways, kept=kept), streets.NEW_SIMILAR) == []  # seen before


def test_a_former_name_that_another_entry_still_has_is_an_alias_too() -> None:
    """A renamed street with a leftover segment: nothing else may keep such a name (D-046)."""
    built = build(
        way(1, "Պապ Թագավորի փողոց", name_en="Pap street", old_name="Ամիրյան փողոց"),
        way(2, "Ամիրյան փողոց", name_en="Amiryan street"),
        overrides=[override("Պապ Թագավորի փողոց", former=["Ամիրյան փողոց", "Անհայտ փողոց"])],
    )
    assert entry(built, "Պապ Թագավորի փողոց")["aliases_hy"] == ["Ամիրյան փողոց"]
    assert "aliases_hy" not in entry(built, "Ամիրյան փողոց")
    assert reviewed(built, streets.CLASH) == []  # settled
    assert reviewed(built, streets.FORMER_FREE) == [("pap-street", "Անհայտ փողոց")]


def test_an_override_alias_that_is_another_entry_is_left_out_and_listed() -> None:
    built = build(
        way(1, "Պապ Թագավորի փողոց", name_en="Pap street"),
        way(2, "Ամիրյան փողոց", name_en="Amiryan street"),
        overrides=[override("Պապ Թագավորի փողոց", aliases=["Ամիրյանի փողոց"])],
    )
    assert "aliases_hy" not in entry(built, "Պապ Թագավորի փողոց")
    assert reviewed(built, streets.HAND_CLASH) == [
        ("pap-street / amiryan-street", "Ամիրյանի փողոց")
    ]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        (
            [("Արամի փողոց", {}), ("ԱՐԱՄԻ փողոց", {})],
            'override "ԱՐԱՄԻ փողոց": there under another spelling',
        ),
        (
            [("Ա փողոց", {"merge": ["Գ փողոց"]}), ("Բ փողոց", {"merge": ["Գ փողոց"]})],
            "or another target",
        ),
        ([("Ա փողոց", {"merge": ["Բ փողոց"]}), ("Բ փողոց", {})], "has its own override"),
    ],
)
def test_overrides_that_contradict_each_other_stop_the_build(
    overrides: list[tuple[str, dict[str, Any]]], message: str
) -> None:
    with pytest.raises(streets.BuildError, match=message):
        build(way(1, "Արամի փողոց"), overrides=[override(n, **f) for n, f in overrides])


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{", "is not JSON"),
        ("[]", "not an object of about, districts, words, streets and unidentified"),
        ('{"about": "", "streets": []}', "streets are not an object"),
        ('{"about": "", "districts": [], "streets": {}}', "districts are not an object"),
        ('{"about": "", "words": [], "streets": {}}', "words are not an object"),
        ('{"about": "", "streets": {}, "unidentified": []}', "unidentified are not an object"),
        (
            '{"about": "", "streets": {}, "more": 1}',
            "not an object of about, districts, words, streets and unidentified",
        ),
        ('{"about": "", "streets": {"Ա": {"why": "x"}, "Ա": {"why": "y"}}}', '"Ա" is there twice'),
    ],
)
def test_a_malformed_overrides_file_is_refused(tmp_path: Path, text: str, message: str) -> None:
    path = tmp_path / "overrides.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(streets.BuildError, match=message):
        streets.read_overrides(path)


@pytest.mark.parametrize(
    ("name", "fields", "message"),
    [
        ("Ա", 1, 'override "Ա": not an object'),
        ("Ա", {}, 'override "Ա": why is missing'),
        ("Ա", {"why": " "}, "why is missing"),
        ("Ա", {"why": "x", "wy": ""}, 'unknown field "wy"'),
        ("Aram", {"why": "x"}, "the name is not Armenian"),
        ("Ա  Բ", {"why": "x"}, "not a clean name"),
        ("Ա\x1b[2J", {"why": "x"}, r'"Ա\\x1b\[2J": not a clean name'),
        ("Ա\N{BRAILLE PATTERN BLANK}Բ", {"why": "x"}, "not a clean name"),
        ("\N{ARMENIAN SMALL LIGATURE ECH YIWN}" * 150, {"why": "x"}, "not a clean name"),
        ("Ա", {"why": "x", "name_ru": "Арама \N{HEBREW LETTER ALEF}"}, "not a clean name"),
        ("Ա", {"why": "x", "aliases": ["1-1"]}, '"1-1" is in no language'),
        ("Ա", {"why": "x", "slug": "A b"}, "slug is not"),
        ("Ա", {"why": "x", "slug": 5}, "slug is not"),
        ("Ա", {"why": "x", "name_en": "Арам"}, "name_en: not in the script"),
        ("Ա", {"why": "x", "name_ru": 5}, "name_ru: not a clean name"),
        ("Ա", {"why": "x", "merge": "Բ"}, "merge: not a list"),
        ("Ա", {"why": "x", "aliases": [""]}, "aliases: not a clean name"),
        ("Ա", {"why": "x", "districts": [13404218]}, "districts are not slugs of"),
        ("Ա", {"why": "x", "districts": [[]]}, "districts are not slugs of"),
        ("Ա", {"why": "x", "districts": ["centre"]}, "districts are not slugs of"),
        ("Ա", {"why": "x", "outside": ["centre"]}, "outside are not slugs of"),
        ("Ա", {"why": "x", "districts": ["avan"], "outside": ["avan"]}, "both in districts and in"),
        ("Ա", {"why": "x", "at_edge": ["centre"]}, "at_edge are not slugs of"),
        ("Ա", {"why": "x", "at_edge": ["avan"], "outside": ["avan"]}, "both in at_edge and in"),
        ("Ա", {"why": "x", "drop": "no"}, "drop is not true or false"),
    ],
)
def test_a_malformed_override_is_refused(
    tmp_path: Path, name: str, fields: object, message: str
) -> None:
    path = tmp_path / "overrides.json"
    path.write_text(json.dumps({"about": "", "streets": {name: fields}}), encoding="utf-8")
    with pytest.raises(streets.BuildError, match=message):
        streets.read_overrides(path)


@pytest.mark.parametrize(
    ("slug", "fields", "message"),
    [
        ("centre", {"why": "x"}, 'district override "centre": not the slug of a pinned'),
        ("kentron", [], 'district override "kentron": not an object'),
        ("kentron", {"name_en": "Centre"}, "why is missing"),
        ("kentron", {"why": "x", "slug": "centre"}, 'unknown field "slug"'),
        ("kentron", {"why": "x", "name_hy": "Kentron"}, "name_hy: not in the script"),
        ("kentron", {"why": "x", "name_ru": None}, "name_ru: not a clean name"),
    ],
)
def test_a_malformed_district_override_is_refused(
    tmp_path: Path, slug: str, fields: object, message: str
) -> None:
    path = tmp_path / "overrides.json"
    text = json.dumps({"about": "", "districts": {slug: fields}, "streets": {}})
    path.write_text(text, encoding="utf-8")
    with pytest.raises(streets.BuildError, match=message):
        streets.read_overrides(path)


@pytest.mark.parametrize(
    ("words", "message"),
    [
        ({"Nork": ["Norq"]}, 'word "Nork": not an object'),
        ({"Nork": {"for": ["Norq"]}}, "why is missing"),
        ({"Nork": {"why": "x", "for": "Norq"}}, "for: not a list"),
        ({"Nork": {"why": "x", "use": "Norq"}}, 'unknown field "use"'),
        ({"Nor Nork": {"why": "x"}}, '"Nor Nork" is not one word'),
        ({"Nork": {"why": "x", "for": ["Norq 1"]}}, '"Norq 1" is not one word'),
        ({"Nork": {"why": "x", "for": [1]}}, "for: not a list of words"),
        ({"Nork": {"why": "x", "for": [[]]}}, "for: not a list of words"),
        ({"A\N{CYRILLIC SMALL LETTER A}": {"why": "x"}}, "is not Russian or English like it"),
        ({"Nork": {"why": "x", "for": ["Норк"]}}, "is not Russian or English like it"),
        ({"Նորք": {"why": "x"}}, "is not Russian or English like it"),
        (
            {"Nork": {"why": "x", "for": ["Norq"]}, "Norc": {"why": "x", "for": ["Norq"]}},
            '"Norq" has another spelling too',
        ),
        (
            {"Nork": {"why": "x", "for": ["Norq"]}, "Norq": {"why": "x"}},
            '"Norq" has another spelling too',
        ),
    ],
)
def test_a_malformed_word_is_refused(tmp_path: Path, words: object, message: str) -> None:
    path = tmp_path / "overrides.json"
    path.write_text(json.dumps({"about": "", "words": words, "streets": {}}), encoding="utf-8")
    with pytest.raises(streets.BuildError, match=message):
        streets.read_overrides(path)


SEEN_AND_TRIED: Final = {"seen": "ENA, 2026-12-16", "tried": "OSM, the web"}


@pytest.mark.parametrize(
    ("name", "fields", "message"),
    [
        ("ԱԲ փող.", [], 'unidentified "ԱԲ փող.": not an object'),
        ("ԱԲ փող.", {"tried": "OSM"}, "seen is missing"),
        ("ԱԲ փող.", {"seen": "ENA", "tried": " "}, "tried is missing"),
        ("ԱԲ փող.", {**SEEN_AND_TRIED, "why": "x"}, 'unknown field "why"'),
        ("AB str.", SEEN_AND_TRIED, "the name is not Armenian"),
        ("ԱԲ\x1b[2J", SEEN_AND_TRIED, "not a clean name"),
    ],
)
def test_a_malformed_unidentified_name_is_refused(
    tmp_path: Path, name: str, fields: object, message: str
) -> None:
    path = tmp_path / "overrides.json"
    text = json.dumps({"about": "", "streets": {}, "unidentified": {name: fields}})
    path.write_text(text, encoding="utf-8")
    with pytest.raises(streets.BuildError, match=message):
        streets.read_overrides(path)


def test_unidentified_names_are_read_and_build_nothing(tmp_path: Path) -> None:
    path = tmp_path / "overrides.json"
    text = json.dumps({"about": "", "streets": {}, "unidentified": {"ԱԲ փող.": SEEN_AND_TRIED}})
    path.write_text(text, encoding="utf-8")
    overrides = streets.read_overrides(path)
    assert overrides.unidentified == (streets.Unidentified("ԱԲ փող.", **SEEN_AND_TRIED),)
    assert overrides.streets == ()


# --- Wording (the rules themselves: test_street_wording.py) --------------------------------------
def with_words(words: dict[str, str], *items: Any) -> Any:
    return streets.build(snapshot(*items), words=words)


def test_spellings_of_one_name_vote_together_once_worded() -> None:
    built = build(
        way(1, "Ավան 3-րդ փողոց", name_en="Avan 3nd street"),
        way(2, "Ավան 3-րդ փողոց", name_en="Avan 3-rd street"),
        way(3, "Ավան 3-րդ փողոց", name_en="Avann 3rd street"),
    )
    assert entry(built, "Ավան 3-րդ փողոց")["name_en"] == "Avan 3rd Street"
    assert list(built.streets) == ["avan-3rd-street"]


def test_words_replace_spellings_and_an_unused_one_is_listed() -> None:
    words = {"qanaqer": "Kanaker", "kanaker": "Kanaker", "norq": "Nork", "nork": "Nork"}
    built = with_words(words, way(1, "Քանաքեռ 1-ին փողոց", name_en="Qanaqer 1st street"))
    assert list(built.streets) == ["kanaker-1st-street"]
    assert reviewed(built, streets.STALE) == [("words", "norq")]


def test_a_spelling_replaced_by_a_districts_name_is_still_refused() -> None:
    """«Kentrn» passes the guard, what the words make of it must not."""
    built = with_words(
        {"kentrn": "Kentron", "kentron": "Kentron"}, way(1, "Նոր փողոց", name_en="Kentrn")
    )
    assert entry(built, "Նոր փողոց")["name_en"] is None
    assert reviewed(built, streets.SETTLEMENT) == [("way 1", "Kentrn")]


def test_a_name_too_long_once_written_out_is_left_out_and_listed() -> None:
    name = "ул. " * (osm.NAME_LENGTH // 4)
    built = build(way(1, "Նոր փողոց", name_ru=name.strip()))
    assert entry(built, "Նոր փողոց")["name_ru"] is None
    assert reviewed(built, osm.TOO_LONG) == [("way 1", name.strip())]


@pytest.mark.parametrize(
    ("own", "tag", "old"),
    [
        ("Arno Babajanian street", "en", "Arno Babajanian street"),  # as OSM has it
        ("Arno Babajanian street", "en", "Arno Babajanyan Street"),  # as the directory has it
        ("Qanaqer street", "en", "Qanaker street"),  # a third spelling of the words
        ("улица Сари Тах", "ru", "улица Сари Тах"),
    ],
)
def test_an_old_name_that_is_a_current_name_before_its_wording_is_left_out(
    own: str, tag: str, old: str
) -> None:
    """Regression (the security-auditor agent): entries were indexed by their reworded names
    only, so OSM's own spelling of one was free for another street, without a review line."""
    words = {"qanaqer": "Kanaker", "qanaker": "Kanaker", "kanaker": "Kanaker", "тах": "Таг"}
    built = with_words(
        words,
        way(1, "Առնո Բաբաջանյան փողոց", **{f"name_{tag}": own}),
        way(2, "Նոր փողոց", **{f"old_name_{tag}": old}),
    )
    assert not any(key.startswith("aliases") for key in entry(built, "Նոր փողոց"))
    assert [text for _, text in reviewed(built, streets.CLASH)] == [old]


def test_an_old_name_that_is_a_current_name_before_a_correction_by_hand_is_left_out() -> None:
    built = build(
        way(1, "Նար-Դոսի փողոց", name_ru="улица Нар-Дос"),
        way(2, "Նոր փողոց", old_name_ru="улица Нар-Дос"),
        overrides=[override("Նար-Դոսի փողոց", name_ru="улица Нар-Доса")],
    )
    assert "aliases_ru" not in entry(built, "Նոր փողոց")
    assert [text for _, text in reviewed(built, streets.CLASH)] == ["улица Нар-Дос"]


def test_an_old_name_that_the_words_make_a_district_is_left_out() -> None:
    built = with_words({"kentrn": "Kentron"}, way(1, "Նոր փողոց", old_name_en="Kentrn"))
    assert "aliases_en" not in entry(built, "Նոր փողոց")
    assert len(reviewed(built, streets.SETTLEMENT)) == 1


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("\N{LATIN SMALL LETTER J WITH CARON}ork street", osm.ODD),  # its capital is two characters
        ("Абовяна microdistrict", streets.WRONG_SCRIPT),  # "Block": mostly Cyrillic now
    ],
)
def test_a_reworded_name_passes_the_loaders_checks_again(name: str, reason: str) -> None:
    """Regression (the security-auditor agent)."""
    built = build(block(1, "Ա-9 թաղամաս", name_en=name))
    assert entry(built, "Ա-9 թաղամաս")["name_en"] is None
    assert reviewed(built, reason) == [("way 1", name)]


# --- The whole build -----------------------------------------------------------------------------
def test_a_name_too_long_with_its_type_word_is_left_out_and_listed() -> None:
    name = "Ա" * (osm.NAME_LENGTH - 3)
    built = build(block(1, name), way(2, name, name_en="Long"), place_address(name, 5))
    assert names(built) == [name]  # the road, which needs no type word
    assert reviewed(built, osm.TOO_LONG) == [("way 1", name), (f"district {HOME}", name)]


def test_names_of_type_words_or_initials_only_break_nothing() -> None:
    built = build(
        way(1, "Փողոց", name_en="One"),
        way(2, "Ա. Բ.", name_en="Two"),
        way(3, "Գ.", name_en="Three"),
        *(way(10 + i, f"Փողոց {c} փողոց", name_en=f"S{i}") for i, c in enumerate("ԱԲԳԴԵԶԷ")),
        street_address("Դ. փողոց", 9),
    )
    assert len(built.streets) == 10
    assert all(len(item.ref) < 200 for item in built.review)


@pytest.mark.timed
def test_many_invented_names_take_no_quadratic_time_or_memory() -> None:
    """Regression (the security-auditor agent): 2 000 address-only names took 15 s, and clash
    notes kept every entry they named."""
    letters = "ԱԲԳԴԶԼԿՄՆՊՍՎՏ"  # each with a Latin letter of its own
    invented = [
        street_address(f"{a}{b}{c} փողոց", 3) for a in letters for b in letters for c in letters
    ]
    same_key = [way(i, f"Ա Կ{'ի' * i} փողոց", name_en=f"S{i}") for i in range(1, 60)]
    started = time.perf_counter()
    built = build(*invented, *same_key, way(99, "Նոր փողոց", old_name="Ա Կ փողոց"))
    assert time.perf_counter() - started < 5
    assert len(built.streets) == len(invented) + len(same_key) + 1
    (clash,) = reviewed(built, streets.CLASH)
    assert clash[0].endswith(f"/ +{len(same_key) + 1 - streets.SHOWN} more")


def test_the_build_does_not_depend_on_the_order_of_the_elements() -> None:
    ways = [
        way(i, name, name_en=name_en, name_ru=name_ru, old_name=old)
        for i, (name, name_en, name_ru, old) in enumerate(
            [
                ("Սարի թաղի 5-րդ փողոց", "Sari Tagh 5th Street", "Сари Таг 5-я линия", "Հին փողոց"),
                ("Սարի Թաղի 5-րդ փողոց", "Sari Tag 5th street", "Сари Тах 5-я улица", "ՀԻՆ փողոց"),
                ("Արամի փողոց", "Aram street", "улица Арама", "Ա փողոց"),
                ("Արամի փողոց", "Arami street", "улица Арами", "Բ փողոց"),
                ("Աբովյան փողոց", "Abovyan street", "улица Абовяна", "Արամի փողոց"),
            ],
            1,
        )
    ]
    expected = build(*ways)
    for seed in range(10):
        shuffled = random.Random(seed).sample(ways, len(ways))  # noqa: S311
        assert build(*shuffled).streets == expected.streets


def test_the_review_list_puts_the_loaders_items_last() -> None:
    snap = snapshot(way(1, "Plain"), street_address("Մուշի փողոց", 1))
    spacing = osm.Review("way 9", osm.SPACING)
    built = streets.build(osm.Snapshot(STAMP, snap.city, snap.districts, (spacing,)))
    assert [item.reason for item in built.review] == [
        streets.NO_ARMENIAN,
        streets.ADDRESS_FEW,
        osm.SPACING,
    ]


# --- The command ---------------------------------------------------------------------------------
def raw_snapshot(*elements: dict[str, Any]) -> dict[str, Any]:
    """A snapshot as `fetch_streets.py` writes it, all elements in district HOME."""
    return {
        "city": {
            "relation": fetch_streets.CITY_RELATION,
            "tags": {"name": "Երևան"},
            "timestamp_osm_base": STAMP,
        },
        "districts": [
            {
                "relation": relation,
                "tags": {
                    "name": f"Շրջան {i}",
                    "name:ru": f"Район {i}",
                    "name:en": f"District {i}",
                },
                "timestamp_osm_base": STAMP,
                "elements": list(elements) if relation == HOME else [],
            }
            for i, relation in enumerate(IDS)
        ],
        "timestamp_osm_base": STAMP,
    }


def raw_way(ident: int, **tags: str) -> dict[str, Any]:
    return {
        "type": "way",
        "id": ident,
        "center": {"lat": 40.18, "lon": 44.51},
        "tags": {"highway": "residential", **tags},
    }


@pytest.fixture
def command(tmp_path: Path) -> Any:
    """Runs the command on files in a temporary folder; returns its exit code."""
    (tmp_path / "overrides.json").write_text('{"about": "", "streets": {}}', encoding="utf-8")

    def run(*elements: dict[str, Any], options: tuple[str, ...] = ()) -> int:
        snap = tmp_path / "snapshot.json"
        snap.write_text(json.dumps(raw_snapshot(*elements)), encoding="utf-8")
        paths = ["--snapshot", snap, "--overrides", tmp_path / "overrides.json"]
        return streets.main([*map(str, paths), "--out", str(tmp_path / "sub/out.json"), *options])

    return run


def test_the_command_writes_the_directory_and_prints_review_and_diff(
    command: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "sub" / "out.json"
    aram = raw_way(1, name="Արամի փողոց", **{"name:en": "Aram street", "name:ru": "улица Арама"})
    hostile = raw_way(2, name="Evil \x1b[2J")
    assert command(aram, hostile) == 0
    printed = capsys.readouterr().out
    lines = [line for line in printed.splitlines() if '"District ' not in line]
    assert lines == [
        f"OSM data of {STAMP}: 12 districts, 1 entries (1 streets, 0 blocks, 0 stations), 0"
        " aliases; without a Russian name 0, without an English one 0; 0 address"
        " values not Armenian, dropped",
        f"review list: 1 items (1 {osm.ODD})",
        f'  way 2: name: {osm.ODD}: "Evil \\x1b[2J"',
        "districts: 0 → 12 entries; 12 added, 0 removed, 0 changed",
        "directory: 0 → 1 entries; 1 added, 0 removed, 0 changed",
        '+ aram-street: districts=["kentron"], name_en="Aram Street", name_hy="Արամի փողոց",'
        ' name_ru="улица Арама"',
        f"written: {out}",
    ]
    body = out.read_bytes()
    assert b"\r" not in body
    written = json.loads(body)
    assert written["osm_timestamp"] == STAMP
    assert written["attribution"] == "© OpenStreetMap contributors"
    assert written["streets"] == {
        "aram-street": {
            "name_hy": "Արամի փողոց",
            "name_ru": "улица Арама",
            "name_en": "Aram Street",
            "districts": [KENTRON],
        }
    }
    assert command(aram) == 0
    assert "1 → 1 entries; 0 added, 0 removed, 0 changed" in capsys.readouterr().out
    assert out.read_bytes() == body


def test_a_rebuild_keeps_the_committed_slugs_and_shows_the_change(
    command: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command(raw_way(1, name="Արամի փողոց", **{"name:en": "Aram street"})) == 0
    capsys.readouterr()
    assert command(raw_way(1, name="Արամի փողոց", **{"name:en": "Pwned street"})) == 0
    assert '~ aram-street: name_en: "Aram Street" → "Pwned Street"' in capsys.readouterr().out


def test_the_command_writes_the_districts_and_shows_a_renamed_one(
    command: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    by_hand = {"kentron": {"why": "a test", "name_en": "Kentron"}}
    overrides = {"about": "", "districts": by_hand, "streets": {}}
    assert command(raw_way(1, name="Արամի փողոց")) == 0
    assert "districts: 0 → 12 entries; 12 added" in capsys.readouterr().out
    (tmp_path / "overrides.json").write_text(json.dumps(overrides), encoding="utf-8")
    assert command(raw_way(1, name="Արամի փողոց")) == 0
    number = IDS.index(HOME)
    printed = capsys.readouterr().out
    assert "districts: 12 → 12 entries; 0 added, 0 removed, 1 changed" in printed
    assert f'~ kentron: name_en: "District {number}" → "Kentron"' in printed
    written = json.loads((tmp_path / "sub" / "out.json").read_text(encoding="utf-8"))
    assert len(written["districts"]) == 12
    assert written["districts"]["kentron"]["name_en"] == "Kentron"


def test_a_dry_run_writes_nothing(
    command: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command(raw_way(1, name="Արամի փողոց"), options=("--dry-run",)) == 0
    assert "written" not in capsys.readouterr().out
    assert not (tmp_path / "sub").exists()


@pytest.mark.parametrize(
    ("file", "text", "message"),
    [
        ("snapshot.json", None, "error: cannot read"),
        ("overrides.json", "{", "is not JSON"),
        ("sub/out.json", "[]", "not an object"),
        ("sub/out.json", "{}", "streets are not an object"),
        ("sub/out.json", '{"districts": 1, "streets": {}}', "districts are not an object"),
        ("sub/out.json", '{"districts": {"a": {}}, "streets": {}}', "is not an entry under its"),
        ("sub/out.json", '{"streets": {"A b": {"name_hy": "Ա"}}}', "is not an entry under its"),
        ("sub/out.json", '{"streets": {"a-b": {"name_hy": 1}}}', "is not an entry under its slug"),
    ],
)
def test_the_command_reports_a_bad_file_and_leaves_the_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], file: str, text: str | None, message: str
) -> None:
    (tmp_path / "sub").mkdir()
    good = {
        "snapshot.json": json.dumps(raw_snapshot(raw_way(1, name="Արամի փողոց"))),
        "overrides.json": '{"about": "", "streets": {}}',
    }
    for name, body in {**good, file: text}.items():
        if body is not None:
            (tmp_path / name).write_text(body, encoding="utf-8")
    out = tmp_path / "sub/out.json"
    paths = [
        "--snapshot",
        "snapshot.json",
        "--overrides",
        "overrides.json",
        "--out",
        "sub/out.json",
    ]
    argv = [p if p.startswith("--") else str(tmp_path / p) for p in paths]
    assert streets.main(argv) == 1
    captured = capsys.readouterr()
    assert (captured.out, message in captured.err) == ("", True)
    assert out.exists() == (file == "sub/out.json")
    if out.exists():
        assert out.read_text(encoding="utf-8") == text


# --- The committed directory ---------------------------------------------------------------------
@pytest.fixture(scope="module")
def directory() -> dict[str, Any]:
    """Read from the installed package, as the seed will (LUY-016)."""
    path = files("luyska.addresses") / "data" / "yerevan_streets.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def by_name(directory: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {entry["name_hy"]: entry for entry in directory["streets"].values()}


def test_the_directory_states_its_source_and_licence(directory: dict[str, Any]) -> None:
    assert {key: directory[key] for key in streets.HEAD} == streets.HEAD
    assert fetch_streets.TIMESTAMP.fullmatch(directory["osm_timestamp"])
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    licence = readme.partition("## License")[2]
    assert "ODbL" in licence
    assert "© OpenStreetMap contributors" in licence


def test_every_entry_can_be_stored(directory: dict[str, Any]) -> None:
    fields = {"name_hy", "name_ru", "name_en", "districts"}
    norms = set()
    for slug, entry in directory["streets"].items():
        assert SLUG.fullmatch(slug), slug
        assert len(slug) <= SLUG_LENGTH, slug
        assert fields <= entry.keys() <= fields | {"aliases_hy", "aliases_ru", "aliases_en"}, slug
        assert entry["districts"], slug
        columns = name_columns(**{key: entry[key] for key in ("name_hy", "name_ru", "name_en")})
        assert {key: columns[key] for key in entry.keys() & columns.keys()} == {
            key: entry[key] for key in entry.keys() & columns.keys()
        }, slug
        norms.add(columns["norm_hy"])
        for language in ("hy", "ru", "en"):
            found = [entry[f"name_{language}"], *entry.get(f"aliases_{language}", ())]
            assert all(osm.language_of(name) == language for name in found if name), slug
            stored = [normalize_name(name) for name in found if name]
            assert len(set(stored)) == len(stored), slug
    assert len(norms) == len(directory["streets"])


# Relation id, slug, names: written out, so that no wrong pair in `DISTRICT_SLUGS` passes.
THE_DISTRICTS = [
    (13404299, "ajapnyak", "Աջափնյակ", "Аджапняк", "Ajapnyak"),
    (13404297, "arabkir", "Արաբկիր", "Арабкир", "Arabkir"),
    (13404250, "avan", "Ավան", "Аван", "Avan"),
    (13404298, "davtashen", "Դավթաշեն", "Давташен", "Davtashen"),
    (13404216, "erebuni", "Էրեբունի", "Эребуни", "Erebuni"),
    (13404296, "kanaker-zeytun", "Քանաքեռ-Զեյթուն", "Канакер-Зейтун", "Kanaker-Zeytun"),
    (13404218, "kentron", "Կենտրոն", "Кентрон", "Kentron"),
    (13404219, "malatia-sebastia", "Մալաթիա-Սեբաստիա", "Малатия-Себастия", "Malatia-Sebastia"),
    (13404220, "nor-nork", "Նոր Նորք", "Нор Норк", "Nor Nork"),
    (13404217, "nork-marash", "Նորք-Մարաշ", "Норк-Мараш", "Nork-Marash"),
    (13404214, "nubarashen", "Նուբարաշեն", "Нубарашен", "Nubarashen"),
    (13404215, "shengavit", "Շենգավիթ", "Шенгавит", "Shengavit"),
]


def test_the_directory_has_the_12_districts(directory: dict[str, Any]) -> None:
    """Their slugs are in URLs and the seed updates by them: they never change (D-043)."""
    assert {relation: slug for relation, slug, *_ in THE_DISTRICTS} == fetch_streets.DISTRICT_SLUGS
    assert list(directory["districts"].items()) == [
        (slug, {"name_hy": name_hy, "name_ru": name_ru, "name_en": name_en})
        for _, slug, name_hy, name_ru, name_en in THE_DISTRICTS
    ]
    for slug, entry in directory["districts"].items():
        columns = name_columns(**entry)
        assert {key: columns[key] for key in entry} == entry, slug


def test_every_link_joins_a_street_and_a_district_of_the_city(directory: dict[str, Any]) -> None:
    """The file is one city's: a link to a slug outside its `districts` would leave it."""
    linked = set()
    for slug, entry in directory["streets"].items():
        assert entry["districts"] == sorted(set(entry["districts"])), slug
        linked.update(entry["districts"])
    assert linked == directory["districts"].keys()
    for slug, districts in {
        "marshal-baghramyan-avenue": ["arabkir", "kentron"],
        "nor-nork-1st-block": ["nor-nork"],
        "nork-15th-street": ["nork-marash"],
    }.items():
        assert directory["streets"][slug]["districts"] == districts


def test_no_alias_is_the_current_name_of_another_entry(directory: dict[str, Any]) -> None:
    """Except those marked `former`: the matcher returns both streets for them (D-046), and the
    announced district chooses (ENA's name for Avan's Varuzhan block, D-061)."""
    former = {name for item in streets.read_overrides().streets for name in item.former}
    assert former == {
        "Դանիել Վարուժանի փողոց",  # D-061
        "Նորքի փողոց 1-ին նրբանցք",  # Հ. Ադամյան was it until 2026-11-17 (D-062)
        "Հովհաննիսյան փողոց",  # Աշոտ Հովհաննիսյան in Nor Nork, another in Shengavit (D-067)
        "Նորագավիթ 13-րդ փողոց 1-ին նրբանցք",  # OSM's lane, the 15th street since 2026 (D-072)
        "Վերին Անտառային փողոց",  # divided into seven streets, 2020 to 2024 (D-077)
        "Սայաթ-Նովայի պողոտա փակուղի",  # Aygestan's 2nd street in OSM (D-077)
        "Նորքի 2-րդ փողոց 2-րդ նրբանցք",  # OSM's Թերեզա Միրզոյան (D-077)
        "Հրազդան փողոց",  # OSM's name of Քասախի in the Vahagni block (D-081)
        "Ձորափի փողոց",  # most of it Հնդկաստանի since 2017-11-29 (D-081)
        "Շահամիրյանների փողոց",  # Հրանտ Վարդանյան was it until 2021-06-22 (D-081)
    }
    current: defaultdict[tuple[str, Any], set[str]] = defaultdict(set)
    for slug, entry in directory["streets"].items():
        for key in ("name_hy", "name_ru", "name_en"):
            if entry[key]:
                current[street_key(entry[key])[:2]].add(slug)
    for slug, entry in directory["streets"].items():
        for key in ("aliases_hy", "aliases_ru", "aliases_en"):
            for alias in entry.get(key, ()):
                owners = current[street_key(alias)[:2]]
                assert alias in former or not owners or slug in owners, (slug, alias)
                assert alias not in former or owners - {slug}, (slug, alias)


def test_the_directory_holds_the_cases_the_rules_came_from(
    directory: dict[str, Any], by_name: dict[str, dict[str, Any]]
) -> None:
    assert len(by_name) > 1300
    types = [street_key(name).type for name in by_name]
    assert types.count(StreetType.STATION) == 10
    assert types.count(StreetType.BLOCK) > 80
    assert "Ամիրյան փողոց" not in by_name  # renamed as a whole: merged (D-069)
    assert by_name["Պապ Թագավորի փողոց"]["aliases_hy"] == ["Ամիրյան փողոց", "Արսեն Ամիրյան փողոց"]
    assert by_name["Պապ Թագավորի փողոց"]["aliases_ru"] == ["улица Амиряна"]
    # One street since D-081, `former` before.
    assert "Ներքին Շենգավիթ 9-րդ փողոց" not in by_name
    assert "Ներքին Շենգավիթ 9-րդ փողոց" in by_name["Շահամիրյանների փողոց"]["aliases_hy"]
    lane = by_name["Մելիք Մելիքյան փողոց նրբանցք"]
    assert lane["aliases_hy"] == ["Մելիք Մելիքյան նրբանցք"]
    assert {"Սուվորովի փողոց", "Սուվորովի նրբանցք"} <= by_name.keys()
    assert by_name["Սարգիս Բաղդասարյան փողոց"]["aliases_hy"] == ["Նորքի 9-րդ փողոց"]
    assert "Լենինականի փողոց" in by_name["Սեբաստիայի փողոց"]["aliases_hy"]
    assert "Լենինգրադյան փողոց" in by_name["Քըրք Քըրքորյանի փողոց"]["aliases_hy"]
    assert directory["streets"]["marshal-baghramyan-avenue"]["name_hy"] == "Մարշալ Բաղրամյան պողոտա"


def test_a_series_writes_its_place_one_way_in_russian(directory: dict[str, Any]) -> None:
    """LUY-133, LUY-154, D-075, D-079: in all streets and lanes of a place. A place found here has
    come with a fetch: it joins `_RU_PLACES` in `street_wording.py`. Two people of one surname are
    no place («Есаян» is a woman's, «Есаяна» a man's): leave such a pair out here instead."""
    names = [entry["name_ru"] for entry in directory["streets"].values()]
    of_a_place = re.compile(r"(?:.* )?(?:улиц[аы]|проспекта?|переулок|тупик) (\D+)")
    forms: defaultdict[str, defaultdict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for name in names:
        if match := of_a_place.fullmatch(name):
            forms[re.sub(r"[аяыи]\b", "", match[1])][match[1]].append(name)
    assert {place: dict(found) for place, found in forms.items() if len(found) > 1} == {}
    streets_of = {form: len(found) for place in forms.values() for form, found in place.items()}
    for place in ("Норк", "Неркин Чарбах", "Норагавит", "Нор Ареш", "Неркин Шенгавит", "Джрашен"):
        assert streets_of[place] >= 5, place
    for place in ("Мушавана", "Ахтанака", "Харберда", "Вардашена"):
        assert streets_of[place] >= 10, place


def test_the_directory_was_built_with_the_committed_overrides(
    directory: dict[str, Any], by_name: dict[str, dict[str, Any]]
) -> None:
    """The raw snapshot is not in the repository, so CI cannot rebuild the file; an edited
    override without a rebuild must not pass, though."""
    overrides = streets.read_overrides()
    for relation, names in overrides.districts.items():
        district = directory["districts"][fetch_streets.DISTRICT_SLUGS[relation]]
        assert {f"name_{language}": name for language, name in names.items()}.items() <= (
            district.items()
        )
    for item in overrides.streets:
        if item.drop:
            assert item.name not in by_name
            continue
        entry = by_name[item.name]
        for language, name in item.names.items():
            assert entry[f"name_{language}"] == name
        if item.slug:
            assert directory["streets"][item.slug] is entry
        aliases = {a for key, found in entry.items() if key.startswith("aliases") for a in found}
        assert {*item.merge, *item.aliases, *item.former} <= aliases, item.name
        linked = {fetch_streets.DISTRICT_SLUGS[district] for district in item.districts}
        assert linked <= set(entry["districts"])
        outside = {fetch_streets.DISTRICT_SLUGS[district] for district in item.outside}
        assert outside.isdisjoint(entry["districts"]), item.name
        at_edge = {fetch_streets.DISTRICT_SLUGS[district] for district in item.at_edge}
        assert at_edge <= set(entry["districts"]), item.name
