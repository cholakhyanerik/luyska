"""Time helpers (LUY-006): store and compare in UTC, show Asia/Yerevan (`luyska.times`)."""

from datetime import UTC, date, datetime, time, timedelta, timezone

import pytest

from luyska.times import (
    YEREVAN,
    format_date,
    format_time,
    format_time_range,
    spans_days,
    to_utc,
    to_yerevan,
    utc_now,
    yerevan_date,
    yerevan_day_bounds,
    yerevan_moment,
    yerevan_today,
    yerevan_tomorrow,
)

ONE_DAY = timedelta(days=1)
PLUS_4 = timedelta(hours=4)


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


def local(day: date, hour: int, minute: int = 0) -> datetime:
    return yerevan_moment(day, time(hour, minute))


def test_utc_now_is_aware_utc() -> None:
    now = utc_now()
    assert now.tzinfo is UTC
    assert abs(datetime.now(UTC) - now) < timedelta(seconds=5)


@pytest.mark.parametrize(
    ("now", "today"),
    [
        (utc(2026, 12, 15, 0, 0), date(2026, 12, 15)),  # 04:00 in Yerevan
        (utc(2026, 12, 15, 19, 59, 59), date(2026, 12, 15)),  # 23:59:59 in Yerevan
        (utc(2026, 12, 15, 20, 0), date(2026, 12, 16)),  # midnight in Yerevan, 20:00 in UTC
        (utc(2026, 12, 31, 20, 0), date(2027, 1, 1)),  # new year in Yerevan, not yet in UTC
        (utc(2028, 2, 28, 20, 0), date(2028, 2, 29)),  # leap day
        (utc(2026, 7, 1, 19, 59), date(2026, 7, 1)),  # summer: still +04, no daylight saving
        (utc(2026, 7, 1, 20, 0), date(2026, 7, 2)),
    ],
)
def test_today_and_tomorrow_turn_at_yerevan_midnight(now: datetime, today: date) -> None:
    assert yerevan_today(now=now) == today
    assert yerevan_tomorrow(now=now) == today + ONE_DAY


def test_today_takes_a_moment_in_any_zone() -> None:
    moscow = timezone(timedelta(hours=3))
    assert yerevan_today(now=datetime(2026, 12, 15, 23, 30, tzinfo=moscow)) == date(2026, 12, 16)


def test_today_defaults_to_the_current_moment() -> None:
    before = utc_now()
    today = yerevan_today()
    after = utc_now()
    assert today in {yerevan_date(before), yerevan_date(after)}  # a run may straddle midnight
    assert yerevan_tomorrow() - today in {ONE_DAY, 2 * ONE_DAY}


def test_naive_datetimes_are_refused_everywhere() -> None:
    """A naive value could be UTC or Yerevan wall time: guessing shifts alerts by four hours."""
    naive = datetime(2026, 12, 15, 10, 0)
    for helper in (to_utc, to_yerevan, yerevan_date, format_date, format_time):
        with pytest.raises(ValueError, match="naive"):
            helper(naive)
    with pytest.raises(ValueError, match="naive"):
        yerevan_today(now=naive)
    with pytest.raises(ValueError, match="naive"):
        format_time_range(naive, naive)


def test_to_utc_refuses_what_is_not_a_datetime() -> None:
    with pytest.raises(TypeError, match="date"):
        to_utc(date(2026, 12, 15))  # type: ignore[arg-type]


def test_to_utc_and_to_yerevan_keep_the_moment() -> None:
    moment = datetime(2026, 12, 15, 10, 0, tzinfo=YEREVAN)
    assert to_utc(moment) == utc(2026, 12, 15, 6, 0) == moment
    assert to_utc(moment).tzinfo is UTC
    assert to_yerevan(utc(2026, 12, 15, 6, 0)).hour == 10
    assert to_yerevan(utc(2026, 12, 15, 6, 0)).utcoffset() == PLUS_4


def test_yerevan_keeps_utc_plus_4_all_year() -> None:
    """No daylight saving since 2012: every Yerevan day is 24 h long at +04, years ahead too."""
    for year in (2012, 2026, 2040):
        day = date(year, 1, 1)
        while day.year == year:
            start, end = yerevan_day_bounds(day)
            assert end - start == ONE_DAY, day
            assert to_yerevan(start).utcoffset() == PLUS_4, day
            day += ONE_DAY


def test_the_zone_comes_from_the_time_zone_database() -> None:
    """Summer 2011 was still +05: the offset is looked up, not a constant in the code."""
    assert datetime(2011, 7, 1, 12, 0, tzinfo=YEREVAN).utcoffset() == timedelta(hours=5)
    assert datetime(2011, 1, 1, 12, 0, tzinfo=YEREVAN).utcoffset() == PLUS_4


def test_yerevan_moment_turns_wall_time_into_utc() -> None:
    assert yerevan_moment(date(2026, 12, 15), time(10, 0)) == utc(2026, 12, 15, 6, 0)
    assert yerevan_moment(date(2026, 12, 16), time(0, 0)) == utc(2026, 12, 15, 20, 0)
    assert yerevan_moment(date(2026, 12, 15), time(3, 59)) == utc(2026, 12, 14, 23, 59)
    assert yerevan_moment(date(2026, 12, 15), time(10, 0)).tzinfo is UTC


def test_yerevan_moment_refuses_a_clock_with_a_zone() -> None:
    with pytest.raises(ValueError, match="wall time"):
        yerevan_moment(date(2026, 12, 15), time(10, 0, tzinfo=UTC))


def test_day_bounds_are_a_half_open_utc_span() -> None:
    day = date(2026, 12, 15)
    start, end = yerevan_day_bounds(day)
    assert (start, end) == (utc(2026, 12, 14, 20, 0), utc(2026, 12, 15, 20, 0))
    assert start.tzinfo is UTC
    assert end.tzinfo is UTC
    assert yerevan_date(start) == day
    assert yerevan_date(end - timedelta(microseconds=1)) == day
    assert yerevan_date(end) == day + ONE_DAY


@pytest.mark.parametrize(
    ("value", "year", "text"),
    [
        (date(2026, 1, 5), True, "05.01.2026"),
        (date(2026, 1, 5), False, "05.01"),
        (utc(2026, 12, 15, 19, 59), True, "15.12.2026"),  # 23:59 in Yerevan
        (utc(2026, 12, 15, 20, 0), True, "16.12.2026"),  # midnight in Yerevan: the next day
        (utc(2026, 12, 31, 20, 0), False, "01.01"),
    ],
)
def test_format_date(value: date | datetime, year: bool, text: str) -> None:
    assert format_date(value, year=year) == text


@pytest.mark.parametrize(
    ("moment", "text"),
    [
        (utc(2026, 12, 15, 5, 5), "09:05"),
        (utc(2026, 12, 15, 13, 0), "17:00"),
        (utc(2026, 12, 15, 20, 0), "00:00"),
        (utc(2026, 12, 15, 19, 59, 59), "23:59"),
    ],
)
def test_format_time_is_yerevan_wall_time_24_hour(moment: datetime, text: str) -> None:
    assert format_time(moment) == text


DAY = date(2026, 12, 15)


@pytest.mark.parametrize(
    ("start", "end", "text"),
    [
        (local(DAY, 10), local(DAY, 17), "10:00–17:00"),
        (local(DAY, 9, 30), local(DAY, 9, 30), "09:30–09:30"),
        (local(DAY, 18), local(DAY + ONE_DAY, 0), "18:00–24:00"),
        (local(DAY, 0), local(DAY + ONE_DAY, 0), "00:00–24:00"),
        (local(DAY, 22), local(DAY + ONE_DAY, 2), "15.12.2026 22:00–16.12.2026 02:00"),
        (local(DAY, 22), local(DAY + 2 * ONE_DAY, 0), "15.12.2026 22:00–17.12.2026 00:00"),
        (
            local(date(2026, 12, 31), 23),
            local(date(2027, 1, 1), 1),
            "31.12.2026 23:00–01.01.2027 01:00",
        ),
    ],
)
def test_format_time_range(start: datetime, end: datetime, text: str) -> None:
    assert format_time_range(start, end) == text


def test_format_time_range_shows_any_zone_as_yerevan_time() -> None:
    assert format_time_range(utc(2026, 12, 15, 6, 0), utc(2026, 12, 15, 13, 0)) == "10:00–17:00"


def test_format_time_range_across_days_without_the_year() -> None:
    text = format_time_range(local(DAY, 22), local(DAY + ONE_DAY, 2), year=False)
    assert text == "15.12 22:00–16.12 02:00"


def test_format_time_range_refuses_an_end_before_the_start() -> None:
    with pytest.raises(ValueError, match="before"):
        format_time_range(local(DAY, 17), local(DAY, 10))


@pytest.mark.parametrize(
    ("start", "end", "spans"),
    [
        (local(DAY, 10), local(DAY, 17), False),
        (local(DAY, 18), local(DAY + ONE_DAY, 0), False),  # 18:00 to 24:00 stays on its day
        (local(DAY, 0), local(DAY + ONE_DAY, 0), False),
        (local(DAY, 22), local(DAY + ONE_DAY, 2), True),
        (local(DAY, 22), local(DAY + 2 * ONE_DAY, 0), True),
    ],
)
def test_spans_days_matches_the_dated_range_format(
    start: datetime, end: datetime, spans: bool
) -> None:
    """A caller showing the day separately repeats no date: the range carries dates exactly
    when `spans_days` is true."""
    assert spans_days(start, end) is spans
    assert ("." in format_time_range(start, end)) is spans


def test_spans_days_refuses_an_end_before_the_start() -> None:
    with pytest.raises(ValueError, match="before"):
        spans_days(local(DAY, 17), local(DAY, 10))
