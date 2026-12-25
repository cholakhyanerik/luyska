"""Build Yerevan's street directory from the raw OSM snapshot (LUY-124, D-037, D-042, D-043).

Reads the snapshot through `osm_snapshot.load()` only, applies `data/street_overrides.json`
(hand-made, always wins) and writes `src/luyska/addresses/data/yerevan_streets.json`, which
ships in the package. Prints the counts, the review list (what a person should look at) and the
difference from the committed file. OSM text is printed only through `osm_snapshot.show()`.

Districts are the 12 pinned boundaries (`fetch_streets.DISTRICT_SLUGS`): slug → names, OSM's
unless the overrides correct them. One without a name in hy, ru and en, or two of one name, stop
the build. Streets name their districts by slug.

An entry is one normalised Armenian name: every road, block or station that carries it.
- Roads: ways of `ROAD_CLASSES`; a name found only on other ways (footway, steps,
  construction, bus stop) is left out and listed.
- Blocks (`place=neighbourhood`, `addr:place`) and metro stations get their type word in
  hy/ru/en when the name has none, so a station never shares a name with its square.
- The Armenian name is `name:hy`, else an Armenian `name`; a name in another script is listed.
  ru and en are the most common `name:ru` / `name:en` of the entry's elements, in their own
  script and in the directory's wording (`street_wording.worded()`: type words, ordinals, word
  order, the overrides' `words`); a tie goes to the one that sounds like the Armenian name
  (`translit_key`).
- Address-only names (`addr:street` / `addr:place` values no element carries): one equal to an
  entry by `street_key()` key and type is its alias; else a new entry when it is Armenian, has a
  type word, names no settlement, stands on `MIN_ADDRESSES` addresses and neither shortens nor
  extends the name of an entry in the same district («Գեներալ Սաֆարյանի» of «Գեներալ Նվեր
  Սաֆարյանի»). The rest is listed.
- `old_name` / `alt_name` become aliases when every block or station of the entry carries them
  (every road, when it has only roads) and the name is no other place's: no entry has it now
  (key and type; a name without a type word equals any type), it shortens or extends no entry's
  name (ENA drops first names), and it is not the city or a district. A name left out so goes
  in all its languages.
- Districts: those of the elements, plus any with `MIN_ADDRESSES` addresses of the street.
- Slugs: an entry keeps the slug it has in the committed file (it is in URLs, and the seed
  updates by it); a new one gets its English name's, else `to_latin()` of the Armenian one; the
  overrides file wins. Two entries with one slug stop the build.

`data/street_overrides.json`: `{"about": …, "districts": {"<slug>": {…}}, "words":
{"<spelling>": {…}}, "streets": {"<Armenian name>": {…}}, "unidentified": {"<ENA's name>":
{…}}}`; `districts`, `words` and `unidentified` may be missing; every entry needs `why`, but an
unidentified one, which needs `seen` (where the name was published) and `tried` (what was
looked at, LUY-123): a name of a source that no directory entry may be given yet; the build
makes nothing of it, the matcher tests keep it labelled with no street and matching none.
Their fields:
- a district: any of `name_hy`, `name_ru`, `name_en`;
- a word, the one spelling to use in Russian or English names: `for` lists the spellings it
  replaces (none: the wording rules leave it alone);
- a street, by its name with its type word, shown as written there: `name_ru`, `name_en` (null:
  none), in the directory's wording (a test checks), `slug`, `merge` (names in the snapshot that
  mean this entry: their elements join it, the spellings become aliases), `aliases`, `districts`
  (slugs, added), `outside` (slugs of districts at whose edge the name is a neighbouring village's
  street: its elements and addresses there do not count), `at_edge` (slugs of districts at whose
  edge the street leaves the city and is Yerevan's all the same: `edge_streets.py` lists it no
  more; the build makes nothing of it), `drop` (true: no entry), `merge_in`
  (`{"<district slug>": [names]}`: as `merge`, but only the elements and addresses in that
  district, for a name that is another street's
  elsewhere: Nor Nork's «Հովհաննիսյան փողոց» is a way of Աշոտ Հովհաննիսյանի; the name is no alias
  unless `former` gives it), `former` (names that another entry still has: old
  ones on a leftover segment of a renamed street, or a source's name for this place, as ENA's
  «Դ. Վարուժանի փողոց» for Avan's Varuzhan block; aliases all the same, and the matcher returns
  both streets, D-046, D-061). A name the snapshot does not have makes a new entry
  if it has `districts`; naming an address-only value accepts it. An override that matches
  nothing is listed.

Usage: uv run python scripts/build_streets.py [--dry-run] [--limit N]
       [--snapshot PATH] [--overrides PATH] [--out PATH]
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field
from itertools import zip_longest
from pathlib import Path
from typing import Any, Final, NamedTuple

from fetch_streets import DEFAULT_OUT, DISTRICT_SLUGS, ROOT
from osm_snapshot import (
    DIFF_LIMIT,
    REVIEW_LIMIT,
    TOO_LONG,
    Element,
    Review,
    Snapshot,
    SnapshotError,
    character_problem,
    diff_summary,
    language_of,
    load,
    review_lines,
    show,
    slugify,
    sort_review,
)
from street_wording import worded

from luyska.addresses.normalize import INVISIBLE, StreetType, normalize_name, street_key
from luyska.addresses.translit import to_latin, translit_key
from luyska.languages import Language
from luyska.models.address import NAME_LENGTH, SLUG, SLUG_LENGTH
from luyska.models.text import one_line

OVERRIDES: Final = ROOT / "data" / "street_overrides.json"
DIRECTORY: Final = ROOT / "src" / "luyska" / "addresses" / "data" / "yerevan_streets.json"
MIN_ADDRESSES: Final = 3
SHOWN: Final = 5  # entries named in one review line
CELL: Final = (0.018, 0.0235)  # degrees of latitude and longitude: 2 km in Yerevan
COLLISIONS: Final = 20  # shared slugs named in the error
MAX_PIECES: Final = 10  # names read from one `old_name` / `alt_name` value (a;b;c)

# Ways with houses on them; links are the ramps of a road and carry its name. Not footway, steps,
# path, track, corridor, construction or bus_stop.
ROAD_CLASSES: Final = frozenset(
    {"unclassified", "residential", "living_street", "service", "pedestrian", "road"}
    | {
        f"{road}{suffix}"
        for road in ("motorway", "trunk", "primary", "secondary", "tertiary")
        for suffix in ("", "_link")
    }
)
HY, RU, EN = Language.HY, Language.RU, Language.EN
DISTRICT_OF: Final = {slug: relation for relation, slug in DISTRICT_SLUGS.items()}
# The type word of a block or station whose name has none.
_TYPED: Final = {
    StreetType.BLOCK: {HY: "{} թաղամաս", RU: "квартал {}", EN: "{} Block"},
    StreetType.STATION: {HY: "{} մետրոյի կայարան", RU: "станция метро {}", EN: "{} Metro Station"},
}
# Beside a district's name they still mean the district, as «թաղամաս» does («Կենտրոն վարչական
# շրջան»); in `street_key()` form.
_DISTRICT_WORDS: Final = frozenset(
    {"վարչական", "շրջան", "համայնք", "административный", "район", "община", "community"}
)
_NUMBER: Final = re.compile("[0-9]+")
_GLUE: Final = re.compile(
    "(?<=[^\\W\\d_])[/'`\N{MODIFIER LETTER TURNED COMMA}\N{MODIFIER LETTER APOSTROPHE}"
    "\N{MODIFIER LETTER REVERSED COMMA}\N{LEFT SINGLE QUOTATION MARK}"
    "\N{RIGHT SINGLE QUOTATION MARK}](?=[^\\W\\d_])"
)
_ONE_WORD: Final = re.compile(r"[^\W\d_]+")
_SEVERAL: Final = re.compile("[,;]")  # an address value of several names, or a whole address

HEAD: Final = {
    "about": "Districts, streets, blocks and metro stations of Yerevan. Built by "
    "scripts/build_streets.py from OpenStreetMap and data/street_overrides.json: never edit by "
    "hand.",
    "source": "OpenStreetMap",
    "attribution": "© OpenStreetMap contributors",
    "attribution_url": "https://www.openstreetmap.org/copyright",
    "license": "Open Database License (ODbL) 1.0",
    "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
}

# Review reasons of the build, most serious first; the loader's follow.
STALE: Final = "override that matches nothing in the snapshot"
HAND_CLASH: Final = "override alias that is another entry's name, left out"
FORMER_FREE: Final = "former name in the overrides that no other entry has, left out"
NO_ARMENIAN: Final = "no Armenian name, left out"
CLASH: Final = "old or alternative name that is another entry's name, left out"
SIMILAR: Final = "old or alternative name that shortens or extends another entry's, left out"
PARTIAL: Final = "old or alternative name on only some of the elements, left out"
SETTLEMENT: Final = "name of the city or a district, left out"
TOO_MANY: Final = f"more than {MAX_PIECES} names in one value, the rest left out"
FAR_APART: Final = "elements at least 2 km apart: several streets of one name?"
TWO_NAMES: Final = "name:hy used, but the plain name is another"
SHARED: Final = "alias of several entries, kept on each"
NEW_SIMILAR: Final = "new entry whose name shortens or extends another entry's"
VARIANTS: Final = "same key and type: spelling variants of one street?"
NO_TYPE: Final = "no type word"
TYPE_DIFFERS: Final = "type word other than the Armenian name's"
NUMBER_DIFFERS: Final = "numbers other than the Armenian name's"
WRONG_SCRIPT: Final = "not in the script of its language, left out"
ADDRESS_SIMILAR: Final = "address-only name that shortens or extends an entry's, left out"
ADDRESS_OLD: Final = "address-only name equal to an old name that was left out, left out"
ADDRESS_AMBIGUOUS: Final = "address-only name equal to several entries, left out"
ADDRESS_OTHER_TYPE: Final = "address-only name, kept beside an entry of another type"
ADDRESS_NO_TYPE: Final = "address-only name without a type word, left out"
ADDRESS_ODD: Final = "address value that is a settlement, a district or several names, left out"
ADDRESS_FEW: Final = f"address-only name on fewer than {MIN_ADDRESSES} addresses, left out"
OFF_ROAD: Final = "name only on ways that are not roads, left out"
BUILD_REASONS: Final = (
    STALE, HAND_CLASH, FORMER_FREE, SETTLEMENT, CLASH, SIMILAR, TOO_MANY, NO_ARMENIAN, PARTIAL,
    NEW_SIMILAR, SHARED, VARIANTS, FAR_APART, TWO_NAMES, NO_TYPE, NUMBER_DIFFERS, TYPE_DIFFERS,
    WRONG_SCRIPT, ADDRESS_SIMILAR, ADDRESS_OLD, ADDRESS_AMBIGUOUS, ADDRESS_OTHER_TYPE,
    ADDRESS_NO_TYPE, ADDRESS_ODD, ADDRESS_FEW, OFF_ROAD,
)  # fmt: skip

Norm = str
Entry = dict[str, Any]
Votes = dict[Language, Counter[str]]
DistrictNames = Mapping[int, Mapping[Language, str]]  # relation id → names set by hand
Words = Mapping[str, str]  # a spelling in small letters → the one to use, which maps to itself


class BuildError(ValueError):
    """The directory cannot be built; OSM text in the message went through `show()`."""


# --- Overrides --------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Override:
    name: str
    names: Mapping[Language, str | None] = field(default_factory=dict, hash=False)
    slug: str | None = None
    merge: tuple[str, ...] = ()
    merge_in: Mapping[int, tuple[str, ...]] = field(default_factory=dict, hash=False)
    aliases: tuple[str, ...] = ()
    former: tuple[str, ...] = ()
    districts: frozenset[int] = frozenset()  # relation ids
    outside: frozenset[int] = frozenset()  # the same
    at_edge: frozenset[int] = frozenset()  # the same
    drop: bool = False


class Unidentified(NamedTuple):
    """A source's name that no entry may be given yet, and why (LUY-123)."""

    name: str
    seen: str
    tried: str


class Overrides(NamedTuple):
    streets: tuple[Override, ...]
    districts: DistrictNames
    words: Words
    unidentified: tuple[Unidentified, ...] = ()


_NAME_FIELDS: Final = {"name_ru": RU, "name_en": EN}
_DISTRICT_FIELDS: Final = {"name_hy": HY, **_NAME_FIELDS}
_FIELDS: Final = frozenset(
    {"why", "slug", "merge", "merge_in", "aliases", "former", "districts", "outside", "at_edge"}
    | {"drop"}
    | _NAME_FIELDS.keys()
)


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """`json.loads` keeps the last of two equal keys without a word; an override would go."""
    found = dict(pairs)
    if len(found) < len(pairs):
        twice = next(key for key, count in Counter(key for key, _ in pairs).items() if count > 1)
        raise BuildError(f"{show(twice)} is there twice")
    return found


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    except BuildError as exc:
        raise BuildError(f"{path}: {exc}") from None
    except OSError as exc:
        raise BuildError(f"cannot read {path} ({exc.strerror or type(exc).__name__})") from None
    except ValueError, RecursionError:
        raise BuildError(f"{path} is not JSON") from None


def _name(value: object, where: str) -> str:
    if isinstance(value, str) and len(value) <= NAME_LENGTH and character_problem(value) is None:
        cleaned = one_line(INVISIBLE.sub("", value), where, sys.maxsize)
        if cleaned == value and 0 < len(normalize_name(value)) <= NAME_LENGTH:
            return value
    raise BuildError(f"{where}: not a clean name of at most {NAME_LENGTH} characters")


def _name_list(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise BuildError(f"{where}: not a list")
    names = tuple(_name(item, where) for item in value)
    for name in names:
        if language_of(name) is None:
            raise BuildError(f"{where}: {show(name)} is in no language's script")
    return names


def _fields(raw: object, known: Set[str], where: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise BuildError(f"{where}: not an object")
    if unknown := sorted(raw.keys() - known):
        raise BuildError(f"{where}: unknown field {show(unknown[0])}")
    if not (isinstance(raw.get("why"), str) and raw["why"].strip()):
        raise BuildError(f"{where}: why is missing")
    return raw


def _name_in(value: object, language: Language, where: str) -> str:
    name = _name(value, where)
    if language_of(name) is not language:
        raise BuildError(f"{where}: not in the script of its language")
    return name


def _district(slug: str) -> int:
    if slug not in DISTRICT_OF:
        raise BuildError(f"district override {show(slug)}: not the slug of a pinned district")
    return DISTRICT_OF[slug]


def _district_names(slug: str, raw: object) -> dict[Language, str]:
    where = f"district override {show(slug)}"
    fields = _fields(raw, {"why", *_DISTRICT_FIELDS}, where)
    return {
        language: _name_in(fields[key], language, f"{where}, {key}")
        for key, language in _DISTRICT_FIELDS.items()
        if key in fields
    }


def _words(raw: Mapping[str, object]) -> dict[str, str]:
    found: dict[str, str] = {}
    for word, value in raw.items():
        where = f"word {show(word)}"
        variants = _fields(value, {"why", "for"}, where).get("for", [])
        if not (isinstance(variants, list) and all(isinstance(v, str) for v in variants)):
            raise BuildError(f"{where}, for: not a list of words")
        language = language_of(word)
        for spelling in (word, *variants):
            if not _ONE_WORD.fullmatch(_name(spelling, where)):
                raise BuildError(f"{where}: {show(spelling)} is not one word")
            if language not in (RU, EN) or language_of(spelling) is not language:
                raise BuildError(f"{where}: {show(spelling)} is not Russian or English like it")
            if found.setdefault(spelling.lower(), word) != word:
                raise BuildError(f"{where}: {show(spelling)} has another spelling too")
    return found


def _override(name: str, value: object) -> Override:
    where = f"override {show(name)}"
    raw = _fields(value, _FIELDS, where)
    if language_of(_name(name, where)) is not HY:
        raise BuildError(f"{where}: the name is not Armenian")
    slug = raw.get("slug")
    if slug is not None and not _is_slug(slug):
        raise BuildError(f"{where}: slug is not lower-case Latin words joined by hyphens")
    districts, outside = raw.get("districts", []), raw.get("outside", [])
    at_edge = raw.get("at_edge", [])
    for key, slugs in (("districts", districts), ("outside", outside), ("at_edge", at_edge)):
        if not (
            isinstance(slugs, list)
            and all(isinstance(slug, str) and slug in DISTRICT_OF for slug in slugs)
        ):
            raise BuildError(f"{where}: {key} are not slugs of pinned districts")
    if not set(districts).isdisjoint(outside):
        raise BuildError(f"{where}: a district is both in districts and in outside")
    if not set(at_edge).isdisjoint(outside):
        raise BuildError(f"{where}: a district is both in at_edge and in outside")
    merge_in = raw.get("merge_in", {})
    if not (isinstance(merge_in, dict) and merge_in.keys() <= DISTRICT_OF.keys()):
        raise BuildError(f"{where}: merge_in is not names by slugs of pinned districts")
    drop = raw.get("drop", False)
    if not isinstance(drop, bool):
        raise BuildError(f"{where}: drop is not true or false")
    names: dict[Language, str | None] = {}
    for key, language in _NAME_FIELDS.items():
        if key in raw:
            blank = raw[key] is None
            names[language] = None if blank else _name_in(raw[key], language, f"{where}, {key}")
    return Override(
        name=name,
        names=names,
        slug=slug,
        merge=_name_list(raw.get("merge", []), f"{where}, merge"),
        merge_in={
            DISTRICT_OF[district]: _name_list(names, f"{where}, merge_in")
            for district, names in merge_in.items()
        },
        aliases=_name_list(raw.get("aliases", []), f"{where}, aliases"),
        former=_name_list(raw.get("former", []), f"{where}, former"),
        districts=frozenset(DISTRICT_OF[slug] for slug in districts),
        outside=frozenset(DISTRICT_OF[slug] for slug in outside),
        at_edge=frozenset(DISTRICT_OF[slug] for slug in at_edge),
        drop=drop,
    )


def _is_slug(value: object) -> bool:
    return (
        isinstance(value, str) and len(value) <= SLUG_LENGTH and SLUG.fullmatch(value) is not None
    )


def _unidentified(name: str, value: object) -> Unidentified:
    where = f"unidentified {show(name)}"
    if not isinstance(value, dict):
        raise BuildError(f"{where}: not an object")
    if unknown := sorted(value.keys() - {"seen", "tried"}):
        raise BuildError(f"{where}: unknown field {show(unknown[0])}")
    for key in ("seen", "tried"):
        if not (isinstance(value.get(key), str) and value[key].strip()):
            raise BuildError(f"{where}: {key} is missing")
    if language_of(_name(name, where)) is not HY:
        raise BuildError(f"{where}: the name is not Armenian")
    return Unidentified(name, value["seen"], value["tried"])


def read_overrides(path: Path = OVERRIDES) -> Overrides:
    raw = _read_json(path)
    optional = {"districts", "words", "unidentified"}
    if not (isinstance(raw, dict) and raw.keys() - optional == {"about", "streets"}):
        raise BuildError(
            f"{path}: not an object of about, districts, words, streets and unidentified"
        )
    districts, words = raw.get("districts", {}), raw.get("words", {})
    unidentified = raw.get("unidentified", {})
    for key, part in (
        ("districts", districts),
        ("words", words),
        ("streets", raw["streets"]),
        ("unidentified", unidentified),
    ):
        if not isinstance(part, dict):
            raise BuildError(f"{path}: {key} are not an object")
    return Overrides(
        tuple(_override(name, fields) for name, fields in raw["streets"].items()),
        {_district(slug): _district_names(slug, fields) for slug, fields in districts.items()},
        _words(words),
        tuple(_unidentified(name, fields) for name, fields in unidentified.items()),
    )


# --- Building blocks --------------------------------------------------------------------------
def kind_of(tags: Mapping[str, str]) -> StreetType | None:
    """STREET for a road, STATION, BLOCK, or None for another way (`OFF_ROAD`)."""
    if tags.get("highway") in ROAD_CLASSES:
        return StreetType.STREET
    if tags.get("railway") == "station" and tags.get("station") == "subway":
        return StreetType.STATION
    if tags.get("place") == "neighbourhood":
        return StreetType.BLOCK
    return None


def armenian_name(tags: Mapping[str, str]) -> str | None:
    for key in ("name:hy", "name"):
        if (name := tags.get(key)) is not None and language_of(name) is HY:
            return name
    return None


def with_type_word(name: str, kind: StreetType, language: Language) -> str:
    """A block's or station's name with its type word; a street's as it is."""
    if kind not in _TYPED or street_key(name).type is kind:
        return name
    return _TYPED[kind][language].format(name)


def elect(votes: Counter[str], name_hy: str) -> str | None:
    """The most common name — spellings with one norm vote together — and its most common
    spelling; a tie goes to the name that sounds like the Armenian one, then to the first in
    order (a build never depends on the order of the elements)."""
    if not votes:
        return None
    totals: Counter[str] = Counter()
    for name, count in votes.items():
        totals[normalize_name(name)] += count
    sound = _sound(name_hy)
    return min(
        votes,
        key=lambda name: (
            -totals[normalize_name(name)],
            _sound(name) != sound,
            normalize_name(name),
            -votes[name],
            name,
        ),
    )


def _apart(name: str) -> str:
    """`name` with words glued by an apostrophe or a slash taken apart: `street_key()` joins Latin
    letters at an apostrophe, so "Nor'Nork" would be no district."""
    return _GLUE.sub(" ", name)


def _sound(name: str) -> str:
    return translit_key(street_key(name).key)


def similar(one: str, other: str) -> bool:
    """Whether one `street_key()` key is the other with words left out, numbers aside:
    «սաֆարյան» and «նվեր սաֆարյան», not «քանաքեռ» and «քանաքեռ 14» or «9» and «նորք 9» (other
    streets)."""
    a, b = Counter(one.split()), Counter(other.split())
    if a - b and b - a:
        return False
    if all(map(_has_digit, a & b)):
        return False  # only a number in common
    return not any(map(_has_digit, (a - b) + (b - a)))


def _has_digit(word: str) -> bool:
    return any(char.isdigit() for char in word)


class Named(NamedTuple):
    norm: Norm  # of the entry
    type: StreetType | None


class NameIndex:
    """Entries by the `street_key()` key of their names."""

    def __init__(self) -> None:
        self._by_key: defaultdict[str, set[Named]] = defaultdict(set)
        self._by_word: defaultdict[str, set[str]] = defaultdict(set)  # word → keys

    def add(self, norm: Norm, name: str) -> None:
        key = street_key(name)
        if key.key:
            self._by_key[key.key].add(Named(norm, key.type))
            for word in key.key.split():
                self._by_word[word].add(key.key)

    def same(self, name: str, *, any_type: bool = False) -> set[Norm]:
        """Entries with the key and type of `name`; with `any_type`, a missing type word on
        either side equals every type."""
        key = street_key(name)
        return {
            norm
            for norm, found in self._by_key.get(key.key, ())
            if found is key.type or (any_type and (found is None or key.type is None))
        }

    def other_type(self, name: str) -> set[Norm]:
        key = street_key(name)
        return {norm for norm, found in self._by_key.get(key.key, ()) if found is not key.type}

    def similar(self, name: str) -> set[Norm]:
        """Entries whose key is `name`'s with words left out, or the reverse (`similar`; two such
        keys share a word), of one type; a missing type word on either side equals every type."""
        key = street_key(name)
        others = set().union(*(self._by_word.get(word, ()) for word in key.key.split()))
        return {
            norm
            for other in others
            if similar(key.key, other)
            for norm, found in self._by_key[other]
            if found is key.type or found is None or key.type is None
        }


def _votes() -> Votes:
    return {RU: Counter(), EN: Counter()}


@dataclass(slots=True)
class Group:
    """An entry in the making."""

    spellings: Counter[str] = field(default_factory=Counter)  # Armenian, all of one norm
    votes: Votes = field(default_factory=_votes)
    merged_votes: Votes = field(default_factory=_votes)  # of merged spellings: used when alone
    typed: defaultdict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    districts: set[int] = field(default_factory=set)
    elements: dict[str, StreetType] = field(default_factory=dict)  # ref → kind
    merged_elements: dict[str, StreetType] = field(default_factory=dict)
    cells: set[tuple[int, int]] = field(default_factory=set)  # `CELL` squares they lie in
    former: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)  # (ref, old names)
    names: dict[Language, str | None] = field(default_factory=dict)
    aliases: dict[Norm, str] = field(default_factory=dict)

    def covered_by(self, refs: set[str]) -> bool:
        """Whether `refs` hold every element that speaks for the entry: its blocks or stations
        (an old name sits on the block, not on the roads that share its name; and one road must
        not rename a block), else its roads. Merged spellings speak only when there is no
        other element: a stray way does not silence the street's old name."""
        own = self.elements or self.merged_elements
        places = {ref for ref, kind in own.items() if kind is not StreetType.STREET}
        return refs >= (places or own.keys())

    def scattered(self) -> bool:
        """Whether the elements lie in places that do not touch: at least one `CELL` apart."""
        left = set(self.cells)
        reached = [left.pop()] if left else []
        while reached:
            y, x = reached.pop()
            near = {(y + i, x + j) for i in (-1, 0, 1) for j in (-1, 0, 1)} & left
            left -= near
            reached.extend(near)
        return bool(left)


@dataclass(slots=True)
class Address:
    """An address value of one normalised Armenian name."""

    spellings: Counter[str] = field(default_factory=Counter)
    districts: Counter[int] = field(default_factory=Counter)

    @property
    def total(self) -> int:
        return self.districts.total()

    def sure_districts(self) -> set[int]:
        return {d for d, count in self.districts.items() if count >= MIN_ADDRESSES}


class Note(NamedTuple):
    """A review item whose entries' slugs are not known yet."""

    reason: str
    ref: str
    entries: tuple[Norm, ...]  # the first `SHOWN`
    more: int  # entries beyond them
    key: str
    text: str | None


class Built(NamedTuple):
    districts: dict[str, Entry]
    streets: dict[str, Entry]
    review: tuple[Review, ...]
    foreign: int  # address values that are not Armenian, dropped


class Builder:
    def __init__(
        self,
        snapshot: Snapshot,
        overrides: Iterable[Override],
        kept: Mapping[Norm, str],
        district_names: DistrictNames,
        committed: Mapping[str, Entry],
        words: Words,
    ) -> None:
        self.snapshot = snapshot
        self.districts = _districts(snapshot, district_names)
        self.kept = kept
        self.words = words
        self.unused_words = {small for small, word in words.items() if small != word.lower()}
        self.groups: dict[Norm, Group] = {}
        self.addresses: dict[Norm, Address] = {}
        self.off_road: dict[Norm, tuple[str, str]] = {}
        self.foreign = 0
        self.notes: list[Note] = []
        self.current = NameIndex()
        self.accepted = NameIndex()  # aliases
        self.by_hand = NameIndex()  # the overrides' aliases and merged spellings
        self.refused = NameIndex()  # old names left out
        # The city and its districts, each a target of its own: OSM's spellings, ours and the
        # committed ones (a district renamed in OSM does not free its name).
        self.settlements = {
            street_key(name).key
            for names in (
                *(
                    _own_names(tags)
                    for tags in (snapshot.city, *(d.tags for d in snapshot.districts))
                ),
                *(_names(entry) for entry in (*self.districts.values(), *committed.values())),
            )
            for name in names
        } - {""}
        self.overrides: dict[Norm, Override] = {}
        self.target: dict[Norm, Norm] = {}  # merged spelling → entry
        self.target_in: dict[tuple[Norm, int], Norm] = {}  # the same, in one district only
        self.merged: set[Norm] = set()  # merged spellings the snapshot has
        self.merged_in: set[tuple[Norm, int]] = set()  # the same, by district
        self.left_out: set[tuple[Norm, int]] = set()  # `outside` names the snapshot has
        for override in overrides:
            norm = normalize_name(override.name)
            if norm in self.overrides:
                raise BuildError(f"override {show(override.name)}: there under another spelling")
            self.overrides[norm] = override
        for norm, override in self.overrides.items():
            for variant in map(normalize_name, override.merge):
                if variant in self.overrides or self.target.get(variant, norm) != norm:
                    raise BuildError(
                        f"override {show(override.name)}: merges a name that has its own override"
                        " or another target"
                    )
                self.target[variant] = norm
            for district, variants in override.merge_in.items():
                for variant in map(normalize_name, variants):
                    if self.target_in.setdefault((variant, district), norm) != norm:
                        raise BuildError(
                            f"override {show(override.name)}: merges a name that has another"
                            " target in the same district"
                        )

    def note(
        self,
        reason: str,
        ref: str = "",
        *entries: Norm,
        key: str = "",
        text: str | None = None,
    ) -> None:
        more = max(0, len(entries) - SHOWN)
        self.notes.append(Note(reason, ref, entries[:SHOWN], more, key, text))

    def is_settlement(self, name: str) -> bool:
        for key in map(street_key, {name, _apart(name)}):
            words = " ".join(word for word in key.key.split() if word not in _DISTRICT_WORDS)
            if words in self.settlements and key.type in (None, StreetType.BLOCK):
                return True
        return False

    def typed(
        self, name: str, kind: StreetType, language: Language, ref: str, key: str
    ) -> str | None:
        """`with_type_word`, or None (listed) when that makes the name too long to store."""
        typed = with_type_word(name, kind, language)
        if max(len(typed), len(normalize_name(typed))) > NAME_LENGTH:
            self.note(TOO_LONG, ref, key=key, text=name)
            return None
        return typed

    def worded(
        self, text: str, name_hy: str, kind: StreetType, language: Language, ref: str
    ) -> tuple[str, str] | None:
        """A Russian or English name with its type word, as OSM has it and in the directory's
        wording; None (listed) when one is too long to store."""
        key = f"name:{language}"
        if (typed := self.typed(text, kind, language, ref, key)) is None:
            return None
        self.unused_words.difference_update(_ONE_WORD.findall(typed.lower()))
        name = worded(typed, name_hy, language, self.words)
        # The loader's checks again: abbreviations grow, long type words shrink, capitals change.
        problem = character_problem(name)
        if problem is None and max(len(name), len(normalize_name(name))) > NAME_LENGTH:
            problem = TOO_LONG
        if problem is None and language_of(name) is not language:
            problem = WRONG_SCRIPT
        if problem is not None:
            self.note(problem, ref, key=key, text=text)
            return None
        return typed, name

    # Reading the snapshot
    def read(self) -> None:
        seen: dict[str, tuple[Element, set[int]]] = {}
        for district in self.snapshot.districts:
            for element in district.elements:
                seen.setdefault(element.ref, (element, set()))[1].add(district.relation)
        for element, districts in seen.values():
            self.read_element(element, districts)
        for district in self.snapshot.districts:
            for address in district.addresses:
                if language_of(address.name) is not HY:
                    self.foreign += 1
                    continue
                kind = StreetType.BLOCK if address.key == "addr:place" else StreetType.STREET
                where = f"district {district.relation}"
                name = self.typed(address.name, kind, HY, where, address.key)
                if name is not None:
                    norm = self.entry_of(name, {district.relation})
                    if not self.counted(norm, {district.relation}):
                        continue
                    found = self.addresses.setdefault(norm, Address())
                    found.spellings[name] += address.count
                    found.districts[district.relation] += address.count

    def target_of(self, norm: Norm, districts: Set[int]) -> Norm:
        """The norm of the entry a name belongs to: its own, or the one it is merged into; by a
        `merge_in` when every district of the element (or address) says the same."""
        here = {self.target_in.get((norm, district)) for district in districts}
        only = here.pop() if len(here) == 1 else None
        return only if only is not None else self.target.get(norm, norm)

    def entry_of(self, name: str, districts: Set[int]) -> Norm:
        """`target_of` a name the snapshot has."""
        norm = normalize_name(name)
        if (target := self.target_of(norm, districts)) != norm:
            self.merged.add(norm)
            self.merged_in.update((norm, district) for district in districts)
        return target

    def counted(self, norm: Norm, districts: Set[int]) -> set[int]:
        """`districts` without those where an override says the name is a village's; a way that
        touches such a district and another is the other's only."""
        override = self.overrides.get(norm)
        outside = districts & override.outside if override is not None else set()
        self.left_out.update((norm, district) for district in outside)
        return set(districts - outside)

    def read_element(self, element: Element, districts: set[int]) -> None:
        tags, ref = element.tags, element.ref
        kind, name = kind_of(tags), armenian_name(tags)
        if kind is None:
            if name is not None:
                self.off_road.setdefault(normalize_name(name), (ref, name))
            return
        if name is None:
            if found := next((k for k in ("name", "name:hy") if k in tags), None):
                self.note(NO_ARMENIAN, ref, key=found, text=tags[found])
            return
        name = self.typed(name, kind, HY, ref, "name")
        if name is None:
            return
        norm = self.entry_of(name, districts)
        if not (counted := self.counted(norm, districts)):
            return
        if norm not in self.overrides and self.is_settlement(name):
            self.note(SETTLEMENT, ref, text=name)
            return
        plain = tags.get("name", "")
        if language_of(plain) is HY:
            plain_norm = normalize_name(with_type_word(plain, kind, HY))
            if self.target_of(plain_norm, districts) != norm:
                self.note(TWO_NAMES, ref, key="name", text=plain)
        own = norm == normalize_name(name)
        group = self.groups.setdefault(norm, Group())
        if own:
            group.spellings[name] += 1
        votes = group.votes if own else group.merged_votes
        for language in (RU, EN):
            key = f"name:{language}"
            if (text := tags.get(key)) is None:
                continue
            if language_of(text) is not language:
                self.note(WRONG_SCRIPT, ref, key=key, text=text)
            elif (found := self.worded(text, name, kind, language, ref)) is None:
                continue
            elif norm not in self.overrides and any(map(self.is_settlement, found)):
                self.note(SETTLEMENT, ref, key=key, text=text)
            else:
                votes[language][found[-1]] += 1
                group.typed[found[-1]].add(found[0])  # as OSM spells it
        group.districts |= counted
        (group.elements if own else group.merged_elements)[ref] = kind
        group.cells.add((int(element.lat / CELL[0]), int(element.lon / CELL[1])))
        for base in ("old_name", "alt_name"):
            group.former += [(ref, names) for names in self.former_names(tags, base, kind, ref)]

    def former_names(
        self, tags: Mapping[str, str], base: str, kind: StreetType, ref: str
    ) -> list[tuple[str, ...]]:
        """The old or alternative names of an element, each in all its languages: «a;b» holds
        two, in the same order in every language."""
        columns: list[list[str | None]] = []
        for key in (base, *(f"{base}:{language}" for language in Language)):
            column: list[str | None] = []
            pieces = tags.get(key, "").split(";")
            if len(pieces) > MAX_PIECES:
                self.note(TOO_MANY, ref, key=key, text=tags[key])
            for text in pieces[:MAX_PIECES]:
                name = None
                if normalize_name(text):
                    if (language := language_of(text)) is None:
                        self.note(WRONG_SCRIPT, ref, key=key, text=text)
                    else:
                        name = self.typed(text.strip(), kind, language, ref, key)
                column.append(name)
            columns.append(column)
        rows = (tuple(dict.fromkeys(filter(None, row))) for row in zip_longest(*columns))
        return [row for row in rows if row]

    # Names and overrides
    def apply_overrides(self) -> None:
        for norm, override in self.overrides.items():
            address = self.addresses.get(norm)
            if override.drop:
                if self.groups.pop(norm, None) is None and address is None:
                    self.note(STALE, "overrides", text=override.name)
                continue
            if norm not in self.groups:
                if address is None and not override.districts:
                    self.note(STALE, "overrides", text=override.name)
                    continue
                self.groups[norm] = Group()
                if address is not None:
                    self.groups[norm].districts |= address.sure_districts() or set(
                        address.districts
                    )
            self.groups[norm].districts |= override.districts

    def choose_names(self) -> None:
        for norm, group in self.groups.items():
            override = self.overrides.get(norm)
            if override is not None:
                name_hy = override.name
            else:
                name_hy = min(group.spellings, key=lambda name: (-group.spellings[name], name))
            group.names[HY] = name_hy
            for language in (RU, EN):
                votes = group.votes[language] or group.merged_votes[language]
                group.names[language] = name = elect(votes, name_hy)
                # What OSM calls it stays the entry's, whatever the wording or a hand makes of
                # it: no other street may take that spelling as an old name.
                for spelling in {name, *group.typed[name]} if name else ():
                    self.current.add(norm, spelling)
            if override is not None:
                group.names.update(override.names)
            self.index_names(norm, group)

    def index_names(self, norm: Norm, group: Group) -> None:
        for name in filter(None, group.names.values()):
            self.current.add(norm, name)

    # Aliases
    def add_alias(self, norm: Norm, name: str) -> None:
        group = self.groups[norm]
        alias = normalize_name(name)
        if alias not in map(normalize_name, filter(None, group.names.values())):
            group.aliases.setdefault(alias, name)
            self.accepted.add(norm, name)

    def choose_aliases(self) -> None:
        for norm, override in self.overrides.items():
            if norm not in self.groups:
                continue
            for name in (*override.merge, *override.aliases):
                others = self.current.same(name)
                if others and norm not in others:
                    self.note(HAND_CLASH, "", norm, *sorted(others), text=name)
                else:
                    self.add_alias(norm, name)
                    self.by_hand.add(norm, name)
            for name in override.former:
                if self.current.same(name) - {norm}:
                    self.add_alias(norm, name)
                    self.by_hand.add(norm, name)
                else:  # an ordinary alias, or the leftover segment is gone
                    self.note(FORMER_FREE, "", norm, text=name)
        for norm, group in self.groups.items():
            self.choose_former_names(norm, group)

    def forms(self, norm: Norm, name: str) -> set[str]:
        """The name as it is and in the directory's wording: entries are indexed by the latter,
        so OSM's spelling of a current name («Qanaqer 5th street») would look free."""
        language = language_of(name) or HY
        name_hy = self.groups[norm].names[HY] or ""
        return {name, _apart(name), worded(name, name_hy, language, self.words)}

    def former_name_problem(self, norm: Norm, name: str) -> bool:
        """Whether an old name is another place's: lists it. ENA drops first names, so a short
        form («Մաշտոցի պողոտա») belongs to the street it shortens."""
        forms = self.forms(norm, name)
        if any(map(self.is_settlement, forms)):
            self.note(SETTLEMENT, "", norm, text=name)
        elif others := set().union(
            *(index.same(f, any_type=True) for f in forms for index in (self.current, self.by_hand))
        ) - {norm}:
            self.note(CLASH, "", norm, *sorted(others), text=name)
        elif others := set().union(*map(self.current.similar, forms)) - {norm}:
            self.note(SIMILAR, "", norm, *sorted(others), text=name)
        else:
            return False
        return True

    def choose_former_names(self, norm: Norm, group: Group) -> None:
        refs: defaultdict[Norm, set[str]] = defaultdict(set)  # elements that carry the name
        linked: defaultdict[Norm, set[Norm]] = defaultdict(set)  # its other languages
        spelling: dict[Norm, str] = {}
        for ref, names in group.former:
            norms = [normalize_name(name) for name in names]
            for name, alias in zip(names, norms, strict=True):
                refs[alias].add(ref)
                linked[alias].update(norms)
                spelling[alias] = min(name, spelling.get(alias, name))
        clashing = {
            alias
            for alias, name in sorted(spelling.items())
            if alias not in group.aliases and self.former_name_problem(norm, name)
        }
        own = {normalize_name(name) for name in group.names.values() if name}
        for alias, name in sorted(spelling.items()):
            if alias in own or alias in group.aliases:
                continue
            if linked[alias] & clashing:
                self.refused.add(norm, name)
            elif not group.covered_by(set().union(*(refs[other] for other in linked[alias]))):
                self.note(PARTIAL, "", norm, text=name)
                self.refused.add(norm, name)
            else:
                self.add_alias(norm, name)

    # Address-only names
    def read_addresses(self) -> None:
        # The most used spelling first: it names the entry, the others become its aliases.
        for norm, address in sorted(self.addresses.items(), key=lambda a: (-a[1].total, a[0])):
            if (group := self.groups.get(norm)) is not None:
                group.districts |= address.sure_districts()
            elif norm not in self.overrides:  # dropped by hand
                self.read_address(norm, address)

    def read_address(self, norm: Norm, address: Address) -> None:
        name = min(address.spellings, key=lambda text: (-address.spellings[text], text))
        key = street_key(name)
        where = f"{address.total} addresses"
        enough = address.total >= MIN_ADDRESSES
        if _SEVERAL.search(name) or self.is_settlement(name):
            self.note(ADDRESS_ODD, where, text=name)
        elif owners := self.current.same(name) or self.accepted.same(name):
            if len(owners) > 1:
                self.note(ADDRESS_AMBIGUOUS, where, *sorted(owners), text=name)
            elif enough:
                (owner,) = owners
                self.add_alias(owner, name)
                self.groups[owner].districts |= address.sure_districts()
        elif not enough:
            self.note(ADDRESS_FEW, where, text=name)
        elif key.type is None or not key.key:
            self.note(ADDRESS_NO_TYPE, where, *sorted(self.current.other_type(name)), text=name)
        elif owners := self.refused.same(name, any_type=True):
            self.note(ADDRESS_OLD, where, *sorted(owners), text=name)
        elif owners := {
            owner
            for owner in self.current.similar(name)
            if self.groups[owner].districts & address.districts.keys()
        }:
            self.note(ADDRESS_SIMILAR, where, *sorted(owners), text=name)
        else:
            if owners := self.current.other_type(name):
                self.note(ADDRESS_OTHER_TYPE, where, norm, *sorted(owners), text=name)
            group = Group(names={HY: name, RU: None, EN: None})
            group.districts |= address.sure_districts() or set(address.districts)
            self.groups[norm] = group
            self.index_names(norm, group)

    # Checks and output
    def check(self) -> None:
        by_key: defaultdict[tuple[str, StreetType | None], list[Norm]] = defaultdict(list)
        by_alias: defaultdict[tuple[str, StreetType | None], dict[Norm, str]] = defaultdict(dict)
        for norm, group in sorted(self.groups.items()):
            name_hy = group.names[HY] or ""
            key = street_key(name_hy)
            if key.key:
                by_key[key.key, key.type].append(norm)
            for alias in group.aliases.values():
                by_alias[street_key(alias)[:2]].setdefault(norm, alias)
            if key.type is None:
                self.note(NO_TYPE, "", norm, text=name_hy)
            # ENA drops first names: such an entry takes the short form from the other street.
            if norm not in self.kept and (others := self.current.similar(name_hy) - {norm}):
                self.note(NEW_SIMILAR, "", norm, *sorted(others), text=name_hy)
            if group.scattered():
                self.note(FAR_APART, "", norm, text=name_hy)
            by_hand = override.names if (override := self.overrides.get(norm)) else {}
            for language in (RU, EN):
                name = group.names[language]
                if name is None or language in by_hand:
                    continue
                where = f"name:{language}"
                if sorted(_NUMBER.findall(name)) != sorted(_NUMBER.findall(name_hy)):
                    self.note(NUMBER_DIFFERS, "", norm, key=where, text=name)
                if key.type is not None and street_key(name).type is not key.type:
                    self.note(TYPE_DIFFERS, "", norm, key=where, text=name)
        for norms in by_key.values():
            if len(norms) > 1:
                self.note(VARIANTS, "", *norms, text=self.groups[norms[0]].names[HY])
        for (alias_key, _), aliases in by_alias.items():
            if alias_key and len(aliases) > 1:
                self.note(SHARED, "", *aliases, text=next(iter(aliases.values())))
        for norm, override in self.overrides.items():
            unused = [v for v in override.merge if normalize_name(v) not in self.merged]
            for district, variants in override.merge_in.items():
                unused += [
                    v for v in variants if (normalize_name(v), district) not in self.merged_in
                ]
            unused += [
                DISTRICT_SLUGS[district]
                for district in sorted(override.outside)
                if (norm, district) not in self.left_out
            ]
            for variant in unused if norm in self.groups else ():
                self.note(STALE, "overrides", norm, text=variant)
        for spelling in sorted(self.unused_words):
            self.note(STALE, "words", text=spelling)
        for norm, (ref, name) in self.off_road.items():
            if norm not in self.groups and norm not in self.target:
                self.note(OFF_ROAD, ref, text=name)

    def slugs(self) -> dict[Norm, str]:
        found: dict[Norm, str] = {}
        for norm, group in self.groups.items():
            override = self.overrides.get(norm)
            name_hy = group.names[HY] or ""
            slug = (override.slug if override else None) or self.kept.get(norm)
            slug = slug or slugify(group.names[EN] or "") or slugify(to_latin(name_hy))
            if slug is None:
                raise BuildError(f"no slug can be made for {show(name_hy)}: set one by hand")
            found[norm] = slug
        sharing: defaultdict[str, list[str]] = defaultdict(list)
        for norm, slug in found.items():
            sharing[slug].append(self.groups[norm].names[HY] or "")
        shared = sorted(slug for slug, names in sharing.items() if len(names) > 1)
        if shared:
            lines = [
                f"{slug}: {', '.join(show(name) for name in sorted(sharing[slug])[:SHOWN])}"
                for slug in shared[:COLLISIONS]
            ]
            raise BuildError(
                f"{len(shared)} slugs shared by several entries (merge them, or set a slug or an"
                " English name by hand):\n" + "\n".join(lines)
            )
        return found

    def build(self) -> Built:
        self.read()
        self.apply_overrides()
        self.choose_names()
        self.choose_aliases()
        self.read_addresses()
        self.check()
        slugs = self.slugs()
        rank = {reason: position for position, reason in enumerate(BUILD_REASONS)}
        notes = sorted(self.notes, key=lambda note: rank.get(note.reason, len(rank)))
        review = [
            Review(_reference(note, slugs), note.reason, note.key, note.text) for note in notes
        ]
        streets = {slugs[norm]: _entry(group) for norm, group in self.groups.items()}
        return Built(
            self.districts,
            dict(sorted(streets.items())),
            sort_review((*review, *self.snapshot.review)),
            self.foreign,
        )


def _reference(note: Note, slugs: Mapping[Norm, str]) -> str:
    """Where a review item is: an element or a count, then slugs (`[a-z0-9-]` only)."""
    more = f"+{note.more} more" if note.more else ""
    return " / ".join(filter(None, (note.ref, *(slugs[norm] for norm in note.entries), more)))


def _own_names(tags: Mapping[str, str]) -> list[str]:
    return [tags[key] for key in ("name", "name:hy", "name:ru", "name:en") if key in tags]


def _names(entry: Entry) -> list[str]:
    names = (entry.get(f"name_{language}") for language in Language)
    return [name for name in names if isinstance(name, str)]  # a committed file may be odd


def _districts(snapshot: Snapshot, by_hand: DistrictNames) -> dict[str, Entry]:
    """The districts' names by slug: every page and alert shows them, so none may be missing."""
    found: dict[str, Entry] = {}
    # By key: «Նորք Մարաշ» is «Նորք-Մարաշ». The city's names are taken.
    owners = {
        (language, street_key(name).key): "of the city"
        for name in _own_names(snapshot.city)
        if (language := language_of(name)) is not None
    }
    for district in snapshot.districts:
        slug, tags = DISTRICT_SLUGS[district.relation], district.tags
        names = {HY: armenian_name(tags), RU: tags.get("name:ru"), EN: tags.get("name:en")}
        names |= by_hand.get(district.relation, {})
        for language, name in names.items():
            key = street_key(name or "").key
            if name is None or language_of(name) is not language or not key:
                raise BuildError(f"district {slug} has no name in {language}: set one by hand")
            if (other := owners.setdefault((language, key), slug)) != slug:
                raise BuildError(f"districts {other} and {slug} have one name in {language}")
        found[slug] = {f"name_{language}": names[language] for language in Language}
    return dict(sorted(found.items()))


def _entry(group: Group) -> Entry:
    entry: Entry = {f"name_{language}": group.names[language] for language in Language}
    entry["districts"] = sorted(DISTRICT_SLUGS[relation] for relation in group.districts)
    for language in Language:
        if names := sorted(a for a in group.aliases.values() if language_of(a) is language):
            entry[f"aliases_{language}"] = names
    return entry


def build(
    snapshot: Snapshot,
    overrides: Iterable[Override] = (),
    kept: Mapping[Norm, str] | None = None,
    district_names: DistrictNames | None = None,
    committed: Mapping[str, Entry] | None = None,
    words: Words | None = None,
) -> Built:
    """The directory's districts and entries by slug and the review list (see the module
    docstring). `kept` maps an Armenian name's norm to the slug the committed file gives it,
    `committed` holds that file's districts, `words` the spellings to replace."""
    return Builder(
        snapshot, overrides, kept or {}, district_names or {}, committed or {}, words or {}
    ).build()


# --- Files ------------------------------------------------------------------------------------
def dump(districts: Mapping[str, Entry], streets: Mapping[str, Entry], timestamp: str) -> str:
    """The directory file: one entry per line, so a git diff shows entries."""
    head = json.dumps({**HEAD, "osm_timestamp": timestamp}, ensure_ascii=False, indent=2)
    parts = [head.removesuffix("\n}")]
    for key, entries in (("districts", districts), ("streets", streets)):
        lines = ",\n".join(
            f"    {json.dumps(slug)}: {json.dumps(entry, ensure_ascii=False)}"
            for slug, entry in entries.items()
        )
        parts.append(f'  "{key}": {{\n{lines}\n  }}')
    return ",\n".join(parts) + "\n}\n"


def read_directory(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """The districts and the streets of the committed file; none when there is no file yet."""
    if not path.exists():
        return {}, {}
    raw = _read_json(path)
    if not isinstance(raw, dict):
        raise BuildError(f"{path}: not an object")
    districts, streets = raw.get("districts", {}), raw.get("streets")
    for key, entries in (("districts", districts), ("streets", streets)):
        if not isinstance(entries, dict):
            raise BuildError(f"{path}: {key} are not an object")
        for slug, entry in entries.items():
            if not (
                _is_slug(slug) and isinstance(entry, dict) and isinstance(entry.get("name_hy"), str)
            ):
                raise BuildError(f"{path}: {show(slug)} is not an entry under its slug")
    return districts, streets


def kept_slugs(streets: Mapping[str, Entry]) -> dict[Norm, str]:
    return {normalize_name(entry["name_hy"]): slug for slug, entry in streets.items()}


def summary(built: Built) -> str:
    entries = built.streets.values()
    types = Counter(street_key(entry["name_hy"]).type for entry in entries)
    blocks, stations = types[StreetType.BLOCK], types[StreetType.STATION]
    aliases = sum(len(entry.get(f"aliases_{lang}", ())) for entry in entries for lang in Language)
    missing = {lang: sum(entry[f"name_{lang}"] is None for entry in entries) for lang in (RU, EN)}
    return (
        f"{len(built.districts)} districts, {len(entries)} entries "
        f"({len(entries) - blocks - stations} streets, {blocks} blocks, "
        f"{stations} stations), {aliases} aliases; without a Russian name {missing[RU]}, without "
        f"an English one {missing[EN]}; {built.foreign} address values not Armenian, dropped"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--overrides", type=Path, default=OVERRIDES)
    parser.add_argument("--out", type=Path, default=DIRECTORY)
    parser.add_argument(
        "--limit",
        type=int,
        default=REVIEW_LIMIT,
        help="review items printed (0: all, and a full diff)",
    )
    parser.add_argument("--dry-run", action="store_true", help="print, write nothing")
    args = parser.parse_args(argv)
    try:
        snapshot = load(args.snapshot)
        districts, streets = read_directory(args.out)
        overrides = read_overrides(args.overrides)
        built = build(
            snapshot,
            overrides.streets,
            kept_slugs(streets),
            overrides.districts,
            districts,
            overrides.words,
        )
        limit = DIFF_LIMIT if args.limit > 0 else 0
        changes = [
            *diff_summary(districts, built.districts, limit=limit, what="districts"),
            *diff_summary(streets, built.streets, limit=limit),
        ]
    except (SnapshotError, BuildError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"OSM data of {snapshot.timestamp_osm_base}: {summary(built)}")
    print("\n".join((*review_lines(built.review, args.limit), *changes)))
    if not args.dry_run:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        text = dump(built.districts, built.streets, snapshot.timestamp_osm_base)
        args.out.write_text(text, encoding="utf-8", newline="\n")
        print(f"written: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
