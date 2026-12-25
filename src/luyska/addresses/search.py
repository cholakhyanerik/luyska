"""Street search while the user types (LUY-021, D-049): the beginning of a name in any of the
three languages and scripts → streets, best first.

`load_search(session, city_id)` reads one city's names and aliases and builds the index (about
0.4 s): keep it in memory and build it again when the directory changed. `search(query)` then
takes about a millisecond. For ENA's whole names use `luyska.addresses.match` instead: it says
how sure a match is, while a search offers choices to a person.

Every word of the query must begin a word of its own in one of the street's names, in any order
(«Тигр Мец», «Мец Тигр»). A word begins another one

- as written (`normalize_name`), whole words also with another ending: «Баг» and «Баграмян» of
  «Баграмяна»;
- by sound (`translit_prefixes`, whole words `translit_key`): "Bagrami" of «Բաղրամյան»;
- by a guess: an unfinished word may stop inside a digraph ("Z" of "Zh").

People type addresses, so not every word has to be in the name:

- type words choose the order, not the streets: «улица Комитаса» finds Komitas Avenue too, after
  any street of that name. Only a query of nothing else («площадь») lists a type;
- a number may be the house: «Абовяна 2» lists Abovyan Street beside the streets numbered 2 (an
  ordinal, «2-я улица Норка», is the street's: that one comes first);
- what follows a word for a house goes («дом 5», «корп. 2», «շենք 5»);
- when nothing is found, words go one by one until something is: the city, an unfinished ordinal
  or type word at the end («Абовяна ули»), then first names («Ованес Туманян», «Հ. Թումանյան»:
  the directory has streets named by the surname alone).

The order: guesses last; the query's type; numbers that only begin like the typed one («11» for
«1») later; own names before aliases, but for an alias typed in full («Հաղթանակի փողոց»); how the
words match (whole, beginnings, sounds); numbered streets and lanes nobody asked for later («Баг»
is Marshal Baghramyan Avenue before Bagratunyats Avenue 1st Lane); own names before the aliases
typed in full, unless an ordinal is typed and they hold more words; a name's first word before its
later ones; names with the number before those without; the same order of words; streets, then
blocks, squares and stations, then lanes and dead ends; a word as typed before another ending of
it; shorter names; the alphabet.
"""

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from heapq import nsmallest
from operator import itemgetter
from typing import Any, Final, NamedTuple

import sqlalchemy as sa
from sqlalchemy.orm import Session

from luyska.addresses.normalize import (
    StreetType,
    has_ordinal,
    name_words,
    starts_type_word,
    street_key,
    type_word,
)
from luyska.addresses.translit import translit_key, translit_prefixes
from luyska.languages import Language
from luyska.models.address import Street, StreetAlias

__all__ = ["MAX_QUERY", "Hit", "SearchName", "StreetSearch", "load_search"]

MAX_QUERY: Final = 100  # characters; longer ones find nothing
MAX_WORDS: Final = 8  # the longest name has 7
MAX_NAME_WORDS: Final = 10  # the rest of a name is not indexed: an absurd one must cost nothing
LIMIT: Final = 10
_WHOLE, _BEGINNING, _SOUND, _GUESS = range(4)  # how a word matches
_MIN_STEM: Final = 3  # letters of a word without its ending: "an" is Ani, Anna and Anush
_ENDINGS: Final = "аеиоуыэюяйьաեէըիոօւaeiouy"
_CITY_WORDS: Final = frozenset(
    {"г", "гор", "город", "ереван", "ք", "քաղաք", "երեվան", "city", "yerevan"}
)
_HOUSE_WORDS: Final = frozenset(
    {
        "дом", "д", "корп", "корпус", "к", "кв", "стр", "շենք", "շ", "տուն", "տ", "բն",
        "house", "building", "apt", "flat", "shenq", "tun",
    }
)  # fmt: skip
_FIRST, _LATER, _TYPE = range(3)  # which word of the name it is
_LAST_CHARACTER: Final = "\U0010ffff"
# Of one name: the street, then its block, square or station, or what has no type word (a park),
# then its lanes and dead ends.
_GROUP: Final[dict[StreetType | None, int]] = {
    None: 1,
    StreetType.SQUARE: 1, StreetType.BRIDGE: 1, StreetType.BLOCK: 1, StreetType.STATION: 1,
    StreetType.LANE: 2, StreetType.DEAD_END: 2, StreetType.PASSAGE: 2, StreetType.ROW: 2,
}  # fmt: skip
_PARTS: Final = 2


class SearchName(NamedTuple):
    street_id: int
    name: str
    alias: bool = False


class Hit(NamedTuple):
    """A street and its name that matched (an old name or another language's, to show beside it)."""

    street_id: int
    name: str


type _Place = tuple[int, int]  # a name's index and the word's index in it


class _Name(NamedTuple):
    """What the order needs to know of one name."""

    street_id: int
    name: str
    alias: bool
    type: StreetType | None
    words: tuple[str, ...]
    positions: tuple[int, ...]  # of the words
    plain: str  # without its type words
    length: int  # words, without its type words
    numbered: bool


def _is_number(word: str) -> bool:
    return word[0].isdigit()


def _bare(word: str) -> str:
    """`word` without the vowels of its ending («Гоголя», «Гоголь»), when enough is left."""
    bare = word.rstrip(_ENDINGS)
    return bare if len(bare) >= _MIN_STEM else word


def _without_house(words: list[str]) -> list[str]:
    """The words before «дом 5», «корп. 2», «շենք 5»."""
    for i in range(1, len(words) - 1):
        if words[i] in _HOUSE_WORDS and _is_number(words[i + 1]):
            return words[:i]
    return words


def _fewer(words: list[str]) -> Iterator[list[str]]:
    """`words`, then fewer and fewer of them (see the module docstring)."""
    yield words
    if 0 < len(rest := [word for word in words if word not in _CITY_WORDS]) < len(words):
        words = rest
        yield words
    while len(words) > 1 and (
        starts_type_word(words[-1])
        or words[-1] in _HOUSE_WORDS
        or (_is_number(words[-2]) and len(words[-1]) <= 2)  # «2-ր» of «2-րդ»
    ):
        words = words[:-1]
        yield words
    while sum(not _is_number(word) for word in words) > 1:
        first = next(i for i, word in enumerate(words) if not _is_number(word))
        words = words[:first] + words[first + 1 :]
        yield words


class _Words:
    """Sorted words with their places; finds those that begin with a text."""

    def __init__(self, places: dict[str, list[_Place]]) -> None:
        self._words = sorted(places)
        self._places = places

    def starting(self, text: str) -> Iterator[tuple[str, list[_Place]]]:
        start = bisect_left(self._words, text)
        end = bisect_left(self._words, text + _LAST_CHARACTER, start)
        for word in self._words[start:end]:
            yield word, self._places[word]


class StreetSearch:
    """An index over one city's names in every language."""

    def __init__(self, names: Iterable[SearchName]) -> None:
        self._names: list[_Name] = []
        written: defaultdict[str, list[_Place]] = defaultdict(list)
        for index, (street_id, name, alias) in enumerate(names):
            words = name_words(name)[:MAX_NAME_WORDS]
            own = [word for word, street_type in words if street_type is None]
            first = next((word for word in own if not _is_number(word)), None)
            positions = []
            for place, (word, street_type) in enumerate(words):
                written[word].append((index, place))
                if street_type is not None:
                    positions.append(_TYPE)
                else:  # a number is nowhere in particular
                    in_front = word == first or _is_number(word)
                    positions.append(_FIRST if in_front else _LATER)
            self._names.append(
                _Name(
                    street_id,
                    name,
                    alias,
                    street_key(name).type,
                    tuple(word for word, _ in words),
                    tuple(positions),
                    " ".join(own) or name,
                    len(own),
                    any(map(_is_number, own)),
                )
            )
        sounds: defaultdict[str, list[_Place]] = defaultdict(list)
        self._by_stem: defaultdict[str, list[_Place]] = defaultdict(list)
        self._by_bare: defaultdict[str, list[_Place]] = defaultdict(list)
        for word, places in written.items():
            self._by_bare[_bare(word)] += places
            if (sure := translit_prefixes(word)[0]) != ():
                sounds[sure[0]] += places
                self._by_stem[translit_key(word)] += places
        self._written, self._sounds = _Words(dict(written)), _Words(dict(sounds))

    def search(self, query: str, limit: int = LIMIT) -> tuple[Hit, ...]:
        """At most `limit` streets for what was typed so far, best first."""
        if len(query) > MAX_QUERY:
            return ()
        words = _without_house([word for word, _ in name_words(query)])
        if not words or len(words) > MAX_WORDS:
            return ()
        typed = [word for word in words if type_word(word) is not None]
        # The head's type («… փողոց 1-ին նրբանցք» is a lane), or that of «ул» without its period.
        street_type = street_key(query).type or (type_word(typed[-1]) if typed else None)
        ordinal = has_ordinal(query)
        found: dict[tuple[str, bool], dict[int, dict[int, int]]] = {}
        for named in _fewer([word for word in words if word not in typed] or words):
            asked = [(word, i == len(named) - 1) for i, word in enumerate(named)]
            for word in asked:
                if word not in found:
                    found[word] = self._find(*word)
            if hits := self._ranked(
                [(*a, found[a]) for a in asked], typed, street_type, ordinal, limit
            ):
                return hits
        return ()

    def _find(self, word: str, last: bool) -> dict[int, dict[int, int]]:
        """Where `word` begins a word: name → its word → how, the best way first."""
        found: defaultdict[int, dict[int, int]] = defaultdict(dict)

        def add(how: int, places: Iterable[_Place]) -> None:
            for name, place in places:
                found[name].setdefault(place, how)

        # One letter at the end is the beginning of a word, not yet a whole one.
        if not last or len(word) > 1 or _is_number(word):
            add(_WHOLE, self._by_bare.get(_bare(word), ()))
        if _is_number(word) and not last:
            return found  # a finished number begins no other
        for _, places in self._written.starting(word):
            add(_BEGINNING, places)
        sure, guesses = translit_prefixes(word)
        if sure and len(stem := translit_key(word)) >= _MIN_STEM:
            add(_SOUND, self._by_stem.get(stem, ()))
        for how, texts in ((_SOUND, sure), (_GUESS, guesses)):
            for text in texts:
                for _, places in self._sounds.starting(text):
                    add(how, places)
        return found

    def _ranked(
        self,
        asked: Sequence[tuple[str, bool, dict[int, dict[int, int]]]],
        typed: Sequence[str],
        street_type: StreetType | None,
        ordinal: bool,
        limit: int,
    ) -> tuple[Hit, ...]:
        """The streets with a name that has every word, or every word but the numbers, in order
        (see the module docstring). `asked`: the words, with what `_find` found for each."""
        best: dict[int, tuple[tuple[Any, ...], Hit]] = {}
        every = [found for _, _, found in asked]
        numbers = [found for word, _, found in asked if _is_number(word)]
        words = [found for word, _, found in asked if not _is_number(word)]
        named = not any(word in typed for word, *_ in asked)  # else a list of a type

        def consider(found: Sequence[dict[int, dict[int, int]]], *, without_number: bool) -> None:
            for index in set(found[0]).intersection(*found[1:]):
                name = self._names[index]
                if without_number and name.numbered:
                    continue
                match = _assign([places[index] for places in found], name.positions)
                if match is None:
                    continue
                aside = _GROUP.get(name.type) == _PARTS and name.type is not street_type
                other = sum(word not in name.words for word, *_ in asked if not _is_number(word))
                in_full = named and match[0] == _WHOLE and len(found) == name.length
                # Word for word, but for an ordinal's place: «8-я улица Норка» is «… Норк» too.
                in_full = in_full and not aside and (ordinal or not other)
                rank = (
                    match[0] == _GUESS,
                    street_type is not None and name.type is not street_type,
                    without_number and ordinal,
                    not without_number
                    and any(min(number[index].values()) != _WHOLE for number in numbers),
                    name.alias and not in_full,
                    match[0],
                    (name.numbered and not numbers) or aside,
                    # An own name that holds the ordinal typed among other words comes after an
                    # old name typed in full: «8-я улица Норк».
                    1 if name.alias else 2 * (ordinal and len(found) < name.length),
                    *match[:3],
                    without_number,
                    match[3],
                    # «Բ-1 միկրոշրջան» and «Բ-1 թաղամաս» are both blocks: the word decides.
                    sum(not any(w.startswith(word) for w in name.words) for word in typed),
                    _GROUP.get(name.type, 0),
                    # As typed before another ending: Armenuhi and Armen share a stem in Russian.
                    other,
                    len(name.positions),
                    name.plain,
                    name.street_id,
                )
                known = best.get(name.street_id)
                if known is None or rank < known[0]:
                    best[name.street_id] = rank, Hit(name.street_id, name.name)

        consider(every, without_number=False)
        if numbers and words:
            consider(words, without_number=True)
        return tuple(hit for _, hit in nsmallest(limit, best.values(), key=itemgetter(0)))


type _Score = tuple[int, int, int, int]


def _assign(options: Sequence[dict[int, int]], positions: Sequence[int]) -> _Score | None:
    """Gives every query word a word of its own in the name. The best way as (worst `how`, sum of
    `how`, sum of positions, words out of order); None when there is no way ("Nor Nork" in
    "Nork-Marash").

    Keeps the best way per set of words used and the last of them: trying every order would take
    seconds for a name of ten words that all begin with the letter typed."""
    if len(options) > len(positions):
        return None
    if len(options) == 1:
        return min((how, how, positions[place], 0) for place, how in options[0].items())
    for worst in range(_GUESS + 1):
        ways = {(0, -1): (0, 0, 0)}
        for places in options:
            longer: dict[tuple[int, int], tuple[int, int, int]] = {}
            for (used, last), (total, position, disorder) in ways.items():
                for place, how in places.items():
                    if how > worst or used >> place & 1:
                        continue
                    way = used | 1 << place, place
                    score = total + how, position + positions[place], disorder + (place < last)
                    if way not in longer or score < longer[way]:
                        longer[way] = score
            ways = longer
        if ways:
            return worst, *min(ways.values())
    return None


def load_search(session: Session, city_id: int) -> StreetSearch:
    """The search index of one city (two queries)."""
    own = session.execute(
        sa.select(Street.id, *(getattr(Street, f"name_{language}") for language in Language))
        .where(Street.city_id == city_id)
        .order_by(Street.id)
    )
    aliases = session.execute(
        sa.select(StreetAlias.street_id, StreetAlias.name)
        .join(Street, Street.id == StreetAlias.street_id)
        .where(Street.city_id == city_id)
        .order_by(StreetAlias.id)
    )
    return StreetSearch(
        [
            *(SearchName(street_id, name) for street_id, *names in own for name in names if name),
            *(SearchName(street_id, name, alias=True) for street_id, name in aliases),
        ]
    )
