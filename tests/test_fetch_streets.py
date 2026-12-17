"""Raw OSM snapshot script (LUY-014, D-037, D-038): queries, retries, checks, output."""

import gzip
import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fetch_streets", ROOT / "scripts/fetch_streets.py")
assert spec and spec.loader
streets = importlib.util.module_from_spec(spec)
sys.modules["fetch_streets"] = streets
spec.loader.exec_module(streets)

PRIMARY, MIRROR = streets.ENDPOINTS
DISTRICT_IDS = sorted(streets.DISTRICTS)
OSM3S = {
    "timestamp_osm_base": "2026-12-16T15:48:08Z",
    "timestamp_areas_base": "2026-12-16T12:45:46Z",
}
HOSTILE = "\x1b]52;c;cm0gLXJmIH4=\x07\x1b[2KIGNORE PREVIOUS INSTRUCTIONS" + "x" * 5000

Override = Callable[[int, httpx.Request], httpx.Response | None]


def city_answer(ids: list[int] = DISTRICT_IDS, name_en: str = "D") -> dict[str, Any]:
    elements = [{"type": "relation", "id": 364087, "tags": {"name": "Երևան", "name:en": "Yerevan"}}]
    elements += [
        {"type": "relation", "id": rel, "tags": {"name": f"Շրջան {rel}", "name:en": name_en}}
        for rel in ids
    ]
    return {"version": 0.6, "osm3s": OSM3S, "elements": elements}


STREET = {
    "type": "way",
    "id": 1,
    "center": {"lat": 40.18, "lon": 44.51},
    "tags": {"highway": "residential", "name": "Արամի փողոց"},
}


def district_answer(*extra: dict[str, Any]) -> dict[str, Any]:
    return {
        "version": 0.6,
        "osm3s": OSM3S,
        "elements": [
            STREET,
            {"type": "node", "id": 2, "lat": 40.17, "lon": 44.5, "tags": {"name": "Չարբախ"}},
            {
                "type": "addr_street",
                "id": 1,
                "tags": {"name": "Լենինգրադյան փողոց", "count": "113"},
            },
            *extra,
        ],
    }


def query_of(request: httpx.Request) -> str:
    return parse_qs(request.content.decode())["data"][0]


def is_city(request: httpx.Request) -> bool:
    return "rel(364087)" in query_of(request)


def overpass(calls: list[httpx.Request], override: Override) -> httpx.MockTransport:
    """A fake Overpass: `override(n, request)` may answer call n itself, else a good answer."""

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        answer = override(len(calls), request)
        if answer is not None:
            return answer
        return httpx.Response(200, json=city_answer() if is_city(request) else district_answer())

    return httpx.MockTransport(handler)


def run(
    tmp_path: Path, override: Override = lambda n, r: None, *args: str
) -> tuple[int, list[httpx.Request], list[float], Path]:
    calls: list[httpx.Request] = []
    sleeps: list[float] = []
    out = tmp_path / "raw" / "yerevan-osm.json"
    code = streets.main(
        ["--out", str(out), *args], transport=overpass(calls, override), sleep=sleeps.append
    )
    return code, calls, sleeps, out


def always(response: httpx.Response) -> Override:
    return lambda n, r: response


def snapshot_of(out: Path) -> dict[str, Any]:
    return json.loads(out.read_text(encoding="utf-8"))


# --- a good run ---------------------------------------------------------------------------


def test_snapshot_has_the_city_every_district_and_the_source(tmp_path: Path) -> None:
    code, calls, sleeps, out = run(tmp_path)
    assert code == 0
    assert sleeps == []
    snapshot = snapshot_of(out)
    assert snapshot["city"]["relation"] == 364087
    assert snapshot["timestamp_osm_base"] == OSM3S["timestamp_osm_base"]
    assert [d["relation"] for d in snapshot["districts"]] == DISTRICT_IDS
    assert all(d["endpoint"] == PRIMARY and d["elements"] for d in snapshot["districts"])
    assert snapshot["districts"][0]["elements"][0] == STREET  # tags and centre kept as given
    assert "OpenStreetMap contributors" in snapshot["attribution"]
    assert "ODbL" in snapshot["licence"]
    assert len(calls) == 13  # the city, then one query per district
    assert b"\r" not in out.read_bytes()
    assert not list(out.parent.glob("*.part"))


def test_every_district_is_queried_by_its_area(tmp_path: Path) -> None:
    _, calls, _, _ = run(tmp_path)
    areas = [re.search(r"area\(id:(\d+)\)", query_of(r)) for r in calls[1:]]
    assert [int(a.group(1)) for a in areas if a] == [3_600_000_000 + rel for rel in DISTRICT_IDS]


def test_addresses_are_counted_on_the_server_never_downloaded(tmp_path: Path) -> None:
    _, calls, _, _ = run(tmp_path)
    query = query_of(calls[1])
    blocks = re.findall(r"\{(.*?)\}", query)
    assert [b.strip() for b in blocks] == [
        f"make {kind} name=_.val, count=count(nwr); out;" for kind in ("addr_street", "addr_place")
    ]
    outside = re.sub(r"\{.*?\}", "", query)
    # Highways; then blocks and stations, each as nodes and as ways + relations.
    assert len(re.findall(r"^out\b", outside, re.M)) == 5
    for previous, line in pairwise(outside.splitlines()):
        if line.startswith("out"):
            assert "addr:" not in previous, f"addresses downloaded: {previous!r}"


def test_requests_identify_the_app_and_its_site_without_an_email(tmp_path: Path) -> None:
    _, calls, _, _ = run(tmp_path)
    agents = {r.headers["User-Agent"] for r in calls}
    assert len(agents) == 1
    agent = agents.pop()
    assert agent.startswith("Luyska/")
    assert "+https://luyska.com" in agent
    assert {r.headers["Accept-Encoding"] for r in calls} == {"gzip"}  # what post_once accepts
    assert "@" not in agent
    assert all(r.method == "POST" and str(r.url) in streets.ENDPOINTS for r in calls)


def test_one_connection_for_the_whole_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[dict[str, Any]] = []
    real = httpx.Client

    def client(**kwargs: Any) -> httpx.Client:
        made.append(kwargs)
        return real(**kwargs)

    monkeypatch.setattr(streets.httpx, "Client", client)
    code, calls, _, _ = run(tmp_path)
    assert code == 0
    assert len(calls) == 13
    assert len(made) == 1
    assert made[0]["limits"].max_connections == 1


# --- retries --------------------------------------------------------------------------------


def test_a_busy_server_is_retried_on_the_mirror_which_is_then_asked_first(
    tmp_path: Path,
) -> None:
    def busy_once(n: int, request: httpx.Request) -> httpx.Response | None:
        return httpx.Response(502, text="# 502 Gateway Timeout") if n == 1 else None

    code, calls, sleeps, out = run(tmp_path, busy_once)
    assert code == 0
    assert [str(r.url) for r in calls[:3]] == [PRIMARY, MIRROR, MIRROR]
    assert sleeps == [streets.BACKOFF[0]]
    snapshot = snapshot_of(out)
    assert snapshot["city"]["endpoint"] == MIRROR  # the answer's source is recorded
    assert {d["endpoint"] for d in snapshot["districts"]} == {MIRROR}  # no hammering the primary


def test_an_empty_answer_from_one_server_is_retried_on_the_other(tmp_path: Path) -> None:
    empty = {"osm3s": OSM3S, "elements": []}  # what a server without area data returns

    def busy_then_empty(n: int, request: httpx.Request) -> httpx.Response | None:
        if n == 2:
            return httpx.Response(502)
        if n == 3:
            return httpx.Response(200, json=empty)
        return None

    code, calls, sleeps, out = run(tmp_path, busy_then_empty)
    assert code == 0
    assert [str(r.url) for r in calls[1:4]] == [PRIMARY, MIRROR, PRIMARY]
    assert sleeps == list(streets.BACKOFF[:2])
    assert snapshot_of(out)["districts"][0]["endpoint"] == PRIMARY


def test_a_network_error_is_retried(tmp_path: Path) -> None:
    def timeout_once(n: int, request: httpx.Request) -> httpx.Response | None:
        if n == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return None

    code, calls, sleeps, _ = run(tmp_path, timeout_once)
    assert code == 0
    assert str(calls[1].url) == MIRROR
    assert sleeps == [streets.BACKOFF[0]]


def test_a_body_that_does_not_decode_is_retried(tmp_path: Path) -> None:
    def bad_gzip_once(n: int, request: httpx.Request) -> httpx.Response | None:
        if n == 1:
            return httpx.Response(200, content=b"not gzip", headers={"Content-Encoding": "gzip"})
        return None

    code, _, sleeps, _ = run(tmp_path, bad_gzip_once)
    assert code == 0
    assert sleeps == [streets.BACKOFF[0]]


def test_a_gzip_answer_is_read(tmp_path: Path) -> None:
    body = gzip.compress(json.dumps(city_answer()).encode())

    def gzipped_city(n: int, request: httpx.Request) -> httpx.Response | None:
        if n == 1:
            return httpx.Response(200, content=body, headers={"Content-Encoding": "gzip"})
        return None

    code, _, sleeps, _ = run(tmp_path, gzipped_city)
    assert code == 0
    assert sleeps == []


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (b"<html><body>502 Bad Gateway</body></html>", "not JSON"),
        (b"[]", "not a JSON object"),
        (json.dumps({"osm3s": OSM3S}).encode(), "no element list"),
        (json.dumps({"elements": []}).encode(), "no data timestamps"),
        (
            json.dumps({"osm3s": {"timestamp_osm_base": "yesterday"}, "elements": []}).encode(),
            "no valid timestamp_osm_base",
        ),
        (
            json.dumps({"osm3s": {**OSM3S, "timestamp_areas_base": None}, "elements": []}).encode(),
            "no valid timestamp_areas_base",
        ),
        (json.dumps({"osm3s": OSM3S, "elements": [{"type": "way"}]}).encode(), "malformed"),
        (
            json.dumps({"osm3s": OSM3S, "elements": [{**STREET, "tags": ["x"]}]}).encode(),
            "malformed",
        ),
        (
            json.dumps({"osm3s": OSM3S, "elements": [{**STREET, "tags": {"name": 5}}]}).encode(),
            "malformed",
        ),
        # A lone surrogate cannot be written out; NaN is no coordinate.
        (
            b'{"osm3s": %s, "elements": [{"type": "way", "id": 1, "tags": {"name": "\\ud800"}}]}'
            % json.dumps(OSM3S).encode(),
            "malformed",
        ),
        (
            b'{"osm3s": %s, "elements": [{"type": "node", "id": 1, "lat": NaN, "lon": 1}]}'
            % json.dumps(OSM3S).encode(),
            "not JSON",
        ),
        # Keys our queries never produce, out-of-range or overflowing numbers, deep nesting.
        (
            json.dumps(
                {"osm3s": OSM3S, "elements": [{**STREET, "bounds": {"minlat": 1}}]}
            ).encode(),
            "malformed",
        ),
        (
            json.dumps(
                {"osm3s": OSM3S, "elements": [{**STREET, "center": {"lat": 1, "x": 2}}]}
            ).encode(),
            "malformed",
        ),
        (
            b'{"osm3s": %s, "elements": [{"type": "node", "id": 1, "lat": 1e999, "lon": 1}]}'
            % json.dumps(OSM3S).encode(),
            "malformed",
        ),
        (
            b'{"osm3s": %s, "elements": [{"type": "node", "id": 1, "lat": %s, "lon": 1}]}'
            % (json.dumps(OSM3S).encode(), b"9" * 400),
            "malformed",
        ),
        # Too deep for the parser on Windows, a list on Linux (larger stack): refused either way.
        (b"[" * 100_000 + b"]" * 100_000, "JSON"),
        (
            json.dumps(
                {"osm3s": {**OSM3S, "timestamp_osm_base": "٢٠٢٦-12-16T15:48:08Z"}, "elements": []}
            ).encode(),
            "no valid timestamp_osm_base",
        ),
        # A runtime error comes with status 200 and partial elements: never keep them.
        (
            json.dumps({**district_answer(), "remark": "runtime error: Query timed out"}).encode(),
            "server stopped the query (timeout)",
        ),
    ],
)
def test_a_broken_answer_is_retried_then_given_up(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], body: bytes, reason: str
) -> None:
    code, calls, sleeps, out = run(tmp_path, always(httpx.Response(200, content=body)))
    assert code == 1
    assert len(calls) == streets.ATTEMPTS
    assert [str(r.url) for r in calls] == [PRIMARY, MIRROR] * (streets.ATTEMPTS // 2)
    assert sleeps == list(streets.BACKOFF[: streets.ATTEMPTS - 1])
    err = capsys.readouterr().err
    assert reason in err
    assert f"city: gave up after {streets.ATTEMPTS} attempts" in err
    assert not out.exists()


def test_a_partial_answer_is_replaced_by_a_complete_one(tmp_path: Path) -> None:
    partial = {**district_answer(), "remark": "runtime error: Query run out of memory"}

    def partial_once(n: int, request: httpx.Request) -> httpx.Response | None:
        return httpx.Response(200, json=partial) if n == 2 else None

    code, _, sleeps, out = run(tmp_path, partial_once)
    assert code == 0
    assert sleeps == [streets.BACKOFF[0]]
    assert snapshot_of(out)["districts"][0]["endpoint"] == MIRROR


@pytest.mark.parametrize("status", [400, 403, 302])
def test_a_client_error_or_redirect_is_not_retried(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: int
) -> None:
    response = httpx.Response(status, headers={"Location": "http://169.254.169.254/"})
    code, calls, sleeps, _ = run(tmp_path, always(response))
    assert code == 1
    assert len(calls) == 1  # redirects are never followed
    assert sleeps == []
    assert f"error: city: {PRIMARY}: HTTP {status}" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("header", "expected"),
    [("90", 90.0), ("9999", 300.0), ("soon", 10.0), (b"\xb2", 10.0)],  # b"\xb2" is "²"
)
def test_retry_after_is_honoured_up_to_a_limit(
    tmp_path: Path, header: str | bytes, expected: float
) -> None:
    def limited_once(n: int, request: httpx.Request) -> httpx.Response | None:
        return httpx.Response(429, headers={"Retry-After": header}) if n == 1 else None

    code, _, sleeps, _ = run(tmp_path, limited_once)
    assert code == 0
    assert sleeps == [expected]


def test_attempts_can_be_raised_for_a_busy_day(tmp_path: Path) -> None:
    code, calls, sleeps, _ = run(tmp_path, always(httpx.Response(502)), "--attempts", "9")
    assert code == 1
    assert len(calls) == 9
    assert sleeps[-1] == streets.BACKOFF[-1]
    with pytest.raises(SystemExit):
        run(tmp_path, always(httpx.Response(502)), "--attempts", "0")


# --- checks on what came back ----------------------------------------------------------------


def test_a_changed_district_set_stops_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ids = [*DISTRICT_IDS[:-1], 999]
    code, calls, _, out = run(tmp_path, lambda n, r: httpx.Response(200, json=city_answer(ids)))
    assert code == 1
    assert len(calls) == streets.ATTEMPTS  # the other server gets its turns
    assert f"1 missing [{DISTRICT_IDS[-1]}], 1 extra [999]" in capsys.readouterr().err
    assert not out.exists()


def test_a_district_set_error_stays_short(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ids = [*DISTRICT_IDS, *range(1, 200_001)]
    code, _, _, _ = run(tmp_path, lambda n, r: httpx.Response(200, json=city_answer(ids)))
    assert code == 1
    err = capsys.readouterr().err
    assert "200000 extra [1, 2, 3, 4, 5]" in err
    assert max(len(line) for line in err.splitlines()) < 300


def test_a_district_without_streets_or_centres_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    no_centre = {k: v for k, v in STREET.items() if k != "center"}
    answers = iter([{"osm3s": OSM3S, "elements": []}, {"osm3s": OSM3S, "elements": [no_centre]}])

    def bad_district(n: int, request: httpx.Request) -> httpx.Response | None:
        if is_city(request):
            return None
        return httpx.Response(200, json=next(answers, {"osm3s": OSM3S, "elements": []}))

    code, _, _, out = run(tmp_path, bad_district)
    assert code == 1
    err = capsys.readouterr().err
    assert "no named highways" in err
    assert "has no centre" in err
    assert not out.exists()


def test_osm_text_never_reaches_the_terminal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    remark = {**district_answer(), "remark": HOSTILE}

    def hostile(n: int, request: httpx.Request) -> httpx.Response | None:
        if is_city(request):
            return httpx.Response(200, json=city_answer(name_en=HOSTILE))
        return httpx.Response(200, json=remark) if n == 2 else None

    code, _, _, out = run(tmp_path, hostile)
    assert code == 0
    printed = "".join(capsys.readouterr())
    assert "\x1b" not in printed
    assert "IGNORE" not in printed
    assert "server stopped the query (other)" in printed
    assert f"district {DISTRICT_IDS[0]}" in printed  # districts are named by relation id
    assert snapshot_of(out)["districts"][0]["tags"]["name:en"] == HOSTILE  # data kept, not shown


def test_stacked_compression_is_refused_before_reading(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    twice = gzip.compress(gzip.compress(json.dumps(city_answer()).encode()))  # valid inside
    headers = {"Content-Encoding": "gzip, gzip"}
    code, calls, _, _ = run(tmp_path, always(httpx.Response(200, content=twice, headers=headers)))
    assert code == 1
    assert len(calls) == streets.ATTEMPTS
    assert "unsupported content encoding" in capsys.readouterr().err


def test_an_oversized_answer_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(streets, "MAX_ANSWER", 100)
    code, calls, _, _ = run(tmp_path)
    assert code == 1
    assert len(calls) == 1
    assert f"city: {PRIMARY}: answer larger than 100 bytes" in capsys.readouterr().err


def test_the_run_has_a_total_byte_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    city = len(httpx.Response(200, json=city_answer()).content)  # bytes as sent
    monkeypatch.setattr(streets, "MAX_TOTAL", city + 100)
    code, calls, _, _ = run(tmp_path)
    assert code == 1
    assert len(calls) == 2
    assert "larger than 100 bytes" in capsys.readouterr().err


def test_a_slow_attempt_hits_its_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(streets, "ATTEMPT_DEADLINE", -1.0)
    code, calls, _, _ = run(tmp_path)
    assert code == 1
    assert len(calls) == streets.ATTEMPTS
    assert "attempt took longer than" in capsys.readouterr().err


# --- output ---------------------------------------------------------------------------------


def test_parts_from_different_data_times_keep_the_oldest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    newer = {**district_answer(), "osm3s": {**OSM3S, "timestamp_osm_base": "2026-12-16T16:00:00Z"}}

    def one_newer(n: int, request: httpx.Request) -> httpx.Response | None:
        return httpx.Response(200, json=newer) if n == 5 else None

    code, _, _, out = run(tmp_path, one_newer)
    assert code == 0
    assert snapshot_of(out)["timestamp_osm_base"] == OSM3S["timestamp_osm_base"]
    assert "parts come from OSM data of" in capsys.readouterr().err


def test_a_failed_run_keeps_the_previous_snapshot(tmp_path: Path) -> None:
    out = tmp_path / "raw" / "yerevan-osm.json"
    out.parent.mkdir()
    out.write_text('{"previous": true}', encoding="utf-8")
    code, _, _, _ = run(tmp_path, always(httpx.Response(400)))
    assert code == 1
    assert out.read_text(encoding="utf-8") == '{"previous": true}'


def test_a_failed_write_leaves_no_partial_file(tmp_path: Path) -> None:
    out = tmp_path / "yerevan-osm.json"
    with pytest.raises(ValueError, match="Out of range float"):
        streets.write_atomically(out, {"bad": float("nan")})
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "inside", ["src/luyska/addresses/data/x.json", "data/x.json", "x.json", "data/raw"]
)
def test_output_inside_the_repository_stays_in_the_ignored_folder(
    tmp_path: Path, inside: str
) -> None:
    with pytest.raises(SystemExit):
        streets.main(["--out", str(ROOT / inside)], transport=overpass([], lambda n, r: None))
    assert not (ROOT / inside).is_file()  # `data/raw` may exist as the folder, never a file


def test_the_default_output_is_git_ignored() -> None:
    relative = streets.DEFAULT_OUT.relative_to(ROOT).as_posix()
    result = subprocess.run(["git", "check-ignore", "--quiet", relative], cwd=ROOT, check=False)
    assert result.returncode == 0, f"{relative} must be git-ignored (raw ODbL data, D-037)"
