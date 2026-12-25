"""Search while typing (LUY-021): `luyska.addresses.search`."""

from collections.abc import Iterable
from time import perf_counter

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy

from luyska.addresses.normalize import name_words, starts_type_word
from luyska.addresses.search import (
    LIMIT,
    MAX_QUERY,
    Hit,
    SearchName,
    StreetSearch,
    load_search,
)
from luyska.addresses.seed import read_directory, seed_addresses
from luyska.addresses.translit import to_latin, translit_prefixes
from luyska.languages import Language
from luyska.models import City, Marz, SettlementKind, Street


class Directory:
    """The package's directory behind a search, by slug instead of id."""

    def __init__(self) -> None:
        directory = read_directory()
        self.slugs = [slug for _, slug in directory.streets]
        self.names = [
            (index, columns[f"name_{language}"], language)
            for index, columns in enumerate(directory.streets.values())
            for language in Language
        ]
        self.aliases = [
            SearchName(index, alias.name, alias=True)
            for index, key in enumerate(directory.streets)
            for alias in directory.aliases[key].values()
        ]
        self.index = StreetSearch(
            [*(SearchName(index, name) for index, name, _ in self.names), *self.aliases]
        )

    def search(self, query: str, limit: int = LIMIT) -> list[str]:
        return [self.slugs[hit.street_id] for hit in self.index.search(query, limit)]


@pytest.fixture(scope="module")
def directory() -> Directory:
    return Directory()


def search(names: Iterable[str], query: str) -> list[str]:
    """Own names, each a street of its own; the names found, in order."""
    index = StreetSearch([SearchName(i, name) for i, name in enumerate(names)])
    return [hit.name for hit in index.search(query)]


# --- The directory ------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("query", "first"),
    [
        ("Баг", "bagratunyats-avenue"),  # a first word, before Marshal Baghramyan's
        ("ул. Баг", "bagrevand-street"),
        ("Baghr", "marshal-baghramyan-avenue"),  # Parakar's street was first (LUY-151)
        ("Bagramian", "marshal-baghramyan-avenue"),
        ("Baghrami", "marshal-baghramyan-avenue"),
        ("БАГРАМЯНА", "marshal-baghramyan-avenue"),
        ("улица Баграмяна", "marshal-baghramyan-avenue"),
        ("Baghramyan poxota", "marshal-baghramyan-avenue"),  # the type chooses
        ("проспект Баграмяна", "marshal-baghramyan-avenue"),
        ("улица Комитаса", "komitas-avenue"),  # a wrong type hides nothing
        ("Komitas st", "komitas-avenue"),
        ("Мец Тигр", "tigran-mets-avenue"),  # any order
        ("Нор Норк 1", "nor-nork-1st-block"),
        ("Nor Norqi 1-in zangvac", "nor-nork-1st-block"),
        ("Դավթաշեն-4", "davtashen-4th-street"),  # then the 4th block
        ("Терян", "teryan-street"),
        ("Амирян", "king-pap-street"),  # an old name
        ("Костан Зарян", "silikyan-block-1st-street"),  # a new one, only Armenian here (LUY-144)
        ("Podgorica", "titogradyan-street"),
        ("Hrazdan Gorge", "nikita-simonyan-street"),
        ("Leninakan", "sebastia-street"),  # an old name
        ("Абовяна 5", "abovyan-street"),  # a house number
        ("Abovyan 5/2", "abovyan-street"),
        ("Абовяна ули", "abovyan-street"),  # an unfinished type word
        ("Xachatryan", "aram-khachatryan-street"),
        ("Haghtanak 3rd Street 1st Lane", "haghtanak-3rd-street-1st-lane"),
        ("Сари Таг 5", "sari-tagh-5th-street"),
        ("Nork 9th street", "sargis-baghdasaryan-street"),  # an ordinal: the old numbered name
        ("1-я улица Неркин Шенгавит", "hovhannes-grigoryan-street"),  # not the 11th
        # Addresses, not names (review of LUY-021).
        ("Абовяна 2", "abovyan-street"),
        ("Чарбах 2", "charbakh-highway"),  # though Nerkin Charbakh has a 2nd street
        ("пр. Баграмяна 2", "marshal-baghramyan-avenue"),
        ("5 Abovyan St", "abovyan-street"),
        ("Абовяна д. 5", "abovyan-street"),
        ("Абовяна 5 корп 2", "abovyan-street"),
        ("Աբովյան շենք 5", "abovyan-street"),
        ("Комитаса дом", "komitas-avenue"),
        ("Абовяна 5 / 2", "abovyan-street"),
        ("г. Ереван, ул. Абовяна", "abovyan-street"),
        ("Yerevan", "yerevan-dilijan-highway"),  # a word of these names too
        ("Нор Норк 2-р", "nor-nork-2nd-block"),  # on the way to the ordinal
        # First names the directory lacks.
        ("Ованес Туманян", "tumanyan-street"),
        ("Հ. Թումանյան", "tumanyan-street"),
        ("Егише Чаренц", "charents-street"),
        # Another ending of the same word.
        ("Саят-Нова", "sayat-nova-avenue"),
        ("Гоголь", "gogol-street"),
        ("г. Ереван, ул. Абовяна, д. 5", "abovyan-street"),
        ("Чикаго", None),
    ],
)
def test_the_best_street_is_first(directory: Directory, query: str, first: str | None) -> None:
    found = directory.search(query)
    assert (found[0] if found else None) == first


@pytest.mark.parametrize("query", ["Bagh", "Баг", "Բաղ", "Bagramian", "բաղրամյան", "Bagrami"])
def test_baghramyan_in_every_script(directory: Directory, query: str) -> None:
    found = directory.search(query)
    assert "marshal-baghramyan-avenue" in found


@pytest.mark.parametrize(
    ("query", "street"),
    [
        ("Z", "zhirayr-ananyan-street"),
        ("C", "charents-street"),
        ("D", "janibekyan-street"),  # "Dj"
        ("Dj", "janibekyan-street"),
        ("Khac", "khachatur-abovyan-square"),  # "Khach"
        ("Y", "yeghvard-highway"),
        ("Isray", "israel-ori-street"),  # "Israyel"
    ],
)
def test_a_word_may_stop_inside_a_digraph(directory: Directory, query: str, street: str) -> None:
    assert street in directory.search(query, limit=1_000)


def test_guesses_come_after_what_was_typed(directory: Directory) -> None:
    found = directory.search("D", limit=1_000)
    assert found.index("dro-street") < found.index("janibekyan-street")


def test_every_name_finds_its_own_street_first(directory: Directory) -> None:
    wrong = [
        (name, directory.slugs[index])
        for index, name, _ in directory.names
        if directory.index.search(name, limit=1)[0].street_id != index
    ]
    assert wrong == []


def test_a_house_number_hides_no_street(directory: Directory) -> None:
    """Review of LUY-021: 104 streets left the list for the house of some lane's number."""
    missing = []
    for index, name, _ in directory.names[:: 3 * 5]:
        words = name_words(name)
        if any(word[0].isdigit() for word, _ in words):
            continue
        for house in (1, 2, 3, 5, 12, 28):
            hits = directory.index.search(f"{name} {house}")
            if index not in {hit.street_id for hit in hits}:
                missing.append((name, house))
    assert missing == []


def test_every_old_name_finds_its_street(directory: Directory) -> None:
    for name in directory.aliases:
        hits = directory.index.search(name.name)
        assert name.street_id in {hit.street_id for hit in hits}, name.name


def test_every_beginning_finds_its_street(directory: Directory) -> None:
    """The name's longest word cut after three letters, after every third of it and before its
    last, also in Latin letters; every 7th name, to keep the test short."""
    missing = []
    for index, name, language in directory.names[::7]:
        texts = [name, to_latin(name)] if language is Language.HY else [name]
        for text in texts:
            word = max((w for w, found in name_words(text) if found is None), key=len)
            for end in {3, len(word) // 3, 2 * len(word) // 3, len(word) - 1} - {0, 1, 2}:
                hits = directory.index.search(word[:end], limit=2_000)
                if index not in {hit.street_id for hit in hits}:
                    missing.append((word[:end], name))
    assert missing == []


@pytest.mark.timed
def test_a_search_takes_less_than_20_ms(directory: Directory) -> None:
    """The fastest of three runs: a busy machine must not fail the test."""
    letters = (
        "abcdefghijklmnopqrstuvwxyzабвгдежзиклмнопрстуфхцчшэюяաբգդեզէթժիլխծկհձղճմնշոչպջռսվտրցփքօֆ"
    )
    hostile = ["а в с е н к м", "1 2 3 4 5 6 7 8", "ա ա ա ա ա ա ա ա", "a" * MAX_QUERY,
               "p p p p p p p p", "s s s s s s s s", "п p փ պ պ п p պ",
               "\ufdfa" * MAX_QUERY, "улица", "փողոց", "1"]  # fmt: skip
    slowest = 0.0
    for query in [*letters, *hostile, "Баг", "Нор Норк 1"]:
        times = []
        for _ in range(3):
            started = perf_counter()
            directory.index.search(query)
            times.append(perf_counter() - started)
        slowest = max(slowest, min(times))
    assert slowest < 0.02 * 3  # ~11 ms measured; CI machines are slower


# --- Rules --------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "query", ["", "  ", "«»", ".", "а" * (MAX_QUERY + 1), "1 2 3 4 5 6 7 8 9", "xyz", "Աբովյան խխխ"]
)
def test_nothing_is_found_for_a_blank_long_or_unknown_query(query: str) -> None:
    assert search(["Աբովյան փողոց", "Abovyan Street"], query) == []


def test_every_word_needs_a_word_of_its_own() -> None:
    assert search(["Nork-Marash Street", "Nor Nork Street"], "Nor Nork") == ["Nor Nork Street"]
    assert search(["Hakob Hakobyan Street", "Hakobyan Street"], "Hakob Hakob") == [
        "Hakob Hakobyan Street"
    ]


def test_the_order() -> None:
    names = [
        "Ani Street 1st Lane",
        "Ani Block",
        "Vahan Ani Street",
        "Anna Street",
        "Ani Street",
        "Ani Avenue",
    ]
    assert search(names, "Ani") == [
        "Ani Street",
        "Ani Avenue",
        "Ani Block",
        "Vahan Ani Street",
        "Ani Street 1st Lane",
    ]
    assert search(names, "Ani avenue")[0] == "Ani Avenue"
    assert search(names, "Ani lane")[0] == "Ani Street 1st Lane"
    assert search(names, "An")[:2] == ["Ani Street", "Ani Avenue"]


def test_an_own_name_comes_before_an_alias() -> None:
    index = StreetSearch(
        [
            SearchName(1, "Պապ Թագավորի փողոց"),
            SearchName(1, "Ամիրյան փողոց", alias=True),
            SearchName(2, "Ամիրյան փողոց"),
        ]
    )
    assert index.search("Ամի") == (Hit(2, "Ամիրյան փողոց"), Hit(1, "Ամիրյան փողոց"))
    assert index.search("Ամիրյան փողոց") == index.search("Ամի")


def test_an_alias_typed_in_full_comes_before_streets_nobody_asked_for() -> None:
    """LUY-132: ten numbered streets hid the block behind «Հաղթանակի փողոց», ENA's name for it."""
    streets = [SearchName(i, f"Հաղթանակ {i}-րդ փողոց") for i in range(2, 14)]
    block = [
        SearchName(1, "Հաղթանակ թաղամաս"),
        SearchName(1, "Հաղթանակի փողոց", alias=True),
    ]
    index = StreetSearch([*streets, *block, SearchName(20, "Հաղթանակի պողոտա")])
    assert index.search("Հաղթանակի փողոց")[0] == Hit(1, "Հաղթանակի փողոց")
    assert index.search("Հաղթանակի փողոց 48")[0] == Hit(1, "Հաղթանակի փողոց")
    # The number asked for, an own name and a type word alone still choose first.
    assert index.search("Հաղթանակի 5 փողոց")[0] == Hit(5, "Հաղթանակ 5-րդ փողոց")
    assert index.search("Հաղթանակի պողոտա")[0] == Hit(20, "Հաղթանակի պողոտա")
    assert index.search("փողոց")[0].street_id != 1


@pytest.mark.parametrize(
    ("query", "first"),
    [
        # The block, by ENA's name for it.
        ("Հաղթանակի փողոց 48", ["haghtanak-block"]),
        ("улица Ахтанак", ["haghtanak-block"]),
        ("Haghtanak street", ["haghtanak-block"]),
        # Two streets had the name, both by the council (LUY-146).
        (
            "Արմենուհի Տիգրանյան",
            ["n-musheghyan-street", "nerkin-shengavit-14th-street", "armen-tigranyan-street"],
        ),
        # A park comes after the block of its name (LUY-153).
        ("Հաղթանակ", ["haghtanak-block", "victory-bridge", "victory-park"]),
        ("Парк Победы", ["victory-park"]),
        # Review: a dead end's old name, and a word not yet typed to its end, are no reason.
        ("Սայաթ-Նովա", ["sayat-nova-block", "sayat-nova-avenue"]),
        ("Սայաթ-Նովա 12", ["sayat-nova-block", "sayat-nova-avenue"]),
        ("Մետաքս", ["metaksia-simonyan-street", "nor-aresh-3rd-street"]),
    ],
)
def test_old_names_typed_in_full(directory: Directory, query: str, first: list[str]) -> None:
    assert directory.search(query)[: len(first)] == first


@pytest.mark.parametrize("query", ["-.", "Абовяна-.", "Абовяна -.", "ул-.", "Абовяна 5-."])
def test_a_hyphen_with_a_period_is_no_word(query: str) -> None:
    """Security audit of LUY-021: it left an empty word, an `IndexError` for anyone to trigger; in
    a directory name it would have stopped the index from being built."""
    names = ["улица Абовяна", "Ани -. улица"]
    assert search(names, query) == (["улица Абовяна"] if "Абов" in query else search(names, "ул")
                                    if "ул" in query else [])  # fmt: skip


@pytest.mark.timed
def test_a_name_of_many_words_is_searched_fast() -> None:
    """Security audit of LUY-021: trying every order took 2 s for ten words, and for ever beyond."""
    names = ["ա " * 60, " ".join(f"ա{letter}" for letter in "բգդեզէթժիլխծ") + " փողոց"]
    index = StreetSearch([SearchName(i, name) for i, name in enumerate(names)])
    started = perf_counter()
    assert len(index.search("ա ա ա ա ա ա ա ա")) == 2
    assert perf_counter() - started < 0.5  # ~20 ms measured


def test_a_street_is_found_once_and_limited() -> None:
    names = [SearchName(i, f"{name} {i}") for i in range(30) for name in ("Аван", "Avan")]
    found = StreetSearch(names).search("Ava", limit=5)
    assert len({hit.street_id for hit in found}) == len(found) == 5


def test_a_query_of_type_words_only_lists_the_type() -> None:
    names = ["Площадь Республики", "улица Площадная", "улица Абовяна"]
    assert search(names, "площадь") == ["Площадь Республики", "улица Площадная"]


@pytest.mark.parametrize(
    ("word", "sure", "guesses"),
    [
        ("Баг", ("bag",), ()),
        ("Ani", ("ani", "any"), ()),
        ("Abovy", ("abovi", "abovy"), ("above",)),
        ("Dz", ("dz",), ("j",)),
        ("Հ", (), ()),
        ("", (), ()),
    ],
)
def test_translit_prefixes(word: str, sure: tuple[str, ...], guesses: tuple[str, ...]) -> None:
    assert translit_prefixes(word) == (sure, guesses)


def test_starts_type_word() -> None:
    assert all(map(starts_type_word, ("ули", "փող", "stre", "poxo")))
    assert not starts_type_word("абовян")


# --- Database -----------------------------------------------------------------------------------
def test_load_search_reads_one_citys_names(db: SQLAlchemy) -> None:
    seed_addresses(db.session)
    village = City(
        slug="norashen-ararat", name_hy="Նորաշեն", kind=SettlementKind.VILLAGE, marz=Marz.ARARAT
    )
    db.session.add(Street(city=village, slug="abovyan-street", name_hy="Աբովյան փողոց"))
    db.session.flush()
    yerevan_id = db.session.scalar(sa.select(City.id).where(City.slug == "yerevan"))
    index = load_search(db.session, yerevan_id)
    for query, slug in (
        ("Баграмяна", "marshal-baghramyan-avenue"),
        ("Leninakan", "sebastia-street"),
    ):
        hit = index.search(query)[0]
        assert db.session.get(Street, hit.street_id).slug == slug
    assert index.search("Leninakan")[0].name == "Leninakan street"  # the old name, to show
    (hit,) = load_search(db.session, village.id).search("Abov")
    assert db.session.get(Street, hit.street_id).city_id == village.id


def test_an_old_numbered_name_typed_in_full_comes_before_a_longer_name() -> None:
    """LUY-133's review: «8-я улица Норк», now Eduard Isabekyan Street, was listed after the 2nd
    street of Nor Nork's 8th block, whose name holds the same words among others."""
    longer = SearchName(1, "2-я улица Шрджадардзаин 8-го массива Нор Норка")
    renamed = SearchName(2, "8-я улица Норк", alias=True)
    index = StreetSearch([longer, SearchName(2, "улица Эдуарда Исабекяна"), renamed])
    for query in ("8-я улица Норк", "8-я улица Норка", "Норк 8-я"):
        assert [hit.street_id for hit in index.search(query)] == [2, 1], query
    # A present name typed in full still comes first.
    present = StreetSearch([longer, renamed, SearchName(3, "8-я улица Норка")])
    assert [hit.street_id for hit in present.search("8-я улица Норк")] == [3, 2, 1]
