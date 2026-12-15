"""Time rules: store and compare in UTC, show Yerevan time.

- Every moment the app keeps is an aware `datetime` in UTC (`utc_now()`, `to_utc()`); the
  database column type (`luyska.extensions.UtcDateTime`) refuses naive values. A naive
  `datetime` has no zone, so it is never guessed: `to_utc()` raises.
- People see `Asia/Yerevan` (`YEREVAN`): "today" and "tomorrow" are Yerevan dates, and
  `format_*` print Yerevan wall time, the same in hy, ru and en (`.claude/rules/i18n.md`:
  dates dd.mm.yyyy, 24-hour time, ranges with an en dash and no spaces).
- Announcements give Yerevan wall time; `yerevan_moment()` turns a date and a clock time into
  the UTC moment to store, and `yerevan_day_bounds()` gives the UTC span of a Yerevan day for
  "outages today" queries.
- Armenia keeps UTC+4 all year (no daylight saving since 2012), but nothing here assumes a fixed
  offset: the zone comes from the time zone database (the system's, else the `tzdata` package).
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Final
from zoneinfo import ZoneInfo

__all__ = [
    "UTC",
    "YEREVAN",
    "format_date",
    "format_time",
    "format_time_range",
    "spans_days",
    "to_utc",
    "to_yerevan",
    "utc_now",
    "yerevan_date",
    "yerevan_day_bounds",
    "yerevan_moment",
    "yerevan_today",
    "yerevan_tomorrow",
]

# Loaded at import: a missing time zone database stops the app at startup, not on first use.
YEREVAN: Final = ZoneInfo("Asia/Yerevan")

ONE_DAY: Final = timedelta(days=1)
MIDNIGHT: Final = time(0, 0)
RANGE_DASH: Final = "\u2013"  # en dash (U+2013), no spaces around it
END_OF_DAY: Final = "24:00"  # an end at the next midnight stays on its day


def utc_now() -> datetime:
    """The current moment, aware, in UTC."""
    return datetime.now(UTC)


def to_utc(moment: datetime) -> datetime:
    """`moment` in UTC. A naive datetime is refused: its zone is unknown (UTC? Yerevan?)."""
    if not isinstance(moment, datetime):
        raise TypeError(f"expected a datetime, got {type(moment).__name__}")
    if moment.utcoffset() is None:
        raise ValueError("naive datetime: attach a zone first (UTC, or YEREVAN for wall time)")
    return moment.astimezone(UTC)


def to_yerevan(moment: datetime) -> datetime:
    """`moment` as Yerevan wall time (aware). Naive datetimes are refused, as in `to_utc()`."""
    return to_utc(moment).astimezone(YEREVAN)


def yerevan_date(moment: datetime) -> date:
    """The calendar date in Yerevan at `moment`."""
    return to_yerevan(moment).date()


def yerevan_today(*, now: datetime | None = None) -> date:
    """Today's date in Yerevan (at `now`, default the current moment)."""
    return yerevan_date(utc_now() if now is None else now)


def yerevan_tomorrow(*, now: datetime | None = None) -> date:
    """Tomorrow's date in Yerevan (at `now`, default the current moment)."""
    return yerevan_today(now=now) + ONE_DAY


def yerevan_moment(day: date, clock: time) -> datetime:
    """The UTC moment of Yerevan wall time `clock` on `day` (announcements give wall time)."""
    if clock.tzinfo is not None:
        raise ValueError("clock must be naive Yerevan wall time")
    return datetime.combine(day, clock, tzinfo=YEREVAN).astimezone(UTC)


def yerevan_day_bounds(day: date) -> tuple[datetime, datetime]:
    """The Yerevan day `day` as a half-open UTC span `[start, end)`. An outage touches the day
    when `outage.start < end and outage.end > start`."""
    return yerevan_moment(day, MIDNIGHT), yerevan_moment(day + ONE_DAY, MIDNIGHT)


def format_date(value: date | datetime, *, year: bool = True) -> str:
    """`15.12.2026` (or `15.12` without the year); a datetime is shown at its Yerevan date."""
    day = yerevan_date(value) if isinstance(value, datetime) else value
    return f"{day:%d.%m.%Y}" if year else f"{day:%d.%m}"


def format_time(moment: datetime) -> str:
    """Yerevan wall time, 24-hour: `09:05`."""
    return f"{to_yerevan(moment):%H:%M}"


def spans_days(start: datetime, end: datetime) -> bool:
    """Whether the range runs past the Yerevan day it starts on; an end at the next midnight
    stays on that day. `format_time_range` dates both ends of such a range, so a caller that
    shows the day separately (the bot's "15.12, weekday · 10:00 to 17:00") shows it only when
    this is false."""
    local_start, local_end = _local_range(start, end)
    return local_end.date() != local_start.date() and local_end != _next_midnight(local_start)


def format_time_range(start: datetime, end: datetime, *, year: bool = True) -> str:
    """Yerevan wall-time span joined by an en dash (`RANGE_DASH`): 10:00 to 17:00 on one day;
    18:00 to 24:00 when it ends at the next midnight; across days (`spans_days`) each end
    carries its date (15.12.2026 22:00 to 16.12.2026 02:00). `year=False` drops the year."""
    local_start, local_end = _local_range(start, end)
    first, last = format_time(local_start), format_time(local_end)
    if spans_days(local_start, local_end):
        return (
            f"{format_date(local_start, year=year)} {first}"
            f"{RANGE_DASH}{format_date(local_end, year=year)} {last}"
        )
    if local_end.date() != local_start.date():  # ends at the next midnight
        last = END_OF_DAY
    return f"{first}{RANGE_DASH}{last}"


def _local_range(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    local_start, local_end = to_yerevan(start), to_yerevan(end)
    if local_end < local_start:
        raise ValueError("the range ends before it starts")
    return local_start, local_end


def _next_midnight(local: datetime) -> datetime:
    return datetime.combine(local.date() + ONE_DAY, MIDNIGHT, tzinfo=YEREVAN)
