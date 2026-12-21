"""ENA's pages → the database (LUY-028): the emergency log and the planned announcement of one
fetch, each in the caller's transaction (`luyska.parsers.store` upserts, replaces targets and
inserts lines; the run commits each part, `luyska.parsers.ena.job`). One `Resolver` serves the
whole run (D-055).

- `store_emergency`: one outage per `by_outage()` group (D-053), resolved by its first row
  (`resolve_row`); the malformed rows as page lines; then `close_unlisted()` at the fetch's time,
  after the upsert, so a row listed again is open before closing looks.
- `store_planned`: one outage per slot and span (`PlannedAnnouncement.by_outage()`), a list's
  spans matched to its stored outages by start (`match_spans`, LUY-131: the stored outages of
  each list found by `stored_lists`); a slot is resolved once (`resolve_slot`) and its targets
  and lines stored on each of its spans' outages; a slot of notes only (a bank, a school) keeps
  its outages and raw texts, without a target or a line (D-055). The lines that fit nowhere
  (`PlannedAnnouncement.unread`) are `MALFORMED` lines of the page (`line_values` without an
  outage: the page scopes their hash), through `people_mask(())`. Then `withdraw_unlisted()`
  at the fetch's time, after the upsert (D-060).

Texts are masked where they are made (`outage_values`, `unparsed_values`, the resolver's lines):
no name a note sets apart reaches a row (D-052).
"""

import logging
from collections.abc import Collection, Mapping
from datetime import date, datetime
from itertools import batched
from typing import Any, Final

import sqlalchemy as sa
from sqlalchemy.orm import Session

from luyska.addresses.resolve import Line, Resolved, Resolver, line_values
from luyska.languages import Language
from luyska.models.outage import Outage, OutageKind, UnparsedReason, Utility
from luyska.parsers.ena import emergency, planned
from luyska.parsers.ena.emergency import EmergencyLog, close_unlisted, unparsed_values
from luyska.parsers.ena.planned import (
    MAX_OUTAGES,
    PlannedAnnouncement,
    Span,
    StoredSpan,
    outage_hash,
    people_mask,
)
from luyska.parsers.ena.resolve import resolve_row, resolve_slot
from luyska.parsers.store import Stored, insert_lines, replace_targets, upsert_outages
from luyska.times import format_date, utc_now, yerevan_date, yerevan_day_bounds

__all__ = [
    "MAX_LIST_ORDERS",
    "MAX_UNREAD_SHARE",
    "MAX_WITHDRAWN_SHARE",
    "WITHDRAW_FLOOR",
    "store_emergency",
    "store_planned",
    "stored_lists",
    "withdraw_unlisted",
]

logger = logging.getLogger(__name__)

# Unread lines among them and the slots (`PlannedAnnouncement.unread_share`) above which nothing
# is withdrawn: a changed format loses slots. Real pages: none, or one of 96 (2026-10-11).
MAX_UNREAD_SHARE: Final = 0.05
# A day's coming outages the page no longer lists (withdrawn ones included) beyond this share of
# them, and beyond `WITHDRAW_FLOOR`, need a person who checked the page (D-060): a page cut short
# loses a day's last slots. Low until LUY-139 measures how often ENA edits a day.
MAX_WITHDRAWN_SHARE: Final = 0.25
WITHDRAW_FLOOR: Final = 2
# The orders of one list looked up (`stored_lists`): two seen; a list past it is hostile.
MAX_LIST_ORDERS: Final = MAX_OUTAGES
_CHUNK: Final = 500  # values per IN list, as `luyska.parsers.store`


def store_emergency(
    session: Session,
    resolver: Resolver,
    log: EmergencyLog,
    source_url: str,
    now: datetime,
    *,
    force: int = 0,
) -> Stored:
    """Store the emergency log of the Armenian page fetched from `source_url` at `now`, and end
    the outages it no longer lists (`force`: how many `close_unlisted` may end beyond its cap,
    after a person checked the page)."""
    ids, new, changed = upsert_outages(session, emergency.outage_values(log, source_url))
    resolved: dict[int, Resolved] = {}
    lines: list[dict[str, Any]] = unparsed_values(log, source_url)
    for digest, rows in log.by_outage().items():
        found = resolved[ids[digest]] = resolve_row(resolver, rows[0])
        lines += line_values(
            found.lines,
            source_url=source_url,
            language=log.language,
            outage_id=ids[digest],
            outage_hash=digest,
        )
    retargeted = replace_targets(session, resolved)
    added = insert_lines(session, lines)
    closed = close_unlisted(session, log, source_url, now, force=force)
    return Stored(len(ids), new, changed, retargeted, added, closed)


def store_planned(
    session: Session,
    resolver: Resolver,
    announcement: PlannedAnnouncement,
    source_url: str,
    now: datetime | None = None,
    *,
    force: int = 0,
) -> Stored:
    """Store the planned announcement of the Armenian page fetched from `source_url` at `now`
    (by default, the time of the call), and withdraw the coming outages of its days it no longer
    lists (`force`: how many `withdraw_unlisted` may withdraw beyond its guards, after a person
    checked the page)."""
    now = utc_now() if now is None else now
    outages = announcement.by_outage(stored_lists(session, announcement.lists(), now))
    values = planned.outage_values(announcement, source_url, outages)
    for value in values:  # one time for the run's new outages: `withdraw_unlisted` tells runs apart
        value["created_at"] = now
    ids, new, changed = upsert_outages(session, values)
    by_slot: dict[int, Resolved] = {}  # a slot's spans share what it resolves to
    resolved: dict[int, Resolved] = {}
    lines: list[dict[str, Any]] = []
    for digest, outage in outages.items():
        if (found := by_slot.get(id(outage.slot))) is None:
            found = by_slot[id(outage.slot)] = resolve_slot(resolver, outage.slot)
        resolved[ids[digest]] = found
        lines += line_values(
            found.lines,
            source_url=source_url,
            language=announcement.language,
            outage_id=ids[digest],
            outage_hash=digest,
        )
    mask = people_mask(())
    lines += line_values(
        (Line(UnparsedReason.MALFORMED, mask(text)) for text in announcement.unread),
        source_url=source_url,
        language=announcement.language,
    )
    retargeted = replace_targets(session, resolved)
    added = insert_lines(session, lines)
    withdrawn = withdraw_unlisted(session, announcement, ids.keys(), source_url, now, force=force)
    return Stored(len(ids), new, changed, retargeted, added, withdrawn=withdrawn)


def stored_lists(
    session: Session, lists: Mapping[str, tuple[Span, ...]], now: datetime
) -> dict[str, dict[int, StoredSpan]]:
    """The stored outages of each list (`PlannedAnnouncement.lists()`), by their order among the
    list's outages (`outage_hash`), whatever page stored them, each begun or not at `now` (the
    fetch's time): what `by_outage` matches the run's spans to. A list's orders have no gap
    (`match_spans` gives a new outage the lowest free one), so each is looked up as far as its
    spans and one more, then twice as far while every order is found, up to `MAX_LIST_ORDERS`
    (a list stored that often is hostile: logged, its later outages unmatched)."""
    stored: dict[str, dict[int, StoredSpan]] = {key: {} for key in lists}
    probe = {key: range(min(len(spans) + 1, MAX_LIST_ORDERS)) for key, spans in lists.items()}
    while probe:
        hashes = {outage_hash(key, nth): (key, nth) for key, nths in probe.items() for nth in nths}
        for chunk in batched(hashes, _CHUNK, strict=False):
            rows = session.execute(
                sa.select(Outage.content_hash, Outage.starts_at, Outage.cancelled_at).where(
                    Outage.content_hash.in_(chunk)
                )
            )
            for digest, starts_at, cancelled_at in rows:
                key, nth = hashes[digest]
                stored[key][nth] = StoredSpan(starts_at, cancelled_at is None, starts_at <= now)
        full = [key for key, nths in probe.items() if len(stored[key]) == nths.stop]
        if capped := sum(len(stored[key]) >= MAX_LIST_ORDERS for key in full):
            logger.error(
                "planned announcement: %d list(s) stored %d times or more; later ones unmatched",
                capped,
                MAX_LIST_ORDERS,
            )
        probe = {
            key: range(probe[key].stop, min(2 * probe[key].stop, MAX_LIST_ORDERS))
            for key in full
            if probe[key].stop < MAX_LIST_ORDERS
        }
    return stored


def withdraw_unlisted(
    session: Session,
    announcement: PlannedAnnouncement,
    listed: Collection[str],
    source_url: str,
    now: datetime,
    *,
    force: int = 0,
) -> int:
    """Withdraw (`cancelled_at`, at `now`: the fetch's time) each live planned outage from
    `source_url` that starts after `now` on a day `announcement` announces and whose hash is not
    `listed` (the run's); return how many (D-060). A day the page no longer announces keeps its
    outages (a new announcement replaced it), and so does an outage that began.

    Each day is decided alone. A day keeps its outages when more than `MAX_UNREAD_SHARE` of the
    announcement is unread, a line holding a time is unread in it (or outside any day: a slot
    the parser may have lost), it lists no slot (a cut page), or it lost more than
    `WITHDRAW_FLOOR` and more than `MAX_WITHDRAWN_SHARE` of its coming outages. Its losses
    are the outages it no longer lists, those withdrawn before included (runs cannot take a day
    away a share at a time) unless the run that withdrew one stored an outage of the day at an
    overlapping time (ENA edited the slot); they are counted against its outages stored by the
    run of the newest loss (`created_at`, the run's time: a re-keyed page's new outages never
    dilute it, in its run or the next). Refused days go too when a person who checked the page
    allows that many (`force`: the count the refusal logged). Each refused day is an error,
    every withdrawal a warning (LUY-031 alerts); both hold dates and counts only."""
    if announcement.language is not Language.HY:
        raise ValueError("only ENA's Armenian page is stored (D-037)")
    slots: dict[date, int] = {}
    for day in announcement.days:  # a day may be announced twice (main, preliminary)
        slots[day.day] = slots.get(day.day, 0) + len(day.slots)
    if not slots:
        return 0
    first, last = yerevan_day_bounds(min(slots))[0], yerevan_day_bounds(max(slots))[1]
    by_day: dict[date, list[sa.Row[Any]]] = {}
    for row in session.execute(
        sa.select(
            Outage.id,
            Outage.content_hash,
            Outage.starts_at,
            Outage.ends_at,
            Outage.created_at,
            Outage.cancelled_at,
        ).where(
            Outage.starts_at >= first,  # the index on `starts_at`
            Outage.starts_at < last,
            Outage.starts_at > now,
            Outage.source_url == source_url,
            Outage.utility == Utility.POWER,
            Outage.kind == OutageKind.PLANNED,
        )
    ):
        if (day := yerevan_date(row.starts_at)) in slots:
            by_day.setdefault(day, []).append(row)
    page = ""
    if announcement.unread_share > MAX_UNREAD_SHARE:
        page = f"{len(announcement.unread)} unread line(s): a changed format?"
    unread_days = set(announcement.unread_days)
    passed: list[int] = []
    refused: list[tuple[date, list[int], str]] = []
    for day in sorted(by_day):
        rows = by_day[day]
        unlisted = [row for row in rows if row.content_hash not in listed]
        if not (live := [row.id for row in unlisted if row.cancelled_at is None]):
            continue
        made: dict[datetime, list[tuple[datetime, datetime]]] = {}  # by the run that made them
        for row in rows:
            made.setdefault(row.created_at, []).append((row.starts_at, row.ends_at))
        lost = [
            row
            for row in unlisted
            if row.cancelled_at is None
            or not any(
                start < row.ends_at and row.starts_at < end
                for start, end in made.get(row.cancelled_at, ())
            )
        ]
        newest = max(row.created_at for row in lost)
        stored = sum(row.created_at <= newest for row in rows)
        if page:
            reason = page
        elif None in unread_days or day in unread_days:
            reason = "a time line is unread: a changed format?"
        elif not slots[day]:
            reason = "the day lists no slot: a cut page?"
        elif len(lost) > max(WITHDRAW_FLOOR, MAX_WITHDRAWN_SHARE * stored):
            reason = f"the day lost {len(lost)} of {stored}: a cut or changed page?"
        else:
            passed += live
            continue
        refused.append((day, live, reason))
    held = sum(len(live) for _, live, _ in refused)
    forced = 0 < held <= force
    if held and not forced:
        for day, live, reason in refused:
            logger.error(
                "planned announcement, %s: %d unlisted coming outage(s) not withdrawn; %s"
                " (if the page is right, force %d)",
                format_date(day),
                len(live),
                reason,
                held,
            )
    gone = passed + [outage_id for _, live, _ in refused if forced for outage_id in live]
    if not gone:
        return 0
    logger.warning(
        "planned announcement: %d unlisted coming outage(s) withdrawn%s",
        len(gone),
        ", forced" if forced else "",
    )
    for chunk in batched(gone, _CHUNK, strict=False):
        session.execute(
            sa.update(Outage).where(Outage.id.in_(chunk)).values(cancelled_at=now),
            execution_options={"synchronize_session": False},
        )
    return len(gone)
