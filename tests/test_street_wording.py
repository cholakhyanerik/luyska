"""One wording for English and Russian street names (LUY-128, D-044): `scripts/street_wording.py`
on single names, and the committed directory as a whole."""

import json
import random
import re
import time
from collections import defaultdict
from importlib.resources import files
from typing import Any

import pytest
from test_build_streets import osm, streets, wording

from luyska.addresses.normalize import normalize_name, street_key
from luyska.languages import Language

STREET = "Արամի փողոց"
WORDS = {
    "qanaqer": "Kanaker", "kanaker": "Kanaker", "tag": "Tagh", "tagh": "Tagh",
    "kerkorian": "Kerkorian", "тах": "Таг", "таг": "Таг",
}  # fmt: skip


def worded(name: str, language: Language, name_hy: str = STREET) -> str:
    result = wording.worded(name, name_hy, language, WORDS)
    assert wording.worded(result, name_hy, language, WORDS) == result, "not a fixed point"
    return result


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Aram street", "Aram Street"),
        ("Amiryan Street", "Amiryan Street"),
        ("professor Mkrtchyan Street", "Professor Mkrtchyan Street"),
        ("Grigor and Sargis Gurzadyan street", "Grigor and Sargis Gurzadyan Street"),
        ("road to the Park", "Road to the Park"),
        ("Koryun street 1st deadlock", "Koryun Street 1st Dead End"),
        ("Mirakyan deadstreet", "Mirakyan Dead End"),
        ("Mirakyan deadend", "Mirakyan Dead End"),
        ("Tumanyan 2-nd cul-de-sac", "Tumanyan 2nd Dead End"),
        ("Aram street dead end", "Aram Street Dead End"),
        ("Taronts backstreet", "Taronts Lane"),
        ("Tumanyan 2nd Pass", "Tumanyan 2nd Passage"),
        ("St. Abgar street", "St. Abgar Street"),
        ("Aram st.", "Aram Street"),
        ("Nerkin Charbakh 12th street 3nd lane", "Nerkin Charbakh 12th Street 3rd Lane"),
        ("Mushavan 3th street", "Mushavan 3rd Street"),
        ("Haghtanak 11-st street", "Haghtanak 11th Street"),
        ("Haghtanak 112nd street", "Haghtanak 112th Street"),
        ("Haghtanak 121th street", "Haghtanak 121st Street"),
        ("Vardashen 10-th street", "Vardashen 10th Street"),
        ("Vardashen 5/1 street", "Vardashen 5/1 Street"),
        ("Sari Tagh 11 street", "Sari Tagh 11th Street"),
        ("Sari Tagh 19A street", "Sari Tagh 19A Street"),
        ("1st street", "1st Street"),
        ("10th street Kharberd", "Kharberd 10th Street"),
        ("Ajapnyak street Kharberd", "Ajapnyak Street Kharberd"),
        ("North - South highway", "North-South Highway"),
        ("Qanaqer 5th street", "Kanaker 5th Street"),
        ("sari tag 30th street", "Sari Tagh 30th Street"),
        ("30th street of Kharberd", "Kharberd 30th Street"),
        ("1st street dead end", "1st Street Dead End"),
        ("1st street lane", "1st Street Lane"),
        ("Koryun st. 2nd lane", "Koryun Street 2nd Lane"),
        ("Koryun street, 2nd lane", "Koryun Street 2nd Lane"),
    ],
)
def test_english(name: str, expected: str) -> None:
    assert worded(name, Language.EN) == expected


@pytest.mark.parametrize(
    ("name", "name_hy", "expected"),
    [
        ("Arno Babajanian street", "Առնո Բաբաջանյան փողոց", "Arno Babajanyan Street"),
        ("Abelian street", "ԱԲԵԼՅԱՆԻ փողոց", "Abelyan Street"),
        ("Rubiniants street", "Ռուբինյանց փողոց", "Rubinyants Street"),
        ("Kirk Kerkorian street", "Քըրք Քըրքորյանի փողոց", "Kirk Kerkorian Street"),  # kept
        ("kerkorian street", "Քըրքորյան փողոց", "Kerkorian Street"),
        ("Italian street", "Իտալական փողոց", "Italian Street"),  # an English word
    ],
)
def test_english_surnames_end_in_yan(name: str, name_hy: str, expected: str) -> None:
    assert worded(name, Language.EN, name_hy) == expected


@pytest.mark.parametrize(
    ("name", "name_hy", "expected"),
    [
        ("Bryusov taghamas", "Բրյուսով թաղամաս", "Bryusov Block"),
        ("15th district", "15-րդ թաղամաս", "15th Block"),
        ("Nor Nork 8th massive", "Նոր Նորքի 8-րդ զանգված", "Nor Nork 8th Block"),
        ("Nor Nork Block 2", "Նոր Նորքի 2-րդ զանգված", "Nor Nork 2nd Block"),
        ("microdistrict G-1", "Գ-1 թաղամաս", "G-1 Block"),
        ("Dzor 1 district", "Ձոր 1 թաղամաս", "Dzor 1 Block"),
        ("B-1 block", "Բ-1 թաղամաս", "B-1 Block"),
        ("B-1 microdistrict", "Բ-1 միկրոշրջան", "B-1 Microdistrict"),  # another place
        ("B-1 block", "Բ-1 ՄԻԿՐՈՇՐՋԱՆ", "B-1 Microdistrict"),
    ],
)
def test_english_blocks_follow_the_armenian_word(name: str, name_hy: str, expected: str) -> None:
    assert worded(name, Language.EN, name_hy) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Улица Баграмяна", "улица Баграмяна"),
        ("Проспект Маршала Баграмяна", "проспект Маршала Баграмяна"),
        ("Северный проспект", "Северный проспект"),
        ("10-ая улица Ахтанака", "10-я улица Ахтанака"),
        ("1-ый переулок 12-ой улицы Ахтанака", "1-й переулок 12-й улицы Ахтанака"),
        ("1-й переулок 12-и улицы Канакера", "1-й переулок 12-й улицы Канакер"),
        ("5/1-ая улица Вардашена", "5/1-я улица Вардашена"),
        ("1-я ул. Давида Бека", "1-я улица Давида Бека"),
        ("переулок ул.Сасунци Давид", "переулок улицы Сасунци Давид"),
        ("пер. ул. Маршала Бабаджаняна", "переулок улицы Маршала Бабаджаняна"),
        ("1-й пер\N{ONE DOT LEADER} улицы Софиа", "1-й переулок улицы Софиа"),
        ("ул. Маршала Худякова 3-й переулок", "3-й переулок улицы Маршала Худякова"),
        ("переулок просп. Азатутян", "переулок проспекта Азатутян"),
        ("4-й переулок на улице Кореацу", "4-й переулок улицы Кореацу"),
        ("тупик 11-й улица Айгестан", "тупик 11-й улицы Айгестан"),
        ("Аван 10-я улица", "10-я улица Аван"),
        ("Сари Таг 19а-я улица", "19а-я улица Сари Таг"),
        ("Аван 4-я улица 1-й переулок", "1-й переулок 4-й улицы Аван"),
        ("1-й переулок Сари Таг 28-я улица", "1-й переулок 28-й улицы Сари Таг"),
        ("переулок Сари Тах 7-я улица", "переулок 7-й улицы Сари Таг"),
        ("ул. Аван 2-й пер.", "2-й переулок улицы Аван"),
        ("Абовяна ул.", "улица Абовяна"),
        ("1-й проспект Комитаса", "1-й проспект Комитаса"),
        ("проспект Комитаса 2-й переулок", "2-й переулок проспекта Комитаса"),
        ("пр-т Комитаса", "проспект Комитаса"),
        ("улица Баграмяна, 2-й тупик", "2-й тупик улицы Баграмяна"),
        ("14-я улица Шаумян тупик", "тупик 14-й улицы Шаумян"),
        ("тупик 1-я улица", "тупик 1-й улицы"),
        ("Абовяна переулок", "переулок Абовяна"),
        ("Туманян 2-й тупик", "2-й тупик Туманян"),
        ("квартал Силикян 13-я улица", "13-я улица квартала Силикян"),
        ("Сари Таг 11-я линия", "11-я линия Сари Таг"),
        ("Сари Таг 5-я и 6-я линия", "5-я и 6-я линии Сари Таг"),
        ("Железнодорожная улица", "Железнодорожная улица"),
        ("Аштаракское шоссе", "Аштаракское шоссе"),
        ("улица 9 Мая", "улица 9 Мая"),
        ("станция метро Площадь Республики", "станция метро Площадь Республики"),
        ("шоссе Арташат - Севан", "шоссе Арташат-Севан"),
        ("Аван - 12-ой пер. -", "12-й переулок Аван"),  # moved again on a second pass
        ("Новый - - тупик", "Новый тупик"),
        ("улица - Аван тупик", "тупик улица-Аван"),
    ],
)
def test_russian(name: str, expected: str) -> None:
    assert worded(name, Language.RU) == expected


@pytest.mark.parametrize(
    ("name", "name_hy", "expected"),
    [
        ("Муш микрорайон", "Մուշ թաղամաս", "квартал Муш"),
        ("микрорайон Г-1", "Գ-1 թաղամաս", "квартал Г-1"),
        ("микрорайон Б-1", "Բ-1 միկրոշրջան", "микрорайон Б-1"),
        ("Араратян 1-й массив", "Արարատյան 1-ին զանգված", "1-й массив Араратян"),
        ("15-й квартал", "15-րդ թաղամաս", "15-й квартал"),
        ("Аван-Ариндж,1-й микрорайон", "Ավան-Առինջ 1-ին միկրոշրջան", "1-й микрорайон Аван-Ариндж"),
        ("мкр. Норашен", "Նորաշեն թաղամաս", "квартал Норашен"),
        ("кварт. Муш", "Մուշ թաղամաս", "квартал Муш"),
        ("В-3 микрорайон", "Վ-3 թաղամաս", "квартал В-3"),
        ("Ной микрорайон", "Նոյ թաղամաս", "квартал Ной"),
        ("Новый квартал", "Նոր թաղամաս", "Новый квартал"),
        ("Эребунский жилой массив", "Էրեբունու բնակելի զանգված", "Эребунский жилой массив"),
        ("5-я улица микрорайона Арцах", "Արցախի թաղամասի 5-րդ փողոց", "5-я улица квартала Арцах"),
    ],
)
def test_russian_blocks_follow_the_armenian_word(name: str, name_hy: str, expected: str) -> None:
    assert worded(name, Language.RU, name_hy) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("10-я улица Норагавита", "10-я улица Норагавит"),
        ("Норагавита 6-я улица 2-й тупик", "2-й тупик 6-й улицы Норагавит"),
        ("переулок ул. Норагавита", "переулок улицы Норагавит"),
        ("2-я улица Мушаван", "2-я улица Мушавана"),  # nearly all of the series is declined
        ("2-й переулок проспекта Арцах", "2-й переулок проспекта Арцаха"),  # as the avenue
        ("Айгедзор 1-й переулок", "1-й переулок Айгедзора"),
        ("3-я улица Норка", "3-я улица Норк"),
        # Another place, or a phrase that keeps its case.
        ("1-я улица Верин Шенгавит", "1-я улица Верин Шенгавит"),
        ("2-я улица 8-го массива Нор Норка", "2-я улица 8-го массива Нор Норка"),
        ("проезд Старого и Нового Норка", "проезд Старого и Нового Норка"),
        ("шоссе Чарбаха", "шоссе Чарбаха"),
        ("5-я улица квартала Арцах", "5-я улица квартала Арцах"),
        ("квартал Мушаван", "квартал Мушаван"),
        ("улица Арцаханеров", "улица Арцаханеров"),
        ("улица Норка Иванова", "улица Норка Иванова"),
    ],
)
def test_a_place_has_one_form_in_its_streets_and_lanes(name: str, expected: str) -> None:
    """LUY-154, D-079."""
    assert worded(name, Language.RU) == expected


def test_armenian_names_are_left_alone() -> None:
    assert worded("Քանաքեռ  6 փողոց", Language.HY) == "Քանաքեռ  6 փողոց"


PIECES = {
    Language.RU: "ул. улица Улица улицы на пер. переулок тупик проезд пр. пр-т проспект 1-й 2-я"
    " 12-ой 3-ая 5 19а-я , и Аван Тах Абовяна Новый Северный квартал мкр. массив линия линии"
    " площадь шоссе мост метро станция проспекта Норка Нор Ареша Арцах Мушаван -",
    Language.EN: "street Street st. St. lane dead end deadlock block Block district 1st 3nd 5"
    " 12-th of the and Kharberd Italian Kerkorian tag Abelian , Line Road metro station cul de"
    " sac Avenue -",
}


@pytest.mark.parametrize("language", [Language.RU, Language.EN])
def test_any_worded_name_is_a_fixed_point(language: Language) -> None:
    """`worded()` (above) checks it; a name that moves on a second pass fails the test of the
    directory only after a build has given it a slug."""
    chance = random.Random(128)  # noqa: S311
    pieces = PIECES[language].split()
    for _ in range(5_000):
        name = " ".join(chance.choices(pieces, k=chance.randint(1, 6)))
        worded(name, language, chance.choice([STREET, "Աբելյան թաղամաս", "Բ-1 միկրոշրջան"]))


@pytest.mark.timed
@pytest.mark.parametrize("language", [Language.RU, Language.EN])
@pytest.mark.parametrize(
    "piece",
    [
        "a",
        "/",
        "-",
        "Ab ",
        "1st ",
        "1-я улица ",
        "улица ",
        "Block ",
        "ул. ",
        " - ",
        "переулок ",
        "dead ",
    ],
)
def test_wording_takes_linear_time(piece: str, language: Language) -> None:
    """OSM text is untrusted; the loader lets 200 characters through, this reads far more."""
    started = time.perf_counter()
    wording.worded(piece * (20_000 // len(piece)), STREET, language, WORDS)
    assert time.perf_counter() - started < 1


# --- The committed directory ---------------------------------------------------------------------
@pytest.fixture(scope="module")
def directory() -> dict[str, dict[str, Any]]:
    path = files("luyska.addresses") / "data" / "yerevan_streets.json"
    return json.loads(path.read_text(encoding="utf-8"))["streets"]


def test_every_name_is_there_and_in_the_directorys_wording(
    directory: dict[str, dict[str, Any]],
) -> None:
    """Names set by hand included; a name of a new entry is written by hand when OSM has none."""
    words = streets.read_overrides().words
    for slug, entry in directory.items():
        for language in (Language.RU, Language.EN):
            name = entry[f"name_{language}"]
            assert name, (slug, language)
            assert wording.worded(name, entry["name_hy"], language, words) == name, slug


def test_one_word_per_type_in_one_case(directory: dict[str, dict[str, Any]]) -> None:
    forms: defaultdict[Any, set[str]] = defaultdict(set)
    for entry in directory.values():
        assert not re.search(r"\b(ул|пер|пр|просп|туп|пл|мкр|кварт)\.|пр-т", entry["name_ru"]), (
            entry["name_ru"]
        )
        key = street_key(entry["name_en"])
        if key.type is not None and key.type is not streets.StreetType.STATION:
            found = entry["name_en"].replace("Dead End", "Dead-End").replace("St. ", "").split()
            forms[key.type].update(w for w in found if street_key(f"Aram {w}").type is key.type)
    assert {str(kind): sorted(found) for kind, found in forms.items()} == {
        "street": ["Street"],
        "avenue": ["Avenue"],
        "lane": ["Lane"],
        "dead-end": ["Dead-End"],
        "highway": ["Highway", "Road"],
        "square": ["Square"],
        "alley": ["Alley"],
        "bridge": ["Bridge"],
        "passage": ["Passage"],
        "row": ["Line", "Lines"],
        "block": ["Block", "Microdistrict"],
    }


def test_the_type_is_the_same_in_every_language(directory: dict[str, dict[str, Any]]) -> None:
    differ = {
        slug
        for slug, entry in directory.items()
        if len({street_key(entry[f"name_{language}"]).type for language in Language}) > 1
    }
    assert differ == {  # «жилой комплекс», «նեղային»: no type words
        "luyser-residential-block",
        "veratsnund-residential-block",
        "silachi-777-side-street",
    }


def test_one_romanisation_per_name(directory: dict[str, dict[str, Any]]) -> None:
    """Slugs are public from here on, so the spelling they were made from must be right: a
    street, its numbered siblings and its lanes are spelt alike (regression: one of the eight
    «Երկաթուղայինների» streets was not)."""

    def without_numbers(name: str) -> tuple[str, Any]:
        key = street_key(name)
        return " ".join(w for w in key.key.split() if not w[0].isdigit()), key.type

    spelt: defaultdict[Any, set[str]] = defaultdict(set)
    names = {entry["name_hy"]: entry["name_en"] for entry in directory.values()}
    for name_hy, name_en in names.items():
        spelt[without_numbers(name_hy)].add(without_numbers(name_en)[0])
        street, _, rest = name_hy.partition(" փողոց ")
        if rest and (owner := names.get(f"{street} փողոց")):
            assert name_en.startswith(owner), (owner, name_en)
    several = {key[0]: found for key, found in spelt.items() if key[0] and len(found) > 1}
    assert several == {}
    assert not [n for n in names.values() if re.search("[Qq](?!u)", n)], "«ք» is k"
    assert {slug: osm.slugify(directory[slug]["name_en"]) for slug in SLUGS} == {
        slug: slug for slug in SLUGS
    }


SLUGS = {
    "kanaker-5th-street",
    "kharberd-10th-street",
    "nor-nork-1st-block",
    "b-1-block",
    "b-1-microdistrict",
    "koryun-street-dead-end",
    "march-8th-street",
}


def test_different_places_keep_different_names(directory: dict[str, dict[str, Any]]) -> None:
    for language in Language:
        norms = [normalize_name(entry[f"name_{language}"]) for entry in directory.values()]
        assert len(set(norms)) == len(norms), language
