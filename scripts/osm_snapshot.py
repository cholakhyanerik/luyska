"""Load the raw OSM street snapshot as untrusted input (LUY-126, D-041).

Anyone can edit OpenStreetMap, and the snapshot waits on disk between `fetch_streets.py` and
the directory build (`build_streets.py`), so nothing in it is trusted. `load()` reads it once and
returns checked values only; the build uses no other reader.

- Structure is ours: what `fetch_streets.py` never writes stops the load with `SnapshotError`,
  whose message holds only our text and checked values (ids, positions, limits). That covers a
  file over `MAX_FILE`, text that is not JSON (NaN and deep nesting included), another city
  or district set, an id that is not a positive integer, a tag that is not a string, a
  coordinate that is not a number in range, an address count outside 1 to `MAX_COUNT`, more
  than `MAX_ELEMENTS` in a district, one element twice with different content, a timestamp
  that is not a real UTC time, and a top timestamp that is not the oldest part's.
- Content is OpenStreetMap's: it is cleaned and reported on the review list, never trusted.
  Tags are allow-listed (`TAG_KEYS`: `name`, `old_name` and `alt_name`, plain and `:hy`,
  `:ru`, `:en`, plus `highway`, `place`, `railway`, `station`); other tags are dropped
  unread. Names lose controls and whitespace runs (`one_line`) and every invisible character
  `normalize_name` drops (`INVISIBLE`). Then a name may hold only Armenian, Cyrillic and Latin
  letters, ASCII digits, spaces and `NAME_PUNCTUATION` (what the names use): anything else —
  a fourth script, symbols, marks, other digits, right-to-left or format characters, blank
  look-alikes — drops the name and lists it, as does a blank name or one (or its norm) longer
  than `NAME_LENGTH`. A name that cleaning changed, or with a word of two scripts, is kept and
  listed. A class value other than a plain lower-case word is dropped and listed, and so is an
  element without coordinates or outside `YEREVAN_BOX`. One district's address values that
  clean to the same name are merged, their counts summed.
- Output: review items print OSM text only through `show()` (an allow-list of characters, the
  rest escaped, and bounded) next to element ids, the most serious first (`REASONS`);
  `slugify()` writes `[a-z0-9-]` only; `diff_summary()` compares a new build with the
  committed directory, so a vandalised name shows before it is committed.

Usage: uv run python scripts/osm_snapshot.py [--snapshot PATH] [--limit N]
(summary and review list; `--limit 0` prints every item)
"""

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Final, NamedTuple

from fetch_streets import (
    CITY_RELATION,
    DEFAULT_OUT,
    DISTRICTS,
    ELEMENT_KEYS,
    MAX_TOTAL,
    RANGES,
    TIMESTAMP,
)

from luyska.addresses.normalize import INVISIBLE, normalize_name
from luyska.languages import Language
from luyska.models.address import NAME_LENGTH, SLUG, SLUG_LENGTH
from luyska.models.text import one_line

MAX_FILE: Final = 2 * MAX_TOTAL  # the accepted answers' bytes, written out again with indents
MAX_ELEMENTS: Final = 50_000  # per district; the largest held 1 004 on 2026-12-16
MAX_COUNT: Final = 100_000  # objects per address value; the largest counted 638
MAX_ID: Final = 2**63 - 1  # a signed 64-bit column holds it
SHOW_LIMIT: Final = 80  # characters of OSM text per printed value
REVIEW_LIMIT: Final = 200  # review items printed
DIFF_LIMIT: Final = 20  # entries printed per kind of change
DIFF_FIELDS: Final = 8  # fields printed per entry
DIFF_ITEMS: Final = 5  # list items printed per field


class Box(NamedTuple):
    south: float
    west: float
    north: float
    east: float

    def holds(self, lat: float, lon: float) -> bool:
        return self.south <= lat <= self.north and self.west <= lon <= self.east


# Yerevan's boundary (relation 364087) spans about 40.06 to 40.24 N and 44.36 to 44.62 E; the
# margin of about 3 km keeps the centres of ways that cross it.
YEREVAN_BOX: Final = Box(south=40.03, west=44.33, north=40.27, east=44.65)

NAME_KEYS: Final = frozenset(
    f"{base}{language}"
    for base in ("name", "old_name", "alt_name")
    for language in ("", ":hy", ":ru", ":en")
)
CLASS_KEYS: Final = frozenset({"highway", "place", "railway", "station"})
TAG_KEYS: Final = NAME_KEYS | CLASS_KEYS
OSM_TYPES: Final = frozenset({"node", "way", "relation"})
ADDRESS_TYPES: Final = {"addr_street": "addr:street", "addr_place": "addr:place"}  # `make`
ADDRESS_KEYS: Final = frozenset({"type", "id", "tags"})
ADDRESS_TAGS: Final = frozenset({"name", "count"})

# What a name may hold besides letters of the three scripts, ASCII digits and spaces: the
# punctuation the 2026-12-16 snapshot's names use, its quotes and Armenian marks. All of it is
# left-to-right or neutral, so no name can reorder the alert text around it.
NAME_PUNCTUATION: Final = frozenset(
    "-.,/&()'\";:"
    "\N{EN DASH}\N{EM DASH}\N{RIGHT SINGLE QUOTATION MARK}\N{NUMERO SIGN}"
    "\N{LEFT-POINTING DOUBLE ANGLE QUOTATION MARK}\N{RIGHT-POINTING DOUBLE ANGLE QUOTATION MARK}"
    "\N{ONE DOT LEADER}\N{ARMENIAN HYPHEN}\N{ARMENIAN FULL STOP}\N{ARMENIAN APOSTROPHE}"
    "\N{ARMENIAN EMPHASIS MARK}\N{ARMENIAN EXCLAMATION MARK}\N{ARMENIAN COMMA}"
    "\N{ARMENIAN QUESTION MARK}\N{ARMENIAN ABBREVIATION MARK}"
)
_DIGITS: Final = frozenset("0123456789")
# What `show()` prints as it is: printable ASCII and the letters and punctuation of the three
# scripts (combining marks and unassigned code points left out); everything else is escaped.
_PLAIN_RANGES: Final = (
    (0x0020, 0x007E),  # printable ASCII; backslash and quote are escaped first
    (0x00C0, 0x024F),  # accented Latin letters
    (0x0400, 0x0482),  # Cyrillic, before its combining marks
    (0x048A, 0x052F),
    (0x0531, 0x0556),  # Armenian capitals
    (0x0559, 0x058A),  # Armenian marks, small letters, full stop, hyphen
)
_PLAIN_EXTRA: Final = NAME_PUNCTUATION | {"\N{HORIZONTAL ELLIPSIS}"}

_CLASS_VALUE: Final = re.compile(r"[a-z][a-z0-9_]{0,39}")  # residential, subway, primary_link
_COUNT: Final = re.compile(
    r"[1-9][0-9]{0,5}"
)  # ASCII only: str.isdigit() takes other scripts' digits
_WORD: Final = re.compile(r"[^\W\d_]+")  # a run of letters
_PLAIN: Final = re.compile(r"[a-z0-9_:-]{1,40}")  # a slug or field name printed as it is
_SLUG_JUNK: Final = re.compile(r"[^a-z0-9]+")
_APOSTROPHES: Final = re.compile(r"['`]")
_ESCAPES: Final = {"\\": "\\\\", '"': '\\"'}
_TIME_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"
_ARMENIAN, _CYRILLIC, _LATIN, _OTHER = range(4)
_LANGUAGE_OF: Final = {_ARMENIAN: Language.HY, _CYRILLIC: Language.RU, _LATIN: Language.EN}

# Fixed review reasons: the only words a review line adds to OSM's escaped text.
FOREIGN: Final = "letters outside Armenian, Cyrillic and Latin, dropped"
ODD: Final = "characters other than letters, digits and common punctuation, dropped"
TOO_LONG: Final = f"longer than {NAME_LENGTH} characters, dropped"
BLANK: Final = "blank after cleaning, dropped"
BAD_CLASS: Final = "not a plain lower-case word, dropped"
OUTSIDE: Final = "outside the Yerevan box, dropped"
NO_POINT: Final = "no coordinates, dropped"
MIXED: Final = "letters of two scripts in one word"
CLEANED: Final = "control, invisible, direction or odd space characters removed"
SPACING: Final = "spaces trimmed or joined"
# The review list's order, most serious first; a reason of the build's own comes before these.
REASONS: Final = (
    FOREIGN, ODD, TOO_LONG, BLANK, BAD_CLASS, OUTSIDE, NO_POINT, MIXED, CLEANED, SPACING,
)  # fmt: skip


class SnapshotError(ValueError):
    """The file is not what `fetch_streets.py` writes; the message holds no OSM text."""


@dataclass(frozen=True, slots=True)
class Element:
    """A node, way or relation: id, position (a way's or relation's centre), allow-listed and
    cleaned tags."""

    type: str
    id: int
    lat: float
    lon: float
    tags: Mapping[str, str] = field(hash=False)

    @property
    def ref(self) -> str:
        return f"{self.type} {self.id}"


@dataclass(frozen=True, slots=True)
class AddressName:
    """An `addr:street` or `addr:place` value in a district and how many objects carry it."""

    key: str
    name: str
    count: int


@dataclass(frozen=True, slots=True)
class District:
    relation: int
    timestamp_osm_base: str
    tags: Mapping[str, str] = field(hash=False)
    elements: tuple[Element, ...] = ()
    addresses: tuple[AddressName, ...] = ()


@dataclass(frozen=True, slots=True)
class Review:
    """One item of the review list. `ref` and `reason` are ours; `text` is OSM's, printed only
    through `show()`."""

    ref: str
    reason: str
    key: str = ""  # an allow-listed tag key
    text: str | None = None

    def __str__(self) -> str:
        line = ": ".join(part for part in (self.ref, self.key, self.reason) if part)
        return line if self.text is None else f"{line}: {show(self.text)}"


@dataclass(frozen=True, slots=True)
class Snapshot:
    timestamp_osm_base: str  # the oldest part's: what the snapshot vouches for
    city: Mapping[str, str]
    districts: tuple[District, ...]  # sorted by relation id
    review: tuple[Review, ...]  # most serious first (`sort_review`)


def _plain(char: str) -> bool:
    code = ord(char)
    return char in _PLAIN_EXTRA or any(low <= code <= high for low, high in _PLAIN_RANGES)


def show(text: str, limit: int = SHOW_LIMIT) -> str:
    """OSM text for a terminal, a log or Claude's context: quoted, at most `limit` characters,
    each one printed as it is only when it is printable ASCII or a letter or punctuation mark of
    the three scripts; everything else — controls and escape sequences, invisible, direction
    and format characters, variation selectors, marks, other scripts, blank look-alikes — as a
    Python escape. The length of a cut tail follows."""
    head = text[:limit]
    body = "".join(c if c not in _ESCAPES and _plain(c) else _escape(c) for c in head)
    cut = len(text) - len(head)
    return f'"{body}"' + (f" (+{cut} more)" if cut else "")


def _escape(char: str) -> str:
    if char in _ESCAPES:
        return _ESCAPES[char]
    code = ord(char)
    if code <= 0xFF:
        return f"\\x{code:02x}"
    return f"\\u{code:04x}" if code <= 0xFFFF else f"\\U{code:08x}"


def _label(text: str) -> str:
    """A slug or field name as it is when plain, else escaped (a tampered committed file)."""
    return text if _PLAIN.fullmatch(text) else show(text)


def slugify(text: str) -> str | None:
    """A slug of `[a-z0-9-]` from Latin text (`name:en`, or `to_latin()` of an Armenian name):
    accents and apostrophes dropped, other runs of non-letters one hyphen; None when nothing is
    left, the text is longer than `NAME_LENGTH` or the slug longer than `SLUG_LENGTH`."""
    if len(text) > NAME_LENGTH:  # before NFKD, which is quadratic on long compatibility runs
        return None
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = _SLUG_JUNK.sub("-", _APOSTROPHES.sub("", plain.lower())).strip("-")
    if not slug or len(slug) > SLUG_LENGTH or SLUG.fullmatch(slug) is None:
        return None
    return slug


def _script(letter: str) -> int:
    code = ord(letter)
    if 0x0531 <= code <= 0x058F:
        return _ARMENIAN
    if 0x0400 <= code <= 0x052F:
        return _CYRILLIC
    if code < 0x0250:  # Basic Latin to Latin Extended-B, as `normalize_name` folds them
        return _LATIN
    return _OTHER


def language_of(text: str) -> Language | None:
    """The language whose script most letters of `text` are in, whatever its tag says; None for
    a tie and for text without letters."""
    counts = Counter(_script(char) for char in text if char.isalpha())
    ranked = counts.most_common(2)
    if not ranked or (len(ranked) == 2 and ranked[0][1] == ranked[1][1]):
        return None
    return _LANGUAGE_OF.get(ranked[0][0])


def character_problem(name: str) -> str | None:
    """FOREIGN or ODD for the first character a name may not hold; None when all are allowed."""
    for char in name:
        if char == " " or char in _DIGITS or char in NAME_PUNCTUATION:
            continue
        if not char.isalpha():
            return ODD
        if _script(char) == _OTHER:
            return FOREIGN
    return None


def _mixes_scripts(name: str) -> bool:
    return any(len({_script(c) for c in word}) > 1 for word in _WORD.findall(name))


def _timestamp(value: object, ref: str) -> str:
    if isinstance(value, str) and TIMESTAMP.fullmatch(value):
        try:
            datetime.strptime(value, _TIME_FORMAT)
        except ValueError:
            pass
        else:
            return value
    raise SnapshotError(f"{ref}: timestamp_osm_base is not YYYY-MM-DDTHH:MM:SSZ")


def _coordinate(value: object, ref: str, key: str) -> float:
    limit = RANGES[key]  # a range test also refuses NaN and infinities
    if type(value) not in (int, float) or not -limit <= value <= limit:  # type: ignore[operator]
        raise SnapshotError(f"{ref}: {key} is not a number from -{limit} to {limit}")
    return float(value)  # type: ignore[arg-type]


def _check_tags(raw: object, ref: str) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise SnapshotError(f"{ref}: tags are not an object")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in raw.items()):
        raise SnapshotError(f"{ref}: a tag is not a string")
    return raw


def sort_review(items: Iterable[Review]) -> tuple[Review, ...]:
    """Each item once, the most serious reasons first (`REASONS`; a reason of the build's own
    before them), in the order found within a reason."""
    rank = {reason: position for position, reason in enumerate(REASONS)}
    return tuple(sorted(dict.fromkeys(items), key=lambda item: rank.get(item.reason, -1)))


class _Loader:
    """One pass over a parsed snapshot; collects the review list."""

    def __init__(self) -> None:
        self.review: list[Review] = []

    def note(self, ref: str, reason: str, key: str = "", text: str | None = None) -> None:
        self.review.append(Review(ref, reason, key, text))

    def name(self, value: str, ref: str, key: str) -> str | None:
        """The cleaned name, or None when it is not stored; listed when it is dropped, when
        cleaning changed it, or when a word mixes scripts."""
        cleaned = one_line(INVISIBLE.sub("", value), key, sys.maxsize)
        if cleaned is None:
            self.note(ref, BLANK, key, value)
            return None
        if len(cleaned) > NAME_LENGTH:  # before NFKC, which is quadratic on long runs
            self.note(ref, TOO_LONG, key, value)
            return None
        if (problem := character_problem(cleaned)) is not None:
            self.note(ref, problem, key, value)
            return None
        norm = normalize_name(cleaned)
        if not norm or len(norm) > NAME_LENGTH:
            self.note(ref, BLANK if not norm else TOO_LONG, key, value)
            return None
        if cleaned != value:
            plain = " ".join(part for part in value.split(" ") if part)
            self.note(ref, SPACING if plain == cleaned else CLEANED, key, value)
        if _mixes_scripts(cleaned):
            self.note(ref, MIXED, key, value)
        return cleaned

    def tags(self, raw: object, ref: str) -> dict[str, str]:
        tags: dict[str, str] = {}
        for key, value in _check_tags(raw, ref).items():
            if key in NAME_KEYS:
                if (name := self.name(value, ref, key)) is not None:
                    tags[key] = name
            elif key in CLASS_KEYS:
                if _CLASS_VALUE.fullmatch(value):
                    tags[key] = value
                else:
                    self.note(ref, BAD_CLASS, key, value)
        return tags

    def point(self, raw: Mapping[str, Any], ref: str) -> tuple[float, float] | None:
        """A node's position or a way's or relation's centre; None when it has none."""
        holder: Mapping[str, Any]
        if raw["type"] == "node":
            if "center" in raw:
                raise SnapshotError(f"{ref}: a node has a centre")
            holder = raw
        else:
            if raw.keys() & RANGES.keys():
                raise SnapshotError(f"{ref}: a {raw['type']} has a position, not a centre")
            if "center" not in raw:
                return None
            center = raw["center"]
            if not (isinstance(center, dict) and center.keys() == RANGES.keys()):
                raise SnapshotError(f"{ref}: the centre is not a lat/lon object")
            holder = center
        present = RANGES.keys() & holder.keys()
        if not present:
            return None
        if present != RANGES.keys():
            raise SnapshotError(f"{ref}: lat without lon or lon without lat")
        return _coordinate(holder["lat"], ref, "lat"), _coordinate(holder["lon"], ref, "lon")

    def element(self, raw: Mapping[str, Any], ref: str) -> Element | None:
        tags = _check_tags(raw.get("tags", {}), ref)  # structure first, also when dropped
        point = self.point(raw, ref)
        if point is None:
            self.note(ref, NO_POINT)
            return None
        lat, lon = point
        if not YEREVAN_BOX.holds(lat, lon):
            self.note(ref, OUTSIDE, text=f"{lat:.5f}, {lon:.5f}")
            return None
        return Element(raw["type"], raw["id"], lat, lon, self.tags(tags, ref))

    def address(self, raw: Mapping[str, Any], ref: str) -> tuple[str, str, int] | None:
        """(key, cleaned name, count) of an address count, or None when the name is dropped."""
        if raw.keys() != ADDRESS_KEYS:
            raise SnapshotError(f"{ref}: an address count has other keys than type, id, tags")
        tags = _check_tags(raw["tags"], ref)
        if tags.keys() != ADDRESS_TAGS:
            raise SnapshotError(f"{ref}: an address count has other tags than name, count")
        count = tags["count"]
        if _COUNT.fullmatch(count) is None or int(count) > MAX_COUNT:
            raise SnapshotError(f"{ref}: count is not a whole number from 1 to {MAX_COUNT}")
        name = self.name(tags["name"], ref, "")
        return None if name is None else (ADDRESS_TYPES[raw["type"]], name, int(count))

    def district(self, raw: object, index: int) -> District:
        if not isinstance(raw, dict):
            raise SnapshotError(f"district {index}: not an object")
        relation = raw.get("relation")
        if type(relation) is not int or relation not in DISTRICTS:
            raise SnapshotError(f"district {index}: relation is not one of the pinned districts")
        where = f"district {relation}"
        timestamp = _timestamp(raw.get("timestamp_osm_base"), where)
        items = raw.get("elements")
        if not isinstance(items, list):
            raise SnapshotError(f"{where}: elements are not a list")
        if len(items) > MAX_ELEMENTS:
            raise SnapshotError(f"{where}: more than {MAX_ELEMENTS} elements")
        elements: list[Element] = []
        counts: Counter[tuple[str, str]] = Counter()  # values that clean alike are one
        seen: dict[tuple[str, int], dict[str, Any]] = {}
        for position, item in enumerate(items):
            here = f"{where}, element {position}"
            if not (isinstance(item, dict) and item.keys() <= ELEMENT_KEYS):
                raise SnapshotError(f"{here}: not an object of Overpass keys")
            kind, ident = item.get("type"), item.get("id")
            if not (isinstance(kind, str) and (kind in OSM_TYPES or kind in ADDRESS_TYPES)):
                raise SnapshotError(f"{here}: type is not node, way, relation or an address count")
            if type(ident) is not int or not 0 < ident <= MAX_ID:
                raise SnapshotError(f"{here}: id is not a positive 64-bit integer")
            if kind in ADDRESS_TYPES:
                if (found := self.address(item, f"{here} ({kind} {ident})")) is not None:
                    key, name, count = found
                    counts[key, name] += count
                continue
            if (kind, ident) in seen:  # in two statements of one query (a highway and a block)
                if seen[kind, ident] != item:
                    raise SnapshotError(f"{where}: {kind} {ident} twice, with different content")
                continue
            seen[kind, ident] = item
            if (element := self.element(item, f"{kind} {ident}")) is not None:
                elements.append(element)
        tags = self.tags(raw.get("tags", {}), where)
        addresses = tuple(AddressName(key, name, n) for (key, name), n in counts.items())
        return District(relation, timestamp, tags, tuple(elements), addresses)

    def snapshot(self, data: object) -> Snapshot:
        if not isinstance(data, dict):
            raise SnapshotError("the snapshot is not a JSON object")
        timestamp = _timestamp(data.get("timestamp_osm_base"), "snapshot")
        city = data.get("city")
        if not (isinstance(city, dict) and type(city.get("relation")) is int):
            raise SnapshotError("city: not an object with a relation id")
        if city["relation"] != CITY_RELATION:
            raise SnapshotError(f"city: relation is not {CITY_RELATION}")
        stamps = {_timestamp(city.get("timestamp_osm_base"), "city")}
        raw_districts = data.get("districts")
        if not isinstance(raw_districts, list):
            raise SnapshotError("districts are not a list")
        districts = [self.district(raw, index) for index, raw in enumerate(raw_districts)]
        relations = Counter(d.relation for d in districts)
        if relations.keys() != DISTRICTS or max(relations.values()) > 1:
            missing = sorted(DISTRICTS - relations.keys())
            twice = sorted(r for r, n in relations.items() if n > 1)
            raise SnapshotError(  # checked ids, few of them (as in fetch_streets)
                f"district set differs: {len(missing)} missing {missing[:5]}, "
                f"{len(twice)} twice {twice[:5]}"
            )
        stamps |= {d.timestamp_osm_base for d in districts}
        if timestamp != min(stamps):
            raise SnapshotError("snapshot: timestamp_osm_base is not the oldest part's")
        return Snapshot(
            timestamp_osm_base=timestamp,
            city=self.tags(city.get("tags", {}), "city"),
            districts=tuple(sorted(districts, key=lambda d: d.relation)),
            review=sort_review(self.review),  # an element in two districts: listed once
        )


def clean_tags(raw: Mapping[str, str], ref: str) -> dict[str, str]:
    """An element's tags as the snapshot's loader keeps them, for another answer of Overpass."""
    return _Loader().tags(raw, ref)


def clean_name(value: str) -> str | None:
    """A name as the loader keeps it, or None when it drops it."""
    return _Loader().name(value, "", "")


def parse(data: object) -> Snapshot:
    """Check and clean a decoded snapshot (see the module docstring)."""
    return _Loader().snapshot(data)


def _refuse_constant(name: str) -> float:
    raise ValueError(name)  # NaN and Infinity are not JSON


def load(path: Path = DEFAULT_OUT) -> Snapshot:
    """Read, check and clean the snapshot file; `SnapshotError` names what is wrong."""
    try:
        with path.open("rb") as file:
            body = file.read(MAX_FILE + 1)
    except OSError as exc:
        raise SnapshotError(f"cannot read {path} ({exc.strerror or type(exc).__name__})") from None
    if len(body) > MAX_FILE:
        raise SnapshotError(f"{path} is larger than {MAX_FILE} bytes")
    try:
        data = json.loads(body, parse_constant=_refuse_constant)
    except ValueError, RecursionError:  # undecodable bytes, NaN, huge integers, deep nesting
        raise SnapshotError(f"{path} is not JSON") from None
    return parse(data)


def review_lines(items: Sequence[Review], limit: int = REVIEW_LIMIT) -> list[str]:
    """The review list for a terminal: a count per reason in the items' order, then the items,
    `limit` at most (0: all)."""
    counts = Counter(item.reason for item in items)
    shown = items if limit <= 0 else items[:limit]
    lines = [
        f"review list: {len(items)} items"
        + (f" ({'; '.join(f'{n} {reason}' for reason, n in counts.items())})" if items else ""),
        *(f"  {item}" for item in shown),
    ]
    if len(shown) < len(items):
        lines.append(f"  … and {len(items) - len(shown)} more (--limit 0 prints all)")
    return lines


# --- Diff against the committed directory ------------------------------------------------------
Entry = Mapping[str, object]


def _check_entries(entries: object, side: str) -> Mapping[str, Entry]:
    """Entries keyed by slug, each a map of field names to text, a whole number, None or a
    list of text — the directory file's shape; anything else may be a tampered file."""
    if not isinstance(entries, Mapping):
        raise SnapshotError(f"{side} directory: not an object")
    for slug, entry in entries.items():
        if not (isinstance(slug, str) and isinstance(entry, Mapping)):
            raise SnapshotError(f"{side} directory: an entry is not an object under a slug")
        for key, value in entry.items():
            plain = value is None or isinstance(value, str) or type(value) is int
            texts = isinstance(value, (list, tuple)) and all(isinstance(v, str) for v in value)
            if not (isinstance(key, str) and (plain or texts)):
                raise SnapshotError(
                    f"{side} directory: {_label(slug) if isinstance(slug, str) else 'an entry'}"
                    " has a field that is not text, a whole number, none or a list of text"
                )
    return entries


def _value(value: object, cut: bool) -> str:
    if value is None:
        return "none"
    if type(value) is int:
        return str(value) if abs(value) < 10**18 else "(a long number)"
    if isinstance(value, (list, tuple)):
        items = value[:DIFF_ITEMS] if cut else value
        shown = ", ".join(show(item) for item in items)
        more = len(value) - len(items)
        return f"[{shown}{f', +{more} more' if more else ''}]"
    return show(str(value))


def _entry(entry: Entry, cut: bool) -> str:
    fields = sorted(entry.items())
    kept = fields[:DIFF_FIELDS] if cut else fields
    shown = ", ".join(f"{_label(k)}={_value(v, cut)}" for k, v in kept)
    more = len(fields) - len(kept)
    return shown + (f", +{more} more fields" if more else "")


def _change(before: object, after: object, cut: bool) -> str:
    """Old → new; of a list only what came and went, so no item hides behind the ones that
    stayed."""
    lists = [value for value in (before, after) if isinstance(value, (list, tuple))]
    if not lists or not all(
        value is None or isinstance(value, (list, tuple)) for value in (before, after)
    ):
        return f"{_value(before, cut)} → {_value(after, cut)}"
    old, new = dict.fromkeys(before or ()), dict.fromkeys(after or ())
    came = [item for item in new if item not in old]
    went = [item for item in old if item not in new]
    parts = [
        f"{word} {_value(items, cut)}" for word, items in (("new", came), ("gone", went)) if items
    ]
    return "; ".join(parts) or "another order"


def diff_summary(
    old: object, new: object, *, limit: int = DIFF_LIMIT, what: str = "directory"
) -> list[str]:
    """Lines comparing the committed directory (`old`) with a new build (`new`), both keyed by
    slug: the counts (after `what`, the part compared), then up to `limit` removed, changed and
    added entries, in that order (a changed one field by field: old → new, or what a list
    gained and lost). Entries show
    `DIFF_FIELDS` fields and lists `DIFF_ITEMS` items at most; with a `limit` of 0 nothing is
    cut. OSM text is printed only through `show()`; entries of another shape raise
    `SnapshotError`."""
    before_all, after_all = _check_entries(old, "committed"), _check_entries(new, "new")
    added = sorted(after_all.keys() - before_all.keys())
    removed = sorted(before_all.keys() - after_all.keys())
    changed = sorted(
        s for s in before_all.keys() & after_all.keys() if before_all[s] != after_all[s]
    )
    lines = [
        f"{what}: {len(before_all)} → {len(after_all)} entries; {len(added)} added, "
        f"{len(removed)} removed, {len(changed)} changed"
    ]
    cut = limit > 0

    def listed(mark: str, slugs: list[str], describe: Callable[[str], list[str]]) -> None:
        shown = slugs[:limit] if cut else slugs
        lines.extend(line for slug in shown for line in describe(slug))
        if len(shown) < len(slugs):
            lines.append(f"{mark} … and {len(slugs) - len(shown)} more")

    def change(slug: str) -> list[str]:
        before, after = before_all[slug], after_all[slug]
        keys = [k for k in sorted(before.keys() | after.keys()) if before.get(k) != after.get(k)]
        kept = keys[:DIFF_FIELDS] if cut else keys
        found = [
            f"~ {_label(slug)}: {_label(key)}: {_change(before.get(key), after.get(key), cut)}"
            for key in kept
        ]
        if len(kept) < len(keys):
            found.append(f"~ {_label(slug)}: … and {len(keys) - len(kept)} more fields")
        return found

    listed("-", removed, lambda slug: [f"- {_label(slug)}: {_entry(before_all[slug], cut)}"])
    listed("~", changed, change)
    listed("+", added, lambda slug: [f"+ {_label(slug)}: {_entry(after_all[slug], cut)}"])
    return lines


def summary(snapshot: Snapshot, *, limit: int = REVIEW_LIMIT) -> list[str]:
    elements = {(e.type, e.id) for d in snapshot.districts for e in d.elements}
    kinds = Counter(kind for kind, _ in elements)
    addresses = sum(len(d.addresses) for d in snapshot.districts)
    return [
        f"OSM data of {snapshot.timestamp_osm_base}: {len(snapshot.districts)} districts, "
        f"{len(elements)} elements ({kinds['way']} ways, {kinds['node']} nodes, "
        f"{kinds['relation']} relations), {addresses} address values",
        *review_lines(snapshot.review, limit),
    ]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--snapshot", type=Path, default=DEFAULT_OUT, help=f"default: {DEFAULT_OUT}"
    )
    parser.add_argument(
        "--limit", type=int, default=REVIEW_LIMIT, help="review items printed (0: all)"
    )
    args = parser.parse_args(argv)
    try:
        snapshot = load(args.snapshot)
    except SnapshotError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print("\n".join(summary(snapshot, limit=args.limit)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
