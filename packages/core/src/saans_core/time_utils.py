"""Time helpers. Everything is stored in UTC; Asia/Karachi is for display only."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

DISPLAY_TZ = ZoneInfo("Asia/Karachi")
HOUR = timedelta(hours=1)


def utc_now() -> datetime:
    """Current time, timezone-aware UTC."""
    return datetime.now(UTC)


def floor_hour(ts: datetime) -> datetime:
    """Truncate to the start of the hour (keeps tzinfo)."""
    return ts.replace(minute=0, second=0, microsecond=0)


def parse_utc(value: str) -> datetime:
    """Parse an ISO timestamp. Naive values (e.g. Open-Meteo with timezone=GMT) are UTC."""
    ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        return ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC)


def start_of_day_utc(day: date) -> datetime:
    """Midnight UTC at the start of `day`."""
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


def to_display(ts: datetime) -> str:
    """Format a UTC timestamp in Pakistan time for humans."""
    return ts.astimezone(DISPLAY_TZ).strftime("%Y-%m-%d %H:%M PKT")


def date_chunks(start: date, end: date, days: int) -> Iterator[tuple[date, date]]:
    """Split the inclusive range [start, end] into consecutive chunks of at most `days`."""
    if days < 1:
        raise ValueError("days must be >= 1")
    cursor = start
    while cursor <= end:
        chunk_end = min(cursor + timedelta(days=days - 1), end)
        yield cursor, chunk_end
        cursor = chunk_end + timedelta(days=1)


def month_chunks(start: datetime, end: datetime) -> Iterator[tuple[datetime, datetime]]:
    """Split [start, end) into calendar-month windows (UTC), clipped to the range."""
    cursor = start
    while cursor < end:
        if cursor.month == 12:
            next_month = cursor.replace(year=cursor.year + 1, month=1, day=1)
        else:
            next_month = cursor.replace(month=cursor.month + 1, day=1)
        next_month = next_month.replace(hour=0, minute=0, second=0, microsecond=0)
        chunk_end = min(next_month, end)
        yield cursor, chunk_end
        cursor = chunk_end
