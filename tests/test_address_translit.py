"""Transliteration hy ↔ ru ↔ Latin (LUY-018, D-040): Armenian names in Latin and Russian script,
and one key that spellings of a name in the three scripts share."""

import random
import re
import time

import pytest

from luyska.addresses import translit
from luyska.addresses.normalize import street_key
from luyska.addresses.translit import MAX_KEY_TEXT, to_cyrillic, to_latin, translit_key

ARMENIAN_LETTERS = [chr(code) for code in range(0x0531, 0x0557)] + [
    chr(code) for code in range(0x0561, 0x0588)
]
_ARMENIAN = re.compile("[\N{ARMENIAN CAPITAL LETTER AYB}-\N{ARMENIAN SMALL LIGATURE ECH YIWN}]")
# Ho right after these letters reads in Latin as the digraph they make with "h" (Seh + Ho as
# Sha): the documented limit of the key's round trip. No street name has such a pair.
_HO_AFTER_DIGRAPH_LETTER = re.compile("[սզկքցծձ]հ")


def test_baghramyan_round_trips_through_the_three_scripts() -> None:
    """The task's criterion: «Բաղրամյան» ↔ «Баграмяна» ↔ "Baghramyan"."""
    assert to_latin("Բաղրամյան") == "Baghramyan"
    assert to_cyrillic("Բաղրամյան") == "Баграмян"
    assert translit_key("Բաղրամյան") == translit_key("Баграмяна") == translit_key("Baghramyan")
    assert translit_key(to_latin("Բաղրամյան")) == translit_key(to_cyrillic("Բաղրամյան"))


# --- to_latin: as OSM's English names write Armenian ------------------------------------------
@pytest.mark.parametrize(
    ("armenian", "latin"),
    [
        pytest.param("Երևան", "Yerevan", id="yech and yev"),
        pytest.param("Ոսկերիչների", "Voskerichneri", id="vo at the start"),
        pytest.param("Հայոց", "Hayots", id="vo inside: o"),
        pytest.param("Ուլնեցի", "Ulnetsi", id="u"),
        pytest.param("Գյուլիքևխյան", "Gyulikevkhyan", id="keh, ev, xeh"),
        pytest.param("Ջրվեժ", "Jrvezh", id="ja, zhe"),
        pytest.param("Էջմիածին", "Ejmiatsin", id="eh, dza"),
        pytest.param("Դանիել", "Daniel", id="yech after a vowel: e"),
        pytest.param("ՉԱՐԲԱԽ", "CHARBAKH", id="capitals"),
        pytest.param("ԵՐևԱՆ", "YEREVAN", id="capitals around a small yev (caps lock)"),
        pytest.param("ԱՇՈՏ Հովհաննիսյան", "ASHOT Hovhannisyan", id="case per word"),
        pytest.param("Սայաթ-Նովա", "Sayat-Nova", id="hyphen kept"),
        pytest.param("Մարշալ Բաղրամյան պողոտա 5/1", "Marshal Baghramyan poghota 5/1",
                     id="digits and slash kept"),
        pytest.param("Քըրք", "Kyrk", id="schwa"),
        pytest.param("Չարենց ул. «X»", "Charents ул. «X»", id="other scripts pass through"),
    ],
)  # fmt: skip
def test_to_latin(armenian: str, latin: str) -> None:
    assert to_latin(armenian) == latin


# --- to_cyrillic: Russian habits, and ENA's own Russian spelling ------------------------------
@pytest.mark.parametrize(
    ("armenian", "cyrillic"),
    [
        pytest.param("Երևան", "Ереван", id="yech, ev"),
        pytest.param("Հովհաննիսյան", "Ованнисян", id="ho dropped"),
        pytest.param("Հայկ", "Айк", id="dropped capital moves on"),
        pytest.param("Հ. Թումանյան", "Г. Туманян", id="a lone ho stays"),
        pytest.param("Մյասնիկյան", "Мясникян", id="yi + a"),
        pytest.param("Աղբյուր", "Агбюр", id="yi + u"),
        pytest.param("Բաբայան", "Бабаян", id="yi + a after a vowel"),
        pytest.param("Ոսկերիչ", "Воскерич", id="vo at the start"),
        pytest.param("Ջրվեժ", "Джрвеж", id="ja"),
        pytest.param("Աերացիա", "Аэрация", id="yech after a vowel, final ia"),
        pytest.param("Կիեվյան", "Киевян", id="yech after ini"),
        pytest.param("Սոֆիա", "София", id="final ia"),
        pytest.param("ԾԱՐԱՎ ԱՂԲՅՈՒՐԻ", "ЦАРАВ АГБЮРИ", id="capitals"),
        pytest.param("ԵՐևԱՆ", "ЕРЕВАН", id="capitals around a small yev (caps lock)"),
        pytest.param("ՀՀ ԳԱԱ", "ГГ ГАА", id="a word of ho only stays"),
        pytest.param("Աւետիք", "Аветик", id="classical yiwn is no vowel before yech"),
    ],
)
def test_to_cyrillic(armenian: str, cyrillic: str) -> None:
    assert to_cyrillic(armenian) == cyrillic


@pytest.mark.parametrize(
    ("armenian", "russian"),
    [
        ("ԼԵՆԻՆԱԿԱՆԻ", "ЛЕНИНАКАНИ"),
        ("ԾՈՎԱԿԱԼ ԻՍԱԿՈՎԻ", "ЦОВАКАЛ ИСАКОВИ"),
        ("ԴԱՎԹԱՇԵՆ-4", "ДАВТАШЕН-4"),
        ("ԷՋՄԻԱԾՆԻ", "ЭДЖМИАЦНИ"),
        ("ԳՅՈՒԼԻՔԵՎԽՅԱՆ", "ГЮЛИКЕВХЯН"),
        ("ԱՇՈՏ ՀՈՎՀԱՆՆԻՍՅԱՆ", "АШОТ ОВАННИСЯН"),
        ("ՆԺԴԵՀԻ ՀՐԱՊԱՐԱԿ", "НЖДЕИ РАПАРАК"),
        ("ԱԼԻԽԱՆՅԱՆ ԵՂԲԱՅՐՆԵՐԻ", "АЛИХАНЯН ЕГБАЙРНЕРИ"),
        ("ԱԶԱՏՈՒԹՅԱՆ", "АЗАТУТЯН"),
        ("ԳԱՅԻ", "ГАЙИ"),
        ("ՀԱՂԹԱՆԱԿԻ", "АГТАНАКИ"),
        ("ԽՆԿՈ-ԱՊՈՐ", "ХНКО-АПОР"),
        ("ՆՈՐԱԳՅՈՒՂ", "НОРАГЮГ"),
    ],
)
def test_to_cyrillic_writes_enas_russian(armenian: str, russian: str) -> None:
    """ENA's Russian page transliterates its Armenian letter by letter; 39 of the 42 paired rows
    of `docs/street-sources.md` come out the same, the others differ in ENA's own initials and
    first names."""
    assert to_cyrillic(armenian) == russian


@pytest.mark.parametrize("letter", ARMENIAN_LETTERS)
def test_every_armenian_letter_has_a_spelling(letter: str) -> None:
    for word in (letter, f"ա{letter}ա", f"{letter}ա"):
        latin, cyrillic = to_latin(word), to_cyrillic(word)
        assert latin.isascii()
        assert latin.isalpha()
        assert _ARMENIAN.search(cyrillic) is None
        assert cyrillic


# --- translit_key ------------------------------------------------------------------------------
E = "\N{CYRILLIC CAPITAL LETTER IE}"  # ENA's English page mixes it in
SAME = [
    # Armenian, ENA's Armenian, Russian and English, OSM's Russian and English
    pytest.param(("Գյուլիքևխյան", "ԳՅՈՒԼԻՔԵՎԽՅԱՆ", "ГЮЛИКЕВХЯН", f"GYULIQ{E}VKHYAN",
                  "Гюликевхяна", "Gyulikevkhyan"), id="gyulikevkhyan"),
    pytest.param(("Տիգրան Պետրոսյանի", "ՏԻԳՐԱՆ ՊԵՏՐՈՍՅԱՆ", f"TIGRAN P{E}TROSYAN",
                  "Тиграна Петросяна", "Tigran Petrosyan"), id="petrosyan"),
    pytest.param(("Աշոտ Հովհաննիսյան", "АШОТ ОВАННИСЯН", "ASHOT HOVHANNISYAN",
                  "Ашота Ованисяна"), id="hovhannisyan: ho, doubled letters"),
    pytest.param(("Վրթանես Փափազյան", f"VRTHAN{E}S PHAPHAZYAN", "Вртанеса Папазяна",
                  "Vrtanes Papazyan"), id="papazyan: th, ph"),
    pytest.param(("Գայի", "ГАЙИ", "GAYI", "Гая", "Gai"), id="gai: vowel stem"),
    pytest.param(("Շիրակի", "ШИРАКИ", "Ширака", "Shirak"), id="shirak: genitives"),
    pytest.param(("Վշտունու", "ВШТУНУ", "Вштуни", "Vshtuni"), id="vshtuni: genitive in u"),
    pytest.param(("Արգիշտի", "ԱՐԳԻՇՏԻԻ", "АРГИШТИИ", "Argishti"), id="argishti: double i"),
    pytest.param(("Մարշալ Բաբաջանյանի", "МАРШАЛ БАБАДЖАНЯН", "MARSHAL BABADJANYAN",
                  "Маршала Бабаджаняна", "Marshal Babajanyan"), id="babajanyan: dj"),
    pytest.param(("Բագրևանդի", f"BAGR{E}VANDI", "Багреванда", "Bagrevand"), id="bagrevand"),
    pytest.param(("Սասունցի Դավիթ", "САСУНЦИ ДАВИТ", "SASUNCI DAVITH"), id="sasuntsi: c"),
    pytest.param(("Նորքի 9", "НОРКИ 9", "NORQI 9"), id="norq: q, digits"),
    pytest.param(("Սայաթ-Նովայի", "Саят-Новы", "Sayat-Nova", "Саят-Нова"), id="sayat-nova"),
    pytest.param(("Ուրարտուի", "Урарту", "Urartu"), id="urartu: a final u in the name"),
    pytest.param(("Գոգոլի", "Гоголя", "Gogol", "GOGOLI"), id="gogol: soft genitive"),
    pytest.param(("Մկրտիչ", "Мкртыча", "Mkrtich"), id="mkrtich: yery"),
    pytest.param(("Պարույր", "Паруир", "Paruir"), id="paruyr: glide"),
    pytest.param(("Խորենացու", "Хоренаци", "Khorenatsi", "Xorenaci"),
                 id="khorenatsi: chat latin"),
    pytest.param(("Բաղրամյան", "Bagramian", "BAGHRAMYAN", "Баграмян", "Bagramyan"),
                 id="baghramyan: ian"),
    pytest.param(("Երևան", "Ереван", "Yerevan", "Erevan", "ԵՐԵՎԱՆ"), id="yerevan: ye"),
    pytest.param(("Հ. Թումանյան", "Г. Туманян", "H. Tumanyan"), id="a lone ho, an initial"),
    pytest.param(("Ո՞ւր", "Ուր", "Ur"), id="a mark inside a word joins it"),
]  # fmt: skip


@pytest.mark.parametrize("spellings", SAME)
def test_spellings_in_three_scripts_share_a_key(spellings: tuple[str, ...]) -> None:
    assert len({translit_key(spelling) for spelling in spellings}) == 1


@pytest.mark.parametrize(
    ("a", "b"),
    [
        pytest.param("Հաղթանակ 1", "Հաղթանակ 11", id="digits are not doubled letters"),
        pytest.param("Թումանյան", "Թամանյան", id="vowels"),
        pytest.param("Վարդան", "Վարդանանց", id="a longer name"),
        pytest.param("Ղազար", "Խազար", id="ghat, xeh"),
        pytest.param("Ցոլակ", "Չոլակ", id="tso, cha"),
        pytest.param("Շահումյան", "Սահումյան", id="sha, seh"),
        pytest.param("Վահան", "Վան", id="vowels a dropped ho joins stay two"),
        pytest.param("Մահարու", "Մառի", id="mahari is not marr"),
    ],
)
def test_different_names_keep_different_keys(a: str, b: str) -> None:
    assert translit_key(a) != translit_key(b)


@pytest.mark.parametrize(
    "name",
    [s for p in SAME for s in p.values[0]]
    + ["Mihai Eminescu", "Պրահայի", "Արմենուհի", "thch", "Լույս կա՞", ""]
    + ["Київ", "Мінськ", "ноўхн ыякбшче"]  # Ukrainian and Belarusian letters
    + ["\N{CYRILLIC SMALL LETTER GJE}", "\N{CYRILLIC SMALL LETTER IE WITH GRAVE}"]  # accented
    + ["a" + "i" * 998, "o" * 998 + "u", "ա" + "յի" * 499, "а" + "и" * 998, "a" + "yi" * 499],
)
def test_a_key_is_its_own_key(name: str) -> None:
    key = translit_key(name)
    assert translit_key(key) == key


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Բաղրամյան", "bagramyan"),
        ("Լույս կա՞", "luys ka"),
        ("T'umanyan", "tumanyan"),
        ("Խնկո-Ապոր", "khnko apor"),
        ("  -  ", ""),
        ("", ""),
    ],
)
def test_translit_key(name: str, key: str) -> None:
    assert translit_key(name) == key


def test_street_key_then_translit_key_meets_across_scripts() -> None:
    """Type words are `street_key`'s: composed, the three full names agree on key and type."""
    names = ["Մարշալ Բաղրամյան պողոտա", "проспект Маршала Баграмяна", "Marshal Baghramyan Avenue"]
    keys = {(translit_key(key.key), key.type) for key in map(street_key, names)}
    assert len(keys) == 1


def test_transliterations_keep_the_key_of_random_words() -> None:
    """Round trip on 3 000 seeded random words of 1 to 9 letters per script, idempotence on
    all: what `to_latin` and `to_cyrillic` write is found by the Armenian name's key."""
    rng = random.Random(18)  # noqa: S311 - reproducible test data, not a secret
    alphabets = (
        ARMENIAN_LETTERS,
        list("абвгдежзийклмнопрстуфхцчшщъыьэюя"),
        list("abcdefghijklmnopqrstuvwxyz"),
    )
    for alphabet in alphabets:
        for _ in range(3_000):
            word = " ".join(
                "".join(rng.choices(alphabet, k=rng.randint(1, 9)))
                for _ in range(rng.randint(1, 3))
            )
            key = translit_key(word)
            assert translit_key(key) == key, word
            if alphabet is ARMENIAN_LETTERS and not _HO_AFTER_DIGRAPH_LETTER.search(word.lower()):
                assert translit_key(to_latin(word)) == key, word
                assert translit_key(to_cyrillic(word)) == key, word


@pytest.mark.timed
@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param("ab" + "ya" * 10_000 + "x", id="ending run before a consonant"),
        pytest.param("th" * 10_000 + "ch", id="dropped h joining folds"),
        pytest.param("Հա" * 10_000, id="dropped capitals"),
        pytest.param("իա" * 10_000, id="ini + ayb"),
        pytest.param("Баграмяна " * 2_000, id="long text"),
        pytest.param("a" + "i" * 20_000, id="vowel run"),
        pytest.param("o" * 20_000 + "u", id="vowel run before u"),
        pytest.param("ա" + "յի" * 10_000, id="armenian yi runs"),
        pytest.param("\N{ARABIC LIGATURE SALLALLAHOU ALAYHE WASALLAM}" * 200_000,
                     id="long compatibility forms (quadratic nfkc)"),
    ],
)  # fmt: skip
def test_transliteration_runs_in_linear_time(hostile: str) -> None:
    """Regression (review, audit): the ending regex backtracked over a run of strippable
    letters (20 000 characters: 8 s), vowel runs took a fold pass per letter (13 s), and NFKC is
    quadratic on long compatibility forms (166 000 characters: 4.6 s); search text reaches this
    code."""
    started = time.perf_counter()
    translit_key(hostile)
    to_latin(hostile)
    to_cyrillic(hostile)
    assert time.perf_counter() - started < 0.5


def test_a_key_reads_the_first_max_key_text_characters() -> None:
    long = "Բաղրամյան " * 200
    assert translit_key(long) == translit_key(long[:MAX_KEY_TEXT])


@pytest.mark.parametrize("letter", [chr(code) for code in range(0x0400, 0x0530)], ids=ascii)
def test_every_cyrillic_letter_keeps_its_key(letter: str) -> None:
    """Regression (audit): an accented letter («ѓ») left its Cyrillic base letter in the key."""
    key = translit_key(f"ab{letter}cd")
    assert translit_key(key) == key


@pytest.mark.parametrize(
    "hostile",
    ["a" + "i" * 2_000, "i" * 2_000 + "a", "o" * 2_000 + "u", "a" + "yi" * 1_000, "th" * 1_000],
)
def test_the_folds_settle_within_their_passes(hostile: str) -> None:
    """Regression (audit): with vowels no longer folded, a vowel run lost one letter per pass
    (13 s for 20 000 characters); the ending strip hid the unsettled run in the key."""
    folded = translit._folded(hostile)
    assert translit._folded(folded) == folded


@pytest.mark.parametrize(
    ("latin", "armenian"),
    [
        ("Baghramyan poghota", "Բաղրամյան պողոտա"),
        ("Baghramyan poxota", "Բաղրամյան պողոտա"),
        ("Komitasi poghots", "Կոմիտասի փողոց"),
        ("Komitasi poxoc", "Կոմիտասի փողոց"),
        ("Abovyan p'oghots'", "Աբովյան փողոց"),
        ("Ghazar P\N{RIGHT SINGLE QUOTATION MARK}arpets\N{RIGHT SINGLE QUOTATION MARK}i poghots",
         "Ղազար Փարպեցու փողոց"),
        ("Saryan nrbantsk", "Սարյան նրբանցք"),
        ("Saryan nrbancq", "Սարյան նրբանցք"),
        ("Gogoli poxoci nrbancq", "Գոգոլի փողոցի նրբանցք"),
        ("Azatutyan poghotayi nrbantsq", "Ազատության պողոտայի նրբանցք"),
        ("Koryuni poxoci pakuxi", "Կորյունի փողոցի փակուղի"),
        ("Tbilisyan xchuxi", "Թբիլիսյան խճուղի"),
        ("Hanrapetutyan hraparak", "Հանրապետության հրապարակ"),
        ("Nor Norqi 1-in zangvac", "Նոր Նորքի 1-ին զանգված"),
        ("Nor Norqi 2-rd taghamas", "Նոր Նորքի 2-րդ թաղամաս"),
        ("Komitasi poghotz", "Կոմիտասի փողոց"),
        ("Tbilisyan khtchughi", "Թբիլիսյան խճուղի"),
        ("Mayisi 9-i poghots", "Մայիսի 9-ի փողոց"),
        ("Gogoli poxoci 4-rd nrb.", "Գոգոլի փողոցի 4-րդ նրբ."),
        ("Azatutyan poghotayi 1-in pak.", "Ազատության պողոտայի 1-ին փակ."),
        ("Sari Tagh 5-rd shark", "Սարի Թաղ 5-րդ շարք"),
        ("Sasunci Davit metroyi kayaran", "Սասունցի Դավիթ մետրոյի կայարան"),
    ],
)  # fmt: skip
def test_armenian_type_words_in_latin_letters(latin: str, armenian: str) -> None:
    """LUY-127: chat Latin kept «poghota» in the key and lost the type."""
    typed, stored = street_key(latin), street_key(armenian)
    assert typed.type is stored.type is not None
    assert translit_key(typed.key) == translit_key(stored.key)
