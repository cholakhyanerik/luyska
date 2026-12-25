"""ENA's addresses resolved (LUY-027): `luyska.parsers.ena.resolve` on every fixture, stored as
targets and unparsed lines. Names of people are made up (D-052)."""

import hashlib
import json
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from time import perf_counter

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy

from luyska.addresses.houses import parse_houses
from luyska.addresses.normalize import street_key
from luyska.addresses.resolve import (
    Address,
    Line,
    Resolved,
    Resolver,
    line_values,
    target_values,
)
from luyska.addresses.seed import seed_addresses
from luyska.languages import Language
from luyska.models import (
    District,
    Outage,
    OutageKind,
    OutageTarget,
    SettlementKind,
    Street,
    UnparsedLine,
    UnparsedReason,
    Utility,
)
from luyska.parsers.ena import page_url
from luyska.parsers.ena import resolve as ena_resolve
from luyska.parsers.ena.emergency import EmergencyLog, outage_values, parse_emergency
from luyska.parsers.ena.planned import (
    SPAN_ID,
    PlannedAnnouncement,
    PlannedPlace,
    PlannedSlot,
    RegionKind,
    parse_planned,
    people_mask,
)
from luyska.parsers.ena.resolve import resolve_row, resolve_slot

FOLDER = Path(__file__).resolve().parent / "fixtures" / "ena"
SOURCES = json.loads((FOLDER / "sources.json").read_text(encoding="utf-8"))["fixtures"]
LOGS = sorted(n for n, e in SOURCES.items() if "emergency" in e["parts"] and "-hy." in n)
ANNOUNCEMENTS = sorted(n for n, e in SOURCES.items() if "planned" in e["parts"] and "-hy." in n)
URL = page_url(Language.HY)
YEREVAN = "ԵՐԵՎԱՆ"
# Labelled by hand (LUY-019, LUY-123), those rightly left candidates, and the names no entry may
# be given yet.
LABELS = json.loads((FOLDER / "yerevan-street-names.json").read_text(encoding="utf-8"))
NAMES: dict[str, list[str]] = LABELS["names"]
UNSURE = frozenset(LABELS["unsure"])
OVERRIDES = Path(__file__).resolve().parents[1] / "data" / "street_overrides.json"
UNIDENTIFIED = frozenset(json.loads(OVERRIDES.read_text(encoding="utf-8")).get("unidentified", {}))


@cache
def log(name: str) -> EmergencyLog:
    return parse_emergency((FOLDER / name).read_bytes().decode("utf-8"), Language.HY)


@cache
def announcement(name: str) -> PlannedAnnouncement:
    captured = datetime.strptime(str(SOURCES[name]["captured"]), "%Y-%m-%dT%H:%M:%SZ")
    html = (FOLDER / name).read_bytes().decode("utf-8")
    return parse_planned(html, Language.HY, now=captured.replace(tzinfo=UTC))


def slots(name: str) -> list[PlannedSlot]:
    return [found for day in announcement(name).days for found in day.slots]


@pytest.fixture
def resolver(db: SQLAlchemy) -> Resolver:
    seed_addresses(db.session)
    return Resolver(db.session)


def store_log(db: SQLAlchemy, resolver: Resolver, name: str) -> dict[str, int]:
    """One run over a log: its outages, then their targets and lines; the ids by hash."""
    found = log(name)
    db.session.execute(sa.insert(Outage), outage_values(found, URL))
    ids = dict(db.session.execute(sa.select(Outage.content_hash, Outage.id)).all())
    targets: list[dict[str, object]] = []
    lines: list[dict[str, object]] = []
    for digest, rows in found.by_outage().items():
        resolved = resolve_row(resolver, rows[0])
        targets += target_values(ids[digest], resolved)
        lines += line_values(
            resolved.lines,
            source_url=URL,
            language=Language.HY,
            outage_id=ids[digest],
            outage_hash=digest,
        )
    if targets:
        db.session.execute(sa.insert(OutageTarget), targets)
    if lines:
        db.session.execute(sa.insert(UnparsedLine), lines)
    return ids


def without_target_or_line(db: SQLAlchemy) -> int:
    return db.session.scalar(
        sa.select(sa.func.count())
        .select_from(Outage)
        .where(
            ~sa.exists().where(OutageTarget.outage_id == Outage.id),
            ~sa.exists().where(UnparsedLine.outage_id == Outage.id),
        )
    )


# --- The emergency log --------------------------------------------------------------------------
def test_a_fixture_run_stores_targets_and_a_reason_for_every_unresolved_row(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    ids = store_log(db, resolver, "2026-12-20-hy.html")
    assert len(ids) == 925
    assert without_target_or_line(db) == 0
    reasons = Counter(db.session.scalars(sa.select(UnparsedLine.reason)))
    # Villages and towns wait for «Regions»: each of their outages has one line and no target.
    elsewhere = {d for d, rows in log("2026-12-20-hy.html").by_outage().items()
                 if rows[0].settlement.name != YEREVAN}  # fmt: skip
    assert reasons[UnparsedReason.UNKNOWN_SETTLEMENT] == len(elsewhere) == 641
    hit = set(db.session.scalars(sa.select(OutageTarget.outage_id).distinct()))
    assert hit.isdisjoint(ids[d] for d in elsewhere)
    # Yerevan: every outage reaches its streets (the last one, «ՀԱՂԹԱՆԱԿԻ փող. 1»: LUY-132).
    assert len(hit) == len(ids) - len(elsewhere)
    assert reasons[UnparsedReason.UNKNOWN_STREET] == 0
    assert reasons[UnparsedReason.MALFORMED] == 0


def targets_of(db: SQLAlchemy, address: str) -> list[tuple[str | None, str | None, str | None]]:
    """District slug, street slug and house text of the stored targets of one address."""
    return sorted(
        db.session.execute(
            sa.select(District.slug, Street.slug, OutageTarget.house_text)
            .select_from(OutageTarget)
            .join(Outage, Outage.id == OutageTarget.outage_id)
            .outerjoin(District, District.id == OutageTarget.district_id)
            .outerjoin(Street, Street.id == OutageTarget.street_id)
            .where(Outage.raw_text.contains(f"| {address} |"))
        ).all(),
        key=str,
    )


def test_fixture_rows_reach_their_districts_ways_and_roads(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    store_log(db, resolver, "2026-12-20-hy.html")
    assert targets_of(db, "ք.ԵՐԵՎԱՆ, ԴԱՎԹԱՇԵՆ թաղ.") == [("davtashen", None, None)]
    assert set(targets_of(db, "ք.ԵՐԵՎԱՆ, ԱՃԱՌՅԱՆ փող. 2 փակ. 6")) == {
        (None, "hrachya-acharyan-street-2nd-dead-end", "6")
    }
    assert {d for d, _, _ in targets_of(db, "ք.ԵՐԵՎԱՆ, ՆՈՒԲԱՐԱՇԵՆԻ խճ.")} == {None}


def test_a_second_run_finds_the_lines_it_stored(db: SQLAlchemy, resolver: Resolver) -> None:
    """The same page again: every line's hash is already there (LUY-028 upserts by it)."""
    ids = store_log(db, resolver, "2026-12-20-hy.html")
    stored = set(db.session.scalars(sa.select(UnparsedLine.content_hash)))
    again = Resolver(db.session)
    for digest, rows in log("2026-12-20-hy.html").by_outage().items():
        lines = resolve_row(again, rows[0]).lines
        values = line_values(
            lines, source_url=URL, language=Language.HY, outage_id=ids[digest], outage_hash=digest
        )
        assert {v["content_hash"] for v in values} <= stored


@pytest.mark.parametrize("name", LOGS)
def test_every_row_of_every_log_resolves_to_a_target_or_a_line(
    resolver: Resolver, name: str
) -> None:
    for rows in log(name).by_outage().values():
        resolved = resolve_row(resolver, rows[0])
        assert resolved.targets or resolved.lines, rows[0].address
        if rows[0].settlement.name != YEREVAN:
            assert resolved == ((), (Line(UnparsedReason.UNKNOWN_SETTLEMENT, rows[0].address),))


@pytest.mark.parametrize("name", LOGS)
def test_every_yerevan_name_of_every_log_is_labelled_and_reaches_a_target(
    db: SQLAlchemy, resolver: Resolver, name: str
) -> None:
    """LUY-123: a log saved later brings its new names to `yerevan-street-names.json`, labelled
    by hand; each reaches a target unless `data/street_overrides.json` holds it as unidentified,
    a row without an area or a way exactly its labelled streets, and only a name of several
    streets (or one the labels call unsure) ends as candidates."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())
    for rows in log(name).by_outage().values():
        row = rows[0]
        if row.settlement.name != YEREVAN or not row.street:
            continue
        assert row.street in NAMES, row.street
        resolved = resolve_row(resolver, row)
        reasons = {line.reason for line in resolved.lines}
        if row.street in UNIDENTIFIED:
            assert (resolved.targets, reasons) == ((), {UnparsedReason.UNKNOWN_STREET})
            continue
        assert resolved.targets, row.address
        assert UnparsedReason.UNKNOWN_STREET not in reasons, row.address
        if UnparsedReason.AMBIGUOUS_STREET in reasons:
            assert len(NAMES[row.street]) > 1 or row.street in UNSURE, row.address
        if NAMES[row.street] and not (row.area or row.houses.way):
            found = {slugs[t["street_id"]] for t in resolved.targets if t["street_id"]}
            assert found == set(NAMES[row.street]), row.address


def test_a_name_labelled_without_a_street_is_a_district_or_unidentified(
    resolver: Resolver,
) -> None:
    """LUY-123: «[]» in the labels is a whole district («ԴԱՎԹԱՇԵՆ թաղ.») or an unidentified
    name; anything else a label without a street hides is a gap of the directory."""
    without = sorted(name for name, slugs in NAMES.items() if not slugs)
    assert set(without) > UNIDENTIFIED
    for name in without:
        resolved = resolver.resolve(
            Address(settlement=YEREVAN, text=name, kind=SettlementKind.CITY, street=name)
        )
        if name in UNIDENTIFIED:
            assert resolved == ((), (Line(UnparsedReason.UNKNOWN_STREET, name),))
        else:
            assert [(bool(t["district_id"]), t["street_id"]) for t in resolved.targets] == [
                (True, None)
            ], name


# --- The planned announcement -------------------------------------------------------------------
def store_slots(db: SQLAlchemy, resolver: Resolver, name: str) -> int:
    """One run over an announcement: an outage per slot and span (its key is LUY-028's: here a
    made-up one), then targets and lines; how many outages of slots that name a place."""
    count = 0
    for i, found in enumerate(slots(name)):
        if not found.places and not found.unread:  # companies and institutions only: notes
            assert found.notes
            assert resolve_slot(resolver, found) == ((), ())
            continue
        resolved = resolve_slot(resolver, found)
        for j, span in enumerate(found.spans):
            digest = hashlib.sha256(f"test\n{name}\n{i}\n{j}".encode()).hexdigest()
            outage_id = db.session.scalar(
                sa.insert(Outage)
                .values(
                    utility=Utility.POWER,
                    kind=OutageKind.PLANNED,
                    starts_at=span.starts_at,
                    ends_at=span.ends_at,
                    source_url=URL,
                    raw_text=found.text,
                    language=Language.HY,
                    content_hash=digest,
                )
                .returning(Outage.id)
            )
            assert outage_id is not None
            if targets := target_values(outage_id, resolved):
                db.session.execute(sa.insert(OutageTarget), targets)
            if lines := line_values(
                resolved.lines,
                source_url=URL,
                language=Language.HY,
                outage_id=outage_id,
                outage_hash=digest,
            ):
                db.session.execute(sa.insert(UnparsedLine), lines)
            count += 1
    return count


@pytest.mark.parametrize("name", ["2026-12-08-hy.html", "2025-04-02-hy.html", "2018-06-25-hy.html"])
def test_a_planned_fixture_run_stores_targets_and_lines(
    db: SQLAlchemy, resolver: Resolver, name: str
) -> None:
    assert store_slots(db, resolver, name) > 0
    assert without_target_or_line(db) == 0
    stored = db.session.scalars(sa.select(UnparsedLine.reason)).all()
    if name == "2018-06-25-hy.html":  # «53 շենքի 2-րդ փակ. 6-8» of Տիգրան Մեծի պող.
        assert UnparsedReason.UNREADABLE_HOUSES in stored


@pytest.mark.parametrize("name", ANNOUNCEMENTS)
def test_every_place_of_every_announcement_makes_a_target_or_a_line(
    resolver: Resolver, name: str
) -> None:
    """Yerevan's places resolve one by one; a marz's wait for «Regions», one line per item."""
    for found in slots(name):
        resolved = resolve_slot(resolver, found)
        assert set(found.unread) <= {line.text for line in resolved.lines}  # no people here
        for place in found.places:
            alone = resolve_slot(resolver, found._replace(places=(place,), unread=()))
            assert alone.targets or alone.lines, place
            if found.region.kind is RegionKind.MARZ:
                assert alone.targets == ()
                assert [line.reason for line in alone.lines] == [UnparsedReason.UNKNOWN_SETTLEMENT]


def yerevan_places() -> list[tuple[PlannedSlot, PlannedPlace]]:
    """Every place with a street the planned fixtures name in Yerevan, with its slot."""
    return [
        (found, place)
        for name in ANNOUNCEMENTS
        for found in slots(name)
        if found.region.kind is not RegionKind.MARZ
        for place in found.places
        if place.street
    ]


def test_every_yerevan_name_of_every_announcement_is_labelled() -> None:
    """LUY-138, LUY-030: a page saved later brings its new names to `yerevan-street-names.json`,
    labelled by hand."""
    names = {place.street for _, place in yerevan_places()}
    assert len(names) > 750
    assert names - NAMES.keys() == set()


def test_95_percent_of_the_planned_places_reach_exactly_their_streets(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-030, the product's target: each place without an area or a way of its own reaches the
    streets its name was labelled with by hand and no other; under a district's heading (since
    2026) those that lie in it, when any does. One that reaches no one is never right, even if
    labelled so. An area narrows the names below (villages wait for «Regions», D-063). The worst
    mistake has no allowance: no place, in an area too, is a sure alert to another street."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())
    lies_in: dict[str, set[str]] = {}
    pairs = sa.select(Street.slug, District.name_hy).join(Street.districts)
    for slug, district in db.session.execute(pairs):
        lies_in.setdefault(slug, set()).add(street_key(district).key)
    count, wrong = 0, []
    for found, place in yerevan_places():
        if place.houses.way:
            continue
        labelled = set(NAMES[place.street])
        targets = resolve_slot(resolver, found._replace(places=(place,), unread=())).targets
        sure = {slugs[t["street_id"]] for t in targets if t["street_id"] and not t["partial"]}
        assert sure <= labelled, place
        if place.area:
            continue
        if found.region.kind is RegionKind.DISTRICT:
            here = street_key(found.region.name).key
            labelled = {slug for slug in labelled if here in lies_in[slug]} or labelled
        reached = {slugs[t["street_id"]] for t in targets if t["street_id"]}
        count += 1
        if not targets or reached != labelled:
            wrong.append((place.street, sorted(reached)))
    assert count > 900
    assert len(wrong) <= 0.05 * count, wrong


def test_most_places_in_yerevan_reach_a_street(resolver: Resolver) -> None:
    """The directory's gaps are LUY-123's and LUY-030's: this holds the resolver to them."""
    places = hit = 0
    for name in ANNOUNCEMENTS:
        for found in slots(name):
            if found.region.kind is RegionKind.MARZ:
                continue
            for place in found.places:
                places += 1
                hit += bool(resolve_slot(resolver, found._replace(places=(place,))).targets)
    assert places > 1_000
    assert hit >= 0.95 * places  # 1 174 of 1 205 (LUY-140)


def test_the_slots_district_chooses_between_streets(resolver: Resolver) -> None:
    """Since 2026 a heading names the district: of the four Avetisyan streets, Nor Nork's."""
    html = (
        f'<html><body><span id="{SPAN_ID}"><p>«Հայաստանի էլեկտրական ցանցեր» ՓԲԸ-ն տեղեկացնում է,'
        " որ դեկտեմբերի 21-ին կդադարեցվի հետևյալ հասցեների էլեկտրամատակարարումը`</p>"
        "<p>Երևանի Նոր Նորք վարչական շրջան՝</p><p>10:00–13:00 Ավետիսյան փ. 5</p>"
        "<p>Երևանի Կենտրոն վարչական շրջան՝</p><p>14:00–17:00 Ավետիսյան փ. 5</p>"
        "</span></body></html>"
    )
    found = parse_planned(html, Language.HY, now=datetime(2026, 12, 20, 9, tzinfo=UTC))
    nor_nork, kentron = (resolve_slot(resolver, s) for s in found.days[0].slots)
    assert [(t["house_text"], t["partial"]) for t in nor_nork.targets] == [("5", False)]
    assert nor_nork.lines == ()
    assert len(kentron.targets) == 4  # Ավետ, Խաչատուր, Հունան and Մինաս
    assert [line.reason for line in kentron.lines] == [UnparsedReason.AMBIGUOUS_STREET]


def test_nor_kharberd_is_yerevans_area_unless_enas_page_says_village(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-136, D-063: Yerevan has a «Նոր Խարբերդ» of its own, the horticultural area whose
    streets OSM calls «Խարբերդի …»; its outages of 2020, 2022 and 2025 reached no one. The
    village of that name in Ararat marz is written with «գյուղ» and waits for «Regions»."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())

    def reached(name: str) -> tuple[list[tuple[str, bool]], set[UnparsedReason]]:
        targets, reasons = [], set()
        for found in slots(name):
            for place in found.places:
                if "Խարբերդ" in " ".join((*place.area, place.street)):
                    resolved = resolve_slot(resolver, found._replace(places=(place,), unread=()))
                    targets += [(slugs[t["street_id"]], t["partial"]) for t in resolved.targets]
                    reasons |= {line.reason for line in resolved.lines}
        return targets, reasons

    streets, lines = reached("2022-08-09-hy.html")  # «Նոր Խարբերդ 7-31 փողոցներ»
    numbers = [int("".join(filter(str.isdigit, slug))) for slug, _ in streets]
    assert numbers == list(range(7, 32))
    assert all(slug.startswith("kharberd-") and not partial for slug, partial in streets)
    assert lines == set()
    # the second item stands after a feeder, «ՆՈՒՇ բջ 6» (LUY-137)
    assert reached("2020-09-21-hy.html") == ([("kharberd-block", True)] * 2, set())
    # «Ներքին Խարբերդի առանձնատներ», on three days: the area's lower part
    assert reached("2025-04-02-hy.html") == ([("kharberd-block", True)] * 3, set())
    village = ([], {UnparsedReason.UNKNOWN_SETTLEMENT})
    assert reached("2022-05-26-hy.html") == village  # «Նոր Խարբերդ գյուղի», under Yerevan
    for name in ("2021-01-23", "2022-07-21", "2024-12-13", "2026-10-11", "2026-12-08"):
        assert reached(f"{name}-hy.html") == village  # under Ararat marz
    # Review of LUY-136: another district's horticultural area reached Kharberd's 3rd street
    other = resolve_slot(
        resolver, one_slot("Երևանի Ավան վարչական շրջան՝", "Այգեգործական 3-րդ փողոց 5")
    )
    assert other.targets == ()
    assert [line.reason for line in other.lines] == [UnparsedReason.UNKNOWN_STREET]


def test_items_once_taken_for_streets_reach_their_places(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-137: each fixture's item reaches its streets and leaves no line, or is a note."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())

    def reached(name: str, item: str) -> tuple[list[tuple[str, str | None, bool]], list[str]]:
        targets: list[tuple[str, str | None, bool]] = []
        lines: list[str] = []
        for found in slots(name):
            for place in found.places:
                if place.text.strip(" ,").startswith(item):
                    resolved = resolve_slot(resolver, found._replace(places=(place,), unread=()))
                    targets += [
                        (slugs[t["street_id"]], t["house_text"], t["partial"])
                        for t in resolved.targets
                    ]
                    lines += [line.reason for line in resolved.lines]
        return targets, lines

    assert reached("2020-09-21-hy.html", "Նոր Նորք 7-րդ զանգ.") == (
        [("nor-nork-7th-block", "2", False), ("hunan-avetisyan-street", "38", False)], []
    )  # fmt: skip
    assert reached("2020-09-21-hy.html", "ՆՈՒՇ") == ([("kharberd-block", None, True)], [])
    assert reached("2020-07-08-hy.html", "Նոր-Նորքի 8-րդ զանգ.") == (
        [("nor-nork-8th-block-2nd-shrjadardzayin-street", "2", False)], []
    )  # fmt: skip
    # The 1st street of Nor Aresh is Ռոստովյան since 1977 (the city's register).
    assert reached("2022-07-19-hy.html", "Նոր Արեշ փ. 1-62") == (
        [("nor-aresh-block", "1-62", True), ("rostovyan-street", "6-15", False),
         ("nor-aresh-4th-street", "1-59", False)], []
    )  # fmt: skip
    assert reached("2022-05-26-hy.html", "Բագրևանդ-Մոլդովական") == (
        [("bagrevand-street", None, True), ("moldovakan-street", None, True)],
        [UnparsedReason.AMBIGUOUS_STREET],
    )

    def street(name: str) -> tuple[set[tuple[str, bool]], list[str]]:
        resolved = resolve_slot(resolver, one_slot("Երևան քաղաքում՝", name))
        targets = {(slugs[t["street_id"]], t["partial"]) for t in resolved.targets}
        return targets, [line.reason for line in resolved.lines]

    # A dash inside one name, its own or a stray one, never makes two streets; nor do halves
    # that are not both streets.
    assert street("Սայաթ-Նովայի պողոտա 5") == ({("sayat-nova-avenue", False)}, [])
    assert street("Շարա-Թալյան փողոց 5") == ({("shara-talyan-street", False)}, [])
    reached_by_dash, _ = street("Վերին-Անտառային փողոց 5")
    assert reached_by_dash == street("Վերին Անտառային փողոց 5")[0]
    assert ("verin-antarayin-street", True) in reached_by_dash  # one of its parts (LUY-146)
    assert "antarayin-street" not in dict(reached_by_dash)
    assert street("Բագրևանդ-Օրինակյան փողոց 5") == (set(), [UnparsedReason.UNKNOWN_STREET])
    # A street of that very name stays the only one meant before numbered ones.
    assert ("vardanyan-street", True) in street("Վարդանյան փողոց 5, 7; 3-րդ փողոց 1")[0]
    assert len(street("Վարդանյան փողոց 5, 7; 3-րդ փողոց 1")[0]) == 1
    # No numbered street of Sheram's exists: the street itself, possibly.
    assert reached("2024-02-24-hy.html", "Շերամի փ. 1, 3") == (
        [("gusan-sheram-street", f"{n} փողոց", True) for n in (1, 3, 5, 9, 15, 17)],
        [],
    )
    assert reached("2020-06-18-hy.html", "2-րդ թաղամաս") == (
        [("davtashen-2nd-block", "13", False)], []
    )  # fmt: skip
    # ENA's «Դավիթաշեն» alone reached only the bridge's followers, possibly.
    district = resolve_slot(resolver, one_slot("Երևան քաղաքում՝", "Դավիթաշեն, Կորի փողոց 12"))
    davtashen = db.session.scalar(sa.select(District.id).where(District.slug == "davtashen"))
    assert [(t["district_id"], t["street_id"]) for t in district.targets][:1] == [(davtashen, None)]
    for name, note in (
        ("2024-02-24-hy.html", "ստորգետնյա անցումներ"),
        ("2026-12-08-hy.html", "Գունավոր տպարանի տարածք"),
        ("2020-09-21-hy.html", "ՆՈՒՇ բջ 14"),
    ):
        assert reached(name, note) == ([], [])
        assert any(note in found.notes for found in slots(name))


def test_a_name_two_places_carry_reaches_the_announced_districts(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-134: ENA calls Avan's Varuzhan block «Դ. Վարուժանի փողոց», the name of
    Malatia-Sebastia's street; it reached that street for sure. The district the announcement
    names chooses, and without one both are candidates."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())

    def reached(name: str, street: str) -> set[tuple[str, bool]]:
        (found, place) = next((s, p) for s in slots(name) for p in s.places if p.street == street)
        resolved = resolve_slot(resolver, found._replace(places=(place,), unread=()))
        return {(slugs[t["street_id"]], t["partial"]) for t in resolved.targets}

    assert reached("2026-12-08-hy.html", "Դ. Վարուժանի փողոց") == {("varuzhan-block", False)}
    assert reached("2020-07-08-hy.html", "Դ.Վարուժան փ.") == {("varuzhan-block", False)}  # in Avan
    resolved = resolver.resolve(
        Address(settlement=YEREVAN, text="", kind=SettlementKind.CITY, street="Դ.ՎԱՐՈՒԺԱՆԻ փող.")
    )
    assert {(slugs[t["street_id"]], t["partial"]) for t in resolved.targets} == {
        ("daniel-varuzhan-street", True),
        ("varuzhan-block", True),
    }
    assert [line.reason for line in resolved.lines] == [UnparsedReason.AMBIGUOUS_STREET]

    def under(region: str, item: str) -> set[tuple[str, bool]]:
        resolved = resolve_slot(resolver, one_slot(region, item))
        return {(slugs[t["street_id"]], t["partial"]) for t in resolved.targets}

    malatia, avan = "Երևանի Մալաթիա-Սեբաստիա վարչական շրջան՝", "Երևանի Ավան վարչական շրջան՝"
    assert under(malatia, "Դ. Վարուժանի փողոց 5") == {("daniel-varuzhan-street", False)}
    assert under(malatia, "Դանիել Վարուժանի փողոց 5") == {("daniel-varuzhan-street", False)}
    assert under(avan, "Դ. Վարուժանի փողոց 5") == {("varuzhan-block", False)}
    # Review of LUY-134: the full name is the street's own, which outranks the block's alias:
    # under Avan both stay candidates (no announcement wrote it so).
    assert under(avan, "Դանիել Վարուժանի փողոց 5") == {
        ("daniel-varuzhan-street", True),
        ("varuzhan-block", True),
    }


def test_a_bare_name_never_hides_the_districts_street(db: SQLAlchemy, resolver: Resolver) -> None:
    """LUY-030: OSM's one way of Աշոտ Հովհաննիսյան Street without the first name put Shengavit's
    Հովհաննիսյան փողոց in Nor Nork as well, which took «Հովհաննիսյան փ. 22» of Nor Nork's
    4th block (2022-08-09) for sure: Ashot's followers were not told."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())

    def under(district: str, street: str = "Հովհաննիսյան փ.") -> set[tuple[str, bool]]:
        address = Address(YEREVAN, "", kind=SettlementKind.CITY, street=street)
        targets = resolver.resolve(address._replace(district=district)).targets
        return {(slugs[t["street_id"]], t["partial"]) for t in targets}

    either = {("ashot-hovhannisyan-street", True), ("hovhannisyan-street", True)}
    assert under("Նոր Նորք") == under("") == either
    assert under("Շենգավիթ") == {("hovhannisyan-street", False)}
    # Review: Kentron has a third one, Էդգար Հովհաննիսյանի, by its fuller name only.
    assert under("Կենտրոն") == {*either, ("edgar-hovhannisyan-street", True)}
    # A street's present name beats one that is only another's old name: no sure alert to that one.
    assert ("nork-street-1st-lane", True) in under("Նոր Նորք", "Նորքի փողոց 1-ին նրբանցք")


def test_a_lane_the_directory_lacks_is_its_street_possibly(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-030: with the lane in the house text; a lane of an unknown street stays a line."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())

    def resolved(street: str, houses: str = "") -> Resolved:
        return resolver.resolve(
            Address(
                YEREVAN, street, SettlementKind.CITY, street=street, houses=parse_houses(houses)
            )
        )

    found = resolved("Նորագավիթ 9-րդ փող. 2-րդ նրբանցքի", "3")
    assert [(slugs[t["street_id"]], t["house_text"], t["partial"]) for t in found.targets] == [
        ("noragavit-9th-street", "2-րդ նրբանցքի 3", True)
    ]
    assert [line.reason for line in found.lines] == [UnparsedReason.AMBIGUOUS_STREET]
    deeper = resolved("Նորագավիթ 9-րդ փող. 2-րդ նրբ.", "1-ին փակ. 3")  # a dead end of the lane
    assert [(slugs[t["street_id"]], t["house_text"], t["partial"]) for t in deeper.targets] == [
        ("noragavit-9th-street", "2-րդ նրբ. 1-ին փակ. 3", True)
    ]
    renamed = resolved("Ազատ Գասպարյան փ. 2-րդ փակուղի", "3")  # its street has a new name
    assert [(slugs[t["street_id"]], t["house_text"], t["partial"]) for t in renamed.targets] == [
        ("nerkin-shengavit-13th-street", "2-րդ փակուղի 3", True)
    ]
    unknown = resolved("Նոր Ուղի կոլտնտեսություն 13-րդ փողոցի 1-ին նրբանցք")
    assert [line.reason for line in unknown.lines] == [UnparsedReason.UNKNOWN_STREET]
    assert unknown.targets == ()


def test_names_without_their_number_reach_their_numbered_streets(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-140: each of these eight places of the fixtures reached no one."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())

    def reached(name: str, street: str) -> set[str]:
        (found, place) = next((s, p) for s in slots(name) for p in s.places if p.street == street)
        resolved = resolve_slot(resolver, found._replace(places=(place,), unread=()))
        assert all(t["partial"] for t in resolved.targets)
        assert [line.reason for line in resolved.lines] == [UnparsedReason.AMBIGUOUS_STREET]
        return {slugs[t["street_id"]] for t in resolved.targets}

    koghb = {"koghb-1st-street", "koghb-2nd-street"}
    craftsmen = {"arhestavorner-1st-street", "arhestavorner-2nd-street"}
    lanes = {"tigran-mets-avenue-1st-lane", "tigran-mets-avenue-3rd-lane"}
    assert reached("2020-07-16-hy.html", "Կողբի փողոց") == koghb
    assert reached("2017-12-02-hy.html", "Արհեստավորների փ.") == craftsmen
    assert reached("2020-11-23-hy.html", "Արհեստավորների փողոցի") == craftsmen
    assert reached("2022-01-22-hy.html", "Արհեստավորների փ.") == craftsmen
    assert reached("2026-12-08-hy.html", "Արհեստավորների փողոց") == craftsmen
    assert reached("2017-06-06-hy.html", "Տիգրան Մեծի նրբ.") == lanes
    # Under Erebuni's heading: the 1st lane lies in Kentron.
    assert reached("2026-12-08-hy.html", "Տիգրան Մեծի նրբանցքի") == {"tigran-mets-avenue-3rd-lane"}
    assert reached("2021-10-24-hy.html", "Նուբարաշենի Բ թաղամաս") == {
        f"b-{n}-microdistrict" for n in range(1, 11)
    }


DISTRICT = "Երևանի Կենտրոն վարչական շրջան՝"
MARZ = "Արագածոտնի մարզ՝"


def one_slot(region: str, item: str) -> PlannedSlot:
    """A made-up announcement of one slot (names are made up, D-052)."""
    html = (
        f'<html><body><span id="{SPAN_ID}"><p>«Հայաստանի էլեկտրական ցանցեր» ՓԲԸ-ն տեղեկացնում է,'
        " որ դեկտեմբերի 21-ին կդադարեցվի հետևյալ հասցեների էլեկտրամատակարարումը`</p>"
        f"<p>{region}</p><p>10:00–13:00 {item}</p></span></body></html>"
    )
    (day,) = parse_planned(html, Language.HY, now=datetime(2026, 12, 20, 9, tzinfo=UTC)).days
    (found,) = day.slots
    return found


@pytest.mark.parametrize(
    ("region", "item"),
    [
        (DISTRICT, "Ավետիսյան փ. 12 շենք և «Ա. Օրինակյան» ԱՁ"),  # a line: the street is unsure
        (DISTRICT, "Անհայտ փողոց 12 և «Ա. Օրինակյան» ԱՁ"),  # a line: the street is unknown
        (DISTRICT, "Կորի փողոց 12 շենք և «Ա. Օրինակյան» ԱՁ"),  # targets only
        # LUY-027's security review: each of these stored the name.
        (DISTRICT, "Անհայտ փողոց բացառությամբ 5 շենքի և «Ա. Օրինակյան» ԱՁ-ի"),
        (MARZ, "Աշտարակ քաղաք բացառությամբ Կորի փողոցի և «Ա. Օրինակյան» ԱՁ-ի"),
        (DISTRICT, "«Ա. Օրինակյան» ԱՁ և Անհայտ փողոց " + "ա " * 1_100),  # too long to read
        (DISTRICT, "Անհայտ փողոց 12 և Ա եւ «Ա. Օրինակյան» ԱՁ Բ Գուրզադյանների փողոց 5"),
        (DISTRICT, "Անհայտ փողոց 12 Արամ Օրինակյանի ընտանիք"),
        (DISTRICT, "Անհայտ փողոց 12 (սեփականատեր՝ «Ա. Օրինակյան»)"),
        (MARZ, "Աշտարակ քաղաք՝ Կորի փողոց 12, «Ա. Օրինակյան» ԱՁ"),
        # LUY-027's second security review.
        (DISTRICT, "Անհայտ փողոց 12 Ա.Օրինակյանի ընտանիք"),
        (MARZ, "Աշտարակ քաղաքի Կորի փողոց 12 Ա.Օրինակյանի ընտանիք"),
        (DISTRICT, "Կորի փողոց 12, Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "Կորի փողոց 12 Ա.Օրինակյանի ընտանիք"),
        (DISTRICT, "Կորի փողոց 12 շենք Ա.Օրինակյան"),
        (DISTRICT, "Անհայտ փողոց 12 «Ա. Օրինակյան» և «Բ. Օրինակյան» ԱՁ-ներ" + " ա" * 1_100),
        (DISTRICT, "Անհայտ փողոց 12 (սեփականատեր՝ Ա. Օրինակյան, Բ. Օրինակյան)" + " ա" * 1_100),
        (DISTRICT, "Անհայտ փողոց 12 Ա. Օրինակյանի և Բ. Օրինակյանի ընտանիքներ" + " ա" * 1_100),
        # LUY-137's security audit: names after a street's own numbers, a place's name, a feeder.
        (DISTRICT, "Շերամի փ. 1, 3 փողոցներ Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "Շերամի փ. 1, 3 փողոցներ Ա. Օրինակյանի և Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "Անհայտ փ. 1, 3 փողոցներ Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ"),
        (MARZ, "Շերամի փ. 1, 3 փողոցներ Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "Կորի փողոց 12, 4, 5 փողոցները Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "Դավիթաշեն Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "ՆՈՒՇ բջ 14 Դավիթաշեն Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "բջ. 3 5 Ա. Օրինակյանի և Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "Կորի փողոց 12 Օրինակյան-Գուրզադյան ընտանիքներ"),
        # LUY-152's security audit: an item of too many streets, unread, was kept to its end.
        (DISTRICT, "Արեշ 1-31-րդ, 1-31-րդ փողոցներ 12 Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ"),
        (DISTRICT, "Արեշ 1-31, 1-31 փողոցներ 12 Ա. Օրինակյանի և Բ. Օրինակյանի ընտանիքներ"),
    ],
)
def test_people_are_never_stored(resolver: Resolver, region: str, item: str) -> None:
    """D-052: a note naming a person is no address, and no line or target holds the name."""
    resolved = resolve_slot(resolver, one_slot(region, item))
    assert resolved.targets or resolved.lines
    assert not any("Օրինակյան" in line.text for line in resolved.lines), resolved.lines
    assert not any("Օրինակյան" in str(t["house_text"]) for t in resolved.targets)


@pytest.mark.timed
def test_a_slot_of_many_people_and_places_resolves_quickly(resolver: Resolver) -> None:
    """LUY-027's reviews: masking took places times notes (23 s: 3 600 places, 22 000 notes)."""
    items = ", ".join(f"Կորի փողոց {i}, «Ա{i}» ԱՁ" for i in range(1, 2_001))
    found = one_slot(DISTRICT, items)
    assert (len(found.places), len(found.people)) == (2_000, 2_000)
    started = perf_counter()
    resolved = resolve_slot(resolver, found)
    assert perf_counter() - started < 2.0
    assert len(resolved.targets) == 2_000


@pytest.mark.timed
def test_a_slot_of_many_distinct_people_resolves_quickly(resolver: Resolver) -> None:
    """LUY-027's second security review: 15 000 distinct notes took seconds per text."""
    names = [chr(0x0531 + i % 38) + "ա" * (1 + i // 38 % 9) + chr(0x0531 + i // 342 % 38) + "ի"
             for i in range(6_000)]  # fmt: skip
    items = ", ".join(
        [*(f"Կորի փողոց {i}" for i in range(1, 1_001)), *(f"{n} ընտանիք" for n in names)]
    )
    found = one_slot(DISTRICT, items)
    assert len(found.places) == 1_000
    assert len(found.people) > 5_000
    started = perf_counter()
    resolve_slot(resolver, found)
    people_mask(found.people)(found.text)
    assert perf_counter() - started < 2.0


@pytest.mark.timed
def test_a_hostile_log_resolves_quickly(resolver: Resolver) -> None:
    """LUY-027's security review: areas and streets of U+FDFA cost 9.6 ms a row (60 s a page)."""
    rows = [
        (
            "19.12.2026 10:00",
            f"ք.ԵՐԵՎԱՆ, {chr(0xFDFA) * 80}{i}, {chr(0xFDFA) * 90}{i} փող. {i}",
            "1",
        )
        for i in range(1, 301)
    ]
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    html = f'<table id="ctl00_ContentPlaceHolder1_vtarayin">{body}</table>'
    found = parse_emergency(html, Language.HY)
    assert len(found.rows) == 300
    started = perf_counter()
    for row in found.rows:
        assert resolve_row(resolver, row).lines
    assert perf_counter() - started < 1.0


def test_a_park_and_nor_marash_are_reached(db: SQLAlchemy, resolver: Resolver) -> None:
    """LUY-153: rows of ENA's log of 2026-12-25 that reached no one, and what is beside («հարակից»)
    a park, a street, a lane or a house: that address, possibly; never a whole district."""
    slugs = dict(db.session.execute(sa.select(Street.id, Street.slug)).all())
    unknown = ([], [UnparsedReason.UNKNOWN_STREET])
    addresses = {
        "ՀԱՂԹԱՆԱԿ զբոսայգի": ([("victory-park", None, False)], []),
        "ՀԱՂԹԱՆԱԿ զբոսայգի 2": ([("victory-park", "2", False)], []),
        "ՀԱՂԹԱՆԱԿ զբոսայգի հարակից": ([("victory-park", None, True)], []),
        "ՆՈՐ ՄԱՐԱՇ թաղ. 95": ([("nor-marash-block", "95", False)], []),
        "ԱՂԱՅԱՆ փող. հարակից": ([("aghayan-street", None, True)], []),
        "ԱՂԱՅԱՆ փող. 9 հարակից": ([("aghayan-street", "9", True)], []),
        "ՀԱՂԹԱՆԱԿԻ 1 փող. 4 նրբ. հարակից": ([("haghtanak-1st-street-4th-lane", None, True)], []),
        "ԴԱՎԹԱՇԵՆ հարակից": unknown,
        "ԴԱՎԹԱՇԵՆ թաղ. հարակից": unknown,
        "հարակից": unknown,
        # A bridge has no houses: the street of its name, or no street at all.
        "ԿԻԵՎՅԱՆ 5": ([("kievyan-street", "5", False)], []),
        "ԴԱՎԹԱՇԵՆ 5": unknown,
        "ԴԱՎԹԱՇԵՆԻ կամուրջ": ([("davtashen-bridge", None, False)], []),
    }
    cells = "".join(
        f"<tr><td>25.12.2026 12:58</td><td>ք.ԵՐԵՎԱՆ, {address}</td><td>1</td></tr>"
        for address in addresses
    )
    html = f'<table id="ctl00_ContentPlaceHolder1_vtarayin">{cells}</table>'
    for row, expected in zip(
        parse_emergency(html, Language.HY).rows, addresses.values(), strict=True
    ):
        resolved = resolve_row(resolver, row)
        found = [(slugs[t["street_id"]], t["house_text"], t["partial"]) for t in resolved.targets]
        assert (found, [line.reason for line in resolved.lines]) == expected, row.address


def test_a_rows_mask_lives_as_long_as_the_row(
    resolver: Resolver, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LUY-028: a mask kept by the module cached every address it ever masked (a leak in a
    long-lived worker); each row now gets its own."""
    made: list[tuple[str, ...]] = []
    real = ena_resolve.people_mask

    def counting(people: Iterable[str]) -> Callable[[str], str]:
        made.append(tuple(people))
        return real(made[-1])

    monkeypatch.setattr(ena_resolve, "people_mask", counting)
    for row in log("2026-12-20-hy.html").rows[:3]:
        resolve_row(resolver, row)
    assert made == [(), (), ()]
