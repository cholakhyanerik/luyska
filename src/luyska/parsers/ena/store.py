"""ENA's pages → the database (LUY-028): the emergency log and the planned announcement of one
fetch, each in the caller's transaction (`luyska.parsers.store` upserts, replaces targets and
inserts lines; the run commits each part, `luyska.parsers.ena.job`). One `Resolver` serves the
whole run (D-055).

- `store_emergency`: one outage per `by_outage()` group (D-053), resolved by its first row
  (`resolve_row`); the malformed rows as page lines; then `close_unlisted()` at the fetch's time,
  after the upsert, so a row listed again is open before closing looks.
- `store_planned`: one outage per slot and span (`PlannedAnnouncement.by_outage()`); a slot is
  resolved once (`resolve_slot`) and its targets and lines stored on each of its spans'
  outages; a slot of notes only (a bank, a school) keeps its outages and raw texts, without a
  target or a line (D-055). The lines that fit nowhere (`PlannedAnnouncement.unread`) are
  `MALFORMED` lines of the page (`line_values` without an outage: the page scopes their hash),
  through `people_mask(())`.

Texts are masked where they are made (`outage_values`, `unparsed_values`, the resolver's lines):
no name a note sets apart reaches a row (D-052).
"""

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from luyska.addresses.resolve import Line, Resolved, Resolver, line_values
from luyska.models.outage import UnparsedReason
from luyska.parsers.ena import emergency, planned
from luyska.parsers.ena.emergency import EmergencyLog, close_unlisted, unparsed_values
from luyska.parsers.ena.planned import PlannedAnnouncement, people_mask
from luyska.parsers.ena.resolve import resolve_row, resolve_slot
from luyska.parsers.store import Stored, insert_lines, replace_targets, upsert_outages

__all__ = ["store_emergency", "store_planned"]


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
    session: Session, resolver: Resolver, announcement: PlannedAnnouncement, source_url: str
) -> Stored:
    """Store the planned announcement of the Armenian page fetched from `source_url`."""
    ids, new, changed = upsert_outages(session, planned.outage_values(announcement, source_url))
    by_slot: dict[int, Resolved] = {}  # a slot's spans share what it resolves to
    resolved: dict[int, Resolved] = {}
    lines: list[dict[str, Any]] = []
    for digest, outage in announcement.by_outage().items():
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
    return Stored(len(ids), new, changed, retargeted, insert_lines(session, lines))
