"""List the streets of villages at the city's edge that the directory takes for Yerevan's
(LUY-155, D-076, D-080).

    uv run python scripts/edge_streets.py [--saved]

Run it with every `fetch_streets.py`, before the build: Overpass gives a district each way that
touches it, so ten metres of a Parakar street were Yerevan's «Բաղրամյան փողոց». One query reads
the city's boundary, the named roads within `ROAD_REACH` of it and the addresses within
`HOUSE_REACH`; `--saved` reads that answer again (`data/raw/yerevan-edge.json`), for after the
overrides were changed. The snapshot and the overrides say which roads are an entry's, as in the
build, so names that are dropped, and districts in an entry's `outside`, are left out.

In each of its districts an entry has the snapshot's roads there, with the roads of its name
beyond the edge that join them, and the addresses of its name within `HOUSE_DISTANCE` of those. The
district is listed when it looks a village's: most metres of the roads lie outside the city, or
houses do and none inside. A road the answer lacks is more than `ROAD_REACH` inside, so the
district is the street's own. A lane or dead end is listed with its street, in the districts where
that is listed or `outside`, or in all when it is dropped. A line says "all" when nothing in the
entry's other districts speaks for the city (a house, a road far inside, a district given by
hand), else "only": it has those districts through a village's road.

Look at each line (houses, the register, ENA's pages: D-076) and settle it in
`data/street_overrides.json`: `drop` the entry, name the district in `outside`, or in `at_edge`
when the street is Yerevan's all the same; each says `why`. A district in `at_edge` is listed no
more, and named on stderr when nothing is found there now. Blocks, stations and names only
addresses have are not looked at.

The answer is checked as the snapshot's are (`fetch_streets.py`: size, structure, retries), its
boundary must be closed and its points near Yerevan, and only the fields read here are kept, on
disk too: no names of shops or people. OSM text is outsider text: names go through the snapshot's
cleaning and are printed only through `osm_snapshot.show()`.
"""

import argparse
import math
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field
from functools import cache
from itertools import chain, pairwise
from pathlib import Path
from typing import Any, Final, NamedTuple

import httpx
from build_streets import (
    DIRECTORY,
    HY,
    OVERRIDES,
    Builder,
    BuildError,
    armenian_name,
    kept_slugs,
    kind_of,
    read_directory,
    read_overrides,
)
from fetch_streets import (
    CITY_RELATION,
    DEFAULT_OUT,
    DISTRICT_SLUGS,
    MAX_ANSWER,
    QUERY_TIMEOUT,
    RANGES,
    RAW_DIR,
    Answer,
    Fetcher,
    FetchError,
    RetryableError,
    coordinates_ok,
    element_ok,
    make_client,
    parse_answer,
    write_atomically,
)
from osm_snapshot import (
    MAX_ID,
    TAG_KEYS,
    Box,
    Snapshot,
    SnapshotError,
    clean_name,
    clean_tags,
    language_of,
    load,
    show,
)

from luyska.addresses.normalize import StreetType, normalize_name, street_key, type_word

SAVED: Final = RAW_DIR / "yerevan-edge.json"
ROAD_REACH: Final = 400  # metres from the boundary
HOUSE_REACH: Final = 700
HOUSE_DISTANCE: Final = 200  # metres from a house to its street; another village's may be near
NEAR: Final = 200  # a road of the snapshot this near the boundary must be in the answer
MAX_POINTS: Final = 50_000  # of all roads; 7 725 on 2026-12-25
MAX_BOUNDARY: Final = 5_000  # points; 1 233 on 2026-12-25
MAX_HOUSES: Final = 50_000  # addresses; 11 140 on 2026-12-25
READ_DEADLINE: Final = 60.0  # seconds; it takes 1
# Roads run on beyond the city: on 2026-12-25 from 40.054 to 40.243 N and 44.362 to 44.609 E.
BOX: Final = Box(south=39.8, west=44.1, north=40.5, east=44.9)
SHOWN: Final = 3  # way ids per line

QUERY: Final = f"""[out:json][timeout:{QUERY_TIMEOUT}];
rel({CITY_RELATION});
out geom;
way(r)->.edge;
way(around.edge:{ROAD_REACH})["highway"]["name"];
out tags geom qt;
nwr(around.edge:{HOUSE_REACH})["addr:street"]->.a;
node.a;
out body qt;
(way.a; rel.a;);
out tags center qt;
"""

LATITUDE: Final = 40.15  # of the city's middle: over 40 km a degree of longitude changes by 0.3 %
METRES: Final = (111_320 * math.cos(math.radians(LATITUDE)), 111_035)  # per degree, lon and lat
BAND: Final = 200.0  # metres of latitude per index band

Point = tuple[float, float]  # metres east and north
StreetName = tuple[str, StreetType | None]  # a name's `street_key()` without initials
Segment = tuple[Point, Point]


# --- The answer ---------------------------------------------------------------------------------
_LINE_KEYS: Final = frozenset({"geometry", "bounds", "members"})


def _geometry_ok(points: object) -> bool:
    return (
        isinstance(points, list)
        and len(points) > 1
        and all(isinstance(p, dict) and p.keys() == RANGES.keys() for p in points)
        and all(map(coordinates_ok, points))
    )


def _member_ok(member: object) -> bool:
    if not (isinstance(member, dict) and isinstance(member.get("type"), str)):
        return False
    return member["type"] != "way" or _geometry_ok(member.get("geometry"))


def _well_formed(e: object) -> bool:
    """An element of the snapshot's form, or one with its lines (`out geom`)."""
    if not isinstance(e, dict):
        return False
    if not element_ok({key: value for key, value in e.items() if key not in _LINE_KEYS}):
        return False
    if not 0 < e["id"] <= MAX_ID:
        return False
    if "geometry" in e and not ("tags" in e and _geometry_ok(e["geometry"])):
        return False
    members = e.get("members", [])
    return isinstance(members, list) and all(map(_member_ok, members))


def _position(e: dict[str, Any]) -> dict[str, float]:
    """A node's place, a way's or relation's centre; without `RANGES` when it has none."""
    return e if e["type"] == "node" else e.get("center", {})


def _used(e: dict[str, Any]) -> dict[str, Any] | None:
    """The fields of an element that the script reads; None when it reads none."""
    found = {"type": e["type"], "id": e["id"]}
    tags = e.get("tags", {})
    if "members" in e:
        lines = [m["geometry"] for m in e["members"] if m["type"] == "way"]
        return {**found, "members": [{"type": "way", "geometry": points} for points in lines]}
    if "geometry" in e:
        tags = {key: tags[key] for key in tags if key in TAG_KEYS}
        return {**found, "geometry": e["geometry"], "tags": tags}
    if "addr:street" not in tags or not RANGES.keys() <= _position(e).keys():
        return None
    at = {key: _position(e)[key] for key in RANGES}
    place = at if e["type"] == "node" else {"center": at}
    return {**found, **place, "tags": {"addr:street": tags["addr:street"]}}


def parse(body: bytes) -> Answer:
    """The checked answer, rebuilt of the fields the script reads. The rest is outsider text that
    nothing has checked: it must not reach the file, or an exception's message, and names of shops
    and people beside an address are not ours to keep."""
    found = parse_answer(body, well_formed=_well_formed, stamps=("timestamp_osm_base",))
    return {
        "osm3s": {"timestamp_osm_base": found["osm3s"]["timestamp_osm_base"]},
        "elements": [used for e in found["elements"] if (used := _used(e)) is not None],
    }


def _metres(point: dict[str, float]) -> Point:
    return point["lon"] * METRES[0], point["lat"] * METRES[1]


def _members(answer: Answer) -> list[dict[str, Any]]:
    """The ways of the city's boundary."""
    relations = [e for e in answer["elements"] if "members" in e]
    if [e["id"] for e in relations] != [CITY_RELATION]:
        raise RetryableError(f"city relation {CITY_RELATION} missing")
    return [m for m in relations[0]["members"] if m["type"] == "way"]


def _boundary(answer: Answer) -> list[list[Point]]:
    return [[_metres(p) for p in member["geometry"]] for member in _members(answer)]


def _roads(answer: Answer) -> list[dict[str, Any]]:
    return [e for e in answer["elements"] if "geometry" in e]


def _houses(answer: Answer) -> list[dict[str, Any]]:
    return [e for e in answer["elements"] if "addr:street" in e.get("tags", {})]


def check(answer: Answer) -> None:
    """Whether the answer holds a closed boundary, roads and addresses, none beyond its cap."""
    boundary = _boundary(answer)
    if sum(map(len, boundary)) > MAX_BOUNDARY:
        raise RetryableError(f"boundary of more than {MAX_BOUNDARY} points")
    ends = Counter(end for line in boundary for end in (line[0], line[-1]))
    if not boundary or any(count % 2 for count in ends.values()):
        raise RetryableError("the city's boundary is not closed")
    roads = _roads(answer)
    if not roads:
        raise RetryableError("no named roads along the boundary")
    if sum(len(road["geometry"]) for road in roads) > MAX_POINTS:
        raise RetryableError(f"roads of more than {MAX_POINTS} points")
    houses = _houses(answer)
    if not houses:
        raise RetryableError("no addresses along the boundary")
    if len(houses) > MAX_HOUSES:
        raise RetryableError(f"more than {MAX_HOUSES} addresses")
    lines = (line["geometry"] for line in (*_members(answer), *roads))
    points = chain(chain.from_iterable(lines), map(_position, houses))
    if not all(BOX.holds(point["lat"], point["lon"]) for point in points):
        raise RetryableError("a point far from Yerevan")


# --- Inside and outside -------------------------------------------------------------------------
class Deadline:
    """Ends work on an answer whose shape makes it slow: the caps bound its size, not its lines."""

    def __init__(self) -> None:
        self._end = time.monotonic() + READ_DEADLINE

    def check(self) -> None:
        if time.monotonic() > self._end:
            raise FetchError(f"reading the answer took longer than {READ_DEADLINE:.0f} s")


class City:
    """The city's area by its boundary's segments, in bands of latitude."""

    def __init__(self, lines: Iterable[Sequence[Point]]) -> None:
        self.deadline = Deadline()
        self._bands: defaultdict[int, list[Segment]] = defaultdict(list)
        for line in lines:
            for one, two in pairwise(line):
                for band in self._between(one, two):
                    self._bands[band].append((one, two))

    @staticmethod
    def _between(one: Point, two: Point) -> range:
        low, high = sorted((one[1], two[1]))
        return range(int(low // BAND), int(high // BAND) + 1)

    def holds(self, point: Point) -> bool:
        """Even-odd: an eastward ray crosses the boundary an odd number of times."""
        x, y = point
        inside = False
        for (x1, y1), (x2, y2) in self._bands.get(int(y // BAND), ()):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
        return inside

    def split(self, line: Sequence[Point]) -> tuple[float, float]:
        """Metres of a line inside and outside the city."""
        lengths = {True: 0.0, False: 0.0}
        for one, two in pairwise(line):
            self.deadline.check()
            near = {s for band in self._between(one, two) for s in self._bands.get(band, ())}
            cuts = sorted({0.0, 1.0, *filter(None, (_cut(one, two, *s) for s in near))})
            length = math.dist(one, two)
            for start, end in pairwise(cuts):
                self.deadline.check()
                middle = (start + end) / 2
                at = one[0] + (two[0] - one[0]) * middle, one[1] + (two[1] - one[1]) * middle
                lengths[self.holds(at)] += (end - start) * length
        return lengths[True], lengths[False]

    def distance(self, point: Point) -> float:
        """Metres to the boundary, exact up to `BAND`; more than that beyond it."""
        band = int(point[1] // BAND)
        near = {s for i in (-1, 0, 1) for s in self._bands.get(band + i, ())}
        return min((_distance(point, *segment) for segment in near), default=math.inf)


def _cut(one: Point, two: Point, three: Point, four: Point) -> float | None:
    """Where the first segment crosses the second, as a share of its length."""
    ax, ay = two[0] - one[0], two[1] - one[1]
    bx, by = four[0] - three[0], four[1] - three[1]
    cx, cy = three[0] - one[0], three[1] - one[1]
    if not (cross := ax * by - ay * bx):
        return None
    at, on = (cx * by - cy * bx) / cross, (cx * ay - cy * ax) / cross
    return at if 0 < at < 1 and 0 <= on <= 1 else None


def _distance(point: Point, one: Point, two: Point) -> float:
    dx, dy = two[0] - one[0], two[1] - one[1]
    square = dx * dx + dy * dy
    share = ((point[0] - one[0]) * dx + (point[1] - one[1]) * dy) / square if square else 0.0
    share = min(1.0, max(0.0, share))
    return math.dist(point, (one[0] + share * dx, one[1] + share * dy))


# --- Entries at the edge ------------------------------------------------------------------------
class Road(NamedTuple):
    ref: str
    norm: str  # its name's
    line: tuple[Point, ...]
    inside: float  # metres
    outside: float


@dataclass(frozen=True, slots=True)
class Edge:
    """What the answer says, names cleaned and normalised."""

    timestamp: str
    city: City
    roads: dict[str, Road]  # by ref
    houses: dict[str, list[tuple[Point, bool]]]  # and whether inside, by their street's norm


def read(answer: Answer) -> Edge:
    @cache
    def norm_of(name: str) -> str | None:
        found = clean_name(name)
        return normalize_name(found) if found and language_of(found) is HY else None

    city = City(_boundary(answer))
    roads: dict[str, Road] = {}
    for e in _roads(answer):
        ref = f"way {e['id']}"
        tags = clean_tags(e["tags"], ref)
        if kind_of(tags) is StreetType.STREET and (name := armenian_name(tags)) is not None:
            line = tuple(map(_metres, e["geometry"]))
            roads[ref] = Road(ref, normalize_name(name), line, *city.split(line))
    houses: defaultdict[str, list[tuple[Point, bool]]] = defaultdict(list)
    for e in _houses(answer):
        city.deadline.check()
        if (norm := norm_of(e["tags"]["addr:street"])) is not None:
            houses[norm].append((at := _metres(_position(e)), city.holds(at)))
    return Edge(answer["osm3s"]["timestamp_osm_base"], city, roads, dict(houses))


@dataclass(slots=True)
class Part:
    """An entry in one of its districts, or in all of them."""

    roads: dict[str, Road] = field(default_factory=dict)
    deep: bool = False  # it has a road the answer lacks: far inside
    within: set[Point] = field(default_factory=set)  # houses along them inside the city
    beyond: set[Point] = field(default_factory=set)  # and outside
    counted: int = 0  # houses of the name in the district, by the snapshot

    @property
    def metres(self) -> tuple[float, float]:
        roads = self.roads.values()
        return sum(road.inside for road in roads), sum(road.outside for road in roads)

    @property
    def of_a_village(self) -> bool:
        if self.deep or not self.roads:
            return False
        inside, outside = self.metres
        return outside > inside or bool(self.beyond and not self.within)

    @property
    def of_the_city(self) -> bool:
        """Whether anything speaks for the city: a house, or a district given by hand."""
        return bool(self.deep or not self.roads or self.within or self.counted)

    def join(self, other: Part) -> None:
        self.roads |= other.roads
        self.deep = self.deep or other.deep
        self.within |= other.within
        self.beyond |= other.beyond
        self.counted += other.counted

    def __str__(self) -> str:
        inside, outside = self.metres
        ids = [ref.removeprefix("way ") for ref in sorted(self.roads)]
        more = f" and {len(ids) - SHOWN} more" if len(ids) > SHOWN else ""
        return (
            f"{inside:.0f} m inside, {outside:.0f} m outside; houses along it "
            f"{len(self.within)} inside, {len(self.beyond)} outside, {self.counted} of the name in "
            f"the districts; way {', '.join(ids[:SHOWN])}{more}"
        )


class Finding(NamedTuple):
    norm: str
    districts: frozenset[int]
    whole: bool  # the entry, not only these districts of it
    street: StreetName | None  # the village's street that this is a lane of
    part: Part = Part()


def _grown(part: Part, others: Iterable[Road]) -> None:
    """Adds the roads of the name outside the city that join the part's, one after another."""
    left = {road.ref: road for road in others if road.ref not in part.roads}
    points = {point for road in part.roads.values() for point in road.line}
    while joined := [road for road in left.values() if not points.isdisjoint(road.line)]:
        for road in joined:
            part.roads[road.ref] = left.pop(road.ref)
            points.update(road.line)


def _parts(builder: Builder, edge: Edge) -> dict[str, dict[int, Part]]:
    """Every entry with a road at the edge, by district."""
    owner = {
        ref: norm
        for norm, group in builder.groups.items()
        for elements in (group.elements, group.merged_elements)
        for ref, kind in elements.items()
        if kind is StreetType.STREET
    }
    found: defaultdict[str, defaultdict[int, Part]] = defaultdict(lambda: defaultdict(Part))
    known: set[str] = set()
    for district in builder.snapshot.districts:
        for element in district.elements:
            known.add(element.ref)
            norm = owner.get(element.ref)
            if norm is None or district.relation not in builder.groups[norm].districts:
                continue
            part = found[norm][district.relation]
            if (road := edge.roads.get(element.ref)) is None:
                part.deep = True
            else:
                part.roads[road.ref] = road
    beyond: defaultdict[str, list[Road]] = defaultdict(list)
    for road in edge.roads.values():
        if road.ref not in known:
            beyond[road.norm].append(road)
    names: defaultdict[tuple[str, int], list[str]] = defaultdict(list)
    for name in beyond.keys() | edge.houses.keys():
        for district in builder.snapshot.districts:
            names[builder.target_of(name, {district.relation}), district.relation].append(name)
    for norm, parts in found.items():
        for relation in builder.groups[norm].districts:  # also by hand or by addresses alone
            part = parts[relation]
            if (addresses := builder.addresses.get(norm)) is not None:
                part.counted = addresses.districts[relation]
            if part.deep:
                continue
            alike = names.get((norm, relation), ())
            _grown(part, [road for name in alike for road in beyond.get(name, ())])
            segments = [pair for road in part.roads.values() for pair in pairwise(road.line)]
            for house, inside in (h for name in alike for h in edge.houses.get(name, ())):
                edge.city.deadline.check()
                if any(_distance(house, *segment) <= HOUSE_DISTANCE for segment in segments):
                    (part.within if inside else part.beyond).add(house)
    return {norm: dict(parts) for norm, parts in found.items()}


def _joined(parts: Iterable[Part]) -> Part:
    entry = Part()
    for part in parts:
        entry.join(part)
    return entry


def _is_whole(parts: Mapping[int, Part], villages: Set[int]) -> bool:
    """Whether each district is a village's, or the entry as a whole looks so and nothing in the
    other districts speaks for the city."""
    others = [part for district, part in parts.items() if district not in villages]
    return not others or (
        _joined(parts.values()).of_a_village and not any(part.of_the_city for part in others)
    )


def _key(name: str) -> StreetName:
    return street_key(name)[:2]


def _street_of(lane: str) -> StreetName | None:
    """Key and type of the street a lane is named after, its genitive included («Կորեացու փողոցի
    1-ին փակուղի»): the words up to the last type word before the lane's own."""
    words = lane.split()
    for end in range(len(words) - 1, 0, -1):
        if type_word(words[end - 1], strict=True) is not None:
            return _key(" ".join(words[:end]))
    return None


def findings(builder: Builder, edge: Edge) -> tuple[list[Finding], list[tuple[str, int]]]:
    """The entries and districts to look at, and the `at_edge` districts that found nothing.
    `builder` has built."""
    settled = {norm: override.at_edge for norm, override in builder.overrides.items()}
    entries = _parts(builder, edge)
    villages = {
        norm: {district for district, part in parts.items() if part.of_a_village}
        for norm, parts in entries.items()
    }
    # Where a name is a village's street: its lanes there are too.
    streets: defaultdict[StreetName, set[int]] = defaultdict(set)
    for norm, override in builder.overrides.items():
        streets[_key(norm)] |= DISTRICT_SLUGS.keys() if override.drop else override.outside
    for norm, parts in entries.items():
        if left := villages[norm] - settled.get(norm, frozenset()):
            streets[_key(norm)] |= DISTRICT_SLUGS.keys() if _is_whole(parts, left) else left
    found: list[Finding] = []
    for norm, parts in entries.items():
        street = _street_of(norm)
        lanes = {
            district
            for district in (streets.get(street, set()) & parts.keys()) - villages[norm]
            if parts[district].roads and not parts[district].deep
        }
        districts = frozenset(villages[norm] | lanes)
        if whole := _is_whole(parts, districts):
            districts = frozenset(parts)
        if districts:
            found.append(Finding(norm, districts, whole, street if lanes else None))
    seen = {(f.norm, district) for f in found for district in f.districts}
    stale = [
        (norm, district)
        for norm, at_edge in settled.items()
        for district in sorted(at_edge)
        if (norm, district) not in seen
    ]
    listed = [
        f._replace(
            districts=left,
            part=_joined(entries[f.norm][d] for d in (f.districts if f.whole else left)),
        )
        for f in found
        if (left := f.districts - settled.get(f.norm, frozenset()))
    ]
    return sorted(listed, key=lambda f: (not f.whole, f.norm)), stale


def missing(snapshot: Snapshot, edge: Edge) -> list[str]:
    """Named roads of the snapshot that lie at the edge by their centre, but not in the answer:
    OSM has changed since, and they would count as roads far inside."""
    return sorted(
        {
            element.ref
            for district in snapshot.districts
            for element in district.elements
            if kind_of(element.tags) is StreetType.STREET
            and armenian_name(element.tags) is not None
            and element.ref not in edge.roads
            and (
                not edge.city.holds(at := _metres({"lat": element.lat, "lon": element.lon}))
                or edge.city.distance(at) < NEAR
            )
        }
    )


# --- The command --------------------------------------------------------------------------------
def _read_saved(path: Path) -> Answer:
    try:
        with path.open("rb") as file:
            body = file.read(2 * MAX_ANSWER + 1)
    except OSError as exc:
        raise FetchError(f"cannot read {path} ({exc.strerror or type(exc).__name__})") from None
    if len(body) > 2 * MAX_ANSWER:  # written out again with indents
        raise FetchError(f"{path} is larger than {2 * MAX_ANSWER} bytes")
    answer = parse(body)
    check(answer)
    return answer


def _log(line: str) -> None:
    print(line, file=sys.stderr)


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    saved: Path = SAVED,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--saved", action="store_true", help="read the last answer, ask nothing")
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--overrides", type=Path, default=OVERRIDES)
    parser.add_argument("--directory", type=Path, default=DIRECTORY)
    args = parser.parse_args(argv)
    try:
        # The files first: a mistake in them costs no request.
        snapshot = load(args.snapshot)
        overrides = read_overrides(args.overrides)
        districts, streets = read_directory(args.directory)
        builder = Builder(
            snapshot,
            overrides.streets,
            kept_slugs(streets),
            overrides.districts,
            districts,
            overrides.words,
        )
        builder.build()
        slugs = builder.slugs()
        if args.saved:
            answer = _read_saved(saved)
        else:
            with make_client(transport) as client:
                fetcher = Fetcher(client, sleep=sleep, log=_log, parse=parse)
                _, answer = fetcher.run(QUERY, label="edge", check=check)
            write_atomically(saved, answer)
        edge = read(answer)
        listed, stale = findings(builder, edge)
    except (SnapshotError, BuildError, FetchError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    _log(f"snapshot of {snapshot.timestamp_osm_base}, edge of {edge.timestamp}")
    if absent := missing(snapshot, edge):
        _log(
            f"{len(absent)} roads of the snapshot are at the edge but not in the answer; when OSM"
            f" has changed since, fetch both again: {', '.join(absent[:SHOWN])}"
        )
    for norm, district in stale:
        name = show(builder.overrides[norm].name)
        _log(f"at_edge, but nothing is found there: {name}, {DISTRICT_SLUGS[district]}")
    _log(f"{len(listed)} entries to look at")
    for finding in listed:
        name = show(builder.groups[finding.norm].names[HY] or "")
        where = ", ".join(sorted(DISTRICT_SLUGS[district] for district in finding.districts))
        extent = "all" if finding.whole else "only"
        of = f"; a lane of {show(finding.street[0])}" if finding.street else ""
        print(f"{slugs[finding.norm]}  {name}  {extent} {where}: {finding.part}{of}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
