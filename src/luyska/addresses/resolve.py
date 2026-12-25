"""The resolver (LUY-027): an address as a source names it → the `OutageTarget`s it hits, and the
`UnparsedLine`s of what could not be resolved.

`Resolver(session)` reads the directory's settlements once; a settlement's districts, its street
matcher (`load_matcher`) and where its streets lie are read the first time an address names it,
then kept: build one resolver per run. `resolve(address)` gives a `Resolved`: target columns
(without `outage_id`) and lines (a reason, the address as written); `merge()` joins several
without repeats; `target_values()` and `line_values()` give the rows to insert for one outage.

Steps for one `Address`:

1. The settlement: the directory's one of that Armenian name (and kind, when the source gives
   it). One the directory lacks or holds twice is `UNKNOWN_SETTLEMENT`, and so is one named with
   a `region`: ENA writes the old district only beside villages that share a name, and the
   directory cannot tell those apart yet («Regions», after 1.0). Nothing else is read.
2. The areas, outermost first: a district of the settlement is the district the address lies in
   (an area's wins over the source's `district`); another settlement of the directory is where
   the rest lies; a block or a street gives the districts it lies in; a settlement the directory
   lacks («Առինջ գյուղ») is `UNKNOWN_SETTLEMENT`; the settlement itself, or anything else, is
   ignored («ՋՐՎԵԺ»). A part that is only a number takes the name of the one around it («Նոր
   Նորք», then «7-րդ զանգ.»). An address without a street is its innermost area. The area and
   the street together may be one street's name, which goes first (`_in_area`: «Նոր Խարբերդ»,
   then «Նալբանդյան փողոց» is not Kentron's).
3. The street. With a `way` (D-048), "<street> <way>" first: the street's lane or dead end is
   the target street (`Houses.target_columns(way_found=True)`). It is sure when it is the street
   itself or a way of the street the name alone surely means (`StreetMatcher.is_way_of`:
   «ԲԱՂՐԱՄՅԱՆ փող. 2 նրբ.» finds a lane of the avenue, not of Բաղրամյան փողոց), or when the name
   alone finds nothing and the way was found by its name or an alias, inside the district the
   name is («ԴԱՎԹԱՇԵՆ թաղ. 5 փող.»; so too where the name alone is only another name of a block,
   «ՀԱՂԹԱՆԱԿԻ փող. 5 փող.»); else both are candidates, the street with the way in its
   house text. The street alone when the way finds nothing («2 հատված» is no street). A name with
   a settlement word («Դավթաշեն գյուղ») is that settlement, or its district. A district's name
   with no type word or a block's («ԴԱՎԹԱՇԵՆ թաղ.») and no house is the whole district, but not
   a station's or a road's of that name («ՇԵՆԳԱՎԻԹ մ/կայ.», «ՆՈՒԲԱՐԱՇԵՆԻ խճ.»); with a house it
   is a street of that name when there is one («ՇԵՆԳԱՎԻԹ 5»: Շենգավիթ փողոց). Districts are
   compared by `street_key()`: «Նորք Մարաշ» is «Նորք-Մարաշ» (D-043). Then
   `StreetMatcher.match()`; a name it does not find that joins two by a dash («Բագրևանդ-Մոլդովական
   փողոց») is both streets, possibly, when each is surely one (D-064); a lane it lacks of a street
   it has («Նորագավիթ 9-րդ փող. 2-րդ նրբանցքի») is that street, possibly, the lane in its house
   text (D-067); else `UNKNOWN_STREET`.
   `Address.series` is tried first then: the name of the numbered streets listed after this one.
   A name without its number («Կողբի փողոց») is each of its numbered streets, possibly
   (`How.NUMBERED`, D-065), but only when nothing else is meant: not the series, not a district,
   and beside a way found by its name such streets do not count. None when all lie outside the
   address's district, and as an area they choose no district.
4. The district chooses (D-046): of several matches, those lying in the address's district are
   kept when any is, and one of them alone may be sure; a match elsewhere that is surer than all
   of them stays («ՎԱՐԴԱՆՅԱՆ» without a type word is Վարդանյան by name, Գևորգ Վարդանյան only
   shortened; a bare «Հովհաննիսյան փ.» in Nor Nork is Shengavit's street by its own name and Աշոտ
   Հովհաննիսյան's by a `former` one: both, possibly, D-067). A match is never dropped when none
   lies in the district (ENA files Մինաս Ավետիսյան under Nor Nork, OSM has it in Kanaker-Zeytun),
   but it is only possibly meant when a street of a fuller name lies there (a bare «ՎԱՐԴԱՆՅԱՆ
   փող.» is Վարդանյան, unless the district has Գևորգ Վարդանյան): all are candidates. So is one
   found without the first words of its name when what is left is an area's, a district's name
   or a block's with a number (`_elsewhere`): «Աջափնյակի 2-րդ փողոց» may be a lost name in
   Ajapnyak, not Kharberd's.
5. Targets: a sure street gets its houses' rows; every candidate gets them `partial`, which is
   "possibly your address" (no other column says so), and the address an `AMBIGUOUS_STREET` line
   for review. A street target names no district: streets cross districts, `street_district`
   says where each lies. The address's `partial` carries over to every target. A house text is
   shown to everyone, so `shown_houses()` keeps its words up to the first that may name someone
   (a capital word, an initial, a quote: D-048 keeps what follows a number, «12 «…» ԱՁ»); a cut
   makes the target partial, with an `UNREADABLE_HOUSES` line.
6. No street (D-033: a resolver that lost the street must not alert a whole city): a village,
   or a district without a house, is hit as a whole; a village with a house named (the log's
   village Ջրվեժ and house 7 alone) partially, as a house needs a street; a city, or a district
   with a house (thousands of homes for one house), is an `UNKNOWN_STREET` line, no target.
7. House text `parse_houses()` could not read, and the source's `review` texts, make one
   `UNREADABLE_HOUSES` line; the houses read beside it still make their targets (D-048).

A line holds the address as the source gives it (at most `LINE_LENGTH` characters, never
blank, no NUL) and its reason: one per reason and address. Names longer than `NAME_LENGTH`, or
of characters no directory name holds, match nothing and are never normalised (NFKC is quadratic
on runs of some compatibility characters, D-040); a run keeps what it looked up once (an area
recurs for every item of a list).
"""

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Final, NamedTuple

import sqlalchemy as sa
from sqlalchemy.orm import Session

from luyska.addresses.houses import HouseRange, Houses
from luyska.addresses.match import (
    STREET_TYPES,
    WAY_TYPES,
    How,
    Match,
    StreetMatcher,
    load_matcher,
    sure_match,
)
from luyska.addresses.normalize import (
    StreetKey,
    StreetType,
    normalize_name,
    street_key,
    type_word,
)
from luyska.languages import Language
from luyska.models.address import (
    NAME_LENGTH,
    City,
    District,
    SettlementKind,
    Street,
    street_district,
)
from luyska.models.outage import LINE_LENGTH, UnparsedReason

__all__ = [
    "TARGET_KEYS",
    "Address",
    "Line",
    "Resolved",
    "Resolver",
    "line_values",
    "merge",
    "shown_houses",
    "target_values",
]

# A settlement word ending a name, in its forms: «Դավթաշեն գյուղ», «Արտաշատ քաղաքի».
_SETTLEMENT_WORD: Final = re.compile(
    r"(?:^|\s)(?:գյուղ|քաղաք|համայնք|բնակավայր|տարածաշրջան)(?:ն?եր)?(?:ը|ն|ի|ում)?\.?$"
)
_DISTRICT_TYPES: Final = frozenset({None, StreetType.BLOCK})
_TWO_STREETS: Final = re.compile(r"([^\W\d_]{3,}) ?[-–—] ?([^\W\d_]{3,}) ([^\W\d_]{2,}\.?)")
# What may stand in a target's house text, shown to everyone (LUY-027's security review): no
# word that opens with a capital and goes on (a name, an initial «Ա.», a capital abbreviation),
# no quote, no letter of another script; type words («ՓԱԿ», «փակ.») and house letters («30Ա») stay.
_NAME_START: Final = re.compile("[A-Z\u0410-\u042f\u0401\u0531-\u0556](?:[^\\W\\d_]|\\.)|[«»“”\"']")
_THREE_SCRIPTS: Final = re.compile("[A-Za-z\u0400-\u04ff\u0531-\u0556\u0561-\u0587]")
# A word of a street's name inside a way («ՀԵՐՈՍԻ» of «ՀԵՐՈՍԻ փող.»: ENA writes every name in
# capitals): a capital, then letters, digits or hyphens of the three scripts; no initial, no
# quote, three characters at least («ԱՁ» is a sole trader). At most `_WAY_NAME_WORDS` of them.
_WAY_NAME: Final = re.compile(
    "[A-Z\u0410-\u042f\u0401\u0531-\u0556][A-Za-z\u0400-\u04ff\u0531-\u0556\u0561-\u0587\\d-]{2,}"
)
_WAY_NAME_WORDS: Final = 3
# The words in small letters a house text may show beside type words: kinds and parts of houses
# with their endings, ordinals («2-րդ»); the last two are ENA's misspellings. Any other may be a
# surname («41-օրինակյանի»: review of LUY-150).
_LETTERS: Final = re.compile(r"[^\W\d_]{2,}")
_HOUSE_LETTERS: Final = re.compile(
    "(?:(?:մասնա)?շենք|մուտք|հարկ|տուն|տան|տն(?:եր|ակ)|ավտոտնակ|առանձնատ(?:ուն|ն)|բնակարան|բն"
    "|հատված|հասցե|կրպակ|կորպուս|շեք|միկրորջան)(?:ն?եր)?(?:ի|ից|ին|ում)?[ըն]?"
    "|րդ|րդից|ին|ից|որ|եւ|մինչեւ"
    "|корп(?:ус)?|стр(?:оение)?|дом|кв|подъезд|этаж|bldg|apt"
)
_LINE_SOURCE: Final = "resolved"  # opens every line hash: no parser's own line can share one
_NOWHERE: Final[frozenset[int]] = frozenset()

# What a directory name (the three scripts, digits, a few marks: D-041) and ENA's spellings of one
# are made of: printable ASCII, Armenian and Cyrillic, quotes, dashes, the one-dot leader.
_NAME_TEXT: Final = re.compile(
    "[\x20-\x7e\\s\u00ab\u00bb\u0400-\u04ff\u0531-\u058a\u2010-\u2026\u2116]*"
)


class Address(NamedTuple):
    """One address as a source names it (see the module docstring)."""

    settlement: str  # «ԵՐԵՎԱՆ», «Երևան»
    text: str  # the address as written: an unresolved line's text
    kind: SettlementKind | None = None  # when the source says it (ENA's log: city or village)
    region: str = ""  # what tells settlements of one name apart (ENA: the old district)
    areas: tuple[str, ...] = ()  # parts of the settlement before the street, outermost first
    district: str = ""  # the district the source files the address under
    street: str = ""  # "" when none is named: the innermost area, else the whole settlement
    houses: Houses = Houses()
    partial: bool = False  # the source says only part of it is hit
    review: tuple[str, ...] = ()  # house texts the source could not read, kept for review
    series: str = ""  # a name to look for when no street is called `street` (`PlannedPlace`)


class Line(NamedTuple):
    """What becomes an `UnparsedLine`: why, and the address as written."""

    reason: UnparsedReason
    text: str


class Resolved(NamedTuple):
    targets: tuple[dict[str, Any], ...] = ()  # `OutageTarget` columns but `outage_id`
    lines: tuple[Line, ...] = ()


# What tells two targets of an outage apart: every `OutageTarget` column but the ids.
TARGET_KEYS: Final = (
    "city_id", "district_id", "street_id", "house_from", "house_to", "house_text", "partial"
)  # fmt: skip


def merge(*parts: Resolved) -> Resolved:
    """`parts` as one, each target and line once, in their order."""
    targets: dict[tuple[Any, ...], dict[str, Any]] = {}
    lines: dict[Line, None] = {}
    for part in parts:
        for target in part.targets:
            targets.setdefault(tuple(target[key] for key in TARGET_KEYS), target)
        lines.update(dict.fromkeys(part.lines))
    return Resolved(tuple(targets.values()), tuple(lines))


def target_values(outage_id: int, resolved: Resolved) -> list[dict[str, Any]]:
    """The `OutageTarget` rows of one outage."""
    return [{"outage_id": outage_id, **target} for target in resolved.targets]


def line_values(
    lines: Iterable[Line],
    *,
    source_url: str,
    language: Language,
    outage_id: int | None = None,
    outage_hash: str | None = None,
) -> list[dict[str, Any]]:
    """The `UnparsedLine` rows of `lines`, one per distinct line. The hash covers the outage's
    `content_hash` (else the page), the reason and the text: the next run finds what it stored.
    A line of an outage needs its hash: scoped to the page, the same text of two outages would
    be one line, and deleting the first outage would take the second's line with it."""
    if outage_id is not None and outage_hash is None:
        raise ValueError("a line of an outage needs the outage's content hash")
    rows: dict[str, dict[str, Any]] = {}
    for reason, text in lines:
        # A bulk insert skips the validators: no NUL, never blank (one bad row fails the batch).
        text = text.replace("\x00", "")[:LINE_LENGTH]
        text = text if text.strip() else "?"
        scope = outage_hash or source_url
        digest = hashlib.sha256(f"{_LINE_SOURCE}\n{scope}\n{reason}\n{text}".encode()).hexdigest()
        rows.setdefault(
            digest,
            {
                "outage_id": outage_id,
                "reason": reason,
                "source_url": source_url,
                "raw_text": text,
                "language": language,
                "content_hash": digest,
            },
        )
    return list(rows.values())


@dataclass(frozen=True, slots=True)
class _Settlement:
    """What the resolver keeps of one settlement of the directory."""

    id: int
    kind: SettlementKind
    matcher: StreetMatcher
    districts: dict[str, int]  # `street_key()` of a district's Armenian name → its id
    lies_in: dict[int, frozenset[int]]  # street → its districts

    def districts_of(self, matches: Iterable[Match]) -> frozenset[int]:
        return frozenset().union(*(self.lies_in.get(m.street_id, _NOWHERE) for m in matches))


class _Unknown:
    """An area naming a settlement the directory lacks."""


_UNKNOWN: Final = _Unknown()


def _line(reason: UnparsedReason, text: str) -> Resolved:
    return Resolved(lines=(Line(reason, text),))


def _without_bridges(
    settlement: _Settlement, matches: tuple[Match, ...], street: str
) -> tuple[Match, ...]:
    """`matches` of a name with a house: a bridge has none, so without its word («ԿԻԵՎՅԱՆ 5»,
    «ԴԱՎԹԱՇԵՆ 5») it is not meant."""
    if (key := _key(street)) is None or key.type is not None:
        return matches
    return tuple(m for m in matches if not settlement.matcher.is_bridge(m.street_id))


def _readable(text: str) -> bool:
    """Whether `text` may be a name of the directory: short enough, and of the characters such a
    name and ENA's spellings hold. No other text is normalised (NFKC is quadratic on runs of
    some compatibility characters, D-040), and none could match."""
    return len(text) <= NAME_LENGTH and _NAME_TEXT.fullmatch(text) is not None


@lru_cache(maxsize=4096)
def _key(text: str) -> StreetKey | None:
    """`street_key(text)` of a readable text (an area recurs for every item of a list)."""
    return street_key(text) if _readable(text) else None


@lru_cache(maxsize=4096)
def _norm(text: str) -> str | None:
    return normalize_name(text) if _readable(text) else None


@lru_cache(maxsize=4096)
def _settlement_name(text: str) -> str | None:
    """The settlement `text` names with a settlement word, normalised («Դավթաշեն գյուղ» →
    «դավթաշեն»); None without such a word."""
    norm = _norm(text)
    if norm is None or (found := _SETTLEMENT_WORD.search(norm)) is None:
        return None
    return norm[: found.start()].strip() or None


@lru_cache(maxsize=4096)
def _named(outer: str, part: str) -> str:
    """`part` with the name of the area around it when it has none of its own: «7-րդ զանգ.» in
    «Նոր Նորք» is «Նոր Նորք 7-րդ զանգ.», as the parser names numbered streets (D-054)."""
    key = _key(part)
    if not outer or key is None or not _readable(outer):
        return part
    if any(not any(map(str.isdigit, word)) for word in key.key.split()):
        return part
    return f"{_settlement_name(outer) or outer} {part}"


def _lane(name: str) -> tuple[str, str] | None:
    """The street and the way of a name of both, as written: «Նորագավիթ 9-րդ փող.» and «2-րդ
    նրբանցքի»; None for any other name."""
    words = name.split()
    types = [type_word(word, strict=True) for word in words]
    if not words or types[-1] not in WAY_TYPES:
        return None
    street = next((i for i, kind in enumerate(types) if kind in STREET_TYPES), None)
    if street is None or street + 1 == len(words):
        return None
    return " ".join(words[: street + 1]), " ".join(words[street + 1 :])


def _by_number(matches: tuple[Match, ...]) -> bool:
    """Whether `matches` are the numbered streets of a name without its number: the matcher's
    last resort, so no street has the name itself."""
    return bool(matches) and matches[0].how is How.NUMBERED


class Resolver:
    """The directory of one run (see the module docstring)."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._by_name: defaultdict[str, list[tuple[int, SettlementKind]]] = defaultdict(list)
        rows = session.execute(sa.select(City.id, City.norm_hy, City.kind).order_by(City.id))
        for city_id, norm, kind in rows:
            self._by_name[norm].append((city_id, kind))
        self._loaded: dict[int, _Settlement] = {}
        self._matches: dict[tuple[int, str], tuple[Match, ...]] = {}

    # --- The directory ----------------------------------------------------------------------
    def _load(self, city_id: int, kind: SettlementKind) -> _Settlement:
        """A settlement's districts, matcher and streets' districts: read once per run."""
        if (found := self._loaded.get(city_id)) is not None:
            return found
        districts = {
            street_key(name).key: district_id
            for district_id, name in self._session.execute(
                sa.select(District.id, District.name_hy)
                .where(District.city_id == city_id)
                .order_by(District.id)
            )
        }
        lies_in: defaultdict[int, set[int]] = defaultdict(set)
        for street_id, district_id in self._session.execute(
            sa.select(street_district.c.street_id, street_district.c.district_id)
            .join(Street, Street.id == street_district.c.street_id)
            .where(Street.city_id == city_id)
        ):
            lies_in[street_id].add(district_id)
        found = self._loaded[city_id] = _Settlement(
            city_id,
            kind,
            load_matcher(self._session, city_id),
            districts,
            {street_id: frozenset(ids) for street_id, ids in lies_in.items()},
        )
        return found

    def _match(self, settlement: _Settlement, text: str) -> tuple[Match, ...]:
        """`StreetMatcher.match()` of a readable text, once per run."""
        if (found := self._matches.get((settlement.id, text))) is None:
            found = settlement.matcher.match(text) if _readable(text) else ()
            self._matches[settlement.id, text] = found
        return found

    def _settlement(self, name: str, kind: SettlementKind | None = None) -> _Settlement | None:
        """The one settlement of the directory with this Armenian name (and kind)."""
        if (norm := _norm(name)) is None:
            return None
        found = [
            (city_id, city_kind)
            for city_id, city_kind in self._by_name.get(norm, ())
            if kind is None or city_kind is kind
        ]
        return self._load(*found[0]) if len(found) == 1 else None

    @staticmethod
    def _district(settlement: _Settlement, name: str) -> int | None:
        """The district `name` is, with no type word or a block's («ԴԱՎԹԱՇԵՆ թաղ.»)."""
        key = _key(name)
        if key is None or key.type not in _DISTRICT_TYPES:
            return None
        return settlement.districts.get(key.key)

    def _area(self, settlement: _Settlement, area: str) -> _Settlement | frozenset[int] | _Unknown:
        """What an area says: another settlement, the districts the rest lies in (none: ignored),
        or a settlement the directory lacks."""
        named = _settlement_name(area)
        name = area if named is None else named
        if (district := self._district(settlement, name)) is not None:
            return frozenset({district})
        if (other := self._settlement(name)) is not None:
            return other
        if named is not None:
            return _UNKNOWN
        matches = self._match(settlement, area)
        # A guess chooses no district: «Արարատյան թաղամասի Ա. Մանուկյան փ.» would be sure by it.
        return _NOWHERE if _by_number(matches) else settlement.districts_of(matches)

    # --- One address --------------------------------------------------------------------------
    def resolve(self, address: Address) -> Resolved:
        """The targets and lines of `address` (see the module docstring)."""
        text = (
            address.text.strip()
            or " ".join((address.settlement, *address.areas, address.street)).strip()
            or "?"
        )[:LINE_LENGTH]
        settlement = None if address.region else self._settlement(address.settlement, address.kind)
        if settlement is None:
            return _line(UnparsedReason.UNKNOWN_SETTLEMENT, text)
        district = self._district(settlement, address.district) if address.district else None
        hint = _NOWHERE if district is None else frozenset({district})
        areas, street = address.areas, address.street.strip()
        if not street and areas:
            areas, street = areas[:-1], areas[-1].strip()
        outer = ""
        for area in areas:
            found = self._area(settlement, _named(outer, area))
            if isinstance(found, _Unknown):
                return _line(UnparsedReason.UNKNOWN_SETTLEMENT, text)
            if isinstance(found, _Settlement):
                if found.id != settlement.id:  # the settlement itself named again: nothing new
                    settlement, hint = found, _NOWHERE
            elif found:
                hint = (hint & found) or found  # an inner area narrows, or else wins
            outer = area
        street = _named(outer, street)
        if outer and street:
            street = self._in_area(settlement, hint, outer, street)
        resolved = self._street(settlement, hint, street, address, text)
        unknown = {UnparsedReason.UNKNOWN_SETTLEMENT, UnparsedReason.UNKNOWN_STREET}
        if (address.houses.unread or address.review) and not any(
            line.reason in unknown for line in resolved.lines
        ):  # houses of a place not found are no question yet
            return merge(resolved, _line(UnparsedReason.UNREADABLE_HOUSES, text))
        return resolved

    def _street(
        self,
        settlement: _Settlement,
        hint: frozenset[int],
        street: str,
        address: Address,
        text: str,
    ) -> Resolved:
        houses = address.houses
        if not street:
            return self._whole(settlement, None, address, text)
        if houses.way and (on_way := self._match(settlement, f"{street} {houses.way}")):
            return self._on_way(settlement, hint, street, on_way, address, text)
        named = _settlement_name(street)
        name = street if named is None else named
        district = self._district(settlement, name)
        if district is not None and houses == Houses():
            return self._whole(settlement, district, address, text)
        if named is not None and district is None:
            other = self._settlement(named)
            if other is None:
                return _line(UnparsedReason.UNKNOWN_SETTLEMENT, text)
            return self._whole(other, None, address, text)
        matches = self._of_district(settlement, self._match(settlement, street), district)
        if houses.ranges and any(settlement.matcher.is_bridge(m.street_id) for m in matches):
            matches = _without_bridges(settlement, matches, street)
        # A name without its number means its numbered streets only when it is no series' or
        # district's name, and only those of the address's district.
        if not matches or _by_number(matches):
            if hint and hint.isdisjoint(settlement.districts_of(matches)):
                matches = ()
            if address.series and (series := self._match(settlement, address.series)):
                street, matches = address.series, series
            elif district is not None:
                matches = ()
        if not matches:
            if district is not None:  # a district's name with a house, and no street of it
                return self._whole(settlement, district, address, text)
            if both := self._two_streets(settlement, hint, street):
                return _targets(settlement, [(s, False) for s in both], False, address, text)
            if _readable(street) and (lane := _lane(street)) is not None:
                parent, way = lane
                found = self._match(settlement, parent)
                if found and not _by_number(found):
                    of, _ = self._choose(settlement, found, hint, parent)
                    on_way = address._replace(
                        houses=houses._replace(way=f"{way} {houses.way}".strip())
                    )
                    return _targets(settlement, [(s, False) for s in of], False, on_way, text)
            return _line(UnparsedReason.UNKNOWN_STREET, text)
        chosen, sure = self._choose(settlement, matches, hint, street)
        if sure and self._elsewhere(settlement, matches, hint, street, chosen[0]):
            sure = False
        streets = [(street_id, False) for street_id in chosen]
        return _targets(settlement, streets, sure, address, text)

    def _two_streets(
        self, settlement: _Settlement, hint: frozenset[int], street: str
    ) -> tuple[int, ...]:
        """The two streets a name the directory lacks joins by a dash («Բագրևանդ-Մոլդովական
        փողոց»); none unless each half with the type word surely is one."""
        if (joined := _TWO_STREETS.fullmatch(street)) is None or type_word(joined[3]) is None:
            return ()
        found: list[int] = []
        for half in joined.group(1, 2):
            name = f"{half} {joined[3]}"
            streets, sure = self._choose(settlement, self._match(settlement, name), hint, name)
            if not sure:
                return ()
            found += streets
        return tuple(dict.fromkeys(found))

    def _on_way(
        self,
        settlement: _Settlement,
        hint: frozenset[int],
        street: str,
        on_way: tuple[Match, ...],
        address: Address,
        text: str,
    ) -> Resolved:
        """ "<street> <way>" found streets: one is sure when it is the street itself or a way of
        the street the name alone surely means, or, when the name alone finds nothing, when it
        was found by its name or an alias (in the district the name is, if it is one); else
        these and the street's matches (the way in its house text) are all possibly meant
        (step 3 of the module docstring)."""
        ways, way_sure = self._choose(settlement, on_way, hint, f"{street} {address.houses.way}")
        district = self._district(settlement, _settlement_name(street) or street)
        alone = self._of_district(settlement, self._match(settlement, street), district)
        how = next(m.how for m in on_way if m.street_id == ways[0]) if way_sure else None
        if _by_number(alone) or (  # «ԴԱՎԹԱՇԵՆ թաղ. 5 փող.» means none of the four numbered blocks
            how is How.NAME
            and all(m.how is How.ALIAS and settlement.matcher.is_block(m.street_id) for m in alone)
        ):  # «ՀԱՂԹԱՆԱԿԻ փող.» is the block, «ՀԱՂԹԱՆԱԿԻ փող. 5 փող.» its 5th street
            alone = ()
        streets: tuple[int, ...] = ()
        street_sure = False
        if alone:
            streets, street_sure = self._choose(settlement, alone, hint, street)
        if way_sure:
            way = ways[0]
            if street_sure and (way == streets[0] or settlement.matcher.is_way_of(way, streets[0])):
                return _targets(settlement, [(way, True)], True, address, text)
            if (
                not alone
                and how in (How.NAME, How.ALIAS)
                and (district is None or district in settlement.lies_in.get(way, _NOWHERE))
            ):  # «ԴԱՎԹԱՇԵՆ թաղ. 5 փող. 3»: no street is named as a district is
                return _targets(settlement, [(way, True)], True, address, text)
        found = [(street_id, True) for street_id in ways] + [(s, False) for s in streets]
        return _targets(settlement, found, False, address, text)

    @staticmethod
    def _of_district(
        settlement: _Settlement, matches: tuple[Match, ...], district: int | None
    ) -> tuple[Match, ...]:
        """`matches` of a name that is `district`'s (None: of no district): a longer name counts
        only where it lies there. «ՇԵՆԳԱՎԻԹ թաղ. 12» may be Վերին or Ներքին Շենգավիթ, «ԱՎԱՆ թաղ.
        12» is no Հույսի Ավան, a block of Davtashen (LUY-138)."""
        if district is None:
            return matches
        return tuple(
            m
            for m in matches
            if m.how is not How.SHORTENED
            or district in settlement.lies_in.get(m.street_id, _NOWHERE)
        )

    def _elsewhere(
        self,
        settlement: _Settlement,
        matches: tuple[Match, ...],
        hint: frozenset[int],
        street: str,
        street_id: int,
    ) -> bool:
        """Whether `street_id`, found without the first words of its name, lies outside the
        address's district (none given: the one the text names), and what is left of its name is
        an area's: a district's name, or a district's or block's with a number. Areas share words:
        «Աջափնյակի 2-րդ փողոց» is Kharberd's Ajapnyak block's, or a street of the district, whose
        1st and 7th have had other names since 1966 (LUY-152). A surname is no area's («Ավետիսյան 2
        փողոց»), and a block is one place wherever it is filed («Գ-3 թաղ.» under Davtashen is
        Ajapnyak's)."""
        if settlement.matcher.is_block(street_id) or all(
            m.how is not How.SHORTENED for m in matches if m.street_id == street_id
        ):
            return False
        if (key := _key(street)) is None or not (key.type is None or key.type in STREET_TYPES):
            return False
        words = key.key.split()
        name = " ".join(word for word in words if not any(map(str.isdigit, word)))
        district = settlement.districts.get(name)
        if district is None and (
            name == key.key
            or not any(
                settlement.matcher.is_block(m.street_id) for m in self._match(settlement, name)
            )
        ):
            return False
        if not hint and district is not None:
            hint = frozenset({district})
        return bool(hint) and hint.isdisjoint(settlement.lies_in.get(street_id, _NOWHERE))

    def _in_area(
        self, settlement: _Settlement, hint: frozenset[int], area: str, street: str
    ) -> str:
        """`street` with the name of the area around it when the two together are surely one
        street's name, in the area's districts: «Նոր Խարբերդ» and «Նալբանդյան փողոց» are not
        Kentron's street, nor «Նոր Խարբերդ» and «Աջափնյակ թաղամաս» the district (LUY-152)."""
        joined = f"{area} {street}"
        if not _readable(joined):  # nor kept: an area may be long, and stand before every street
            return street
        matches = self._match(settlement, joined)
        if (
            sure_match(matches) is None
            or matches[0].how not in (How.NAME, How.ALIAS)
            or (hint and hint.isdisjoint(settlement.districts_of(matches)))
        ):
            return street
        return joined

    @staticmethod
    def _choose(
        settlement: _Settlement, matches: tuple[Match, ...], hint: frozenset[int], matched: str
    ) -> tuple[tuple[int, ...], bool]:
        """The streets meant, and whether the one is sure (step 4 of the module docstring)."""

        def inside(match: Match) -> bool:
            return not hint.isdisjoint(settlement.lies_in.get(match.street_id, _NOWHERE))

        sure = sure_match(matches)
        if hint and (kept := [m for m in matches if inside(m)]):
            best = max(m.confidence for m in kept)  # a better match elsewhere stays
            matches = tuple(m for m in matches if inside(m) or m.confidence > best)
            sure = sure_match(matches)
        elif hint and (sure is not None or len(matches) > 1):  # all of them lie elsewhere
            known = {m.street_id for m in matches}
            fuller = [
                m.street_id
                for m in (settlement.matcher.fuller(matched) if _readable(matched) else ())
                if m.street_id not in known and inside(m)
            ]
            if fuller:
                return (*(m.street_id for m in matches), *fuller), False
        return tuple(m.street_id for m in matches), sure is not None

    @staticmethod
    def _whole(
        settlement: _Settlement, district: int | None, address: Address, text: str
    ) -> Resolved:
        """A village or a district hit as a whole when no house is named; a village partially
        with a house; else a line (step 6 of the module docstring)."""
        houses = address.houses
        if district is None and settlement.kind is SettlementKind.CITY:
            return _line(UnparsedReason.UNKNOWN_STREET, text)  # never a whole city (D-033)
        if not houses.ranges and not houses.way:
            if houses.unread:  # only text that names no house: no target (D-048)
                return Resolved()
            return Resolved(
                ({**_whole_target(settlement.id, district), "partial": address.partial},)
            )
        if district is None:
            return Resolved(({**_whole_target(settlement.id, None), "partial": True},))
        return _line(UnparsedReason.UNKNOWN_STREET, text)


def _house_word(word: str) -> bool:
    """Whether `word` may stand in a house text shown to everyone (`_NAME_START`,
    `_HOUSE_LETTERS`)."""
    if type_word(word.strip(",.;:()")) is not None:
        return True
    return (
        _NAME_START.search(word) is None
        and all(not c.isalpha() or _THREE_SCRIPTS.match(c) for c in word)
        and all(
            _HOUSE_LETTERS.fullmatch(run := letters[0].replace("և", "եւ")) is not None
            or type_word(run) is not None
            or type_word(run + ".") is not None  # an abbreviation glued to its number
            for letters in _LETTERS.finditer(word)
        )
    )


def _shown(text: str) -> str:
    """`text` up to its first word that may name someone."""
    words = text.split()
    kept = next((i for i, word in enumerate(words) if not _house_word(word)), len(words))
    return text if kept == len(words) else " ".join(words[:kept])


def _shown_way(way: str) -> str:
    """`way` up to its first word that may name someone, as a house text, except a street's
    name: up to `_WAY_NAME_WORDS` capital words that a type word follows directly stay
    («ԱԵՐԱՑԻԱ թաղ. ՀԵՐՈՍԻ փող.», where the directory lacks the street inside the block)."""
    words = way.split()
    kept = 0
    while kept < len(words):
        if _house_word(words[kept]):
            kept += 1
            continue
        end = kept
        while end < len(words) and end - kept < _WAY_NAME_WORDS and _WAY_NAME.fullmatch(words[end]):
            end += 1
        if end == kept or end == len(words) or type_word(words[end], strict=True) is None:
            break
        kept = end + 1
    return way if kept == len(words) else " ".join(words[:kept])


def shown_houses(houses: Houses) -> tuple[Houses, bool]:
    """`houses` with each house text cut before its first word that may name someone («12
    Ա.Օրինակյանի», «12 «…» ԱՁ»: D-048 keeps what follows a number), and the way too
    (`_shown_way`: ««…» ԱՁ 2 նրբ.»), and whether a house text was cut (a cut way shows only
    beside a street that is not the way: `_targets` decides)."""
    cut = False
    ranges: list[HouseRange] = []
    for house in houses.ranges:
        if (shown := _shown(house.house_text)) != house.house_text:
            cut = True
            house = house._replace(house_text=shown or str(house.house_from))
        ranges.append(house)
    way = _shown_way(houses.way)
    if not cut and way == houses.way:
        return houses, False
    return houses._replace(way=way, ranges=tuple(ranges)), cut


def _targets(
    settlement: _Settlement,
    streets: list[tuple[int, bool]],
    sure: bool,
    address: Address,
    text: str,
) -> Resolved:
    """The rows of `streets` (each with whether it is the way itself): `partial` unless sure,
    and an `AMBIGUOUS_STREET` line then. House text cut by `shown_houses` makes the rows partial
    and an `UNREADABLE_HOUSES` line; so does a cut way, beside a street that is not the way
    (the way's text is shown there)."""
    houses, ranges_cut = shown_houses(address.houses)
    way_cut = houses.way != address.houses.way
    targets: dict[tuple[Any, ...], dict[str, Any]] = {}
    unreadable = False
    for street_id, way_found in streets:
        cut = ranges_cut or (way_cut and not way_found)
        unreadable |= cut
        for row in houses.target_columns(way_found=way_found):
            target = {
                "city_id": settlement.id,
                "district_id": None,
                "street_id": street_id,
                **row,
                "partial": row["partial"] or address.partial or not sure or cut,
            }
            targets.setdefault(tuple(target[key] for key in TARGET_KEYS), target)
    lines = [] if sure else [Line(UnparsedReason.AMBIGUOUS_STREET, text)]
    if unreadable:
        lines.append(Line(UnparsedReason.UNREADABLE_HOUSES, text))
    return Resolved(tuple(targets.values()), tuple(lines))


def _whole_target(city_id: int, district_id: int | None) -> dict[str, Any]:
    return {
        "city_id": city_id,
        "district_id": district_id,
        "street_id": None,
        "house_from": None,
        "house_to": None,
        "house_text": None,
    }
