"""The street matcher (LUY-019, D-046): an Armenian street, block or station name as ENA writes it
→ the streets of the directory it may mean, best first, each with a confidence.

`load_matcher(session, city_id)` reads one city's Armenian names and aliases and builds the
index: build it once per run, then call `match(name)` per address. `sure_match(matches)` is the
one street a name certainly means, if there is one; several matches, or one below `SURE`, are
candidates: alert all of them as "possibly your address", never pick one silently.

Names are compared by `street_key()`: words, numbers, initials and the type word. The first step
that finds anything answers:

1. `NAME`: a street's own name; its words may stand in another order («ԱՎԵՏԻՍՅԱՆ ՄԻՆԱՍ 1»).
2. `ALIAS`: an old name or another spelling. An own name beats it, except a `directory` alias of
   the same type, which comes along: the build keeps one equal to another street's name only
   when it is marked `former`, a street renamed but for a segment that may keep the old name
   («ՁՈՐԱՓԻ» is Dzorap Street and Հնդկաստանի, most of the old one). For a text without a type word
   any street type counts as the same («ՍԱՐԱԼԱՆՋԻ 5»: a highway, or the street that is now another).
3. `SHORTENED`: the name without its first words; ENA drops first names («ԶԱՐՅԱՆ» is Նաիրի
   Զարյան). Numbers never go missing: «ՆՈՐՔ» is not Նորքի 9-րդ. A name without a type word is
   never shortened: it fits every type, so its last word alone, often a common noun («ԱՅԳԻ» of
   Օղակաձև այգի, «ՃԱՌԱԳԱՅԹ» of Հյուսիսային ճառագայթ), would catch any text. Nor do common words
   alone stand for a name (`_COMMON`): «Այգեգործական 3-րդ փողոց» is any horticultural area's.

A longer text never means a shorter name («ՍՈՍ ՍԱՐԳՍՅԱՆ» is not Սարգսյան): another person's street
would hide that this one is missing.

With initials («Գ. ՔՈՉԱՐ», ENA's two-letter «Հր.ՔՈՉԱՐ») the steps are: `NAME`, a street with
the same initials in its name, or one starting the other («Գ.» and OSM's «Գր. Հարությունյան»),
and with it `INITIALS`, streets whose first words start with them (Գևորգ Քոչար, not Երվանդ
Քոչար; «Հր.» Հրաչյա, not Հովհաննես); `SURNAME`, a street named by the surname alone, which is
never sure.

The type word must be the street's («փող.» is not the lane of that name); an alias without one has
its street's. A text without one («ԴԱՎԹԱՇԵՆ-4») takes every type, blocks first, as ENA leaves it
out for blocks and stations; when its exact hits are neither, shortened ones come along («ՆՈՐՔԻ 4»
is a street's old name and may be the 4th block of Նոր Նորք). An unnumbered lane of the street's
very name does not: «Շարուրի. 12, 14» is Շարուրի փողոց, not Շարուրի նրբանցք (`_without_own_ways`).
When no step finds anything, the steps run again with a related type (a street for an avenue),
then with one unknown word replaced by known words one letter away («ՉՈԼԱՔՅԱՆ» → Չոլագյան):
neither is sure.

`NUMBERED`, last of all: a typed name without a number that no street has is each numbered street
of its words and type («Կողբի փողոց»: Կողբի 1-ին and 2-րդ), never surely, even where there is
only one. Not where there are more than `_MAX_SERIES`: such a name is an area's («Նոր Արեշի
փողոց»: 43 streets), and "possibly" to all of them would be false for nearly everyone. Nor a
block's streets («Պետրոս Դուրյան թաղամաս 12-րդ փողոց» is no «Պետրոս Դուրյան փողոց»; `_in_series`).
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from enum import StrEnum
from typing import Final, NamedTuple

import sqlalchemy as sa
from sqlalchemy.orm import Session

from luyska.addresses.normalize import StreetKey, StreetType, name_words, street_key
from luyska.languages import Language
from luyska.models.address import NAME_LENGTH, AliasSource, Street, StreetAlias

__all__ = [
    "STREET_TYPES",
    "SURE",
    "WAY_TYPES",
    "How",
    "Match",
    "StreetMatcher",
    "StreetName",
    "load_matcher",
    "sure_match",
]


class How(StrEnum):
    """Which step found a match (see the module docstring)."""

    NAME = "name"
    ALIAS = "alias"
    INITIALS = "initials"
    SHORTENED = "shortened"
    SURNAME = "surname"
    NUMBERED = "numbered"


# Ranks, not measured probabilities: what matters is their order and the side of `SURE`.
CONFIDENCE: Final = {
    How.NAME: 1.0,
    How.ALIAS: 0.95,
    How.INITIALS: 0.9,
    How.SHORTENED: 0.85,
    How.SURNAME: 0.5,
    How.NUMBERED: 0.4,
}
SURE: Final = 0.8
_RELATED_TYPE: Final = 0.7  # factors
_RESPELLED: Final = 0.7
_MIN_RESPELLED: Final = 5  # letters: shorter words have too many neighbours
_MAX_RESPELLED: Final = 40  # an index entry per letter: an absurd name must not fill the memory

# Types people and ENA mix up; every other type stands alone.
STREET_TYPES: Final = frozenset(
    {StreetType.STREET, StreetType.AVENUE, StreetType.HIGHWAY, StreetType.ALLEY}
)
_LANES: Final = frozenset({StreetType.LANE, StreetType.PASSAGE})
# What a way of a street is: its lane, dead end, passage, row.
WAY_TYPES: Final = frozenset(
    {StreetType.LANE, StreetType.DEAD_END, StreetType.PASSAGE, StreetType.ROW}
)
# What ENA names without a type word.
_TYPELESS: Final = frozenset({StreetType.BLOCK, StreetType.STATION})

# Words of names that alone name nothing, as keys: "horticultural", "area" (ENA's «տար.» too),
# "residential", "first" written out.
_COMMON: Final = frozenset({"այգեգործական", "տարածք", "տար", "բնակել", "առաջին"})
# The most numbered streets a name without its number may mean: no street has more than 6
# numbered lanes in the directory, and nearly every longer series is an area's grid (Հաղթանակ
# 16, Նոր Արեշ 43).
_MAX_SERIES: Final = 6

type Words = tuple[str, ...]


class StreetName(NamedTuple):
    """One Armenian name of a street; `source` is None for its own name."""

    street_id: int
    name: str
    source: AliasSource | None = None


class Match(NamedTuple):
    street_id: int
    confidence: float
    how: How


def sure_match(matches: tuple[Match, ...]) -> int | None:
    """The street id when there is one match and it is sure."""
    if len(matches) == 1 and matches[0].confidence >= SURE:
        return matches[0].street_id
    return None


class _Entry(NamedTuple):
    street_id: int
    source: AliasSource | None
    type: StreetType | None
    words: Words
    numbers: Words
    initials: Words


def _split(key: str) -> tuple[Words, Words]:
    """The words of a `street_key()` key and, apart, those with a digit."""
    words: list[str] = []
    numbers: list[str] = []
    for word in key.split():
        (numbers if any(map(str.isdigit, word)) else words).append(word)
    return tuple(words), tuple(numbers)


def _deletions(word: str) -> Iterator[str]:
    """`word` and every text one letter shorter: words one edit apart share one of them."""
    yield word
    for i in range(len(word)):
        yield word[:i] + word[i + 1 :]


def _one_edit(a: str, b: str) -> bool:
    """Whether one letter added, dropped or replaced, or two neighbours swapped, makes `b`."""
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    a, b = a[start:], b[start:]
    while a and b and a[-1] == b[-1]:
        a, b = a[:-1], b[:-1]
    return max(len(a), len(b)) <= 1 or (len(a) == 2 and a == b[::-1])


def _initials_agree(a: Words, b: Words) -> bool:
    """One first name's initials: «Գ.» and OSM's «Գր.» agree, «Գր.» and «Գա.» do not."""
    return len(a) == len(b) and all(
        x.startswith(y) or y.startswith(x) for x, y in zip(a, b, strict=True)
    )


def _starts_with(words: Words, initials: Words) -> bool:
    return len(words) >= len(initials) and all(
        word.startswith(initial) for word, initial in zip(words, initials, strict=False)
    )


def _parent_name(name: str) -> tuple[str, bool]:
    """The street a way's `name` is of, and whether its type is named: up to the type word
    before the way's own («Մարշալ Բաղրամյան պողոտա» of «Մարշալ Բաղրամյան պողոտա 2-րդ
    նրբանցք»), else the words before the numbers of a name that ends in a way's type word
    («Բաղրամյան» of «Բաղրամյան 1-ին փակուղի»); "" otherwise."""
    if len(name) > NAME_LENGTH:
        return "", False
    words = name_words(name)
    typed = [i for i, (_, word_type) in enumerate(words) if word_type is not None]
    if len(typed) > 1:
        return " ".join(word for word, _ in words[: typed[-2] + 1]), True
    if not typed or typed[-1] != len(words) - 1 or words[-1][1] not in WAY_TYPES:
        return "", False  # «Ռուբինյանց փողոց նրբ»: «նրբ» without its period is no type word
    before = [word for word, _ in words[: typed[-1]]]
    while before and any(map(str.isdigit, before[-1])):
        before.pop()
    return (" ".join(before), False) if len(before) < len(words) - 1 else ("", False)


def _lone_letter(words: Words, numbers: Words) -> bool:
    """Whether a name is a letter without a number: no block's («Բ թաղամաս» is Malatia-Sebastia's
    as well as Nubarashen's; «Գ-3 թաղ.» is one block)."""
    return not numbers and all(len(word) == 1 for word in words)


def _in_series(name: str) -> bool:
    """Whether the number of `name` tells it from others of its words and type, so that ENA may
    leave it out («Տիգրան Մեծի պողոտա 1-ին նրբանցք»). Not a street's in the name of its lane («Նոր
    Արեշի 11-րդ փողոց նրբանցք»), nor one after a block: without it the words name the block."""
    words = name_words(name)
    number = next((i for i, (word, _) in enumerate(words) if any(map(str.isdigit, word))), None)
    if number is None:
        return False
    after = [word_type for _, word_type in words[number + 1 :] if word_type is not None]
    return len(after) <= 1 and all(t is not StreetType.BLOCK for _, t in words[:number])


class StreetMatcher:
    """An index over one city's names; lookups cost the same however many streets it has."""

    def __init__(self, names: Iterable[StreetName]) -> None:
        self._exact: defaultdict[tuple[Words, Words], list[_Entry]] = defaultdict(list)
        self._by_last: defaultdict[str, list[_Entry]] = defaultdict(list)  # last word
        # Streets with a name of one number, by its other words and type (`_in_series`).
        self._series: defaultdict[tuple[Words, StreetType], set[int]] = defaultdict(set)
        self._near: defaultdict[str, set[str]] = defaultdict(set)  # deletion → words
        self._vocabulary: set[str] = set()
        self._names: defaultdict[int, list[str]] = defaultdict(list)  # own and other names
        self._parents: dict[int, frozenset[int]] = {}  # `is_way_of`, read once per way
        names = list(names)
        for street_id, name, _ in names:
            self._names[street_id].append(name)
        keys = [(street_id, source, name, street_key(name)) for street_id, name, source in names]
        own_types = {street_id: key.type for street_id, source, _, key in keys if source is None}
        self._blocks = {
            i for i, street_type in own_types.items() if street_type is StreetType.BLOCK
        }
        self._bridges = {
            i for i, street_type in own_types.items() if street_type is StreetType.BRIDGE
        }
        for street_id, source, name, key in keys:
            if not key.key:
                continue
            words, numbers = _split(key.key)
            street_type = key.type or own_types.get(street_id)  # an alias may lack the type word
            entry = _Entry(street_id, source, street_type, words, numbers, key.initials)
            self._exact[tuple(sorted(words)), numbers].append(entry)
            if words:
                # An alias written as an address («Վարդանյան փողոց, Հաղթանակ թաղամաս») is found
                # whole only: its area is no surname, its street's name no first name (D-074).
                if source is None or "," not in name:
                    self._by_last[words[-1]].append(entry)
                if len(numbers) == 1 and street_type is not None and _in_series(name):
                    self._series[tuple(sorted(words)), street_type].add(street_id)
            self._vocabulary.update(words)
        for word in self._vocabulary:
            if len(word) <= _MAX_RESPELLED:
                for deletion in _deletions(word):
                    self._near[deletion].add(word)

    def match(self, name: str) -> tuple[Match, ...]:
        """The streets `name` may mean, the surest first (see the module docstring); none for a
        blank name or one no directory name can equal (over `NAME_LENGTH` characters)."""
        if len(name) > NAME_LENGTH:
            return ()
        key = street_key(name)
        if not key.key:
            return ()
        words, numbers = _split(key.key)
        family = next((f for f in (STREET_TYPES, _LANES) if key.type in f), frozenset())

        def same_type(entry: _Entry) -> bool:
            return key.type is None or entry.type is None or entry.type is key.type

        def related_type(entry: _Entry) -> bool:
            return entry.type in family

        for spellings, spelling_factor in (
            ((words,), 1.0),
            (self._respelled(words), _RESPELLED),
        ):
            for fits, type_factor in ((same_type, 1.0), (related_type, _RELATED_TYPE)):
                best: dict[int, tuple[Match, bool]] = {}
                for spelling in spellings:
                    found = self._find(spelling, numbers, key, fits)
                    if key.type is None and not numbers:
                        found = _without_own_ways(found)
                    for entry, how in found:
                        confidence = round(CONFIDENCE[how] * spelling_factor * type_factor, 2)
                        match = Match(entry.street_id, confidence, how)
                        known = best.get(entry.street_id)
                        if known is None or known[0].confidence < confidence:
                            best[entry.street_id] = match, entry.type is StreetType.BLOCK
                if best:
                    ranked = sorted(
                        best.values(),
                        key=lambda found: (-found[0].confidence, not found[1], found[0].street_id),
                    )
                    return tuple(match for match, _ in ranked)
        if numbers or key.initials or key.type is None or _lone_letter(words, numbers):
            return ()
        series = self._series.get((tuple(sorted(words)), key.type), set())
        if len(series) > _MAX_SERIES:
            return ()
        return tuple(Match(i, CONFIDENCE[How.NUMBERED], How.NUMBERED) for i in sorted(series))

    def fuller(self, name: str) -> tuple[Match, ...]:
        """Streets whose name is `name` with first words before it, of its type and initials, as
        `SHORTENED` matches by id, even where `match()` stops at a street of that very name: a
        bare «ՎԱՐԴԱՆՅԱՆ փող.» is Վարդանյան, but may be Գևորգ Վարդանյան (the resolver asks the
        announced district, LUY-027)."""
        if len(name) > NAME_LENGTH:
            return ()
        key = street_key(name)
        found = {
            e.street_id
            for e in self._longer(*_split(key.key))
            if (key.type is None or e.type is None or e.type is key.type)
            and _starts_with(e.words, key.initials)
        }
        return tuple(Match(i, CONFIDENCE[How.SHORTENED], How.SHORTENED) for i in sorted(found))

    def is_block(self, street_id: int) -> bool:
        return street_id in self._blocks

    def is_bridge(self, street_id: int) -> bool:
        return street_id in self._bridges

    def is_way_of(self, way_id: int, street_id: int) -> bool:
        """Whether the street `way_id` is a lane, dead end or the like of `street_id`: one of its
        names, up to the type word before its own, surely means `street_id` («Հրաչյա Աճառյան
        փողոց» of its 2nd dead end; «Բաղրամյան պողոտայի» of Ռաֆայել Լեմկինի փողոց, once the
        avenue's 1st dead end). "<street> <way>" matched alone loses the street's type and first
        names: «ԲԱՂՐԱՄՅԱՆ փող. 2 նրբ.» finds the 2nd lane of Մարշալ Բաղրամյան պողոտա, not of
        Բաղրամյան փողոց (LUY-027)."""
        if (parents := self._parents.get(way_id)) is None:
            found: set[int] = set()
            for name in self._names.get(way_id, ()):
                text, typed = _parent_name(name)
                matches = self.match(text) if text else ()
                if typed:  # the street's type is named: it must be sure
                    if (sure := sure_match(matches)) is not None:
                        found.add(sure)
                else:  # «Բաղրամյան 1-ին փակուղի»: any street of that name
                    found.update(m.street_id for m in matches)
            found.discard(way_id)
            parents = self._parents[way_id] = frozenset(found)
        return street_id in parents

    def _respelled(self, words: Words) -> tuple[Words, ...]:
        """`words` with the one unknown word replaced by each known word one letter away; the
        first letter stays."""
        unknown = [i for i, word in enumerate(words) if word not in self._vocabulary]
        if len(unknown) != 1 or len(words[unknown[0]]) < _MIN_RESPELLED - 1:
            return ()
        (i,) = unknown
        word = words[i]
        near = {known for deletion in _deletions(word) for known in self._near.get(deletion, ())}
        return tuple(
            (*words[:i], known, *words[i + 1 :])
            for known in sorted(near)
            if known[0] == word[0]
            and max(len(known), len(word)) >= _MIN_RESPELLED
            and _one_edit(known, word)
        )

    def _longer(self, words: Words, numbers: Words) -> Iterator[_Entry]:
        """The names that are `words` with first words before them; none for common words, no
        block for a letter alone."""
        if _COMMON.issuperset(words):  # no words at all, too
            return
        lone_letter = _lone_letter(words, numbers)
        for e in self._by_last.get(words[-1], ()):
            if (
                len(e.words) > len(words)
                and e.words[-len(words) :] == words
                and e.numbers == numbers
                and not (lone_letter and e.type is StreetType.BLOCK)
            ):
                yield e

    def _find(
        self, words: Words, numbers: Words, key: StreetKey, fits: Callable[[_Entry], bool]
    ) -> list[tuple[_Entry, How]]:
        """What the first step that finds anything finds (`key`: the text's initials and type)."""
        initials = key.initials
        same = [e for e in self._exact.get((tuple(sorted(words)), numbers), ()) if fits(e)]
        named = [e for e in same if _initials_agree(e.initials, initials)]
        exact = [(e, How.NAME) for e in named if e.source is None]
        if exact:
            types = {e.type for e, _ in exact}
            if key.type is None and types & STREET_TYPES:  # «Սարալանջի 5»: the highway or a street
                types |= STREET_TYPES
            former = [e for e in named if e.source is AliasSource.DIRECTORY and e.type in types]
            exact += [(e, How.ALIAS) for e in former]
        else:
            exact = [(e, How.ALIAS) for e in named]
        complete = not initials and (
            key.type is not None or any(e.type in _TYPELESS for e, _ in exact)
        )
        if not words or (exact and complete):  # a number alone («9 փող.») shortens nothing
            return exact
        longer = [
            e
            for e in self._longer(words, numbers)
            if e.type is not None  # it fits every type: «ԱՅԳԻ» is no Օղակաձև այգի (LUY-123)
            and fits(e)
        ]
        if not initials:  # `same` with initials: the text gives the surname without them
            partial = [e for e in same if e.initials] + longer
            return exact + [(e, How.SHORTENED) for e in partial]
        if found := exact + [(e, How.INITIALS) for e in longer if _starts_with(e.words, initials)]:
            return found
        return [(e, How.SURNAME) for e in same if not e.initials]


def _without_own_ways(found: list[tuple[_Entry, How]]) -> list[tuple[_Entry, How]]:
    """`found` without the lanes, dead ends and the like of a name that a street found has too:
    a text without a type word means the street («Շարուրի. 12», «Հ. ՀԱԿՈԲՅԱՆ 12»)."""
    streets = {frozenset(entry.words) for entry, _ in found if entry.type in STREET_TYPES}
    return [
        (entry, how)
        for entry, how in found
        if entry.type not in WAY_TYPES or frozenset(entry.words) not in streets
    ]


def load_matcher(session: Session, city_id: int) -> StreetMatcher:
    """The matcher of one city: the Armenian names and aliases of its streets (two queries)."""
    own = session.execute(
        sa.select(Street.id, Street.name_hy).where(Street.city_id == city_id).order_by(Street.id)
    )
    aliases = session.execute(
        sa.select(StreetAlias.street_id, StreetAlias.name, StreetAlias.source)
        .join(Street, Street.id == StreetAlias.street_id)
        .where(Street.city_id == city_id, StreetAlias.language == Language.HY)
        .order_by(StreetAlias.id)
    )
    return StreetMatcher([StreetName(*row) for row in (*own, *aliases)])
