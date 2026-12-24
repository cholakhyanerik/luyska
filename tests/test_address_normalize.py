"""Name normal form (LUY-008, LUY-017): spellings that differ only in form compare equal, and
the matching key ignores type words, initials, ordinal forms and a final «ի»."""

import time

import pytest

from luyska.addresses import normalize
from luyska.addresses.normalize import StreetKey, StreetType, normalize_name, street_key
from luyska.models import text

SAME = [
    pytest.param("Երևան", "ԵՐԵՎԱՆ", id="armenian ligature vs capitals"),
    pytest.param("Երևան", "Երեւան", id="armenian ligature vs classical spelling"),
    pytest.param("Баграмяна", "БАГРАМЯНА", id="russian case"),
    pytest.param("Ёлочная", "елочная", id="russian yo"),
    pytest.param("Baghramyan Avenue", "BAGHRAMYAN   avenue", id="latin case and spaces"),
    pytest.param("  Агаяна\N{NO-BREAK SPACE}ул.\t", "агаяна ул.", id="no-break space, tab, edges"),
    pytest.param("２-րդ", "2-րդ", id="fullwidth digit"),
    pytest.param("ﬓ", "մն", id="armenian ligature men-now"),
    pytest.param("Բաղ\u00adրամ\u200bյան\u200f", "Բաղրամյան", id="soft hyphen, zero-width, rlm"),
    pytest.param("\ufeffАгаяна", "Агаяна", id="byte order mark"),
]


@pytest.mark.parametrize(("a", "b"), SAME)
def test_spellings_that_differ_only_in_form_are_equal(a: str, b: str) -> None:
    assert normalize_name(a) == normalize_name(b)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("ԵՐԵՎԱՆ", "երեվան"),
        ("Նուբարաշեն", "նուբարաշեն"),  # «ու» keeps its «ւ»
        ("Ёлочная  ул.", "елочная ул."),
        ("", ""),
        (" \t\n", ""),
    ],
)
def test_normal_form(name: str, expected: str) -> None:
    assert normalize_name(name) == expected


@pytest.mark.parametrize("name", [p.values[0] for p in SAME] + ["İstanbul", "ℌ", "Ǆ"])
def test_normalising_twice_changes_nothing(name: str) -> None:
    """Stored norms are compared with freshly normalised input: the function must be stable."""
    once = normalize_name(name)
    assert normalize_name(once) == once


# --- Script folding (LUY-017) ----------------------------------------------------------------
# Mixed-script spellings name their foreign letter, so a reviewer sees which one it is.
MIXED = [
    pytest.param("\N{LATIN CAPITAL LETTER L}ևոն", "լեվոն", id="osm: latin L in an armenian word"),
    pytest.param("S\N{CYRILLIC CAPITAL LETTER IE}VAKI", "sevaki", id="ena en: cyrillic E"),
    pytest.param("V.NZHD\N{CYRILLIC CAPITAL LETTER IE}HI", "v.nzhdehi", id="ena en: initial"),
    pytest.param("Б\N{LATIN SMALL LETTER A}грамяна", "баграмяна", id="typed: latin a"),
    pytest.param("Կ\N{LATIN SMALL LETTER O}միտաս", "կ\N{ARMENIAN SMALL LETTER OH}միտաս",
                 id="latin o takes the armenian look-alike"),
    pytest.param("Մ\N{LATIN SMALL LETTER A}շտոց", "մ\N{LATIN SMALL LETTER A}շտոց",
                 id="a letter without a look-alike stays"),
]  # fmt: skip


@pytest.mark.parametrize(("mixed", "expected"), MIXED)
def test_letters_of_another_script_take_the_words_script(mixed: str, expected: str) -> None:
    assert normalize_name(mixed) == expected


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("P\N{CYRILLIC SMALL LETTER O}", id="a tie changes nothing"),
        pytest.param("ТОР", id="one script: cyrillic"),
        pytest.param("TOP", id="one script: latin"),
        pytest.param("Ереван-Yerevan", id="a hyphen separates words"),
    ],
)
def test_words_without_a_majority_or_in_one_script_keep_their_letters(name: str) -> None:
    assert normalize_name(name) == name.casefold()


@pytest.mark.parametrize("mixed", [p.values[0] for p in MIXED])
def test_script_folding_is_idempotent(mixed: str) -> None:
    once = normalize_name(mixed)
    assert normalize_name(once) == once


# --- Matching key (LUY-017) ------------------------------------------------------------------
S, A, L = StreetType.STREET, StreetType.AVENUE, StreetType.LANE
KEYS = [
    # ENA's Armenian page (the one the resolver reads, D-037)
    ("ԼԵՆԻՆԱԿԱՆԻ փող.", "լենինական", S),
    ("ԾՈՎԱԿԱԼ ԻՍԱԿՈՎԻ պող.", "ծովակալ իսակով", A),
    ("ԴԱՎԹԱՇԵՆ-4", "դավթաշեն 4", None),
    ("ԷՋՄԻԱԾՆԻ խճ.", "էջմիածն", StreetType.HIGHWAY),
    ("ԶԵՅԹՈՒՆԻ 4 փող.", "զեյթուն 4", S),
    ("Գ.ՆԺԴԵՀԻ ՀՐԱՊԱՐԱԿ մ/կայ.", "նժդեհ", StreetType.STATION),
    ("ՆՈՐ ՆՈՐՔԻ 7 զանգված", "նոր նորք 7", StreetType.BLOCK),
    ("ԱԶԱՏՈՒԹՅԱՆ նրբ.", "ազատության", L),
    ("ՍԻԼԻԿՅԱՆ 13 փող.", "սիլիկյան 13", S),
    ("ՍԻԼԻԿՅԱՆ թաղ.", "սիլիկյան", StreetType.BLOCK),
    ("Գ. ՔՈՉԱՐ փող.", "քոչար", S),
    ("ԴԱՎԹԱՇԵՆ թաղ.", "դավթաշեն", StreetType.BLOCK),
    ("ՆՈՐԱԳՅՈՒՂ", "նորագյուղ", None),
    ("ԽՆԿՈ-ԱՊՈՐ փող.", "խնկո ապոր", S),
    ("ԵՐԻՏԱՍԱՐԴԱԿԱՆ մ/կայ.", "երիտասարդական", StreetType.STATION),
    ("ԱՐԳԻՇՏԻԻ փող.", "արգիշտ", S),
    # ENA's Russian and English pages (kept for search; the resolver reads the Armenian one)
    ("ЛЕНИНАКАНИ ул.", "ленинакани", S),
    ("ЦОВАКАЛ ИСАКОВИ просп.", "цовакал исакови", A),
    ("ЭДЖМИАЦНИ шоссе", "эджмиацни", StreetType.HIGHWAY),
    ("С.НЖДЕИ РАПАРАК м/кай.", "нждеи рапарак", StreetType.STATION),
    ("КОЧАР С. ул.", "кочар", S),
    ("АВЕТИСЯН А.", "аветисян", None),
    ("АЗАТУТЯН проезд", "азатутян", StreetType.PASSAGE),
    ("СИЛИКЯН кварт.", "силикян", StreetType.BLOCK),
    ("L\N{CYRILLIC CAPITAL LETTER IE}NINAKANI str.", "leninakani", S),
    ("QOCHAR V. str.", "qochar", S),
    ("NOR NORQI 7 massive", "nor norqi 7", StreetType.BLOCK),
    ("EDJMIATSNI road", "edjmiatsni", StreetType.HIGHWAY),
    # OSM
    ("Ադմիրալ Իսակովի պողոտա", "ադմիրալ իսակով", A),
    ("Դավթաշենի 4-րդ թաղամաս", "դավթաշեն 4", StreetType.BLOCK),
    ("Ազատության պողոտա նրբանցք", "ազատության", L),
    ("Սիլիկյան թաղամաս 13-րդ փողոց", "սիլիկյան 13", S),
    ("Մարշալ Բաբաջանյանի փողոց", "մարշալ բաբաջանյան", S),
    ("Մելիք Մելիքյան փողոց նրբանցք", "մելիք մելիքյան", L),
    ("Ավան 4-րդ փողոց 1-ին նրբանցք", "ավան 4 1", L),
    ("Այգեստան 11-րդ փողոց փակուղի", "այգեստան 11", StreetType.DEAD_END),
    ("Գոգոլի փողոցի նրբանցք", "գոգոլ", L),
    ("Չարբախ մետրոյի կայարան", "չարբախ", StreetType.STATION),
    ("Սարի Թաղի 19ա-րդ փողոց", "սար թաղ 19ա", S),
    ("Սարի Թաղ 1-ին և 2-րդ շարքեր", "սար թաղ 1 եվ 2", StreetType.ROW),
    ("Մայիսի 9-ի փողոց", "մայիս 9", S),
    ("Կոնդի 1ին փողոց", "կոնդ 1", S),
    ("Բ-10 միկրոշրջան", "բ 10", StreetType.BLOCK),
    ("Հաղթանակի կամուրջ", "հաղթանակ", StreetType.BRIDGE),
    ("Հանրապետության հրապարակ", "հանրապետության", StreetType.SQUARE),
    ("Կոմիտասի պողոտա", "կոմիտաս", A),
    ("проспект Адмирала Исакова", "адмирала исакова", A),
    ("переулок проспекта Азатутян", "азатутян", L),
    ("13-я улица Силикян", "13 силикян", S),
    ("7-й массив Нор-Норка", "7 нор норка", StreetType.BLOCK),
    ("11-ая улица Ахтанака", "11 ахтанака", S),
    ("улица Тычина 1-й переулок", "тычина 1", L),
    ("улица Тычина 1-й тупик", "тычина 1", StreetType.DEAD_END),
    ("переулок шоссе Тбилисян", "тбилисян", L),
    ("переулок ул.Сасунци Давид", "сасунци давид", L),
    ("станция метро Барекамутюн", "барекамутюн", StreetType.STATION),
    ("Сари Таг 5-я и 6-я линии", "сари таг 5 и 6", StreetType.ROW),
    ("Аштаракское шоссе", "аштаракское", StreetType.HIGHWAY),
    ("Admiral Isakov Avenue", "admiral isakov", A),
    ("Azatutyan Avenue lane", "azatutyan", L),
    ("Silikyan 13th street", "silikyan 13", S),
    ("Vratsakan street 4-th lane", "vratsakan 4", L),
    ("Nor Nork Block 7", "nor nork 7", StreetType.BLOCK),
    ("Sayat-Nova avenue deadlock", "sayat nova", StreetType.DEAD_END),
    ("Sayat-Nova Avenue Dead End", "sayat nova", StreetType.DEAD_END),
    ("Tumanyan 2nd dead-end", "tumanyan 2", StreetType.DEAD_END),
    ("Tumanyan 2nd Cul de Sac", "tumanyan 2", StreetType.DEAD_END),
    ("Mirakyan deadend", "mirakyan", StreetType.DEAD_END),
    ("Dead Sea street", "dead sea", StreetType.STREET),
    ("Undead Endings street", "undead endings", StreetType.STREET),
    ("Bagrevand 51st street", "bagrevand 51", S),
    # Found in review (LUY-017)
    ("Սիլիկյան թաղամաս 13\N{ARMENIAN HYPHEN}րդ փողոց", "սիլիկյան 13", S),
    ("Սայաթ-Նովայի պողոտա", "սայաթ նովա", A),  # «յ» of a vowel stem
    ("Աշտարակի խճուղու 2-րդ նրբանցք", "աշտարակ 2", L),  # genitive not in «ի»
    ("1-й переулок Нор Ареш 5-я улица", "1 нор ареш 5", L),  # a lane outranks its street
    ("Սարի-թաղամաս", "սար", StreetType.BLOCK),  # a type word joined by a hyphen
    ("Գր. Լուսավորչի փող.", "լուսավորչ", S),  # two letters are initials (LUY-130)
    ("Գրիգ. Լուսավորչի փող.", "գրիգ լուսավորչ", S),  # longer abbreviations stay words
    # ENA's planned announcement (LUY-026): its own abbreviations
    ("Անդրանիկի փ.", "անդրանիկ", S),
    ("Արեշ 4 փ.", "արեշ 4", S),
    ("Աթոյան անց.", "աթոյան", StreetType.PASSAGE),
    ("Նոր Նորքի 1-ին զանգ.", "նոր նորք 1", StreetType.BLOCK),
    ("1-ին միկրո.", "1", StreetType.BLOCK),
    ("Սիլիկյան թաղ. 3 փողոց", "սիլիկյան 3", S),  # a block's street: the street is the head
    # LUY-130: a genitive ending after a hyphen, «անվան», an abbreviation without its period
    ("Քանաքեռ ՀԷԿ-ի", "քանաքեռ հէկ", None),
    ("Գ.Նժդեհի անվան հրապարակի", "նժդեհ", StreetType.SQUARE),
    ("Դավիթաշենի 2-րդ թաղ.", "դավթաշեն 2", StreetType.BLOCK),  # LUY-137: ENA's spelling
    ("Հյուսիսային պող", "հյուսիսային", A),
    ("ՀԱ Ա-1 թաղ.", "ա 1", StreetType.BLOCK),  # «ՀԱ»: the Southwest massif
    ("ՀԱ թաղ.", "հա", StreetType.BLOCK),  # a filler alone stays (review of LUY-130)
    ("թաղ.", "", None),  # a lone abbreviation names nothing
    # LUY-134: a last genitive is the name's own type, declined by ENA's sentence
    ("Այգեձոր փ. 1-ին նրբանցքի", "այգեձոր 1", L),
    ("Պռոշյան փ. 1-ին նրբանցքի", "պռոշյան 1", L),
    ("Բաղրամյան պող. 1-ին փակուղու", "բաղրամյան 1", StreetType.DEAD_END),
    ("Սիլիկյան թաղամաս 2-րդ փողոցի", "սիլիկյան 2", S),  # a street of the block, not the block
    ("Aygedzor poghots 1-in nrbantsqi", "aygedzor 1", L),  # Armenian in Latin letters too
    ("1-й тупик 2-го переулка Азатутяна", "1 2 азатутяна", StreetType.DEAD_END),  # not Russian
    ("Նորագավիթ 1-ին փողոց 3-րդ նրբանք", "նորագավիթ 1 3", L),  # ENA's misspelling (LUY-135)
    ("Նորագավիթ 12-րդ փողոց 3-րդ նրբանցի", "նորագավիթ 12 3", L),
    # Edges
    ("Կամուրջ փողոց", "կամուրջ", S),  # type words only: all but the head name it
    ("Փողոց", "փողոց", None),  # a lone type word stays
    ("Ա.", "", None),  # initials only: nothing to match
    ("", "", None),
    ("проспект «Маштоца»", "маштоца", A),
    ("Խնկո\N{EN DASH}Ապոր", "խնկո ապոր", None),  # en dash
]


@pytest.mark.parametrize(("name", "key", "street_type"), KEYS, ids=[k[0] or "blank" for k in KEYS])
def test_street_key(name: str, key: str, street_type: StreetType | None) -> None:
    assert street_key(name)[:2] == (key, street_type)


@pytest.mark.parametrize(
    ("ena", "osm"),
    [
        pytest.param("ԴԱՎԹԱՇԵՆ-4", "Դավթաշենի 4-րդ թաղամաս", id="block with a hyphen"),
        pytest.param("ՍԻԼԻԿՅԱՆ 13 փող.", "Սիլիկյան թաղամաս 13-րդ փողոց", id="bare ordinal"),
        pytest.param("ՏԻԳՐԱՆ ՊԵՏՐՈՍՅԱՆ փող.", "Տիգրան Պետրոսյանի փողոց", id="final i"),
        pytest.param("ԱՐԳԻՇՏԻԻ փող.", "Արգիշտի փողոց", id="final i, twice"),
        pytest.param("ԹԱՄԱՆՅԱՆ փող.", "Թամանյանի փողոց", id="final i, osm side"),
        pytest.param("ԱԶԱՏՈՒԹՅԱՆ նրբ.", "Ազատության պողոտա նրբանցք", id="lane of an avenue"),
        pytest.param("ՆՈՐ ՆՈՐՔԻ 7 զանգված", "Նոր Նորքի 7-րդ զանգված", id="ordinal in a block"),
        pytest.param("ԽՆԿՈ-ԱՊՈՐ փող.", "Խնկո Ապոր փողոց", id="hyphen in a name"),
        pytest.param("ՆՈՐՔԻ 9 փող.", "Նորքի 9-րդ փողոց", id="old name with an ordinal"),
        pytest.param("Երևանցու փողոց", "Երևանցի փողոց", id="the genitive of a final Ini"),
        pytest.param("Գ1 թաղ.", "Գ-1 թաղամաս", id="a block's letter and number"),
        pytest.param("Սիլիկյան թաղամաս`13-րդ փողոց", "Սիլիկյան 13-րդ փողոց", id="a typed but"),
        pytest.param("Նոր Նորք'1-ին զանգված", "Նոր Նորքի 1-ին զանգված", id="an apostrophe for it"),
        pytest.param("улица'Звезда'", "улица Звезда", id="quotes without spaces"),
        pytest.param("Գ1ի թաղ.", "Գ-1 թաղամաս", id="the same in the genitive"),
        pytest.param("ՆՈՐ ՆՈՐՔԻ 4 մ/շ", "Նոր Նորքի 4-րդ զանգված", id="microdistrict, short"),
        pytest.param("ՆՈՐ ՆՈՐՔԻ 4 մկշ.", "Նոր Նորքի 4-րդ միկրոշրջան", id="another short form"),
        pytest.param("ԱՇՏԱՐԱԿԻ խճ.", "Աշտարակի խճուղի", id="highway"),
        pytest.param("ԳԱՅԻ պող.", "Գայի պողոտա", id="avenue"),
        pytest.param("Մելիք Մելիքյան նրբանցք", "Մելիք Մելիքյան փողոց նրբանցք", id="osm lane"),
        pytest.param("ՍԱՅԱԹ-ՆՈՎԱ պող.", "Սայաթ-Նովայի պողոտա", id="vowel stem genitive"),
        pytest.param("Քանաքեռ ՀԷԿ-ի", "Քանաքեռ ՀԷԿ թաղամաս", id="genitive of an abbreviation"),
        pytest.param("Հյուսիսային պող", "Հյուսիսային պողոտա", id="avenue without its period"),
        pytest.param("ՀԱԹ Ա-3 ԹԱՂԱՄԱՍ", "Ա-3 թաղամաս", id="the massif of a block"),
        pytest.param("\N{LATIN CAPITAL LETTER L}ևոն Ներսիսյան փողոց", "Լևոն Ներսիսյան փողոց",
                     id="mixed script"),
    ],
)  # fmt: skip
def test_ena_and_osm_spellings_share_a_key(ena: str, osm: str) -> None:
    """ENA's rows without a type word (blocks) leave the type to the matcher."""
    key_ena, key_osm = street_key(ena), street_key(osm)
    assert key_ena.key == key_osm.key
    assert key_ena.type in {None, key_osm.type}


@pytest.mark.parametrize(
    ("a", "b"),
    [
        pytest.param("ՄԱՐՇԱԼ ԲԱԲԱՋԱՆՅԱՆ փող.", "Մարշալ Բաբաջանյանի նրբանցք", id="street, lane"),
        pytest.param("ԱԶԱՏՈՒԹՅԱՆ նրբ.", "Ազատության պողոտա", id="lane, avenue"),
        pytest.param("ՆՈՒԲԱՐԱՇԵՆԻ խճ.", "Նուբարաշենի փողոց", id="highway, street"),
        pytest.param("ՉԱՐԲԱԽ մ/կայ.", "Չարբախ փողոց", id="station, street"),
        pytest.param("Այգեստան 11-րդ փողոց", "Այգեստան 11-րդ փողոց փակուղի", id="dead end"),
    ],
)
def test_the_type_tells_same_named_objects_apart(a: str, b: str) -> None:
    """D-037: without the type, the matcher took a lane for its street."""
    key_a, key_b = street_key(a), street_key(b)
    assert key_a.key == key_b.key
    assert key_a.type != key_b.type


@pytest.mark.parametrize(
    ("a", "b"),
    [
        pytest.param("Ավան 4-րդ փողոց 1-ին նրբանցք", "Ավան 4-րդ փողոց 2-րդ նրբանցք", id="lanes"),
        pytest.param("Սարի Թաղի 5-րդ փողոց", "Սարի 5-րդ փողոց", id="no-period abbreviation"),
        pytest.param("2а переулок", "2 переулок", id="a lettered number is no ordinal"),
        pytest.param("Բու փողոց", "Բ փողոց", id="a short word keeps its ending"),
    ],
)
def test_different_names_keep_different_keys(a: str, b: str) -> None:
    assert street_key(a).key != street_key(b).key


@pytest.mark.parametrize("name", [k[0] for k in KEYS])
def test_a_key_is_its_own_key(name: str) -> None:
    """Keys are stable: keying a key changes nothing and finds no type."""
    key = street_key(name).key
    assert street_key(key) == StreetKey(key, None)


def test_type_words_are_in_normal_form_and_have_one_type() -> None:
    """Tokens are looked up after `normalize_name`: a word written otherwise never matches."""
    seen: dict[str, StreetType] = {}
    for street_type, words in normalize._TYPE_WORDS.items():
        for word in words.split():
            assert normalize_name(word) == word, word
            assert seen.setdefault(word, street_type) == street_type, word
    assert set(normalize._TYPE_WORDS) == set(StreetType)
    assert seen.keys() >= normalize._MODIFIERS


def test_latin_spellings_of_type_words_have_the_armenian_words_type() -> None:
    """Generated (LUY-127): no spelling may stand for two types, hide a listed word of another
    type, or be a form the lookup never sees."""
    spellings: dict[str, set[tuple[StreetType, bool]]] = {}
    assert "pogh" not in normalize._LATIN_TYPE_OF  # «փող.» or «պող.»: «պող» has none (LUY-130)
    for word, street_type in normalize._TYPE_OF.items():
        if word.isalpha() and "ա" <= word[0] <= "ֆ" and word not in normalize._NO_LATIN:
            for spelling in normalize._in_latin(word):
                spellings.setdefault(spelling, set()).add(
                    (street_type, word in normalize._MODIFIERS)
                )
    assert len(spellings) > 200
    for spelling, meanings in spellings.items():
        assert normalize_name(spelling) == spelling
        assert meanings == {normalize._LATIN_TYPE_OF[spelling]}, spelling
        assert normalize._TYPE_OF.get(spelling) in (None, *(t for t, _ in meanings)), spelling


@pytest.mark.parametrize(
    "name", ["Children's Street", "Pogosyan Street", "Shirak Street", "In Street", "Kamo 1 in"]
)
def test_latin_type_words_leave_other_words_alone(name: str) -> None:
    key = street_key(name)
    assert key.key.split() == [
        word for word in normalize_name(name).replace("'", " ").split() if word != "street"
    ]


@pytest.mark.parametrize(
    ("name", "initials"),
    [
        ("Գ.ՆԺԴԵՀԻ ՀՐԱՊԱՐԱԿ մ/կայ.", ("գ",)),
        ("Գ. ՔՈՉԱՐ փող.", ("գ",)),
        ("КОЧАР С. ул.", ("с",)),
        ("QOCHAR V. str.", ("v",)),
        ("Ա.Ս. Պուշկինի փող.", ("ա", "ս")),
        ("Ա.", ("ա",)),
        ("Բաղրամյան պող.", ()),
        ("Ա.Խաչատրյան փ.", ("ա",)),  # «փ.» is a type word, no initial (LUY-026)
        ("Փ.ԲՈՒԶԱՆԴԻ փող.", ("փ",)),  # but before a name it is an initial
        # LUY-130: an Armenian first name cut to two letters, never a type word
        ("Հր.Քոչարի փ.", ("հր",)),
        ("Եր. ՔՈՉԱՐԻ փող.", ("եր",)),
        ("Գր. Հարությունյան փողոց", ("գր",)),
        ("ԽՃ. ԱՇՏԱՐԱԿԻ", ()),
        ("Արեշ 41/1փ.", ()),
        ("Kochar Hr. Street", ()),  # Armenian letters only
    ],
)
def test_initials_are_returned_beside_the_key(name: str, initials: tuple[str, ...]) -> None:
    """Security audit: the initial tells «Գ. ՔՈՉԱՐ» from a street named after another Քոչար."""
    assert street_key(name).initials == initials


# --- Characters that hide a difference (LUY-017 security audit) --------------------------------
@pytest.mark.parametrize(
    ("given", "plain"),
    [
        pytest.param("\N{LATIN CAPITAL LETTER L}\N{COMBINING GRAPHEME JOINER}ևոն", "Լևոն",
                     id="a joiner must not split the fold"),
        pytest.param("Բաղր\N{ARABIC LETTER MARK}ամյան", "Բաղրամյան", id="arabic letter mark"),
        pytest.param("Բաղրամյան\N{HANGUL FILLER}", "Բաղրամյան", id="hangul filler"),
        pytest.param("Բաղրամյան\N{VARIATION SELECTOR-16}", "Բաղրամյան", id="variation selector"),
        pytest.param("Բաղրամյան\N{TAG LATIN SMALL LETTER A}", "Բաղրամյան", id="tag character"),
        pytest.param("Խնկո\N{EN DASH}Ապոր", "Խնկո-Ապոր", id="en dash"),
        pytest.param("Խնկո\N{ARMENIAN HYPHEN}Ապոր", "Խնկո-Ապոր", id="armenian hyphen"),
    ],
)  # fmt: skip
def test_invisible_characters_and_dashes_change_no_norm(given: str, plain: str) -> None:
    assert normalize_name(given) == normalize_name(plain)


def test_a_lone_surrogate_is_dropped() -> None:
    """UTF-8 cannot store it: binding it in a lookup would raise."""
    norm = normalize_name("Բաղր" + chr(0xD800) + "ամյան")
    assert norm == normalize_name("Բաղրամյան")
    norm.encode()


def test_names_drop_every_character_user_text_drops() -> None:
    for code in range(0x10000):
        if text.INVISIBLE.fullmatch(chr(code)):
            assert normalize.INVISIBLE.fullmatch(chr(code)), hex(code)


# Default_Ignorable_Code_Point in Unicode's DerivedCoreProperties.txt.
DEFAULT_IGNORABLE = (
    (0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C), (0x115F, 0x1160), (0x17B4, 0x17B5),
    (0x180B, 0x180F), (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164),
    (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF),
)  # fmt: skip


def test_names_drop_every_default_ignorable_code_point() -> None:
    """Regression (LUY-126, the security-auditor agent): Mongolian variation selectors and the
    shorthand and musical format controls stayed in norms, hidden inside an OSM name."""
    for first, last in DEFAULT_IGNORABLE:
        for code in range(first, last + 1):
            assert normalize.INVISIBLE.fullmatch(chr(code)), hex(code)
    hidden = (
        "Արա\N{MONGOLIAN FREE VARIATION SELECTOR ONE}մի \N{SHORTHAND FORMAT LETTER OVERLAP}փողոց"
    )
    assert normalize_name(hidden) == normalize_name("Արամի փողոց")


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("caf\N{CYRILLIC SMALL LETTER IE}\N{COMBINING ACUTE ACCENT}", id="cyrillic e"),
        pytest.param("mar\N{CYRILLIC SMALL LETTER BYELORUSSIAN-UKRAINIAN I}"
                     "\N{COMBINING ACUTE ACCENT}ова", id="joins two runs"),
        pytest.param("край\N{LATIN SMALL LETTER Y}\N{COMBINING BREVE}", id="latin y, breve"),
        pytest.param("\N{CYRILLIC SMALL LETTER IO}\N{COMBINING BREVE}", id="yo and breve"),
        pytest.param("\N{CYRILLIC SMALL LETTER IO}\N{COMBINING DIAERESIS}", id="yo, diaeresis"),
    ],
)  # fmt: skip
def test_a_mark_after_a_folded_letter_keeps_the_norm_stable(name: str) -> None:
    """A mark NFKC cannot join would join the look-alike the fold swaps in, one call later."""
    once = normalize_name(name)
    assert normalize_name(once) == once
    assert street_key(once) == street_key(name)


@pytest.mark.timed
@pytest.mark.parametrize(
    "hostile",
    [
        "Գ1 " * 20_000,
        "Գ" + "1" * 60_000 + "ա",
        "Գ-1-" * 15_000,
        "ու" * 30_000,
        "ի" * 60_000,
        "a'" * 30_000,
        "poghots " * 7_000,
    ],
)
def test_street_key_runs_in_linear_time(hostile: str) -> None:
    started = time.perf_counter()
    street_key(hostile)
    assert time.perf_counter() - started < 1  # ~0.1 s measured
