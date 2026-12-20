"""The house-number parser (LUY-020, D-048): what stands after a street's name → the houses.

`parse_houses(text)` reads ENA's forms and what people type, in Armenian, Russian or English:

- one house: «16», «30Ա», «9 բ», «1/2», «8/161/1», «20 շենք», «д. 5»; a list: «8,10»,
  «2,2Ա,2Բ,4,», «16.24», «20/1 և 22/2»; a range: «21-23», «32-73 առանձնատներ», «8-ից 12». A range
  is every number in it, on both sides of the street: ENA names no side and writes ranges from an
  even to an odd number. One that runs backwards («22-1») is the first number with an addition;
- a way before the house: the lane, dead end, row, street or section inside the named street or
  block («2 փակ. 6», «2 туп. 6», «2 հատված 33», «14ՓԱԿ») → `way`. It may be a street of its own:
  match "<street> <way>" first (`luyska.addresses.match`), and the street alone only when that
  finds nothing. A text about several ways («3, 4, 5 փողոցներ», «5, 2 նրբ. 6») is unread;
- part of a house (an entrance, a block of a building, a company in «») stays in its text;
- flats, and rooms of one building («20 հասցեի 67, 70 տարածքներ»), go: flats are personal data;
- nothing → no houses: the whole street.

Whatever is no house («կրպակ», a kiosk) or could be read in two ways is in `unread`, never
dropped: the resolver stores it as an `UnparsedLine` (`UNREADABLE_HOUSES`; at most its
`LINE_LENGTH`). `Houses.target_columns()` gives the `OutageTarget` columns. `HouseRange.exact` is
False when the text says more than the numbers do («30Ա», «1/2», «5 ԱՎՏ»): house 30 is then only
possibly meant (LUY-058).
"""

import re
import sys
from collections.abc import Iterator
from typing import Any, Final, NamedTuple

from luyska.addresses.normalize import INVISIBLE, type_word
from luyska.models.outage import HOUSE_TEXT_LENGTH, LINE_LENGTH
from luyska.models.text import one_line

__all__ = ["HouseRange", "Houses", "parse_houses"]


class HouseRange(NamedTuple):
    """Inclusive house numbers (one house: both equal) and the text they were read from."""

    house_from: int
    house_to: int
    house_text: str

    @property
    def exact(self) -> bool:
        """Whether the numbers say all the text does: «16» and «21-23», not «30Ա» or «22-1»; a
        range wider than any street («1-9999») is a slip of the pen."""
        numbers = _NUMBERS.fullmatch(self.house_text)
        return (
            numbers is not None
            and (self.house_from < self.house_to or numbers[1] is None)
            and self.house_to - self.house_from <= _MAX_WIDTH
        )


class Houses(NamedTuple):
    """What `parse_houses` read; all empty: no house named, the whole street."""

    way: str = ""
    ranges: tuple[HouseRange, ...] = ()
    unread: tuple[str, ...] = ()

    def target_columns(self, *, way_found: bool = False) -> list[dict[str, Any]]:
        """`house_from`, `house_to`, `house_text` and `partial` of the `OutageTarget` rows.

        One row per range; a row without houses for the whole street; none when nothing could be
        read. `way_found`: the target street is the way itself. Otherwise the way stays in
        `house_text` and the row is partial: it is house 6 of a lane, not of this street."""
        way = "" if way_found else self.way
        if not self.ranges:
            if self.unread:
                return []
            text = way[:HOUSE_TEXT_LENGTH] or None
            return [_row(None, None, text, partial=bool(way))]
        rows = []
        for house_from, house_to, text in self.ranges:
            full = f"{way} {text}".lstrip()
            rows.append(
                _row(
                    house_from,
                    house_to,
                    full if len(full) <= HOUSE_TEXT_LENGTH else text,
                    partial=bool(way),
                )
            )
        return rows


def _row(
    house_from: int | None, house_to: int | None, text: str | None, *, partial: bool
) -> dict[str, Any]:
    return {
        "house_from": house_from,
        "house_to": house_to,
        "house_text": text,
        "partial": partial,
    }


_MAX_WIDTH: Final = 500
# What NFKC would make of them (the whole text keeps its form): the one-dot leader typed for a
# period and full-width digits.
_FORMS: Final = {0x2024: "."} | {0xFF10 + digit: str(digit) for digit in range(10)}
_DASH: Final = (
    "[-\N{ARMENIAN HYPHEN}\N{HYPHEN}\N{NON-BREAKING HYPHEN}\N{FIGURE DASH}\N{EN DASH}\N{EM DASH}"
    "\N{HORIZONTAL BAR}\N{MINUS SIGN}\N{HORIZONTAL ELLIPSIS}]"
)
_LETTER: Final = r"[^\W\d_]"
_AND: Final = "(?:և|եւ|եվ)"
_ORDINAL_END: Final = rf"{_DASH}?(?:րդ|ին|й|я|ый|ая|st|nd|rd|th)(?!\w)"
# What may follow a number: one letter («30Ա», «9 բ», «9-Ա»), then parts after a slash.
_TAIL: Final = rf"(?:\s?{_DASH}?{_LETTER}(?!\w))?(?:/(?:[0-9]+{_LETTER}?|{_LETTER})(?!\w))*"


def _pattern(text: str) -> re.Pattern[str]:
    return re.compile(text, re.IGNORECASE)


_NUMBERS: Final = re.compile(rf"[0-9]+(?:\s*({_DASH})\s*[0-9]+)?")
_HOUSE: Final = re.compile(
    rf"([0-9]{{1,4}})(?![0-9]){_TAIL}(?:\s*{_DASH}\s*([0-9]{{1,4}})(?![0-9]){_TAIL})?"
)
_SEPARATOR: Final = _pattern(
    r"[,;\N{ARMENIAN FULL STOP}&]|(?<=[0-9])[.](?=[0-9])"
    rf"|(?<!\w)(?:{_AND}|ու|и|and)(?!\w)|(?<=[0-9]){_AND}(?=[0-9])"
)
# A number after a space is a house of its own («12 3»), unless a dash or slash joins it.
_NEXT_NUMBER: Final = re.compile(rf"(?<!{_DASH})(?<!/)\s(?=[0-9])")
_FROM_TO: Final = _pattern(
    rf"(?<=[0-9])(?:\s?{_DASH}?ից(?:\s+մինչ(?:և|եւ|եվ))?|\s+(?:մինչ(?:և|եւ|եվ)|по|до|to))\s+(?=[0-9])"
)
_ORDINAL: Final = _pattern(rf"(?<=[0-9]){_ORDINAL_END}")

# --- The way ------------------------------------------------------------------------------------
_WORD: Final = _pattern(rf"dead end|{_LETTER}+(?:/{_LETTER}+)*\.?")
_SECTIONS: Final = frozenset({"հատված", "հատվածի", "հատ", "հատ."})  # parts of a block
_PLURAL: Final = re.compile(r"(?<=\w{4})ն?եր(?:ի|ը|ն)?$")  # «փողոցներ», «թաղամասերի»
_PLURALS: Final = frozenset(
    {
        "переулки", "тупики", "кварталы", "массивы", "микрорайоны",
        "streets", "lanes", "avenues", "blocks",
    }
)  # fmt: skip
_WAY_NUMBER: Final = _pattern(rf"[0-9]+(?:/[0-9]+)?(?:{_ORDINAL_END})?\s*")

# --- What is set aside --------------------------------------------------------------------------
# A stand-in, one private-use character, keeps the numbers inside out of the reading.
_FIRST_STAND_IN: Final = 0xE000
_PRIVATE: Final = re.compile("[\ue000-\uf8ff]")
_QUOTED: Final = re.compile("«[^«»]*»")
# Bounded: tried at each word, an unbounded list made a 2 000-character text quadratic (the
# planned announcement's items are that long, LUY-026); no house has 30 entrances listed.
_NUMBER_LIST: Final = (
    rf"\d+(?:{_ORDINAL_END}|{_LETTER}(?!\w))?(?:\s?(?:[,/]|{_DASH}|{_AND})\s?"
    rf"\d+(?:{_ORDINAL_END}|{_LETTER}(?!\w))?){{0,30}}"
)
_ARTICLE: Final = "(?:ը|ն)?"  # «շենքերը», «մուտքերը»: the planned announcement's forms
_PART_WORD: Final = (
    rf"(?<!{_LETTER})(?:մուտք(?:եր)?{_ARTICLE}|հարկ(?:եր)?{_ARTICLE}|մասնաշենք|подъезды?|этажи?"
    rf"|корп(?:ус)?|к|стр"
    rf"|entrance|floor)(?!{_LETTER})\.?"
)
_PARTS: Final = (
    # «16 корп. 2»: one number, for 18 in «16 корп. 2, 18» is a house.
    _pattern(rf"(?<=\w)[\s,]*{_PART_WORD}\s?\d+(?:(?:/|{_DASH})\d+)?"),
    _pattern(rf"(?<=\w)\s{_NUMBER_LIST}\s?{_PART_WORD}"),  # «12 շենքի 1-ին, 2-րդ մուտքեր»
)

# --- What goes ----------------------------------------------------------------------------------
# «20 հասցեի 67, 70 տարածքներ»: rooms of house 20. Only numbers may stand between the two words.
_PREMISES: Final = _pattern(
    rf"(?<=\w)\s+(?:հասցեի|շենքի|տան)\s+(?:\d+{_LETTER}?(?:(?:/|{_DASH})\d+{_LETTER}?)*"
    rf"(?:\s?(?:,|{_AND})\s?|\s))+(?:տարածք|բնակարան)\w*"
)
# Flats go whole («кв. 5-7», «кв. 5/6»), in either order («12-5 кв»).
_FLAT_WORD: Final = (
    rf"(?<!{_LETTER})(?:բնակարան(?:ներ|ի)?|բնակ|բն|квартир[аыу]?|кв-?ра|кв|kv|bn|apartments?|apts?"
    rf"|flats?|unit)(?!{_LETTER})"
)
_FLAT_NUMBER: Final = rf"\d+(?:\s?(?:{_DASH}|/)\s?\w+)*(?:\s?{_LETTER}(?!\w))?"
_FLAT: Final = _pattern(rf"{_FLAT_WORD}[\s.:№#]*{_FLAT_NUMBER}")
_NUMBER_FLAT: Final = _pattern(rf"(?:[\s,/]|{_DASH})\d+\s?{_FLAT_WORD}")
_ANY_FLAT: Final = _pattern(_FLAT_WORD)
# «12 кв. 5, 7»: another flat or another house?
_FLAT_LIST: Final = _pattern(rf"{_FLAT.pattern}\s?,\s?\d+(?:$|\s?,)")
# Words for a house: they say nothing the number does not. «հասցներ» is ENA's own misspelling;
# the planned announcement adds the article («շենքերը»), what kind of house («սեփական»,
# «բնակելի», «բազմաբնակարանային»), dormitories and barracks. «թիվ» (number) counts only beside
# such a word: «թիվ 11 դպրոց» is a school.
_HOUSE_WORD: Final = _pattern(
    rf"(?:(?<!{_LETTER})(?:(?:շենք(?:եր)?|հասցե(?:ներ)?|հասցներ|առանձնատ(?:ուն|ներ)|տուն|տներ"
    rf"|հանրակացարան(?:ներ)?|բարակ(?:ներ)?){_ARTICLE}|սեփական|բնակելի|բազմաբնակարանային|дома?"
    rf"|здани[ея]|строени[ея]|houses?|buildings?|shen[qk]|tun)(?!{_LETTER})"
    rf"|(?<!\w)(?:(?:շ|տ|bldg)\.|(?:շ|д|no|n|sh|с|from)\.?(?=\s*[0-9])"
    rf"|թիվ(?=\s*[0-9]+{_LETTER}?\s*(?:շենք|տուն|հասցե|առանձնատ)))"
    rf"|[№#](?=\s*[0-9]))(?:\s?{_DASH}(?=\s?[0-9]))?"
)
_EDGES: Final = " .:«»\"'()"
_NOTHING: Final = _EDGES + ",;-"


def _is_way_word(word: str) -> bool:
    word = word.lower().replace("dead end", "dead-end")
    return len(word.rstrip(".")) > 1 and (word in _SECTIONS or type_word(word) is not None)


def _split_way(text: str) -> tuple[str, str] | None:
    """The way and what follows it; None when the text is about several ways, or has a number that
    belongs to no way before one («5 2 նրբ.», "12 near the bridge")."""
    end = 0
    for found in _WORD.finditer(text):
        word = found[0].lower()
        if word in _PLURALS or ((stem := _PLURAL.sub("", word)) != word and _is_way_word(stem)):
            return None
        if word == "st" and text[found.start() - 1 : found.start()].isdigit():
            continue  # "21st"
        if _is_way_word(word):
            end = found.end()
    way = text[:end]
    if _SEPARATOR.search(way):
        return None
    for number in _WAY_NUMBER.finditer(way):
        following = _WORD.match(way, number.end())
        if following is None or not _is_way_word(following[0]):
            return None
    return way, text[end:]


def _items(rest: str) -> Iterator[str]:
    """The entries of a list of houses, without words for a house and punctuation around them."""
    for part in _SEPARATOR.split(rest):
        item = " ".join(_HOUSE_WORD.sub(" ", part).split()).strip(_EDGES)
        if item[:1].isdigit():
            yield from (piece.strip(_EDGES) for piece in _NEXT_NUMBER.split(item))
        elif item:
            yield item


def _house(item: str) -> HouseRange | None:
    found = _HOUSE.match(item)
    if found is None or int(found[1]) == 0 or _ANY_FLAT.search(item):  # a flat in an unknown form
        return None
    house = int(found[1])
    return HouseRange(house, max(house, int(found[2] or 0)), item)


def parse_houses(text: str | None) -> Houses:
    """The houses `text` names (see the module docstring)."""
    text = one_line(INVISIBLE.sub("", text or ""), "houses", sys.maxsize) or ""
    text = _PRIVATE.sub(" ", text.translate(_FORMS))
    if not text.strip(_NOTHING):
        return Houses()
    if len(text) > LINE_LENGTH:  # no list of houses: a parser's mistake or a hostile text
        return Houses(unread=(text[:LINE_LENGTH],))
    aside: list[str] = []

    def set_aside(found: re.Match[str]) -> str:
        aside.append(found[0])
        return chr(_FIRST_STAND_IN + len(aside) - 1)

    def put_back(item: str) -> str:
        while (found := _PRIVATE.search(item)) is not None:  # a part may hold a quoted name
            item = item.replace(found[0], aside[ord(found[0]) - _FIRST_STAND_IN])
        return item

    split = _split_way(_QUOTED.sub(set_aside, text))
    if split is None or _FLAT_LIST.search(split[1]):
        return Houses(unread=(text,))
    way, rest = split
    named = bool(rest.strip(_NOTHING))
    # A comma for what goes: the text on both sides of it must not join («5 кв. 3-40»).
    for pattern in (_PREMISES, _FLAT, _NUMBER_FLAT):
        rest = pattern.sub(",", rest)
    for pattern in _PARTS:
        rest = pattern.sub(lambda found: f" {set_aside(found).strip()}", rest)
    rest = _ORDINAL.sub("", _FROM_TO.sub("-", rest))
    ranges: dict[str, HouseRange] = {}
    unread: list[str] = []
    for item in _items(rest):
        house = _house(item)
        shown = " ".join(put_back(item).split())
        if house is None or len(shown) > HOUSE_TEXT_LENGTH:
            unread.append(shown)
        else:
            ranges.setdefault(shown, house._replace(house_text=shown))
    if named and not ranges and not unread:
        return Houses(unread=(text,))  # only a flat or a word for a house: not the whole street
    return Houses(put_back(way), tuple(ranges.values()), tuple(unread))
