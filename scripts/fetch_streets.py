"""Fetch a raw OpenStreetMap snapshot of Yerevan's streets through Overpass (LUY-014, D-037).

Run by hand when the street directory needs a refresh (a few times a year); the app never
runs it. One query lists the city's 12 districts, then one query per district area returns:
named highways (tags + centre), `place=neighbourhood` blocks, metro stations, and the
`addr:street` / `addr:place` values with their counts, grouped on the server (`for` + `make`)
so no address object is downloaded. A street crossing districts appears in each of them.

Overpass terms (FOSSGIS, overpass-api.de): an identifying User-Agent, one connection per
script, no mass downloads. A busy server, a broken or partial answer, or an answer that fails
the checks (wrong district set, no streets) is retried with backoff on the other server; the
server that answered last is asked first. OSM text is outsider text: only checked values
(relation ids, counts, strict timestamps, fixed messages) are printed (D-038). The output is
raw ODbL data in git-ignored `data/raw/`; `build_streets.py` builds the directory from it.

Usage: uv run python scripts/fetch_streets.py [--out PATH] [--attempts N]
"""

import argparse
import json
import os
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Final

import httpx

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR: Final = ROOT / "data" / "raw"  # git-ignored; never inside the package
DEFAULT_OUT: Final = RAW_DIR / "yerevan-osm.json"

CITY_RELATION: Final = 364087  # Yerevan, admin_level=4
AREA_OFFSET: Final = 3_600_000_000  # Overpass area id = relation id + this
# The 12 districts (admin_level=5), pinned: a changed set stops the run for a human to check
# (a vandalised or substituted boundary would otherwise flow into the directory). The slugs are
# ours (D-043): they are in URLs and the seed updates by them, so they never change.
DISTRICT_SLUGS: Final[Mapping[int, str]] = {
    13404214: "nubarashen",
    13404215: "shengavit",
    13404216: "erebuni",
    13404217: "nork-marash",
    13404218: "kentron",
    13404219: "malatia-sebastia",
    13404220: "nor-nork",
    13404250: "avan",
    13404296: "kanaker-zeytun",
    13404297: "arabkir",
    13404298: "davtashen",
    13404299: "ajapnyak",
}
DISTRICTS: Final = frozenset(DISTRICT_SLUGS)

ENDPOINTS: Final = (
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
)
SITE: Final = "https://luyska.com"
QUERY_TIMEOUT: Final = 180  # seconds, the server's limit for one query
TIMEOUT: Final = httpx.Timeout(30.0, read=QUERY_TIMEOUT + 30.0)
ATTEMPT_DEADLINE: Final = QUERY_TIMEOUT + 60.0  # a whole attempt, however slowly bytes trickle
MAX_ANSWER: Final = 16 * 1024 * 1024  # one district is ~1 MB
MAX_TOTAL: Final = 64 * 1024 * 1024  # the whole run
ATTEMPTS: Final = 6
MAX_ATTEMPTS: Final = 20
BACKOFF: Final = (10.0, 20.0, 40.0, 80.0, 120.0)  # seconds before attempts 2, 3, …
RETRY_AFTER_MAX: Final = 300.0
RETRY_STATUSES: Final = frozenset({429, 500, 502, 503, 504})
ENCODINGS: Final = ((), ("identity",), ("gzip",), ("deflate",))  # one layer at most
TIMESTAMP: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
STAMPS: Final = ("timestamp_osm_base", "timestamp_areas_base")  # the second: a query of areas
# What our `out` statements produce; any other key means a different or hostile server.
ELEMENT_KEYS: Final = frozenset({"type", "id", "tags", "center", "lat", "lon"})
RANGES: Final = {"lat": 90, "lon": 180}

CITY_QUERY: Final = """[out:json][timeout:{timeout}];
rel({city});
out tags;
area(id:{area})->.city;
rel(area.city)["boundary"="administrative"]["admin_level"="5"];
out tags;
"""

# Statement order is the output order; `build_streets.py` tells the parts apart by tags.
DISTRICT_QUERY: Final = """[out:json][timeout:{timeout}];
area(id:{area})->.d;
way(area.d)["highway"]["name"];
out tags center qt;
nwr(area.d)["place"="neighbourhood"]->.n;
node.n;
out body qt;
(way.n; rel.n;);
out tags center qt;
nwr(area.d)["railway"="station"]["station"="subway"]->.m;
node.m;
out body qt;
(way.m; rel.m;);
out tags center qt;
nwr(area.d)["addr:street"]->.s;
for.s (t["addr:street"]) {{ make addr_street name=_.val, count=count(nwr); out; }}
nwr(area.d)["addr:place"]->.p;
for.p (t["addr:place"]) {{ make addr_place name=_.val, count=count(nwr); out; }}
"""

Answer = dict[str, Any]
Check = Callable[[Answer], None]
Parse = Callable[[bytes], Answer]


class FetchError(RuntimeError):
    """A query failed for good; the message holds only our own text and checked values."""


class RetryableError(FetchError):
    """A failure worth another attempt (busy server, timeout, broken or failed answer)."""

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def user_agent() -> str:
    """Name the app and its site (Overpass terms); never a personal address."""
    try:
        app_version = version("luyska")
    except PackageNotFoundError:
        app_version = "dev"
    return f"Luyska/{app_version} street-directory-fetch (+{SITE})"


def retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After", "").strip()
    if value.isascii() and value.isdigit():  # "²".isdigit() is true, float("²") is not
        return min(float(value), RETRY_AFTER_MAX)
    return None


def remark_kind(remark: object) -> str:
    """A fixed word for the server's remark; its text is never printed."""
    text = str(remark).casefold()
    if "timed out" in text or "timeout" in text:
        return "timeout"
    if "memory" in text:
        return "out of memory"
    return "other"


def read_capped(response: httpx.Response, *, limit: int, deadline: float) -> bytes:
    chunks: list[bytes] = []
    size = 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > limit:
            raise FetchError(f"answer larger than {limit} bytes")
        if time.monotonic() > deadline:
            raise RetryableError(f"attempt took longer than {ATTEMPT_DEADLINE:.0f} s")
        chunks.append(chunk)
    return b"".join(chunks)


def _refuse_constant(name: str) -> float:
    raise ValueError(name)  # NaN / Infinity: not JSON, and not a coordinate


def is_text(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        value.encode("utf-8")  # a lone surrogate cannot be written out
    except UnicodeEncodeError:
        return False
    return True


def coordinates_ok(point: Mapping[str, object]) -> bool:
    return all(
        type(value) in (int, float) and -RANGES[key] <= value <= RANGES[key]  # type: ignore[operator]
        for key, value in point.items()
        if key in RANGES
    )


def element_ok(e: object) -> bool:
    if not (isinstance(e, dict) and e.keys() <= ELEMENT_KEYS):
        return False
    if not (is_text(e.get("type")) and type(e.get("id")) is int):
        return False
    tags = e.get("tags", {})
    if not (isinstance(tags, dict) and all(is_text(k) and is_text(v) for k, v in tags.items())):
        return False
    center = e.get("center", {})
    if not (isinstance(center, dict) and center.keys() <= RANGES.keys()):
        return False
    return coordinates_ok(e) and coordinates_ok(center)


def parse_answer(
    body: bytes,
    *,
    well_formed: Callable[[object], bool] = element_ok,
    stamps: Sequence[str] = STAMPS,
) -> Answer:
    """Overpass JSON: checked elements and strict timestamps; a `remark` means a failed run."""
    try:
        data = json.loads(body, parse_constant=_refuse_constant)
    except ValueError, RecursionError:  # also deep nesting
        raise RetryableError("answer is not JSON") from None
    if not isinstance(data, dict):
        raise RetryableError("answer is not a JSON object")
    if data.get("remark"):  # timeout or memory stops come with status 200 and partial elements
        raise RetryableError(f"server stopped the query ({remark_kind(data['remark'])})")
    elements = data.get("elements")
    if not isinstance(elements, list):
        raise RetryableError("answer has no element list")
    if not all(well_formed(e) for e in elements):
        raise RetryableError("answer has a malformed element")
    osm3s = data.get("osm3s")
    if not isinstance(osm3s, dict):
        raise RetryableError("answer has no data timestamps")
    for key in stamps:
        value = osm3s.get(key)
        if not (isinstance(value, str) and TIMESTAMP.fullmatch(value)):
            raise RetryableError(f"answer has no valid {key}")
    return data


def post_once(
    client: httpx.Client,
    endpoint: str,
    query: str,
    *,
    limit: int,
    parse: Parse = parse_answer,
) -> tuple[Answer, int]:
    """One attempt; return the checked answer and its size in bytes."""
    deadline = time.monotonic() + ATTEMPT_DEADLINE
    try:
        with client.stream("POST", endpoint, data={"data": query}) as response:
            if response.status_code in RETRY_STATUSES:
                raise RetryableError(
                    f"HTTP {response.status_code}", retry_after=retry_after(response)
                )
            if response.status_code != 200:
                raise FetchError(f"HTTP {response.status_code}")
            layers = tuple(
                v.strip().lower()
                for v in response.headers.get_list("content-encoding", split_commas=True)
            )
            if layers not in ENCODINGS:  # stacked layers would decompress past the cap at once
                raise RetryableError("unsupported content encoding")
            body = read_capped(response, limit=limit, deadline=deadline)
    except httpx.RequestError as exc:  # network errors and undecodable bodies
        raise RetryableError(type(exc).__name__) from None
    return parse(body), len(body)


class Fetcher:
    """Runs queries on one client: alternating endpoints, backoff, a byte budget."""

    def __init__(
        self,
        client: httpx.Client,
        *,
        attempts: int = ATTEMPTS,
        sleep: Callable[[float], None] = time.sleep,
        log: Callable[[str], None] = print,
        parse: Parse = parse_answer,
    ) -> None:
        self.client = client
        self.parse = parse
        self.attempts = attempts
        self.sleep = sleep
        self.log = log
        self.first = 0  # index of the endpoint to ask first: the one that answered last
        self.budget = MAX_TOTAL

    def run(self, query: str, *, label: str, check: Check) -> tuple[str, Answer]:
        """One query; return (endpoint, answer) once an answer passes `check`."""
        for attempt in range(self.attempts):
            index = (self.first + attempt) % len(ENDPOINTS)
            endpoint = ENDPOINTS[index]
            try:
                answer, size = post_once(
                    self.client,
                    endpoint,
                    query,
                    limit=min(MAX_ANSWER, self.budget),
                    parse=self.parse,
                )
                check(answer)
            except RetryableError as exc:
                if attempt == self.attempts - 1:
                    raise FetchError(
                        f"{label}: gave up after {self.attempts} attempts ({exc})"
                    ) from None
                delay = BACKOFF[min(attempt, len(BACKOFF) - 1)]
                if exc.retry_after is not None:
                    delay = max(delay, exc.retry_after)
                self.log(f"{label}: {endpoint}: {exc}; retrying in {delay:.0f} s")
                self.sleep(delay)
            except FetchError as exc:
                raise FetchError(f"{label}: {endpoint}: {exc}") from None
            else:
                self.first = index
                self.budget -= size
                return endpoint, answer
        raise AssertionError("unreachable")


def check_city(answer: Answer) -> None:
    ids = {e["id"] for e in answer["elements"] if e["type"] == "relation"}
    if CITY_RELATION not in ids:
        raise RetryableError(f"city relation {CITY_RELATION} missing")
    found = ids - {CITY_RELATION}
    if found != DISTRICTS:
        missing, extra = sorted(DISTRICTS - found), sorted(found - DISTRICTS)
        raise RetryableError(  # ids only, and few of them: the text may reach Claude's context
            f"district set differs: {len(missing)} missing {missing[:5]}, "
            f"{len(extra)} extra {extra[:5]}"
        )


def check_district(answer: Answer) -> None:
    ways = [e for e in answer["elements"] if e["type"] == "way" and "highway" in e.get("tags", {})]
    if not ways:
        raise RetryableError("no named highways (area data missing?)")
    if not all({"lat", "lon"} <= set(e.get("center", {})) for e in ways):
        raise RetryableError("a highway way has no centre")


def part(endpoint: str, answer: Answer) -> dict[str, Any]:
    osm3s = answer["osm3s"]
    return {
        "endpoint": endpoint,
        "timestamp_osm_base": osm3s["timestamp_osm_base"],
        "timestamp_areas_base": osm3s["timestamp_areas_base"],
    }


def fetch(fetcher: Fetcher) -> dict[str, Any]:
    """The whole snapshot: city, its districts sorted by relation id, their elements."""
    query = CITY_QUERY.format(
        timeout=QUERY_TIMEOUT, city=CITY_RELATION, area=AREA_OFFSET + CITY_RELATION
    )
    endpoint, answer = fetcher.run(query, label="city", check=check_city)
    by_id = {e["id"]: e for e in answer["elements"] if e["type"] == "relation"}
    snapshot: dict[str, Any] = {
        "source": "OpenStreetMap, through the Overpass API",
        "licence": "ODbL 1.0 (https://opendatacommons.org/licenses/odbl/1-0/)",
        "attribution": "© OpenStreetMap contributors (https://www.openstreetmap.org/copyright)",
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "user_agent": fetcher.client.headers.get("User-Agent"),
        "city": {
            "relation": CITY_RELATION,
            "tags": by_id[CITY_RELATION].get("tags", {}),
            **part(endpoint, answer),
        },
        "districts": [],
    }
    for relation in sorted(DISTRICTS):
        label = f"district {relation}"
        query = DISTRICT_QUERY.format(timeout=QUERY_TIMEOUT, area=AREA_OFFSET + relation)
        endpoint, answer = fetcher.run(query, label=label, check=check_district)
        elements = answer["elements"]
        fetcher.log(f"{label}: {len(elements)} elements")
        snapshot["districts"].append(
            {
                "relation": relation,
                "tags": by_id[relation].get("tags", {}),
                **part(endpoint, answer),
                "elements": elements,
            }
        )
    stamps = sorted(
        {snapshot["city"]["timestamp_osm_base"]}
        | {d["timestamp_osm_base"] for d in snapshot["districts"]}
    )
    if len(stamps) > 1:
        fetcher.log(f"parts come from OSM data of {stamps[0]} to {stamps[-1]}")
    snapshot["timestamp_osm_base"] = stamps[0]  # the oldest part: what the snapshot vouches for
    return snapshot


def write_atomically(path: Path, snapshot: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    try:
        text = json.dumps(snapshot, ensure_ascii=False, indent=1, allow_nan=False)
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, path)  # readers never see a half-written file
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def make_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """One connection for the whole run (Overpass terms: one per script)."""
    return httpx.Client(
        # gzip only: brotli or zstandard, if ever installed, would make httpx offer encodings
        # that post_once refuses.
        headers={"User-Agent": user_agent(), "Accept-Encoding": "gzip"},
        timeout=TIMEOUT,
        limits=httpx.Limits(max_connections=1, max_keepalive_connections=1),
        transport=transport,
    )


def output_path(value: str) -> Path:
    """Raw ODbL data stays in git-ignored `data/raw/` when written inside the repository."""
    path = Path(value).resolve()
    if path.is_relative_to(ROOT) and RAW_DIR not in path.parents:  # `data/raw` itself too
        raise argparse.ArgumentTypeError(f"inside the repository only under {RAW_DIR}")
    return path


def attempts(value: str) -> int:
    number = int(value)
    if not 1 <= number <= MAX_ATTEMPTS:
        raise argparse.ArgumentTypeError(f"1 to {MAX_ATTEMPTS}")
    return number


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out", type=output_path, default=DEFAULT_OUT, help=f"default: {DEFAULT_OUT}"
    )
    parser.add_argument(
        "--attempts", type=attempts, default=ATTEMPTS, help=f"per query (default {ATTEMPTS})"
    )
    args = parser.parse_args(argv)

    def log(line: str) -> None:
        print(line, file=sys.stderr)

    try:
        with make_client(transport) as client:
            snapshot = fetch(Fetcher(client, attempts=args.attempts, sleep=sleep, log=log))
    except FetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    write_atomically(args.out, snapshot)
    print(f"wrote {args.out} (OSM data of {snapshot['timestamp_osm_base']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
