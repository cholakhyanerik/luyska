"""ENA's runs stored (LUY-028): outages upserted by content hash, a row listed again reopened, a
moved time updating its outage, targets replaced when the run's differ, lines stored once, no
person's name in a stored text. Names are made up (D-052)."""

import hashlib
import json
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import Session

from luyska.addresses.resolve import Line, Resolver, line_values
from luyska.addresses.seed import seed_addresses
from luyska.languages import Language
from luyska.models import (
    AliasSource,
    Outage,
    OutageTarget,
    Street,
    StreetAlias,
    UnparsedLine,
    UnparsedReason,
)
from luyska.models.outage import LINE_LENGTH
from luyska.parsers import store
from luyska.parsers.ena import page_url
from luyska.parsers.ena.emergency import TABLE_ID, EmergencyLog, outage_values, parse_emergency
from luyska.parsers.ena.planned import PEOPLE, SPAN_ID, PlannedAnnouncement, parse_planned
from luyska.parsers.ena.store import store_emergency, store_planned
from luyska.parsers.store import Stored, upsert_outages

FOLDER = Path(__file__).resolve().parent / "fixtures" / "ena"
SOURCES = json.loads((FOLDER / "sources.json").read_text(encoding="utf-8"))["fixtures"]
URL = page_url(Language.HY)
NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)  # 13:00 in Yerevan
LONG_AGO = datetime(2020, 1, 1, tzinfo=UTC)
LEAD = (
    "«Հայաստանի էլեկտրական ցանցեր» ՓԲԸ-ն տեղեկացնում է, որ դեկտեմբերի 21-ին կդադարեցվի"
    " հետևյալ հասցեների էլեկտրամատակարարումը`"
)
DISTRICT = "Երևանի Կենտրոն վարչական շրջան՝"


@cache
def log_fixture(name: str) -> EmergencyLog:
    return parse_emergency((FOLDER / name).read_bytes().decode("utf-8"), Language.HY)


@cache
def announcement_fixture(name: str) -> PlannedAnnouncement:
    captured = datetime.strptime(str(SOURCES[name]["captured"]), "%Y-%m-%dT%H:%M:%SZ")
    html = (FOLDER / name).read_bytes().decode("utf-8")
    return parse_planned(html, Language.HY, now=captured.replace(tzinfo=UTC))


def log_page(*rows: tuple[str, ...]) -> EmergencyLog:
    """ENA's table of `rows` (start, address, subscribers), read as the Armenian page."""
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    html = f'<html><body><table id="{TABLE_ID}"><tbody>{body}</tbody></table></body></html>'
    return parse_emergency(html, Language.HY)


def row(house: int | str, street: str = "ԱԳԱՅԱՆ փող.") -> tuple[str, str, str]:
    return ("19.12.2026 10:00", f"ք.ԵՐԵՎԱՆ, {street} {house}", "1")


def announcement(*lines: str) -> PlannedAnnouncement:
    """An announcement of the 21st of December 2026 holding `lines`, one paragraph each."""
    body = "".join(f"<p>{line}</p>" for line in (LEAD, *lines))
    html = f'<html><body><span id="{SPAN_ID}">{body}</span></body></html>'
    return parse_planned(html, Language.HY, now=NOW)


@pytest.fixture
def resolver(db: SQLAlchemy) -> Resolver:
    seed_addresses(db.session)
    return Resolver(db.session)


def counts(db: SQLAlchemy) -> tuple[int, int, int]:
    return tuple(
        db.session.scalar(sa.select(sa.func.count()).select_from(model))
        for model in (Outage, OutageTarget, UnparsedLine)
    )


def outages(db: SQLAlchemy) -> list[Outage]:
    db.session.expire_all()  # Core writes bypass the identity map
    return list(db.session.scalars(sa.select(Outage).order_by(Outage.id)))


# --- Repeated runs ------------------------------------------------------------------------------
def test_three_runs_of_a_log_store_it_once(db: SQLAlchemy, resolver: Resolver) -> None:
    log = log_fixture("2026-12-20-hy.html")
    first = store_emergency(db.session, resolver, log, URL, NOW)
    stored = counts(db)
    assert (first.outages, first.new, first.changed, first.closed) == (925, 925, 0, 0)
    assert stored == (925, stored[1], first.lines)
    hit = db.session.scalar(sa.select(sa.func.count(sa.distinct(OutageTarget.outage_id))))
    assert first.retargeted == hit > 250  # Yerevan's outages (D-055: 279 of 284)
    for _ in range(2):  # each cron run has its own resolver
        again = store_emergency(db.session, Resolver(db.session), log, URL, NOW)
        assert again == Stored(925, 0, 0, 0, 0, 0)
        assert counts(db) == stored


@pytest.mark.parametrize(
    "name",
    [
        "2026-12-08-hy.html",  # districts head the slots
        "2022-08-09-hy.html",  # a day announced and in the preliminary section: one outage
        "2026-10-11-hy.html",  # a list repeated at other times: two outages
        "2018-06-25-hy.html",  # unreadable houses: a line
    ],
)
def test_three_runs_of_an_announcement_store_it_once(
    db: SQLAlchemy, resolver: Resolver, name: str
) -> None:
    found = announcement_fixture(name)
    first = store_planned(db.session, resolver, found, URL)
    stored = counts(db)
    assert first.outages == first.new == stored[0] == len(found.by_outage())
    assert (first.changed, first.lines) == (0, stored[2])
    for _ in range(2):
        again = store_planned(db.session, Resolver(db.session), found, URL)
        assert again == Stored(first.outages, 0, 0, 0, 0)
        assert counts(db) == stored


def test_every_span_of_a_slot_gets_the_slots_targets_and_lines(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    store_planned(db.session, resolver, announcement(DISTRICT, "11:00–12:00 և 13:00–14:00 Կորի փողոց 12, Անհայտ փողոց 3"), URL)  # fmt: skip  # noqa: E501
    first, second = outages(db)
    assert first.content_hash != second.content_hash
    assert [(o.starts_at.hour, o.ends_at and o.ends_at.hour) for o in (first, second)] == [
        (7, 8),
        (9, 10),
    ]
    for outage in (first, second):
        targets = db.session.scalars(
            sa.select(OutageTarget.house_text).where(OutageTarget.outage_id == outage.id)
        ).all()
        assert targets == ["12"]
        lines = db.session.scalars(
            sa.select(UnparsedLine.reason).where(UnparsedLine.outage_id == outage.id)
        ).all()
        assert lines == [UnparsedReason.UNKNOWN_STREET]


# --- Changes between runs -------------------------------------------------------------------
def test_a_moved_time_updates_the_stored_outage(db: SQLAlchemy, resolver: Resolver) -> None:
    store_planned(db.session, resolver, announcement(DISTRICT, "10:00–13:00 Կորի փողոց 12"), URL)
    (before,) = outages(db)
    db.session.execute(sa.update(Outage).values(updated_at=LONG_AGO, created_at=LONG_AGO))
    moved = announcement(DISTRICT, "11:00–15:00 Կորի  փողոց 12,")  # respaced, a trailing comma
    assert store_planned(db.session, resolver, moved, URL) == Stored(1, 0, 1, 0, 0)
    (after,) = outages(db)
    assert after.id == before.id
    assert (after.starts_at, after.ends_at) == (
        datetime(2026, 12, 21, 7, tzinfo=UTC),
        datetime(2026, 12, 21, 11, tzinfo=UTC),
    )
    assert "11:00–15:00" in after.raw_text
    assert after.created_at == LONG_AGO < after.updated_at  # ON CONFLICT runs no `onupdate`
    db.session.execute(sa.update(Outage).values(updated_at=LONG_AGO))
    assert store_planned(db.session, resolver, moved, URL) == Stored(1, 0, 0, 0, 0)
    (same,) = outages(db)
    assert same.updated_at == LONG_AGO  # an unchanged page writes no outage


def test_a_row_listed_again_reopens_its_outage(db: SQLAlchemy, resolver: Resolver) -> None:
    """D-053: an outage is open while ENA lists it; a row that comes back keeps its outage."""
    store_emergency(db.session, resolver, log_page(row(1), row(2), row(3)), URL, NOW)
    ids = [o.id for o in outages(db)]
    later, latest = NOW + timedelta(minutes=30), NOW + timedelta(hours=1)
    assert store_emergency(db.session, resolver, log_page(row(1), row(3)), URL, later).closed == 1
    assert [o.ends_at for o in outages(db)] == [None, later, None]
    # Row 2 comes back and row 3 goes in one run: the upsert reopens before closing looks.
    again = store_emergency(db.session, resolver, log_page(row(1), row(2)), URL, latest)
    assert (again.new, again.changed, again.closed) == (0, 1, 1)
    assert [(o.id, o.ends_at) for o in outages(db)] == [
        (ids[0], None),
        (ids[1], None),
        (ids[2], latest),
    ]


def test_the_upsert_moves_an_outage_to_the_runs_source(db: SQLAlchemy, resolver: Resolver) -> None:
    """Closing scopes by `source_url`: an outage listed on a new URL must be closed from it."""
    old = "https://www.ena.am/Info.aspx?id=5&lang=1&old=1"
    store_emergency(db.session, resolver, log_page(row(1), row(2)), old, NOW)
    assert store_emergency(db.session, resolver, log_page(row(1)), URL, NOW).changed == 1
    assert [(o.source_url, o.ends_at) for o in outages(db)] == [(URL, None), (old, None)]
    assert store_emergency(db.session, resolver, log_page(row(2)), URL, NOW).closed == 1


def test_an_outage_gets_the_runs_targets_when_they_differ(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """An alias learned since (LUY-102) resolves a street the first run could not."""
    page = log_page(row(5, "ԱՆՀԱՅՏ փող."))
    first = store_emergency(db.session, resolver, page, URL, NOW)
    assert (first.retargeted, counts(db)) == (0, (1, 0, 1))
    abovyan = db.session.scalars(sa.select(Street).where(Street.slug == "abovyan-street")).one()
    db.session.add(
        StreetAlias(
            street=abovyan, name="Անհայտ փողոց", language=Language.HY, source=AliasSource.MANUAL
        )
    )
    db.session.flush()
    again = store_emergency(db.session, Resolver(db.session), page, URL, NOW)
    assert (again.changed, again.retargeted, again.lines) == (0, 1, 0)
    assert db.session.execute(
        sa.select(OutageTarget.street_id, OutageTarget.house_text, OutageTarget.partial)
    ).all() == [(abovyan.id, "5", False)]
    # The old line stays for the admin (LUY-102 resolves it); targets that are lost go too.
    assert counts(db) == (1, 1, 1)
    db.session.execute(sa.delete(StreetAlias).where(StreetAlias.street_id == abovyan.id))
    assert store_emergency(db.session, Resolver(db.session), page, URL, NOW).retargeted == 1
    assert counts(db) == (1, 0, 1)


def test_targets_stored_twice_are_repaired(db: SQLAlchemy, resolver: Resolver) -> None:
    """LUY-028's review: two overlapping runs may each insert the targets; compared as sets they
    looked the same as the run's for ever."""
    page = log_page(row(9))
    store_emergency(db.session, resolver, page, URL, NOW)
    (target,) = db.session.execute(sa.select(OutageTarget.__table__)).mappings().all()
    db.session.execute(sa.insert(OutageTarget), [{k: v for k, v in target.items() if k != "id"}])
    assert store_emergency(db.session, resolver, page, URL, NOW).retargeted == 1
    assert counts(db)[1] == 1


def test_an_outage_a_concurrent_run_stored_keeps_its_id(
    db: SQLAlchemy, resolver: Resolver, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stored between this run's look-up and its upsert, unchanged: the upsert returns no row."""
    page = log_page(row(1), row(2))
    store_emergency(db.session, resolver, page, URL, NOW)
    ids = [o.id for o in outages(db)]
    real, calls = store._ids, []

    def late(session: Session, hashes: Iterable[str]) -> dict[str, int]:
        hashes = list(hashes)
        calls.append(len(hashes))
        return {} if len(calls) == 1 else real(session, hashes)

    monkeypatch.setattr(store, "_ids", late)
    assert store_emergency(db.session, resolver, page, URL, NOW) == Stored(2, 0, 0, 0, 0, 0)
    assert calls == [2, 2]
    assert [o.id for o in outages(db)] == ids


def test_an_outage_listed_twice_in_one_run_is_refused(db: SQLAlchemy) -> None:
    """PostgreSQL cannot update one row twice in one INSERT: the run's values are one per hash."""
    (values,) = outage_values(log_page(row(1)), URL)
    with pytest.raises(ValueError, match="twice"):
        upsert_outages(db.session, [values, values])


# --- Texts --------------------------------------------------------------------------------------
def test_a_planned_outage_keeps_its_lead_heading_and_lines(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """Enough to read the slot again when an alias is added (LUY-102: the district chooses)."""
    store_planned(db.session, resolver, announcement(DISTRICT, "10:00–13:00", "Կորի փողոց 12"), URL)
    (outage,) = outages(db)
    assert outage.raw_text == f"{LEAD}\n{DISTRICT}\n10:00–13:00\nԿորի փողոց 12"
    assert (outage.kind, outage.ends_at) == ("planned", datetime(2026, 12, 21, 9, tzinfo=UTC))


def test_stored_texts_name_no_one(db: SQLAlchemy, resolver: Resolver) -> None:
    """D-052: masked raw texts and lines; the hashes stay those of the text ENA wrote."""
    plan = announcement(DISTRICT, "10:00–13:00 Անհայտ փողոց 12 և «Ա. Օրինակյան» ԱՁ")
    store_planned(db.session, resolver, plan, URL)
    log = log_page(
        row("9 «Ա. ՕՐԻՆԱԿՅԱՆ» ԱՁ"),  # a row
        ("31.02.2026 10:00", "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9 «Ա. ՕՐԻՆԱԿՅԱՆ» ԱՁ", "1"),  # malformed
        # LUY-028's security review: a name before a lane reached the house text, shown to all.
        row("«Ա. ՕՐԻՆԱԿՅԱՆ» ԱՁ 2 նրբ. 6"),
        row("Ա.ՕՐԻՆԱԿՅԱՆԻ ԸՆՏԱՆԻՔ 2 նրբ. 6"),
    )
    store_emergency(db.session, resolver, log, URL, NOW)
    texts = [
        *db.session.scalars(sa.select(Outage.raw_text)),
        *db.session.scalars(sa.select(UnparsedLine.raw_text)),
        *db.session.scalars(sa.select(OutageTarget.house_text).where(OutageTarget.house_text.is_not(None))),
    ]  # fmt: skip
    assert len(texts) >= 5
    assert not [text for text in texts if "ՕՐԻՆԱԿՅԱՆ" in text.upper()], texts
    assert sum(PEOPLE in text for text in texts) >= 4
    hashes = set(db.session.scalars(sa.select(Outage.content_hash)))
    assert hashes == {*(r.content_hash for r in log.rows), *plan.by_outage()}
    lanes = db.session.execute(
        sa.select(OutageTarget.house_text, OutageTarget.partial)
        .join(Outage)
        .where(Outage.content_hash.in_([r.content_hash for r in log.rows[1:]]))
    ).all()
    assert lanes == [("6", True), ("6", True)]  # cut: possibly, and a line for review


@pytest.mark.parametrize(
    ("address", "house_text"),
    [
        ("ԱԵՐԱՑԻԱ թաղ. ՀԵՐՈՍԻ փող. 5", "ՀԵՐՈՍԻ փող. 5"),
        ("ԱՐԱՐԱՏ թաղ. ՔՈՉԱՐԻ փող. 5", "ՔՈՉԱՐԻ փող. 5"),
        ("ԲԱՆԱՎԱՆ թաղ. ՆՈՐ փող. 12", "ՆՈՐ փող. 12"),
    ],
)
def test_a_street_inside_a_block_stays_in_the_house_text(
    db: SQLAlchemy, resolver: Resolver, address: str, house_text: str
) -> None:
    """LUY-028's second review: cutting names out of the way also cut a street the directory
    lacks inside a block (ENA writes names in capitals): «house 5 of the block» and a line."""
    store_emergency(db.session, resolver, log_page(("19.12.2026 10:00", f"ք.ԵՐԵՎԱՆ, {address}", "1")), URL, NOW)  # fmt: skip  # noqa: E501
    targets = db.session.execute(sa.select(OutageTarget.house_text, OutageTarget.partial)).all()
    assert (house_text, True) in targets
    reasons = db.session.scalars(sa.select(UnparsedLine.reason)).all()
    assert UnparsedReason.UNREADABLE_HOUSES not in reasons


def test_a_note_across_lines_leaves_the_day_district_and_time(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-028's reviews: masked as one text with the lead, a note spanning two paragraphs took
    the lead's last comma to the street: day, district and time were gone."""
    for lines in (
        ("10:00–13:00", "«Ա. Օրինակյան»", "ԱՁ, Կորի փողոց 12"),
        ("10:00–13:00 «Ա. Օրինակյան»", "ԱՁ, Կորի փողոց 14"),
        ("10:00–13:00", "Արամ Օրինակյան, Բ. Օրինակյանի ընտանիքներ, Կորի փողոց 16"),
    ):
        store_planned(db.session, resolver, announcement(DISTRICT, *lines), URL)
    texts = [outage.raw_text for outage in outages(db)]
    assert len(texts) == 3
    for text, house in zip(texts, ("12", "14", "16"), strict=True):
        assert text.startswith(f"{LEAD}\n{DISTRICT}\n10:00–13:00"), text
        assert text.endswith(f"Կորի փողոց {house}"), text
        assert "Օրինակյան" not in text and "Արամ" not in text, text


def test_a_name_in_the_address_leaves_the_start_and_the_count(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-028's review: masked as one text, the second row lost its start, both their counts."""
    address = "ք.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9 «Ա. ՕՐԻՆԱԿՅԱՆ» ԱՁ"
    log = log_page(("19.12.2026 10:00", address, "1"), ("19.12.2026 10:00", address, "7"))
    store_emergency(db.session, resolver, log, URL, NOW)
    (outage,) = outages(db)
    assert outage.raw_text == (
        f"19.12.2026 10:00 | ք.ԵՐԵՎԱՆ, {PEOPLE} | 1\n19.12.2026 10:00 | ք.ԵՐԵՎԱՆ, {PEOPLE} | 7"
    )


def test_a_malformed_row_that_masking_lengthens_is_still_a_line(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    """LUY-028's security review: «ԱՁ» masked as «[…]» made a 2 000-character row 2 643 long;
    the length CHECK failed and the whole run with it, for as long as ENA listed the row."""
    long = ("31.02.2026 10:00", ",".join(["ԱՁ"] * 700), "1")
    log = log_page(*(row(house) for house in range(1, 60)), long)
    assert len(log.malformed) == 1
    stored = store_emergency(db.session, resolver, log, URL, NOW)
    assert stored.new == 59
    (text,) = db.session.scalars(
        sa.select(UnparsedLine.raw_text).where(UnparsedLine.outage_id.is_(None))
    )
    assert len(text) == LINE_LENGTH and text.startswith(f"31.02.2026 10:00 | {PEOPLE}")


def test_the_lines_of_an_announcement_that_fit_nowhere_are_lines_of_the_page(
    db: SQLAlchemy, resolver: Resolver
) -> None:
    plan = announcement(
        DISTRICT, "(14:00-17:00) Կորի փողոց 3, «Ա. Օրինակյան» ԱՁ", "10:00–13:00 Կորի փողոց 12"
    )
    assert len(plan.unread) == 1
    first = store_planned(db.session, resolver, plan, URL)
    (line,) = db.session.scalars(sa.select(UnparsedLine).where(UnparsedLine.outage_id.is_(None)))
    assert (line.reason, line.raw_text) == (
        UnparsedReason.MALFORMED,
        f"(14:00-17:00) Կորի փողոց 3, {PEOPLE}",
    )
    (expected,) = line_values(
        [Line(UnparsedReason.MALFORMED, line.raw_text)], source_url=URL, language=Language.HY
    )
    assert line.content_hash == expected["content_hash"]  # scoped to the page
    assert first.lines == 1
    assert store_planned(db.session, resolver, plan, URL).lines == 0


def test_a_slot_of_notes_only_keeps_its_outage(db: SQLAlchemy, resolver: Resolver) -> None:
    """D-055: a bank has no address in the directory; its outage and raw text stay."""
    plan = announcement(DISTRICT, "10:00–13:00 «Օրինակ» բանկ")
    assert store_planned(db.session, resolver, plan, URL) == Stored(1, 1, 0, 0, 0)
    assert counts(db) == (1, 0, 0)


# --- Stored keys --------------------------------------------------------------------------------
# A digest of every outage key of each Armenian fixture, in order. A change of a key stores every
# outage ENA still lists again (a second alert; the old one stays): never change one silently.
# A parser change that moves a key must say so in the CHANGELOG and docs/decisions.md.
OUTAGE_KEYS = {
    "2017-06-06-hy.html": "fc7647eb2d1e55ab576600b7c119f1e687456e7d71bbc63d2f9f9c42f1a7d5c5",
    "2017-12-02-hy.html": "7fdbaabe6d481da75c5702e497f7c0c453a004fa136f930cc80fcce0f3b48f19",
    "2018-06-25-hy.html": "b1a4ed3b1cf9a3a06a6d99bfd82a5907dcfccccea72e9ac37ec90d36d5183674",
    "2018-12-09-hy.html": "73380dd816c3c2cdff94c75dc970c8f9b1b7c7074293bf7dd2982af923053980",
    "2019-12-02-hy.html": "b7dfddf61ea2d850d31a0900502384db377a4490ded112f81966e15e972c964a",
    "2020-01-31-hy.html": "1d07cb8d2f68d32c127d427777e5f91210be872c9c8714c02484386931844ad8",
    "2020-02-26-hy.html": "8b7fec5cccfc21a133c388185d9cfc80a8308479f7ab7323b6a3f47febdf67b3",
    "2020-05-09-hy.html": "854531c47d84fadb226a9e7b64555c0ce56351515ebae6d5a73d3c7571326177",
    "2020-06-18-hy.html": "c09307c5caf41afd43d364c6d5216f4bb0460059711b4298c677ac05d4fca758",
    "2020-07-08-hy.html": "2d3a44bf7971046157fe0a2f55c7a427d58c0c89ddd08b1e3227f063c3c5af34",
    "2020-07-16-hy.html": "2a637fb5c98bb925e34f149c0026a7d5a1fb984e754380db1e60aa0f3e288fd3",
    "2020-09-16-hy.html": "6d51214903fd3ac53f79b29f668aac10b8ebd8b092426ea03b095774c9e964dd",
    "2020-09-21-hy.html": "3d9714f4c12cdf27ac8aab28b647151c393552b4ef9dde32889b5bce978e922d",
    "2020-10-20-hy.html": "987be033cabce0fae45ed81022c100419b447f68341ada27f089376877b5ee40",
    "2020-10-30-hy.html": "55a5faf6bbddffb9034bcdd2466fb2ade781256bcbae2d45fec57b91a35ef95c",
    "2020-11-23-hy.html": "500f29ce508915f1e9668f9981293d0abc524c144ed5496eb96e5babd8ceef70",
    "2021-01-13-hy.html": "66595df8cdb8d9bf88421b8e5d0e11b22e3c4b9122c41bb75891325ba83cfe16",
    "2021-01-21-hy.html": "9a13ce3fc2dd43cd6b0410610281a9abd3ac290f737ec23729d6f8e86aaac433",
    "2021-01-23-hy.html": "05e69cf59640aa8caf69e977ef9ec79aa46ae0d2bba9c46de00df936f9f0ae8f",
    "2021-02-12-hy.html": "0b75c26964d61f2d141bd0e1656e416f82d0628f98714644e79b331df7bd5424",
    "2021-02-18-hy.html": "52c489a30dacc3b4413b8162ec29a69ea03aec400eb7f26be9788bb4382ae1f6",
    "2021-04-23-hy.html": "36fbfc749d48c4616310656bed57095e76f6f25ac1121adf3420c7e1fcf35776",
    "2021-07-30-hy.html": "e392c5bd3c7ad622f77a97fb2a08e3515585e69b7398cb8991b406737d987d3a",
    "2021-10-24-hy.html": "67148bdeb7a584de2583342a51f90ad3bd602af4cc17365982c205bba786223c",
    "2022-01-22-hy.html": "f1ad6ca9c584d9fd2055e0305fb72150fe67bd4af2bd0cd192f8c701187945c3",
    "2022-02-03-hy.html": "b538cf6bbf468a3a11f51ab5762dbe5cab24106d3ed9888aef0fb85667bd242b",
    "2022-05-26-hy.html": "0049bfe30505e4dcce91f332415de8c78106953ec605ec59b6c3348b8c975417",
    "2022-07-19-hy.html": "d69b656ab4ee11bcd1f013fc371f3b2b14091d415f73a76d75352543117c02c3",
    "2022-07-21-hy.html": "563ab0ab17a0d92d393abb173829fcfa42dc114fc62e566f46dbfc887fc49cce",
    "2022-08-09-hy.html": "7f839ddb5a5ee34e80168908f696b446b7b68a0a9ec9635f05cc79585fb1f092",
    "2022-12-27-hy.html": "7fcaa988e27fe5da2ff79b1e55b492176d7d910ab070fca7902e27e035126c52",
    "2024-02-24-hy.html": "d7d1e2e2876cdd0af164265b3894b0061ce4a4c9e91128d650cdb4529143d313",
    "2024-12-13-hy.html": "5911fb7aac6f8b5da853b03066853eb8d6a476111c6fc7279471a1539b922063",
    "2025-03-25-hy.html": "c3f8e7ccdb1be15ff275052534d40f4b514b82e060621559c73237530b369be3",
    "2025-04-02-hy.html": "f59bf0a7552d9037ad4a1a40af55e29f84d646fa3b898f4669b3e367c572b810",
    "2026-10-11-hy.html": "bd49e2cf85234cd5696ea399983c5408a77a48ccd9149a4012bbc8e3ab9f0307",
    "2026-12-08-hy.html": "bb9fe1adef74687a838d80277cf4b01ee4c5271985bd872315383b4268eb42ba",
    "2026-12-20-hy.html": "e37d56d854a5fcd289ee30d8e8e9cb03751df3cddd0443b968bb45d601e70bd8",
}


@pytest.mark.parametrize("name", sorted(OUTAGE_KEYS))
def test_outage_keys_stay(name: str) -> None:
    keys: list[str] = []
    if "planned" in SOURCES[name]["parts"]:
        keys += announcement_fixture(name).by_outage()
    if "emergency" in SOURCES[name]["parts"]:
        keys += log_fixture(name).by_outage()
    assert hashlib.sha256("\n".join(keys).encode()).hexdigest() == OUTAGE_KEYS[name]


def test_every_armenian_fixture_has_its_keys_pinned() -> None:
    assert sorted(OUTAGE_KEYS) == sorted(name for name in SOURCES if "-hy." in name)
