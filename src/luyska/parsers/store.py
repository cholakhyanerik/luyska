"""Storing a parser's run (LUY-028): outages upserted by `content_hash`, their targets replaced
when the run's differ, unparsed lines inserted once. Source-neutral; ENA's runs:
`luyska.parsers.ena.store`.

- `upsert_outages(session, values)`: one `INSERT … ON CONFLICT (content_hash) DO UPDATE` for the
  run's outages (`Outage` columns, one row per hash). A stored outage takes the run's start,
  end, source URL, raw text and language, so a moved time updates it (the planned key leaves
  the times out) and an emergency row listed again reopens its outage (`ends_at` back to None,
  same id: D-053); `source_url` too, as closing scopes by it. The update runs only when one of
  them differs, so `updated_at` (set by the `set_`: ON CONFLICT runs no `onupdate`) says when
  the outage last changed, and an unchanged page writes no row. An outage the run lists is
  live: a withdrawn one (`cancelled_at`, LUY-131) listed again is cleared, same id, and counts
  as changed. Concurrent runs cannot insert a hash twice.
- `replace_targets(session, resolved)`: per outage id, the run's `Resolved`; an outage whose
  stored targets differ from the run's (an alias learned since, a better parser) loses them and
  gets the run's. Unchanged outages are not written. Targets are compared as multisets: a
  target stored twice (two runs that overlapped) is repaired by the next run.
- `insert_lines(session, values)`: `UnparsedLine` rows, `ON CONFLICT DO NOTHING` by hash: a line
  stored by an earlier run stays as it is (an admin may have resolved it, LUY-102).

Nothing here commits: the caller's transaction holds the part (ENA's run commits each part,
`luyska.parsers.ena.job`).
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from itertools import batched
from typing import Any, Final, NamedTuple

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from luyska.addresses.resolve import TARGET_KEYS, Resolved, target_values
from luyska.models.outage import Outage, OutageTarget, UnparsedLine
from luyska.times import utc_now

__all__ = ["Stored", "insert_lines", "replace_targets", "upsert_outages"]

_CHUNK: Final = 500  # values per IN list: far below every database's limit of parameters
# What a run may change in a stored outage; utility and kind are fixed by the source's hash.
_CHANGING: Final = ("starts_at", "ends_at", "source_url", "raw_text", "language")
_OUTAGE: Final = Outage.__table__
_TARGET: Final = OutageTarget.__table__
_LINE: Final = UnparsedLine.__table__


class Stored(NamedTuple):
    """What one run of a source stored: counts for its summary (LUY-029)."""

    outages: int  # on the page
    new: int
    changed: int  # times, raw text, source URL, a reopened end or a withdrawal undone
    retargeted: int  # outages whose targets were replaced (new outages with targets included)
    lines: int  # new unparsed lines
    closed: int = 0  # emergency outages the page no longer lists
    withdrawn: int = 0  # planned outages of a day the page announces that it no longer lists


def _insert(session: Session, table: sa.Table) -> postgresql.Insert | sqlite.Insert:
    """The dialect's INSERT, which has ON CONFLICT (the generic one has not)."""
    match session.get_bind().dialect.name:
        case "postgresql":
            return postgresql.insert(table)
        case "sqlite":
            return sqlite.insert(table)
        case name:
            raise NotImplementedError(f"no upsert for {name}")


def _ids(session: Session, hashes: Iterable[str]) -> dict[str, int]:
    """The ids of the stored outages of these hashes (the unique index on `content_hash`)."""
    found: dict[str, int] = {}
    for chunk in batched(hashes, _CHUNK, strict=False):
        found.update(
            session.execute(
                sa.select(_OUTAGE.c.content_hash, _OUTAGE.c.id).where(
                    _OUTAGE.c.content_hash.in_(chunk)
                )
            ).all()
        )
    return found


def upsert_outages(
    session: Session, values: list[dict[str, Any]]
) -> tuple[dict[str, int], int, int]:
    """Insert the run's outages, or update the stored ones that differ (the module docstring);
    return the id of each by hash, how many were new and how many changed."""
    hashes = [value["content_hash"] for value in values]
    if len(set(hashes)) != len(hashes):  # PostgreSQL refuses to update a row twice in one INSERT
        raise ValueError("an outage's hash is listed twice")
    if not values:
        return {}, 0, 0
    known = _ids(session, hashes)
    insert = _insert(session, _OUTAGE)
    upsert = insert.on_conflict_do_update(
        index_elements=[_OUTAGE.c.content_hash],
        set_={
            **{name: insert.excluded[name] for name in _CHANGING},
            "cancelled_at": None,  # listed: live again
            "updated_at": utc_now(),
        },
        where=sa.or_(
            *(_OUTAGE.c[n].is_distinct_from(insert.excluded[n]) for n in _CHANGING),
            _OUTAGE.c.cancelled_at.is_not(None),
        ),
    ).returning(_OUTAGE.c.content_hash, _OUTAGE.c.id)
    written = dict(session.execute(upsert, values).all())
    ids = {**known, **written}
    if missing := [digest for digest in hashes if digest not in ids]:  # a concurrent run's
        ids |= _ids(session, missing)
    new = len(written.keys() - known.keys())
    return ids, new, len(written) - new


def _key(target: Mapping[str, Any]) -> tuple[Any, ...]:
    return tuple(target[key] for key in TARGET_KEYS)


def replace_targets(session: Session, resolved: Mapping[int, Resolved]) -> int:
    """Give each outage (by id) the run's targets where the stored ones differ; return how many
    outages got new targets."""
    stored: defaultdict[int, Counter[tuple[Any, ...]]] = defaultdict(Counter)
    columns = [_TARGET.c[key] for key in TARGET_KEYS]
    for chunk in batched(resolved, _CHUNK, strict=False):
        rows = session.execute(
            sa.select(_TARGET.c.outage_id, *columns).where(_TARGET.c.outage_id.in_(chunk))
        )
        for outage_id, *target in rows:
            stored[outage_id][tuple(target)] += 1
    changed = [
        outage_id
        for outage_id, found in resolved.items()
        if stored[outage_id] != Counter(map(_key, found.targets))
    ]
    for chunk in batched(changed, _CHUNK, strict=False):
        session.execute(sa.delete(_TARGET).where(_TARGET.c.outage_id.in_(chunk)))
    if rows := [
        row for outage_id in changed for row in target_values(outage_id, resolved[outage_id])
    ]:
        session.execute(sa.insert(_TARGET), rows)
    return len(changed)


def insert_lines(session: Session, values: Iterable[dict[str, Any]]) -> int:
    """Insert the `UnparsedLine` rows no earlier run stored; return how many were new."""
    rows = list({value["content_hash"]: value for value in values}.values())
    if not rows:
        return 0
    insert = _insert(session, _LINE).on_conflict_do_nothing(index_elements=[_LINE.c.content_hash])
    return len(session.execute(insert.returning(_LINE.c.id), rows).all())
