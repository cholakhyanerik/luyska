"""One wording for the English and Russian street names of the directory (LUY-128, D-044).

OpenStreetMap's editors name one thing in many ways ("Qanaker 5th Street 2nd lane", "Haghtanak
18-th street", "1st street Kharberd", «ул. Маршала Худякова 3-й переулок»). `worded()` rewrites
a name to the directory's way; it knows no street, only wording, and the places whose streets
OSM declines at random. Names set by hand are not rewritten: a test checks that they, and the
whole directory, are worded already.

- English: capitals ("Aram Street", small words aside), one word per type — Street, Avenue, Lane,
  Dead End, Square, Alley, Bridge, Passage, Line(s), Block, Metro Station — after the name in
  the Armenian order ("Kharberd 10th Street", "Nor Nork 1st Block"), ordinals as "3rd". Two
  words stay where Armenian has two: Highway and Road, and Microdistrict for «միկրոշրջան»
  (B-1 Block and B-1 Microdistrict are two places). Armenian names in «-յան» end in -yan.
- Russian: type words in small letters and in full, in front of the name («2-й переулок 4-й
  улицы Аван»; an adjective stays before its noun: «Северный проспект»), ordinals as «1-й»,
  «1-я»; «թաղամաս» is «квартал» («микрорайон» is «միկրոշրջան», «массив» «զանգված»). A place
  has one form in its streets and lanes («10-я улица Норагавит», `_RU_PLACES`, D-079).
- Both: words spelt as the overrides' `words` say, "A-B" without spaces, no commas.

A worded name is a fixed point: `worded(worded(x)) == worded(x)` (tests, with random names).
"""

import re
from collections.abc import Mapping
from typing import Final

from luyska.addresses.normalize import normalize_name
from luyska.languages import Language

__all__ = ["worded"]

_WORD: Final = re.compile(r"[^\W\d_]+")
_SPACED_HYPHEN: Final = re.compile(r"(?<=[^\W\d_]|\.) - (?=[^\W\d_])")
_GAP: Final = re.compile(r"[\s,]+")

# --- English ----------------------------------------------------------------------------------
_EN_TYPES: Final = {
    variant: word
    for word, variants in {
        "Street": "street str.",
        "Avenue": "avenue ave. av.",
        "Lane": "lane backstreet",
        "Dead End": "deadlock deadstreet deadend dead-end cul-de-sac",
        "Square": "square sq.",
        "Passage": "passage pass",
        "Block": "block district microdistrict massive massif taghamas",
    }.items()
    for variant in variants.split()
}
_EN_DEAD_END: Final = re.compile(r"(?<!\w)(?:dead end|cul de sac)(?!\w)", re.IGNORECASE)
_EN_SMALL: Final = frozenset({"and", "of", "the", "to"})
_EN_ORDINAL: Final = re.compile(r"(?<![\w/-])([0-9]{1,4})-?(?:st|nd|rd|th)(?!\w)", re.IGNORECASE)
# "Sari Tag 11 street"; not a block: «Ձոր 1 թաղամաս» is no ordinal.
_EN_BARE: Final = re.compile(r"(?<![\w/-])([0-9]{1,4}) (?=(?:Street|Lane|Dead End|Line)(?!\w))")
_EN_TYPE: Final = (
    r"(?:Street|Avenue|Lane|Dead End|Highway|Road|Square|Alley|Bridge|Passage|Lines?|Block"
    r"|Microdistrict|Station)(?!\w)"
)
_EN_TYPE_FIRST: Final = re.compile(
    rf"([0-9]+(?:st|nd|rd|th) Street)(?: of)?((?: (?!{_EN_TYPE}|of )[^0-9 ]+)+)"
)
_EN_BLOCK_NUMBER: Final = re.compile(r"([^0-9]+) (Block|Microdistrict) ([0-9]{1,4})")
_EN_BLOCK_FIRST: Final = re.compile(
    rf"(Block|Microdistrict) (?!{_EN_TYPE}|(?:and|of|the|to)(?!\S))(\S+)"
)
_EN_BLOCK: Final = re.compile(r"(?<!\w)Block(?!\w)")
_EN_SURNAME: Final = re.compile(r"(?<=[a-z])ian(ts)?(?!\w)")
_HY_SURNAME: Final = re.compile(r"յանց?(?:ի|ների)?(?!\w)")
_HY_MICRODISTRICT: Final = re.compile(r"(?<!\w)միկրոշրջան")


def _hyphens(name: str) -> str:
    """ "A - B" joined; a hyphen that joins nothing is left out: reordering would move it."""
    return " ".join(w for w in _SPACED_HYPHEN.sub("-", name).split() if w.strip("-"))


def _ordinal(number: str) -> str:
    n = int(number)
    suffix = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _english_word(word: str, first: bool) -> str:
    small = word.lower()
    if found := _EN_TYPES.get(small):
        return found
    if small == "st." and not first:  # else "St. Abgar"
        return "Street"
    if small in _EN_SMALL and not first:
        return small
    return word[0].upper() + word[1:]


def _english(name: str, name_hy: str, words: Mapping[str, str]) -> str:
    name = _EN_DEAD_END.sub("deadlock", _hyphens(name))
    name = _EN_ORDINAL.sub(lambda m: _ordinal(m[1]), name)
    name = " ".join(_english_word(word, i == 0) for i, word in enumerate(name.split()))
    if _HY_SURNAME.search(name_hy):
        name = _WORD.sub(
            lambda m: m[0] if m[0].lower() in words else _EN_SURNAME.sub(r"yan\1", m[0]), name
        )
    name = _EN_BARE.sub(lambda m: f"{_ordinal(m[1])} ", name)
    if found := _EN_TYPE_FIRST.fullmatch(name):
        place = found[2].strip()
        name = f"{place[0].upper()}{place[1:]} {found[1]}"
    elif found := _EN_BLOCK_NUMBER.fullmatch(name):
        name = f"{found[1]} {_ordinal(found[3])} {found[2]}"
    elif found := _EN_BLOCK_FIRST.fullmatch(name):
        name = f"{found[2]} {found[1]}"
    if _HY_MICRODISTRICT.search(name_hy):
        name = _EN_BLOCK.sub("Microdistrict", name)
    return name


# --- Russian ----------------------------------------------------------------------------------
_RU_ABBREVIATIONS: Final = {
    "ул": "улица", "пер": "переулок", "пр": "проспект", "просп": "проспект", "туп": "тупик",
    "пл": "площадь", "мкр": "микрорайон", "кварт": "квартал",
}  # fmt: skip
_RU_SHORT: Final = re.compile(
    r"(?<!\w)(ул|пер|просп|пр|туп|пл|мкр|кварт)[.\N{ONE DOT LEADER}]\s*", re.IGNORECASE
)
_RU_AVENUE: Final = re.compile(r"(?<!\w)пр-т(?!\w)", re.IGNORECASE)
_RU_TYPES: Final = (
    "улица|улицы|проспект|проспекта|переулок|переулка|тупик|тупика|площадь|площади|шоссе|проезд"
    "|проезда|аллея|аллеи|мост|квартал|квартала|микрорайон|микрорайона|массив|массива|дорога"
    "|автострада|линия|линии|ряд"
)
_RU_TYPE: Final = re.compile(rf"(?<![\w-])(?:{_RU_TYPES})(?![\w-])", re.IGNORECASE)
_RU_MASCULINE: Final = re.compile(r"(?<![\w-])([0-9]+)-?(?:ый|ой|ий|и)(?!\w)")
_RU_FEMININE: Final = re.compile(r"(?<![\w/-])([0-9/]+)-?(?:ая|ья)(?!\w)")
# After a lane the street it belongs to stands in the genitive; a masculine number before a
# street is a genitive's («тупик 11-й улица»), before an avenue its own («1-й проспект»).
_RU_OWNER: Final = re.compile(
    r"(?<![\w-])(?:(переулок|тупик|проезд) (?:на )?(улиц|проспект)[ае]?"
    r"|([0-9]+-й) (?:на )?(улиц)[ае])(?![\w-])"
)
_RU_LANE: Final = r"(?P<lane>(?:[0-9]+-й )?(?:переулок|тупик))"
_RU_NUMBERED: Final = r"(?P<number>[0-9]+а?)-я улица"
# A place or person: words that start with no digit, none of them a type word.
_RU_OF: Final = (
    rf"(?P<of>(?!(?:{_RU_TYPES})(?!\S))[^0-9 ][^ ]*(?: (?!(?:{_RU_TYPES})(?!\S))[^0-9 ][^ ]*)*)"
)
# The same, unless it ends in an adjective («Северный», «жилой»), which stays before its noun.
_RU_NOUN: Final = rf"{_RU_OF}(?<!ый)(?<!ий)(?<!илой)(?<!ая)(?<!яя)(?<!ое)(?<!ее)"
_RU_ORDER: Final = tuple(
    (re.compile(pattern), order)
    for pattern, order in (
        (f"{_RU_OF} {_RU_NUMBERED}", "{number}-я улица {of}"),
        (f"{_RU_OF} {_RU_NUMBERED} {_RU_LANE}", "{lane} {number}-й улицы {of}"),
        (f"{_RU_LANE} {_RU_OF} {_RU_NUMBERED}", "{lane} {number}-й улицы {of}"),
        (f"{_RU_LANE} {_RU_NUMBERED} {_RU_OF}", "{lane} {number}-й улицы {of}"),
        (f"{_RU_NUMBERED} {_RU_OF} {_RU_LANE}", "{lane} {number}-й улицы {of}"),
        (f"{_RU_LANE} {_RU_NUMBERED}", "{lane} {number}-й улицы"),
        (f"{_RU_NUMBERED} {_RU_LANE}", "{lane} {number}-й улицы"),
        (f"улица {_RU_OF} {_RU_LANE}", "{lane} улицы {of}"),
        (f"проспект {_RU_OF} {_RU_LANE}", "{lane} проспекта {of}"),
        (f"квартал {_RU_OF} {_RU_NUMBERED}", "{number}-я улица квартала {of}"),
        (f"{_RU_NOUN} {_RU_LANE}", "{lane} {of}"),
        (
            f"{_RU_NOUN} (?P<type>(?:[0-9]+-й )?(?:квартал|микрорайон|массив))",
            "{type} {of}",
        ),
        (f"{_RU_OF} (?P<type>(?:[0-9]+-я и )?[0-9]+-я лини[яи])", "{type} {of}"),
        (f"{_RU_NOUN} (?P<type>улица|проспект|шоссе|площадь|мост)", "{type} {of}"),
    )
)
_RU_LINES: Final = re.compile(r"(?<= и )([0-9]+-я) линия(?!\w)")
_RU_BLOCK: Final = re.compile(r"(?<!\w)(?:микрорайон|массив)(а?)(?!\w)")
_HY_BLOCK: Final = re.compile(r"(?<!\w)թաղամաս")
# Places OSM writes both ways right after the type word of a street or lane: the form to replace →
# the one to use. Undeclined, unless nearly all of a series is declined or the street's own name
# is, which its lanes follow (D-075, D-079). Other phrases keep theirs («шоссе Чарбаха»).
_RU_PLACES: Final = {
    "Айгестана": "Айгестан",
    "Арин Берда": "Арин Берд",
    "Джрашена": "Джрашен",
    "Канакера": "Канакер",
    "Неркин Чарбаха": "Неркин Чарбах",
    "Неркин Шенгавита": "Неркин Шенгавит",
    "Нор Ареша": "Нор Ареш",
    "Норагавита": "Норагавит",
    "Норка": "Норк",
    "Севана": "Севан",
    "Шенгавита": "Шенгавит",
    "Айгедзор": "Айгедзора",
    "Арцах": "Арцаха",
    "Мушаван": "Мушавана",
}
_RU_PLACE: Final = re.compile(
    rf"(?<![\w-])(улиц[аы]|проспекта?|переулок|тупик) ({'|'.join(_RU_PLACES)})\Z"
)


def _owner(found: re.Match[str]) -> str:
    before = found[1] or found[3]
    return f"{before} {'проспекта' if found[2] == 'проспект' else 'улицы'}"


def _russian(name: str, name_hy: str) -> str:
    name = _RU_SHORT.sub(lambda m: f"{_RU_ABBREVIATIONS[m[1].lower()]} ", name).strip()
    name = _hyphens(_RU_AVENUE.sub("проспект", name))
    name = _RU_FEMININE.sub(r"\1-я", _RU_MASCULINE.sub(r"\1-й", name))
    if "метро" in name.lower().split():  # «станция метро Площадь Республики» keeps the capital
        return name
    name = _RU_TYPE.sub(lambda m: m[0].lower(), name)
    name = _RU_LINES.sub(r"\1 линии", _RU_OWNER.sub(_owner, name))
    if _HY_BLOCK.search(name_hy):
        name = _RU_BLOCK.sub(r"квартал\1", name)
    for pattern, order in _RU_ORDER:
        if found := pattern.fullmatch(name):
            name = order.format(**found.groupdict())
            break
    return _RU_PLACE.sub(lambda m: f"{m[1]} {_RU_PLACES[m[2]]}", name)


def worded(name: str, name_hy: str, language: Language, words: Mapping[str, str]) -> str:
    """An English or Russian name in the directory's wording (module docstring). `name_hy` is
    the entry's Armenian name; `words` maps a spelling in small letters to the one to use, which
    maps to itself. Armenian names are the official ones: returned unchanged."""
    if language is Language.HY:
        return name
    name = _GAP.sub(" ", name).strip(" -")
    name = _WORD.sub(lambda m: words.get(m[0].lower(), m[0]), name)
    name_hy = normalize_name(name_hy)
    if language is Language.EN:
        return _english(name, name_hy, words)
    return _russian(name, name_hy)
