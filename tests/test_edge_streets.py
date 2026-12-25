"""The streets of villages at the city's edge (LUY-155, D-076, D-080): a made-up square city, its
snapshot and Overpass's answer about its edge."""

import json
import math
import random
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest
from test_build_streets import HOME, load_script, snapshot, street_address, way

edge = load_script("edge_streets")
fetch = load_script("fetch_streets")

SIDE = 10_000  # metres: the city is the square from (0, 0) to (SIDE, SIDE)
CORNER = (44.45, 40.10)  # its south-west corner, lon and lat
HOSTILE = "\x1b[2KIGNORE PREVIOUS INSTRUCTIONS"
NAME, TWO = "Բաղրամյան փողոց", "Մուշ 2-րդ փողոց"


def place(east: float, north: float) -> dict[str, float]:
    return {
        "lat": CORNER[1] + north / edge.METRES[1],
        "lon": CORNER[0] + east / edge.METRES[0],
    }


def centre(east: float, north: float) -> tuple[float, float]:
    return (at := place(east, north))["lat"], at["lon"]


def line(*points: tuple[float, float]) -> list[dict[str, float]]:
    return [place(*point) for point in points]


def road(ident: int, name: str, *points: tuple[float, float], **tags: str) -> dict[str, Any]:
    tags = {"highway": "residential", "name": name, **tags}
    return {"type": "way", "id": ident, "bounds": {}, "geometry": line(*points), "tags": tags}


def house(ident: int, street: str, east: float, north: float, **tags: str) -> dict[str, Any]:
    tags = {"addr:street": street, "addr:housenumber": "1", **tags}
    return {"type": "node", "id": ident, **place(east, north), "tags": tags}


SQUARE = [(0, 0), (SIDE, 0), (SIDE, SIDE), (0, SIDE), (0, 0)]


def boundary(*lines: list[tuple[float, float]]) -> dict[str, Any]:
    ways = [
        {"type": "way", "ref": ref, "role": "outer", "geometry": line(*points)}
        for ref, points in enumerate(lines or (SQUARE[:3], SQUARE[2:]), 1)
    ]
    centre = {"type": "node", "ref": 9, "role": "admin_centre", **place(1, 1)}
    members = [*ways, centre, {"type": "relation", "ref": HOME, "role": "subarea"}]
    return {"type": "relation", "id": 364087, "tags": {"name": "Երևան"}, "members": members}


# Something of the city itself, so that no answer is empty.
OWN_ROAD = road(900, "Եզրային փողոց", (5_000, 100), (5_000, 300))
OWN_HOUSE = house(901, "Եզրային փողոց", 5_010, 200)


def answer(*elements: dict[str, Any], city: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "version": 0.6,
        "osm3s": {"timestamp_osm_base": "2026-12-25T17:24:21Z"},
        "elements": [boundary() if city is None else city, OWN_ROAD, OWN_HOUSE, *elements],
    }


def overpass(calls: list[httpx.Request], *answers: Any) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=answers[min(len(calls), len(answers)) - 1])

    return httpx.MockTransport(handler)


@pytest.fixture
def run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[..., tuple[int, list[str], str]]:
    """The command on a made-up snapshot, answer and overrides: exit code, lines and stderr."""

    def run(
        found: Any, *elements: Any, overrides: dict[str, Any] | None = None, args: Any = ()
    ) -> tuple[int, list[str], str]:
        monkeypatch.setattr(edge, "load", lambda path: found)
        file = tmp_path / "overrides.json"
        streets = {name: {"why": "a test", **fields} for name, fields in (overrides or {}).items()}
        file.write_text(json.dumps({"about": "", "streets": streets}), encoding="utf-8")
        code = edge.main(
            ["--overrides", str(file), "--directory", str(tmp_path / "none.json"), *args],
            transport=overpass([], answer(*elements)),
            sleep=lambda seconds: None,
            saved=tmp_path / "edge.json",
        )
        out, err = capsys.readouterr()
        return code, out.splitlines(), err

    return run


# A village's street: 10 m of it in the city's south, the rest beyond the edge.
TOUCH = way(1, NAME, at=centre(3_000, -20), name_en="Baghramyan Street")
TOUCHING = road(1, NAME, (3_000, 10), (3_000, -50))
FURTHER = road(2, NAME, (3_000, -50), (3_000, -390))


# --- Inside and outside --------------------------------------------------------------------------
def city(*lines: list[tuple[float, float]]) -> Any:
    return edge.City(lines or [SQUARE])


def test_a_line_is_split_where_it_crosses_the_boundary() -> None:
    assert city().split([(3_000, 10), (3_000, -50)]) == pytest.approx((10, 50))
    assert city().split([(-100, 5_000), (SIDE + 300, 5_000)]) == pytest.approx((SIDE, 400))
    assert city().split([(1, 1), (1, 2), (500, 2)]) == pytest.approx((500, 0))
    notched = [(0, 0), (1_000, 0), (1_000, 1_000), (500, 100), (0, 1_000), (0, 0)]
    inside, outside = city(notched).split([(-100, 550), (1_100, 550)])
    assert (inside, outside) == pytest.approx((500, 700))


def test_any_line_is_split_as_its_points_say() -> None:
    chance = random.Random(155)  # noqa: S311
    star = [
        (chance.uniform(2_000, 5_000) * math.cos(a / 40 * math.tau),
         chance.uniform(2_000, 5_000) * math.sin(a / 40 * math.tau))
        for a in range(40)
    ]  # fmt: skip
    area = city([*star, star[0]])
    for _ in range(50):
        one, two = [(chance.uniform(-6e3, 6e3), chance.uniform(-6e3, 6e3)) for _ in range(2)]
        inside, outside = area.split([one, two])
        assert inside + outside == pytest.approx(math.dist(one, two))
        shares = [(i + 0.5) / 400 for i in range(400)]
        held = sum(
            area.holds((one[0] + (two[0] - one[0]) * s, one[1] + (two[1] - one[1]) * s))
            for s in shares
        )
        assert inside / (inside + outside) == pytest.approx(held / 400, abs=0.03)


def test_the_distance_to_the_boundary() -> None:
    assert city().distance((5_000, 120)) == pytest.approx(120)
    assert city().distance((-30, 5_000)) == pytest.approx(30)
    assert city().distance((5_000, 5_000)) >= edge.BAND


# --- What is listed ------------------------------------------------------------------------------
def test_a_villages_street_is_listed_with_its_roads_beyond_the_edge(run: Any) -> None:
    elsewhere = road(3, NAME, (9_000, -10), (9_000, -300))  # another village's, not joined
    houses = [house(10, NAME, 3_020, -200), house(11, NAME, 9_010, -100)]
    code, lines, err = run(snapshot(TOUCH), TOUCHING, FURTHER, elsewhere, *houses)
    assert code == 0
    assert lines == [
        'baghramyan-street  "Բաղրամյան փողոց"  all kentron: 10 m inside, 390 m outside; '
        "houses along it 0 inside, 1 outside, 0 of the name in the districts; way 1, 2"
    ]
    assert "1 entries to look at" in err


def test_a_street_with_most_of_its_road_and_a_house_inside_is_the_citys(run: Any) -> None:
    long = road(1, NAME, (3_000, 300), (3_000, -290))
    houses = [house(10, NAME, 3_010, -100), house(11, NAME, 3_010, 100)]
    assert run(snapshot(way(1, NAME, at=centre(3_000, 5))), long, *houses)[1] == []


def test_a_street_whose_houses_all_lie_outside_is_listed(run: Any) -> None:
    along = road(1, NAME, (3_000, 5), (3_400, 5))  # as Jrvezh's 3rd street
    houses = [house(10 + i, NAME, 3_000 + 50 * i, -20) for i in range(8)]
    # One address of the name elsewhere in the district hides nothing (review).
    stray = [street_address(NAME, 1), way(1, NAME, at=centre(3_200, 5))]
    ((listed),) = run(snapshot(*stray), along, *houses, house(99, NAME, 3_200, 600))[1]
    assert "400 m inside, 0 m outside; houses along it 0 inside, 8 outside, 1 of the" in listed
    assert run(snapshot(way(1, NAME, at=centre(3_200, 5))), along)[1] == []  # no house at all


def test_a_district_the_entry_has_through_a_villages_road_only(run: Any) -> None:
    """Regression (LUY-155): Gevorg Chaush Street of Ajapnyak was Davtashen's too, through a way of
    Kasakh that has the name without its type word."""
    deep = way(5, NAME, at=centre(5_000, 5_000))
    bare = NAME.removesuffix(" փողոց")
    touching = road(1, bare, (3_000, 10), (3_000, -50))
    found = snapshot(deep, next_door=[way(1, bare, at=centre(3_000, -20))])
    merged = {NAME: {"merge": [bare]}}
    houses = [house(10, bare, 3_020, -30)]
    ((listed),) = run(found, touching, *houses, overrides=merged)[1]
    assert "  only avan: 10 m inside, 50 m outside; houses along it 0 inside, 1 outside" in listed
    settled = {NAME: {"merge": [bare], "outside": ["avan"]}}
    assert run(found, touching, *houses, overrides=settled)[1] == []


def test_a_road_far_inside_makes_the_district_the_streets_own(run: Any) -> None:
    deep = way(5, NAME, at=centre(3_000, 900))
    assert run(snapshot(TOUCH, deep), TOUCHING, FURTHER)[1] == []


@pytest.mark.parametrize(
    ("home", "fields"),
    [
        ([street_address(NAME, 50)], {}),  # through its addresses alone
        ([], {"districts": ["kentron"]}),  # by hand
        ([way(5, NAME, at=centre(7_000, 175)), street_address(NAME, 9)], {}),
    ],
)
def test_a_street_of_the_city_is_never_wholly_a_villages(
    run: Any, home: list[Any], fields: dict[str, Any]
) -> None:
    """Regression (the reviewer agent): the village's road alone was summed up, and the line said
    "all" of a street with its own houses in another district."""
    found = snapshot(*home, next_door=[TOUCH])
    own = road(5, NAME, (7_000, 100), (7_000, 250))
    ((listed),) = run(found, own, TOUCHING, FURTHER, overrides={NAME: fields} if fields else {})[1]
    assert "  only avan: 10 m inside, 390 m outside; " in listed
    for key in ("at_edge", "outside"):
        settled = {NAME: {**fields, key: ["avan"]}}
        assert run(found, own, TOUCHING, FURTHER, overrides=settled)[1] == []


LANE = f"{NAME} 1-ին փակուղի"
SHORT = ((3_000, 5), (3_080, 5))  # inside, without a house


@pytest.mark.parametrize("lane", [LANE, "Բաղրամյան փողոցի 1-ին փակուղի", f"{NAME} նրբանցք"])
def test_a_lane_of_a_villages_street_is_listed_with_it(run: Any, lane: str) -> None:
    """Regression: a dead end of Arinj, most of it inside and without a house (D-076)."""
    found = snapshot(TOUCH, way(3, lane, at=centre(3_040, 5)))
    roads = (TOUCHING, FURTHER, road(3, lane, *SHORT))
    _, lines, _ = run(found, *roads)
    assert len(lines) == 2
    assert "  all kentron: 80 m inside, 0 m outside; " in lines[1]
    assert lines[1].endswith('; way 3; a lane of "բաղրամյան"')
    # So it is when the street is dropped, and not when the street is Yerevan's.
    ((listed),) = run(found, *roads, overrides={NAME: {"drop": True}})[1]
    assert "a lane of" in listed
    assert run(found, *roads, overrides={NAME: {"at_edge": ["kentron"]}})[1] == []


def test_a_lane_in_a_district_where_its_street_is_a_villages(run: Any) -> None:
    deep = way(5, NAME, at=centre(5_000, 5_000))
    found = snapshot(deep, next_door=[TOUCH, way(3, LANE, at=centre(3_040, 5))])
    roads = (TOUCHING, FURTHER, road(3, LANE, *SHORT))
    street, lane = run(found, *roads)[1][::-1]
    assert "  only avan: " in street
    assert "  all avan: " in lane and "a lane of" in lane
    ((listed),) = run(found, *roads, overrides={NAME: {"outside": ["avan"]}})[1]
    assert "a lane of" in listed
    # The same street's lane in its own district is the city's.
    found = snapshot(deep, way(3, LANE, at=centre(3_040, 5)), next_door=[TOUCH])
    assert len(run(found, *roads)[1]) == 1


def test_another_street_of_a_series_is_no_lane(run: Any) -> None:
    """«Մուշ 2-րդ փողոց» is no lane of «Մուշ փողոց»."""
    found = snapshot(TOUCH, way(3, TWO, at=centre(3_040, 5)))
    dropped = {NAME: {"drop": True}, "Մուշ փողոց": {"drop": True}}
    assert run(found, TOUCHING, road(3, TWO, *SHORT), overrides=dropped)[1] == []


def test_a_settled_entry_is_listed_no_more_but_in_a_new_district(run: Any) -> None:
    found = snapshot(TOUCH)
    assert run(found, TOUCHING, overrides={NAME: {"drop": True}})[1] == []
    kept = {NAME: {"at_edge": ["kentron"]}}
    code, lines, err = run(found, TOUCHING, overrides=kept)
    assert (code, lines) == (0, [])
    assert "nothing is found" not in err
    both = snapshot(TOUCH, next_door=[way(2, NAME, at=centre(3_000, -40))])
    ((listed),) = run(both, TOUCHING, FURTHER, overrides=kept)[1]
    assert "  all avan: " in listed


def test_an_at_edge_that_finds_nothing_is_named(run: Any) -> None:
    kept = {NAME: {"at_edge": ["kentron", "avan"]}}
    _, lines, err = run(snapshot(TOUCH), TOUCHING, overrides=kept)
    assert lines == []
    assert 'at_edge, but nothing is found there: "Բաղրամյան փողոց", avan' in err
    assert err.count("nothing is found") == 1


def test_a_road_of_the_edge_that_the_answer_lacks_is_named(run: Any) -> None:
    """Else it would count as one far inside, and hide a village's street."""
    found = snapshot(TOUCH, way(7, TWO, at=centre(6_000, 150)), way(8, TWO, at=centre(6_000, 900)))
    _, _, err = run(found, FURTHER)
    assert "2 roads of the snapshot are at the edge but not in the answer" in err
    assert "way 1, way 7" in err


def test_footways_and_other_scripts_are_no_streets(run: Any) -> None:
    path = road(1, NAME, (3_000, 10), (3_000, -50), highway="footway")
    latin = road(2, "Baghramyan Street", (3_000, 10), (3_000, -50))
    assert run(snapshot(way(5, TWO, at=centre(5_000, 900))), path, latin)[1] == []


# --- The answer ----------------------------------------------------------------------------------
def test_the_answer_is_asked_once_and_kept_without_other_tags(
    run: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = house(10, NAME, 3_020, -30, phone="+374 10 000000", operator="Ա. Բ.", name="Ա. Բ.")
    first = run(snapshot(TOUCH), TOUCHING, owner)
    kept = (tmp_path / "edge.json").read_text(encoding="utf-8")
    assert "phone" not in kept and "Ա. Բ." not in kept and "housenumber" not in kept
    monkeypatch.setattr(edge, "make_client", None)  # any request would fail
    assert run(snapshot(TOUCH), args=["--saved"]) == first


def test_the_query_names_the_city_and_both_distances(tmp_path: Path) -> None:
    calls: list[httpx.Request] = []
    with fetch.make_client(overpass(calls, answer())) as client:
        edge.Fetcher(client, parse=edge.parse).run(edge.QUERY, label="edge", check=edge.check)
    (request,) = calls
    query = parse_qs(request.content.decode())["data"][0]
    assert "rel(364087);" in query
    assert "around.edge:400" in query and "around.edge:700" in query


OPEN = boundary(SQUARE[:3], SQUARE[2:4])


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        (answer(city=OPEN), "boundary is not closed"),
        (answer(city={**boundary(), "members": []}), "boundary is not closed"),
        (answer(city={**boundary(), "id": 1}), "city relation 364087 missing"),
        (answer(boundary()), "city relation 364087 missing"),
        ({**answer(), "elements": [boundary(), OWN_HOUSE]}, "no named roads"),
        ({**answer(), "elements": [boundary(), OWN_ROAD]}, "no addresses"),
        (answer({**OWN_ROAD, "geometry": None}), "malformed element"),
        (answer({**OWN_ROAD, "geometry": [None, place(1, 1)]}), "malformed element"),
        (answer({**OWN_ROAD, "geometry": line((1, 1))}), "malformed element"),
        (answer({**OWN_ROAD, "geometry": [{"lat": 91, "lon": 1}] * 2}), "malformed element"),
        (answer({**OWN_ROAD, "geometry": [{"lat": 1}] * 2}), "malformed element"),
        (answer({**OWN_ROAD, "odd": HOSTILE}), "malformed element"),
        (answer(city={**boundary(), "members": [{"type": "way"}]}), "malformed element"),
        (answer(city={**boundary(), "members": [HOSTILE]}), "malformed element"),
        (answer({key: OWN_ROAD[key] for key in ("type", "id", "geometry")}), "malformed element"),
        (answer({**TOUCHING, "id": -(10**4_000)}), "malformed element"),
        (answer({**TOUCHING, "id": 2**63}), "malformed element"),
        (answer(road(1, NAME, (3_000, 10), (3_000, 90_000))), "a point far from Yerevan"),
        (answer(house(1, NAME, -90_000, 10)), "a point far from Yerevan"),
        (answer(city=boundary([*SQUARE[:-1], (0, -90_000), (0, 0)])), "a point far from Yerevan"),
        ({**answer(), "remark": HOSTILE}, "server stopped the query"),
        ({**answer(), "osm3s": {}}, "no valid timestamp_osm_base"),
    ],
)
def test_an_answer_that_is_not_whole_is_refused(
    bad: dict[str, Any],
    message: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(edge, "load", lambda path: snapshot(TOUCH))
    calls: list[httpx.Request] = []
    code = edge.main(
        ["--directory", str(tmp_path / "none.json")],
        transport=overpass(calls, bad),
        sleep=lambda seconds: None,
        saved=(saved := tmp_path / "edge.json"),
    )
    out, err = capsys.readouterr()
    assert (code, out) == (1, "")
    assert message in err
    assert "IGNORE" not in err
    assert len(calls) == fetch.ATTEMPTS
    assert not saved.exists()


def test_too_many_points_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(edge, "MAX_POINTS", 2)
    edge.check(answer())
    with pytest.raises(fetch.RetryableError, match="roads of more than 2 points"):
        edge.check(answer(TOUCHING))
    monkeypatch.setattr(edge, "MAX_POINTS", 9)
    monkeypatch.setattr(edge, "MAX_HOUSES", 1)
    with pytest.raises(fetch.RetryableError, match="more than 1 addresses"):
        edge.check(answer(house(10, NAME, 1, 1)))
    monkeypatch.setattr(edge, "MAX_BOUNDARY", 5)
    with pytest.raises(fetch.RetryableError, match="boundary of more than 5 points"):
        edge.check(answer())


@pytest.mark.parametrize(
    "value",
    [
        '{"HOSTILE": 1e999}',  # infinity, which `json.dumps` refuses, quoting the key
        '{"HOSTILE": ' * 5_000 + "1" + "}" * 5_000,
        '"HOSTILE \\ud800"',  # a lone surrogate, which cannot be written
    ],
)
@pytest.mark.parametrize("where", ['"admin_centre"', '"OpenStreetMap"'])
def test_what_the_script_does_not_read_goes_nowhere(
    where: str,
    value: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Regression (the security-auditor agent): such a value passed the checks, and the error of
    writing it out printed its key, the server's text, in a traceback."""
    monkeypatch.setattr(edge, "load", lambda path: snapshot(TOUCH))
    whole = answer(TOUCHING)
    whole["osm3s"]["copyright"] = "OpenStreetMap"
    body = json.dumps(whole)
    assert body.count(where) == 1
    code = edge.main(
        ["--directory", str(tmp_path / "none.json")],
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=body.replace(where, value).encode())
        ),
        sleep=lambda seconds: None,
        saved=(saved := tmp_path / "edge.json"),
    )
    out, err = capsys.readouterr()
    assert "HOSTILE" not in out + err
    if code == 0:  # else refused: too deep for the JSON reader
        assert "HOSTILE" not in saved.read_text(encoding="utf-8")
        assert saved.stat().st_size < 10_000


def test_a_slow_answer_is_given_up(run: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (the security-auditor agent): a boundary that zigzags across the city within the
    caps took hours to split the roads at."""
    monkeypatch.setattr(edge, "READ_DEADLINE", 0.0)
    code, lines, err = run(snapshot(TOUCH), TOUCHING)
    assert (code, lines) == (1, [])
    assert "error: reading the answer took longer than 0 s" in err


def test_a_mistake_in_the_files_costs_no_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(edge, "make_client", None)
    assert edge.main(["--snapshot", str(tmp_path / "none.json")]) == 1
    assert "cannot read" in capsys.readouterr().err
    monkeypatch.setattr(edge, "load", lambda path: snapshot(TOUCH))
    assert edge.main(["--saved"], saved=tmp_path / "none.json") == 1
    assert "cannot read" in capsys.readouterr().err


def test_names_are_printed_escaped(run: Any) -> None:
    name = "Բաղրամյան\N{RIGHT-TO-LEFT OVERRIDE} փողոց"  # a snapshot of the loader has none
    _, (listed,), _ = run(snapshot(way(1, name, at=centre(3_000, -20))), TOUCHING)
    assert "\N{RIGHT-TO-LEFT OVERRIDE}" not in listed


@pytest.mark.timed
def test_an_answer_at_its_limits_is_read_quickly() -> None:
    """The longest boundary and the most points of roads that the checks let through."""
    ring = [
        (5e3 + 4e3 * math.cos(i / 4_990 * math.tau), 5e3 + 4e3 * math.sin(i / 4_990 * math.tau))
        for i in range(4_990)
    ]
    wave = [(1_000 + i % 100 * 80, 1_000 + i / 7) for i in range(edge.MAX_POINTS - 100)]
    parts = [road(i, NAME, *wave[i : i + 1_001]) for i in range(0, len(wave) - 1, 1_000)]
    full = answer(*parts, city=boundary([*ring, ring[0]]))
    started = time.perf_counter()
    edge.check(full)
    edge.read(full)
    assert time.perf_counter() - started < 20
